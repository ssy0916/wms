"""统一的 JSON 响应结构，兼容前端 TableDataInfo / AjaxResult。"""

from typing import Any


def ok(data: Any = None, msg: str = "操作成功") -> dict:
    return {"code": 200, "msg": msg, "data": data}


def table(rows: list, total: int | None = None, msg: str = "查询列表成功") -> dict:
    return {
        "code": 200,
        "msg": msg,
        "rows": rows,
        "total": len(rows) if total is None else total,
    }


def fail(code: int, msg: str) -> dict:
    return {"code": code, "msg": msg}


def ajax_success(msg: str = "操作成功") -> dict:
    """无数据返回的成功响应（删除/更新等场景）。"""
    return {"code": 200, "msg": msg}


def ajax_success_data(data: Any = None, msg: str = "操作成功") -> dict:
    """携带数据的成功响应（查询详情/列表等场景）。"""
    return {"code": 200, "msg": msg, "data": data}
