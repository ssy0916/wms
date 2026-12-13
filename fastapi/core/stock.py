"""库存业务公共工具：单号生成、库存变更、流水记录与通用校验。"""

from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from models.wms import Inventory, WarehouseInventory


def parse_int(value, field_name="ID"):
    """把前端传入的值解析为非负整数，返回 (是否成功, 值)。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return False, None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return False, None
    if not number.is_finite() or number != number.to_integral_value() or number < 0:
        return False, None
    return True, int(number)


def parse_signed_int(value, field_name="数量"):
    """解析可正可负的整数。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return False, None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return False, None
    if not number.is_finite() or number != number.to_integral_value():
        return False, None
    return True, int(number)


def clean_text(value, field_name, max_length, required=False):
    text_value = "" if value is None else str(value).strip()
    if required and not text_value:
        return None, f"{field_name}不能为空"
    if len(text_value) > max_length:
        return None, f"{field_name}长度不能超过{max_length}个字符"
    return (text_value or None), None


def row_dict(row):
    return dict(row._mapping) if row is not None else None


def next_no(conn, table, column, prefix):
    """生成 前缀+yyyyMMdd+4位流水 的单号。"""
    today = datetime.now().strftime("%Y%m%d")
    pattern = f"{prefix}{today}%"
    latest = conn.execute(
        text(f"SELECT MAX({column}) FROM {table} WHERE {column} LIKE :pattern"),
        {"pattern": pattern},
    ).scalar()
    sequence = 1
    if latest:
        tail = str(latest)[-4:]
        if tail.isdigit():
            sequence = int(tail) + 1
    return f"{prefix}{today}{sequence:04d}"


def exists(conn, table, id_column, value):
    if value in (None, ""):
        return False
    return bool(
        conn.execute(
            text(f"SELECT COUNT(*) FROM {table} WHERE {id_column} = :value"),
            {"value": value},
        ).scalar()
    )


def current_qty(conn, warehouse_id, location_id, goods_id, batch_no=""):
    row = conn.execute(
        text("""
            SELECT qty FROM inventory
            WHERE warehouse_id = :w AND location_id = :l
              AND goods_id = :g AND batch_no = :b
        """),
        {"w": warehouse_id, "l": location_id, "g": goods_id, "b": batch_no or ""},
    ).fetchone()
    return int(row[0]) if row else 0


def sync_warehouse_inventory(conn, warehouse_id, goods_id):
    """按仓库+物料汇总库位库存，维护仓库级库存真相（唯一键 uk_wh_goods）。"""
    totals = conn.execute(
        text("""
            SELECT COALESCE(SUM(qty), 0) AS qty, COALESCE(SUM(frozen_qty), 0) AS frozen_qty
            FROM inventory WHERE warehouse_id = :w AND goods_id = :g
        """),
        {"w": warehouse_id, "g": goods_id},
    ).mappings().first()
    # SQLite 原生 Upsert：ON CONFLICT (warehouse_id, goods_id) 对应唯一键 uk_wh_goods
    stmt = sqlite_insert(WarehouseInventory).values(
        warehouse_id=warehouse_id, goods_id=goods_id,
        qty=int(totals["qty"]), frozen_qty=int(totals["frozen_qty"]),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["warehouse_id", "goods_id"],
        set_={
            "qty": stmt.excluded.qty,
            "frozen_qty": stmt.excluded.frozen_qty,
            "update_time": text("datetime('now', 'localtime')"),
        },
    )
    conn.execute(stmt)


def write_log(conn, biz_type, biz_no, warehouse_id, location_id, goods_id,
              batch_no, before_qty, change_qty, after_qty):
    """写入库存流水（调用方需处于事务中）。"""
    conn.execute(
        text("""
            INSERT INTO inventory_log
                (biz_type, biz_no, warehouse_id, location_id, goods_id,
                 batch_no, before_qty, change_qty, after_qty)
            VALUES
                (:biz_type, :biz_no, :w, :l, :g, :b,
                 :before_qty, :change_qty, :after_qty)
        """),
        {
            "biz_type": biz_type, "biz_no": biz_no,
            "w": warehouse_id, "l": location_id, "g": goods_id,
            "b": batch_no or "", "before_qty": before_qty,
            "change_qty": change_qty, "after_qty": after_qty,
        },
    )


def change_inventory(conn, warehouse_id, location_id, goods_id, batch_no,
                     change_qty, biz_type, biz_no, operator="admin"):
    """
    原子变更库存并写流水（调用方必须处于事务中，如 engine.begin()）。

    可靠性保证：
    - 调用方事务由 core/database.py 统一以 BEGIN IMMEDIATE 开始，写事务串行化，
      替代原 MySQL SELECT ... FOR UPDATE 行锁；
    - 扣减使用「条件 UPDATE + rowcount 校验」：可用量 = qty - frozen_qty，
      条件在数据库内原子判定，并发扣减不会超卖，冻结库存不会被出库；
    - 增加使用 SQLite INSERT ... ON CONFLICT DO UPDATE 原子累加（唯一键 uk_inv），
      行不存在时并发插入不冲突；
    - 事务内随后读变动后数量写流水，流水与库存同一事务；
    - 任一步异常由调用方事务整体回滚（调用方不得在部分变更后 return fail()）。
    返回 (成功与否, 变动后数量或错误信息)。
    """
    batch_no = batch_no or ""
    params = {
        "w": warehouse_id, "l": location_id, "g": goods_id,
        "b": batch_no, "delta": change_qty,
    }
    if change_qty < 0:
        result = conn.execute(
            text("""
                UPDATE inventory
                SET qty = qty + :delta, update_time = datetime('now', 'localtime')
                WHERE warehouse_id = :w AND location_id = :l
                  AND goods_id = :g AND batch_no = :b
                  AND qty - frozen_qty + :delta >= 0
            """),
            params,
        )
        if result.rowcount != 1:
            return False, "可用库存不足（冻结库存不可出库），无法完成操作"
    else:
        # 唯一键 uk_inv 保证并发新增/累加均落在同一行（SQLite 原子 Upsert）
        stmt = sqlite_insert(Inventory).values(
            warehouse_id=warehouse_id, location_id=location_id,
            goods_id=goods_id, batch_no=batch_no,
            qty=change_qty, frozen_qty=0,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["warehouse_id", "location_id", "goods_id", "batch_no"],
            set_={
                "qty": Inventory.qty + change_qty,
                "update_time": text("datetime('now', 'localtime')"),
            },
        )
        conn.execute(stmt)

    after = current_qty(conn, warehouse_id, location_id, goods_id, batch_no)
    before = after - change_qty
    write_log(conn, biz_type, biz_no, warehouse_id, location_id, goods_id,
              batch_no, before, change_qty, after)
    sync_warehouse_inventory(conn, warehouse_id, goods_id)
    return True, after


def parse_ids(value):
    if not value:
        return []
    return [int(part) for part in str(value).split(",") if part.strip().isdigit()]


def page_params(page_num, page_size):
    return max(int(page_num or 1) - 1, 0) * max(int(page_size or 10), 1), max(int(page_size or 10), 1)
