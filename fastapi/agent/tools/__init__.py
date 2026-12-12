"""仓储多 Agent 数据工具包（全部经权限矩阵包装）。

原始工具只负责业务查询/建草稿；包装层在工具执行前校验真实用户身份、
能力矩阵与人工确认状态，并写调用审计。
"""

from langchain_core.tools import StructuredTool  # type: ignore

from agent.permissions import authorize_tool
from agent.tools.inventory import (
    query_inventory, query_inventory_log, query_warehouse_structure, search_goods,
)
from agent.tools.order import (
    create_stock_in_draft, create_stock_out_draft, get_order_detail,
    query_other_orders, query_stock_in, query_stock_out,
)
from agent.tools.stats import (
    stats_in_out_trend, stats_inventory_structure, stats_order_status, stats_warehouse_stock,
)
from agent.tools.warning import generate_replenishment_advice, query_low_stock


def guard(tool_obj) -> StructuredTool:
    """保留原工具 schema，仅在执行前插入权限校验与审计。"""

    def _guarded(*args, **kwargs):
        authorize_tool(tool_obj.name)
        return tool_obj.func(*args, **kwargs)

    return StructuredTool.from_function(
        func=_guarded,
        name=tool_obj.name,
        description=tool_obj.description,
        args_schema=tool_obj.args_schema,
    )


INVENTORY_TOOLS = [
    guard(search_goods), guard(query_inventory),
    guard(query_inventory_log), guard(query_warehouse_structure),
]
ORDER_TOOLS = [
    guard(query_stock_in), guard(query_stock_out), guard(query_other_orders),
    guard(get_order_detail), guard(create_stock_in_draft), guard(create_stock_out_draft),
]
WARNING_TOOLS = [guard(query_low_stock), guard(generate_replenishment_advice)]
STATS_TOOLS = [
    guard(stats_in_out_trend), guard(stats_warehouse_stock),
    guard(stats_order_status), guard(stats_inventory_structure),
]

ALL_TOOLS = INVENTORY_TOOLS + ORDER_TOOLS + WARNING_TOOLS + STATS_TOOLS
