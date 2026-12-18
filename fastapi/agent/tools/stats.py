"""
统计分析工具：stats_agent 的 4 个只读聚合能力。

==================== 为什么把统计放在数据库聚合 ====================
出入库趋势、仓库库存分布、单据状态和库存结构都尽量通过 GROUP BY、SUM、COUNT 在数据库
完成聚合，再把有限结果交给模型。相比把全部原始流水塞进 Prompt，这种方式更准确、更省
Token，也更符合 Context Engineering 的“只给模型完成总结所需的信息”。

==================== 业务口径必须明确 ====================
- 出入库趋势只统计流水 biz_type=1/2，出库负数取绝对值；移库、调整、盘点不混入该口径；
- 仓库分布中的可用量 = 在库量 - 冻结量，库位动用率只统计 qty>0 的库位；
- 单据状态按六类单据各自的状态映射解释，不能假设所有单据共用一套状态机；
- 库存结构按商品分类汇总并计算占比；
- 无流水日期当前不会自动补 0，模型不应把“没有返回日期”解释成已查询到 0。

==================== 工程细节 ====================
状态中文映射复用 order.py，避免多处定义造成口径漂移；ORDER_TYPE_OPTIONS 用注册表把类型
标识映射到 ORM 模型和状态字典。所有工具走 ReadSessionLocal，执行前由统一 guard 鉴权，
结果以中文 JSON 返回给专家整理。
"""
# 标准库: JSON 序列化 / 日期时间计算
import json                                        # 把查询结果序列化为中文 JSON 文本(LLM 读结构化文本最稳)
from datetime import datetime, timedelta            # 计算出库趋势"近 N 天"的时间下界

# 第三方: LangChain 工具装饰器 / SQLAlchemy 查询构件
from langchain_core.tools import tool               # @tool 装饰器: 把普通函数注册为 LLM 可调用的工具(函数名=工具名，docstring=工具描述)
from sqlalchemy import case, func, select           # select 构建查询 / case 条件聚合(入库出库拆分) / func 聚合(SUM/COUNT/DATE/COALESCE)

# 项目内: 数据库会话工厂 / WMS 库存域/单据域表模型
from core.database import ReadSessionLocal              # Session 工厂: 工具内自建会话查库，with 结束自动关闭
from models.wms import (                            # 四个统计工具涉及表的 ORM 映射
    Area, Goods, GoodsCategory, Inventory, InventoryLog, Location, Warehouse,
    StockAdjust, StockCheck, StockFreeze, StockIn, StockMove, StockOut,
)

# 复用单据工具已定义的六类状态中文映射(各类单据状态枚举不同; 单一来源避免两处口径不一致)
from agent.tools.order import (
    ADJUST_STATUS_LABELS, CHECK_STATUS_LABELS, FREEZE_STATUS_LABELS,
    IN_STATUS_LABELS, MOVE_STATUS_LABELS, OUT_STATUS_LABELS,
)

# 六类单据注册表: 类型标识 -> (ORM 模型, 状态中文映射, 类型中文名), 供 stats_order_status 按参数查表取用
ORDER_TYPE_OPTIONS = {
    "stock_in": (StockIn, IN_STATUS_LABELS, "入库单"),         # 入库单(0草稿 1待审核 2已审核 3已入库 4已取消)
    "stock_out": (StockOut, OUT_STATUS_LABELS, "出库单"),      # 出库单(0草稿 1待审核 2已审核 3已出库 4已取消)
    "stock_move": (StockMove, MOVE_STATUS_LABELS, "移库单"),   # 移库单(0待移库 1已完成 2已取消)
    "stock_adjust": (StockAdjust, ADJUST_STATUS_LABELS, "调整单"),  # 调整单(0草稿 1待审核 2已审核 3已执行 4已取消)
    "stock_check": (StockCheck, CHECK_STATUS_LABELS, "盘点单"),     # 盘点单(0待盘点 1盘点中 2待审核 3已完成 4已取消)
    "stock_freeze": (StockFreeze, FREEZE_STATUS_LABELS, "冻结单"),  # 冻结单(0冻结中 1已解冻)
}


