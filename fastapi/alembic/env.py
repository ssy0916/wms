"""Alembic 环境：元数据来自 ORM 模型，连接与数据库路径复用 core/database.py（唯一配置源）。

- 在线模式默认使用应用写引擎（BEGIN IMMEDIATE + WAL + busy_timeout），DDL 与数据迁移同事务；
- render_as_batch=True：SQLite ALTER 能力有限，改列/改约束时自动以批量模式重建表；
- 支持 config.attributes["connection"] 传入外部连接（脚本/测试复用）。
"""

from alembic import context

from core.database import Base, database_url, engine
# 显式导入全部模型，确保 target_metadata 覆盖所有业务表
from models import chat as _chat  # noqa: F401
from models import menu as _menu  # noqa: F401
from models import user as _user  # noqa: F401
from models import wms as _wms    # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", database_url)
target_metadata = Base.metadata


def _run_with_connection(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run_with_connection(connection)
        return
    with engine.connect() as conn:
        _run_with_connection(conn)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
