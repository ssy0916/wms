"""AI 人工确认令牌：按用户隔离、一次性、限时。"""

import secrets
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import text

from core.database import ReadSessionLocal
from core.idempotency import request_hash


def issue_confirm_token(db, user_id, session_id, capability, payload, confidence, minutes=15) -> str:
    token = secrets.token_urlsafe(32)
    db.execute(
        text("""
            INSERT INTO ai_confirmation
                (confirm_token, user_id, session_id, capability, payload_hash, confidence, status, expires_at)
            VALUES
                (:token, :uid, :sid, :cap, :hash, :confidence, 0, :expires)
        """),
        {
            "token": token, "uid": user_id, "sid": session_id, "cap": capability,
            "hash": request_hash(payload), "confidence": float(Decimal(str(confidence))),
            "expires": datetime.now() + timedelta(minutes=minutes),
        },
    )
    db.commit()
    return token


def validate_confirm_tokens(user_id, tokens, capability=None) -> bool:
    """校验聊天请求携带的确认令牌是否属于当前用户且未过期/未使用。"""
    if not tokens:
        return False
    with ReadSessionLocal() as db:
        for token in tokens:
            sql = """
                SELECT COUNT(*) FROM ai_confirmation
                WHERE confirm_token = :token AND user_id = :uid AND status = 0
                  AND expires_at > :now
            """
            params = {"token": str(token), "uid": user_id, "now": datetime.now()}
            if capability:
                sql += " AND capability = :cap"
                params["cap"] = capability
            if db.execute(text(sql), params).scalar():
                return True
    return False


def consume_confirm_token(conn, token, user_id, capability, payload) -> bool:
    """在业务事务内一次性核销令牌；用户/能力/载荷任一不匹配均拒绝。"""
    row = conn.execute(
        text("""
            SELECT user_id, capability, payload_hash, status, expires_at
            FROM ai_confirmation WHERE confirm_token = :token
        """),
        {"token": token},
    ).fetchone()
    if not row:
        return False
    if row[0] != user_id or row[1] != capability or row[2] != request_hash(payload):
        return False
    expires_at = row[4]
    if isinstance(expires_at, str):
        # SQLite 原生 SQL 查询返回字符串（无 ORM 类型加工），转 datetime 后再比较
        expires_at = datetime.fromisoformat(expires_at)
    if row[3] != 0 or expires_at <= datetime.now():
        return False
    result = conn.execute(
        text("UPDATE ai_confirmation SET status = 1 WHERE confirm_token = :token AND status = 0"),
        {"token": token},
    )
    return result.rowcount == 1
