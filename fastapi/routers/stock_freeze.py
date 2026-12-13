"""库存冻结接口（对齐 Java StockFreezeController 四个接口）。

冻结立即累加 inventory.frozen_qty，解冻支持多次部分解冻；
冻结/解冻不改变在库数量、不写库存流水，历史由 stock_freeze 表记录。
"""

from datetime import datetime

from fastapi import APIRouter, Body
from sqlalchemy import text

from core.database import engine, read_engine
from core.exceptions import ApiError
from core.response import fail, ok, table
from core.stock import clean_text, exists, next_no, parse_int, row_dict

router = APIRouter(prefix="/wms/stockFreeze", tags=["库存冻结"])

FREEZE_COLUMNS = """
    sf.freeze_id AS freezeId,
    sf.freeze_no AS freezeNo,
    sf.warehouse_id AS warehouseId,
    sf.location_id AS locationId,
    sf.goods_id AS goodsId,
    sf.batch_no AS batchNo,
    sf.qty,
    sf.unfreeze_qty AS unfreezeQty,
    sf.freeze_type AS freezeType,
    sf.reason,
    sf.status,
    sf.unfreeze_by AS unfreezeBy,
    strftime('%Y-%m-%d %H:%M:%S', sf.unfreeze_time) AS unfreezeTime,
    sf.create_by AS createBy,
    strftime('%Y-%m-%d %H:%M:%S', sf.create_time) AS createTime,
    sf.remark,
    w.warehouse_name AS warehouseName,
    l.location_code AS locationCode,
    g.goods_code AS goodsCode,
    g.goods_name AS goodsName
"""

FROM_JOIN = """
    FROM stock_freeze sf
    LEFT JOIN warehouse w ON sf.warehouse_id = w.warehouse_id
    LEFT JOIN location l ON sf.location_id = l.location_id
    LEFT JOIN goods g ON sf.goods_id = g.goods_id
"""

FREEZE_TYPE_NAMES = {1: "质量存疑", 2: "客诉", 3: "待报废", 4: "其他"}


def _check_location(conn, location_id, warehouse_id):
    row = conn.execute(
        text("""
            SELECT a.warehouse_id FROM location l
            JOIN area a ON l.area_id = a.area_id
            WHERE l.location_id = :id
        """),
        {"id": location_id},
    ).fetchone()
    return bool(row and row[0] == warehouse_id)


def _get_inventory(conn, warehouse_id, location_id, goods_id, batch_no):
    return conn.execute(
        text("""
            SELECT inventory_id, qty, frozen_qty FROM inventory
            WHERE warehouse_id = :w AND location_id = :l
              AND goods_id = :g AND batch_no = :b
        """),
        {"w": warehouse_id, "l": location_id, "g": goods_id, "b": batch_no or ""},
    ).fetchone()


@router.get("/selectStockFreezeList")
def select_stock_freeze_list(
    pageNum: int = 1,
    pageSize: int = 10,
    freezeNo: str = "",
    status: str = "",
    warehouseId: str = "",
    goodsKeyword: str = "",
    beginTime: str = "",
    endTime: str = "",
):
    clauses = ["1 = 1"]
    params = {}
    if freezeNo and freezeNo.strip():
        clauses.append("sf.freeze_no LIKE :freezeNo")
        params["freezeNo"] = f"%{freezeNo.strip()}%"
    if str(status).strip():
        clauses.append("sf.status = :status")
        params["status"] = int(status)
    if str(warehouseId).strip():
        clauses.append("sf.warehouse_id = :warehouseId")
        params["warehouseId"] = int(warehouseId)
    if goodsKeyword and goodsKeyword.strip():
        clauses.append("(g.goods_code LIKE :kw OR g.goods_name LIKE :kw)")
        params["kw"] = f"%{goodsKeyword.strip()}%"
    if beginTime and beginTime.strip():
        clauses.append("sf.create_time >= :begin")
        params["begin"] = f"{beginTime.strip()} 00:00:00"
    if endTime and endTime.strip():
        clauses.append("sf.create_time <= :end")
        params["end"] = f"{endTime.strip()} 23:59:59"
    where = " AND ".join(clauses)
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    params.update({"offset": offset, "limit": max(pageSize, 1)})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {FROM_JOIN} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"SELECT {FREEZE_COLUMNS} {FROM_JOIN} WHERE {where} "
                 f"ORDER BY sf.create_time DESC, sf.freeze_id DESC LIMIT :offset, :limit"),
            params,
        ).fetchall()
    return table([row_dict(r) for r in rows], total)


@router.get("/selectStockFreezeByFreezeId/{freeze_id}")
def select_stock_freeze_by_id(freeze_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {FREEZE_COLUMNS} {FROM_JOIN} WHERE sf.freeze_id = :id"),
            {"id": freeze_id},
        ).fetchone()
    return ok(row_dict(row) if row else None)


