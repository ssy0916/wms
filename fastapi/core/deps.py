"""
请求级依赖：数据库会话 + 登录用户解析 + 角色鉴权。

- DbDep: 每请求一个 SQLAlchemy Session，响应结束自动关闭。
- LoginUserDep: 从 Authorization: Bearer <token> 解析 JWT，并回查用户表确认账号仍启用；
  令牌缺失/非法/过期/账号停用统一抛 AuthError（全局处理器转 401）。
- AdminDep: 在 LoginUserDep 之上要求管理员角色，否则抛 ForbiddenError（全局处理器转 403）。
"""

from typing import Annotated

import jwt  # PyJWT: JWT 签发/校验
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from core.database import ReadSessionLocal, SessionLocal
from core.exceptions import AuthError, ForbiddenError
from models.user import ROLE_ADMIN, SysUser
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
    """从请求头 Bearer Token 解析登录用户，并回查用户表确认账号有效。"""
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
    # 回查用户表：账号被停用/删除后，已签发的 token 立即失效；角色以数据库实时值为准
    # 纯查询走只读会话（延迟事务，不占 SQLite 写锁）
    with ReadSessionLocal() as db:
        row = db.execute(
            select(SysUser.role, SysUser.status).where(SysUser.user_id == user.userId)
        ).first()
    if row is None or row.status != 1:
        raise AuthError("账号不存在或已停用，请重新登录")
    user.role = row.role
    return user


LoginUserDep = Annotated[LoginUser, Depends(get_login_user)]  # 路由签名里写 login_user: LoginUserDep


def require_admin(login_user: LoginUserDep) -> LoginUser:
    """仅管理员可访问（写操作/审核/执行/删除），普通用户抛 403。"""
    if login_user.role != ROLE_ADMIN:
        raise ForbiddenError("该操作需要管理员权限")
    return login_user


AdminDep = Annotated[LoginUser, Depends(require_admin)]  # 写操作路由签名里写 login_user: AdminDep
