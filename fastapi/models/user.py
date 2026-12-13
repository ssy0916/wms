"""系统用户表 ORM 模型（认证与权限的唯一用户来源）。"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import LOCAL_NOW, Base

# 角色常量：全系统仅有这两种角色
ROLE_ADMIN = "admin"  # 管理员：可读可写（含审核/执行/删除）
ROLE_USER = "user"    # 普通用户：只读，写操作返回 403


class SysUser(Base):
    """系统用户：ID / 用户名 / 密码哈希(bcrypt) / 角色 / 状态。"""

    __tablename__ = "sys_user"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=ROLE_USER, server_default=ROLE_USER)
    status: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")  # 0停用 1启用
    create_time: Mapped[datetime] = mapped_column(DateTime, server_default=LOCAL_NOW)
    update_time: Mapped[datetime] = mapped_column(
        DateTime, server_default=LOCAL_NOW, onupdate=LOCAL_NOW
    )
