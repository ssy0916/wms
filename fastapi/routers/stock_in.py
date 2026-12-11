"""入库单接口：支持单号/类型/状态/仓库/往来对象/日期区间条件筛选与状态流转。"""

from fastapi import APIRouter, Body
from sqlalchemy import bindparam, text

from core.database import engine
from core.exceptions import ApiError
from core.response import fail, ok, table
from core.stock import (
    change_inventory, clean_text, exists, next_no, page_params,
    parse_ids, parse_int, row_dict,
)

router = APIRouter(prefix="/wms/stockIn", tags=["入库单"])

IN_TYPE_NAMES = {1: "采购入库", 2: "销售退货入库", 3: "调拨入库", 4: "其他入库"}
STATUS_NAMES = {0: "草稿", 1: "待审核", 2: "已审核", 3: "已入库", 4: "已取消"}

SELECT_COLUMNS = """
    si.stock_in_id AS stockInId,
    si.stock_in_no AS stockInNo,
    si.in_type AS inType,
    si.biz_id AS bizId,
    si.warehouse_id AS warehouseId,
    si.total_qty AS totalQty,
    si.status AS status,
    si.create_by AS createBy,
    DATE_FORMAT(si.create_time, '%Y-%m-%d %H:%i:%s') AS createTime,
    si.remark AS remark,
    w.warehouse_name AS warehouseName,
    COALESCE(s.supplier_name, c.customer_name) AS bizName
"""

FROM_SQL = """
    FROM stock_in si
    LEFT JOIN warehouse w ON si.warehouse_id = w.warehouse_id
    LEFT JOIN supplier s ON si.in_type = 1 AND si.biz_id = s.supplier_id
    LEFT JOIN customer c ON si.in_type = 2 AND si.biz_id = c.customer_id
"""

ITEM_COLUMNS = """
    i.item_id AS itemId,
    i.stock_in_id AS stockInId,
    i.goods_id AS goodsId,
    i.qty AS qty,
    i.price AS price,
    i.batch_no AS batchNo,
    i.production_date AS productionDate,
    i.expire_date AS expireDate,
    i.location_id AS locationId,
    g.goods_code AS goodsCode,
    g.goods_name AS goodsName,
    g.spec AS spec,
    g.unit AS unit,
    l.location_code AS locationCode
"""


def _build_where(stock_in_no, in_type, status, warehouse_id, begin_time, end_time, biz_name):
    """所有筛选条件统一在此组装，避免前端条件不生效。"""
    clauses = ["1 = 1"]
    params = {}
    if stock_in_no and str(stock_in_no).strip():
        clauses.append("si.stock_in_no LIKE :stockInNo")
        params["stockInNo"] = f"%{str(stock_in_no).strip()}%"
    valid, value = parse_int(in_type, "入库类型")
    if valid:
        clauses.append("si.in_type = :inType")
        params["inType"] = value
    valid, value = parse_int(status, "状态")
    if valid:
        clauses.append("si.status = :status")
        params["status"] = value
    valid, value = parse_int(warehouse_id, "仓库")
    if valid:
        clauses.append("si.warehouse_id = :warehouseId")
        params["warehouseId"] = value
    if begin_time and str(begin_time).strip():
        clauses.append("DATE(si.create_time) >= :beginTime")
        params["beginTime"] = str(begin_time).strip()[:10]
    if end_time and str(end_time).strip():
        clauses.append("DATE(si.create_time) <= :endTime")
        params["endTime"] = str(end_time).strip()[:10]
    if biz_name and str(biz_name).strip():
        clauses.append("(COALESCE(s.supplier_name, c.customer_name) LIKE :bizName"
                       " OR si.biz_id IN (SELECT supplier_id FROM supplier WHERE supplier_name LIKE :bizName)"
                       " OR si.biz_id IN (SELECT customer_id FROM customer WHERE customer_name LIKE :bizName))")
        params["bizName"] = f"%{str(biz_name).strip()}%"
    return " AND ".join(clauses), params


def _validate_master(data):
    valid, warehouse_id = parse_int(data.get("warehouseId"), "仓库")
    if not valid:
        return None, "请选择仓库"
    valid, in_type = parse_int(data.get("inType"), "入库类型")
    if not valid or in_type not in IN_TYPE_NAMES:
        return None, "请选择有效的入库类型"
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return None, error
    biz_id = None
    if in_type in (1, 2):
        valid, biz_id = parse_int(data.get("bizId"), "往来对象")
        if not valid:
            return None, "请选择供应商或客户"
    return {
        "warehouseId": warehouse_id,
        "inType": in_type,
        "bizId": biz_id,
        "remark": remark,
    }, None


