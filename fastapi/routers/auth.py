"""认证接口：POST /auth/login 登录签发 JWT，GET /auth/me 查询当前登录用户。"""

from fastapi import APIRouter
from sqlalchemy import select

from core.database import SessionLocal
from core.deps import LoginUserDep
from core.response import fail, ok
from core.security import create_access_token, verify_password
from models.user import SysUser
from schemas.vo import LoginRequest

router = APIRouter(prefix="/auth", tags=["认证"])


def _user_view(user: SysUser) -> dict:
    return {
        "userId": user.user_id,
        "userName": user.username,
        "role": user.role,
        "status": user.status,
    }


@router.post("/login")
def login(body: LoginRequest):
    """账号密码登录：校验 bcrypt 哈希与账号状态，成功签发 JWT。"""
    username = body.username.strip()
    with SessionLocal() as db:
        user = db.execute(
            select(SysUser).where(SysUser.username == username)
        ).scalars().first()
    # 用户不存在与密码错误统一提示，避免泄露账号是否存在
    if user is None or not verify_password(body.password, user.password_hash):
        return fail(401, "用户名或密码错误")
    if user.status != 1:
        return fail(401, "账号已停用，请联系管理员")
    token = create_access_token(user.user_id, user.username, user.role)
    return ok({"token": token, "user": _user_view(user)}, "登录成功")


@router.get("/me")
def me(login_user: LoginUserDep):
    """当前登录用户信息（角色为数据库实时值）。"""
    with SessionLocal() as db:
        user = db.get(SysUser, login_user.userId)
    if user is None:
        return fail(401, "账号不存在，请重新登录")
    return ok(_user_view(user))