@tool  # 注册为 LangChain 工具
def stats_in_out_trend(days: int = 30) -> str:
    """统计近期出入库趋势。按日汇总库存流水，返回每天入库总量与出库总量(入库=采购/退货等增加，出库=销售/报损等减少)及净变动，用于分析近期仓库吞吐量与业务活跃度。用户问"近N天出入库趋势/每天出入库量"时调用。

    Args:
        days: 统计最近多少天，默认 30 天，上限 90 天
    """
    days = max(1, min(days, 90))  # 边界钳制: 至少 1 天、至多 90 天，防 LLM 传值过大导致返回文本过长
    since = datetime.now() - timedelta(days=days)  # 时间下界: 只统计近 N 天内的流水
    with ReadSessionLocal() as db:  # 自建会话: with 代码块结束自动 close，连接归还连接池
        day = func.date(InventoryLog.create_time)  # 按操作时间取日期(datetime -> date)，作为逐日分组键
        in_qty = func.sum(case((InventoryLog.biz_type == 1, InventoryLog.change_qty), else_=0))  # 入库量: 入库流水 biz_type==1 为正，直接求和
        out_qty = func.sum(case((InventoryLog.biz_type == 2, func.abs(InventoryLog.change_qty)), else_=0))  # 出库量: 出库流水 biz_type==2 为负，取绝对值后求和
        rows = db.execute(  # 执行聚合查询，每行结果是 (日期, 入库量, 出库量)
            select(day, in_qty, out_qty)
            .where(InventoryLog.biz_type.in_([1, 2]), InventoryLog.create_time >= since)  # 只计入入库(1)/出库(2)；移库一进一出相抵、调整/盘点属修正，均不进趋势口径
            .group_by(day)  # 按日期分组(一天一行)
            .order_by(day)  # 按日期升序: 从早到晚自然排列
        ).all()

        if not rows:  # 空结果返回中文说明(带时间范围)，便于 LLM 复述查询口径
            return f"最近 {days} 天内没有出入库流水记录。"

        total_in = sum(int(q_in) for _, q_in, _ in rows)  # 总入库量: 逐日入库量累加
        total_out = sum(int(q_out) for _, _, q_out in rows)  # 总出库量: 逐日出库量累加
        items = [  # 组装逐日趋势序列(无流水日不补 0)
            {
                "日期": str(d),       # 日期(YYYY-MM-DD)
                "入库量": int(q_in),  # 当日入库增加总量
                "出库量": int(q_out), # 当日出库减少总量(绝对值)
            }
            for d, q_in, q_out in rows  # 行数据已在 SQL 层按日期分组，此处无需再聚合
        ]
        return json.dumps(obj={  # "汇总+逐日"两层结构: LLM 先看汇总即可回答总量类问题，逐日数据用于描述趋势
            "时间范围": f"最近{days}天",
            "汇总": {"总入库量": total_in, "总出库量": total_out, "净变动": total_in - total_out},  # 净变动=总入库-总出库(正数净流入)
            "逐日趋势": items,
        }, ensure_ascii=False)  # 中文 JSON 文本返回给 LLM


@tool  # 注册为 LangChain 工具
def stats_warehouse_stock() -> str:
    """统计各仓库存分布。返回每个仓库的库存总量、冻结合计、可用量、库位数、动用库位数与库位动用率，用于分析各仓缺货与空间利用情况。用户问"库存分布在哪些仓库/哪个仓库货最多/仓库利用率"时调用。"""
    with ReadSessionLocal() as db:  # 一个工具调用共用一个会话(三套查询不再重复开关会话)
        warehouses = db.execute(  # 查询1: 全部仓库(按ID排序保证口径完整)
            select(Warehouse).order_by(Warehouse.warehouse_id)
        ).scalars().all()  # .scalars(): 结果只有 Warehouse 一列，直接取 ORM 对象而非元组
        stock_map = {  # 查询2: 按仓库聚合库存 -> {仓库ID: (库存量, 冻结合计, 动用库位数)}
            wid: (int(qty), int(frozen), int(used))
            for wid, qty, frozen, used in db.execute(
                select(
                    Inventory.warehouse_id,                                          # 仓库维度分组键
                    func.coalesce(func.sum(Inventory.qty), 0),                       # 该仓在库量合计
                    func.coalesce(func.sum(Inventory.frozen_qty), 0),                # 该仓冻结合计
                    func.count(func.distinct(case((Inventory.qty > 0, Inventory.location_id)))),  # 动用库位数 = 有在库量(qty>0)的 distinct 库位数(case 不满足返回 NULL, COUNT 不计)
                ).group_by(Inventory.warehouse_id)  # 按仓库分组聚合
            ).all()
        }
        loc_map = {  # 查询3: 按仓库库位数(Location 表无 warehouse_id, 经库区层级下钻) -> {仓库ID: 库位数}
            wid: int(cnt)
            for wid, cnt in db.execute(
                select(Area.warehouse_id, func.count(Location.location_id))  # 库区维度统计其下库位
                .join(Location, Location.area_id == Area.area_id)  # join 库位表拿到库区的库位数
                .group_by(Area.warehouse_id)  # 再按仓库归并(库区隶属仓库)
            ).all()
        }

        if not warehouses:  # 尚未录入任何仓库
            return "系统中还没有仓库数据。"

        items = []  # Python 侧按仓库合并三套查询结果(缺数按 0 兜底)
        for w in warehouses:  # 遍历每个仓库组装分布记录
            qty, frozen, used = stock_map.get(w.warehouse_id, (0, 0, 0))  # 该仓库三元组(无库存记录初始化全 0)
            total_loc = loc_map.get(w.warehouse_id, 0)  # 该仓库库位总数(无库位初始化 0)
            items.append({
                "仓库": f"{w.warehouse_name}({w.warehouse_code})",  # 仓库名称(编码)
                "库存总量": qty,         # 该仓在库量合计
                "冻结合计": frozen,      # 该仓冻结合计
                "可用量": qty - frozen,  # 可用量 = 库存量 - 冻结量(本系统核心口径)
                "库位总数": total_loc,   # 该仓库位总数
                "动用库位数": used,      # 当前有货的库位数
                "库位动用率": f"{used / total_loc * 100:.1f}%" if total_loc else "-",  # 动用率 = 动用/总数(1位小数)；无库位显示"-"
            })
        items.sort(key=lambda x: x["库存总量"], reverse=True)  # 按库存总量降序: 货量最多的仓库排最前
        return json.dumps(obj={"仓库数": len(items), "仓库库存分布": items}, ensure_ascii=False)  # 仓库总数+分布列表，中文 JSON 返回


