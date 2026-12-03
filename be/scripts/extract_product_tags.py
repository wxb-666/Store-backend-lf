"""从 PostgreSQL 抽取商品标签并导入 MySQL 标签及标签关系表。

运行方式：

    docker compose exec backend python scripts/extract_product_tags.py

修改下方 domain 和 search_keywords 列表配置查询范围。数据库连接环境变量
与 extract_orders.py 相同。
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Sequence

import pymysql
import psycopg2


LOGGER = logging.getLogger("extract_product_tags")
DEFAULT_BATCH_SIZE = 500

# 查询域名，例如：domain = ["striveof.com"]
domain: list[str] = ['dabblelicy.com', 'fronfustrte.com', 'tributeous.com', 'realfbuseller.com', 'earnestas.com', 'givetrying.com', 'striveof.com']
# 商品标题关键词，例如：search_keywords = ["Shark Clip"]
search_keywords: list[str] = ['Shark Clip', 'Claw Clip', 'Cloud Clip', 'Mello', 'Mello Clips']


@dataclass(frozen=True)
class DatabaseConfig:
    """数据库连接配置。"""

    host: str
    port: int
    database: str
    user: str
    password: str


SOURCE_QUERY_TEMPLATE = """
WITH target_stores AS (
    SELECT DISTINCT ON (domain)
        split_part(myshopify_domain, '.', 1) AS store_name,
        domain
    FROM ods_pay.pp_sales_detail
    WHERE domain IN ({domain_placeholders})
    ORDER BY domain
), ranked_spu_products AS (
    SELECT
        target.domain,
        target.store_name,
        split_part(variant.sku, '-', 1) AS product_spu,
        variant.product_id,
        ROW_NUMBER() OVER (
            PARTITION BY target.store_name, split_part(variant.sku, '-', 1)
            ORDER BY variant.id
        ) AS rn
    FROM ods_store.product_variants variant
    INNER JOIN target_stores target
        ON target.store_name = variant.store_name
    WHERE ({variant_title_conditions})
), target_spu_products AS (
    SELECT domain, store_name, product_spu, product_id
    FROM ranked_spu_products
    WHERE rn = 1
)
SELECT DISTINCT
    target_spu.domain,
    target_spu.product_spu,
    category.name AS tag_name
FROM ods_store.product_categories category
INNER JOIN ods_store.product_category_relationships category_relation
    ON category.id = category_relation.category_id
INNER JOIN target_spu_products target_spu
    ON target_spu.product_id = category_relation.product_id
INNER JOIN target_stores target
    ON target.store_name = category.store_name
   AND target.domain = target_spu.domain
