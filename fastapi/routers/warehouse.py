"""仓库管理接口（对齐原 Spring Boot 前端 API）。"""

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Body
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok, table

router = APIRouter(prefix="/wms/warehouse", tags=["仓库管理"])

SELECT_COLUMNS = """
    w.warehouse_id AS warehouseId,
    w.warehouse_code AS warehouseCode,
    w.warehouse_name AS warehouseName,
    w.address,
    strftime('%Y-%m-%d %H:%M:%S', w.create_time) AS createTime,
    w.remark
"""

FROM_WAREHOUSE = "FROM warehouse w"


def _row_dict(row):
    return dict(row._mapping)


def _parse_integer(value):
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return False, None
    if not number.is_finite() or number != number.to_integral_value():
        return False, None
    return True, int(number)


def _optional_text(value, field_name, max_length):
    if value is None:
        return None, None
    value = str(value).strip()
    if len(value) > max_length:
        return None, f"{field_name}长度不能超过{max_length}个字符"
    return value or None, None


def _validate_warehouse(data):
    code = str(data.get("warehouseCode") or "").strip()
    name = str(data.get("warehouseName") or "").strip()
    if not code:
        return None, "仓库编码不能为空"
    if len(code) > 50:
        return None, "仓库编码长度不能超过50个字符"
    if not name:
        return None, "仓库名称不能为空"
    if len(name) > 100:
        return None, "仓库名称长度不能超过100个字符"

    address, error = _optional_text(data.get("address"), "仓库地址", 255)
    if error:
        return None, error
    remark, error = _optional_text(data.get("remark"), "备注", 500)
    if error:
        return None, error
    return {
        "warehouseCode": code,
        "warehouseName": name,
        "address": address,
        "remark": remark,
    }, None


def _check_code_unique(conn, item, warehouse_id=None):
    params = {"code": item["warehouseCode"]}
    where = "warehouse_code = :code"
    if warehouse_id is not None:
        where += " AND warehouse_id <> :id"
        params["id"] = warehouse_id
    exists = conn.execute(
        text(f"SELECT COUNT(*) FROM warehouse WHERE {where}"), params
    ).scalar()
    if exists:
        return f"仓库编码{item['warehouseCode']}已存在"
    return None


def _build_where(warehouseCode: str = "", warehouseName: str = ""):
    clauses = ["1 = 1"]
    params = {}
    if warehouseCode and warehouseCode.strip():
        clauses.append("w.warehouse_code LIKE :warehouseCode")
        params["warehouseCode"] = f"%{warehouseCode.strip()}%"
    if warehouseName and warehouseName.strip():
        clauses.append("w.warehouse_name LIKE :warehouseName")
        params["warehouseName"] = f"%{warehouseName.strip()}%"
    return " AND ".join(clauses), params


def _parse_ids(value):
    return [int(part) for part in value.split(",") if part.strip().isdigit()]


@router.get("/selectWarehouseList")
def select_warehouse_list(
    pageNum: int = 1,
    pageSize: int = 10,
    warehouseCode: str = "",
    warehouseName: str = "",
):
    where, params = _build_where(warehouseCode, warehouseName)
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    params.update({"offset": offset, "limit": max(pageSize, 1)})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {FROM_WAREHOUSE} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {SELECT_COLUMNS} {FROM_WAREHOUSE}
                WHERE {where} ORDER BY w.warehouse_code ASC LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    return table([_row_dict(row) for row in rows], total)


@router.get("/selectWarehouseAll")
def select_warehouse_all():
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_WAREHOUSE} ORDER BY w.warehouse_code ASC")
        ).fetchall()
    return ok([_row_dict(row) for row in rows])


