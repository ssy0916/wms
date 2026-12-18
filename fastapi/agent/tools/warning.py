"""
预警分析工具：analysis_agent 的 2 个只读能力——低库存查询与补货建议。

==================== 规则计算与 LLM 的分工 ====================
低库存判断、库存缺口、目标补货量和历史供应商选择都由确定性的 SQL/Python 规则计算；
LLM 负责理解用户问题、选择工具以及把结构化结果整理成自然语言。这样比让模型心算库存
或凭经验编供应商更可验证，也方便针对业务口径写测试。

==================== 统计口径 ====================
- 按商品汇总全部仓库、库位和批次的在库量，与 goods.min_stock 比较；
- outerjoin 保证从未产生库存行的商品也能以 0 参与低库存判断；
- 补货目标：配置 max_stock 时补到上限，否则以 2 倍安全下限作为演示策略；
- 推荐供应商：该商品最近一次未取消采购入库单对应的供应商；
- 返回列表限量，控制工具结果对上下文的占用。

这些规则是可解释的示例业务策略，不等于经过需求方验证的采购优化算法。生产系统还需
考虑在途库存、已下单未到货、采购周期、最小起订量、需求预测和冻结库存等因素。

工具名与 registry.TOOL_LABELS 对应，供 SSE 时间线显示中文动作；统一 guard 负责鉴权，
ReadSessionLocal 负责数据库层只读约束。
"""
# 标准库: JSON 序列化 / 日期计算
import json                                        # 把查询结果序列化为中文 JSON 文本(LLM 读结构化文本最稳)
from datetime import date, timedelta                # 临期预警的"今天/截止日"与剩余天数计算

# 第三方: LangChain 工具装饰器 / SQLAlchemy 查询构件
from langchain_core.tools import tool               # @tool 装饰器: 把普通函数注册为 LLM 可调用的工具(函数即工具)
from sqlalchemy import and_, func, select           # select 构建查询 / and_ 组合条件 / func 聚合(SUM/COALESCE)

# 项目内: 数据库会话工厂 / WMS 库存域表单据域表模型
from core.database import ReadSessionLocal              # Session 工厂: 工具内自建会话查库, with 结束自动关闭, 连接归还连接池
from models.wms import Goods, Inventory, StockIn, StockInItem, Supplier  # 商品/库存/入库单/入库单明细/供应商


@tool  # 注册为 LangChain 工具: LLM 依据中文 docstring 判断何时调用本工具
def query_low_stock() -> str:
    """查询低库存预警。按商品汇总全部仓库的在库数量，与商品安全库存下限比较，列出低于安全线的商品。"""
    with ReadSessionLocal() as db:  # 自建会话: with 代码块结束自动 close，连接归还连接池
        total_qty = func.coalesce(func.sum(Inventory.qty), 0)              # 按商品汇总全仓库在库量
        total_frozen = func.coalesce(func.sum(Inventory.frozen_qty), 0)    # 按商品汇总冻结量
        rows = db.execute(  # 执行聚合查询，每行结果是 (Goods, 在库合计, 冻结合计) 三元组
            select(Goods, total_qty, total_frozen)  # 一次取回商品与其全仓库存汇总
            .outerjoin(Inventory, Inventory.goods_id == Goods.goods_id)  # outerjoin: 从未有过库存记录的商品也参与比较(SUM 为 NULL 经 coalesce 归 0)
            .group_by(Goods.goods_id)   # 按商品分组聚合(跨仓库/库位/批次合并)
            .having(total_qty < Goods.min_stock)  # 聚合后过滤: 当前量低于安全下限(下限为 0 的商品天然不入选)
            .order_by((Goods.min_stock - total_qty).desc())  # 按缺口降序: 缺口最大的商品排最前
            .limit(50)  # 上限 50 条，控制返回文本长度
        ).all()

        if not rows:  # 空结果返回中文说明，便于 LLM 直接转告用户"库存都很健康"
            return "当前没有低于安全库存下限的商品。"

        items = [  # 组装低库存清单
            {
                "商品": g.goods_name,               # 商品名称
                "编码": g.goods_code,               # 商品编码
                "单位": g.unit or "",               # 基本单位(可空字段兜底空串)
                "当前库存": int(qty),               # 全仓在库量合计
                "安全下限": g.min_stock,            # 安全库存下限(比较基准)
                "缺口": g.min_stock - int(qty),     # 缺口 = 安全下限 - 当前库存(需补货的数量)
                "冻结量": int(frozen),              # 冻结量(其中不可动用的部分，可用量比在库量更少)
            }
            for g, qty, frozen in rows  # 行数据已在 SQL 层 limit(50) 控制，此处无需再截断
        ]
        return json.dumps(obj={"低库存商品数": len(items), "低库存列表": items}, ensure_ascii=False)  # 条数+列表，中文 JSON 文本返回给 LLM


