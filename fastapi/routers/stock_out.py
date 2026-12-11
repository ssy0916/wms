"""出库单接口：条件筛选、明细管理、状态流转与出库扣减库存。"""

from fastapi import APIRouter, Body
from sqlalchemy import bindparam, text

from core.database import engine
from core.response import fail, ok, table
from core.stock import (
    change_inventory, clean_text, exists, next_no, page_params,
    parse_ids, parse_int, row_dict,
)

router = APIRouter(prefix="/wms/stockOut", tags=["出库单"])

OUT_TYPE_NAMES = {1: "销售出库", 2: "调拨出库", 3: "报废出库", 4: "其他出库"}
STATUS_NAMES = {0: "草稿", 1: "待审核", 2: "已审核", 3: "已出库", 4: "已取消"}

SELECT_COLUMNS = """
    so.stock_out_id AS stockOutId,
    so.stock_out_no AS stockOutNo,
    so.out_type AS outType,
    so.customer_id AS customerId,
    so.warehouse_id AS warehouseId,
    so.total_qty AS totalQty,
    so.status AS status,
    so.create_by AS createBy,
    DATE_FORMAT(so.create_time, '%Y-%m-%d %H:%i:%s') AS createTime,
    so.remark AS remark,
    w.warehouse_name AS warehouseName,
    c.customer_name AS customerName
"""

FROM_SQL = """
    FROM stock_out so
    LEFT JOIN warehouse w ON so.warehouse_id = w.warehouse_id
    LEFT JOIN customer c ON so.out_type = 1 AND so.customer_id = c.customer_id
"""

ITEM_COLUMNS = """
    i.item_id AS itemId,
    i.stock_out_id AS stockOutId,
    i.goods_id AS goodsId,
    i.qty AS qty,
    i.batch_no AS batchNo,
    i.location_id AS locationId,
    g.goods_code AS goodsCode,
    g.goods_name AS goodsName,
    g.spec AS spec,
    g.unit AS unit,
    l.location_code AS locationCode
"""


def _build_where(stock_out_no, out_type, status, warehouse_id, begin_time, end_time, customer_name):
    clauses = ["1 = 1"]
    params = {}
    if stock_out_no and str(stock_out_no).strip():
        clauses.append("so.stock_out_no LIKE :stockOutNo")
        params["stockOutNo"] = f"%{str(stock_out_no).strip()}%"
    valid, value = parse_int(out_type, "出库类型")
    if valid:
        clauses.append("so.out_type = :outType")
        params["outType"] = value
    valid, value = parse_int(status, "状态")
    if valid:
        clauses.append("so.status = :status")
        params["status"] = value
    valid, value = parse_int(warehouse_id, "仓库")
    if valid:
        clauses.append("so.warehouse_id = :warehouseId")
        params["warehouseId"] = value
    if begin_time and str(begin_time).strip():
        clauses.append("DATE(so.create_time) >= :beginTime")
        params["beginTime"] = str(begin_time).strip()[:10]
    if end_time and str(end_time).strip():
        clauses.append("DATE(so.create_time) <= :endTime")
        params["endTime"] = str(end_time).strip()[:10]
    if customer_name and str(customer_name).strip():
        clauses.append("c.customer_name LIKE :customerName")
        params["customerName"] = f"%{str(customer_name).strip()}%"
    return " AND ".join(clauses), params


def _validate_master(data):
    valid, warehouse_id = parse_int(data.get("warehouseId"), "仓库")
    if not valid:
        return None, "请选择仓库"
    valid, out_type = parse_int(data.get("outType"), "出库类型")
    if not valid or out_type not in OUT_TYPE_NAMES:
        return None, "请选择有效的出库类型"
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return None, error
    customer_id = None
    if out_type == 1:
        valid, customer_id = parse_int(data.get("customerId"), "客户")
        if not valid:
            return None, "请选择客户"
    return {
        "warehouseId": warehouse_id, "outType": out_type,
        "customerId": customer_id, "remark": remark,
    }, None


