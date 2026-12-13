"""库存接口：查询、流水、预警、调整、移库、盘点。"""

from fastapi import APIRouter, Body, Response
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.exceptions import ApiError
from core.response import fail, ok, table
from core.stock import (
    clean_text, current_qty, exists, next_no,
    page_params, parse_int, parse_signed_int, row_dict, write_log,
)
from core.stock_service import adjust_stock as adjust_stock_delta
from core.stock_service import check_stock_delta, transfer_stock as transfer_stock_service

router = APIRouter(prefix="/wms/inventory", tags=["库存管理"])

BIZ_TYPE_NAMES = {1: "入库", 2: "出库", 3: "调整", 4: "移库", 5: "盘点", 6: "期初"}
SCOPE_NAMES = {1: "全仓", 2: "按库区", 3: "按商品分类", 4: "按指定商品"}
CHECK_STATUS_NAMES = {0: "待盘点", 1: "盘点中", 2: "待审核", 3: "已完成", 4: "已取消"}

INVENTORY_COLUMNS = """
    i.inventory_id AS inventoryId,
    i.warehouse_id AS warehouseId,
    w.warehouse_name AS warehouseName,
    i.location_id AS locationId,
    l.location_code AS locationCode,
    a.area_id AS areaId,
    a.area_name AS areaName,
    i.goods_id AS goodsId,
    g.goods_code AS goodsCode,
    g.goods_name AS goodsName,
    g.spec AS spec,
    g.unit AS unit,
    g.min_stock AS minStock,
    g.max_stock AS maxStock,
    i.batch_no AS batchNo,
    i.qty AS qty,
    i.frozen_qty AS frozenQty,
    (i.qty - i.frozen_qty) AS availableQty,
    strftime('%Y-%m-%d %H:%M:%S', i.create_time) AS createTime,
    strftime('%Y-%m-%d %H:%M:%S', i.update_time) AS updateTime
"""

FROM_INVENTORY = """
    FROM inventory i
    JOIN warehouse w ON i.warehouse_id = w.warehouse_id
    JOIN location l ON i.location_id = l.location_id
    JOIN area a ON l.area_id = a.area_id
    JOIN goods g ON i.goods_id = g.goods_id
"""


def _inventory_where(warehouse_id, area_id, location_id, goods_id, batch_no, keyword, stock_status):
    clauses = ["1 = 1"]
    params = {}
    for name, column, value in (
        ("warehouseId", "i.warehouse_id", warehouse_id),
        ("areaId", "a.area_id", area_id),
        ("locationId", "i.location_id", location_id),
        ("goodsId", "i.goods_id", goods_id),
    ):
        valid, number = parse_int(value, name)
        if valid:
            clauses.append(f"{column} = :{name}")
            params[name] = number
    if batch_no and str(batch_no).strip():
        clauses.append("i.batch_no LIKE :batchNo")
        params["batchNo"] = f"%{str(batch_no).strip()}%"
    if keyword and str(keyword).strip():
        clauses.append("(g.goods_name LIKE :keyword OR g.goods_code LIKE :keyword)")
        params["keyword"] = f"%{str(keyword).strip()}%"
    if stock_status == "low":
        clauses.append("i.qty < g.min_stock")
    elif stock_status == "over":
        clauses.append("g.max_stock IS NOT NULL AND i.qty > g.max_stock")
    elif stock_status == "normal":
        clauses.append("i.qty >= g.min_stock AND (g.max_stock IS NULL OR i.qty <= g.max_stock)")
    return " AND ".join(clauses), params


def _decorate_inventory(rows):
    data = [row_dict(row) for row in rows]
    for item in data:
        if item["qty"] < item["minStock"]:
            item["stockStatus"] = "low"
            item["statusName"] = "低于安全库存"
        elif item["maxStock"] is not None and item["qty"] > item["maxStock"]:
            item["stockStatus"] = "over"
            item["statusName"] = "超出库存上限"
        else:
            item["stockStatus"] = "normal"
            item["statusName"] = "正常"
    return data


@router.get("/selectInventoryList")
def select_inventory_list(
    pageNum: int = 1, pageSize: int = 10,
    warehouseId: str = "", areaId: str = "", locationId: str = "",
    goodsId: str = "", batchNo: str = "", keyword: str = "", stockStatus: str = "",
):
    where, params = _inventory_where(
        warehouseId, areaId, locationId, goodsId, batchNo, keyword, stockStatus
    )
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {FROM_INVENTORY} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {INVENTORY_COLUMNS} {FROM_INVENTORY}
                WHERE {where}
                ORDER BY i.warehouse_id ASC, a.area_id ASC, l.location_id ASC, g.goods_code ASC
                LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    return table(_decorate_inventory(rows), total)


