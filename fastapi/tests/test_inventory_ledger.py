"""仓库级库存口径与期初+入库-出库=期末台账测试。"""

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from core.database import engine
from core.stock_service import (
    adjust_stock, issue_stock, opening_balance, receive_stock, transfer_stock,
)


def _clear_test_warehouse():
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM inventory_log WHERE warehouse_id = 999"))
        conn.execute(text("DELETE FROM warehouse_inventory WHERE warehouse_id = 999"))


def test_warehouse_inventory_unique_constraint():
    _clear_test_warehouse()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO warehouse_inventory (warehouse_id, goods_id, qty, frozen_qty) VALUES (999, 1, 10, 0)")
        )
        try:
            conn.execute(
                text("INSERT INTO warehouse_inventory (warehouse_id, goods_id, qty, frozen_qty) VALUES (999, 1, 20, 0)")
            )
            raised = False
        except IntegrityError:
            raised = True
    assert raised is True


def test_ledger_opening_in_out_closing_and_trace(client, admin_headers):
    _clear_test_warehouse()
    with engine.begin() as conn:
        # 用固定时间落三条事实流水，确保期初落在查询区间之前
        conn.execute(
            text("""
                INSERT INTO inventory_log
                    (biz_type, biz_no, warehouse_id, location_id, goods_id, batch_no,
                     before_qty, change_qty, after_qty, create_time)
                VALUES
                    (6, 'QC期初', 999, 10, 1, '', 0, 100, 100, '2026-01-01 01:00:00'),
                    (1, 'QCRK', 999, 10, 1, '', 100, 30, 130, '2026-02-01 01:00:00'),
                    (2, 'QCCK', 999, 10, 1, '', 130, -20, 110, '2026-02-02 01:00:00')
            """)
        )
        conn.execute(
            text("INSERT INTO warehouse_inventory (warehouse_id, goods_id, qty, frozen_qty) VALUES (999, 1, 110, 0)")
        )

    resp = client.get(
        "/wms/inventory/warehouseLedger",
        params={"warehouseId": 999, "goodsId": 1, "beginTime": "2026-02-01", "endTime": "2026-02-28"},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    row = resp.json()["data"][0]
    assert row["openingQty"] == 100
    assert row["inQty"] == 30
    assert row["outQty"] == 20
    assert row["closingQty"] == 110

    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM inventory_log WHERE warehouse_id = 999 AND goods_id = 1 AND biz_no LIKE 'QC%'")
        ).scalar()
    assert count == 3


def test_transfer_and_adjust_use_warehouse_service(client, admin_headers):
    _clear_test_warehouse()
    with engine.begin() as conn:
        assert receive_stock(conn, 999, 10, 1, "", 50, "QCRK2", "pytest")[0]
        assert transfer_stock(conn, 999, 1, "", 10, 11, 15, "QCYK", "pytest")[0]
        assert adjust_stock(conn, 999, 11, 1, "", 5, "QCTZ", "pytest")[0]
        row = conn.execute(
            text("SELECT qty, frozen_qty FROM warehouse_inventory WHERE warehouse_id = 999 AND goods_id = 1")
        ).fetchone()
    assert row == (55, 0)

    resp = client.get(
        "/wms/inventory/selectWarehouseInventoryList",
        params={"warehouseId": 999}, headers=admin_headers,
    )
    assert resp.json()["data"][0]["qty"] == 55