@router.post("/insertStockFreeze")
def insert_stock_freeze(data: dict = Body(...)):
    valid, warehouse_id = parse_int(data.get("warehouseId"), "仓库")
    if not valid:
        return fail(400, "请选择仓库")
    valid, location_id = parse_int(data.get("locationId"), "库位")
    if not valid:
        return fail(400, "请选择库位")
    valid, goods_id = parse_int(data.get("goodsId"), "商品")
    if not valid:
        return fail(400, "请选择商品")
    valid, qty = parse_int(data.get("qty"), "冻结数量")
    if not valid or qty <= 0:
        return fail(400, "冻结数量必须为大于0的整数")
    valid, freeze_type = parse_int(data.get("freezeType"), "冻结类型")
    if not valid or freeze_type not in FREEZE_TYPE_NAMES:
        return fail(400, "冻结类型不合法")

    batch_no = str(data.get("batchNo") or "").strip()[:50]
    reason, error = clean_text(data.get("reason"), "冻结原因说明", 500)
    if error:
        return fail(400, error)
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return fail(400, error)

    with engine.begin() as conn:
        if not exists(conn, "warehouse", "warehouse_id", warehouse_id):
            return fail(400, "仓库不存在，请重新选择")
        goods = conn.execute(
            text("SELECT goods_name FROM goods WHERE goods_id = :id"), {"id": goods_id}
        ).fetchone()
        if not goods:
            return fail(400, "商品不存在，请重新选择")
        if not _check_location(conn, location_id, warehouse_id):
            return fail(400, "库位不属于所选仓库")

        inv = _get_inventory(conn, warehouse_id, location_id, goods_id, batch_no)
        if not inv:
            return fail(400, "该仓库、库位、商品和批次下没有库存记录")
        db_qty = int(inv[1] or 0)
        frozen_qty = int(inv[2] or 0)
        if qty > db_qty - frozen_qty:
            return fail(400, f"冻结数量不能超过当前可用数量{db_qty - frozen_qty}")

        # 原子条件更新：并发冻结不会突破可用库存，也不会让 frozen_qty > qty
        result = conn.execute(
            text("""
                UPDATE inventory SET frozen_qty = frozen_qty + :qty
                WHERE warehouse_id = :w AND location_id = :l AND goods_id = :g AND batch_no = :b
                  AND qty - frozen_qty >= :qty
            """),
            {"qty": qty, "w": warehouse_id, "l": location_id,
             "g": goods_id, "b": batch_no or ""},
        )
        if result.rowcount != 1:
            return fail(400, "可用库存不足，冻结失败")
        freeze_no = next_no(conn, "stock_freeze", "freeze_no", "DJ")
        conn.execute(
            text("""
                INSERT INTO stock_freeze
                    (freeze_no, warehouse_id, location_id, goods_id, batch_no, qty,
                     unfreeze_qty, freeze_type, reason, status, create_by, remark)
                VALUES
                    (:freezeNo, :w, :l, :g, :b, :qty,
                     0, :freezeType, :reason, 0, :operator, :remark)
            """),
            {"freezeNo": freeze_no, "w": warehouse_id, "l": location_id, "g": goods_id,
             "b": batch_no, "qty": qty, "freezeType": freeze_type, "reason": reason,
             "operator": str(data.get("createBy") or "admin"), "remark": remark},
        )
    return ok(msg="冻结成功")


@router.put("/unfreezeStockFreeze")
def unfreeze_stock_freeze(data: dict = Body(...)):
    valid, freeze_id = parse_int(data.get("freezeId"), "冻结单ID")
    if not valid:
        return fail(400, "冻结单ID不能为空")
    valid, this_qty = parse_int(data.get("thisUnfreezeQty"), "本次解冻数量")
    if not valid or this_qty <= 0:
        return fail(400, "本次解冻数量必须为大于0的整数")

    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT * FROM stock_freeze WHERE freeze_id = :id"), {"id": freeze_id}
        ).fetchone()
        if not row:
            return fail(400, "冻结记录不存在或已被删除")
        fr = row_dict(row)
        if int(fr["status"] or 0) == 1:
            return fail(400, "该冻结记录已全部解冻，请勿重复操作")
        qty = int(fr["qty"] or 0)
        already = int(fr["unfreeze_qty"] or 0)
        remaining = qty - already
        if this_qty > remaining:
            return fail(400, f"本次解冻数量不能超过剩余冻结数量{remaining}")

        warehouse_id, location_id = fr["warehouse_id"], fr["location_id"]
        goods_id, batch_no = fr["goods_id"], fr["batch_no"]
        inv = _get_inventory(conn, warehouse_id, location_id, goods_id, batch_no)
        if not inv:
            return fail(400, "冻结维度对应的库存记录不存在")
        result = conn.execute(
            text("""
                UPDATE inventory SET frozen_qty = frozen_qty - :qty
                WHERE warehouse_id = :w AND location_id = :l AND goods_id = :g AND batch_no = :b
                  AND frozen_qty >= :qty
            """),
            {"qty": this_qty, "w": warehouse_id, "l": location_id,
             "g": goods_id, "b": batch_no or ""},
        )
        if result.rowcount != 1:
            return fail(400, "库存冻结数量不足，数据可能异常")

        total_unfreeze = already + this_qty
        status = 1 if total_unfreeze == qty else 0
        result = conn.execute(
            text("""
                UPDATE stock_freeze
                SET unfreeze_qty = :total, status = :status,
                    unfreeze_by = :operator, unfreeze_time = :now
                WHERE freeze_id = :id AND status = 0 AND qty - unfreeze_qty >= :qty
            """),
            {"qty": this_qty, "total": total_unfreeze, "status": status,
             "operator": str(data.get("unfreezeBy") or "admin"),
             "now": datetime.now(), "id": freeze_id},
        )
        if result.rowcount != 1:
            raise ApiError("冻结记录状态已变更，请勿重复提交", 409)  # 回滚已扣减的 frozen_qty
    return ok(msg="解冻成功")
