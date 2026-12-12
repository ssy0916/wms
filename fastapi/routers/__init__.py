"""路由汇总：新增模块只需在此加入 ALL_ROUTERS，main.py 无需改动。"""

from . import agent, auth, index
from .area import router as area_router
from .category import router as category_router
from .customer import router as customer_router
from .goods import router as goods_router
from .location import router as location_router
from .supplier import router as supplier_router
from .warehouse import router as warehouse_router
from .stock_in import router as stock_in_router
from .stock_out import router as stock_out_router
from .inventory import router as inventory_router
from .stats import router as stats_router
from .menu import router as menu_router
from .stock_freeze import router as stock_freeze_router
from .document import router as document_router

ALL_ROUTERS = [
    index.router,
    auth.router,
    supplier_router,
    customer_router,
    category_router,
    goods_router,
    warehouse_router,
    area_router,
    location_router,
    stock_in_router,
    stock_out_router,
    inventory_router,
    stats_router,
    menu_router,
    stock_freeze_router,
    agent.router,
    document_router,
]
