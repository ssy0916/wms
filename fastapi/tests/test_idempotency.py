"""request_id 幂等、version 乐观锁与操作记录回归测试。"""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from core.database import engine


def _payload(request_id: str, remark: str = "idempotency-test"):
    return {
        "warehouseId": 1, "inType": 4, "remark": remark, "requestId": request_id,
        "itemList": [{"goodsId": 2, "qty": 1, "locationId": 1}],
    }


def _count(sql, params=None):
    with engine.connect() as conn:
        return conn.execute(text(sql), params or {}).scalar()


def test_create_retry_returns_first_result(client, admin_headers):
    rid = f"idem-{uuid4().hex[:24]}"
    payload = _payload(rid)
    first = client.post("/wms/stockIn/insertStockIn", json=payload, headers=admin_headers)
    second = client.post("/wms/stockIn/insertStockIn", json=payload, headers=admin_headers)
    assert first.json()["code"] == 200, first.text
    assert second.json()["code"] == 200, second.text
    assert first.json()["data"] == second.json()["data"]

    doc_id = first.json()["data"]["stockInId"]
    assert _count("SELECT COUNT(*) FROM stock_in WHERE request_id = :rid", {"rid": rid}) == 1
    assert _count("SELECT COUNT(*) FROM idempotency_record WHERE request_id = :rid AND status = 1", {"rid": rid}) == 1
    assert _count(
        "SELECT COUNT(*) FROM document_operation_log WHERE document_id = :id AND document_type = 'stock_in' AND action = 'insert'",
        {"id": doc_id},
    ) == 1


def test_same_request_id_with_different_payload_rejected(client, admin_headers):
    rid = f"idem-{uuid4().hex[:24]}"
    assert client.post("/wms/stockIn/insertStockIn", json=_payload(rid, "a"), headers=admin_headers).json()["code"] == 200
    conflict = client.post("/wms/stockIn/insertStockIn", json=_payload(rid, "b"), headers=admin_headers)
    assert conflict.json()["code"] == 409
    assert "不同请求内容" in conflict.json()["msg"]
    assert _count("SELECT COUNT(*) FROM stock_in WHERE request_id = :rid", {"rid": rid}) == 1


def test_failed_request_does_not_pollute_business_tables(client, admin_headers):
    rid = f"idem-{uuid4().hex[:24]}"
    payload = _payload(rid)
    payload["warehouseId"] = 999999
    first = client.post("/wms/stockIn/insertStockIn", json=payload, headers=admin_headers)
    second = client.post("/wms/stockIn/insertStockIn", json=payload, headers=admin_headers)
    assert first.json()["code"] == 400
    assert second.json()["code"] == 400
    assert second.json()["msg"] == first.json()["msg"]
    assert _count("SELECT COUNT(*) FROM stock_in WHERE request_id = :rid", {"rid": rid}) == 0
    assert _count("SELECT COUNT(*) FROM idempotency_record WHERE request_id = :rid AND status = 2", {"rid": rid}) == 1


def test_concurrent_same_request_id_creates_one_order(client, admin_headers):
    rid = f"idem-{uuid4().hex[:24]}"
    payload = _payload(rid)

    def run(_):
        with TestClient(client.app) as c:
            return c.post("/wms/stockIn/insertStockIn", json=payload, headers=admin_headers).json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, range(2)))
    assert [r["code"] for r in results] == [200, 200]
    assert results[0]["data"] == results[1]["data"]
    assert _count("SELECT COUNT(*) FROM stock_in WHERE request_id = :rid", {"rid": rid}) == 1


def test_version_conflict_reports_and_does_not_overwrite(client, admin_headers):
    rid = f"idem-{uuid4().hex[:24]}"
    created = client.post("/wms/stockIn/insertStockIn", json=_payload(rid), headers=admin_headers).json()
    doc_id = created["data"]["stockInId"]

    first_submit = client.put(
        f"/wms/stockIn/submitStockIn/{doc_id}", json={"version": 0}, headers=admin_headers
    ).json()
    assert first_submit["code"] == 200
    assert first_submit["data"]["version"] == 1

    stale_submit = client.put(
        f"/wms/stockIn/submitStockIn/{doc_id}", json={"version": 0}, headers=admin_headers
    ).json()
    assert stale_submit["code"] == 409
    assert "已被其他操作更新" in stale_submit["msg"]

    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT status, version, remark FROM stock_in WHERE stock_in_id = :id"), {"id": doc_id}
        ).fetchone()
    assert (row[0], row[1], row[2]) == (1, 1, "idempotency-test")
    assert _count(
        "SELECT COUNT(*) FROM document_operation_log WHERE document_id = :id AND action = 'submit'",
        {"id": doc_id},
    ) == 1
