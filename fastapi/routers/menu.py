"""菜单管理接口（对齐 Java MenuController，前端代理指向 8000 时使用）。"""

from fastapi import APIRouter, Body
from sqlalchemy import bindparam, text

from core.database import engine, read_engine
from core.response import fail, ok

router = APIRouter(prefix="/system/menu", tags=["菜单管理"])

SELECT_COLUMNS = """
    menu_id AS menuId,
    menu_name AS menuName,
    parent_id AS parentId,
    menu_sort AS menuSort,
    path,
    component,
    menu_type AS menuType,
    icon,
    strftime('%Y-%m-%d %H:%M:%S', create_time) AS createTime
"""


def _row_dict(row):
    return dict(row._mapping)


def _all_menus(conn):
    return conn.execute(
        text(f"SELECT {SELECT_COLUMNS} FROM menu ORDER BY parent_id ASC, menu_sort ASC, menu_id ASC")
    ).fetchall()


@router.get("/selectMenuList")
def select_menu_list(menuName: str = ""):
    where = "1 = 1"
    params = {}
    if menuName and menuName.strip():
        where += " AND menu_name LIKE :menuName"
        params["menuName"] = f"%{menuName.strip()}%"
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM menu WHERE {where} ORDER BY parent_id ASC, menu_sort ASC, menu_id ASC"),
            params,
        ).fetchall()
    return ok([_row_dict(r) for r in rows])


@router.get("/selectMenuByMenuId/{menu_id}")
def select_menu_by_id(menu_id: int):
    with read_engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM menu WHERE menu_id = :id"), {"id": menu_id}
        ).fetchone()
    return ok(_row_dict(row) if row else None)


@router.get("/selectParentMenuList")
def select_parent_menu_list():
    with read_engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {SELECT_COLUMNS} FROM menu WHERE menu_type = 'M' ORDER BY menu_sort ASC, menu_id ASC")
        ).fetchall()
    return ok([_row_dict(r) for r in rows])


def _check_name_unique(conn, name, exclude_id=None):
    for row in _all_menus(conn):
        item = _row_dict(row)
        if item["menuName"] == name and (exclude_id is None or item["menuId"] != exclude_id):
            return False
    return True


def _descendant_ids(conn, menu_id):
    all_items = [_row_dict(r) for r in _all_menus(conn)]
    result = []

    def walk(pid):
        for item in all_items:
            if item["parentId"] == pid:
                result.append(item["menuId"])
                walk(item["menuId"])

    walk(menu_id)
    return result


@router.post("/insertMenu")
def insert_menu(data: dict = Body(...)):
    name = str(data.get("menuName") or "").strip()
    if not name:
        return fail(400, "菜单名称不能为空")
    parent_id = data.get("parentId", 0) or 0
    with engine.begin() as conn:
        if not _check_name_unique(conn, name):
            return fail(400, f"菜单名称{name}已存在")
        if parent_id != 0 and conn.execute(
            text("SELECT COUNT(*) FROM menu WHERE menu_id = :id"), {"id": parent_id}
        ).scalar() == 0:
            return fail(400, "上级菜单不存在")
        conn.execute(
            text("""
                INSERT INTO menu (menu_name, parent_id, menu_sort, path, component, menu_type, icon)
                VALUES (:menuName, :parentId, :menuSort, :path, :component, :menuType, :icon)
            """),
            {
                "menuName": name,
                "parentId": parent_id,
                "menuSort": data.get("menuSort", 0),
                "path": data.get("path"),
                "component": data.get("component"),
                "menuType": data.get("menuType") or "C",
                "icon": data.get("icon"),
            },
        )
    return ok(msg="新增成功")


@router.put("/updateMenu")
def update_menu(data: dict = Body(...)):
    menu_id = data.get("menuId")
    if not menu_id:
        return fail(400, "菜单ID不能为空")
    name = str(data.get("menuName") or "").strip()
    if not name:
        return fail(400, "菜单名称不能为空")
    parent_id = data.get("parentId", 0) or 0
    with engine.begin() as conn:
        if conn.execute(text("SELECT COUNT(*) FROM menu WHERE menu_id = :id"), {"id": menu_id}).scalar() == 0:
            return fail(400, "菜单不存在")
        if not _check_name_unique(conn, name, exclude_id=menu_id):
            return fail(400, f"菜单名称{name}已存在")
        if parent_id == menu_id:
            return fail(400, "上级菜单不能选择自己")
        if parent_id != 0:
            if conn.execute(text("SELECT COUNT(*) FROM menu WHERE menu_id = :id"), {"id": parent_id}).scalar() == 0:
                return fail(400, "上级菜单不存在")
            if parent_id in _descendant_ids(conn, menu_id):
                return fail(400, "上级菜单不能选择自己的子菜单")
        conn.execute(
            text("""
                UPDATE menu
                SET menu_name = :menuName, parent_id = :parentId, menu_sort = :menuSort,
                    path = :path, component = :component, menu_type = :menuType, icon = :icon
                WHERE menu_id = :menuId
            """),
            {
                "menuId": menu_id,
                "menuName": name,
                "parentId": parent_id,
                "menuSort": data.get("menuSort", 0),
                "path": data.get("path"),
                "component": data.get("component"),
                "menuType": data.get("menuType") or "C",
                "icon": data.get("icon"),
            },
        )
    return ok(msg="修改成功")


@router.delete("/deleteMenuByMenuId/{menu_id}")
def delete_menu(menu_id: int):
    with engine.begin() as conn:
        if conn.execute(
            text("SELECT COUNT(*) FROM menu WHERE parent_id = :id"), {"id": menu_id}
        ).scalar() > 0:
            return fail(400, "该菜单下存在子菜单，不允许删除")
        conn.execute(text("DELETE FROM menu WHERE menu_id = :id"), {"id": menu_id})
    return ok(msg="删除成功")
