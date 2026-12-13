"""客户管理接口（对齐原 Spring Boot 前端 API）。"""

import io
from urllib.parse import quote

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok, table

router = APIRouter(prefix="/wms/customer", tags=["客户管理"])

SELECT_COLUMNS = """
    customer_id AS customerId,
    customer_name AS customerName,
    contact,
    phone,
    address,
    create_by AS createBy,
    strftime('%Y-%m-%d %H:%M:%S', create_time) AS createTime,
    remark
"""

EXCEL_HEADERS = ["客户名称", "联系人", "联系电话", "地址", "备注"]


def _row_dict(row):
    return dict(row._mapping)


def _build_where(customerName: str = "", contact: str = ""):
    clauses = ["1 = 1"]
    params = {}
    if customerName and customerName.strip():
        clauses.append("customer_name LIKE :customerName")
        params["customerName"] = f"%{customerName.strip()}%"
    if contact and contact.strip():
        clauses.append("contact LIKE :contact")
        params["contact"] = f"%{contact.strip()}%"
    return " AND ".join(clauses), params


@router.get("/selectCustomerList")
def select_customer_list(
    pageNum: int = 1,
    pageSize: int = 10,
    customerName: str = "",
    contact: str = "",
):
    where, params = _build_where(customerName, contact)
    offset = max(pageNum - 1, 0) * max(pageSize, 1)
    params.update({"offset": offset, "limit": max(pageSize, 1)})
    with read_engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) FROM customer WHERE {where}"), params).scalar()
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM customer WHERE {where} ORDER BY customer_id DESC LIMIT :offset, :limit"),
            params,
        ).fetchall()
    return table([_row_dict(r) for r in rows], total)


@router.get("/selectCustomerByCustomerId/{customer_id}")
def select_customer_by_id(customer_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM customer WHERE customer_id = :id"), {"id": customer_id}
        ).fetchone()
    if row is None:
        return ok(None, "未找到该客户")
    return ok(_row_dict(row))


@router.post("/insertCustomer")
def insert_customer(data: dict = Body(...)):
    name = str(data.get("customerName") or "").strip()
    if not name:
        return fail(400, "客户名称不能为空")
    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO customer
                    (customer_name, contact, phone, address, create_by, remark)
                VALUES
                    (:customerName, :contact, :phone, :address, :createBy, :remark)
            """),
            {
                "customerName": name,
                "contact": data.get("contact"),
                "phone": data.get("phone"),
                "address": data.get("address"),
                "createBy": data.get("createBy") or "admin",
                "remark": data.get("remark"),
            },
        )
    return ok(msg="新增成功")


@router.put("/updateCustomer")
def update_customer(data: dict = Body(...)):
    customer_id = data.get("customerId")
    if not customer_id:
        return fail(400, "客户ID不能为空")
    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE customer
                SET customer_name = :customerName,
                    contact = :contact,
                    phone = :phone,
                    address = :address,
                    remark = :remark
                WHERE customer_id = :customerId
            """),
            {
                "customerId": customer_id,
                "customerName": str(data.get("customerName") or "").strip(),
                "contact": data.get("contact"),
                "phone": data.get("phone"),
                "address": data.get("address"),
                "remark": data.get("remark"),
            },
        )
    return ok(msg="修改成功")


@router.get("/selectCustomerListAll")
def select_customer_list_all(customerName: str = "", contact: str = ""):
    where, params = _build_where(customerName, contact)
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM customer WHERE {where} ORDER BY customer_id DESC"),
            params,
        ).fetchall()
    return table([_row_dict(r) for r in rows], len(rows))


@router.delete("/deleteCustomerByCustomerId/{customer_id}")
def delete_customer(customer_id: int):
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM customer WHERE customer_id = :id"), {"id": customer_id}
        )
    return ok(msg="删除成功")


@router.delete("/deleteCustomerByCustomerIds/{customer_ids}")
def delete_customers(customer_ids: str):
    ids = [int(x) for x in customer_ids.split(",") if x.strip().isdigit()]
    if not ids:
        return fail(400, "请选择要删除的客户")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM customer WHERE customer_id IN :ids").bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        )
    return ok(msg="删除成功")


@router.get("/importTemplate")
def import_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "客户"
    ws.append(EXCEL_HEADERS)
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = quote("客户导入模板.xlsx")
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
                name = str(row[0] or "").strip() if len(row) > 0 else ""
                if not name:
                    errors.append(f"第{index}行：客户名称不能为空")
                    continue
                phone = str(row[2] or "").strip() if len(row) > 2 else ""
                if phone and len(phone) > 20:
                    errors.append(f"第{index}行：联系电话长度不能超过20位")
                    continue
                conn.execute(
                    text("""
                        INSERT INTO customer
                            (customer_name, contact, phone, address, create_by, remark)
                        VALUES
                            (:name, :contact, :phone, :address, :createBy, :remark)
                    """),
                    {
                        "name": name,
                        "contact": row[1] if len(row) > 1 else None,
                        "phone": phone or None,
                        "address": row[3] if len(row) > 3 else None,
                        "createBy": "admin",
                        "remark": row[4] if len(row) > 4 else None,
                    },
                )
                success += 1
        result = ok(msg=f"导入完成：成功{success}条，失败{len(errors)}条")
        result["errors"] = errors
        return result
    except Exception as exc:
        return fail(500, f"解析 Excel 失败：{exc}")


@router.get("/export")
def export_customer(customerName: str = "", contact: str = ""):
    where, params = _build_where(customerName, contact)
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM customer WHERE {where} ORDER BY customer_id DESC"), params
        ).fetchall()

    wb = Workbook()
    ws = wb.active
    ws.title = "客户"
    ws.append(EXCEL_HEADERS)
    for row in rows:
        item = _row_dict(row)
        ws.append([
            item["customerName"], item["contact"], item["phone"], item["address"], item["remark"]
        ])
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = quote("客户数据.xlsx")
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment;filename*=utf-8''{filename}"},
    )
