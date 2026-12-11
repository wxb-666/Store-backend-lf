"""从 PostgreSQL 抽取订单并写入本项目的 MySQL 订单表。

默认读取 be/data_docs 下的订单 Excel 文件，也可以通过 --source-file 指定其他文件：

    docker compose exec backend python scripts/extract_orders.py
    docker compose exec backend python scripts/extract_orders.py --source-file be/data_docs/orders.xlsx

Excel 文件需要包含“网站”和“订单编号”两列。脚本会按每行的网站和订单编号配对查询。

连接信息使用环境变量配置，脚本中的默认值只是占位值，实际使用前请替换：

PostgreSQL 源库：SOURCE_DB_HOST、SOURCE_DB_PORT、SOURCE_DB_NAME、
SOURCE_DB_USER、SOURCE_DB_PASSWORD

MySQL 目标库：TARGET_DB_HOST、TARGET_DB_PORT、TARGET_DB_NAME、
TARGET_DB_USER、TARGET_DB_PASSWORD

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


LOGGER = logging.getLogger("extract_orders")

# 详表文件路径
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


# generation_time 保留 PostgreSQL 源字段时间值，不做时区偏移。
SOURCE_QUERY_TEMPLATE = """
WITH target_orders AS (
    SELECT
        transaction_id,
        order_id,
        domain,
        usd_amount,
        account_email
    FROM ods_pay.pp_sales_detail
    WHERE (order_id, domain) IN ({order_pair_placeholders})
)
SELECT
    a.order_number,
    regexp_replace(wc.status, '^.*-', '') AS order_status,
    wc.created_at_gmt AS generation_time,
    a.transaction_created_bj AS payment_time,
    wc.financial_status AS payment_status,
    a.payment_gateway AS payment_method,
    a.transaction_id AS payment_number,
    psd.usd_amount AS total_amount,
    wc.currency AS currency_code,
    a.track_num AS logistic_order_number,
    a.delivered_status AS logistics_status,
    wc.full_name AS customer_name,
    b.address_1 AS address,
    b.address_2 AS apartment,
    wc.city AS city,
    con.country_en AS country_region,
    wc.state AS province_state,
    b.postcode AS postcode,
    b.phone AS phone,
    NULL AS extra_information,
    wc.email AS mailbox,
    psd.domain,
    wc.num_items_sold AS number_of_products
FROM target_orders psd
INNER JOIN dwd_wp.all_transcations_dispute_detail a
    ON a.transaction_id = psd.transaction_id
LEFT JOIN ods_store.orders wc
    ON wc.number = psd.order_id
   AND wc.op != 'd'
LEFT JOIN ods_store.order_addresses b
    ON b.order_id = wc.id
   AND b.store_name = wc.store_name
   AND b.type = 'shipping'
   AND b.op != 'd'
LEFT JOIN ods_pay.countries con
    ON wc.country = con.country_code
"""

ORDER_COLUMNS = (
    "order_number",
    "order_status",
    "generation_time",
    "payment_time",
    "payment_status",
    "payment_method",
    "payment_number",
    "total_amount",
    "currency_code",
    "logistic_order_number",
    "logistics_status",
    "customer_name",
    "address",
    "apartment",
    "city",
    "country_region",
    "province_state",
    "postcode",
    "phone",
    "extra_information",
    "mailbox",
    "domain",
    "number_of_products",
)

# 依赖 orders 表的 (domain, order_number) 唯一约束识别重复订单。
# 冲突时用本次导入的字段值覆盖原记录；order_id 不在插入列中，因此保留原主键。
UPSERT_ASSIGNMENTS = ",\n".join(
    f"    {column} = VALUES({column})"
    for column in ORDER_COLUMNS
)
UPSERT_SQL = (
    f"INSERT INTO orders ({', '.join(ORDER_COLUMNS)})\n"
    f"VALUES ({', '.join(['%s'] * len(ORDER_COLUMNS))})\n"
    "ON DUPLICATE KEY UPDATE\n"
    f"{UPSERT_ASSIGNMENTS}"
)

REQUIRED_COLUMNS = {
    "order_number": 0,
    "order_status": 1,
    "generation_time": 2,
    "total_amount": 7,
    "currency_code": 8,
    "number_of_products": 22,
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
    """按网站和订单编号配对数量生成 PostgreSQL 参数占位符。"""

    if order_pair_count < 1:
        raise ValueError("Excel 文件中没有有效的订单数据")
    pair_placeholders = ", ".join(["(%s, %s)"] * order_pair_count)
    return SOURCE_QUERY_TEMPLATE.format(order_pair_placeholders=pair_placeholders)


def source_text(value: Any) -> str:
    """将 Excel 单元格转成文本，不裁剪或规范化源文本值。"""

    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_order_pairs(source_file: Path) -> tuple[tuple[str, str], ...]:
    """从 Excel 的“网站”和“订单编号”列读取去重后的配对条件。"""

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
    """校验目标表中的非空字段，避免整批写入时出现难定位的约束错误。"""

    for column, index in REQUIRED_COLUMNS.items():
        if row[index] is None:
            raise ValueError(f"第 {row_number} 行的 {column} 为空，无法写入 orders 表")


def fetch_and_upsert(
    source_config: DatabaseConfig,
    target_config: DatabaseConfig,
    order_pairs: Sequence[tuple[str, str]],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> int:
    """从源库读取订单并在目标库中批量 upsert，返回读取的行数。"""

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
                        validate_row(row, row_number)
                    target_cursor.executemany(UPSERT_SQL, rows)
                    total_rows += len(rows)
                    LOGGER.info("已处理 %s 条订单", total_rows)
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
    parser = argparse.ArgumentParser(description="从 PostgreSQL 抽取订单到 MySQL orders 表")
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
    parser = build_parser()
    args = parser.parse_args(argv)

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
        LOGGER.info("订单抽取完成，共写入或更新 %s 条订单", total_rows)
        return 0
    except Exception as exc:
        LOGGER.error("订单抽取失败：%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
