"""读写分离、Alembic 结构迁移与 MySQL 迁移工具的专项测试。"""

import sqlite3
import threading
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from core.database import engine, read_engine
from core.init_db import init_database
from migrate_mysql import convert_value, target_has_data
from tests.conftest import TEST_DB_FILE

ROOT = Path(__file__).resolve().parents[1]


# ==================== 读写分离 ====================

def test_readonly_connection_does_not_block_writer(client, admin_headers):
    """只读连接事务进行中，写事务应能立即完成（延迟 BEGIN 不占写锁）。"""
    errors = []
    done = []

    def writer():
        try:
            with engine.begin() as conn:
                conn.execute(text("UPDATE goods SET remark = remark WHERE goods_id = 1"))
                done.append(True)
        except Exception as e:
            errors.append(e)

    with read_engine.connect() as reader:
        reader.execute(text("SELECT COUNT(*) FROM goods")).scalar()  # 只读事务已开始且保持打开
        worker = threading.Thread(target=writer)
        worker.start()
        worker.join(5)
    assert done == [True], f"写事务被只读连接阻塞：{errors}"
    assert not errors


def test_readonly_engine_rejects_writes():
    """PRAGMA query_only=ON：只读引擎误用于写入会被数据库直接拒绝。"""
    with pytest.raises(OperationalError):
        with read_engine.begin() as conn:
            conn.execute(text("UPDATE goods SET remark = 'x' WHERE goods_id = 1"))


# ==================== Alembic 结构迁移 ====================

def test_alembic_version_at_head():
    """初始化后 alembic_version 应指向迁移头（基线已登记）。"""
    from alembic.script import ScriptDirectory

    head = ScriptDirectory(str(ROOT / "alembic")).get_current_head()
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert head == "0001"
    assert version == head


def test_init_database_idempotent():
    """重复初始化：迁移幂等，不重复播种、不改动业务数据。"""
    init_database()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM sys_user")).scalar() == 2
        assert conn.execute(text("SELECT COUNT(*) FROM goods")).scalar() == 21
        assert conn.execute(text("SELECT COUNT(*) FROM inventory")).scalar() >= 21


# ==================== MySQL 迁移工具（离线单测） ====================

def test_convert_value_handles_mysql_types():
    assert convert_value(Decimal("45.00")) == 45.0
    assert convert_value(datetime(2026, 12, 14, 10, 20, 30)) == "2026-12-14 10:20:30"
    assert convert_value(date(2026, 12, 14)) == "2026-12-14"
    assert convert_value(None) is None
    assert convert_value(7) == 7
    assert convert_value("文本") == "文本"
    assert convert_value(b"\x01") == b"\x01"


def test_target_has_data_guard():
    """非空目标库应被识别（防覆盖守卫）；空库/不存在库返回 False。"""
    assert target_has_data(TEST_DB_FILE) is True  # 测试库已播种
    empty = ROOT / "data" / "_empty_probe.db"
    conn = sqlite3.connect(str(empty))
    conn.execute("CREATE TABLE t (id INTEGER)")
    conn.close()
    try:
        assert target_has_data(empty) is False
        empty.unlink()
        assert target_has_data(empty) is False
    finally:
        if empty.exists():
            empty.unlink()
