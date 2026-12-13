"""数据库连接：SQLite 单文件库（默认 fastapi/data/wms.db），SQLAlchemy 2.x。

无需安装/启动数据库服务，无需账号密码；首次启动自动创建 data 目录与数据库文件。

并发可靠性设计（替代原 MySQL 行锁方案，业务不变量不变）：
- WAL 模式 + busy_timeout：读写不互斥，写锁竞争时等待而非立即报错；
- 写引擎 engine：所有事务以 BEGIN IMMEDIATE 开始，写事务在 SQLite 内串行执行，
  配合「条件 UPDATE + rowcount 校验」「version/status 条件流转」，
  保留原 MySQL「行锁 + 条件更新」的防超卖/防重复执行语义；
- 只读引擎 read_engine：纯查询连接，事务用延迟 BEGIN（不占写锁），
  并用 PRAGMA query_only=ON 在驱动层强制只读——列表/查询接口走它，
  读请求再多也不会阻塞写事务；误用于写入会立即报错，防止误标读写路径；
- PRAGMA foreign_keys=ON：外键约束生效。
"""

from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from core.config import settings

# fastapi/ 目录（本文件上一级），数据库文件固定放 data/ 下，与启动工作目录无关
BASE_DIR = Path(__file__).resolve().parent.parent

# 时间默认值：datetime('now','localtime') 与 MySQL NOW() 同为本地时间
# （SQLite CURRENT_TIMESTAMP 是 UTC，直接沿用 func.now() 会导致本地时间偏差）
LOCAL_NOW = text("(datetime('now', 'localtime'))")


class Base(DeclarativeBase):
    """ORM 声明基类：models/ 下所有业务实体共用（SQLAlchemy 2.x 声明式写法）。"""


def _resolve_db_path() -> Path:
    """解析数据库文件路径并确保父目录存在（首次启动自动创建 data/）。"""
    path = Path(settings.db_path) if settings.db_path else BASE_DIR / "data" / "wms.db"
    if not path.is_absolute():
        path = BASE_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


db_file = _resolve_db_path()
database_url = f"sqlite:///{db_file.as_posix()}"

_CONNECT_ARGS = {
    "check_same_thread": False,  # FastAPI 多线程/线程池共用连接池
    "timeout": 15,               # sqlite3 驱动层锁等待（秒）
}

engine = create_engine(database_url, connect_args=_CONNECT_ARGS)
# 只读引擎：独立连接池，同一数据库文件；纯查询专用（见文件头说明）
read_engine = create_engine(database_url, connect_args=_CONNECT_ARGS)


def _apply_base_pragmas(dbapi_conn) -> None:
    """两个引擎共用的连接初始化：接管事务控制 + 基础 PRAGMA。"""
    dbapi_conn.isolation_level = None  # 由 begin 事件统一发 BEGIN，禁用 pysqlite 隐式事务
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")    # WAL：读不阻塞写、写不阻塞读
        cursor.execute("PRAGMA synchronous=NORMAL")  # WAL 下兼顾性能与持久性
        cursor.execute("PRAGMA busy_timeout=15000")  # 写锁竞争最多等待 15 秒
    finally:
        cursor.close()


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _):
    """写引擎连接初始化。"""
    _apply_base_pragmas(dbapi_conn)


@event.listens_for(read_engine, "connect")
def _set_readonly_pragma(dbapi_conn, _):
    """只读引擎连接初始化：query_only=ON，任何写语句都会被 SQLite 拒绝。"""
    _apply_base_pragmas(dbapi_conn)
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA query_only=ON")
    finally:
        cursor.close()


@event.listens_for(engine, "begin")
def _begin_immediate(conn):
    """写事务一律 BEGIN IMMEDIATE：进事务即持写锁，写事务串行化。

    等价替代原 MySQL SELECT ... FOR UPDATE：单据「读取-校验-更新」之间不会有
    其他写事务插队，同时消除快照升级冲突（SQLITE_BUSY_SNAPSHOT）。
    注意：调用方不得在事务内再手工发 BEGIN（SQLAlchemy 已统一管理事务边界）。
    """
    conn.exec_driver_sql("BEGIN IMMEDIATE")


@event.listens_for(read_engine, "begin")
def _begin_deferred(conn):
    """只读事务用延迟 BEGIN：只取读快照，不持有写锁，写事务可随时并发提交。

    read_engine 已被 PRAGMA query_only=ON 强制只读，不存在「先读后写」的
    快照升级冲突（SQLITE_BUSY_SNAPSHOT）风险。
    """
    conn.exec_driver_sql("BEGIN")


# session工厂: agent工具内用 with SessionLocal() as db 自建会话, 退出时自动关闭
# SessionLocal 走写引擎（可读可写，事务 BEGIN IMMEDIATE）；纯查询请用 ReadSessionLocal
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
# 只读 session 工厂：登录回查、Agent 查询工具等纯读场景，避免读事务占用写锁
ReadSessionLocal = sessionmaker(bind=read_engine, autoflush=False, autocommit=False)