def _validate_items(raw_items):
    if not isinstance(raw_items, list) or not raw_items:
        return None, "请至少填写一条出库明细"
    items = []
    for index, raw in enumerate(raw_items, start=1):
        valid, goods_id = parse_int(raw.get("goodsId"), "商品")
        if not valid:
            return None, f"第{index}行：请选择商品"
        valid, qty = parse_int(raw.get("qty"), "数量")
        if not valid or qty <= 0:
            return None, f"第{index}行：数量必须为正整数"
        valid, location_id = parse_int(raw.get("locationId"), "库位")
        if not valid:
            return None, f"第{index}行：请选择出库库位"
        items.append({
            "goodsId": goods_id, "qty": qty,
            "batchNo": str(raw.get("batchNo") or "").strip()[:50],
            "locationId": location_id,
        })
    return items, None


def _check_items(conn, items, warehouse_id):
    for item in items:
        if not exists(conn, "goods", "goods_id", item["goodsId"]):
            return f"商品ID {item['goodsId']} 不存在"
        location = conn.execute(
            text("""
                SELECT a.warehouse_id FROM location l
                JOIN area a ON l.area_id = a.area_id
                WHERE l.location_id = :id
            """),
            {"id": item["locationId"]},
        ).fetchone()
        if not location or location[0] != warehouse_id:
            return "出库库位不属于所选仓库，请重新选择"
    return None


def _save_items(conn, stock_out_id, items):
    conn.execute(
        text("DELETE FROM stock_out_item WHERE stock_out_id = :id"),
        {"id": stock_out_id},
    )
    for item in items:
        conn.execute(
            text("""
                INSERT INTO stock_out_item
                    (stock_out_id, goods_id, qty, batch_no, location_id)
                VALUES (:sid, :goodsId, :qty, :batchNo, :locationId)
            """),
            {"sid": stock_out_id, **item},
        )


@router.get("/selectStockOutList")
def select_stock_out_list(
    pageNum: int = 1, pageSize: int = 10,
    stockOutNo: str = "", outType: str = "", status: str = "",
    warehouseId: str = "", beginTime: str = "", endTime: str = "",
    customerName: str = "",
):
    where, params = _build_where(
        stockOutNo, outType, status, warehouseId, beginTime, endTime, customerName
    )
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {FROM_SQL} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {SELECT_COLUMNS} {FROM_SQL}
                WHERE {where}
                ORDER BY so.create_time DESC, so.stock_out_id DESC
                LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["outTypeName"] = OUT_TYPE_NAMES.get(item["outType"], "-")
        item["statusName"] = STATUS_NAMES.get(item["status"], "-")
    return table(data, total)


@router.get("/selectStockOutByStockOutId/{stock_out_id}")
def select_stock_out_by_id(stock_out_id: int):
    with engine.connect() as conn:
        master = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_SQL} WHERE so.stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not master:
            return ok(None, "未找到该出库单")
        items = conn.execute(
            text(f"""
                SELECT {ITEM_COLUMNS}
                FROM stock_out_item i
                JOIN goods g ON i.goods_id = g.goods_id
                LEFT JOIN location l ON i.location_id = l.location_id
                WHERE i.stock_out_id = :id
                ORDER BY i.item_id ASC
            """),
            {"id": stock_out_id},
        ).fetchall()
    data = row_dict(master)
    data["itemList"] = [row_dict(row) for row in items]
    return ok(data)


@router.post("/insertStockOut")
def insert_stock_out(data: dict = Body(...)):
    master, error = _validate_master(data)
    if error:
        return fail(400, error)
    items, error = _validate_items(data.get("itemList"))
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        no = next_no(conn, "stock_out", "stock_out_no", "CK")
        result = conn.execute(
            text("""
                INSERT INTO stock_out
                    (stock_out_no, out_type, customer_id, warehouse_id,
                     total_qty, status, create_by, remark)
                VALUES (:no, :outType, :customerId, :warehouseId,
                        :totalQty, 0, :createBy, :remark)
            """),
            {**master, "no": no, "totalQty": sum(i["qty"] for i in items),
             "createBy": str(data.get("createBy") or "admin")},
        )
        _save_items(conn, result.lastrowid, items)
    return ok(msg="新增成功")


