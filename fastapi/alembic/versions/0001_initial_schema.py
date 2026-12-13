"""initial schema：全量建表（ORM 元数据，含唯一索引与 CHECK 约束）

Revision ID: 0001
Revises:
Create Date: 2026-12-14

说明：
- 新库执行本基线即得到全部业务表；
- Alembic 引入之前已存在的老库：create_all(checkfirst=True) 自动跳过已有表，
  仅登记 alembic_version 版本号，不改动任何数据；
- 后续结构变更请新增修订版本（alembic revision --autogenerate），不要修改本基线。
"""

from alembic import op

from core.database import Base
from models import chat as _chat  # noqa: F401
from models import menu as _menu  # noqa: F401
from models import user as _user  # noqa: F401
from models import wms as _wms    # noqa: F401

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
