"""从 PostgreSQL 抽取订单商品 SKU 并写入本项目的 MySQL products_sku 表。

默认读取 be/data_docs 下的订单 Excel 文件，也可以通过 --source-file 指定其他文件：

    docker compose exec backend python scripts/extract_product_sku.py
    docker compose exec backend python scripts/extract_product_sku.py --source-file be/data_docs/orders.xlsx

Excel 文件需要包含“网站”和“订单编号”两列。脚本会按每行的网站和订单编号
查询订单中的商品 SKU，并按域名和 SKU 批量插入或更新。

数据库连接环境变量与 extract_orders.py 相同。
"""

from __future__ import annotations

import argparse
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from openpyxl import load_workbook
import pymysql
import psycopg2


LOGGER = logging.getLogger("extract_product_sku")

SOURCE_EXCEL_FILE = (
    Path(__file__).resolve().parents[1]
    / "data_docs"
    / "26-cv-01135_detail-v2.0.xlsx"
)
DEFAULT_BATCH_SIZE = 500


@dataclass(frozen=True)
class DatabaseConfig:
    """数据库连接配置。"""

    host: str
    port: int
    database: str
    user: str
    password: str


SOURCE_QUERY_TEMPLATE = """
WITH target_orders AS (
    SELECT DISTINCT
        order_id,
        domain,
        split_part(myshopify_domain, '.', 1) AS store_name
    FROM ods_pay.pp_sales_detail
    WHERE (order_id, domain) IN ({order_pair_placeholders})
), order_products AS (
    SELECT
        target.domain,
        line_item.sku AS product_sku,
        line_item.product_name,
        line_item.product_slug,
        store_order.number AS order_number,
        line_item.id AS source_product_id,
        ROW_NUMBER() OVER (
            PARTITION BY target.domain, line_item.id
            ORDER BY line_item.id
        ) AS rn
    FROM target_orders target
    INNER JOIN ods_store.orders store_order
        ON store_order.store_name = target.store_name
       AND store_order.number = target.order_id
       AND store_order.op != 'd'
    INNER JOIN ods_store.order_line_items line_item
        ON line_item.order_id = store_order.id
       AND line_item.store_name = store_order.store_name
), deduplicated_order_products AS (
    SELECT domain, product_sku, order_number, product_slug, product_name
    FROM order_products
    WHERE rn = 1
)
SELECT
    source_item.plat_sku AS product_sku,
    split_part(source_item.plat_sku, '-', 1) AS product_spu,
    order_product.product_name,
    order_product.product_slug,
    replace(source_item.props, ';', ' · ') AS specifications,
    source_item.cover_url AS product_image,
    order_product.domain
FROM dwd_erp.dwd_erp_order_items_wide source_item
INNER JOIN deduplicated_order_products order_product
    ON source_item.order_id = order_product.order_number
"""

PRODUCT_COLUMNS = (
    "product_sku",
    "product_spu",
    "product_name",
    "product_slug",
    "specifications",
    "product_image",
    "domain",
)

# 依赖 products_sku 表的 (domain, product_sku) 唯一约束识别重复 SKU。
# 冲突时覆盖本次抽取的字段，product_id 自增主键保持不变。
UPSERT_ASSIGNMENTS = ",\n".join(
    f"    {column} = VALUES({column})"
    for column in PRODUCT_COLUMNS
)
UPSERT_SQL = (
    f"INSERT INTO products_sku ({', '.join(PRODUCT_COLUMNS)})\n"
    f"VALUES ({', '.join(['%s'] * len(PRODUCT_COLUMNS))})\n"
    "ON DUPLICATE KEY UPDATE\n"
    f"{UPSERT_ASSIGNMENTS}"
)