@tool  # 注册为 LangChain 工具 新'
def generate_replenishment_advice() -> str:
    """生成低库存商品补货建议。综合低库存商品与历史采购供应商给出建议：建议补货量按"补到目标库存"计算——设了库存上限的商品补到上限，未设上限的补到 2 倍安全下限；推荐供应商取该商品最近一次未取消采购入库单的供应商。"""
    with ReadSessionLocal() as db:  # 一个工具调用共用一个会话(返商品查供应商不必重开会话)
        total_qty = func.coalesce(func.sum(Inventory.qty), 0)  # 按商品汇总在库量(与低库存预警口径)
        low_rows = db.execute(  # 先查出低库存商品(聚合逻辑与 query_low_stock 一致)
            select(Goods, total_qty)  # 一次取回商品与其全仓库存汇总
            .outerjoin(Inventory, Inventory.goods_id == Goods.goods_id)  # outerjoin: 从未入库的商品也参与比较
            .group_by(Goods.goods_id)  # 按商品分组聚合
            .having(total_qty < Goods.min_stock)  # 聚合后过滤: 当前量低于安全下限
            .order_by((Goods.min_stock - total_qty).desc())  # 按缺口降序: 最紧急的商品排最前
            .limit(20)  # 建议列表上限 20 条，控制返回文本长度
        ).all()
        if not low_rows:  # 无低库存商品: 补货建议无从谈起，提前返回
            return "当前没有低于安全库存的商品，暂无需补货。"

        items = []  # 逐商品组装补货建议
        for g, qty in low_rows:  # 外层: 遍历每个低库存商品
            cur = int(qty)  # 当前全仓在库量
            has_cap = g.max_stock is not None  # 是否设置了库存上限
            target = g.max_stock if has_cap else g.min_stock * 2  # 补货目标库存: 有上限补到上限，无上限补到 2 倍安全下限
            suggest = max(target - cur, 1)  # 建议补货量 = 目标库存 - 当前库存，至少为 1(防止上限配置异常时出现 0/负数)
            sup = db.execute(  # 查该商品最近一次未取消的采购入库单的供应商
                select(Supplier)  # 只取供应商这一张表
                .join(StockIn, and_(StockIn.in_type == 1, StockIn.biz_id == Supplier.supplier_id))  # 采购入库单(in_type=1)的 biz_id 指向供应商
                .join(StockInItem, StockInItem.stock_in_id == StockIn.stock_in_id)  # 经入库明细定位"单据里含该商品"
                .where(StockInItem.goods_id == g.goods_id, StockIn.status != 4)  # 明筛该商品且单据未取消
                .order_by(StockIn.create_time.desc())  # 按入库时间倒序: 最近一次供货关系排最前
                .limit(1)  # 只取最近一家
            ).scalars().first()  # .scalars().first(): 单实体查询取第一条(无历史采购返回 None)
            items.append({  # 一条商品的完整补货建议
                "商品": g.goods_name,                    # 商品名称
                "当前库存": cur,                         # 全仓在库量合计
                "安全下限": g.min_stock,                 # 安全库存下限
                "缺口": g.min_stock - cur,               # 缺口 = 安全下限 - 当前库存
                "建议补货量": suggest,                   # 补到目标库存所需的数量
                "补货目标": "库存上限(target)" if has_cap else "2倍安全下限(target)",  # 说明目标值口径(含具体数值?)
                "推荐供应商": sup.supplier_name if sup else "无历史采购记录，请人工指定",  # 最近供货的供应商，无历史记录时提示需人工指定
                "联系电话": (sup.phone or "") if sup else "",  # 供应商联系电话(可空字段兜底空串)
            })
        return json.dumps(obj={"低库存商品数": len(items), "补货建议": items}, ensure_ascii=False)  # 条数+建议列表，中文 JSON 文本返回给 LLM