@router.get("/selectWarehouseTree")
def select_warehouse_tree():
    from .area import FROM_AREA, SELECT_COLUMNS as AREA_COLUMNS
    from .location import FROM_LOCATION, SELECT_COLUMNS as LOCATION_COLUMNS

    with read_engine.connect() as conn:
        warehouse_rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_WAREHOUSE} ORDER BY w.warehouse_code ASC")
        ).fetchall()
        area_rows = conn.execute(
            text(f"SELECT {AREA_COLUMNS} {FROM_AREA} ORDER BY a.warehouse_id ASC, a.area_code ASC")
        ).fetchall()
        location_rows = conn.execute(
            text(f"SELECT {LOCATION_COLUMNS} {FROM_LOCATION} ORDER BY l.area_id ASC, l.location_code ASC")
        ).fetchall()

    location_map = {}
    for row in location_rows:
        item = _row_dict(row)
        location_map.setdefault(item["areaId"], []).append(item)

    area_map = {}
    for row in area_rows:
        item = _row_dict(row)
        item["children"] = location_map.get(item["areaId"], [])
        area_map.setdefault(item["warehouseId"], []).append(item)

    warehouses = []
    for row in warehouse_rows:
        item = _row_dict(row)
        item["children"] = area_map.get(item["warehouseId"], [])
        warehouses.append(item)
    return ok(warehouses)


@router.get("/selectWarehouseByWarehouseId/{warehouse_id}")
def select_warehouse_by_id(warehouse_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_WAREHOUSE} WHERE w.warehouse_id = :id"),
            {"id": warehouse_id},
        ).fetchone()
    if row is None:
        return ok(None, "未找到该仓库")
    return ok(_row_dict(row))


@router.post("/insertWarehouse")
def insert_warehouse(data: dict = Body(...)):
    item, error = _validate_warehouse(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_code_unique(conn, item)
        if error:
            return fail(400, error)
        conn.execute(
            text("""
                INSERT INTO warehouse (warehouse_code, warehouse_name, address, remark)
                VALUES (:warehouseCode, :warehouseName, :address, :remark)
            """),
            item,
        )
    return ok(msg="新增成功")


@router.put("/updateWarehouse")
def update_warehouse(data: dict = Body(...)):
    warehouse_value = data.get("warehouseId")
    if warehouse_value is None or (isinstance(warehouse_value, str) and not warehouse_value.strip()):
        return fail(400, "仓库ID不能为空")
    valid, warehouse_id = _parse_integer(warehouse_value)
    if not valid:
        return fail(400, "仓库ID必须为整数")

    item, error = _validate_warehouse(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        warehouse_exists = conn.execute(
            text("SELECT COUNT(*) FROM warehouse WHERE warehouse_id = :id"),
            {"id": warehouse_id},
        ).scalar()
        if not warehouse_exists:
            return fail(400, "仓库不存在或已被删除")
        error = _check_code_unique(conn, item, warehouse_id)
        if error:
            return fail(400, error)
        item["warehouseId"] = warehouse_id
        conn.execute(
            text("""
                UPDATE warehouse
                SET warehouse_code = :warehouseCode,
                    warehouse_name = :warehouseName,
                    address = :address,
                    remark = :remark
                WHERE warehouse_id = :warehouseId
            """),
            item,
        )
    return ok(msg="修改成功")


@router.delete("/deleteWarehouseByWarehouseIds/{warehouse_ids}")
def delete_warehouses(warehouse_ids: str):
    ids = _parse_ids(warehouse_ids)
    if not ids:
        return fail(400, "请选择要删除的仓库")
    with engine.begin() as conn:
        # 先校验全部仓库，避免部分删除后才发现某个仓库仍有库区。
        for warehouse_id in ids:
            area_count = conn.execute(
                text("SELECT COUNT(*) FROM area WHERE warehouse_id = :id"),
                {"id": warehouse_id},
            ).scalar()
            if area_count:
                return fail(400, "该仓库下存在库区，不允许删除")
        conn.execute(
            text("DELETE FROM warehouse WHERE warehouse_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        )
    return ok(msg="删除成功")
