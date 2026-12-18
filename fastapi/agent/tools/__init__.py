"""仓储多 Agent 数据工具包：统一注册业务工具，并在注册前插入强制权限 guard。

==================== 工具分层 ====================
inventory/order/warning/stats 中的原始函数只负责业务逻辑：
- 使用 SQLAlchemy 访问真实 WMS 数据；
- 校验和钳制模型生成的参数；
- 把结果整理成模型容易理解的中文 JSON 文本。

本文件不重复这些业务逻辑，而是把原始 @tool 对象包装成新的 StructuredTool：
LLM -> StructuredTool -> _guarded -> authorize_tool -> 原始 tool_obj.func。

==================== 为什么保留原 args_schema ====================
模型在调用工具前会看到工具名称、description 和参数 JSON Schema。如果包装后丢失 schema，
模型就不知道如何生成参数。StructuredTool.from_function 显式复用原工具的 name、description
和 args_schema，因此对模型暴露的能力基本不变，只在执行前增加鉴权和审计。

==================== 为什么权限判断不在 Agent Prompt 中 ====================
Prompt 中的“普通用户不能建单”只是软约束，guard 中的 authorize_tool 才是硬约束。
即使模型错误选择写工具，也会在进入数据库业务逻辑前被拦截并留下审计记录。

当前注册 16 个业务工具：INVENTORY 4、ORDER 6、WARNING 2、STATS 4。
ALL_TOOLS 主要供权限测试和静态检查使用，例如断言高风险动作没有被注册。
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
