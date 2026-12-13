"""商品管理接口（对齐原 Spring Boot 前端 API）。"""

import io
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok, table

router = APIRouter(prefix="/wms/goods", tags=["商品管理"])

SELECT_COLUMNS = """
    g.goods_id AS goodsId,
    g.goods_code AS goodsCode,
    g.goods_name AS goodsName,
    g.category_id AS categoryId,
    c.category_name AS categoryName,
    g.spec,
    g.unit,
    g.min_stock AS minStock,
    g.max_stock AS maxStock,
    strftime('%Y-%m-%d %H:%M:%S', g.create_time) AS createTime,
    g.remark,
    COALESCE((SELECT SUM(i.qty) FROM inventory i WHERE i.goods_id = g.goods_id), 0) AS totalQty,
    COALESCE((SELECT SUM(i.qty - i.frozen_qty) FROM inventory i WHERE i.goods_id = g.goods_id), 0) AS availableQty
"""

FROM_GOODS = """
    FROM goods g
    LEFT JOIN goods_category c ON c.category_id = g.category_id
"""

EXCEL_HEADERS = [
    "商品编码", "商品名称", "商品分类", "规格型号", "基本单位",
    "安全库存下限", "库存上限", "创建时间", "备注",
]


def _row_dict(row):
    return dict(row._mapping)


def _build_where(goodsCode: str = "", goodsName: str = "", categoryIds=None):
    clauses = ["1 = 1"]
    params = {}
    if goodsCode and goodsCode.strip():
        clauses.append("g.goods_code LIKE :goodsCode")
        params["goodsCode"] = f"%{goodsCode.strip()}%"
    if goodsName and goodsName.strip():
        clauses.append("g.goods_name LIKE :goodsName")
        params["goodsName"] = f"%{goodsName.strip()}%"
    if categoryIds is not None:
        if not categoryIds:
            clauses.append("1 = 0")
        else:
            placeholders = []
            for index, category_id in enumerate(categoryIds):
                key = f"categoryId_{index}"
                placeholders.append(f":{key}")
                params[key] = category_id
            clauses.append(f"g.category_id IN ({', '.join(placeholders)})")
    return " AND ".join(clauses), params


def _expand_category_ids(conn, categoryId: str = ""):
    """返回选中分类及其全部子孙分类ID；未选择分类时返回 None。"""
    if not str(categoryId).strip():
        return None
    try:
        root_id = int(categoryId)
    except (TypeError, ValueError):
        return []

    rows = conn.execute(text("SELECT category_id, parent_id FROM goods_category")).fetchall()
    children = {}
    for row in rows:
        children.setdefault(row[1], []).append(row[0])

    category_ids = []
    visited = set()
    pending = [root_id]
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        category_ids.append(current)
        pending.extend(children.get(current, []))
    return category_ids


