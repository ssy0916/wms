"""
AI 人工确认令牌：为高风险写准备操作提供“用户明确确认过”的服务端证据。

==================== 令牌生命周期 ====================
issue：识别/预览阶段生成随机令牌，绑定 user_id、capability 和 payload_hash 后落库；
validate：聊天请求开始前检查令牌是否属于当前用户、未使用且未过期，得到 confirmed；
consume：真正创建识单草稿时，在业务事务内再次校验并以条件 UPDATE 一次性核销。

==================== 为什么不能只依赖前端确认弹窗 ====================
前端弹窗可以被绕过，模型也可能误称用户已经确认。服务端令牌把“谁、对什么能力、
对哪份数据、在什么时间内确认”固定下来：
- user_id：防止借用其他用户的令牌；
- capability：防止把识单确认用于其他高风险能力；
- payload_hash：防止确认后替换识别载荷；
- expires_at/status：限制使用时间和次数。

==================== validate 与 consume 的区别 ====================
validate_confirm_tokens 只用于在聊天入口构造 Actor.confirmed，不核销令牌，因为此时模型
尚未决定调用哪个写工具。consume_confirm_token 才在明确业务操作中核销，并检查具体能力
和载荷。两种用途不能混为一谈。

request_hash 使用规范化 JSON 后计算 SHA-256，字段顺序变化不会改变哈希；它不是密码学签名，
令牌真实性仍由随机 token、服务端存储和数据库状态共同保证。
"""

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
