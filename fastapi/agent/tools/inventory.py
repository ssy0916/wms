"""
库存查询工具：inventory_agent 的 4 个只读数据能力。

==================== 工具在 Agent 中的作用 ====================
@tool 会把函数名、docstring 和类型注解转换成模型可见的工具 schema。模型根据这些描述选择
工具并生成参数；真正执行时由 agent/tools/__init__.py 的 guard 先鉴权，再进入本文件函数。
因此 docstring 不是普通注释，而是影响模型路由和参数生成的上下文。

==================== 数据可信与上下文控制 ====================
- 所有结果来自 SQLAlchemy 查询，禁止让模型凭空生成库存数字；
- 使用 ReadSessionLocal，连接带 PRAGMA query_only=ON，误写会被数据库拒绝；
- 每次调用自建短 Session，with 结束归还连接，不让长对话持有数据库事务；
- 返回中文 JSON，让模型直接理解“可用量”“冻结量”等业务语义；
- 流水和明细限制返回条数，避免大量数据撑爆模型上下文；
- 库存汇总基于全部命中行，展示明细最多 50 行，截断时显式提示，避免把截断列表误当全量。

==================== 库存业务口径 ====================
Inventory 是仓库 + 库位 + 商品 + 批次维度的库存行；
可用量 = 在库量 qty - 冻结量 frozen_qty；
InventoryLog 用 before_qty/change_qty/after_qty 提供可追溯变动历史。
本文件只读查询，不会直接修改库存或创建单据。
"""

# 标准库: json序列化 / 日期时间计算
import json  # 把查询到的结果序列化为中文的json文本(大模型读结构化文本时最稳的)
from datetime import datetime, timedelta

# langchain中的工具装饰器 / 查询构件
from langchain_core.tools import tool  # @tool装饰器: 把普通函数注册为大模型可以调用的工具(函数名=工具名, docstring=工具描述)
from sqlalchemy import or_, select  # or_ 拼接多条件的"或"关系 / select 构建查询语句

# 项目内: 数据库会话与相关业务实体
from core.database import ReadSessionLocal  # session工厂: 工具内自建会话查询, with结束会自动关闭
from models.wms import Area, Goods, GoodsCategory, Inventory, InventoryLog, Location, Warehouse


# 业务类型中文映射: 当查询流水时把数字编码转换成中文展示
BIZ_TYPE_LABELS = {
    1: "入库",  # biz_type=1 入库业务(RK 前缀单号)
    2: "出库",  # biz_type=2 出库业务(CK 前缀单号)
    3: "调整",  # biz_type=3 库存调整(TZ 前缀单号)
    4: "移库",  # biz_type=4 移库业务(YK 前缀单号)
    5: "盘点",  # biz_type=5 盘点业务(PD 前缀单号)
}

# 库区类型中文映射: 查询仓库结构时展示的每个库区的用途
AREA_TYPE_LABELS = {
    1: "存储区",  # area_type=1 常规存储
    2: "拣货区",  # area_type=2 出库拣货作业
    3: "暂存区",  # area_type=3 收货暂存
    4: "不合格品区",  # area_type=4 质检不合格隔离
    5: "退货区",  # area_type=5 销售退货处置
}

# 库位类型中文映射: 供后续的根据类型筛选库位时转中文
LOCATION_TYPE_LABELS = {
    1: "存储",  # location_type=1 存储位
    2: "拣货",  # location_type=2 拣货位
    3: "暂存",  # location_type=3 暂存位
    4: "不合格",  # location_type=4 不合格品位
}