"""

RELATION_UPSERT_SQL = (
    "INSERT INTO product_tag_relations (product_id, tag_id) VALUES (%s, %s) "
    "ON DUPLICATE KEY UPDATE product_id = VALUES(product_id)"
)


def _env_int(name: str, default: int) -> int:
    """读取整数环境变量，并在配置错误时给出清晰提示。"""

    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"环境变量 {name} 必须是整数，当前值为 {value!r}") from exc


def source_database_config() -> DatabaseConfig:
    """读取 PostgreSQL 源库配置。"""

    return DatabaseConfig(
        host=os.getenv("SOURCE_DB_HOST", "127.0.0.1"),
        port=_env_int("SOURCE_DB_PORT", 5432),
        database=os.getenv("SOURCE_DB_NAME", "source_db"),
        user=os.getenv("SOURCE_DB_USER", "postgres"),
        password=os.getenv("SOURCE_DB_PASSWORD", "postgres"),
    )


def target_database_config() -> DatabaseConfig:
    """读取 MySQL 目标库配置，兼容项目已有的 DB_* 环境变量。"""

    target_port = (
        _env_int("TARGET_DB_PORT", 3306)
        if os.getenv("TARGET_DB_PORT")
        else _env_int("DB_PORT", 3306)
    )
    return DatabaseConfig(
        host=os.getenv("TARGET_DB_HOST", os.getenv("DB_HOST", "127.0.0.1")),
        port=target_port,
        database=os.getenv("TARGET_DB_NAME", os.getenv("DB_NAME", "Store_db_test")),
        user=os.getenv("TARGET_DB_USER", os.getenv("DB_USER", "root")),
        password=os.getenv("TARGET_DB_PASSWORD", os.getenv("DB_PASSWORD", "root")),
    )


def build_source_query(
    domains: Sequence[str],
    search_keywords: Sequence[str],
) -> tuple[str, tuple[str, ...]]:
    """按域名和商品标题关键词构造参数化 PostgreSQL 查询。"""

    normalized_domains = tuple(value.strip() for value in domains if value.strip())
    normalized_keywords = tuple(value.strip() for value in search_keywords if value.strip())
    if not normalized_domains:
        raise ValueError("domain 列表不能为空，请填写至少一个域名")
    if not normalized_keywords:
        raise ValueError("search_keywords 列表不能为空，请填写至少一个商品标题关键词")

    domain_placeholders = ", ".join(["%s"] * len(normalized_domains))
    title_conditions = " OR ".join(
        ["variant.title LIKE %s"] * len(normalized_keywords)
    )
    query = SOURCE_QUERY_TEMPLATE.format(
        domain_placeholders=domain_placeholders,
        variant_title_conditions=title_conditions,
    )
    keyword_patterns = tuple(f"%{keyword}%" for keyword in normalized_keywords)
    return query, normalized_domains + keyword_patterns


def _tuple_in_clause(pairs: Sequence[tuple[Any, Any]]) -> tuple[str, tuple[Any, ...]]:
    """生成复合键 IN 子句的占位符和参数。"""

    placeholders = ", ".join(["(%s, %s)"] * len(pairs))
    params = tuple(value for pair in pairs for value in pair)
    return placeholders, params


def fetch_and_upsert(
    source_config: DatabaseConfig,
    target_config: DatabaseConfig,
    domains: Sequence[str],
    search_keywords: Sequence[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> tuple[int, int]:
    """导入标签及其 SPU 关系，返回处理的标签关系数和跳过数。"""

    if batch_size < 1:
        raise ValueError("batch_size 必须大于 0")
    source_query, source_params = build_source_query(domains, search_keywords)
    source_connection = psycopg2.connect(
        host=source_config.host,
        port=source_config.port,
        dbname=source_config.database,
        user=source_config.user,
        password=source_config.password,
    )
    target_connection: Any | None = None
    imported_relations = 0
    skipped_relations = 0
    checked_rows = 0

    try:
        target_connection = pymysql.connect(
            host=target_config.host,
            port=target_config.port,
            database=target_config.database,
            user=target_config.user,
            password=target_config.password,
            charset="utf8mb4",
            autocommit=False,
        )
        with source_connection.cursor() as source_cursor:
            source_cursor.execute(source_query, source_params)
            with target_connection.cursor() as target_cursor:
                while True:
                    rows = source_cursor.fetchmany(batch_size)
                    if not rows:
                        break
                    checked_rows += len(rows)

                    valid_rows = [
                        row for row in rows
                        if row[0] is not None
                        and row[1] is not None
                        and row[2] is not None
                        and str(row[2]).strip()
                    ]
                    invalid_count = len(rows) - len(valid_rows)
                    if invalid_count:
                        skipped_relations += invalid_count
                        LOGGER.warning("跳过 %s 条缺少域名、SPU 或标签名的数据", invalid_count)
                    if not valid_rows:
                        continue

                    tag_names = sorted({str(row[2]).strip() for row in valid_rows})
                    tag_placeholders = ", ".join(["%s"] * len(tag_names))
                    target_cursor.execute(
                        "SELECT tag_name FROM product_tags "
                        f"WHERE tag_name IN ({tag_placeholders})",
                        tuple(tag_names),
                    )
                    existing_tag_names = {row[0] for row in target_cursor.fetchall()}
                    missing_tag_names = [
                        name for name in tag_names if name not in existing_tag_names
                    ]
                    if missing_tag_names:
                        target_cursor.executemany(
                            "INSERT INTO product_tags (tag_name) VALUES (%s)",
                            [(name,) for name in missing_tag_names],
                        )

                    target_cursor.execute(
                        "SELECT tag_name, MIN(tag_id) "
                        "FROM product_tags "
                        f"WHERE tag_name IN ({tag_placeholders}) "
                        "GROUP BY tag_name",
                        tuple(tag_names),
                    )
                    tag_ids = {name: tag_id for name, tag_id in target_cursor.fetchall()}

                    spu_keys = sorted({(row[0], row[1]) for row in valid_rows})
                    spu_placeholders, spu_params = _tuple_in_clause(spu_keys)
                    target_cursor.execute(
                        "SELECT domain, product_spu, MIN(product_id) "
                        "FROM products_spu "
                        f"WHERE (domain, product_spu) IN ({spu_placeholders}) "
                        "GROUP BY domain, product_spu",
                        spu_params,
                    )
                    product_ids = {
                        (domain_value, spu): product_id
                        for domain_value, spu, product_id in target_cursor.fetchall()
                    }

                    relations = []
                    for row in valid_rows:
                        key = (row[0], row[1])
                        tag_name = str(row[2]).strip()
                        product_id = product_ids.get(key)
                        tag_id = tag_ids.get(tag_name)
                        if product_id is None:
                            skipped_relations += 1
                            LOGGER.warning(
                                "跳过标签关系：目标 products_spu 中不存在 domain=%s, product_spu=%s",
                                key[0],
                                key[1],
                            )
                            continue
                        if tag_id is None:
                            skipped_relations += 1
                            LOGGER.warning("跳过标签关系：目标 product_tags 中不存在标签 %s", tag_name)
                            continue
                        relations.append((product_id, tag_id))

                    if relations:
                        target_cursor.executemany(RELATION_UPSERT_SQL, relations)
                        imported_relations += len(relations)
                    LOGGER.info(
                        "已检查 %s 条源标签关系，成功写入或更新 %s 条",
                        checked_rows,
                        imported_relations,
                    )

        target_connection.commit()
        return imported_relations, skipped_relations
    except Exception:
        if target_connection is not None:
            target_connection.rollback()
        raise
    finally:
        source_connection.close()
        if target_connection is not None:
            target_connection.close()


def main() -> int:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        LOGGER.info(
            "按 %s 个域名和 %s 个标题关键词查询商品标签",
            len(domain),
            len(search_keywords),
        )
        imported, skipped = fetch_and_upsert(
            source_config=source_database_config(),
            target_config=target_database_config(),
            domains=domain,
            search_keywords=search_keywords,
            batch_size=_env_int("EXTRACT_BATCH_SIZE", DEFAULT_BATCH_SIZE),
        )
        LOGGER.info(
            "商品标签导入完成：标签关系写入或更新 %s 条，跳过 %s 条",
            imported,
            skipped,
        )
        return 0
    except Exception as exc:
        LOGGER.error("商品标签导入失败：%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
