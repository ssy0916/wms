"""库位管理接口（对齐原 Spring Boot 前端 API）。"""

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Body
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok, table

router = APIRouter(prefix="/wms/location", tags=["库位管理"])

SELECT_COLUMNS = """
    l.location_id AS locationId,
    l.area_id AS areaId,
    l.location_code AS locationCode,
    l.location_type AS locationType,
    strftime('%Y-%m-%d %H:%M:%S', l.create_time) AS createTime,
    l.remark,
    w.warehouse_id AS warehouseId,
    a.area_name AS areaName,
    w.warehouse_name AS warehouseName
"""

FROM_LOCATION = """
    FROM location l
    LEFT JOIN area a ON l.area_id = a.area_id
    LEFT JOIN warehouse w ON a.warehouse_id = w.warehouse_id
"""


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


def _validate_location(data):
    code = str(data.get("locationCode") or "").strip()
    if not code:
        return None, "库位编码不能为空"
    if len(code) > 50:
        return None, "库位编码长度不能超过50个字符"

    remark, error = _optional_text(data.get("remark"), "备注", 500)
    if error:
        return None, error

    area_value = data.get("areaId")
    if area_value is None or (isinstance(area_value, str) and not area_value.strip()):
        return None, "所属库区不能为空"
    valid, area_id = _parse_integer(area_value)
    if not valid:
        return None, "所属库区ID必须为整数"

    warehouse_value = data.get("warehouseId")
    warehouse_id = None
    if warehouse_value is not None and not (
        isinstance(warehouse_value, str) and not warehouse_value.strip()
    ):
        valid, warehouse_id = _parse_integer(warehouse_value)
        if not valid:
            return None, "所属仓库ID必须为整数"

    valid, location_type = _parse_integer(data.get("locationType"))
    if not valid or location_type < 1 or location_type > 4:
        return None, "库位类型必须为1至4"

    return {
        "areaId": area_id,
        "warehouseId": warehouse_id,
        "locationCode": code,
        "locationType": location_type,
        "remark": remark,
    }, None


def _check_area(conn, item):
    row = conn.execute(
        text("SELECT warehouse_id FROM area WHERE area_id = :id"),
        {"id": item["areaId"]},
    ).fetchone()
    if row is None:
        return "所属库区不存在"
    actual_warehouse_id = row[0]
    if item["warehouseId"] is not None and item["warehouseId"] != actual_warehouse_id:
        return "所选库区不属于当前仓库"
    item["warehouseId"] = actual_warehouse_id
    return None


def _check_code_unique(conn, item, location_id=None):
    params = {"areaId": item["areaId"], "code": item["locationCode"]}
    where = "area_id = :areaId AND location_code = :code"
    if location_id is not None:
        where += " AND location_id <> :id"
        params["id"] = location_id
    exists = conn.execute(
        text(f"SELECT COUNT(*) FROM location WHERE {where}"), params
    ).scalar()
    if exists:
        return f"当前库区下库位编码{item['locationCode']}已存在"
    return None


def _build_where(
    areaId: str = "",
    warehouseId: str = "",
    locationCode: str = "",
    locationType: str = "",
):
    clauses = ["1 = 1"]
    params = {}
    if str(areaId).strip():
        clauses.append("l.area_id = :areaId")
        params["areaId"] = int(str(areaId).strip())
    if str(warehouseId).strip():
        clauses.append("a.warehouse_id = :warehouseId")
        params["warehouseId"] = int(str(warehouseId).strip())
    if locationCode and locationCode.strip():
        clauses.append("l.location_code LIKE :locationCode")
        params["locationCode"] = f"%{locationCode.strip()}%"
    if str(locationType).strip():
        clauses.append("l.location_type = :locationType")
        params["locationType"] = int(str(locationType).strip())
    return " AND ".join(clauses), params


def _parse_ids(value):
    return [int(part) for part in value.split(",") if part.strip().isdigit()]


@router.get("/selectLocationList")
def select_location_list(
    pageNum: int = 1,
    pageSize: int = 10,
    areaId: str = "",
    warehouseId: str = "",
    locationCode: str = "",
    locationType: str = "",
):
    where, params = _build_where(areaId, warehouseId, locationCode, locationType)
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    params.update({"offset": offset, "limit": max(pageSize, 1)})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {FROM_LOCATION} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {SELECT_COLUMNS} {FROM_LOCATION}
                WHERE {where}
                ORDER BY l.area_id ASC, l.location_code ASC LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    return table([_row_dict(row) for row in rows], total)


@router.get("/selectLocationAll")
def select_location_all():
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_LOCATION} ORDER BY l.area_id ASC, l.location_code ASC")
        ).fetchall()
    return ok([_row_dict(row) for row in rows])


@router.get("/selectLocationByLocationId/{location_id}")
def select_location_by_id(location_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_LOCATION} WHERE l.location_id = :id"),
            {"id": location_id},
        ).fetchone()
    if row is None:
        return ok(None, "未找到该库位")
    return ok(_row_dict(row))


@router.post("/insertLocation")
def insert_location(data: dict = Body(...)):
    item, error = _validate_location(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_area(conn, item)
        if error:
            return fail(400, error)
        error = _check_code_unique(conn, item)
        if error:
            return fail(400, error)
        conn.execute(
            text("""
                INSERT INTO location (area_id, location_code, location_type, remark)
                VALUES (:areaId, :locationCode, :locationType, :remark)
            """),
            item,
        )
    return ok(msg="新增成功")


@router.put("/updateLocation")
def update_location(data: dict = Body(...)):
    location_value = data.get("locationId")
    if location_value is None or (isinstance(location_value, str) and not location_value.strip()):
        return fail(400, "库位ID不能为空")
    valid, location_id = _parse_integer(location_value)
    if not valid:
        return fail(400, "库位ID必须为整数")

    item, error = _validate_location(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_area(conn, item)
        if error:
            return fail(400, error)
        location_exists = conn.execute(
            text("SELECT COUNT(*) FROM location WHERE location_id = :id"),
            {"id": location_id},
        ).scalar()
        if not location_exists:
            return fail(400, "库位不存在或已被删除")
        error = _check_code_unique(conn, item, location_id)
        if error:
            return fail(400, error)
        item["locationId"] = location_id
        conn.execute(
            text("""
                UPDATE location
                SET area_id = :areaId,
                    location_code = :locationCode,
                    location_type = :locationType,
                    remark = :remark
                WHERE location_id = :locationId
            """),
            item,
        )
    return ok(msg="修改成功")


@router.delete("/deleteLocationByLocationIds/{location_ids}")
def delete_locations(location_ids: str):
    ids = _parse_ids(location_ids)
    if not ids:
        return fail(400, "请选择要删除的库位")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM location WHERE location_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        )
    return ok(msg="删除成功")
