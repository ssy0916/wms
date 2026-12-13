"""
WMS 业务表 ORM 模型（库存域：商品/分类/仓库/库区/库位/实时库存/库存流水；单据域：入库/出库/调整/移库/盘点/冻结；往来域：供应商/客户）

为仓储多Agent数据工具提供查询与代理草稿映射；
单据填写操作仅限 status=0 草稿，绝不动 inventory / inventory_log。
"""

from datetime import date, datetime  # 标准库：日期/日期时间类型注解(入库明细的生产/失效日期)
from decimal import Decimal  # 标准库：高精度小数(入库明细单价 Numeric(12,2) 的 Python 侧类型)


# 第三方：SQLAlchemy 列类型、约束/索引与 ORM 映射注解
from sqlalchemy import (
    BigInteger, CheckConstraint, Date, DateTime, Index, Integer,
    Numeric, SmallInteger, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column


# 项目内：ORM 声明基类与本地时间默认值（替代 MySQL NOW() / ON UPDATE CURRENT_TIMESTAMP）
from core.database import LOCAL_NOW, Base

# SQLite 只有 INTEGER PRIMARY KEY 才是 rowid 别名并支持自增；
# BigInteger 主键在 SQLite 下必须退化为 INTEGER，否则插入时报 NOT NULL 约束错误
_PK_TYPE = BigInteger().with_variant(Integer, "sqlite")


class Goods(Base):
    """商品（Agent 各查询工具的入口维度，含安全库存上下限）"""
    __tablename__ = "goods"
    __table_args__ = (
        UniqueConstraint("goods_code", name="uk_goods_code"),
        Index("idx_goods_category", "category_id"),
    )

    goods_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 商品ID
    goods_code: Mapped[str] = mapped_column(String(50))  # 商品编码(全局唯一)
    goods_name: Mapped[str] = mapped_column(String(100))  # 商品名称
    category_id: Mapped[int] = mapped_column(BigInteger)  # 商品分类ID(关联goods_category.category_id)
    spec: Mapped[str | None] = mapped_column(String(100), default=None)  # 规格型号
    unit: Mapped[str | None] = mapped_column(String(20), default=None)  # 基本单位(个/条/盒/米...)
    min_stock: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 安全库存下限(低库存预警依据)
    max_stock: Mapped[int | None] = mapped_column(Integer, default=None)  # 库存上限(NULL=不设上限)
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class GoodsCategory(Base):
    """商品分类（parent_id 两级树形结构，0=顶级分类）"""
    __tablename__ = "goods_category"

    category_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 分类ID
    parent_id: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")  # 父分类ID(0=顶级分类)
    category_name: Mapped[str] = mapped_column(String(100))  # 分类名称
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 显示排序
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class Warehouse(Base):
    """仓库（库区/库位的顶层归属）"""
    __tablename__ = "warehouse"
    __table_args__ = (
        UniqueConstraint("warehouse_code", name="uk_warehouse_code"),
    )

    warehouse_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 仓库ID
    warehouse_code: Mapped[str] = mapped_column(String(50))  # 仓库编码(全局唯一)
    warehouse_name: Mapped[str] = mapped_column(String(100))  # 仓库名称
    address: Mapped[str | None] = mapped_column(String(255), default=None)  # 仓库地址
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class Area(Base):
    """库区（仓库下的分区，area_type 区分存储/拣货/暂存等）"""
    __tablename__ = "area"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "area_code", name="uk_area_code"),
    )

    area_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 库区ID
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 所属仓库ID
    area_code: Mapped[str] = mapped_column(String(50))  # 库区编码(仓库内唯一)
    area_name: Mapped[str] = mapped_column(String(100))  # 库区名称
    area_type: Mapped[int] = mapped_column(SmallInteger)  # 库区类型(1存储 2拣货 3暂存 4不合格 5退货)
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class Location(Base):
    """库位（库区下的最小存储单元，库存/单据落到库位粒度）"""
    __tablename__ = "location"
    __table_args__ = (
        UniqueConstraint("area_id", "location_code", name="uk_location_code"),
    )

    location_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 库位ID
    area_id: Mapped[int] = mapped_column(BigInteger)  # 所属库区ID
    location_code: Mapped[str] = mapped_column(String(50))  # 库位编码(库区内唯一)
    location_type: Mapped[int] = mapped_column(SmallInteger)  # 库位类型(1存储 2拣货 3暂存 4不合格)
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class Inventory(Base):
    """实时库存（Agent 库存查询主表，只读；由单据流程维护，禁止直接改写）"""
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "location_id", "goods_id", "batch_no", name="uk_inv"),
        Index("idx_inv_goods", "goods_id"),
        CheckConstraint("qty >= 0", name="chk_inv_qty_nonneg"),
        CheckConstraint("frozen_qty >= 0", name="chk_inv_frozen_nonneg"),
        CheckConstraint("frozen_qty <= qty", name="chk_inv_frozen_le_qty"),
    )

    inventory_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 库存ID
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID
    location_id: Mapped[int] = mapped_column(BigInteger)  # 库位ID
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号(无批次商品存空串)
    qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 在库数量
    frozen_qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 冻结数量(可用数量=qty-frozen_qty)
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    update_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW, onupdate=LOCAL_NOW)  # 最后变动时间(原生 SQL 在 core/stock.py 显式维护，ORM 走 onupdate)