def _parse_integer(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return False, None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return False, None
    if not number.is_finite() or number != number.to_integral_value():
        return False, None
    return True, int(number)


def _optional_text(value):
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _validate_goods(data):
    code = str(data.get("goodsCode") or "").strip()
    name = str(data.get("goodsName") or "").strip()
    if not code:
        return None, "商品编码不能为空"
    if not name:
        return None, "商品名称不能为空"
    if len(code) > 50:
        return None, "商品编码长度不能超过50个字符"
    if len(name) > 100:
        return None, "商品名称长度不能超过100个字符"

    category_value = data.get("categoryId")
    if category_value is None or (isinstance(category_value, str) and not category_value.strip()):
        return None, "商品分类不能为空"
    valid, category_id = _parse_integer(category_value)
    if not valid:
        return None, "商品分类ID必须为整数"

    min_value = data.get("minStock")
    if min_value is None or (isinstance(min_value, str) and not min_value.strip()):
        min_stock = 0
    else:
        valid, min_stock = _parse_integer(min_value)
        if not valid:
            return None, "安全库存下限必须为整数"
    if min_stock < 0:
        return None, "安全库存下限不能小于0"

    max_value = data.get("maxStock")
    if max_value is None or (isinstance(max_value, str) and not max_value.strip()):
        max_stock = None
    else:
        valid, max_stock = _parse_integer(max_value)
        if not valid:
            return None, "库存上限必须为整数"
        if max_stock < 0:
            return None, "库存上限不能小于0"
        if max_stock < min_stock:
            return None, "库存上限不能小于安全库存下限"

    spec = _optional_text(data.get("spec"))
    unit = _optional_text(data.get("unit"))
    remark = _optional_text(data.get("remark"))
    if spec is not None and len(spec) > 100:
        return None, "规格型号长度不能超过100个字符"
    if unit is not None and len(unit) > 20:
        return None, "基本单位长度不能超过20个字符"
    if remark is not None and len(remark) > 500:
        return None, "备注长度不能超过500个字符"

    return {
        "goodsCode": code,
        "goodsName": name,
        "categoryId": category_id,
        "spec": spec,
        "unit": unit,
        "minStock": min_stock,
        "maxStock": max_stock,
        "remark": remark,
    }, None


def _check_category_and_code(conn, item, goods_id=None):
    category_exists = conn.execute(
        text("SELECT COUNT(*) FROM goods_category WHERE category_id = :id"),
        {"id": item["categoryId"]},
    ).scalar()
    if not category_exists:
        return "商品分类不存在"

    if goods_id is None:
        code_exists = conn.execute(
            text("SELECT COUNT(*) FROM goods WHERE goods_code = :code"),
            {"code": item["goodsCode"]},
        ).scalar()
    else:
        code_exists = conn.execute(
            text("SELECT COUNT(*) FROM goods WHERE goods_code = :code AND goods_id <> :id"),
            {"code": item["goodsCode"], "id": goods_id},
        ).scalar()
    if code_exists:
        return "商品编码已存在"
    return None


def _insert_goods(conn, item):
    conn.execute(
        text("""
            INSERT INTO goods
                (goods_code, goods_name, category_id, spec, unit, min_stock, max_stock, remark)
            VALUES
                (:goodsCode, :goodsName, :categoryId, :spec, :unit, :minStock, :maxStock, :remark)
        """),
        item,
    )


@router.get("/selectGoodsList")
def select_goods_list(
    pageNum: int = 1,
    pageSize: int = 10,
    goodsCode: str = "",
    goodsName: str = "",
    categoryId: str = "",
):
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    with read_engine.connect() as conn:
        category_ids = _expand_category_ids(conn, categoryId)
        where, params = _build_where(goodsCode, goodsName, category_ids)
        params.update({"offset": offset, "limit": max(pageSize, 1)})
        total = conn.execute(text(f"SELECT COUNT(*) FROM goods g WHERE {where}"), params).scalar()
        rows = conn.execute(
            text(f"""
                SELECT {SELECT_COLUMNS} {FROM_GOODS}
                WHERE {where} ORDER BY g.goods_id DESC LIMIT :offset, :limit
            """),
            params,
        ).fetchall()
    return table([_row_dict(r) for r in rows], total)


@router.get("/selectGoodsListAll")
def select_goods_list_all(goodsCode: str = "", goodsName: str = "", categoryId: str = ""):
    with read_engine.connect() as conn:
        category_ids = _expand_category_ids(conn, categoryId)
        where, params = _build_where(goodsCode, goodsName, category_ids)
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_GOODS} WHERE {where} ORDER BY g.goods_id DESC"),
            params,
        ).fetchall()
    return table([_row_dict(r) for r in rows])


@router.get("/selectGoodsByGoodsId/{goods_id}")
def select_goods_by_id(goods_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_GOODS} WHERE g.goods_id = :id"),
            {"id": goods_id},
        ).fetchone()
    if row is None:
        return ok(None, "未找到该商品")
    return ok(_row_dict(row))


