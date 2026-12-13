"""商品分类接口（教程版：平铺列表，前端递归组树）。"""

from fastapi import APIRouter, Body
from sqlalchemy import text

from core.database import engine, read_engine
from core.response import fail, ok

router = APIRouter(prefix="/wms/category", tags=["商品分类"])

SELECT_COLUMNS = """
    category_id AS categoryId,
    parent_id AS parentId,
    category_name AS categoryName,
    sort,
    strftime('%Y-%m-%d %H:%M:%S', create_time) AS createTime,
    remark
"""


def _row_dict(row):
    return dict(row._mapping)


def _fetch_all(conn, categoryName: str = ""):
    params = {}
    where = "1 = 1"
    if categoryName and categoryName.strip():
        where += " AND category_name LIKE :categoryName"
        params["categoryName"] = f"%{categoryName.strip()}%"
    return conn.execute(
        text(f"SELECT {SELECT_COLUMNS} FROM goods_category WHERE {where} ORDER BY sort ASC, category_id ASC"),
        params,
    ).fetchall()


def _build_tree(rows):
    nodes = {}
    for row in rows:
        item = _row_dict(row)
        item["children"] = []
        nodes[item["categoryId"]] = item
    roots = []
    for item in nodes.values():
        parent = nodes.get(item["parentId"])
        if parent is not None and item["parentId"] != 0:
            parent["children"].append(item)
        else:
            roots.append(item)
    return roots


@router.get("/selectCategoryList")
def select_category_list(categoryName: str = ""):
    with read_engine.connect() as conn:
        rows = _fetch_all(conn, categoryName)
    records = [_row_dict(r) for r in rows]
    for record in records:
        record["children"] = []
    return ok({
        "records": records,
        "total": len(records),
        "current": 1,
        "size": len(records),
        "pages": 1,
    })


@router.get("/selectCategoryByCategoryId/{category_id}")
def select_category_by_id(category_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM goods_category WHERE category_id = :id"), {"id": category_id}
        ).fetchone()
    if row is None:
        return ok(None, "未找到该分类")
    item = _row_dict(row)
    item["children"] = []
    return ok(item)


@router.get("/treeSelect")
def tree_select():
    """供父分类下拉/树形选择使用。"""
    with read_engine.connect() as conn:
        rows = _fetch_all(conn)
    return ok(_build_tree(rows))


@router.post("/insertCategory")
def insert_category(data: dict = Body(...)):
    name = str(data.get("categoryName") or "").strip()
    if not name:
        return fail(400, "分类名称不能为空")
    parent_id = data.get("parentId") or 0
    sort = data.get("sort") or 0
    with engine.begin() as conn:
        exists = conn.execute(
            text("SELECT COUNT(*) FROM goods_category WHERE category_name = :name"), {"name": name}
        ).scalar()
        if exists:
            return fail(400, "分类名称已存在")
        if parent_id != 0 and conn.execute(
            text("SELECT COUNT(*) FROM goods_category WHERE category_id = :id"), {"id": parent_id}
        ).scalar() == 0:
            return fail(400, "上级分类不存在")
        conn.execute(
            text("""
                INSERT INTO goods_category (parent_id, category_name, sort, remark)
                VALUES (:parentId, :name, :sort, :remark)
            """),
            {"parentId": parent_id, "name": name, "sort": sort, "remark": data.get("remark")},
        )
    return ok(msg="新增成功")


@router.put("/updateCategory")
def update_category(data: dict = Body(...)):
    category_id = data.get("categoryId")
    if not category_id:
        return fail(400, "分类ID不能为空")
    parent_id = data.get("parentId") or 0
    name = str(data.get("categoryName") or "").strip()
    if not name:
        return fail(400, "分类名称不能为空")
    if int(parent_id) == int(category_id):
        return fail(400, "上级分类不能选择自己")

    with engine.begin() as conn:
        # 沿父链向上查找，若遇到当前分类，说明选择了自己的子孙分类
        current = parent_id
        visited = set()
        while current and int(current) != 0:
            current = int(current)
            if current in visited:
                break
            visited.add(current)
            if current == int(category_id):
                return fail(400, "上级分类不能是自己的子孙分类")
            row = conn.execute(
                text("SELECT parent_id FROM goods_category WHERE category_id = :id"), {"id": current}
            ).fetchone()
            current = row[0] if row else 0

        exists = conn.execute(
            text("""
                SELECT COUNT(*) FROM goods_category
                WHERE category_name = :name AND category_id <> :id
            """),
            {"name": name, "id": category_id},
        ).scalar()
        if exists:
            return fail(400, "分类名称已存在")
        if parent_id != 0 and conn.execute(
            text("SELECT COUNT(*) FROM goods_category WHERE category_id = :id"), {"id": parent_id}
        ).scalar() == 0:
            return fail(400, "上级分类不存在")
        conn.execute(
            text("""
                UPDATE goods_category
                SET parent_id = :parentId,
                    category_name = :name,
                    sort = :sort,
                    remark = :remark
                WHERE category_id = :id
            """),
            {
                "id": category_id,
                "parentId": parent_id,
                "name": name,
                "sort": data.get("sort") or 0,
                "remark": data.get("remark"),
            },
        )
    return ok(msg="修改成功")


@router.delete("/deleteCategoryByCategoryId/{category_id}")
def delete_category(category_id: int):
    with engine.begin() as conn:
        child_count = conn.execute(
            text("SELECT COUNT(*) FROM goods_category WHERE parent_id = :id"), {"id": category_id}
        ).scalar()
        if child_count and child_count > 0:
            return fail(400, "该分类下存在子分类，不允许删除")
        goods_count = conn.execute(
            text("SELECT COUNT(*) FROM goods WHERE category_id = :id"), {"id": category_id}
        ).scalar()
        if goods_count and goods_count > 0:
            return fail(400, "该分类下存在商品，不允许删除")
        conn.execute(
            text("DELETE FROM goods_category WHERE category_id = :id"), {"id": category_id}
        )
    return ok(msg="删除成功")