class InventoryLog(Base):
    """库存流水（每次库存变动一行的只读审计轨迹）"""
    __tablename__ = "inventory_log"
    __table_args__ = (
        Index("idx_log_goods_time", "goods_id", "create_time"),
        Index("idx_log_wh_goods_time", "warehouse_id", "goods_id", "create_time"),
        Index("idx_log_biz_no", "biz_no"),
        CheckConstraint("before_qty >= 0", name="chk_log_before_nonneg"),
        CheckConstraint("after_qty >= 0", name="chk_log_after_nonneg"),
    )

    log_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 流水ID
    biz_type: Mapped[int] = mapped_column(SmallInteger)  # 业务类型(1入库 2出库 3调整 4移库 5盘点)
    biz_no: Mapped[str] = mapped_column(String(50))  # 业务单号(如 RK202610290001)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID
    location_id: Mapped[int] = mapped_column(BigInteger)  # 库位ID
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号
    before_qty: Mapped[int] = mapped_column(Integer)  # 变动前数量
    change_qty: Mapped[int] = mapped_column(Integer)  # 变动数量(入库正 出库负)
    after_qty: Mapped[int] = mapped_column(Integer)  # 变动后数量
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 操作时间


class Supplier(Base):
    """供应商（采购入库的往来对象，stock_in.biz_id 指向本表）"""
    __tablename__ = "supplier"
    __table_args__ = (
        UniqueConstraint("supplier_code", name="uk_supplier_code"),
    )

    supplier_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 供应商ID
    supplier_code: Mapped[str] = mapped_column(String(50))  # 供应商编码(全局唯一)
    supplier_name: Mapped[str] = mapped_column(String(100))  # 供应商名称
    contact: Mapped[str | None] = mapped_column(String(50), default=None)  # 联系人
    phone: Mapped[str | None] = mapped_column(String(20), default=None)  # 联系电话
    address: Mapped[str | None] = mapped_column(String(255), default=None)  # 地址
    status: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")  # 状态(0停用 1启用)
    create_by: Mapped[str | None] = mapped_column(String(50), default=None)  # 创建者
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    update_by: Mapped[str | None] = mapped_column(String(50), default=None)  # 更新者
    update_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 更新时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class Customer(Base):
    """客户（销售出库的往来对象，stock_out.biz_id 指向本表）"""
    __tablename__ = "customer"

    customer_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 客户ID
    customer_name: Mapped[str] = mapped_column(String(100))  # 客户名称
    contact: Mapped[str | None] = mapped_column(String(50), default=None)  # 联系人
    phone: Mapped[str | None] = mapped_column(String(20), default=None)  # 联系电话
    address: Mapped[str | None] = mapped_column(String(255), default=None)  # 地址
    create_by: Mapped[str | None] = mapped_column(String(50), default=None)  # 创建者
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class StockIn(Base):
    """入库单（Agent 只能填写 status=0 草稿，审核/入库后不可改）"""
    __tablename__ = "stock_in"
    __table_args__ = (
        UniqueConstraint("stock_in_no", name="uk_stock_in_no"),
        UniqueConstraint("request_id", name="uk_stock_in_request_id"),
        Index("idx_stock_in_warehouse", "warehouse_id"),
        Index("idx_stock_in_status", "status"),
    )

    stock_in_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 入库单ID
    stock_in_no: Mapped[str] = mapped_column(String(50))  # 入库单号(RK+日期+4位流水)
    in_type: Mapped[int] = mapped_column(Integer)  # 入库类型(1采购 2销售退货 3调拨 4其他)
    biz_id: Mapped[int | None] = mapped_column(BigInteger, default=None)  # 往来对象ID(采购=供应商ID，退货=客户ID)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID
    total_qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 总数量(明细汇总)
    status: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # 状态(0草稿 1待审核 2已审核 3已入库 4已取消)
    create_by: Mapped[str | None] = mapped_column(String(64), default=None)  # 制单人
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注
    request_id: Mapped[str | None] = mapped_column(String(64), default=None)  # 幂等请求ID(唯一)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 乐观锁版本号