@tool  # 注册为 LangChain 工具
def stats_order_status(order_type: str) -> str:
    """统计某类单据的状态分布。按指定单据类型分组统计各状态单数，帮助 LLM 回答"待审核的单据有多少/单据处理进度如何"等问题，用于了解业务量和处理效率。用户问"某类单据状态分布/待审核有多少单"时调用。

    Args:
        order_type: 单据类型标识，可选: stock_in=入库单、stock_out=出库单、stock_move=移库单、stock_adjust=调整单、stock_check=盘点单、stock_freeze=冻结单
    """
    key = order_type.strip()  # 去首尾空白，防 LLM 传带空格匹配失败
    if key not in ORDER_TYPE_OPTIONS:  # 未登记的类型标识: 返回全部可选值，引导 LLM 换正确标识重试
        opts = "、".join(f"{k}({v[2]})" for k, v in ORDER_TYPE_OPTIONS.items())  # 拼成 "stock_in(入库单)、stock_out(出库单)..." 提示
        return f"未识别的单据类型 {order_type}，可选值: {opts}。"

    model, status_labels, type_name = ORDER_TYPE_OPTIONS[key]  # 查表取出该类型的 ORM 模型/状态映射/类型中文名
    status_col = getattr(model, "status", None)  # 兜底: 项目 schema 中 StockMove/StockAdjust 无 status 字段
    if status_col is None:  # 该表无状态列时无法分组统计，给出说明而非抛异常
        return f"{type_name}在当前表结构中没有状态字段，无法统计状态分布。"

    with ReadSessionLocal() as db:  # 自建会话
        rows = db.execute(  # 按状态分组计数，每行是 (状态码，单数)
            select(status_col, func.count()).group_by(status_col).order_by(status_col)  # 按状态码升序，与流程顺序一致
        ).all()

        count_map = {int(s): int(c) for s, c in rows}  # 转 {状态码: 单数} 映射，便于下面按数字序逐个取数
        total = sum(count_map.values())  # 单据总数 = 各状态单数之和
        if total == 0:  # 该类型还没有任何单据
            return f"系统中暂无{type_name}记录。"

        items = [  # 组装状态分布(0 单的状态也全量列出，让 LLM 看到完整流程节点而非只报有数的)
            {"状态": status_labels.get(s, f"未知状态{s}"), "单数": count_map.get(s, 0)}  # 未知状态码兜底"未知状态N"标注
            for s in sorted(status_labels)  # 按状态码升序: 草稿->待审核->...->已取消的流程顺序
        ]
        return json.dumps(obj={"单据类型": type_name, "单据总数": total, "状态分布": items}, ensure_ascii=False)  # 类型+总数+分布，中文 JSON 返回


@tool  # 注册为 LangChain 工具
def stats_inventory_structure() -> str:
    """统计库存结构分布。按商品分类汇总当前库存总量并计算占比，用于分析库存集中在哪些品类、结构是否均衡。用户问"库存结构/哪类商品库存最多/各分类库存占比"时调用。"""
    with ReadSessionLocal() as db:  # 自建会话
        stock_qty = func.coalesce(func.sum(Inventory.qty), 0)  # 分类库存量合计(无库存记录的分类兜底为 0)
        rows = db.execute(  # 执行聚合查询，每行结果是 (GoodsCategory, 分类库存量)
            select(GoodsCategory, stock_qty)
            .outerjoin(Goods, Goods.category_id == GoodsCategory.category_id)  # outerjoin: 名下无商品的分类也参与(量 0)
            .outerjoin(Inventory, Inventory.goods_id == Goods.goods_id)  # outerjoin: 从未有库存的商品也参与(SUM 为 NULL 经 coalesce 归 0)
            .group_by(GoodsCategory.category_id)  # 按分类分组聚合
            .order_by(stock_qty.desc())  # 按库存量降序: 库存最集中的分类排最前
        ).all()

        total = sum(int(qty) for _, qty in rows)  # 总库存量 = 全部分类库存量累加(占比的分母)
        if total == 0:  # 全仓零库存: 结构分析无从谈起，提前返回
            return "当前各分类均无库存。"

        items = [  # 组装结构列表(分类数量按场景很小，无需截断)
            {
                "分类": c.category_name,  # 分类名称
                "库存量": int(qty),       # 该分类下全部商品的在库量合计
                "占比": f"{int(qty) / total * 100:.1f}%",  # 占库存比例(1位小数)
            }
            for c, qty in rows  # 已按库存量降序
        ]
        return json.dumps({"总库存量": total, "分类数": len(items), "库存结构": items}, ensure_ascii=False)  # 总量+分类数+结构，中文 JSON 返回
