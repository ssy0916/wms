"""SQLite 迁移专项测试：并发首次入库 Upsert、写锁竞争处理、Agent 会话隔离。"""

import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from core.database import engine
from tests.conftest import create_document, execute_document, inventory_row, log_count


def test_concurrent_first_inbound_upsert(client, admin_headers):
    """同一全新批次并发首次入库：ON CONFLICT DO UPDATE 累加，两行流水，数量不丢失。"""
    batch = f"UP{uuid4().hex[:10]}"
    assert inventory_row(1, 3, 2, batch) is None  # 确保是全新库存行

    docs = []
    for _ in range(2):
        doc_id, no = create_document(
            client, admin_headers, "in",
            [{"goodsId": 2, "qty": 4, "locationId": 3, "batchNo": batch}],
        )
        docs.append((doc_id, no))

    def run(doc):
        with TestClient(client.app) as c:  # 每线程独立客户端
            return execute_document(c, admin_headers, "in", doc[0]).json()["code"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(run, docs))

    assert codes == [200, 200], codes
    row = inventory_row(1, 3, 2, batch)
    assert row[0] == 8  # 两次入库都生效，未发生唯一键冲突或数量丢失
    for _, no in docs:
        assert log_count(no) == 1


def test_write_lock_contention_waits_and_succeeds(client, admin_headers):
    """写事务持锁期间，另一写事务在 busy_timeout 内等待，锁释放后正常完成。"""
    errors = []

    def writer():
        try:
            with engine.begin() as conn:
                conn.execute(text("UPDATE goods SET remark = remark WHERE goods_id = 1"))
        except Exception as e:  # 锁等待超时等异常都视为失败
            errors.append(e)

    with engine.begin() as conn:  # 主线程 BEGIN IMMEDIATE 持写锁
        conn.execute(text("UPDATE goods SET min_stock = min_stock WHERE goods_id = 2"))
        worker = threading.Thread(target=writer)
        worker.start()
        worker.join(0.3)
        assert worker.is_alive()  # 写锁竞争时被阻塞等待，而不是立即报错
        assert not errors
    # 主事务提交后，等待中的写事务应获得锁并完成
    worker.join(20)
    assert not worker.is_alive()
    assert not errors


def test_agent_session_isolated_between_users(client, admin_headers, user_headers):
    """聊天会话按 user_id 隔离：他人会话不可读、不可删。"""
    sid = f"iso-{uuid4().hex[:16]}"
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO chat_session (session_id, user_id, title) VALUES (:s, 1, '管理员私有会话')"),
            {"s": sid},
        )
        conn.execute(
            text("INSERT INTO chat_message (session_id, role, content) VALUES (:s, 'user', '机密库存问题')"),
            {"s": sid},
        )

    mine = client.get("/agent/messages", params={"sessionId": sid}, headers=admin_headers)
    assert mine.json()["code"] == 200
    assert len(mine.json()["data"]) == 1

    other = client.get("/agent/messages", params={"sessionId": sid}, headers=user_headers)
    assert other.json()["code"] != 200  # 越权读取被拒绝

    sessions = client.get("/agent/sessions", headers=user_headers)
    assert sid not in {item["sessionId"] for item in sessions.json()["data"]}

    deleted = client.delete(f"/agent/session/{sid}", headers=user_headers)
    assert deleted.json()["code"] != 200
    with engine.connect() as conn:
        assert conn.execute(
            text("SELECT COUNT(*) FROM chat_session WHERE session_id = :s"), {"s": sid}
        ).scalar() == 1
