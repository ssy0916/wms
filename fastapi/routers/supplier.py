"""供应商管理接口（对齐原 Spring Boot 前端 API）。"""

import io
from urllib.parse import quote

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok, table

router = APIRouter(prefix="/wms/supplier", tags=["供应商管理"])

SELECT_COLUMNS = """
    supplier_id AS supplierId,
    supplier_code AS supplierCode,
    supplier_name AS supplierName,
    contact,
    phone,
    address,
    status,
    create_by AS createBy,
    strftime('%Y-%m-%d %H:%M:%S', create_time) AS createTime,
    update_by AS updateBy,
    strftime('%Y-%m-%d %H:%M:%S', update_time) AS updateTime,
    remark
"""


def _row_dict(row):
    return dict(row._mapping)


def _build_where(supplierCode: str = "", supplierName: str = "", status: str = ""):
    clauses = ["1 = 1"]
    params = {}
    if supplierCode and supplierCode.strip():
        clauses.append("supplier_code LIKE :supplierCode")
        params["supplierCode"] = f"%{supplierCode.strip()}%"
    if supplierName and supplierName.strip():
        clauses.append("supplier_name LIKE :supplierName")
        params["supplierName"] = f"%{supplierName.strip()}%"
    if str(status).strip():
        clauses.append("status = :status")
        params["status"] = int(status)
    return " AND ".join(clauses), params


@router.get("/selectSupplierList")
def select_supplier_list(
    pageNum: int = 1,
    pageSize: int = 10,
    supplierCode: str = "",
    supplierName: str = "",
    status: str = "",
):
    where, params = _build_where(supplierCode, supplierName, status)
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    params.update({"offset": offset, "limit": max(pageSize, 1)})
    with read_engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) FROM supplier WHERE {where}"), params).scalar()
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM supplier WHERE {where} ORDER BY supplier_id DESC LIMIT :offset, :limit"),
            params,
        ).fetchall()
    return table([_row_dict(r) for r in rows], total)


@router.get("/selectSupplierListAll")
def select_supplier_list_all(supplierCode: str = "", supplierName: str = "", status: str = ""):
    where, params = _build_where(supplierCode, supplierName, status)
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM supplier WHERE {where} ORDER BY supplier_id DESC"), params
        ).fetchall()
    return table([_row_dict(r) for r in rows])


@router.get("/selectSupplierBySupplierId/{supplier_id}")
def select_supplier_by_id(supplier_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM supplier WHERE supplier_id = :id"), {"id": supplier_id}
        ).fetchone()
    if row is None:
        return ok(None, "未找到该供应商")
    return ok(_row_dict(row))


@router.post("/insertSupplier")
def insert_supplier(data: dict = Body(...)):
    code = str(data.get("supplierCode") or "").strip()
    name = str(data.get("supplierName") or "").strip()
    if not code or not name:
        return fail(400, "供应商编码和名称不能为空")
    with engine.begin() as conn:
        exists = conn.execute(
            text("SELECT COUNT(*) FROM supplier WHERE supplier_code = :code"), {"code": code}
        ).scalar()
        if exists:
            return fail(400, "供应商编码已存在")
        conn.execute(
            text("""
                INSERT INTO supplier
                    (supplier_code, supplier_name, contact, phone, address, status,
                     create_by, remark)
                VALUES
                    (:supplierCode, :supplierName, :contact, :phone, :address, :status,
                     :createBy, :remark)
            """),
            {
                "supplierCode": code,
                "supplierName": name,
                "contact": data.get("contact"),
                "phone": data.get("phone"),
                "address": data.get("address"),
                "status": data.get("status", 1),
                "createBy": data.get("createBy") or "admin",
                "remark": data.get("remark"),
            },
        )
    return ok(msg="新增成功")


