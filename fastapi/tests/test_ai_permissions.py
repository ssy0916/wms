"""AI 权限矩阵、身份隔离、低置信度确认、超时与失败污染测试。"""

import asyncio
from uuid import uuid4

from sqlalchemy import text

from agent.context import AgentActor, reset_agent_context, set_agent_context
from agent.permissions import FORBIDDEN_AI_ACTIONS
from agent.tools import ALL_TOOLS
from core.config import settings
from core.database import engine
from routers.agent import stream_chat


def _tool(name):
    return next(tool for tool in ALL_TOOLS if tool.name == name)


def _audit_count(session_id, allowed=None):
    sql = "SELECT COUNT(*) FROM ai_tool_audit WHERE session_id = :sid"
    params = {"sid": session_id}
    if allowed is not None:
        sql += " AND allowed = :allowed"
        params["allowed"] = allowed
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def test_read_tool_allowed_and_draft_tool_denied_for_normal_user():
    session_id = f"ai-test-{uuid4().hex[:16]}"
    token = set_agent_context(AgentActor(2, "user", "user", session_id))
    try:
        result = _tool("search_goods").func(keyword="充电器")
        assert "商品" in result
        try:
            _tool("create_stock_in_draft").func(
                warehouse_name="主仓库", in_type=4, supplier_name="",
                items_json='[{"goods_name":"快充充电器","qty":1,"location_code":"A-01-01"}]',
            )
            raised = False
        except PermissionError:
            raised = True
        assert raised is True
    finally:
        reset_agent_context(token)
    assert _audit_count(session_id, allowed=1) >= 1
    assert _audit_count(session_id, allowed=0) == 1


def test_high_risk_actions_are_not_registered_as_ai_tools():
    names = {tool.name for tool in ALL_TOOLS}
    assert names.isdisjoint(FORBIDDEN_AI_ACTIONS)


def test_document_recognition_alias_disambiguation_and_confirm(client, admin_headers, user_headers):
    sid = f"ai-doc-{uuid4().hex[:16]}"
    rec = client.post(
        "/agent/document/recognize",
        json={"ocrText": "PD快充头 x 2", "warehouseId": 1, "sessionId": sid},
        headers=admin_headers,
    )
    assert rec.json()["code"] == 200, rec.text
    data = rec.json()["data"]
    assert data["items"][0]["candidates"][0]["goodsId"] == 1
    assert data["items"][0]["candidates"][0]["matchedBy"] == "alias"
    assert data["confirmToken"]

    # 普通用户不能调用识单与确认入口
    denied = client.post("/agent/document/recognize", json={"ocrText": "PD快充头"}, headers=user_headers)
    assert denied.status_code == 403

    from core.idempotency import request_hash
    with engine.connect() as conn:
        stored_hash = conn.execute(
            text("SELECT payload_hash FROM ai_confirmation WHERE confirm_token = :t"),
            {"t": data["confirmToken"]},
        ).scalar()
    assert request_hash(data["recognitionPayload"]) == stored_hash

    request_id = f"doc-{uuid4().hex[:24]}"
    confirm_body = {
        "confirmToken": data["confirmToken"],
        "recognitionPayload": data["recognitionPayload"],
        "documentKind": "in", "warehouseId": 1, "bizType": 4,
        "itemList": [{"goodsId": 1, "qty": 2, "locationId": 1}],
        "requestId": request_id, "sessionId": sid,
    }
    created = client.post("/agent/document/confirm", json=confirm_body, headers=admin_headers)
    assert created.json()["code"] == 200, created.text
    doc_id = created.json()["data"]["documentId"]
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM stock_in WHERE stock_in_id = :id"), {"id": doc_id}).scalar()
    assert status == 0  # 只生成草稿

    replay = client.post("/agent/document/confirm", json=confirm_body, headers=admin_headers)
    assert replay.json()["data"]["documentId"] == doc_id

    # 失效令牌不得污染业务表
    bad = {**confirm_body, "confirmToken": "invalid-token-000000000000000000000000", "requestId": f"doc-{uuid4().hex[:24]}"}
    failed = client.post("/agent/document/confirm", json=bad, headers=admin_headers)
    assert failed.json()["code"] == 403


def test_chat_timeout_emits_error_without_hanging(monkeypatch):
    monkeypatch.setattr(settings, "agent_chat_timeout_seconds", 0)
    actor = AgentActor(1, "admin", "admin", "timeout-test")

    async def _collect():
        frames = []
        async for frame in stream_chat("timeout-test", [{"role": "user", "content": "查库存"}], actor):
            frames.append(frame)
            if len(frames) >= 4:
                break
        return "".join(frames)

    output = asyncio.run(_collect())
    assert "Agent 执行超时" in output
