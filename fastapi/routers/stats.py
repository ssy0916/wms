"""数据统计接口：总览指标、近 N 天出入库趋势、仓库/分类库存分布。"""

from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import text

from core.database import engine
from core.response import ok
from core.stock import row_dict

router = APIRouter(prefix="/wms/stats", tags=["数据统计"])


@router.get("/overview")
def overview():
    with engine.connect() as conn:
        goods_count = conn.execute(text("SELECT COUNT(*) FROM goods WHERE 1=1")).scalar()
        warehouse_count = conn.execute(text("SELECT COUNT(*) FROM warehouse")).scalar()
        inventory = conn.execute(
            text("SELECT COUNT(*) sku, COALESCE(SUM(qty),0) qty, COALESCE(SUM(qty-frozen_qty),0) available FROM inventory")
        ).mappings().first()
        today = date.today().isoformat()
        today_in = conn.execute(
            text("SELECT COALESCE(SUM(change_qty),0) FROM inventory_log WHERE biz_type=1 AND DATE(create_time)=:d"),
            {"d": today},
        ).scalar()
        today_out = conn.execute(
            text("SELECT COALESCE(SUM(-change_qty),0) FROM inventory_log WHERE biz_type=2 AND DATE(create_time)=:d"),
            {"d": today},
        ).scalar()
        pending_in = conn.execute(
            text("SELECT COUNT(*) FROM stock_in WHERE status IN (1,2)")
        ).scalar()
        pending_out = conn.execute(
            text("SELECT COUNT(*) FROM stock_out WHERE status IN (1,2)")
        ).scalar()
        alert = conn.execute(
            text("""
                SELECT
                  SUM(CASE WHEN qty < min_stock THEN 1 ELSE 0 END) low_count,
                  SUM(CASE WHEN max_stock IS NOT NULL AND qty > max_stock THEN 1 ELSE 0 END) over_count
                FROM inventory i JOIN goods g ON i.goods_id = g.goods_id
            """)
        ).mappings().first()
    return ok({
        "goodsCount": int(goods_count or 0),
        "warehouseCount": int(warehouse_count or 0),
        "inventorySku": int(inventory["sku"] or 0),
        "totalQty": int(inventory["qty"] or 0),
        "availableQty": int(inventory["available"] or 0),
        "todayInQty": int(today_in or 0),
        "todayOutQty": int(today_out or 0),
        "pendingIn": int(pending_in or 0),
        "pendingOut": int(pending_out or 0),
        "lowStockCount": int(alert["low_count"] or 0),
        "overStockCount": int(alert["over_count"] or 0),
        "alertCount": int((alert["low_count"] or 0) + (alert["over_count"] or 0)),
    })


@router.get("/trend")
def trend(days: int = 7):
    days = 7 if days not in (7, 30) else days
    today = date.today()
    start = today - timedelta(days=days - 1)
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT DATE(create_time) AS day,
                       SUM(CASE WHEN biz_type = 1 THEN change_qty ELSE 0 END) AS in_qty,
                       SUM(CASE WHEN biz_type = 2 THEN -change_qty ELSE 0 END) AS out_qty,
                       SUM(CASE WHEN biz_type = 1 THEN 1 ELSE 0 END) AS in_count,
                       SUM(CASE WHEN biz_type = 2 THEN 1 ELSE 0 END) AS out_count
                FROM inventory_log
                WHERE biz_type IN (1, 2) AND DATE(create_time) >= :start
                GROUP BY DATE(create_time)
                ORDER BY day ASC
            """),
            {"start": start.isoformat()},
        ).fetchall()
    lookup = {str(row[0]): row for row in rows}
    labels, in_qty, out_qty, in_count, out_count = [], [], [], [], []
    for offset in range(days):
        day = (start + timedelta(days=offset)).isoformat()
        row = lookup.get(day)
        labels.append(day[5:])
        in_qty.append(int(row[1]) if row else 0)
        out_qty.append(int(row[2]) if row else 0)
        in_count.append(int(row[3]) if row else 0)
        out_count.append(int(row[4]) if row else 0)
    return ok({
        "days": days,
        "labels": labels,
        "inQty": in_qty,
        "outQty": out_qty,
        "inCount": in_count,
        "outCount": out_count,
    })


@router.get("/warehouseStock")
def warehouse_stock():
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT w.warehouse_id AS warehouseId,
                       w.warehouse_name AS warehouseName,
                       COALESCE(SUM(i.qty), 0) AS qty,
                       COUNT(i.inventory_id) AS sku
                FROM warehouse w
                LEFT JOIN inventory i ON w.warehouse_id = i.warehouse_id
                GROUP BY w.warehouse_id, w.warehouse_name
                ORDER BY qty DESC
            """)
        ).fetchall()
    return ok([row_dict(row) for row in rows])


@router.get("/categoryStock")
def category_stock():
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT c.category_id AS categoryId,
                       c.category_name AS categoryName,
                       COALESCE(SUM(i.qty), 0) AS qty,
                       COUNT(DISTINCT g.goods_id) AS sku
                FROM goods_category c
                LEFT JOIN goods g ON c.category_id = g.category_id
                LEFT JOIN inventory i ON g.goods_id = i.goods_id
                GROUP BY c.category_id, c.category_name
                HAVING qty > 0
                ORDER BY qty DESC
                LIMIT 10
            """)
        ).fetchall()
    return ok([row_dict(row) for row in rows])
