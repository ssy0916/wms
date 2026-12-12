"""AI 权限矩阵与工具级校验。

原则：
- 只读查询：admin/user 均可调用；
- 建草稿：仅 admin，且必须携带人工确认令牌；
- 高风险动作（提交/审核/完成/作废/删除/改库存/改角色）：不注册为 AI 工具。
每次调用都写 ai_tool_audit，包含真实用户身份、能力键、风险级别与判定结果。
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