@router.get("/selectInventoryAll")
def select_inventory_all(
    warehouseId: str = "", areaId: str = "", locationId: str = "",
    goodsId: str = "", batchNo: str = "", keyword: str = "",
):
    where, params = _inventory_where(
        warehouseId, areaId, locationId, goodsId, batchNo, keyword, ""
    )
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {INVENTORY_COLUMNS} {FROM_INVENTORY} WHERE {where} ORDER BY g.goods_code ASC"),
            params,
        ).fetchall()
    return ok(_decorate_inventory(rows))


@router.get("/selectInventoryByGoodsId/{goods_id}")
@router.get("/selectInventoryListByGoodsId/{goods_id}")  # 兼容原 Spring Boot 路径
def select_inventory_by_goods_id(goods_id: int):
    """某商品在各仓库/库位/批次的库存分布(含可用量)，供库存冻结维度选择。"""
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT {INVENTORY_COLUMNS} {FROM_INVENTORY}
                WHERE i.goods_id = :goodsId
                ORDER BY i.warehouse_id ASC, i.location_id ASC, i.batch_no ASC
            """),
            {"goodsId": goods_id},
        ).fetchall()
    return ok(_decorate_inventory(rows))


@router.get("/selectLogByGoodsId")
def select_log_by_goods_id(goodsId: int, pageNum: int = 1, pageSize: int = 10):
    """某商品的库存流水分页(最新在前)，供商品库存组件使用。"""
    offset, limit = page_params(pageNum, pageSize)
    with read_engine.connect() as conn:
        total = conn.execute(
            text("SELECT COUNT(*) FROM inventory_log WHERE goods_id = :g"), {"g": goodsId}
        ).scalar()
        rows = conn.execute(
            text("""
                SELECT log.log_id AS logId, log.biz_type AS bizType, log.biz_no AS bizNo,
                       log.warehouse_id AS warehouseId, w.warehouse_name AS warehouseName,
                       log.location_id AS locationId, l.location_code AS locationCode,
                       log.goods_id AS goodsId, g.goods_name AS goodsName,
                       log.batch_no AS batchNo, log.before_qty AS beforeQty,
                       log.change_qty AS changeQty, log.after_qty AS afterQty,
                       strftime('%Y-%m-%d %H:%M:%S', log.create_time) AS createTime
                FROM inventory_log log
                LEFT JOIN warehouse w ON log.warehouse_id = w.warehouse_id
                LEFT JOIN location l ON log.location_id = l.location_id
                LEFT JOIN goods g ON log.goods_id = g.goods_id
                WHERE log.goods_id = :g
                ORDER BY log.create_time DESC, log.log_id DESC
                LIMIT :offset, :limit
            """),
            {"g": goodsId, "offset": offset, "limit": limit},
        ).fetchall()
    return table([row_dict(r) for r in rows], total)


@router.get("/selectLogListByGoodsId/{goods_id}")  # 兼容原 Spring Boot 路径
def select_log_list_by_goods_id_compat(goods_id: int, pageNum: int = 1, pageSize: int = 10):
    return select_log_by_goods_id(goodsId=goods_id, pageNum=pageNum, pageSize=pageSize)


@router.get("/selectInventoryLogList")
def select_inventory_log_list(
    pageNum: int = 1, pageSize: int = 10,
    bizType: str = "", bizNo: str = "", goodsId: str = "",
    warehouseId: str = "", beginTime: str = "", endTime: str = "",
):
    clauses = ["1 = 1"]
    params = {}
    valid, value = parse_int(bizType, "业务类型")
    if valid:
        clauses.append("log.biz_type = :bizType")
        params["bizType"] = value
    for name, column, raw in (
        ("goodsId", "log.goods_id", goodsId),
        ("warehouseId", "log.warehouse_id", warehouseId),
    ):
        valid, number = parse_int(raw, name)
        if valid:
            clauses.append(f"{column} = :{name}")
            params[name] = number
    if bizNo and str(bizNo).strip():
        clauses.append("log.biz_no LIKE :bizNo")
        params["bizNo"] = f"%{str(bizNo).strip()}%"
    if beginTime and str(beginTime).strip():
        clauses.append("DATE(log.create_time) >= :beginTime")
        params["beginTime"] = str(beginTime).strip()[:10]
    if endTime and str(endTime).strip():
        clauses.append("DATE(log.create_time) <= :endTime")
        params["endTime"] = str(endTime).strip()[:10]
    where = " AND ".join(clauses)
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) FROM inventory_log log WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT log.log_id AS logId,
                       log.biz_type AS bizType,
                       log.biz_no AS bizNo,
                       log.warehouse_id AS warehouseId,
                       w.warehouse_name AS warehouseName,
                       log.location_id AS locationId,
                       l.location_code AS locationCode,
                       log.goods_id AS goodsId,
                       g.goods_name AS goodsName,
                       g.goods_code AS goodsCode,
                       log.batch_no AS batchNo,
                       log.before_qty AS beforeQty,
                       log.change_qty AS changeQty,
                       log.after_qty AS afterQty,
                       strftime('%Y-%m-%d %H:%M:%S', log.create_time) AS createTime
                FROM inventory_log log
                LEFT JOIN warehouse w ON log.warehouse_id = w.warehouse_id
                LEFT JOIN location l ON log.location_id = l.location_id
                LEFT JOIN goods g ON log.goods_id = g.goods_id
                WHERE {where}
                ORDER BY log.create_time DESC, log.log_id DESC
                LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["bizTypeName"] = BIZ_TYPE_NAMES.get(item["bizType"], "-")
    return table(data, total)


@router.get("/selectStockAlertList")
def select_stock_alert_list(pageNum: int = 1, pageSize: int = 10, alertType: str = ""):
    clauses = ["1 = 1"]
    params = {}
    if alertType == "low":
        clauses.append("total_qty < g.min_stock")
    elif alertType == "over":
        clauses.append("g.max_stock IS NOT NULL AND total_qty > g.max_stock")
    else:
        clauses.append("(total_qty < g.min_stock OR (g.max_stock IS NOT NULL AND total_qty > g.max_stock))")
    where = " AND ".join(clauses)
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"""
                SELECT COUNT(*) FROM (
                    SELECT i.goods_id, i.warehouse_id, SUM(i.qty) total_qty
                    FROM inventory i GROUP BY i.goods_id, i.warehouse_id
                ) t JOIN goods g ON t.goods_id = g.goods_id WHERE {where}
            """),
            params,
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT t.goods_id AS goodsId,
                       g.goods_code AS goodsCode,
                       g.goods_name AS goodsName,
                       g.spec AS spec,
                       g.unit AS unit,
                       g.min_stock AS minStock,
                       g.max_stock AS maxStock,
                       t.warehouse_id AS warehouseId,
                       w.warehouse_name AS warehouseName,
                       t.total_qty AS qty,
                       CASE WHEN t.total_qty < g.min_stock THEN 'low' ELSE 'over' END AS alertType
                FROM (
                    SELECT i.goods_id, i.warehouse_id, SUM(i.qty) total_qty
                    FROM inventory i GROUP BY i.goods_id, i.warehouse_id
                ) t
                JOIN goods g ON t.goods_id = g.goods_id
                JOIN warehouse w ON t.warehouse_id = w.warehouse_id
                WHERE {where}
                ORDER BY CASE WHEN t.total_qty < g.min_stock THEN 0 ELSE 1 END,
                         g.goods_code ASC
                LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["alertName"] = "低于安全库存" if item["alertType"] == "low" else "超出库存上限"
    return table(data, total)


def _validate_common(data):
    valid, warehouse_id = parse_int(data.get("warehouseId"), "仓库")
    if not valid:
        return None, "请选择仓库"
    valid, location_id = parse_int(data.get("locationId"), "库位")
    if not valid:
        return None, "请选择库位"
    valid, goods_id = parse_int(data.get("goodsId"), "商品")
    if not valid:
        return None, "请选择商品"
    return (warehouse_id, location_id, goods_id), None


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


@router.post("/adjustStock")
def adjust_stock(data: dict = Body(...)):
    ids, error = _validate_common(data)
    if error:
        return fail(400, error)
    warehouse_id, location_id, goods_id = ids
    valid, change_qty = parse_signed_int(data.get("changeQty"), "变动数量")
    if not valid or change_qty == 0:
        return fail(400, "变动数量必须为非零整数")
    reason, error = clean_text(data.get("reason"), "调整原因", 200, required=True)
    if error:
        return fail(400, error)
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return fail(400, error)
    batch_no = str(data.get("batchNo") or "").strip()[:50]
    with engine.begin() as conn:
        if not exists(conn, "goods", "goods_id", goods_id):
            return fail(400, "商品不存在")
        if not _check_location(conn, location_id, warehouse_id):
            return fail(400, "库位不属于所选仓库")
        before = current_qty(conn, warehouse_id, location_id, goods_id, batch_no)
        no = next_no(conn, "stock_adjust", "adjust_no", "TZ")
        success, message = adjust_stock_delta(
            conn, warehouse_id, location_id, goods_id, batch_no, change_qty,
            no, str(data.get("createBy") or "admin"),
        )
        if not success:
            return fail(400, message)
        after = message
        conn.execute(
            text("""
                INSERT INTO stock_adjust
                    (adjust_no, warehouse_id, location_id, goods_id, batch_no,
                     before_qty, change_qty, after_qty, reason, create_by, remark)
                VALUES (:no, :w, :l, :g, :b, :before, :change, :after,
                        :reason, :operator, :remark)
            """),
            {"no": no, "w": warehouse_id, "l": location_id, "g": goods_id,
             "b": batch_no, "before": before, "change": change_qty,
             "after": after, "reason": reason,
             "operator": str(data.get("createBy") or "admin"), "remark": remark},
        )
    return ok(msg="调整成功")


@router.post("/transferStock")
def transfer_stock(data: dict = Body(...)):
    valid, warehouse_id = parse_int(data.get("warehouseId"), "仓库")
    if not valid:
        return fail(400, "请选择仓库")
    valid, from_location = parse_int(data.get("fromLocationId"), "源库位")
    if not valid:
        return fail(400, "请选择源库位")
    valid, to_location = parse_int(data.get("toLocationId"), "目标库位")
    if not valid:
        return fail(400, "请选择目标库位")
    valid, goods_id = parse_int(data.get("goodsId"), "商品")
    if not valid:
        return fail(400, "请选择商品")
    if from_location == to_location:
        return fail(400, "源库位和目标库位不能相同")
    valid, qty = parse_int(data.get("qty"), "移库数量")
    if not valid or qty <= 0:
        return fail(400, "移库数量必须为正整数")
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return fail(400, error)
    batch_no = str(data.get("batchNo") or "").strip()[:50]
    with engine.begin() as conn:
        if not _check_location(conn, from_location, warehouse_id) or not _check_location(conn, to_location, warehouse_id):
            return fail(400, "库位不属于所选仓库")
        if not exists(conn, "goods", "goods_id", goods_id):
            return fail(400, "商品不存在")
        if current_qty(conn, warehouse_id, from_location, goods_id, batch_no) < qty:
            return fail(400, "源库位库存不足")
        no = next_no(conn, "stock_move", "move_no", "YK")
        success, message = transfer_stock_service(
            conn, warehouse_id, goods_id, batch_no, from_location, to_location,
            qty, no, str(data.get("createBy") or "admin"),
        )
        if not success:
            # 源库位可能已扣减，必须抛异常让整体回滚（return fail 会被 engine.begin() 提交）
            raise ApiError(f"移库失败：{message}", 400)
        conn.execute(
            text("""
                INSERT INTO stock_move
                    (move_no, warehouse_id, goods_id, batch_no,
                     from_location_id, to_location_id, qty, create_by, remark)
                VALUES (:no, :w, :g, :b, :from, :to, :qty, :operator, :remark)
            """),
            {"no": no, "w": warehouse_id, "from": from_location,
             "to": to_location, "g": goods_id, "b": batch_no, "qty": qty,
             "operator": str(data.get("createBy") or "admin"), "remark": remark},
        )
    return ok(msg="移库成功")


@router.post("/createStockCheck")
def create_stock_check(data: dict = Body(...)):
    """创建盘点单：按范围固化库存快照到 stock_check_item，暂不调整库存。"""
    valid, warehouse_id = parse_int(data.get("warehouseId"), "仓库")
    if not valid:
        return fail(400, "请选择仓库")
    valid, scope = parse_int(data.get("scope"), "盘点范围")
    if not valid or scope not in SCOPE_NAMES:
        return fail(400, "请选择有效的盘点范围")
    area_id = category_id = None
    goods_ids = None
    if scope == 2:
        valid, area_id = parse_int(data.get("areaId"), "库区")
        if not valid:
            return fail(400, "请选择库区")
    elif scope == 3:
        valid, category_id = parse_int(data.get("categoryId"), "商品分类")
        if not valid:
            return fail(400, "请选择商品分类")
    elif scope == 4:
        raw_goods = data.get("goodsIds")
        if isinstance(raw_goods, list):
            parts = [str(p).strip() for p in raw_goods if str(p).strip()]
        else:
            parts = [p.strip() for p in str(raw_goods or "").split(",") if p.strip()]
        if not parts or any(not p.isdigit() for p in parts):
            return fail(400, "请选择要盘点的商品")
        goods_ids = ",".join(str(int(p)) for p in parts)
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return fail(400, error)

    clauses = ["i.warehouse_id = :w"]
    params = {"w": warehouse_id}
    if scope == 2:
        clauses.append("a.area_id = :area")
        params["area"] = area_id
    elif scope == 3:
        clauses.append("g.category_id = :category")
        params["category"] = category_id
    elif scope == 4:
        clauses.append("i.goods_id IN :goodsIds")
        ids = [int(p) for p in goods_ids.split(",")]
        params["goodsIds"] = ids
    where = " AND ".join(clauses)

    with engine.begin() as conn:
        if not exists(conn, "warehouse", "warehouse_id", warehouse_id):
            return fail(400, "仓库不存在")
        if scope == 2 and not conn.execute(
            text("SELECT COUNT(*) FROM area WHERE area_id = :id AND warehouse_id = :w"),
            {"id": area_id, "w": warehouse_id},
        ).scalar():
            return fail(400, "库区不属于所选仓库")
        if scope == 3 and not exists(conn, "goods_category", "category_id", category_id):
            return fail(400, "商品分类不存在")
        if scope == 4:
            found = conn.execute(
                text("SELECT COUNT(DISTINCT goods_id) FROM goods WHERE goods_id IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"ids": list(set(ids))},
            ).scalar()
            if found != len(set(ids)):
                return fail(400, "部分商品不存在")
        snapshot_sql = text(f"""
            SELECT i.location_id, i.goods_id, i.batch_no, i.qty
            FROM inventory i
            JOIN location l ON i.location_id = l.location_id
            JOIN area a ON l.area_id = a.area_id
            JOIN goods g ON i.goods_id = g.goods_id
            WHERE {where}
            ORDER BY l.location_code ASC, g.goods_code ASC, i.batch_no ASC
        """)
        if scope == 4:
            snapshot_sql = snapshot_sql.bindparams(bindparam("goodsIds", expanding=True))
        rows = conn.execute(snapshot_sql, params).fetchall()
        if not rows:
            return fail(400, "该范围内没有库存记录，无法生成盘点单")
        no = next_no(conn, "stock_check", "check_no", "PD")
        result = conn.execute(
            text("""
                INSERT INTO stock_check
                    (check_no, scope, warehouse_id, area_id, category_id,
                     goods_ids, total_items, status, create_by, remark)
                VALUES (:no, :scope, :w, :area, :category, :goodsIds,
                        :totalItems, 0, :operator, :remark)
            """),
            {"no": no, "scope": scope, "w": warehouse_id, "area": area_id,
             "category": category_id, "goodsIds": goods_ids,
             "totalItems": len(rows), "operator": str(data.get("createBy") or "admin"),
             "remark": remark},
        )
        check_id = result.lastrowid
        conn.execute(
            text("""
                INSERT INTO stock_check_item
                    (check_id, goods_id, location_id, batch_no, book_qty, actual_qty, diff_qty)
                VALUES (:checkId, :g, :l, :b, :book, NULL, NULL)
            """),
            [{"checkId": check_id, "g": row[1], "l": row[0],
              "b": row[2] or "", "book": int(row[3])} for row in rows],
        )
    return ok({"checkId": check_id, "checkNo": no, "totalItems": len(rows)}, "盘点单创建成功")


@router.get("/selectStockCheckDetail/{check_id}")
def select_stock_check_detail(check_id: int):
    """盘点单详情：主表信息 + 库存快照明细。"""
    with read_engine.connect() as conn:
        master = conn.execute(
            text("""
                SELECT t.check_id AS checkId, t.check_no AS checkNo, t.scope AS scope,
                       t.warehouse_id AS warehouseId, w.warehouse_name AS warehouseName,
                       t.area_id AS areaId, a.area_name AS areaName,
                       t.category_id AS categoryId, gc.category_name AS categoryName,
                       t.goods_ids AS goodsIds, t.total_items AS totalItems,
                       t.status AS status, t.create_by AS createBy,
                       strftime('%Y-%m-%d %H:%M:%S', t.create_time) AS createTime,
                       t.remark AS remark
                FROM stock_check t
                LEFT JOIN warehouse w ON t.warehouse_id = w.warehouse_id
                LEFT JOIN area a ON t.area_id = a.area_id
                LEFT JOIN goods_category gc ON t.category_id = gc.category_id
                WHERE t.check_id = :id
            """),
            {"id": check_id},
        ).fetchone()
        if not master:
            return ok(None, "未找到该盘点单")
        items = conn.execute(
            text("""
                SELECT ci.item_id AS itemId, ci.check_id AS checkId,
                       ci.goods_id AS goodsId, g.goods_code AS goodsCode,
                       g.goods_name AS goodsName, g.spec AS spec, g.unit AS unit,
                       ci.location_id AS locationId, l.location_code AS locationCode,
                       ar.area_name AS areaName, ci.batch_no AS batchNo,
                       ci.book_qty AS bookQty, ci.actual_qty AS actualQty,
                       ci.diff_qty AS diffQty
                FROM stock_check_item ci
                JOIN goods g ON ci.goods_id = g.goods_id
                LEFT JOIN location l ON ci.location_id = l.location_id
                LEFT JOIN area ar ON l.area_id = ar.area_id
                WHERE ci.check_id = :id
                ORDER BY ci.item_id ASC
            """),
            {"id": check_id},
        ).fetchall()
    data = row_dict(master)
    data["scopeName"] = SCOPE_NAMES.get(data["scope"], "-")
    data["statusName"] = CHECK_STATUS_NAMES.get(data["status"], "-")
    data["itemList"] = [row_dict(row) for row in items]
    return ok(data)


@router.put("/submitStockCheck")
def submit_stock_check(data: dict = Body(...)):
    """回填实盘数量，按差异调整库存并写流水，完成后置状态为 3。"""
    valid, check_id = parse_int(data.get("checkId"), "盘点单ID")
    if not valid:
        return fail(400, "盘点单ID不能为空")
    raw_items = data.get("itemList")
    if not isinstance(raw_items, list) or not raw_items:
        return fail(400, "请填写实盘数量")
    actual_map = {}
    for index, raw in enumerate(raw_items, start=1):
        valid, item_id = parse_int(raw.get("itemId"), "明细ID")
        if not valid:
            return fail(400, f"第{index}行：明细ID无效")
        valid, actual = parse_int(raw.get("actualQty"), "实盘数量")
        if not valid:
            return fail(400, f"第{index}行：实盘数量必须为非负整数")
        actual_map[item_id] = actual

    with engine.begin() as conn:
        master = conn.execute(
            text("SELECT check_id, check_no, warehouse_id, status FROM stock_check WHERE check_id = :id"),
            {"id": check_id},
        ).fetchone()
        if not master:
            return fail(400, "盘点单不存在")
        if master[3] not in (0, 1):
            return fail(400, "该盘点单已提交或已取消")
        items = conn.execute(
            text("""
                SELECT item_id, goods_id, location_id, batch_no, book_qty
                FROM stock_check_item WHERE check_id = :id ORDER BY item_id
            """),
            {"id": check_id},
        ).fetchall()
        if len(items) != len(actual_map) or any(int(row[0]) not in actual_map for row in items):
            return fail(400, "实盘明细与盘点单不一致，请刷新后重试")
        operator = str(data.get("createBy") or "admin")
        for row in items:
            item_id, goods_id, location_id, batch_no, book_qty = row
            actual = actual_map[int(item_id)]
            diff = actual - int(book_qty)
            if diff:
                success, message = check_stock_delta(
                    conn, master[2], location_id, goods_id, batch_no, diff,
                    master[1], operator,
                )
                if not success:
                    # 前面明细可能已调整，抛异常触发整体回滚
                    raise ApiError(f"盘点调整失败：{message}", 400)
            conn.execute(
                text("""
                    UPDATE stock_check_item
                    SET actual_qty = :actual, diff_qty = :diff
                    WHERE item_id = :id
                """),
                {"actual": actual, "diff": diff, "id": item_id},
            )
        conn.execute(
            text("UPDATE stock_check SET status = 3 WHERE check_id = :id"),
            {"id": check_id},
        )
    return ok(msg="盘点提交成功")


@router.post("/checkStock")
def check_stock(data: dict = Body(...)):
    """兼容旧版单条盘点：按指定库位/商品生成一张已完成盘点单并直接调整库存。"""
    ids, error = _validate_common(data)
    if error:
        return fail(400, error)
    warehouse_id, location_id, goods_id = ids
    valid, actual_qty = parse_int(data.get("actualQty"), "实盘数量")
    if not valid:
        return fail(400, "实盘数量必须为非负整数")
    remark, error = clean_text(data.get("remark"), "备注", 500)
    if error:
        return fail(400, error)
    batch_no = str(data.get("batchNo") or "").strip()[:50]
    with engine.begin() as conn:
        if not _check_location(conn, location_id, warehouse_id):
            return fail(400, "库位不属于所选仓库")
        book_qty = current_qty(conn, warehouse_id, location_id, goods_id, batch_no)
        diff_qty = actual_qty - book_qty
        no = next_no(conn, "stock_check", "check_no", "PD")
        if diff_qty:
            success, message = check_stock_delta(
                conn, warehouse_id, location_id, goods_id, batch_no, diff_qty,
                no, str(data.get("createBy") or "admin"),
            )
            if not success:
                return fail(400, message)
        result = conn.execute(
            text("""
                INSERT INTO stock_check
                    (check_no, scope, warehouse_id, goods_ids, total_items, status,
                     create_by, remark)
                VALUES (:no, 4, :w, :goodsIds, 1, 3, :operator, :remark)
            """),
            {"no": no, "w": warehouse_id, "goodsIds": str(goods_id),
             "operator": str(data.get("createBy") or "admin"), "remark": remark},
        )
        conn.execute(
            text("""
                INSERT INTO stock_check_item
                    (check_id, goods_id, location_id, batch_no,
                     book_qty, actual_qty, diff_qty)
                VALUES (:id, :g, :l, :b, :book, :actual, :diff)
            """),
            {"id": result.lastrowid, "g": goods_id, "l": location_id,
             "b": batch_no, "book": book_qty, "actual": actual_qty, "diff": diff_qty},
        )
    return ok(msg="盘点成功")


def _history_list(table_name, id_column, no_column, select_sql, from_sql, page_num, page_size, **filters):
    clauses = ["1 = 1"]
    params = {}
    for name, column, value in filters.items():
        valid, number = parse_int(value, name)
        if valid:
            clauses.append(f"{column} = :{name}")
            params[name] = number
    where = " AND ".join(clauses)
    offset, limit = page_params(page_num, page_size)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {from_sql} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"SELECT {select_sql} {from_sql} WHERE {where} ORDER BY t.create_time DESC, t.{id_column} DESC LIMIT :offset, :limit"),
            params,
        ).fetchall()
    return table([row_dict(row) for row in rows], total)


@router.get("/selectAdjustList")
def select_adjust_list(
    pageNum: int = 1, pageSize: int = 10, warehouseId: str = "", goodsId: str = "",
):
    filters = {}
    if warehouseId:
        filters["warehouseId"] = "t.warehouse_id"
    if goodsId:
        filters["goodsId"] = "t.goods_id"
    return _history_list(
        "stock_adjust", "adjust_id", "adjust_no",
        """
        t.adjust_id AS adjustId, t.adjust_no AS adjustNo,
        t.warehouse_id AS warehouseId, w.warehouse_name AS warehouseName,
        t.location_id AS locationId, l.location_code AS locationCode,
        t.goods_id AS goodsId, g.goods_name AS goodsName, g.goods_code AS goodsCode,
        t.batch_no AS batchNo, t.before_qty AS beforeQty,
        t.change_qty AS changeQty, t.after_qty AS afterQty,
        t.reason AS reason, t.create_by AS createBy,
        strftime('%Y-%m-%d %H:%M:%S', t.create_time) AS createTime,
        t.remark AS remark
        """,
        """
        FROM stock_adjust t
        JOIN warehouse w ON t.warehouse_id = w.warehouse_id
        JOIN location l ON t.location_id = l.location_id
        JOIN goods g ON t.goods_id = g.goods_id
        """,
        pageNum, pageSize, **filters
    )


@router.get("/selectTransferList")
def select_transfer_list(
    pageNum: int = 1, pageSize: int = 10, warehouseId: str = "", goodsId: str = "",
):
    filters = {}
    if warehouseId:
        filters["warehouseId"] = "t.warehouse_id"
    if goodsId:
        filters["goodsId"] = "t.goods_id"
    return _history_list(
        "stock_move", "move_id", "move_no",
        """
        t.move_id AS moveId, t.move_no AS moveNo,
        t.warehouse_id AS warehouseId, w.warehouse_name AS warehouseName,
        t.from_location_id AS fromLocationId, fl.location_code AS fromLocationCode,
        t.to_location_id AS toLocationId, tl.location_code AS toLocationCode,
        t.goods_id AS goodsId, g.goods_name AS goodsName, g.goods_code AS goodsCode,
        t.batch_no AS batchNo, t.qty AS qty, t.create_by AS createBy,
        strftime('%Y-%m-%d %H:%M:%S', t.create_time) AS createTime,
        t.remark AS remark
        """,
        """
        FROM stock_move t
        JOIN warehouse w ON t.warehouse_id = w.warehouse_id
        JOIN location fl ON t.from_location_id = fl.location_id
        JOIN location tl ON t.to_location_id = tl.location_id
        JOIN goods g ON t.goods_id = g.goods_id
        """,
        pageNum, pageSize, **filters
    )


@router.get("/selectCheckList")
def select_check_list(
    pageNum: int = 1, pageSize: int = 10,
    warehouseId: str = "", goodsId: str = "", status: str = "", scope: str = "",
):
    """盘点记录：按盘点单主表分页，商品条件通过明细快照过滤。"""
    clauses = ["1 = 1"]
    params = {}
    for name, column, raw in (
        ("warehouseId", "t.warehouse_id", warehouseId),
        ("status", "t.status", status),
        ("scope", "t.scope", scope),
    ):
        valid, number = parse_int(raw, name)
        if valid:
            clauses.append(f"{column} = :{name}")
            params[name] = number
    valid, goods = parse_int(goodsId, "商品")
    if valid:
        clauses.append("""
            EXISTS (SELECT 1 FROM stock_check_item ci
                    WHERE ci.check_id = t.check_id AND ci.goods_id = :goodsId)
        """)
        params["goodsId"] = goods
    where = " AND ".join(clauses)
    from_sql = """
        FROM stock_check t
        LEFT JOIN warehouse w ON t.warehouse_id = w.warehouse_id
        LEFT JOIN area a ON t.area_id = a.area_id
        LEFT JOIN goods_category gc ON t.category_id = gc.category_id
    """
    select_sql = """
        t.check_id AS checkId, t.check_no AS checkNo, t.scope AS scope,
        t.warehouse_id AS warehouseId, w.warehouse_name AS warehouseName,
        t.area_id AS areaId, a.area_name AS areaName,
        t.category_id AS categoryId, gc.category_name AS categoryName,
        t.goods_ids AS goodsIds, t.total_items AS totalItems, t.status AS status,
        t.create_by AS createBy,
        strftime('%Y-%m-%d %H:%M:%S', t.create_time) AS createTime,
        t.remark AS remark
    """
    offset, limit = page_params(pageNum, pageSize)
    params.update({"offset": offset, "limit": limit})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {from_sql} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {select_sql} {from_sql} WHERE {where}
                ORDER BY t.create_time DESC, t.check_id DESC
                LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    data = [row_dict(row) for row in rows]
    for item in data:
        item["scopeName"] = SCOPE_NAMES.get(item["scope"], "-")
        item["statusName"] = CHECK_STATUS_NAMES.get(item["status"], "-")
    return table(data, total)


# ==================== 仓库级库存真相与流水台账 ====================

def _ledger_rows(warehouse_id, goods_id, begin_time, end_time):
    """期初 + 入库 - 出库 + 其他变动 = 期末，按仓库+物料+时间区间追溯。"""
    begin = f"{begin_time} 00:00:00" if begin_time else "1970-01-01 00:00:00"
    end = f"{end_time} 23:59:59" if end_time else "9999-12-31 23:59:59"
    where = "log.warehouse_id = :warehouseId"
    params = {"warehouseId": warehouse_id, "begin": begin, "end": end}
    if goods_id:
        where += " AND log.goods_id = :goodsId"
        params["goodsId"] = goods_id
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT log.goods_id AS goodsId, g.goods_code AS goodsCode, g.goods_name AS goodsName,
                       SUM(CASE WHEN log.create_time < :begin THEN log.change_qty ELSE 0 END) AS openingQty,
                       SUM(CASE WHEN log.create_time BETWEEN :begin AND :end AND log.biz_type = 1
                                THEN log.change_qty ELSE 0 END) AS inQty,
                       SUM(CASE WHEN log.create_time BETWEEN :begin AND :end AND log.biz_type = 2
                                THEN -log.change_qty ELSE 0 END) AS outQty,
                       SUM(CASE WHEN log.create_time BETWEEN :begin AND :end AND log.biz_type IN (3,4,5,6)
                                THEN log.change_qty ELSE 0 END) AS otherQty
                FROM inventory_log log
                JOIN goods g ON log.goods_id = g.goods_id
                WHERE {where}
                GROUP BY log.goods_id, g.goods_code, g.goods_name
                ORDER BY g.goods_code ASC
            """),
            params,
        ).fetchall()
    data = []
    for row in rows:
        item = row_dict(row)
        item["closingQty"] = (
            int(item["openingQty"]) + int(item["inQty"])
            - int(item["outQty"]) + int(item["otherQty"])
        )
        data.append(item)
    return data


