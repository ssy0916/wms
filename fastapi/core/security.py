"""安全工具：bcrypt 密码哈希与 JWT 签发/解析。"""

import time

import bcrypt
import jwt

from core.config import settings

# bcrypt 单条密码最大 72 字节，超长直接拒绝（避免静默截断造成口径不一致）
_MAX_PASSWORD_BYTES = 72


def hash_password(plain: str) -> str:
    """生成 bcrypt 密码哈希（含随机盐）。"""
    raw = plain.encode("utf-8")
    if len(raw) > _MAX_PASSWORD_BYTES:
        raise ValueError("密码过长")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, password_hash: str) -> bool:
    """校验明文密码与 bcrypt 哈希是否匹配，任何异常都按不匹配处理。"""
    try:
        raw = plain.encode("utf-8")
        if len(raw) > _MAX_PASSWORD_BYTES:
            return False
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: int, username: str, role: str) -> str:
    """签发 JWT：负载兼容 LoginUser 结构，附带标准 exp 过期声明。"""
    now_ms = int(time.time() * 1000)
    expire_ms = now_ms + settings.token_expire_minutes * 60 * 1000
    payload = {
        "userId": user_id,
        "role": role,
        "loginTime": now_ms,
        "expireTime": expire_ms,
        "exp": int(expire_ms / 1000),  # 标准过期声明，jwt.decode 自动校验
        "user": {
            "userId": user_id,
            "userName": username,
            "roleName": role,
        },
    }
    return jwt.encode(payload, settings.token_secret, algorithm="HS256")
