from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from core.config import settings


class Base(DeclarativeBase):
    """ORM 声明基类：models/ 下所有业务实体共用（SQLAlchemy 2.x 声明式写法）。"""


database_url = URL.create(
    "mysql+pymysql",
    username=settings.db_user,
    password=settings.db_password,
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name,
    query={"charset": "utf8mb4"},
)

engine = create_engine(database_url, pool_pre_ping=True)


@event.listens_for(engine, "connect")
def _set_lock_timeout(dbapi_conn, _):
    """并发单据/库存争抢行锁时快速失败，避免 web 请求长时间挂起。"""
    with dbapi_conn.cursor() as cursor:
        cursor.execute("SET SESSION innodb_lock_wait_timeout = 5")


# session工厂: agent工具内用 with SessionLocal() as db 自建会话, 退出时自动关闭
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
