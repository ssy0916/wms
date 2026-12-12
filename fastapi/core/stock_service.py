"""统一库存服务：入库、出库、移库、期初、调整、盘点均经此入口落账。

仓库级库存真相表 warehouse_inventory(warehouse_id, goods_id) 与库位流水
在同一事务内维护，禁止业务代码绕过本服务直接 UPDATE inventory。
"""

from core.stock import change_inventory

BIZ_TYPE_IN = 1
BIZ_TYPE_OUT = 2
BIZ_TYPE_ADJUST = 3
BIZ_TYPE_TRANSFER = 4
BIZ_TYPE_CHECK = 5
BIZ_TYPE_OPENING = 6


def receive_stock(conn, warehouse_id, location_id, goods_id, batch_no, qty, biz_no, operator="admin"):
    """入库：数量必须为正，写入流水并同步仓库级库存。"""
    if int(qty) <= 0:
        return False, "入库数量必须为正整数"
    return change_inventory(
        conn, warehouse_id, location_id, goods_id, batch_no,
        int(qty), BIZ_TYPE_IN, biz_no, operator,
    )


def issue_stock(conn, warehouse_id, location_id, goods_id, batch_no, qty, biz_no, operator="admin"):
    """出库：数量必须为正，内部按负数调用原子扣减。"""
    if int(qty) <= 0:
        return False, "出库数量必须为正整数"
    return change_inventory(
        conn, warehouse_id, location_id, goods_id, batch_no,
        -int(qty), BIZ_TYPE_OUT, biz_no, operator,
    )


def transfer_stock(
    conn, warehouse_id, goods_id, batch_no,
    from_location_id, to_location_id, qty, biz_no, operator="admin",
):
    """移库：不跨仓，同一事务内先扣源库位再加目标库位。"""
    if int(qty) <= 0:
        return False, "移库数量必须为正整数"
    if from_location_id == to_location_id:
        return False, "源库位与目标库位不能相同"
    ok, message = change_inventory(
        conn, warehouse_id, from_location_id, goods_id, batch_no,
        -int(qty), BIZ_TYPE_TRANSFER, biz_no, operator,
    )
    if not ok:
        return False, message
    return change_inventory(
        conn, warehouse_id, to_location_id, goods_id, batch_no,
        int(qty), BIZ_TYPE_TRANSFER, biz_no, operator,
    )


def opening_balance(conn, warehouse_id, location_id, goods_id, batch_no, qty, biz_no, operator="admin"):
    """期初库存：以正数流水落账，作为台账期初口径的事实来源。"""
    if int(qty) < 0:
        return False, "期初库存不能为负数"
    return change_inventory(
        conn, warehouse_id, location_id, goods_id, batch_no,
        int(qty), BIZ_TYPE_OPENING, biz_no, operator,
    )


def adjust_stock(conn, warehouse_id, location_id, goods_id, batch_no, signed_qty, biz_no, operator="admin"):
    """调整差异：允许正负，流水类型为调整。"""
    return change_inventory(
        conn, warehouse_id, location_id, goods_id, batch_no,
        int(signed_qty), BIZ_TYPE_ADJUST, biz_no, operator,
    )


def check_stock_delta(conn, warehouse_id, location_id, goods_id, batch_no, signed_qty, biz_no, operator="admin"):
    """盘点差异：允许正负，流水类型为盘点。"""
    return change_inventory(
        conn, warehouse_id, location_id, goods_id, batch_no,
        int(signed_qty), BIZ_TYPE_CHECK, biz_no, operator,
    )