@router.put("/updateSupplier")
def update_supplier(data: dict = Body(...)):
    supplier_id = data.get("supplierId")
    if not supplier_id:
        return fail(400, "供应商ID不能为空")
    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE supplier
                SET supplier_code = :supplierCode,
                    supplier_name = :supplierName,
                    contact = :contact,
                    phone = :phone,
                    address = :address,
                    status = :status,
                    update_by = :updateBy,
                    update_time = datetime('now', 'localtime'),
                    remark = :remark
                WHERE supplier_id = :supplierId
            """),
            {
                "supplierId": supplier_id,
                "supplierCode": str(data.get("supplierCode") or "").strip(),
                "supplierName": str(data.get("supplierName") or "").strip(),
                "contact": data.get("contact"),
                "phone": data.get("phone"),
                "address": data.get("address"),
                "status": data.get("status", 1),
                "updateBy": data.get("updateBy") or "admin",
                "remark": data.get("remark"),
            },
        )
    return ok(msg="修改成功")


@router.delete("/deleteSupplierBySupplierId/{supplier_id}")
def delete_supplier(supplier_id: int):
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM supplier WHERE supplier_id = :id"), {"id": supplier_id}
        )
    return ok(msg="删除成功")


@router.delete("/deleteSupplierBySupplierIds/{supplier_ids}")
def delete_suppliers(supplier_ids: str):
    ids = [int(x) for x in supplier_ids.split(",") if x.strip().isdigit()]
    if not ids:
        return fail(400, "请选择要删除的供应商")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM supplier WHERE supplier_id IN :ids").bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        )
    return ok(msg="删除成功")


@router.post("/import")
async def import_supplier(file: UploadFile = File(...)):
    try:
        wb = load_workbook(file.file, read_only=True, data_only=True)
        ws = wb.active
        errors = []
        success = 0
        with engine.begin() as conn:
            for index, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                code = str(row[0] or "").strip() if len(row) > 0 else ""
                name = str(row[1] or "").strip() if len(row) > 1 else ""
                if not code or not name:
                    errors.append(f"第{index}行：供应商编码和名称不能为空")
                    continue
                exists = conn.execute(
                    text("SELECT COUNT(*) FROM supplier WHERE supplier_code = :code"), {"code": code}
                ).scalar()
                if exists:
                    errors.append(f"第{index}行：供应商编码已存在")
                    continue
                conn.execute(
                    text("""
                        INSERT INTO supplier
                            (supplier_code, supplier_name, contact, phone, address, status, create_by, remark)
                        VALUES
                            (:code, :name, :contact, :phone, :address, :status, :createBy, :remark)
                    """),
                    {
                        "code": code,
                        "name": name,
                        "contact": row[2] if len(row) > 2 else None,
                        "phone": row[3] if len(row) > 3 else None,
                        "address": row[4] if len(row) > 4 else None,
                        "status": row[5] if len(row) > 5 and row[5] is not None else 1,
                        "createBy": "admin",
                        "remark": row[6] if len(row) > 6 else None,
                    },
                )
                success += 1
        result = ok(msg=f"导入完成：成功{success}条，失败{len(errors)}条")
        result["errors"] = errors
        return result
    except Exception as exc:
        return fail(500, f"解析 Excel 失败：{exc}")


@router.get("/export")
def export_supplier(
    supplierCode: str = "",
    supplierName: str = "",
    status: str = "",
):
    where, params = _build_where(supplierCode, supplierName, status)
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM supplier WHERE {where} ORDER BY supplier_id DESC"), params
        ).fetchall()

    wb = Workbook()
    ws = wb.active
    ws.title = "供应商"
    ws.append(["供应商编码", "供应商名称", "联系人", "联系电话", "地址", "状态", "创建时间", "备注"])
    for row in rows:
        item = _row_dict(row)
        ws.append([
            item["supplierCode"], item["supplierName"], item["contact"], item["phone"],
            item["address"], "启用" if item["status"] == 1 else "停用", item["createTime"], item["remark"],
        ])
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = quote("供应商数据.xlsx")
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment;filename*=utf-8''{filename}"},
    )