@tool # 注册为一个langchain工具: 大模型依据中文注释判断何时调用本工具
def search_goods(keyword: str) -> str:
    """
    按关键词搜索商品基础信息。当用户提到商品名称、商品编码或商品分类时(如"充电器"、"GOODS021"、"手机配件"), 先用本工具找到商品及其安全库存下限。

    Args:
        keyword: 搜索关键词, 可模糊匹配商品名称、商品编码或分类名称
    """
    kw = keyword.strip()  # 去除首尾空白, 避免" 充电器 "这类带空格的输入匹配失败
    with ReadSessionLocal() as db:  # 自建会话: with代码块结束后自动close, 连接归还连接池
        rows = db.execute(  # 执行查询, 每行结果是 (Goods, GoodsCategory)元组
            select(Goods, GoodsCategory)  # 同时取商品与其所属分类的两张表的字段
            .join(GoodsCategory, Goods.category_id == GoodsCategory.category_id)  # 关联分类表: 为了拿名称分类
            .where(or_(  # 三个条件只要有一个命中就返回
                Goods.goods_name.like(f"%{kw}%"),  # 条件1: 商品名称模糊匹配
                Goods.goods_code.like(f"%{kw}%"),  # 条件2: 商品编码模糊匹配
                GoodsCategory.category_name.like(f"%{kw}%"),  # 条件3: 分类名称模糊匹配(支持"手机配件"这类词)
            ))
            .order_by(Goods.goods_id)  # 根据商品ID正序排序, 保证多次查询结果依旧稳定
        ).all()  # 一次性取回全部命中行

    if not rows:  # 如果根据关键词没有查询到对应的商品信息, 就直接返回中文说明, 便于大模型直接转告用户"没有这个商品"
        return f"未找到与[{kw}]匹配的商品"

    items = []  # 组装商品明细列表
    for g, c in rows:  # 每个商品一个字典, 键名用中文便于大模型直接理解字段含义
        items.append({
            "商品ID": g.goods_id,
            "编码": g.goods_code,
            "名称": g.goods_name,
            "分类": c.category_name,
            "规格": g.spec or "",
            "单位": g.unit or "",
            "安全库存下限": g.min_stock,
            "库存上限": g.max_stock if g.max_stock is not None else "不设上限",
        })
    return json.dumps({"商品数": len(items), "商品列表": items}, ensure_ascii=False)

