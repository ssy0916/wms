"""入库单接口：筛选、明细、状态流转与执行入库。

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
from core.stock_service import receive_stock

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
    si.version AS version,
    si.request_id AS requestId,
    si.create_by AS createBy,
    strftime('%Y-%m-%d %H:%M:%S', si.create_time) AS createTime,
    si.remark AS remark,
    w.warehouse_name AS warehouseName,
    s.supplier_name AS supplierName,
    c.customer_name AS customerName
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


def _actor_name(login_user) -> str:
    """优先使用登录用户的 userName，兼容旧的 createBy 字段。"""
    return (
        (getattr(login_user, "user", None) and getattr(login_user.user, "userName", None))
        or getattr(login_user, "userName", None)
        or "admin"
    )


def _build_where(stock_in_no, in_type, status, warehouse_id, begin_time, end_time, biz_name):
    where, params = ["1 = 1"], {}
    if stock_in_no and str(stock_in_no).strip():
        where.append("si.stock_in_no LIKE :stockInNo")
        params["stockInNo"] = f"%{str(stock_in_no).strip()}%"
    valid, value = parse_int(in_type, "入库类型")
    if valid:
        where.append("si.in_type = :inType")
        params["inType"] = value
    valid, value = parse_int(status, "状态")
    if valid:
        where.append("si.status = :status")
        params["status"] = value
    valid, value = parse_int(warehouse_id, "仓库")
    if valid:
        where.append("si.warehouse_id = :warehouseId")
        params["warehouseId"] = value
    if begin_time and str(begin_time).strip():
        where.append("DATE(si.create_time) >= :beginTime")
        params["beginTime"] = str(begin_time).strip()[:10]
    if end_time and str(end_time).strip():
        where.append("DATE(si.create_time) <= :endTime")
        params["endTime"] = str(end_time).strip()[:10]
    if biz_name and str(biz_name).strip():
        where.append("(COALESCE(s.supplier_name, c.customer_name) LIKE :bizName"
                     " OR si.biz_id IN (SELECT supplier_id FROM supplier WHERE supplier_name LIKE :bizName)"
                     " OR si.biz_id IN (SELECT customer_id FROM customer WHERE customer_name LIKE :bizName))")
        params["bizName"] = f"%{str(biz_name).strip()}%"
    return " AND ".join(where), params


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
        "warehouseId": warehouse_id, "inType": in_type,
        "bizId": biz_id, "remark": remark,
    }, None


def _validate_items(raw_items, warehouse_id):
    if not isinstance(raw_items, list) or not raw_items:
        return None, "请至少填写一条入库明细"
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
            return None, f"第{index}行：请选择上架库位"
        price = raw.get("price")
        if price not in (None, ""):
            try:
                price = float(price)
            except (TypeError, ValueError):
                return None, f"第{index}行：单价格式不正确"
        else:
            price = None
        items.append({
            "goodsId": goods_id, "qty": qty, "price": price,
            "batchNo": str(raw.get("batchNo") or "").strip()[:50],
            "productionDate": str(raw.get("productionDate") or "").strip()[:10] or None,
            "expireDate": str(raw.get("expireDate") or "").strip()[:10] or None,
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
            return "上架库位不属于所选仓库，请重新选择"
    return None


def _save_items(conn, stock_in_id, items):
    conn.execute(text("DELETE FROM stock_in_item WHERE stock_in_id = :id"), {"id": stock_in_id})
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
    where, params = _build_where(stockInNo, inType, status, warehouseId, beginTime, endTime, bizName)
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) {FROM_SQL} WHERE {where}"), params).scalar()
        rows = conn.execute(
            text(f"""SELECT {SELECT_COLUMNS} {FROM_SQL} WHERE {where}
                     ORDER BY si.create_time DESC, si.stock_in_id DESC
                     LIMIT :offset, :limit"""),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["inTypeName"] = IN_TYPE_NAMES.get(item["inType"], "-")
        item["statusName"] = STATUS_NAMES.get(item["status"], "-")
    return table(data, total)


@router.get("/selectStockInByStockInId/{stock_in_id}")
def select_stock_in_by_id(stock_in_id: int):
    with read_engine.connect() as conn:
        master = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_SQL} WHERE si.stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchone()
        if not master:
            return ok(None, "未找到该入库单")
        items = conn.execute(
            text(f"""SELECT {ITEM_COLUMNS} FROM stock_in_item i
                     JOIN goods g ON i.goods_id = g.goods_id
                     LEFT JOIN location l ON i.location_id = l.location_id
                     WHERE i.stock_in_id = :id ORDER BY i.item_id ASC"""),
            {"id": stock_in_id},
        ).fetchall()
    data = row_dict(master)
    data["itemList"] = [row_dict(row) for row in items]
    return ok(data)


@router.post("/insertStockIn")
def insert_stock_in(request: Request, login_user: LoginUserDep, data: dict = Body(...)):
    request_id = pick_request_id(request, data)

    def _insert(conn):
        master, error = _validate_master(data)
        if error:
            return fail(400, error)
        items, error = _validate_items(data.get("itemList"), master["warehouseId"])
        if error:
            return fail(400, error)
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        no = next_no(conn, "stock_in", "stock_in_no", "RK")
        result = conn.execute(
            text("""
                INSERT INTO stock_in
                    (stock_in_no, in_type, biz_id, warehouse_id, total_qty,
                     status, create_by, remark, request_id, version)
                VALUES (:no, :inType, :bizId, :warehouseId, :totalQty,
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
            conn, document_type="stock_in", document_id=doc_id, document_no=no,
            action="insert", from_status=None, to_status=0,
            version_before=0, version_after=0,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id, detail=f"创建草稿，共{len(items)}条明细",
        )
        return ok({
            "documentType": "stock_in", "documentId": doc_id,
            "stockInId": doc_id, "stockInNo": no, "version": 0,
        }, "新增成功")

    return run_idempotent("stock_in.insert", request_id, login_user.userId, data, _insert)