def _validate_items(raw_items, warehouse_id):
    if not isinstance(raw_items, list) or not raw_items:
        return None, "请至少填写一条入库明细"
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
            return None, f"第{index}行：请选择上架库位"
        price = raw.get("price")
        if price not in (None, ""):
            try:
                price = float(price)
            except (TypeError, ValueError):
                return None, f"第{index}行：单价格式不正确"
        else:
            price = None
        batch_no = str(raw.get("batchNo") or "").strip()[:50]
        production_date = str(raw.get("productionDate") or "").strip()[:10] or None
        expire_date = str(raw.get("expireDate") or "").strip()[:10] or None
        items.append({
            "goodsId": goods_id, "qty": qty, "price": price, "batchNo": batch_no,
            "productionDate": production_date, "expireDate": expire_date,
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
            return "上架库位不属于所选仓库，请重新选择"
    return None


def _save_items(conn, stock_in_id, items):
    conn.execute(
        text("DELETE FROM stock_in_item WHERE stock_in_id = :id"),
        {"id": stock_in_id},
    )
    for item in items:
        conn.execute(
            text("""
                INSERT INTO stock_in_item
                    (stock_in_id, goods_id, qty, price, batch_no,
                     production_date, expire_date, location_id)
                VALUES (:sid, :goodsId, :qty, :price, :batchNo,
                        :productionDate, :expireDate, :locationId)
            """),
            {"sid": stock_in_id, **item},
        )


@router.get("/selectStockInList")
def select_stock_in_list(
    pageNum: int = 1, pageSize: int = 10,
    stockInNo: str = "", inType: str = "", status: str = "",
    warehouseId: str = "", beginTime: str = "", endTime: str = "",
    bizName: str = "",
):
    where, params = _build_where(
        stockInNo, inType, status, warehouseId, beginTime, endTime, bizName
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
                ORDER BY si.create_time DESC, si.stock_in_id DESC
                LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["inTypeName"] = IN_TYPE_NAMES.get(item["inType"], "-")
        item["statusName"] = STATUS_NAMES.get(item["status"], "-")
    return table(data, total)


@router.get("/selectStockInByStockInId/{stock_in_id}")
def select_stock_in_by_id(stock_in_id: int):
    with engine.connect() as conn:
        master = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_SQL} WHERE si.stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchone()
        if not master:
            return ok(None, "未找到该入库单")
        items = conn.execute(
            text(f"""
                SELECT {ITEM_COLUMNS}
                FROM stock_in_item i
                JOIN goods g ON i.goods_id = g.goods_id
                LEFT JOIN location l ON i.location_id = l.location_id
                WHERE i.stock_in_id = :id
                ORDER BY i.item_id ASC
            """),
            {"id": stock_in_id},
        ).fetchall()
    data = row_dict(master)
    data["itemList"] = [row_dict(row) for row in items]
    return ok(data)


@router.post("/insertStockIn")
def insert_stock_in(data: dict = Body(...)):
    master, error = _validate_master(data)
    if error:
        return fail(400, error)
    items, error = _validate_items(data.get("itemList"), master["warehouseId"])
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        no = next_no(conn, "stock_in", "stock_in_no", "RK")
        result = conn.execute(
            text("""
                INSERT INTO stock_in
                    (stock_in_no, in_type, biz_id, warehouse_id,
                     total_qty, status, create_by, remark)
                VALUES (:no, :inType, :bizId, :warehouseId,
                        :totalQty, 0, :createBy, :remark)
            """),
            {**master, "no": no, "totalQty": sum(i["qty"] for i in items),
             "createBy": str(data.get("createBy") or "admin")},
        )
        _save_items(conn, result.lastrowid, items)
    return ok(msg="新增成功")


@router.put("/updateStockIn")
def update_stock_in(data: dict = Body(...)):
    valid, stock_in_id = parse_int(data.get("stockInId"), "入库单ID")
    if not valid:
        return fail(400, "入库单ID不能为空")
    master, error = _validate_master(data)
    if error:
        return fail(400, error)
    items, error = _validate_items(data.get("itemList"), master["warehouseId"])
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT status FROM stock_in WHERE stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchone()
        if not row:
            return fail(400, "入库单不存在")
        if row[0] != 0:
            return fail(400, "只有草稿状态的入库单可以修改")
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        conn.execute(
            text("""
                UPDATE stock_in
                SET in_type = :inType, biz_id = :bizId, warehouse_id = :warehouseId,
                    total_qty = :totalQty, remark = :remark
                WHERE stock_in_id = :stockInId
            """),
            {**master, "stockInId": stock_in_id,
             "totalQty": sum(i["qty"] for i in items)},
        )
        _save_items(conn, stock_in_id, items)
    return ok(msg="修改成功")


@router.delete("/deleteStockInByStockInIds/{stock_in_ids}")
def delete_stock_in(stock_in_ids: str):
    ids = parse_ids(stock_in_ids)
    if not ids:
        return fail(400, "请选择要删除的入库单")
    with engine.begin() as conn:
        rows = conn.execute(
            text("SELECT stock_in_id, status FROM stock_in WHERE stock_in_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        ).fetchall()
        if len(rows) != len(ids):
            return fail(400, "部分入库单不存在")
        if any(row[1] != 0 for row in rows):
            return fail(400, "只有草稿状态的入库单可以删除")
        conn.execute(
            text("DELETE FROM stock_in_item WHERE stock_in_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        )
        conn.execute(
            text("DELETE FROM stock_in WHERE stock_in_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        )
    return ok(msg="删除成功")


def _change_status(stock_in_id, target, allowed, action):
    """状态流转使用条件更新 + rowcount 校验，并发重复提交只会成功一次。"""
    with engine.begin() as conn:
        result = conn.execute(
            text("""
                UPDATE stock_in SET status = :status
                WHERE stock_in_id = :id AND status IN :allowed
            """).bindparams(bindparam("allowed", expanding=True)),
            {"status": target, "id": stock_in_id, "allowed": list(allowed)},
        )
        if result.rowcount != 1:
            return fail(400, f"入库单不存在或当前状态不允许{action}")
    return ok(msg=f"{action}成功")


@router.put("/submitStockIn/{stock_in_id}")
def submit_stock_in(stock_in_id: int):
    return _change_status(stock_in_id, 1, (0,), "提交")


@router.put("/auditStockIn/{stock_in_id}")
def audit_stock_in(stock_in_id: int):
    return _change_status(stock_in_id, 2, (1,), "审核")


@router.put("/rejectStockIn/{stock_in_id}")
def reject_stock_in(stock_in_id: int):
    # 驳回：仅待审核(1)可驳回，退回草稿(0)
    return _change_status(stock_in_id, 0, (1,), "驳回")


@router.put("/cancelStockIn/{stock_in_id}")
def cancel_stock_in(stock_in_id: int):
    return _change_status(stock_in_id, 4, (0, 1, 2), "取消")


@router.put("/executeStockIn/{stock_in_id}")
def execute_stock_in(stock_in_id: int):
    """
    执行入库：FOR UPDATE 锁单 + 原子库存累加 + 条件状态更新（幂等）。
    异常一律抛出触发整体回滚，避免部分明细已入库而单据未变状态。
    """
    with engine.begin() as conn:
        master = conn.execute(
            text("""
                SELECT stock_in_no, warehouse_id, status
                FROM stock_in WHERE stock_in_id = :id FOR UPDATE
            """),
            {"id": stock_in_id},
        ).fetchone()
        if not master:
            return fail(400, "入库单不存在")
        if master[2] != 2:
            return fail(400, "只有已审核的入库单可以执行入库")
        items = conn.execute(
            text("SELECT goods_id, qty, batch_no, location_id FROM stock_in_item WHERE stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchall()
        if not items:
            return fail(400, "入库单没有明细")
        for item in items:
            success, message = change_inventory(
                conn, master[1], item[3], item[0], item[2],
                int(item[1]), 1, master[0],
            )
            if not success:
                raise ApiError(f"入库失败：{message}", 400)
        result = conn.execute(
            text("""
                UPDATE stock_in SET status = 3
                WHERE stock_in_id = :id AND status = 2
            """),
            {"id": stock_in_id},
        )
        if result.rowcount != 1:
            raise ApiError("单据状态已变更，请勿重复提交", 400)
    return ok(msg="入库成功")