class StockInItem(Base):
    """入库单明细（含单价与生产/失效日期，供临期预警与批次追溯）"""
    __tablename__ = "stock_in_item"

    item_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 明细ID
    stock_in_id: Mapped[int] = mapped_column(BigInteger)  # 入库单ID(关联stock_in.stock_in_id)
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    qty: Mapped[int] = mapped_column(Integer)  # 入库数量
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)  # 单价(选填)
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号(选填，未填存空串)
    production_date: Mapped[date | None] = mapped_column(Date, default=None)  # 生产日期(选填)
    expire_date: Mapped[date | None] = mapped_column(Date, default=None)  # 失效日期(选填)
    location_id: Mapped[int] = mapped_column(BigInteger)  # 上架库位ID


class StockOut(Base):
    """出库单（Agent 只能填写 status=0 草稿，审核/出库后不可改）"""
    __tablename__ = "stock_out"
    __table_args__ = (
        UniqueConstraint("stock_out_no", name="uk_stock_out_no"),
        UniqueConstraint("request_id", name="uk_stock_out_request_id"),
        Index("idx_stock_out_warehouse", "warehouse_id"),
        Index("idx_stock_out_status", "status"),
    )

    stock_out_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 出库单ID(自增)
    stock_out_no: Mapped[str] = mapped_column(String(50))  # 出库单号(CK+yyyyMMdd+4位流水，全局唯一)
    out_type: Mapped[int] = mapped_column(Integer)  # 出库类型(1销售出库 2调拨出库 3报废出库 4其他出库)
    customer_id: Mapped[int | None] = mapped_column(BigInteger, default=None)  # 客户ID(销售出库必填，其余类型NULL)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID(整单共用一个仓库)
    total_qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 总数量(明细汇总)
    status: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # 状态(0草稿 1待审核 2已审核 3已出库 4已取消)
    create_by: Mapped[str | None] = mapped_column(String(64), default=None)  # 制单人
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间(库端默认)
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注
    request_id: Mapped[str | None] = mapped_column(String(64), default=None)  # 幂等请求ID(唯一)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 乐观锁版本号


class StockOutItem(Base):
    """出库单明细（每行从指定拣货库位出指定商品/批次的计划）"""
    __tablename__ = "stock_out_item"

    item_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 明细ID(自增)
    stock_out_id: Mapped[int] = mapped_column(BigInteger)  # 出库单ID(关联stock_out)
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID(关联goods)
    qty: Mapped[int] = mapped_column(Integer)  # 出库数量
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号(选填，未填存空串)
    location_id: Mapped[int] = mapped_column(BigInteger)  # 拣货库位ID(关联location)