@tool # 注册为一个langchain工具
def query_inventory(goods_name: str = "", warehouse_name: str = "", batch_no: str = "") -> str:
    """
    查询实时库存分布。按商品名称、仓库名称、批次号任意组合过滤（全部留空则返回全部库存）。返回每条库存所在的仓库、库位、批次、在库量、冻结量与可用量（可用量=在库量-冻结量）。

    Args:
        goods_name: 商品名称关键词(模糊匹配)，留空不过滤
        warehouse_name: 仓库名称关键词(模糊匹配)，留空不过滤
        batch_no: 批次号关键词(模糊匹配)，留空不过滤
    """
    with ReadSessionLocal() as db:  # 自建会话
        stmt = (  # 构建"库存+商品+仓库+库位"四表关联查询
            select(Inventory, Goods, Warehouse, Location)  # 一次取回库存行及三个维度的名称/编码
            .join(Goods, Inventory.goods_id == Goods.goods_id)  # 商品维: 库存表只有ID，join拿商品名称
            .join(Warehouse, Inventory.warehouse_id == Warehouse.warehouse_id)  # 仓库维: join拿仓库名称
            .join(Location, Inventory.location_id == Location.location_id)  # 库位维: join拿库位编码
            .order_by(Inventory.warehouse_id, Inventory.goods_id)  # 先根据仓库再根据商品正序排序，结果稳定
        )
        if goods_name.strip():  # 商品名称条件可选: 非空才拼接，空串表示该维度不过滤
            stmt = stmt.where(Goods.goods_name.like(f"%{goods_name.strip()}%"))  # 商品名称模糊匹配
        if warehouse_name.strip():  # 仓库名称条件可选: 非空才拼接，空串表示该维度不过滤
            stmt = stmt.where(Warehouse.warehouse_name.like(f"%{warehouse_name.strip()}%"))  # 仓库名称模糊匹配
        if batch_no.strip():  # 批次号名称条件可选: 非空才拼接，空串表示该维度不过滤
            stmt = stmt.where(Inventory.batch_no.like(f"%{batch_no.strip()}%"))  # 批次号模糊匹配
        rows = db.execute(stmt).all()  # 执行查询，每行是(库存, 商品, 仓库, 库位) 四元组

    if not rows:  # 无命中返回中文提示
        return "未查询到符合条件的库存记录"

    # 汇总基于全部命中行计算
    total_qty = sum(r[0].qty for r in rows)  # 总在库量: 累加每行库存的qty
    total_frozen = sum(r[0].frozen_qty for r in rows)  # 总冻结量: 累加每行库存的 frozen_qty
    items = [  # 组装库存明细列表
        {
            "商品": g.goods_name,  # 商品名称
            "仓库": w.warehouse_name,  # 仓库名称
            "库位": loc.location_code,  # 库位编码(如 A-01-01)
            "批次": inv.batch_no or "无批次",  # 空批次号展示为"无批次"(空串在库里表示无批次商品)
            "在库量": inv.qty,  # 该仓库+库位+批次维度上的在库数量
            "冻结量": inv.frozen_qty,  # 被冻结不可动用的数量
            "可用量": inv.qty - inv.frozen_qty,  # 可用量 = 在库量 - 冻结量(本系统核心口径)
        }
        for inv, g, w, loc in rows[:50]  # 明细最多展示前50条
    ]
    result = {
        "汇总": {
            "库存记录数": len(rows),  # 命中的库存记录条数(仓库+库位+商品+批次维度)
            "总在库量": total_qty,  # 全部命中行在库量合计
            "总冻结量": total_frozen,  # 全部命中行冻结量合计
            "总可用量": total_qty - total_frozen,  # 总可用量=在库量-冻结量
        },
        "明细": items
    }
    if len(rows) > 50:  # 明细被截断时明确告知，汇总数字仍然是全量口径不受影响
        result["提示"] = "仅展示前50条明细，汇总为全部结果"
    return json.dumps(result, ensure_ascii=False)

@tool # 注册为一个langchain工具
def query_inventory_log(goods_name: str = "", biz_no: str = "", days: int = 30) -> str:
    """
    查询库存变动流水。按商品名称(模糊)、业务单号(精确, 如 RK202610290001)、近 N 天任意组合过滤; 提供 biz_no 时按单号精确查并忽略天数限制。

    Args:
        goods_name: 商品名称关键词(模糊匹配), 留空不过滤
        biz_no: 业务单号(精确匹配), 留空则按天数范围查
        days: 查询最近多少天的流水, 默认30天
    """
    try: # 边界钳制：避免非法/超大天数导致 timedelta 溢出
        days = max(1, min(int(days), 365))
    except (TypeError, ValueError, OverflowError):
        days = 30
    with ReadSessionLocal() as db: # 自建会话
        stmt = (
            select(InventoryLog, Goods, Warehouse)
            .join(Goods, InventoryLog.goods_id == Goods.goods_id)
            .join(Warehouse, InventoryLog.warehouse_id == Warehouse.warehouse_id)
            .order_by(InventoryLog.create_time.desc()) # 根据操作时间排序, 最新的流水排在最前面
            .limit(50) # 最多返回50条, 防止返回文本时文本过长撑爆上下文
        )
        if biz_no.strip(): # 提供了单号: 按单号精确查整单流水(单号已唯一确定范围, 忽略天数限制)
            stmt = stmt.where(InventoryLog.biz_no == biz_no.strip()) # 精确匹配
        else: # 如果没有提供单号, 走时间范围过滤
            since = datetime.now() - timedelta(days=days) # 计算"近N天"的起始时间点
            stmt = stmt.where(InventoryLog.create_time >= since) # 只保留起始时间之后(包含当天)的流水
        if goods_name.strip(): # 商品名称条件可选, 并且与上面两个分支可以叠加
            stmt = stmt.where(Goods.goods_name.like(f"%{goods_name.strip()}%")) # 根据商品名称模糊筛选
        rows = db.execute(stmt).all() # 执行查询, 每行是 (流水, 商品, 仓库) 三元组

    if not rows: # 无命中返回中文提示
        return "未查询到符合条件的库存流水"

    items = [ #组装流水明细表
        {
            "时间": log.create_time.strftime("%Y-%m-%d %H:%M:%S") if log.create_time else "", # 格式化操作时间(理论上来说这个字段不会为空, 但是保证代码健壮性)
            "业务类型": BIZ_TYPE_LABELS.get(log.biz_type, str(log.biz_type)), # 数字编码转中文(1→入库...), 未知类型则还原原数字
            "单号": log.biz_no, # 业务单号(RK/CK/TZ/YK/PD 前缀 + 日期 + 流水)
            "商品": g.goods_name, # 商品名称
            "仓库": w.warehouse_name, # 仓库名称
            "批次": log.batch_no or "无批次", # 空批次号展示为"无批次"
            "变动前": log.before_qty, # 变动前数量
            "变动": f"{log.change_qty:+d}", # 变动量带符号(+100/-20), 入库正出库负一目了然
            "变动后": log.after_qty, # 变动后数量
        }
        for log, g, w in rows
    ]
    result = {"流水条数": len(items), "流水列表": items} # 条数+明细列表
    if len(items) == 50: # 恰好50条说明可能还有更多被截断, 提示收窄条件
        result["提示"] = "最多展示最近50条, 可缩小时间范围或指定单号"
    return json.dumps(result, ensure_ascii=False)