@router.post("/insertGoods")
def insert_goods(data: dict = Body(...)):
    item, error = _validate_goods(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        error = _check_category_and_code(conn, item)
        if error:
            return fail(400, error)
        _insert_goods(conn, item)
    return ok(msg="新增成功")


@router.put("/updateGoods")
def update_goods(data: dict = Body(...)):
    goods_id = data.get("goodsId")
    if not goods_id:
        return fail(400, "商品ID不能为空")
    item, error = _validate_goods(data)
    if error:
        return fail(400, error)
    with engine.begin() as conn:
        goods_exists = conn.execute(
            text("SELECT COUNT(*) FROM goods WHERE goods_id = :id"), {"id": goods_id}
        ).scalar()
        if not goods_exists:
            return fail(400, "商品不存在或已被删除")
        error = _check_category_and_code(conn, item, goods_id)
        if error:
            return fail(400, error)
        item["goodsId"] = goods_id
        conn.execute(
            text("""
                UPDATE goods
                SET goods_code = :goodsCode,
                    goods_name = :goodsName,
                    category_id = :categoryId,
                    spec = :spec,
                    unit = :unit,
                    min_stock = :minStock,
                    max_stock = :maxStock,
                    remark = :remark
                WHERE goods_id = :goodsId
            """),
            item,
        )
    return ok(msg="修改成功")


@router.delete("/deleteGoodsByGoodsId/{goods_id}")
def delete_goods(goods_id: int):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM goods WHERE goods_id = :id"), {"id": goods_id})
    return ok(msg="删除成功")


@router.delete("/deleteGoodsByGoodsIds/{goods_ids}")
def delete_goods_by_ids(goods_ids: str):
    ids = [int(x) for x in goods_ids.split(",") if x.strip().isdigit()]
    if not ids:
        return fail(400, "请选择要删除的商品")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM goods WHERE goods_id IN :ids").bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        )
    return ok(msg="删除成功")


@router.get("/importTemplate")
def import_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "商品"
    ws.append(EXCEL_HEADERS)
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = quote("商品导入模板.xlsx")
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment;filename*=utf-8''{filename}"},
    )


@router.post("/importData")
async def import_data(file: UploadFile = File(...)):
    try:
        wb = load_workbook(file.file, read_only=True, data_only=True)
        ws = wb.active
        errors = []
        success = 0
        with engine.begin() as conn:
            for index, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                code = str(row[0] or "").strip() if len(row) > 0 else ""
                name = str(row[1] or "").strip() if len(row) > 1 else ""
                category_name = str(row[2] or "").strip() if len(row) > 2 else ""
                if not code:
                    errors.append(f"第{index}行：商品编码不能为空")
                    continue
                if not name:
                    errors.append(f"第{index}行：商品名称不能为空")
                    continue
                if not category_name:
                    errors.append(f"第{index}行：商品分类不能为空")
                    continue

                categories = conn.execute(
                    text("SELECT category_id FROM goods_category WHERE category_name = :name"),
                    {"name": category_name},
                ).fetchall()
                if not categories:
                    errors.append(f"第{index}行：商品分类不存在")
                    continue
                if len(categories) > 1:
                    errors.append(f"第{index}行：商品分类名称重复")
                    continue

                item, error = _validate_goods({
                    "goodsCode": code,
                    "goodsName": name,
                    "categoryId": categories[0][0],
                    "spec": row[3] if len(row) > 3 else None,
                    "unit": row[4] if len(row) > 4 else None,
                    "minStock": row[5] if len(row) > 5 else None,
                    "maxStock": row[6] if len(row) > 6 else None,
                    "remark": row[8] if len(row) > 8 else None,
                })
                if error:
                    errors.append(f"第{index}行：{error}")
                    continue
                code_exists = conn.execute(
                    text("SELECT COUNT(*) FROM goods WHERE goods_code = :code"),
                    {"code": item["goodsCode"]},
                ).scalar()
                if code_exists:
                    errors.append(f"第{index}行：商品编码已存在")
                    continue
                _insert_goods(conn, item)
                success += 1
        result = ok(msg=f"导入完成：成功{success}条，失败{len(errors)}条")
        result["errors"] = errors
        return result
    except Exception as exc:
        return fail(500, f"解析 Excel 失败：{exc}")


@router.get("/export")
def export_goods(goodsCode: str = "", goodsName: str = "", categoryId: str = ""):
    with read_engine.connect() as conn:
        category_ids = _expand_category_ids(conn, categoryId)
        where, params = _build_where(goodsCode, goodsName, category_ids)
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} {FROM_GOODS} WHERE {where} ORDER BY g.goods_id DESC"),
            params,
        ).fetchall()

    wb = Workbook()
    ws = wb.active
    ws.title = "商品"
    ws.append(EXCEL_HEADERS)
    for row in rows:
        item = _row_dict(row)
        ws.append([
            item["goodsCode"], item["goodsName"], item["categoryName"], item["spec"],
            item["unit"], item["minStock"], item["maxStock"], item["createTime"], item["remark"],
        ])
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = quote("商品数据.xlsx")
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment;filename*=utf-8''{filename}"},
    )
