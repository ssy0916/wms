"""后台菜单表 ORM 模型（动态菜单/路由来源，对应 menu 表）。"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import LOCAL_NOW, Base


class Menu(Base):
    """后台菜单：M目录 / C菜单，parent_id=0 为顶级。"""

    __tablename__ = "menu"

    menu_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)  # 菜单ID
    menu_name: Mapped[str] = mapped_column(String(100))  # 菜单名称
    parent_id: Mapped[int | None] = mapped_column(Integer, default=0, server_default="0")  # 父菜单ID
    menu_sort: Mapped[int] = mapped_column(Integer)  # 菜单排序
    path: Mapped[str | None] = mapped_column(String(255), default=None)  # 路由地址
    component: Mapped[str | None] = mapped_column(String(255), default=None)  # 组件路径
    menu_type: Mapped[str] = mapped_column(String(10))  # 菜单类型(M目录 C菜单)
    icon: Mapped[str | None] = mapped_column(String(100), default=None)  # 菜单图标
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