@router.get("/selectWarehouseInventoryList")
def select_warehouse_inventory_list(warehouseId: int, keyword: str = ""):
    """仓库级库存真相：按 warehouse_id + goods_id 唯一口径查询。"""
    clauses = ["wi.warehouse_id = :warehouseId"]
    params = {"warehouseId": warehouseId}
    if keyword and keyword.strip():
        clauses.append("(g.goods_name LIKE :keyword OR g.goods_code LIKE :keyword)")
        params["keyword"] = f"%{keyword.strip()}%"
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT wi.warehouse_id AS warehouseId, w.warehouse_name AS warehouseName,
                       wi.goods_id AS goodsId, g.goods_code AS goodsCode, g.goods_name AS goodsName,
                       wi.qty AS qty, wi.frozen_qty AS frozenQty,
                       wi.qty - wi.frozen_qty AS availableQty
                FROM warehouse_inventory wi
                LEFT JOIN warehouse w ON wi.warehouse_id = w.warehouse_id
                JOIN goods g ON wi.goods_id = g.goods_id
                WHERE {' AND '.join(clauses)}
                ORDER BY g.goods_code ASC
            """),
            params,
        ).fetchall()
    return ok([row_dict(row) for row in rows])


@router.get("/warehouseLedger")
def warehouse_ledger(
    warehouseId: int, goodsId: int | None = None,
    beginTime: str = "", endTime: str = "",
):
    """流水台账：支持仓库、物料、时间区间追溯与期初期末恒等式。"""
    return ok(_ledger_rows(warehouseId, goodsId, beginTime, endTime))


@router.get("/exportWarehouseLedger")
def export_warehouse_ledger(
    warehouseId: int, goodsId: int | None = None,
    beginTime: str = "", endTime: str = "",
):
    """导出与查询/报表/汇总完全同源的仓库级台账 CSV。"""
    rows = _ledger_rows(warehouseId, goodsId, beginTime, endTime)
    lines = ["物料编码,物料名称,期初,入库,出库,其他变动,期末"]
    for item in rows:
        lines.append(",".join([
            str(item["goodsCode"]), str(item["goodsName"]),
            str(item["openingQty"]), str(item["inQty"]), str(item["outQty"]),
            str(item["otherQty"]), str(item["closingQty"]),
        ]))
    content = "\ufeff" + "\n".join(lines) + "\n"
    return Response(content=content, media_type="text/csv; charset=utf-8")
