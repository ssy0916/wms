"""数据库连接：SQLite 单文件库（默认 fastapi/data/wms.db），SQLAlchemy 2.x。

无需安装/启动数据库服务，无需账号密码；首次启动自动创建 data 目录与数据库文件。

并发可靠性设计（替代原 MySQL 行锁方案，业务不变量不变）：
- WAL 模式 + busy_timeout：读写不互斥，写锁竞争时等待而非立即报错；
- 所有事务以 BEGIN IMMEDIATE 开始：写事务在 SQLite 内串行执行，
  配合「条件 UPDATE + rowcount 校验」「version/status 条件流转」，
  保留原 MySQL「行锁 + 条件更新」的防超卖/防重复执行语义；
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

engine = create_engine(
    database_url,
    connect_args={
        "check_same_thread": False,  # FastAPI 多线程/线程池共用连接池
        "timeout": 15,               # sqlite3 驱动层锁等待（秒）
    },
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _):
    """每个新连接设置 PRAGMA，并接管事务控制（禁用 pysqlite 隐式 BEGIN/COMMIT）。"""
    dbapi_conn.isolation_level = None  # 由下方 begin 事件统一发 BEGIN IMMEDIATE
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")    # WAL：读不阻塞写、写不阻塞读
        cursor.execute("PRAGMA synchronous=NORMAL")  # WAL 下兼顾性能与持久性
        cursor.execute("PRAGMA busy_timeout=15000")  # 写锁竞争最多等待 15 秒
    finally:
        cursor.close()


@event.listens_for(engine, "begin")
def _begin_immediate(conn):
    """事务一律 BEGIN IMMEDIATE：进事务即持写锁，写事务串行化。

    等价替代原 MySQL SELECT ... FOR UPDATE：单据「读取-校验-更新」之间不会有
    其他写事务插队，同时消除快照升级冲突（SQLITE_BUSY_SNAPSHOT）。
    注意：调用方不得在事务内再手工发 BEGIN（SQLAlchemy 已统一管理事务边界）。
    """
    conn.exec_driver_sql("BEGIN IMMEDIATE")


# session工厂: agent工具内用 with SessionLocal() as db 自建会话, 退出时自动关闭
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