@router.put("/updateStockOut")
def update_stock_out(data: dict = Body(...)):
    valid, stock_out_id = parse_int(data.get("stockOutId"), "出库单ID")
    if not valid:
        return fail(400, "出库单ID不能为空")
    master, error = _validate_master(data)
    if error:
        return fail(400, error)
    items, error = _validate_items(data.get("itemList"))
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT status FROM stock_out WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not row:
            return fail(400, "出库单不存在")
        if row[0] != 0:
            return fail(400, "只有草稿状态的出库单可以修改")
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        conn.execute(
            text("""
                UPDATE stock_out
                SET out_type = :outType, customer_id = :customerId, warehouse_id = :warehouseId,
                    total_qty = :totalQty, remark = :remark
                WHERE stock_out_id = :stockOutId
            """),
            {**master, "stockOutId": stock_out_id,
             "totalQty": sum(i["qty"] for i in items)},
        )
        _save_items(conn, stock_out_id, items)
    return ok(msg="修改成功")


@router.delete("/deleteStockOutByStockOutIds/{stock_out_ids}")
def delete_stock_out(stock_out_ids: str):
    ids = parse_ids(stock_out_ids)
    if not ids:
        return fail(400, "请选择要删除的出库单")
    with engine.begin() as conn:
        rows = conn.execute(
            text("SELECT stock_out_id, status FROM stock_out WHERE stock_out_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        ).fetchall()
        if len(rows) != len(ids):
            return fail(400, "部分出库单不存在")
        if any(row[1] != 0 for row in rows):
            return fail(400, "只有草稿状态的出库单可以删除")
        for table_name, column in (("stock_out_item", "stock_out_id"), ("stock_out", "stock_out_id")):
            conn.execute(
                text(f"DELETE FROM {table_name} WHERE {column} IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"ids": ids},
            )
    return ok(msg="删除成功")


def _change_status(stock_out_id, target, allowed, action):
    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT status FROM stock_out WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not row:
            return fail(400, "出库单不存在")
        if row[0] not in allowed:
            return fail(400, f"当前状态不允许{action}")
        conn.execute(
            text("UPDATE stock_out SET status = :status WHERE stock_out_id = :id"),
            {"status": target, "id": stock_out_id},
        )
    return ok(msg=f"{action}成功")


@router.put("/submitStockOut/{stock_out_id}")
def submit_stock_out(stock_out_id: int):
    return _change_status(stock_out_id, 1, (0,), "提交")


@router.put("/auditStockOut/{stock_out_id}")
def audit_stock_out(stock_out_id: int):
    return _change_status(stock_out_id, 2, (1,), "审核")


@router.put("/cancelStockOut/{stock_out_id}")
def cancel_stock_out(stock_out_id: int):
    return _change_status(stock_out_id, 4, (0, 1, 2), "取消")


@router.put("/executeStockOut/{stock_out_id}")
def execute_stock_out(stock_out_id: int):
    with engine.begin() as conn:
        master = conn.execute(
            text("SELECT stock_out_id, stock_out_no, warehouse_id, status FROM stock_out WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not master:
            return fail(400, "出库单不存在")
        if master[3] != 2:
            return fail(400, "只有已审核的出库单可以执行出库")
        items = conn.execute(
            text("SELECT goods_id, qty, batch_no, location_id FROM stock_out_item WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchall()
        if not items:
            return fail(400, "出库单没有明细")
        # 先整体校验库存，避免部分扣减后发现库存不足
        for item in items:
            params = {"w": master[2], "l": item[3], "g": item[0], "b": item[2] or ""}
            qty = conn.execute(
                text("""
                    SELECT qty FROM inventory
                    WHERE warehouse_id = :w AND location_id = :l
                      AND goods_id = :g AND batch_no = :b
                """),
                params,
            ).scalar()
            if (qty or 0) < int(item[1]):
                return fail(400, "库存不足，无法完成出库")
        for item in items:
            success, message = change_inventory(
                conn, master[2], item[3], item[0], item[2],
                -int(item[1]), 2, master[1],
            )
            if not success:
                return fail(400, f"出库失败：{message}")
        conn.execute(
            text("UPDATE stock_out SET status = 3 WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        )
    return ok(msg="出库成功")
