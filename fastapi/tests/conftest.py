"""
测试基础设施：独立的 wms_test 数据库，绝不触碰开发库 wms。

- 在任何应用模块导入前把 DB_NAME 指向 wms_test（环境变量优先于 .env）；
- 重建测试库并从 fast.sql 导入完整表结构与演示数据；
- 测试通过 TestClient 走真实 FastAPI 中间件、依赖注入与 MySQL 事务。
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["DB_NAME"] = "wms_test"
os.environ["TOKEN_SECRET"] = "test-only-secret-do-not-use-in-production"

import pymysql  # noqa: E402

from core.config import settings  # noqa: E402

_TEST_DB = "wms_test"


def _prepare_test_database() -> None:
    """用相同的 DB 账号重建测试库，并导入 fast.sql（逐条执行，兼容 PyMySQL）。"""
    conn = pymysql.connect(
        host=settings.db_host, port=settings.db_port,
        user=settings.db_user, password=settings.db_password,
        charset="utf8mb4", autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{_TEST_DB}`")
            cur.execute(f"CREATE DATABASE `{_TEST_DB}` DEFAULT CHARSET utf8mb4")
            cur.execute(f"USE `{_TEST_DB}`")
            script = (ROOT.parent / "fast.sql").read_text(encoding="utf-8")
            for raw in script.split(";"):
                stmt = raw.strip()
                if not stmt:
                    continue
                # 忽略纯注释块
                if all(not line.strip() or line.strip().startswith("--") for line in stmt.splitlines()):
                    continue
                cur.execute(stmt)
    finally:
        conn.close()


_prepare_test_database()

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402
from core.database import engine  # noqa: E402
from sqlalchemy import text  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_headers(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.json()["code"] == 200
    return {"Authorization": "Bearer " + resp.json()["data"]["token"]}


@pytest.fixture(scope="session")
def user_headers(client):
    resp = client.post("/auth/login", json={"username": "user", "password": "user123"})
    assert resp.json()["code"] == 200
    return {"Authorization": "Bearer " + resp.json()["data"]["token"]}


def inventory_row(warehouse_id, location_id, goods_id, batch_no=""):
    """读取库存快照 (qty, frozen_qty)。"""
    with engine.connect() as conn:
        return conn.execute(
            text("""
                SELECT qty, frozen_qty FROM inventory
                WHERE warehouse_id = :w AND location_id = :l
                  AND goods_id = :g AND batch_no = :b
            """),
            {"w": warehouse_id, "l": location_id, "g": goods_id, "b": batch_no},
        ).first()


def log_count(biz_no):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT COUNT(*) FROM inventory_log WHERE biz_no = :no"), {"no": biz_no}
        ).scalar()


def order_status(table, order_id):
    with engine.connect() as conn:
        return conn.execute(
            text(f"SELECT status FROM {table} WHERE {'stock_in_id' if table == 'stock_in' else 'stock_out_id'} = :id"),
            {"id": order_id},
        ).scalar()


def last_order_id(table):
    with engine.connect() as conn:
        column = "stock_in_id" if table == "stock_in" else "stock_out_id"
        return conn.execute(text(f"SELECT MAX({column}) FROM {table}")).scalar()


def create_document(client, headers, kind, items, **master):
    """创建并提交审核一张单据，返回单据 ID 与单号。"""
    prefix = "/wms/stockIn/" if kind == "in" else "/wms/stockOut/"
    defaults = {"warehouseId": 1, "remark": "pytest"}
    if kind == "in":
        defaults.update({"inType": 4})
    else:
        defaults.update({"outType": 4})
    defaults.update(master)
    payload = {**defaults, "itemList": items}
    resp = client.post(prefix + ("insertStockIn" if kind == "in" else "insertStockOut"),
                       json=payload, headers=headers)
    assert resp.json()["code"] == 200, resp.text
    doc_id = last_order_id("stock_in" if kind == "in" else "stock_out")
    table = "stock_in" if kind == "in" else "stock_out"
    with engine.connect() as conn:
        no = conn.execute(
            text(f"SELECT {'stock_in_no' if kind == 'in' else 'stock_out_no'} FROM {table} WHERE "
                 f"{'stock_in_id' if kind == 'in' else 'stock_out_id'} = :id"),
            {"id": doc_id},
        ).scalar()
    assert client.put(prefix + ("submitStockIn" if kind == "in" else "submitStockOut") + f"/{doc_id}",
                      headers=headers).json()["code"] == 200
    assert client.put(prefix + ("auditStockIn" if kind == "in" else "auditStockOut") + f"/{doc_id}",
                      headers=headers).json()["code"] == 200
    return doc_id, no


def execute_document(client, headers, kind, doc_id):
    prefix = "/wms/stockIn/" if kind == "in" else "/wms/stockOut/"
    action = "executeStockIn" if kind == "in" else "executeStockOut"
    return client.put(prefix + action + f"/{doc_id}", headers=headers)
