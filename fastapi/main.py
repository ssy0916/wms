"""
应用入口

启动方式（必须在本目录下执行，避免目录名 fastapi 与第三方库冲突）：
    cd fastapi
    python main.py                                      # 内置 8000 端口 + 热重载 + 彩色日志
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload  # 等价命令（需自行带 --use-colors）
"""

import copy
import logging
import os
import signal
from contextlib import asynccontextmanager
from multiprocessing import parent_process

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from uvicorn.config import LOGGING_CONFIG as UVICORN_LOGGING_CONFIG

from core.config import settings
from core.database import db_file, engine, read_engine
from core.deps import get_login_user
from core.exceptions import ApiError, AuthError, ForbiddenError
from core.init_db import init_database
from models.user import ROLE_ADMIN
from routers import ALL_ROUTERS

logger = logging.getLogger("wms")

os.system("")  # Windows 旧控制台启用 ANSI 颜色支持（PyCharm/新终端下无副作用）

HOST = "0.0.0.0"  # 监听地址：0.0.0.0 表示局域网可访问
PORT = 8000       # 监听端口：需与前端 Vite 代理目标一致

# ANSI 颜色码：终端彩色日志
_GREEN = "\033[92m"  # 成功/绿色
_RED = "\033[91m"    # 失败/红色
_CYAN = "\033[96m"   # 强调/青色
_GRAY = "\033[90m"   # 次要/灰色
_RESET = "\033[0m"   # 颜色重置


# ==================== 启动初始化与校验 ====================
def check_database() -> None:
    """启动时初始化 SQLite：自动建库建表（含索引/约束），空库写入演示账号与基础数据。"""
    print(f"正在初始化 SQLite 数据库：{db_file} ...")
    try:
        init_database()  # 幂等：已有表/数据不会重建或覆盖
        with engine.connect() as conn:
            version = conn.execute(text("SELECT sqlite_version()")).scalar()
            print(f"{_GREEN}[OK]{_RESET} 数据库就绪（SQLite {version}）")
    except Exception as e:
        print(f"{_RED}[FAIL]{_RESET} 数据库初始化失败，请检查 fastapi/data 目录是否可写")
        print(f"      原因：{e}")
        # --reload 模式下当前进程是 reloader 的子进程，需先终止主进程再退出
        if parent_process() is not None:
            try:
                os.kill(os.getppid(), signal.SIGTERM)
            except OSError:
                pass
        os._exit(1)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 启动：校验数据库 -> 输出启动成功提示
    check_database()
    print(f"{_GRAY}{'=' * 46}{_RESET}")
    print(f"{_GREEN}后端服务启动成功{_RESET}")
    print(f"访问地址：{_CYAN}http://localhost:{PORT}{_RESET}")
    print(f"{_GRAY}{'=' * 46}{_RESET}")
    yield
    # 关闭：释放读/写数据库连接池
    engine.dispose()
    read_engine.dispose()


app = FastAPI(
    title="WMS 仓储管理系统",
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

# ==================== 统一认证/鉴权中间件 ====================
_WRITE_METHODS = {"POST", "PUT", "DELETE", "PATCH"}


@app.middleware("http")
async def rbac_middleware(request: Request, call_next):
    """
    /wms/* 业务接口统一鉴权：
    - 未携带/携带非法或过期令牌 -> HTTP 401；
    - 普通用户执行写操作(POST/PUT/DELETE/PATCH) -> HTTP 403（角色仅 admin/user，user 只读）。
    /agent/* 由各端点的 LoginUserDep 自行校验；/auth/login、文档页等公开。
    """
    path = request.url.path
    if request.method != "OPTIONS" and path.startswith("/wms"):
        try:
            login_user = await run_in_threadpool(get_login_user, request)
        except AuthError as e:
            return JSONResponse(status_code=401, content={"code": 401, "msg": e.msg})
        if request.method in _WRITE_METHODS and login_user.role != ROLE_ADMIN:
            return JSONResponse(
                status_code=403,
                content={"code": 403, "msg": "该操作需要管理员权限"},
            )
    return await call_next(request)


# 跨域配置（白名单来自 .env，最后注册以包住鉴权中间件）
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_allow_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=1800,
)


# ==================== 异常处理 ====================
@app.exception_handler(AuthError)
async def auth_error_handler(request: Request, exc: AuthError):
    """认证失败：HTTP 401 + {code: 401, msg}。"""
    return JSONResponse(status_code=401, content={"code": 401, "msg": exc.msg})


@app.exception_handler(ForbiddenError)
async def forbidden_error_handler(request: Request, exc: ForbiddenError):
    """已登录但角色不足：HTTP 403 + {code: 403, msg}。"""
    return JSONResponse(status_code=403, content={"code": 403, "msg": exc.msg})


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    """业务异常（越权/资源不存在等）：HTTP 200 + {code, msg}，由前端按 code 提示。"""
    return JSONResponse(status_code=200, content={"code": exc.code, "msg": exc.msg})


@app.exception_handler(Exception)
async def fallback_error_handler(request: Request, exc: Exception):
    """兜底异常：HTTP 500 + {code: 500, msg}，未处理异常的最后防线（记录服务端日志）。"""
    logger.exception("未处理异常 %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"code": 500, "msg": "服务器内部错误，请稍后重试"})


# ==================== 路由注册 ====================
# 聚合注册：模块清单维护在 routers/__init__.py 的 ALL_ROUTERS，新增模块无需改 main.py
for _router in ALL_ROUTERS:
    app.include_router(_router)


# ==================== 直接运行本文件时启动 ====================
# 等价于：uvicorn main:app --host 0.0.0.0 --port 8000 --reload
# 注意：reload 模式必须传导入字符串 "main:app"，不能传 app 对象
if __name__ == "__main__":
    # 标准库/深度配置：复制默认配置避免污染模板
    log_config = copy.deepcopy(UVICORN_LOGGING_CONFIG)
    for handler in log_config["handlers"].values():
        if "stream" in handler:
            # 只改输出型 handler：stderr -> stdout，PyCharm 对 stderr 整行染红且 ANSI 渲染不可靠
            handler["stream"] = "ext://sys.stdout"

    uvicorn.run(
        "main:app", host=HOST, port=PORT, reload=True,
        use_colors=True, log_config=log_config,
    )
