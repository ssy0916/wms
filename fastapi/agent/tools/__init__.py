"""
仓储多 Agent 数据工具包
"""

from agent.tools.inventory import (
    search_goods, query_inventory, query_inventory_log, query_warehouse_structure
)
from agent.tools.order import (
    query_stock_in, query_stock_out, query_other_orders, get_order_detail, create_stock_in_draft, create_stock_out_draft
)
from agent.tools.warning import (
    query_low_stock, generate_replenishment_advice
)
from agent.tools.stats import (
    stats_in_out_trend, stats_warehouse_stock, stats_order_status, stats_inventory_structure
)


# 库存查询专家工具组
INVENTORY_TOOLS = [search_goods, query_inventory, query_inventory_log, query_warehouse_structure]
# 单据管理专家工具组(order_agent 专用，含本功能唯一的两个写操作)
ORDER_TOOLS = [query_stock_in, query_stock_out, query_other_orders, get_order_detail, create_stock_in_draft, create_stock_out_draft]
# 预警分析专家工具组(analysis_agent 专用)
WARNING_TOOLS = [query_low_stock, generate_replenishment_advice]
# 统计分析专家工具组(stats_agent 专用)
STATS_TOOLS = [stats_in_out_trend, stats_warehouse_stock, stats_order_status, stats_inventory_structure]