class StockMove(Base):
    """移库单（无明细表，单行即一条移库指令：源库位 → 目标库位）"""
    __tablename__ = "stock_move"
    __table_args__ = (
        UniqueConstraint("move_no", name="uk_move_no"),
        Index("idx_move_goods", "goods_id"),
    )

    move_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 移库单ID(自增)
    move_no: Mapped[str] = mapped_column(String(50))  # 移库单号(YK+yyyyMMdd+4位流水，全局唯一)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID(移库不跨仓)
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号(空串=无批次商品)
    from_location_id: Mapped[int] = mapped_column(BigInteger)  # 源库位ID
    to_location_id: Mapped[int] = mapped_column(BigInteger)  # 目标库位ID
    qty: Mapped[int] = mapped_column(Integer)  # 移库数量(整数)
    create_by: Mapped[str | None] = mapped_column(String(64), default=None)  # 操作人
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间(库端默认)
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class StockAdjust(Base):
    """库存调整单（盘点差异/损益调整，直接改写库存需走审核流程）"""
    __tablename__ = "stock_adjust"
    __table_args__ = (
        UniqueConstraint("adjust_no", name="uk_adjust_no"),
        Index("idx_adjust_goods", "goods_id"),
    )

    adjust_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 调整单ID
    adjust_no: Mapped[str] = mapped_column(String(50))  # 调整单号(TZ+日期+4位流水)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID
    location_id: Mapped[int] = mapped_column(BigInteger)  # 库位ID
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号
    before_qty: Mapped[int] = mapped_column(Integer)  # 调整前数量
    change_qty: Mapped[int] = mapped_column(Integer)  # 变动数量(可正可负)
    after_qty: Mapped[int] = mapped_column(Integer)  # 调整后数量
    reason: Mapped[str] = mapped_column(String(200))  # 调整原因
    create_by: Mapped[str | None] = mapped_column(String(64), default=None)  # 操作人
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 操作时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class StockCheck(Base):
    """盘点单（主表；创建时按范围固化库存快照到 stock_check_item）"""
    __tablename__ = "stock_check"
    __table_args__ = (
        UniqueConstraint("check_no", name="uk_check_no"),
        Index("idx_check_warehouse", "warehouse_id"),
        Index("idx_check_status", "status"),
    )

    check_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 盘点单ID(自增)
    check_no: Mapped[str] = mapped_column(String(50))  # 盘点单号(PD+yyyyMMdd+4位流水，全局唯一)
    scope: Mapped[int] = mapped_column(SmallInteger)  # 盘点范围(1全仓 2按库区 3按商品分类 4按指定商品)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID
    area_id: Mapped[int | None] = mapped_column(BigInteger, default=None)  # 库区ID(scope=2时必填，其余NULL)
    category_id: Mapped[int | None] = mapped_column(BigInteger, default=None)  # 商品分类ID(scope=3时必填，其余NULL)
    goods_ids: Mapped[str | None] = mapped_column(String(1000), default=None)  # 指定商品ID集合(scope=4时必填，逗号分隔)
    total_items: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 盘点明细条数(快照时固化)
    status: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # 状态(0待盘点 1盘点中 2待审核 3已完成 4已取消)
    create_by: Mapped[str | None] = mapped_column(String(50), default=None)  # 制单人
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 创建时间(库端默认)
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class StockCheckItem(Base):
    """盘点单明细（创建时的库存快照，实盘后回填实际数量与差异）"""
    __tablename__ = "stock_check_item"

    item_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 明细ID(自增)
    check_id: Mapped[int] = mapped_column(BigInteger)  # 盘点单ID(关联stock_check)
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    location_id: Mapped[int] = mapped_column(BigInteger)  # 库位ID
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号(空串=无批次商品)
    book_qty: Mapped[int] = mapped_column(Integer)  # 账面数量(快照固化)
    actual_qty: Mapped[int | None] = mapped_column(Integer, default=None)  # 实盘数量(未录入为NULL)
    diff_qty: Mapped[int | None] = mapped_column(Integer, default=None)  # 差异数量(实盘-账面，提交时计算)


class StockFreeze(Base):
    """库存冻结记录（无明细表，单行即一条冻结指令，解冻累计满额自动翻状态）"""
    __tablename__ = "stock_freeze"
    __table_args__ = (
        UniqueConstraint("freeze_no", name="uk_freeze_no"),
        Index("idx_freeze_goods", "goods_id"),
        Index("idx_freeze_warehouse", "warehouse_id"),
    )

    freeze_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)  # 冻结单ID(自增)
    freeze_no: Mapped[str] = mapped_column(String(50))  # 冻结单号(DJ+yyyyMMdd+4位流水，全局唯一)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)  # 仓库ID
    location_id: Mapped[int] = mapped_column(BigInteger)  # 库位ID
    goods_id: Mapped[int] = mapped_column(BigInteger)  # 商品ID
    batch_no: Mapped[str] = mapped_column(String(50), default="", server_default="")  # 批次号(与inventory表约定一致)
    qty: Mapped[int] = mapped_column(Integer)  # 冻结数量(正数)
    unfreeze_qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 累计已解冻数量(0<=unfreeze_qty<=qty)
    freeze_type: Mapped[int] = mapped_column(SmallInteger)  # 冻结类型(1质量存疑 2客诉 3待报废 4其他)
    reason: Mapped[str | None] = mapped_column(String(500), default=None)  # 冻结原因说明
    status: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # 状态(0冻结中 1已解冻)
    unfreeze_by: Mapped[str | None] = mapped_column(String(50), default=None)  # 解冻人(最后一次解冻)
    unfreeze_time: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # 解冻时间(最后一次解冻)
    create_by: Mapped[str | None] = mapped_column(String(50), default=None)  # 冻结人
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)  # 冻结时间
    remark: Mapped[str | None] = mapped_column(String(500), default=None)  # 备注


