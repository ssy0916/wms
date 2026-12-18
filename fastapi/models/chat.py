"""
聊天会话与消息 ORM：为 Agent 提供应用层会话持久化和步骤时间线回放。

==================== 为什么需要两张表 ====================
chat_session 保存“谁的哪个会话”：user_id 是所有会话查询和越权判断的核心字段；
chat_message 保存“会话里发生了什么”：用户消息、主管最终回答以及执行步骤 JSON。
message_id 自增用于稳定排序，session_id 索引用于快速读取某个会话的历史。

==================== 会话记忆的实际实现 ====================
POST /agent/chat 在调用模型前读取当前会话的 user/assistant 消息，转换成 LangChain messages。
这是数据库支持的多轮历史，不是 LangGraph checkpointer，也不是 RAG/长期语义记忆。
当前会读取全部历史，后续可增加 Token 预算、滚动摘要和关键事实抽取。

==================== 时间线为什么落库 ====================
steps 保存 assistant 消息对应的 plan/dispatch/tool/summary 最终状态。历史回放不必重新
调用模型，也不会重新执行工具，只读取当时保存的可观测性数据。
内容和步骤只在主管正常完成后保存；运行中的临时状态主要由 SSE 推送给前端。

注意：session_id 是前端生成的字符串标识，当前格式为 sess-时间戳-随机串，并非严格 UUID。
"""

from datetime import datetime  # 标准库:日期时间类型注解


# 第三方: SQLAlchemy 列类型与 ORM 映射注解
from sqlalchemy import JSON, BigInteger, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column


# 项目内: ORM 声明基类与本地时间默认值(LOCAL_NOW 库端默认 + onupdate 维护更新时间)
from core.database import LOCAL_NOW, Base


class ChatSession(Base):
    """仓储多 Agent 会话（一个用户可开多个会话，主键为前端生成的字符串标识）。"""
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
