"""
Agent 元信息注册表 (仓储多 Agent的中文元信息中心)

集中定义 Agent团队与数据工具的中文名称/职责描述
供 /agents 接口、SSE步骤事件、前端时间线三方共用
保证三处展示的中文文案永远一致
"""

# Agent元信息: name(标识) / label(中文名) / desc(职责描述)
AGENTS: list[dict] = [
    {
        "name": "main_agent",  # 调度主管(唯一入口, 把子Agent包装为工具调用)
        "label": "调度主管",
        "desc": "理解用户意图, 分派专家任务, 整合最终答案",
    },
    {
        "name": "inventory_agent",  # 库存查询专家
        "label": "库存查询专家",
        "desc": "查实时库存、库存流水、仓库库位结构",
    },
    {
        "name": "order_agent",  # 单据管理专家
        "label": "单据管理专家",
        "desc": "查各类单据、代理入库/出库单草稿",
    },
    {
        "name": "analysis_agent",  # 预警分析专家
        "label": "预警分析专家",
        "desc": "低库存预警与补货建议",
    },
    {
        "name": "stats_agent",  # 统计分析专家(与 agents.SUB_AGENTS 的工具名一致)
        "label": "统计分析专家",
        "desc": "出入库存趋势、库存接口、单据状态统计",
    }
]

# 按name快速取出元信息的派生映射(供SSE事件构建/Agent组装时查中文名)
AGENT_MAP: dict[str, dict] = {a["name"]: a for a in AGENTS}

# 数据工具名 -> 中文动作名映射(SSE tool 事件把工具名转换成中文展示)
TOOL_LABELS: dict[str, str] = {
    # 库存查询专家
    "search_goods": "搜索商品",
    "query_inventory": "查询实时库存",
    "query_inventory_log": "查询库存流水",
    "query_warehouse_structure": "查询仓库结构",
    # ---- 单据管理专家 ----
    "query_stock_in": "查询入库单",
    "query_stock_out": "查询出库单",
    "query_other_orders": "查询其他单据",
    "get_order_detail": "查询单据明细",
    "create_stock_in_draft": "创建入库单草稿",
    "create_stock_out_draft": "创建出库单草稿",
    # ---- 预警分析专家 ----
    "query_low_stock": "低库存预警",

    "generate_replenishment_advice": "补货建议",
    # ---- 统计分析专家 ----
    "stats_in_out_trend": "出入库趋势",
    "stats_warehouse_stock": "仓库库存分布",
    "stats_order_status": "单据状态统计",
    "stats_inventory_structure": "库存结构",
}