"""MySQL 历史数据迁移到 SQLite 的一次性工具（仅需要迁移旧数据时使用，应用运行不依赖本脚本）。

用法（在 fastapi/ 目录下）：

    pip install pymysql          # 仅本工具需要，应用本身不依赖 MySQL 驱动
    python migrate_mysql.py --host 127.0.0.1 --port 3306 --user root --password 你的密码 --database wms

行为保证：
- 目标库默认 fastapi/data/wms.db（可用 --sqlite-path 指定）；若目标库已有业务数据则拒绝执行，
  除非显式传 --overwrite（会先删除目标库文件再重建）；
- 只通过 Alembic 建表（upgrade head），不播种演示数据，随后全量拷贝 MySQL 各表数据；
- 保留原表主键 ID 与全部字段值；SQLite 自增主键为 rowid 别名，无需额外修正序列；
- 整个导入在一个 SQLite 事务内完成，逐表比对行数，任何不一致即回滚；
- MySQL 中不存在的表会跳过并打印警告（例如老库缺少后新增的表）。
"""

import argparse
import os
import sqlite3
import sys
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SQLITE = BASE_DIR / "data" / "wms.db"


def convert_value(value):
    """把 PyMySQL 返回的 Python 值转换为 sqlite3 可绑定的类型。"""
    if value is None or isinstance(value, (int, float, str, bytes)):
        return value
    if isinstance(value, Decimal):
        return float(value)  # SQLite NUMERIC 亲和存储，SQLAlchemy Numeric 读取时还原 Decimal
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    return str(value)  # 其余类型（如 timedelta）兜底转字符串


def target_has_data(sqlite_path: Path) -> bool:
    """目标 SQLite 是否已含业务数据（存在表且任意表有行）。"""
    if not Path(sqlite_path).exists():
        return False
    conn = sqlite3.connect(str(sqlite_path))
    try:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for (name,) in tables:
            if name == "alembic_version":
                continue
            if conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] > 0:
                return True
        return False
    finally:
        conn.close()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="MySQL -> SQLite 数据迁移")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", required=True)
    parser.add_argument("--database", default="wms")
    parser.add_argument("--sqlite-path", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--overwrite", action="store_true", help="目标库已有数据时先删除再重建")
    return parser.parse_args(argv)


def migrate(args) -> None:
    try:
        import pymysql
    except ImportError:
        print("本工具需要 PyMySQL：pip install pymysql（仅迁移时使用，应用运行不依赖）")
        sys.exit(2)

    sqlite_path = Path(args.sqlite_path).resolve()
    if target_has_data(sqlite_path):
        if not args.overwrite:
            print(f"目标库 {sqlite_path} 已存在业务数据，拒绝覆盖。确认要重建请加 --overwrite")
            sys.exit(3)
        for suffix in ("", "-wal", "-shm"):
            path = Path(str(sqlite_path) + suffix)
            if path.exists():
                path.unlink()

    # 建表（不播种）：core 模块读取 DB_PATH 定位目标库，须在导入前设置
    os.environ["DB_PATH"] = str(sqlite_path)
    from core.database import Base, engine  # noqa: E402
    from core.init_db import upgrade_schema  # noqa: E402
    import models.chat  # noqa: F401,E402
    import models.menu  # noqa: F401,E402
    import models.user  # noqa: F401,E402
    import models.wms  # noqa: F401,E402

    upgrade_schema()
    print(f"[OK] SQLite 表结构就绪：{sqlite_path}")

    mysql = pymysql.connect(
        host=args.host, port=args.port, user=args.user, password=args.password,
        database=args.database, charset="utf8mb4",
    )
    lite = sqlite3.connect(str(sqlite_path))
    lite.isolation_level = None  # 手工控制事务
    try:
        with mysql.cursor() as cur:
            cur.execute("SHOW TABLES")
            existing = {row[0] for row in cur.fetchall()}

            lite.execute("PRAGMA foreign_keys=OFF")
            lite.execute("BEGIN IMMEDIATE")
            try:
                for table in Base.metadata.sorted_tables:
                    name = table.name
                    if name not in existing:
                        print(f"[WARN] MySQL 中不存在表 {name}，已跳过")
                        continue
                    columns = [c.name for c in table.columns]
                    col_list_mysql = ", ".join(f"`{c}`" for c in columns)
                    cur.execute(f"SELECT {col_list_mysql} FROM `{name}`")
                    rows = cur.fetchall()
                    converted = [tuple(convert_value(v) for v in row) for row in rows]
                    col_list = ", ".join(columns)
                    placeholders = ", ".join("?" for _ in columns)
                    lite.executemany(
                        f"INSERT INTO {name} ({col_list}) VALUES ({placeholders})", converted
                    )
                    count = lite.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                    if count != len(rows):
                        raise RuntimeError(f"表 {name} 行数不一致：MySQL {len(rows)} / SQLite {count}")
                    print(f"[OK] {name}: {len(rows)} 行")
                lite.execute("COMMIT")
            except Exception:
                lite.execute("ROLLBACK")
                raise
        print("[OK] 全部表迁移完成，行数校验一致")
    finally:
        lite.close()
        mysql.close()
        engine.dispose()


def main() -> None:
    args = parse_args()
    migrate(args)


if __name__ == "__main__":
    main()
