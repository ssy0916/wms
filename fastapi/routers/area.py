"""库区管理接口（对齐原 Spring Boot 前端 API）。"""

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Body
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok, table

router = APIRouter(prefix="/wms/area", tags=["库区管理"])

SELECT_COLUMNS = """
    a.area_id AS areaId,
    a.warehouse_id AS warehouseId,
    a.area_code AS areaCode,
    a.area_name AS areaName,
    a.area_type AS areaType,
    strftime('%Y-%m-%d %H:%M:%S', a.create_time) AS createTime,
    a.remark,
    w.warehouse_name AS warehouseName
"""

FROM_AREA = """
    FROM area a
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


def _validate_area(data):
    code = str(data.get("areaCode") or "").strip()
    name = str(data.get("areaName") or "").strip()
    if not code:
        return None, "库区编码不能为空"
    if len(code) > 50:
        return None, "库区编码长度不能超过50个字符"
    if not name:
        return None, "库区名称不能为空"
    if len(name) > 100:
        return None, "库区名称长度不能超过100个字符"

    remark, error = _optional_text(data.get("remark"), "备注", 500)
    if error:
        return None, error

    warehouse_value = data.get("warehouseId")
    if warehouse_value is None or (isinstance(warehouse_value, str) and not warehouse_value.strip()):
        return None, "所属仓库不能为空"
    valid, warehouse_id = _parse_integer(warehouse_value)
    if not valid:
        return None, "所属仓库ID必须为整数"

    valid, area_type = _parse_integer(data.get("areaType"))
    if not valid or area_type < 1 or area_type > 5:
        return None, "库区类型必须为1至5"

    return {
        "warehouseId": warehouse_id,
        "areaCode": code,
        "areaName": name,
        "areaType": area_type,
        "remark": remark,
    }, None


def _check_warehouse(conn, warehouse_id):
    exists = conn.execute(
        text("SELECT COUNT(*) FROM warehouse WHERE warehouse_id = :id"),
        {"id": warehouse_id},
    ).scalar()
    if not exists:
        return "所属仓库不存在"
    return None


def _check_code_unique(conn, item, area_id=None):
    params = {"warehouseId": item["warehouseId"], "code": item["areaCode"]}
    where = "warehouse_id = :warehouseId AND area_code = :code"
    if area_id is not None:
        where += " AND area_id <> :id"
        params["id"] = area_id
    exists = conn.execute(
        text(f"SELECT COUNT(*) FROM area WHERE {where}"), params
    ).scalar()
    if exists:
        return f"当前仓库下库区编码{item['areaCode']}已存在"
    return None


def _build_where(warehouseId: str = "", areaCode: str = "", areaName: str = "", areaType: str = ""):
    clauses = ["1 = 1"]
    params = {}
    if str(warehouseId).strip():
        clauses.append("a.warehouse_id = :warehouseId")
        params["warehouseId"] = int(str(warehouseId).strip())
    if areaCode and areaCode.strip():
        clauses.append("a.area_code LIKE :areaCode")
        params["areaCode"] = f"%{areaCode.strip()}%"
    if areaName and areaName.strip():
        clauses.append("a.area_name LIKE :areaName")
        params["areaName"] = f"%{areaName.strip()}%"
    if str(areaType).strip():
        clauses.append("a.area_type = :areaType")
        params["areaType"] = int(str(areaType).strip())
    return " AND ".join(clauses), params


def _parse_ids(value):
    return [int(part) for part in value.split(",") if part.strip().isdigit()]


@router.get("/selectAreaList")
def select_area_list(
    pageNum: int = 1,
    pageSize: int = 10,
    warehouseId: str = "",
    areaCode: str = "",
    areaName: str = "",
    areaType: str = "",
):
    where, params = _build_where(warehouseId, areaCode, areaName, areaType)
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    params.update({"offset": offset, "limit": max(pageSize, 1)})
    with read_engine.connect() as conn:
        total = conn.execute(
            text(f"SELECT COUNT(*) {FROM_AREA} WHERE {where}"), params
        ).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {SELECT_COLUMNS} {FROM_AREA}
                WHERE {where}
                ORDER BY a.warehouse_id ASC, a.area_code ASC LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    return table([_row_dict(row) for row in rows], total)


@router.get("/selectAreaAll")
def select_area_all():
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_AREA} ORDER BY a.warehouse_id ASC, a.area_code ASC")
        ).fetchall()
    return ok([_row_dict(row) for row in rows])


@router.get("/selectAreaByAreaId/{area_id}")
def select_area_by_id(area_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_AREA} WHERE a.area_id = :id"),
            {"id": area_id},
        ).fetchone()
    if row is None:
        return ok(None, "未找到该库区")
    return ok(_row_dict(row))


@router.post("/insertArea")
def insert_area(data: dict = Body(...)):
    item, error = _validate_area(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_warehouse(conn, item["warehouseId"])
        if error:
            return fail(400, error)
        error = _check_code_unique(conn, item)
        if error:
            return fail(400, error)
        conn.execute(
            text("""
                INSERT INTO area (warehouse_id, area_code, area_name, area_type, remark)
                VALUES (:warehouseId, :areaCode, :areaName, :areaType, :remark)
            """),
            item,
        )
    return ok(msg="新增成功")


@router.put("/updateArea")
def update_area(data: dict = Body(...)):
    area_value = data.get("areaId")
    if area_value is None or (isinstance(area_value, str) and not area_value.strip()):
        return fail(400, "库区ID不能为空")
    valid, area_id = _parse_integer(area_value)
    if not valid:
        return fail(400, "库区ID必须为整数")

    item, error = _validate_area(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_warehouse(conn, item["warehouseId"])
        if error:
            return fail(400, error)
        area_exists = conn.execute(
            text("SELECT COUNT(*) FROM area WHERE area_id = :id"), {"id": area_id}
        ).scalar()
        if not area_exists:
            return fail(400, "库区不存在或已被删除")
        error = _check_code_unique(conn, item, area_id)
        if error:
            return fail(400, error)
        item["areaId"] = area_id
        conn.execute(
            text("""
                UPDATE area
                SET warehouse_id = :warehouseId,
                    area_code = :areaCode,
                    area_name = :areaName,
                    area_type = :areaType,
                    remark = :remark
                WHERE area_id = :areaId
            """),
            item,
        )
    return ok(msg="修改成功")


@router.delete("/deleteAreaByAreaIds/{area_ids}")
def delete_areas(area_ids: str):
    ids = _parse_ids(area_ids)
    if not ids:
        return fail(400, "请选择要删除的库区")
    with engine.begin() as conn:
        # 先校验全部库区，避免部分删除后才发现某个库区仍有库位。
        for area_id in ids:
            location_count = conn.execute(
                text("SELECT COUNT(*) FROM location WHERE area_id = :id"),
                {"id": area_id},
            ).scalar()
            if location_count:
                return fail(400, "该库区下存在库位，不允许删除")
        conn.execute(
            text("DELETE FROM area WHERE area_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        )
    return ok(msg="删除成功")