@tool # 注册为一个langchain工具
def query_warehouse_structure() -> str:
    """
    查询仓库-库区-库位层级结构。返回每个仓库的库区数量、库位数量、各库区名称及编码示例，用于回答"系统里有哪些仓库"、"仓库结构如何"等问题
    """
    with ReadSessionLocal() as db: # 一个工具调用公用一个会话
        warehouse = db.execute( # 查全部仓库, 按仓库ID升序
            select(Warehouse).order_by(Warehouse.warehouse_id)
        ).scalars().all() # .scalars(): 结果只有Warehouse一列, 直接去实体对象而非元组
        if not warehouse: # 尚未录入任何仓库数据
            return "系统中还没有仓库数据"

        result = [] # 逐仓统计库区/库位层级, 每仓一条记录
        for w in warehouse: # 外层: 遍历每个仓库
            areas = db.execute( # 查询该仓库下的全部库区
                select(Area).where(Area.warehouse_id == w.warehouse_id).order_by(Area.area_id)
            ).scalars().all()
            area_ids = [a.area_id for a in areas] # 收集本仓库的全部库区ID, 供下一步查询库位
            locations = ( # 查询该仓库(经库区间接关联)下的全部库位
                db.execute(
                    select(Location).where(Location.area_id.in_(area_ids)).order_by(Location.location_id)
                ).scalars().all()
                if area_ids else [] # 如果没有库区则库位肯定为空, 跳过查询避免in空列表
            )
            result.append({ # 每个仓库的层级汇总记录
                "仓库": f"{w.warehouse_name}({w.warehouse_code})", # 仓库名称(编码)
                "地址": w.address or "", # 仓库地址(可空字段兜底空串)
                "库区数": len(areas), # 该仓库的库区数量
                "库区明细": [ # 每个库区一行: 名称(编码/类型中文)
                    f"{a.area_name}({a.area_code}/{AREA_TYPE_LABELS.get(a.area_type, '未知')})" # 类型数字转中文, 未知类型兜底"未知"
                    for a in areas
                ],
                "库位数": len(locations), # 该仓库的库位总数
                "库位编码示例": [loc.location_code for loc in locations[:3]], # 取前 3 个库位编码作示例, 控制文本长度
            })
    return json.dumps({"仓库数": len(result), "仓库结构": result}, ensure_ascii=False)