@router.put("/updateStockIn")
def update_stock_in(request: Request, login_user: LoginUserDep, data: dict = Body(...)):
    request_id = pick_request_id(request, data)
    expected_version = pick_version(request, data)

    def _update(conn):
        valid, stock_in_id = parse_int(data.get("stockInId"), "入库单ID")
        if not valid:
            return fail(400, "入库单ID不能为空")
        master, error = _validate_master(data)
        if error:
            return fail(400, error)
        items, error = _validate_items(data.get("itemList"), master["warehouseId"])
        if error:
            return fail(400, error)
        row = conn.execute(
            text("SELECT stock_in_no, status, version FROM stock_in WHERE stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchone()
        if not row:
            return fail(400, "入库单不存在")
        if row[1] != 0:
            return fail(400, "只有草稿状态的入库单可以修改")
        if expected_version is not None and expected_version != row[2]:
            return fail(409, f"单据已被其他操作更新（当前版本{row[2]}，提交版本{expected_version}），请刷新后重试，未覆盖现有内容")
        error = _check_items(conn, items, master["warehouseId"])
        if error:
            return fail(400, error)
        result = conn.execute(
            text("""
                UPDATE stock_in
                SET in_type = :inType, biz_id = :bizId, warehouse_id = :warehouseId,
                    total_qty = :totalQty, remark = :remark, version = version + 1
                WHERE stock_in_id = :stockInId AND version = :version
            """),
            {
                **master, "stockInId": stock_in_id, "version": row[2],
                "totalQty": sum(i["qty"] for i in items),
            },
        )
        if result.rowcount != 1:
            return fail(409, "单据已被其他操作更新，请刷新后重试，未覆盖现有内容")
        _save_items(conn, stock_in_id, items)
        log_document_operation(
            conn, document_type="stock_in", document_id=stock_in_id, document_no=row[0],
            action="update", from_status=0, to_status=0,
            version_before=row[2], version_after=row[2] + 1,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id, detail=f"更新草稿，共{len(items)}条明细",
        )
        return ok({"documentType": "stock_in", "documentId": stock_in_id, "version": row[2] + 1}, "修改成功")

    return run_idempotent("stock_in.update", request_id, login_user.userId, data, _update)


@router.delete("/deleteStockInByStockInIds/{stock_in_ids}")
def delete_stock_in(stock_in_ids: str, login_user: LoginUserDep):
    ids = parse_ids(stock_in_ids)
    if not ids:
        return fail(400, "请选择要删除的入库单")
    with engine.begin() as conn:
        rows = conn.execute(
            text("SELECT stock_in_id, stock_in_no, status, version FROM stock_in WHERE stock_in_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        ).fetchall()
        if len(rows) != len(ids):
            return fail(400, "部分入库单不存在")
        if any(row[2] != 0 for row in rows):
            return fail(400, "只有草稿状态的入库单可以删除")
        for row in rows:
            log_document_operation(
                conn, document_type="stock_in", document_id=row[0], document_no=row[1],
                action="delete", from_status=0, to_status=None,
                version_before=row[3], version_after=row[3],
                actor_id=login_user.userId, actor_name=_actor_name(login_user),
                detail="删除草稿",
            )
        conn.execute(
            text("DELETE FROM stock_in_item WHERE stock_in_id IN :ids").bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        )
        conn.execute(
            text("DELETE FROM stock_in WHERE stock_in_id IN :ids").bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        )
    return ok(msg="删除成功")


def _change_status(stock_in_id, target, allowed, action, request, login_user, data=None):
    request_id = pick_request_id(request, data)
    expected_version = pick_version(request, data)

    def _apply(conn):
        row = conn.execute(
            text("SELECT stock_in_no, status, version FROM stock_in WHERE stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchone()
        if not row:
            return fail(400, "入库单不存在")
        if expected_version is not None and expected_version != row[2]:
            return fail(409, f"单据已被其他操作更新（当前版本{row[2]}，提交版本{expected_version}），请刷新后重试，未覆盖现有内容")
        if row[1] not in allowed:
            return fail(400, f"入库单不存在或当前状态不允许{action}")
        result = conn.execute(
            text("""
                UPDATE stock_in SET status = :status, version = version + 1
                WHERE stock_in_id = :id AND version = :version
            """),
            {"status": target, "id": stock_in_id, "version": row[2]},
        )
        if result.rowcount != 1:
            return fail(409, "单据已被其他操作更新，请刷新后重试，未覆盖现有内容")
        log_document_operation(
            conn, document_type="stock_in", document_id=stock_in_id, document_no=row[0],
            action=action, from_status=row[1], to_status=target,
            version_before=row[2], version_after=row[2] + 1,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id,
        )
        return ok({"documentType": "stock_in", "documentId": stock_in_id, "version": row[2] + 1}, f"{action}成功")

    return run_idempotent(f"stock_in.{action}", request_id, login_user.userId, data or {}, _apply)


@router.put("/submitStockIn/{stock_in_id}")
def submit_stock_in(stock_in_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_in_id, 1, (0,), "submit", request, login_user, data)


@router.put("/auditStockIn/{stock_in_id}")
def audit_stock_in(stock_in_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_in_id, 2, (1,), "audit", request, login_user, data)


@router.put("/rejectStockIn/{stock_in_id}")
def reject_stock_in(stock_in_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_in_id, 0, (1,), "reject", request, login_user, data)


@router.put("/cancelStockIn/{stock_in_id}")
def cancel_stock_in(stock_in_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    return _change_status(stock_in_id, 4, (0, 1, 2), "cancel", request, login_user, data)


@router.put("/executeStockIn/{stock_in_id}")
def execute_stock_in(stock_in_id: int, request: Request, login_user: LoginUserDep, data: dict | None = Body(default=None)):
    """执行入库：BEGIN IMMEDIATE 写事务 + 原子库存累加 + 条件状态更新 + 乐观锁 + 操作记录。"""
    request_id = pick_request_id(request, data)
    expected_version = pick_version(request, data)

    def _execute(conn):
        master = conn.execute(
            text("""
                SELECT stock_in_no, warehouse_id, status, version
                FROM stock_in WHERE stock_in_id = :id
            """),
            {"id": stock_in_id},
        ).fetchone()
        if not master:
            return fail(400, "入库单不存在")
        if expected_version is not None and expected_version != master[3]:
            return fail(409, f"单据已被其他操作更新（当前版本{master[3]}，提交版本{expected_version}），请刷新后重试，未覆盖现有内容")
        if master[2] != 2:
            return fail(400, "只有已审核的入库单可以执行入库")
        items = conn.execute(
            text("SELECT goods_id, qty, batch_no, location_id FROM stock_in_item WHERE stock_in_id = :id"),
            {"id": stock_in_id},
        ).fetchall()
        if not items:
            return fail(400, "入库单没有明细")
        for item in items:
            success, message = receive_stock(
                conn, master[1], item[3], item[0], item[2],
                int(item[1]), master[0],
            )
            if not success:
                raise ApiError(f"入库失败：{message}", 400)
        result = conn.execute(
            text("""
                UPDATE stock_in SET status = 3, version = version + 1
                WHERE stock_in_id = :id AND status = 2 AND version = :version
            """),
            {"id": stock_in_id, "version": master[3]},
        )
        if result.rowcount != 1:
            raise ApiError("单据状态已变更，请勿重复提交", 400)
        log_document_operation(
            conn, document_type="stock_in", document_id=stock_in_id, document_no=master[0],
            action="execute", from_status=2, to_status=3,
            version_before=master[3], version_after=master[3] + 1,
            actor_id=login_user.userId, actor_name=_actor_name(login_user),
            request_id=request_id, detail="库存已增加，流水已落账",
        )
        return ok({
            "documentType": "stock_in", "documentId": stock_in_id,
            "version": master[3] + 1,
        }, "入库成功")

    return run_idempotent("stock_in.execute", request_id, login_user.userId, data or {}, _execute)
