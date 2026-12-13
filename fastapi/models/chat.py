"""
仓储多 Agent聊天记录 ORM 模型(对应 chat_session / chat_message 两张表)
"""

from datetime import datetime  # 标准库:日期时间类型注解


# 第三方: SQLAlchemy 列类型与 ORM 映射注解
from sqlalchemy import JSON, BigInteger, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column


# 项目内: ORM 声明基类与本地时间默认值(替代 MySQL NOW() / ON UPDATE CURRENT_TIMESTAMP)
from core.database import LOCAL_NOW, Base


class ChatSession(Base):
    """仓储多 Agent会话(一个用户可开多个会话, 主键为前端生成的 UUID)"""
    __tablename__ = "chat_session"
    __table_args__ = (
        Index("idx_chat_session_user", "user_id"),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)  # 会话ID(前端UUID)
    user_id: Mapped[int] = mapped_column(Integer)  # 所属用户ID
    title: Mapped[str] = mapped_column(String(100), default="新会话", server_default="新会话")  # 会话标题(首条消息截断生成)
    create_time: Mapped[datetime] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间(库端默认)
    update_time: Mapped[datetime] = mapped_column(DateTime, server_default=LOCAL_NOW, onupdate=LOCAL_NOW)  # 最后活跃时间(ORM onupdate + 显式赋值维护)


class ChatMessage(Base):
    """仓储多 Agent消息(会话内每轮 user / assistant 消息各一行, 按创建时间排序即为对话顺序)"""
    __tablename__ = "chat_message"

    # BigInteger 主键在 SQLite 下退化为 INTEGER，保证 rowid 别名与自增行为
    message_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)  # 消息ID(自增)
    session_id: Mapped[str] = mapped_column(String(64), index=True)  # 会话ID(idx_chat_message_session 索引加速按会话查)
    role: Mapped[str] = mapped_column(String(10))  # 角色(user/assistant)
    content: Mapped[str] = mapped_column(Text)  # 消息文本(Markdown 全文, SQLite TEXT 无长度上限)
    agent: Mapped[str | None] = mapped_column(String(50), default=None)  # 回答专家标识(仅 assistant 消息有值)
    steps: Mapped[dict | None] = mapped_column(JSON, default=None)  # 执行步骤时间线JSON(仅 assistant 消息有值, SQLite 以 TEXT 存储)
    create_time: Mapped[datetime] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间(库端默认)
