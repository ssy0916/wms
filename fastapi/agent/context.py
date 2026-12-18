"""
Agent 工具调用身份上下文：把 HTTP 层的真实登录用户传递给每一次数据工具。

==================== 为什么需要这一层 ====================
LangChain 工具函数通常只接收模型生成的业务参数，例如 goods_name、warehouse_name。
如果让模型同时传 user_id/role，模型就可能伪造管理员身份。因此身份必须来自服务端
JWT 校验结果，而不能来自 LLM 参数、前端请求体或工具描述。

本模块使用 ContextVar 保存当前执行者：
1. routers/agent.py 已认证用户后构造 AgentActor；
2. stream_chat 开始时调用 set_agent_context；
3. 工具执行前，permissions.authorize_tool 通过 require_actor 读取身份；
4. SSE 结束、异常或客户端断开时，在 finally 中 reset_agent_context。

==================== ContextVar 与 asyncio 的关系 ====================
ContextVar 不是全局用户变量。每个 asyncio Task 创建时会复制当前上下文，因此主管流、
子 Agent 流及其工具调用可以继承同一请求身份；不同并发请求则拥有相互隔离的上下文。
这比模块级 current_user 更适合异步服务，后者在请求交错时会发生身份覆盖。

finally 中 reset 非常重要：仅 set 而不 reset 会把身份遗留在当前执行上下文，增加后续
任务复用上下文时发生越权的风险。reset 使用 set 返回的 token 恢复到设置前的状态。

==================== AgentActor 字段的职责 ====================
- user_id/username/role：来自服务端认证结果，用于工具鉴权和审计；
- session_id：关联一次聊天会话，便于按会话追踪工具调用；
- request_id：关联一次幂等请求，主要用于识单确认等业务链路；
- confirmed：表示本轮请求是否携带了有效人工确认令牌，不代表模型自己确认。

该对象使用 frozen=True，防止执行过程中被意外修改。它是“调用身份上下文”，不是
LangChain 的对话消息上下文，也不是用于保存长期记忆的状态对象。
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
