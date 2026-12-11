"""认证/权限/事务/并发/幂等回归测试：断言库存数值、流水条数与单据状态。"""

from concurrent.futures import ThreadPoolExecutor

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import text

from core.config import settings
from core.database import engine
from tests.conftest import (
    create_document, execute_document, inventory_row, log_count,
    order_status,
)


# ==================== 认证与权限 ====================

def test_login_success_and_me(client):
    resp = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 200
    token = body["data"]["token"]
    assert body["data"]["user"]["role"] == "admin"

    me = client.get("/auth/me", headers={"Authorization": "Bearer " + token})
    assert me.status_code == 200
    assert me.json()["data"]["userName"] == "admin"
    assert me.json()["data"]["role"] == "admin"


def test_login_wrong_password_and_disabled_account(client):
    bad = client.post("/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.json()["code"] == 401 and "token" not in bad.json().get("data", {})

    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO sys_user (username, password_hash, role, status)
            VALUES ('disabled_user', 'x', 'user', 0)
        """))
    try:
        disabled = client.post("/auth/login", json={"username": "disabled_user", "password": "x"})
        assert disabled.json()["code"] == 401
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM sys_user WHERE username = 'disabled_user'"))


def test_protected_endpoints_401(client, admin_headers):
    assert client.get("/wms/stockIn/selectStockInList").status_code == 401
    assert client.get("/wms/stockOut/selectStockOutList").status_code == 401
    assert client.put("/wms/stockOut/executeStockOut/1", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer bad"}).status_code == 401

    past = jwt.encode(
        {"userId": 1, "exp": 1}, settings.token_secret, algorithm="HS256"
    )
    assert client.get("/auth/me", headers={"Authorization": "Bearer " + past}).status_code == 401


def test_normal_user_read_ok_write_403(client, user_headers):
    assert client.get("/wms/stockIn/selectStockInList", headers=user_headers).status_code == 200
    assert client.get("/wms/inventory/selectInventoryList", headers=user_headers).status_code == 200
    resp = client.post("/wms/stockOut/insertStockOut", headers=user_headers, json={})
    assert resp.status_code == 403
    assert resp.json()["code"] == 403
    assert client.put("/wms/stockOut/executeStockOut/1", headers=user_headers).status_code == 403
    assert client.delete("/wms/stockIn/deleteStockInByStockInIds/1", headers=user_headers).status_code == 403


# ==================== 正常入库/出库 ====================

def test_stock_in_then_out_updates_qty_and_single_log(client, admin_headers):
    # 入库：商品4 在 wh1/loc2 批次 B20261102 原库存 150（冻结10）
    before = inventory_row(1, 2, 4, "B20261102")
    assert before is not None
    in_id, in_no = create_document(
        client, admin_headers, "in",
        [{"goodsId": 4, "qty": 30, "locationId": 2, "batchNo": "B20261102"}],
    )
    in_logs_before = log_count(in_no)  # fast.sql 演示流水可能占用同日期单号，用增量断言
    resp = execute_document(client, admin_headers, "in", in_id)
    assert resp.json()["code"] == 200, resp.text
    after_in = inventory_row(1, 2, 4, "B20261102")
    assert after_in[0] == before[0] + 30
    assert after_in[1] == before[1]          # 冻结数量不随入库变化
    assert order_status("stock_in", in_id) == 3
    assert log_count(in_no) == in_logs_before + 1

    # 出库：同一库存扣减 20，可用量 = qty - frozen_qty
    out_id, out_no = create_document(
        client, admin_headers, "out",
        [{"goodsId": 4, "qty": 20, "locationId": 2, "batchNo": "B20261102"}],
    )
    out_logs_before = log_count(out_no)
    resp = execute_document(client, admin_headers, "out", out_id)
    assert resp.json()["code"] == 200, resp.text
    after_out = inventory_row(1, 2, 4, "B20261102")
    assert after_out[0] == after_in[0] - 20
    assert after_out[1] == before[1]
    assert order_status("stock_out", out_id) == 3
    assert log_count(out_no) == out_logs_before + 1


# ==================== 库存不足 / 冻结库存 ====================

def test_outbound_insufficient_keeps_stock_and_status(client, admin_headers):
    before = inventory_row(1, 1, 20, "")  # qty=3
    out_id, out_no = create_document(
        client, admin_headers, "out",
        [{"goodsId": 20, "qty": before[0] + 1, "locationId": 1}],
    )
    logs_before = log_count(out_no)
    resp = execute_document(client, admin_headers, "out", out_id)
    assert resp.json()["code"] == 400
    assert "库存不足" in resp.json()["msg"]
    assert inventory_row(1, 1, 20, "")[0] == before[0]
    assert order_status("stock_out", out_id) == 2  # 单据未变更
    assert log_count(out_no) == logs_before        # 没有新增流水


def test_frozen_stock_not_available_for_outbound(client, admin_headers):
    # 商品1 wh1/loc1 批次 B20261001：qty=320 frozen=20，可用=300
    before = inventory_row(1, 1, 1, "B20261001")
    assert before[1] == 20

    too_much_id, too_much_no = create_document(
        client, admin_headers, "out",
        [{"goodsId": 1, "qty": before[0] - before[1] + 1, "locationId": 1, "batchNo": "B20261001"}],
    )
    logs_before = log_count(too_much_no)
    resp = execute_document(client, admin_headers, "out", too_much_id)
    assert resp.json()["code"] == 400
    assert log_count(too_much_no) == logs_before
    assert inventory_row(1, 1, 1, "B20261001") == before

    # 冻结本身也不能超过可用量
    over_freeze = client.post("/wms/stockFreeze/insertStockFreeze", json={
        "warehouseId": 1, "locationId": 1, "goodsId": 1, "batchNo": "B20261001",
        "qty": before[0] - before[1] + 1, "freezeType": 4,
    }, headers=admin_headers)
    assert over_freeze.json()["code"] == 400

    # 可用量内的出库成功，且冻结数量保持不变
    ok_id, ok_no = create_document(
        client, admin_headers, "out",
        [{"goodsId": 1, "qty": before[0] - before[1], "locationId": 1, "batchNo": "B20261001"}],
    )
    ok_logs_before = log_count(ok_no)
    assert execute_document(client, admin_headers, "out", ok_id).json()["code"] == 200
    after = inventory_row(1, 1, 1, "B20261001")
    assert after[0] == before[1]     # 只剩冻结数量
    assert after[1] == before[1]
    assert log_count(ok_no) == ok_logs_before + 1


# ==================== 幂等与并发 ====================

def test_duplicate_execute_applies_once(client, admin_headers):
    before = inventory_row(1, 2, 21, "")
    out_id, out_no = create_document(
        client, admin_headers, "out",
        [{"goodsId": 21, "qty": 5, "locationId": 2}],
    )
    logs_before = log_count(out_no)
    assert execute_document(client, admin_headers, "out", out_id).json()["code"] == 200
    first = inventory_row(1, 2, 21, "")
    assert first[0] == before[0] - 5

    again = execute_document(client, admin_headers, "out", out_id)
    assert again.json()["code"] == 400
    assert inventory_row(1, 2, 21, "")[0] == first[0]
    assert log_count(out_no) == logs_before + 1
    assert order_status("stock_out", out_id) == 3


def test_concurrent_outbound_no_oversell(client, admin_headers):
    """两张已审核出库单并发抢同一批库存：总量 6 > 可用 3，只允许一单成功。"""
    before = inventory_row(1, 1, 20, "")
    assert before is not None
    if before[0] == 0:  # 若前序用例已耗尽，先补货到 3
        in_id, _ = create_document(
            client, admin_headers, "in", [{"goodsId": 20, "qty": 3, "locationId": 1}]
        )
        assert execute_document(client, admin_headers, "in", in_id).json()["code"] == 200
        before = inventory_row(1, 1, 20, "")

    ids_and_nos = []
    for _ in range(2):
        doc_id, no = create_document(
            client, admin_headers, "out", [{"goodsId": 20, "qty": before[0], "locationId": 1}]
        )
        ids_and_nos.append((doc_id, no))

    logs_before = {no: log_count(no) for _, no in ids_and_nos}

    def run(doc):
        with TestClient(client.app) as c:  # 每线程独立客户端
            return execute_document(c, admin_headers, "out", doc[0]).json()["code"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(run, ids_and_nos))

    assert sorted(codes) == [200, 400], codes
    winner = ids_and_nos[codes.index(200)]
    loser = ids_and_nos[codes.index(400)]
    assert inventory_row(1, 1, 20, "")[0] == 0
    assert log_count(winner[1]) == logs_before[winner[1]] + 1
    assert log_count(loser[1]) == logs_before[loser[1]]
    assert order_status("stock_out", winner[0]) == 3
    assert order_status("stock_out", loser[0]) == 2


def test_concurrent_duplicate_execute_only_once(client, admin_headers):
    # 商品10 在 wh1/loc5 有库存 360（冻结 0）
    doc_id, no = create_document(
        client, admin_headers, "out", [{"goodsId": 10, "qty": 7, "locationId": 5}]
    )
    logs_before = log_count(no)

    def run(_):
        with TestClient(client.app) as c:
            return execute_document(c, admin_headers, "out", doc_id).json()["code"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(run, range(2)))
    assert sorted(codes) == [200, 400], codes
    assert log_count(no) == logs_before + 1
    assert order_status("stock_out", doc_id) == 3


# ==================== 异常整体回滚 ====================

def test_multi_item_failure_rolls_back_all_changes(client, admin_headers):
    before_ok = inventory_row(1, 1, 2, "")   # qty=680
    before_bad = inventory_row(1, 1, 20, "") # qty 可能为 0
    doc_id, no = create_document(
        client, admin_headers, "out",
        [
            {"goodsId": 2, "qty": 10, "locationId": 1},
            {"goodsId": 20, "qty": before_bad[0] + 100, "locationId": 1},
        ],
    )
    logs_before = log_count(no)
    resp = execute_document(client, admin_headers, "out", doc_id)
    assert resp.json()["code"] == 400
    assert inventory_row(1, 1, 2, "")[0] == before_ok[0]  # 第一条明细被回滚
    assert log_count(no) == logs_before                    # 没有新增流水
    assert order_status("stock_out", doc_id) == 2          # 单据仍是已审核
