"""Agent 调用上下文：把真实登录身份注入每次工具调用。

ContextVar 在 asyncio 任务创建时自动继承，SSE 生成器结束后显式 reset，
避免身份残留污染后续请求。
"""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentActor:
    user_id: int
    username: str
    role: str
    session_id: str | None = None
    request_id: str | None = None
    confirmed: bool = False


_current_actor: ContextVar[AgentActor | None] = ContextVar("wms_agent_actor", default=None)


def set_agent_context(actor: AgentActor):
    return _current_actor.set(actor)


def reset_agent_context(token) -> None:
    _current_actor.reset(token)


def current_actor() -> AgentActor | None:
    return _current_actor.get()


def require_actor() -> AgentActor:
    actor = _current_actor.get()
    if actor is None or actor.user_id is None:
        raise PermissionError("AI 工具调用缺少登录身份，已拒绝")
    return actor