class IdempotencyRecord(Base):
    """请求幂等记录：request_id 数据库唯一，事务内保存首次结果。"""
    __tablename__ = "idempotency_record"
    __table_args__ = (
        UniqueConstraint("request_id", name="uk_idempotency_request_id"),
        Index("idx_idem_actor_scope", "actor_id", "scope"),
    )

    idem_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[int] = mapped_column(BigInteger)
    request_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")  # 0处理中 1成功 2业务失败
    response_json: Mapped[str | None] = mapped_column(Text, default=None)
    resource_type: Mapped[str | None] = mapped_column(String(32), default=None)
    resource_id: Mapped[int | None] = mapped_column(BigInteger, default=None)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)
    update_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)


class DocumentOperationLog(Base):
    """单据操作记录：状态流转、版本变化、请求来源的 append-only 审计。"""
    __tablename__ = "document_operation_log"
    __table_args__ = (
        Index("idx_doc_op_doc", "document_type", "document_id"),
        Index("idx_doc_op_request", "request_id"),
    )

    operation_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)
    document_type: Mapped[str] = mapped_column(String(32))
    document_id: Mapped[int] = mapped_column(BigInteger)
    document_no: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(32))
    from_status: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    to_status: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    version_before: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    version_after: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    actor_id: Mapped[int | None] = mapped_column(BigInteger, default=None)
    actor_name: Mapped[str | None] = mapped_column(String(64), default=None)
    request_id: Mapped[str | None] = mapped_column(String(64), default=None)
    detail: Mapped[str | None] = mapped_column(String(500), default=None)
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)


class WarehouseInventory(Base):
    """仓库级库存真相：warehouse_id + goods_id 唯一，统一报表/汇总/导出口径。"""
    __tablename__ = "warehouse_inventory"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "goods_id", name="uk_wh_goods"),
        CheckConstraint("qty >= 0", name="chk_wh_inv_qty_nonneg"),
        CheckConstraint("frozen_qty >= 0", name="chk_wh_inv_frozen_nonneg"),
        CheckConstraint("frozen_qty <= qty", name="chk_wh_inv_frozen_le_qty"),
    )

    warehouse_inventory_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)
    warehouse_id: Mapped[int] = mapped_column(BigInteger)
    goods_id: Mapped[int] = mapped_column(BigInteger)
    qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    frozen_qty: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    update_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)


class MaterialAlias(Base):
    """物料别名/规格映射：图片识别与语音录入的归一化依据。"""
    __tablename__ = "material_alias"
    __table_args__ = (
        UniqueConstraint("goods_id", "normalized_name", name="uk_material_alias_norm"),
        Index("idx_alias_norm", "normalized_name"),
    )

    alias_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)
    goods_id: Mapped[int] = mapped_column(BigInteger)
    alias_name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(32), default="manual", server_default="manual")
    create_by: Mapped[str | None] = mapped_column(String(64), default=None)
    create_time: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)


class AiToolAudit(Base):
    """AI 工具调用审计：记录真实用户身份、能力、判定与请求来源。"""
    __tablename__ = "ai_tool_audit"
    __table_args__ = (
        Index("idx_ai_audit_user_time", "user_id", "created_at"),
    )

    audit_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, default=None)
    username: Mapped[str | None] = mapped_column(String(64), default=None)
    session_id: Mapped[str | None] = mapped_column(String(64), default=None)
    tool_name: Mapped[str] = mapped_column(String(64))
    capability: Mapped[str] = mapped_column(String(64))
    risk_level: Mapped[str] = mapped_column(String(16))
    allowed: Mapped[int] = mapped_column(SmallInteger)
    reason: Mapped[str | None] = mapped_column(String(255), default=None)
    request_id: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)


class AiConfirmation(Base):
    """AI 低置信度人工确认令牌：按用户隔离，一次性使用。"""
    __tablename__ = "ai_confirmation"
    __table_args__ = (
        UniqueConstraint("confirm_token", name="uk_ai_confirm_token"),
    )

    confirm_id: Mapped[int] = mapped_column(_PK_TYPE, primary_key=True, autoincrement=True)
    confirm_token: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[int] = mapped_column(BigInteger)
    session_id: Mapped[str | None] = mapped_column(String(64), default=None)
    capability: Mapped[str] = mapped_column(String(64))
    payload_hash: Mapped[str] = mapped_column(String(64))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), default=0, server_default="0")
    status: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=LOCAL_NOW)
