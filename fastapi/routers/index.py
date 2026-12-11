"""根路由：服务探活。"""

from fastapi import APIRouter

from core.response import ok

router = APIRouter(tags=["index"])


@router.get("/")
def index():
    """服务探活：前端用 GET / 判断后端是否已启动。"""
    return ok(msg="WMS FastAPI 后端运行中")
