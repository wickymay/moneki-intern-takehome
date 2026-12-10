from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from kbqa.cleaning import build_clean_db, clean_rows, open_readonly, parse_amount, parse_qty
from kbqa.tools import DataTools


def test_non_finite_amount_is_invalid():
    assert parse_amount("Infinity") == (None, "bad")


def test_quantity_must_be_an_integer():
    assert parse_qty("1.5") is None
    assert parse_qty("Infinity") is None


def test_open_readonly_accepts_uri_special_characters(tmp_path):
    directory = tmp_path / "data#1"
    directory.mkdir()
    source = directory / "pos.db"
    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE sample (id INTEGER)")

    with closing(open_readonly(source)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 0
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("INSERT INTO sample VALUES (1)")


def test_cleaning_compares_all_normalised_fields():
    rows = [
        dict(order_id="A", date="07-06-2026", store_id=" s01", product_id="p01 ",
             qty="1", amount="¥38.00", payment="card"),
        dict(order_id="A", date="2026/6/7", store_id="S01", product_id="P01",
             qty="1", amount="38", payment="card"),
        dict(order_id="A", date="2026-06-07", store_id="S01", product_id="P02",
             qty="2", amount="62", payment="card"),
        dict(order_id="A", date="2026-06-08", store_id="S01", product_id="P01",
             qty="1", amount="-38", payment="card"),
    ]
    kept, report = clean_rows(rows, {"S01"}, {"P01", "P02"})

    assert kept == [
        ("A", "2026-06-07", "S01", "P01", 1, 3800, "card", 0),
        ("A", "2026-06-07", "S01", "P02", 2, 6200, "card", 0),
        ("A", "2026-06-08", "S01", "P01", 1, -3800, "card", 1),
    ]
    assert report.removed["6_duplicate_row"] == 1


@pytest.fixture
def metrics(tmp_path):
    source = tmp_path / "pos.db"
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.executescript("""
            CREATE TABLE stores (store_id TEXT, store_name TEXT, category TEXT, district TEXT);
            CREATE TABLE products (product_id TEXT, product_name TEXT,
                                   product_category TEXT, unit_price REAL);
            CREATE TABLE sales (order_id TEXT, date TEXT, store_id TEXT, product_id TEXT,
                                qty TEXT, amount TEXT, payment TEXT);
            INSERT INTO stores VALUES ('S01', '测试店', '餐饮', '中心区');
            INSERT INTO products VALUES ('P01', '商品甲', '正餐', 100),
                                        ('P02', '商品乙', '正餐', 100);
            INSERT INTO sales VALUES
                ('A', '2026-06-07', 'S01', 'P01', '1', '38', 'card'),
                ('A', '2026-06-07', 'S01', 'P02', '2', '42', 'card'),
                ('B', '2026-06-08', 'S01', 'P01', '1', '-38', 'card'),
                ('C', '2026-06-08', 'S01', 'P01', '1', '0', 'card');
        """)
    target = tmp_path / "clean.db"
    build_clean_db(source, target)
    with closing(DataTools(target)) as tools:
        yield tools


def test_summary_counts_unique_sales_orders_and_refunds(metrics):
    summary = metrics.query_metrics("2026-06-07", "2026-06-09", "s01")
    assert summary == {
        "start": "2026-06-07", "end": "2026-06-09", "store_id": "s01", "product_id": None,
        "net_revenue": 42.0, "refund_amount": 38.0, "orders": 1, "aov": 42.0, "qty": 2,
    }
    assert metrics.valid_sales_rows() == 3


def test_daily_uses_refund_date_and_ignores_zero_value_for_orders(metrics):
    daily = metrics.daily_metrics("2026-06-07", "2026-06-09", product_id="p01")
    assert daily["days"] == [
        {"date": "2026-06-07", "net_revenue": 38.0, "orders": 1, "aov": 38.0},
        {"date": "2026-06-08", "net_revenue": -38.0, "orders": 0, "aov": None},
        {"date": "2026-06-09", "net_revenue": 0.0, "orders": 0, "aov": None},
    ]
