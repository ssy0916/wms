"""出库单接口：筛选、明细、状态流转与出库扣减。

增强：request_id 幂等（数据库唯一约束 + 事务）、version 乐观锁、
状态机约束与 append-only 操作记录。
"""

from fastapi import APIRouter, Body, Request
from sqlalchemy import bindparam, text

from core.audit import log_document_operation
from core.database import engine, read_engine
from core.deps import LoginUserDep
from core.exceptions import ApiError
from core.idempotency import pick_request_id, pick_version, run_idempotent
from core.response import fail, ok, table
from core.stock import (
    clean_text, exists, next_no, page_params, parse_ids, parse_int, row_dict,
)
from core.stock_service import issue_stock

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
    so.version AS version,
    so.request_id AS requestId,
    so.create_by AS createBy,
    strftime('%Y-%m-%d %H:%M:%S', so.create_time) AS createTime,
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


def _actor_name(login_user) -> str:
    return (
        (getattr(login_user, "user", None) and getattr(login_user.user, "userName", None))
        or getattr(login_user, "userName", None)
        or "admin"
    )


def _build_where(stock_out_no, out_type, status, warehouse_id, begin_time, end_time, customer_name):
    clauses, params = ["1 = 1"], {}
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
        if not isinstance(raw, dict):
            return None, f"第{index}行：明细格式不正确"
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
            text("SELECT a.warehouse_id FROM location l JOIN area a ON l.area_id = a.area_id WHERE l.location_id = :id"),
            {"id": item["locationId"]},
        ).fetchone()
        if not location or location[0] != warehouse_id:
            return "出库库位不属于所选仓库，请重新选择"
    return None


def _save_items(conn, stock_out_id, items):
    conn.execute(text("DELETE FROM stock_out_item WHERE stock_out_id = :id"), {"id": stock_out_id})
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
    where, params = _build_where(stockOutNo, outType, status, warehouseId, beginTime, endTime, customerName)
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) {FROM_SQL} WHERE {where}"), params).scalar()
        rows = conn.execute(
            text(f"""SELECT {SELECT_COLUMNS} {FROM_SQL} WHERE {where}
                     ORDER BY so.create_time DESC, so.stock_out_id DESC
                     LIMIT :offset, :limit"""),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["outTypeName"] = OUT_TYPE_NAMES.get(item["outType"], "-")
        item["statusName"] = STATUS_NAMES.get(item["status"], "-")
    return table(data, total)


@router.get("/selectStockOutByStockOutId/{stock_out_id}")
def select_stock_out_by_id(stock_out_id: int):
    with read_engine.connect() as conn:
        master = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_SQL} WHERE so.stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not master:
            return ok(None, "未找到该出库单")
        items = conn.execute(
            text(f"""SELECT {ITEM_COLUMNS} FROM stock_out_item i
                     JOIN goods g ON i.goods_id = g.goods_id
                     LEFT JOIN location l ON i.location_id = l.location_id
                     WHERE i.stock_out_id = :id ORDER BY i.item_id ASC"""),
            {"id": stock_out_id},
        ).fetchall()
    data = row_dict(master)
    data["itemList"] = [row_dict(row) for row in items]
    return ok(data)


@router.post("/insertStockOut")
def insert_stock_out(request: Request, login_user: LoginUserDep, data: dict = Body(...)):
    request_id = pick_request_id(request, data)

    def _insert(conn):
        master, error = _validate_master(data)
        if error:
            return fail(400, error)
        items, error = _validate_items(data.get("itemList"))
        if error:
            return fail(400, error)
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        no = next_no(conn, "stock_out", "stock_out_no", "CK")
        result = conn.execute(
            text("""
                INSERT INTO stock_out
                    (stock_out_no, out_type, customer_id, warehouse_id, total_qty,
                     status, create_by, remark, request_id, version)
                VALUES (:no, :outType, :customerId, :warehouseId, :totalQty,
                        0, :createBy, :remark, :requestId, 0)
            """),
            {
                **master, "no": no, "totalQty": sum(i["qty"] for i in items),
                "createBy": str(data.get("createBy") or _actor_name(login_user)),
                "requestId": request_id,
            },
        )
        doc_id = int(result.lastrowid)
        _save_items(conn, doc_id, items)
        log_document_operation(
            conn, document_type="stock_out", document_id=doc_id, document_no=no,
            action="insert", from_status=None, to_status=0,
            version_before=0, version_after=0,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id, detail=f"创建草稿，共{len(items)}条明细",
        )
        return ok({
            "documentType": "stock_out", "documentId": doc_id,
            "stockOutId": doc_id, "stockOutNo": no, "version": 0,
        }, "新增成功")

    return run_idempotent("stock_out.insert", request_id, login_user.userId, data, _insert)


