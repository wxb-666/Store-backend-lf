"""从 PostgreSQL 抽取商品 SPU 并写入本项目的 MySQL products_spu 表。

运行方式：

    docker compose exec backend python scripts/extract_product_spu.py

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


LOGGER = logging.getLogger("extract_product_spu")
DEFAULT_BATCH_SIZE = 500

# 查询域名，例如：domain = ["shoptosavepaws.com"]
domain: list[str] = ['dabblelicy.com', 'fronfustrte.com', 'tributeous.com', 'realfbuseller.com', 'earnestas.com', 'givetrying.com', 'striveof.com']
# 商品标题关键词，例如：search_keywords = ["Cute Christmas Cat"]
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
), target_products AS (
    SELECT
        target.domain,
        product.*,
        store.currency
    FROM ods_store.products product
    INNER JOIN target_stores target
        ON product.store_name = target.store_name
    INNER JOIN dwd_wp.stores store
        ON product.store_name = store.store_name
    WHERE ({product_title_conditions})
), ranked_variants AS (
    SELECT
        variant.sku,
        variant.product_id,
        variant.store_name,
        variant.image_id,
        ROW_NUMBER() OVER (
            PARTITION BY variant.store_name, split_part(variant.sku, '-', 1)
            ORDER BY variant.id
        ) AS rn
    FROM ods_store.product_variants variant
    INNER JOIN target_stores target
        ON target.store_name = variant.store_name
    WHERE ({variant_title_conditions})
), first_variant AS (
    SELECT
        split_part(sku, '-', 1) AS product_spu,
        product_id,
        image_id,
        store_name
    FROM ranked_variants
    WHERE rn = 1
)
SELECT
    product.domain,
    variant.product_spu,
    product.title AS product_name,
    product.slug AS product_slug,
    product.max_price AS product_price,
    product.currency AS currency_code,
    0 AS product_stock,
    CASE
        WHEN lower(product.status::text) IN ('active', 'published', '1', 'true') THEN 1
        ELSE 0
    END AS is_listed,
    image.image_url AS product_image
FROM target_products product
INNER JOIN first_variant variant
    ON variant.product_id = product.id
   AND variant.store_name = product.store_name
INNER JOIN dwd_wp.product_images image
    ON image.image_id = variant.image_id
   AND image.product_id = product.id
"""

PRODUCT_COLUMNS = (
    "domain",
    "product_spu",
    "product_name",
    "product_slug",
    "product_price",
    "currency_code",
    "product_stock",
    "is_listed",
    "product_image",
)

# 依赖 products_spu 表的 (domain, product_spu) 唯一约束识别重复 SPU。
# 冲突时覆盖导入字段，product_id 自增主键保持不变。
UPSERT_ASSIGNMENTS = ",\n".join(
    f"    {column} = VALUES({column})"
    for column in PRODUCT_COLUMNS
)
UPSERT_SQL = (
    f"INSERT INTO products_spu ({', '.join(PRODUCT_COLUMNS)})\n"
    f"VALUES ({', '.join(['%s'] * len(PRODUCT_COLUMNS))})\n"
    "ON DUPLICATE KEY UPDATE\n"
    f"{UPSERT_ASSIGNMENTS}"
)

REQUIRED_COLUMNS = {
    "domain": 0,
    "product_spu": 1,
    "product_name": 2,
    "product_price": 4,
    "currency_code": 5,
    "product_stock": 6,
    "is_listed": 7,
}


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
    """按域名与标题关键词构造参数化 SQL 和参数。"""

    normalized_domains = tuple(value.strip() for value in domains if value.strip())
    normalized_keywords = tuple(value.strip() for value in search_keywords if value.strip())
    if not normalized_domains:
        raise ValueError("domain 列表不能为空，请填写至少一个域名")
    if not normalized_keywords:
        raise ValueError("search_keywords 列表不能为空，请填写至少一个商品标题关键词")

    domain_placeholders = ", ".join(["%s"] * len(normalized_domains))
    product_title_conditions = " OR ".join(
        ["product.title LIKE %s"] * len(normalized_keywords)
    )
    variant_title_conditions = " OR ".join(
        ["variant.title LIKE %s"] * len(normalized_keywords)
    )
    query = SOURCE_QUERY_TEMPLATE.format(
        domain_placeholders=domain_placeholders,
        product_title_conditions=product_title_conditions,
        variant_title_conditions=variant_title_conditions,
    )
    keyword_patterns = tuple(f"%{keyword}%" for keyword in normalized_keywords)
    params = normalized_domains + keyword_patterns + keyword_patterns
    return query, params


def fetch_and_upsert(
    source_config: DatabaseConfig,
    target_config: DatabaseConfig,
    domains: Sequence[str],
    search_keywords: Sequence[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> int:
    """抽取商品 SPU 并批量 upsert，返回读取的行数。"""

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
    total_rows = 0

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
                    for row_number, row in enumerate(rows, start=total_rows + 1):
                        for column, index in REQUIRED_COLUMNS.items():
                            if row[index] is None:
                                raise ValueError(
                                    f"第 {row_number} 行的 {column} 为空，"
                                    "无法写入 products_spu 表"
                                )
                    target_cursor.executemany(UPSERT_SQL, rows)
                    total_rows += len(rows)
                    LOGGER.info("已处理 %s 条商品 SPU", total_rows)
        target_connection.commit()
        return total_rows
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
            "按 %s 个域名和 %s 个标题关键词查询商品",
            len(domain),
            len(search_keywords),
        )
        total_rows = fetch_and_upsert(
            source_config=source_database_config(),
            target_config=target_database_config(),
            domains=domain,
            search_keywords=search_keywords,
            batch_size=_env_int("EXTRACT_BATCH_SIZE", DEFAULT_BATCH_SIZE),
        )
        LOGGER.info("商品 SPU 抽取完成，共写入或更新 %s 条", total_rows)
        return 0
    except Exception as exc:
        LOGGER.error("商品 SPU 抽取失败：%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
