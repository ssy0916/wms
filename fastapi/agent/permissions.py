"""
AI 工具权限矩阵、默认拒绝策略与调用审计。

==================== 核心安全原则 ====================
提示词只能“引导”模型，不能作为安全边界。模型可能因为误解、提示注入或错误参数而尝试
调用不该调用的工具，所以每个工具在执行业务代码前都必须经过 authorize_tool。

本模块实现四层约束：
1. 注册约束：未出现在 TOOL_CAPABILITIES 中的工具默认拒绝，避免新增工具忘记配置权限；
2. 身份约束：从 ContextVar 读取 JWT 对应的真实用户，禁止信任模型传入的身份；
3. 能力约束：按 tool_name 检查角色与人工确认要求，读写能力分离；
4. 审计约束：无论允许还是拒绝，都记录用户、会话、能力、风险级别、原因和 request_id。

==================== 风险分级与写边界 ====================
- READ：admin/user 都可调用，只查询业务数据；
- DRAFT：仅 admin，且聊天写工具要求有效人工确认令牌；
- HIGH：审核、执行、删除、改库存、改角色等高风险能力不注册为 AI 工具。

“只创建 status=0 草稿”是业务层第二道防线：即使草稿工具被调用，也不会直接改变库存。
正式提交、审核和执行仍走人工业务接口与状态机，形成 Human-in-the-loop。

==================== 为什么采用统一 guard，而不是依赖各工具自觉 ====================
agent/tools/__init__.py 用 guard 包装所有工具，权限逻辑与业务逻辑分离：
- 查询工具专注 SQL 和结果整理；
- 权限策略集中维护，新增能力时可以统一审查；
- 包装发生在工具注册给 LLM 之前，模型无法绕过 guard 直接调用原始函数；
- 审计能够记录“被拒绝的尝试”，这些记录对排查误路由和安全事件同样有价值。

注意：确认状态表示“服务端核验过令牌”，并不是模型说一句“用户已确认”就能通过。
识单确认接口还会在业务事务内校验令牌的用户、能力、载荷哈希、有效期和一次性状态。
"""

from datetime import datetime

from sqlalchemy import text

from agent.context import require_actor
from core.database import SessionLocal

READ = "read"
DRAFT = "draft"
HIGH = "high"

# tool_name -> (capability, risk, allowed_roles, confirmation_required)
TOOL_CAPABILITIES: dict[str, tuple[str, str, set[str], bool]] = {
    "search_goods": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_inventory": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_inventory_log": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_warehouse_structure": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_stock_in": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_stock_out": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_other_orders": ("warehouse_insights", READ, {"admin", "user"}, False),
    "get_order_detail": ("warehouse_insights", READ, {"admin", "user"}, False),
    "query_low_stock": ("inventory_health", READ, {"admin", "user"}, False),
    "generate_replenishment_advice": ("replenishment_planning", READ, {"admin", "user"}, False),
    "stats_in_out_trend": ("warehouse_insights", READ, {"admin", "user"}, False),
    "stats_warehouse_stock": ("warehouse_insights", READ, {"admin", "user"}, False),
    "stats_order_status": ("warehouse_insights", READ, {"admin", "user"}, False),
    "stats_inventory_structure": ("warehouse_insights", READ, {"admin", "user"}, False),
    "create_stock_in_draft": ("in_order_draft", DRAFT, {"admin"}, True),
    "create_stock_out_draft": ("out_order_draft", DRAFT, {"admin"}, True),
    "recognize_document": ("document_recognition", DRAFT, {"admin"}, True),
    "confirm_document_draft": ("document_recognition", DRAFT, {"admin"}, True),
}

# 明确禁止注册为 AI 工具的高风险动作，供静态检查与测试断言
FORBIDDEN_AI_ACTIONS = {
    "submit_stock_in", "audit_stock_in", "execute_stock_in",
    "submit_stock_out", "audit_stock_out", "execute_stock_out",
    "delete_stock_in", "delete_stock_out", "adjust_stock",
    "transfer_stock", "set_frozen_qty", "change_user_role",
}


def _audit(actor, tool_name, capability, risk, allowed, reason, request_id=None):
    with SessionLocal() as db:
        db.execute(
            text("""
                INSERT INTO ai_tool_audit
                    (user_id, username, session_id, tool_name, capability,
                     risk_level, allowed, reason, request_id, created_at)
                VALUES
                    (:uid, :uname, :sid, :tool, :cap, :risk, :allowed, :reason, :rid, :now)
            """),
            {
                "uid": getattr(actor, "user_id", None),
                "uname": getattr(actor, "username", None),
                "sid": getattr(actor, "session_id", None),
                "tool": tool_name, "cap": capability, "risk": risk,
                "allowed": 1 if allowed else 0, "reason": reason,
                "rid": request_id, "now": datetime.now(),
            },
        )
        db.commit()


def authorize_tool(tool_name: str, require_confirmation: bool | None = None):
    """工具入口校验：返回已认证身份；不满足条件抛 PermissionError。"""
    meta = TOOL_CAPABILITIES.get(tool_name)
    if meta is None:
        raise PermissionError(f"工具[{tool_name}]未登记 AI 权限矩阵，已拒绝")
    capability, risk, roles, confirmation_required = meta

    try:
        actor = require_actor()
    except PermissionError as exc:
        _audit(None, tool_name, capability, risk, False, str(exc))
        raise

    if actor.role not in roles:
        reason = f"角色[{actor.role}]无权调用{capability}"
        _audit(actor, tool_name, capability, risk, False, reason, actor.request_id)
        raise PermissionError(reason)

    if (require_confirmation if require_confirmation is not None else confirmation_required) and not actor.confirmed:
        reason = "高风险草稿工具缺少人工确认令牌"
        _audit(actor, tool_name, capability, risk, False, reason, actor.request_id)
        raise PermissionError(reason)

    _audit(actor, tool_name, capability, risk, True, "权限矩阵放行", actor.request_id)
    return actor


def capability_for(tool_name: str) -> tuple[str, str, bool]:
    meta = TOOL_CAPABILITIES.get(tool_name)
    if not meta:
        return ("unknown", HIGH, True)
    return meta[0], meta[1], meta[3]