REQUIRED_COLUMNS = {
    "product_sku": 0,
    "product_spu": 1,
    "product_name": 2,
    "domain": 6,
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


def build_source_query(order_pair_count: int) -> str:
    """按 Excel 中的网站和订单编号配对数量生成 PostgreSQL 占位符。"""

    if order_pair_count < 1:
        raise ValueError("Excel 文件中没有有效的订单数据")
    pair_placeholders = ", ".join(["(%s, %s)"] * order_pair_count)
    return SOURCE_QUERY_TEMPLATE.format(order_pair_placeholders=pair_placeholders)


def source_text(value: Any) -> str:
    """将 Excel 单元格转换为文本。"""

    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_order_pairs(source_file: Path) -> tuple[tuple[str, str], ...]:
    """从 Excel 的“网站”和“订单编号”列读取去重后的查询条件。"""

    if not source_file.is_file():
        raise FileNotFoundError(f"找不到订单 Excel 文件：{source_file}")

    workbook = load_workbook(source_file, read_only=True, data_only=True)
    try:
        worksheet = workbook.active
        header_row_number: int | None = None
        website_column: int | None = None
        order_number_column: int | None = None

        for row_number, row in enumerate(
            worksheet.iter_rows(values_only=True, max_col=64),
            start=1,
        ):
            headers = {
                str(value).strip().lstrip("\ufeff"): column_number
                for column_number, value in enumerate(row)
                if value is not None
            }
            if "网站" in headers and "订单编号" in headers:
                header_row_number = row_number
                website_column = headers["网站"]
                order_number_column = headers["订单编号"]
                break

        if header_row_number is None:
            raise ValueError("Excel 中未找到同时包含“网站”和“订单编号”的表头行")

        assert website_column is not None
        assert order_number_column is not None
        last_required_column = max(website_column, order_number_column) + 1
        pairs: list[tuple[str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for row_number, row in enumerate(
            worksheet.iter_rows(
                min_row=header_row_number + 1,
                max_col=last_required_column,
                values_only=True,
            ),
            start=header_row_number + 1,
        ):
            website_value = row[website_column] if website_column < len(row) else None
            order_value = row[order_number_column] if order_number_column < len(row) else None
            website = source_text(website_value)
            order_number = source_text(order_value)

            if not website.strip() and not order_number.strip():
                continue
            if not website.strip() or not order_number.strip():
                raise ValueError(
                    f"Excel 第 {row_number} 行的网站或订单编号为空，请补全或删除该行"
                )

            pair = (order_number, website)
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                pairs.append(pair)

        if not pairs:
            raise ValueError("Excel 文件中没有有效的订单数据")
        return tuple(pairs)
    finally:
        workbook.close()


def validate_row(row: Sequence[Any], row_number: int) -> None:
    """校验目标表必填字段，便于定位数据约束错误。"""

    for column, index in REQUIRED_COLUMNS.items():
        if row[index] is None:
            raise ValueError(f"第 {row_number} 行的 {column} 为空，无法写入 products_sku 表")


def fetch_and_upsert(
    source_config: DatabaseConfig,
    target_config: DatabaseConfig,
    order_pairs: Sequence[tuple[str, str]],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> int:
    """抽取订单中的商品 SKU 并批量 upsert，返回读取的行数。"""

    if batch_size < 1:
        raise ValueError("batch_size 必须大于 0")
    if not order_pairs:
        raise ValueError("至少需要一个有效的网站和订单编号配对")

    source_query = build_source_query(len(order_pairs))
    source_params = tuple(value for pair in order_pairs for value in pair)
    source_connection = psycopg2.connect(
        host=source_config.host,
        port=source_config.port,
        dbname=source_config.database,
        user=source_config.user,
        password=source_config.password,
    )
    target_connection: Any | None = None
    total_rows = 0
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
                    for row_number, row in enumerate(rows, start=checked_rows + 1):
                        validate_row(row, row_number)

                    target_cursor.executemany(UPSERT_SQL, rows)
                    total_rows += len(rows)
                    checked_rows += len(rows)
                    LOGGER.info("已检查 %s 条商品 SKU，成功写入或更新 %s 条", checked_rows, total_rows)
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="从 PostgreSQL 抽取订单商品 SKU 到 MySQL products_sku 表"
    )
    parser.add_argument(
        "--source-file",
        type=Path,
        default=SOURCE_EXCEL_FILE,
        help=f"包含“网站”和“订单编号”列的 Excel 文件（默认：{SOURCE_EXCEL_FILE}）",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=_env_int("EXTRACT_BATCH_SIZE", DEFAULT_BATCH_SIZE),
        help=f"批量写入条数，默认 {DEFAULT_BATCH_SIZE}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    args = build_parser().parse_args(argv)

    try:
        source_file = args.source_file.expanduser().resolve()
        order_pairs = read_order_pairs(source_file)
        LOGGER.info("从 %s 读取到 %s 组网站和订单编号", source_file, len(order_pairs))
        total_rows = fetch_and_upsert(
            source_config=source_database_config(),
            target_config=target_database_config(),
            order_pairs=order_pairs,
            batch_size=args.batch_size,
        )
        LOGGER.info("商品 SKU 抽取完成，共写入或更新 %s 条", total_rows)
        return 0
    except Exception as exc:
        LOGGER.error("商品 SKU 抽取失败：%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
