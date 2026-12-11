"""
请求级依赖：数据库会话 + 登录用户解析。

- DbDep: 每请求一个 SQLAlchemy Session，响应结束自动关闭。
- LoginUserDep: 从 Authorization: Bearer <token> 解析 JWT，得到登录用户身份；
  令牌缺失/非法/过期统一抛 AuthError（全局处理器转 401）。
"""

from typing import Annotated

import jwt  # PyJWT: JWT 签发/校验
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from core.config import settings
from core.database import SessionLocal
from core.exceptions import AuthError
from schemas.vo import LoginUser


def get_db():
    """每请求一个数据库会话，退出时自动关闭（连接归还连接池）。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


DbDep = Annotated[Session, Depends(get_db)]  # 路由签名里写 db: DbDep 即可注入会话


def get_login_user(request: Request) -> LoginUser:
    """从请求头 Bearer Token 解析登录用户（JWT 负载即 LoginUser 结构）。"""
    auth = request.headers.get(settings.token_header, "")
    if not auth.startswith("Bearer "):
        raise AuthError("未登录或令牌缺失")
    token = auth.removeprefix("Bearer ").strip()
    try:
        payload = jwt.decode(token, settings.token_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise AuthError("令牌无效或已过期")
    user = LoginUser.model_validate(payload)
    if user.userId is None:
        raise AuthError("令牌缺少用户标识")
    return user


LoginUserDep = Annotated[LoginUser, Depends(get_login_user)]  # 路由签名里写 login_user: LoginUserDep