@router.put("/updateStockOut")
def update_stock_out(request: Request, login_user: LoginUserDep, data: dict = Body(...)):
    request_id = pick_request_id(request, data)
    expected_version = pick_version(request, data)

    def _update(conn):
        valid, stock_out_id = parse_int(data.get("stockOutId"), "出库单ID")
        if not valid:
            return fail(400, "出库单ID不能为空")
        master, error = _validate_master(data)
        if error:
            return fail(400, error)
        items, error = _validate_items(data.get("itemList"))
        if error:
            return fail(400, error)
        row = conn.execute(
            text("SELECT stock_out_no, status, version FROM stock_out WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not row:
            return fail(400, "出库单不存在")
        if row[1] != 0:
            return fail(400, "只有草稿状态的出库单可以修改")
        if expected_version is not None and expected_version != row[2]:
            return fail(409, f"单据已被其他操作更新（当前版本{row[2]}，提交版本{expected_version}），请刷新后重试，未覆盖现有内容")
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        result = conn.execute(
            text("""
                UPDATE stock_out
                SET out_type = :outType, customer_id = :customerId, warehouse_id = :warehouseId,
                    total_qty = :totalQty, remark = :remark, version = version + 1
                WHERE stock_out_id = :stockOutId AND version = :version
            """),
            {
                **master, "stockOutId": stock_out_id, "version": row[2],
                "totalQty": sum(i["qty"] for i in items),
            },
        )
        if result.rowcount != 1:
            return fail(409, "单据已被其他操作更新，请刷新后重试，未覆盖现有内容")
        _save_items(conn, stock_out_id, items)
        log_document_operation(
            conn, document_type="stock_out", document_id=stock_out_id, document_no=row[0],
            action="update", from_status=0, to_status=0,
            version_before=row[2], version_after=row[2] + 1,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id, detail=f"更新草稿，共{len(items)}条明细",
        )
        return ok({"documentType": "stock_out", "documentId": stock_out_id, "version": row[2] + 1}, "修改成功")

    return run_idempotent("stock_out.update", request_id, login_user.userId, data, _update)


@router.delete("/deleteStockOutByStockOutIds/{stock_out_ids}")
def delete_stock_out(stock_out_ids: str, login_user: LoginUserDep):
    ids = parse_ids(stock_out_ids)
    if not ids:
        return fail(400, "请选择要删除的出库单")
    with engine.begin() as conn:
        rows = conn.execute(
            text("SELECT stock_out_id, stock_out_no, status, version FROM stock_out WHERE stock_out_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        ).fetchall()
        if len(rows) != len(ids):
            return fail(400, "部分出库单不存在")
        if any(row[2] != 0 for row in rows):
            return fail(400, "只有草稿状态的出库单可以删除")
        for row in rows:
            log_document_operation(
                conn, document_type="stock_out", document_id=row[0], document_no=row[1],
                action="delete", from_status=0, to_status=None,
                version_before=row[3], version_after=row[3],
                actor_id=login_user.userId, actor_name=_actor_name(login_user),
                detail="删除草稿",
            )
        for table_name in ("stock_out_item", "stock_out"):
            conn.execute(
                text(f"DELETE FROM {table_name} WHERE stock_out_id IN :ids").bindparams(bindparam("ids", expanding=True)),
                {"ids": ids},
            )
    return ok(msg="删除成功")


def _change_status(stock_out_id, target, allowed, action, request, login_user, data=None):
    request_id = pick_request_id(request, data)
    expected_version = pick_version(request, data)

    def _apply(conn):
        row = conn.execute(
            text("SELECT stock_out_no, status, version FROM stock_out WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchone()
        if not row:
            return fail(400, "出库单不存在")
        if expected_version is not None and expected_version != row[2]:
            return fail(409, f"单据已被其他操作更新（当前版本{row[2]}，提交版本{expected_version}），请刷新后重试，未覆盖现有内容")
        if row[1] not in allowed:
            return fail(400, f"出库单不存在或当前状态不允许{action}")
        result = conn.execute(
            text("""
                UPDATE stock_out SET status = :status, version = version + 1
                WHERE stock_out_id = :id AND version = :version
            """),
            {"status": target, "id": stock_out_id, "version": row[2]},
        )
        if result.rowcount != 1:
            return fail(409, "单据已被其他操作更新，请刷新后重试，未覆盖现有内容")
        log_document_operation(
            conn, document_type="stock_out", document_id=stock_out_id, document_no=row[0],
            action=action, from_status=row[1], to_status=target,
            version_before=row[2], version_after=row[2] + 1,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id,
        )
        return ok({"documentType": "stock_out", "documentId": stock_out_id, "version": row[2] + 1}, f"{action}成功")

    return run_idempotent(f"stock_out.{action}", request_id, login_user.userId, data or {}, _apply)


@router.put("/submitStockOut/{stock_out_id}")
def submit_stock_out(stock_out_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_out_id, 1, (0,), "submit", request, login_user, data)


@router.put("/auditStockOut/{stock_out_id}")
def audit_stock_out(stock_out_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_out_id, 2, (1,), "audit", request, login_user, data)


@router.put("/cancelStockOut/{stock_out_id}")
def cancel_stock_out(stock_out_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_out_id, 4, (0, 1, 2), "cancel", request, login_user, data)


@router.put("/executeStockOut/{stock_out_id}")
def execute_stock_out(stock_out_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    """执行出库：BEGIN IMMEDIATE 写事务 + 原子扣减 + 条件状态更新 + 乐观锁 + 操作记录。"""
    request_id = pick_request_id(request, data)
    expected_version = pick_version(request, data)

    def _execute(conn):
        master = conn.execute(
            text("""
                SELECT stock_out_no, warehouse_id, status, version
                FROM stock_out WHERE stock_out_id = :id
            """),
            {"id": stock_out_id},
        ).fetchone()
        if not master:
            return fail(400, "出库单不存在")
        if expected_version is not None and expected_version != master[3]:
            return fail(409, f"单据已被其他操作更新（当前版本{master[3]}，提交版本{expected_version}），请刷新后重试，未覆盖现有内容")
        if master[2] != 2:
            return fail(400, "只有已审核的出库单可以执行出库")
        items = conn.execute(
            text("SELECT goods_id, qty, batch_no, location_id FROM stock_out_item WHERE stock_out_id = :id"),
            {"id": stock_out_id},
        ).fetchall()
        if not items:
            return fail(400, "出库单没有明细")
        for item in items:
            success, message = issue_stock(
                conn, master[1], item[3], item[0], item[2],
                int(item[1]), master[0],
            )
            if not success:
                raise ApiError(f"出库失败：{message}", 400)
        result = conn.execute(
            text("""
                UPDATE stock_out SET status = 3, version = version + 1
                WHERE stock_out_id = :id AND status = 2 AND version = :version
            """),
            {"id": stock_out_id, "version": master[3]},
        )
        if result.rowcount != 1:
            raise ApiError("单据状态已变更，请勿重复提交", 400)
        log_document_operation(
            conn, document_type="stock_out", document_id=stock_out_id, document_no=master[0],
            action="execute", from_status=2, to_status=3,
            version_before=master[3], version_after=master[3] + 1,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id, detail="库存已扣减，流水已落账",
        )
        return ok({
            "documentType": "stock_out", "documentId": stock_out_id,
            "version": master[3] + 1,
        }, "出库成功")

    return run_idempotent("stock_out.execute", request_id, login_user.userId, data or {}, _execute)
