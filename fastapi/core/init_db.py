"""SQLite 数据库初始化：Alembic 结构迁移 + 首次启动写入演示数据。

- 表结构由 Alembic 管理：基线 0001 按 ORM 元数据全量建表（含索引/约束），
  后续结构变更以增量迁移版本演进；老库执行 upgrade head 只登记版本、不动数据；
- 仅当 sys_user 表为空时写入演示账号与基础数据，后续启动绝不重复插入或覆盖用户数据；
- 绝不删除/重建已有数据库文件（data/wms.db 可持续使用）。
"""

from datetime import datetime, timedelta
from threading import Lock

from sqlalchemy import text

from core.database import BASE_DIR, database_url, engine
# 显式导入全部模型，确保 metadata 注册所有业务表（含无路由直接引用的 menu 表）
from models import chat as _chat  # noqa: F401
from models import menu as _menu  # noqa: F401
from models import user as _user  # noqa: F401
from models import wms as _wms    # noqa: F401

# 演示账号 bcrypt 哈希（admin/admin123、user/user123），与原 fast.sql 一致
_ADMIN_HASH = "$2b$12$.k34Kqs9nsuILLm.8QgceO/g1DkJU8eNeRB/G5MLKlx26elKNUpFK"
_USER_HASH = "$2b$12$ivSMfMF5Jqe.MSBi.2QYQO7hUy7MKunwaVfQOnvrSjDL5AN/XB3uW"


def upgrade_schema() -> None:
    """Alembic upgrade head：新库全量建表，老库按版本增量升级（幂等）。"""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


# Alembic 的 op/context 是进程级代理，多线程并发执行迁移会互相覆盖；
# 初始化在进程内串行化（跨进程由 SQLite 写锁保证），同时避免并发空库时重复播种
_INIT_LOCK = Lock()


def init_database() -> None:
    """应用启动入口：结构迁移（幂等）+ 空库时播种演示数据。"""
    with _INIT_LOCK:
        upgrade_schema()
        with engine.connect() as conn:
            initialized = bool(conn.execute(text("SELECT COUNT(*) FROM sys_user")).scalar())
        if initialized:
            return
        _seed_demo_data()


def _bulk(conn, sql: str, rows: list[tuple]) -> None:
    """批量插入（驱动层 qmark 占位，rows 为元组列表）。"""
    if rows:
        conn.exec_driver_sql(sql, rows)


def _seed_demo_data() -> None:
    """单事务写入全部演示数据，任一失败整体回滚。"""
    with engine.begin() as conn:
        _seed_users(conn)
        _seed_menus(conn)
        _seed_partners(conn)
        _seed_goods(conn)
        _seed_warehouse(conn)
        _seed_inventory(conn)
        _seed_documents(conn)
        _seed_material_alias(conn)
        # 仓库级库存真相：按期初实时库存汇总落账（warehouse_id + goods_id 唯一）
        conn.execute(text("""
            INSERT INTO warehouse_inventory (warehouse_id, goods_id, qty, frozen_qty)
            SELECT warehouse_id, goods_id, SUM(qty), SUM(frozen_qty)
            FROM inventory GROUP BY warehouse_id, goods_id
        """))


def _seed_users(conn) -> None:
    _bulk(conn, "INSERT INTO sys_user (user_id, username, password_hash, role, status) VALUES (?, ?, ?, ?, ?)", [
        (1, "admin", _ADMIN_HASH, "admin", 1),
        (2, "user", _USER_HASH, "user", 1),
    ])


def _seed_menus(conn) -> None:
    _bulk(conn, "INSERT INTO menu (menu_id, menu_name, parent_id, menu_sort, path, component, menu_type, icon) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        (6, "基础数据", 0, 2, None, None, "M", "menu"),
        (7, "商品管理", 6, 4, "goods", "wms/goods/index", "C", "goods"),
        (8, "仓库管理", 6, 5, "warehouse", "wms/warehouse/index", "C", "warehouse"),
        (9, "入库管理", 0, 3, "stock", None, "M", "stock"),
        (10, "入库单", 9, 1, "stockin", "wms/stockIn/index", "C", "stock"),
        (11, "库存管理", 0, 4, "inventory", None, "M", "warehouse"),
        (12, "库存冻结", 11, 6, "stockFreeze", "wms/stockFreeze/index", "C", "freeze"),
        (13, "仓储多Agent", 0, 7, "aiAgent", "agent/index", "C", "仓储多Agent"),
    ])


def _seed_partners(conn) -> None:
    _bulk(conn, "INSERT INTO supplier (supplier_code, supplier_name, contact, phone, address, status, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        ("SUP001", "华东钢铁贸易有限公司", "张伟", "13812345678", "上海市宝山区铁山路188号", 1, "admin", "2026-10-01 09:15:00", "主打螺纹钢、角钢，月结30天"),
        ("SUP002", "广州塑胶原料有限公司", "李娜", "13923456789", "广东省广州市黄埔区科学大道52号", 1, "admin", "2026-10-03 10:30:00", "ABS、PP原料稳定供货"),
        ("SUP003", "深圳市华芯电子元器件有限公司", "王强", "13634567890", "广东省深圳市南山区科技园南区", 1, "admin", "2026-10-06 14:20:00", "芯片、电容需提前两周下单"),
        ("SUP004", "京诚五金机电批发部", "陈静", "010-56781234", "北京市丰台区成寿寺路甲12号", 1, "admin", "2026-10-09 11:00:00", None),
        ("SUP005", "苏州锦华纺织面料厂", "刘洋", "13745678901", "江苏省苏州市吴中区东吴南路299号", 1, "admin", "2026-10-12 15:45:00", "纯棉、涤纶面料，支持小批量"),
        ("SUP006", "杭州安稳包装材料有限公司", "赵敏", "13556789012", "浙江省杭州市余杭区良渚街道7号桥", 1, "admin", "2026-10-15 09:50:00", "纸箱、缠绕膜，当日达"),
        ("SUP007", "东莞市精工机械配件厂", "孙磊", "13867890123", "广东省东莞市长安镇霄边社区工业区", 1, "admin", None, None),
        ("SUP008", "蜀汉化工原料贸易有限公司", "周涛", "13978901234", "四川省成都市青白江区工业集中发展区", 1, "admin", None, None),
        ("SUP009", "江城汽车零部件供应商", "吴桂芳", "027-87654321", None, 1, "admin", None, None),
        ("SUP010", "甬城日用百货批发部", "郑浩", "13789012345", "浙江省宁波市鄞州区中兴路518号", 1, "admin", None, None),
    ])
    _bulk(conn, "INSERT INTO customer (customer_id, customer_name, contact, phone, address, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, "深圳中科智联电子有限公司", "刘志明", "13811112222", "广东省深圳市南山区科技园科苑路15号", "admin", "2026-10-02 09:20:00", "智能硬件方案商，月结15天"),
        (2, "杭州云脉信息技术有限公司", "王芳", "13922223333", "浙江省杭州市西湖区文三路90号", "admin", "2026-10-04 10:15:00", "软件服务商，办公设备采购大户"),
        (3, "成都锦程商贸有限公司", "李建国", "13633334444", "四川省成都市高新区天府大道北段1700号", "admin", "2026-10-07 14:30:00", "日用百货批发，现款现结"),
        (4, "北京华宇建设工程有限公司", "张德福", "010-66667777", "北京市大兴区亦庄经济技术开发区荣华中路10号", "admin", "2026-10-10 11:00:00", "项目制采购，需分批送货到工地"),
        (5, "武汉三江机电设备有限公司", "陈红梅", "13755556666", "湖北省武汉市东湖新技术开发区光谷大道77号", "admin", "2026-10-13 15:45:00", "机电设备集成商"),
        (6, "苏州隆盛精密制造有限公司", "赵永刚", "13566667777", "江苏省苏州市工业园区星塘街200号", "admin", "2026-10-16 09:50:00", "精密零部件定制，月订单稳定"),
        (7, "广州市绿源家电连锁有限公司", "孙晓丽", "13877778888", "广东省广州市天河区体育西路维多利广场", "admin", None, None),
        (8, "青岛海诺进出口贸易有限公司", "周文杰", "0532-88889999", "山东省青岛市市南区香港中路20号", "admin", None, None),
        (9, "西安大唐百货批发中心", "吴建军", "13999990000", "陕西省西安市未央区凤城五路26号", "admin", None, None),
        (10, "长沙湘江数控设备有限公司", "郑晓燕", "13600001111", "湖南省长沙市岳麓区麓谷高新区麓天路", "admin", None, None),
    ])


def _seed_goods(conn) -> None:
    _bulk(conn, "INSERT INTO goods_category (category_id, parent_id, category_name, sort, create_time, remark) VALUES (?, ?, ?, ?, ?, ?)", [
        (1, 0, "电子产品", 1, "2026-10-30 09:00:00", "数码电子产品总分类"),
        (2, 1, "手机配件", 1, "2026-10-30 09:01:00", "充电器、数据线、手机壳等"),
        (3, 1, "电子元器件", 2, "2026-10-30 09:02:00", "芯片、电阻、电容等"),
        (4, 0, "服装面料", 2, "2026-10-30 09:03:00", "纺织类原料"),
        (5, 4, "梭织面料", 1, "2026-10-30 09:04:00", "纯棉、涤棉梭织布"),
        (6, 4, "针织面料", 2, "2026-10-30 09:05:00", "卫衣布、罗纹布等"),
        (7, 0, "食品饮料", 3, "2026-10-30 09:06:00", "需关注保质期"),
        (8, 7, "休闲食品", 1, "2026-10-30 09:07:00", "饼干、坚果、糖果"),
        (9, 7, "包装耗材", 4, "2026-10-30 09:08:00", "纸箱、胶带、标签"),
        (10, 9, "纸箱纸盒", 1, "2026-10-30 09:09:00", "各种规格纸箱纸盒"),
        (11, 9, "缝纫胶袋", 2, "2026-10-30 09:10:00", None),
        (12, 0, "五金机电", 5, "2026-10-30 09:11:00", "轴承、电机等"),
    ])
    _bulk(conn, "INSERT INTO goods (goods_id, goods_code, goods_name, category_id, spec, unit, min_stock, max_stock, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, "GOODS001", "快充充电器 20W 黑色", 2, "20W/USB-C/黑色", "个", 50, 500, "2026-10-30 10:00:00", "支持QC/PD协议"),
        (2, "GOODS002", "USB-C 编织数据线 1米", 2, "1米/60W/尼龙编织", "条", 100, 1000, "2026-10-30 10:01:00", None),
        (3, "GOODS003", "磨砂保护壳 iPhone 15", 2, "磨砂/黑色/全包", "个", 80, 600, "2026-10-30 10:02:00", None),
        (4, "GOODS004", "贴片电容 100nF 0603", 3, "0603/50V/±10%", "盒", 20, 200, "2026-10-30 10:03:00", "每盒4000粒"),
        (5, "GOODS005", "贴片电阻 10KΩ 0805", 3, "0805/1%精度", "卷", 30, 300, "2026-10-30 10:04:00", "每卷5000粒"),
        (6, "GOODS006", "电解电容 470μF/25V", 3, "6.3x11mm/25V", "个", 200, 2000, "2026-10-30 10:05:00", "主板电源滤波"),
        (7, "GOODS007", "无线蓝牙耳机 Pro", 1, "白色/蓝牙5.3", "副", 30, 300, "2026-10-30 10:06:00", "直接挂一级分类"),
        (8, "GOODS008", "智能手环 6", 1, "黑色/1.47英寸", "个", 20, 200, "2026-10-30 10:07:00", "直接挂一级分类"),
        (9, "GOODS009", "纯棉梭织面料 32S", 5, "32S/幅宽130cm/180g", "米", 200, None, "2026-10-30 10:08:00", "不设库存上限"),
        (10, "GOODS010", "涤塔夫四面弹面料", 5, "190T/幅宽150cm", "米", 150, 1500, "2026-10-30 10:09:00", None),
        (11, "GOODS011", "涤纶针织罗纹布", 6, "CJ40D/180g", "千克", 100, 800, "2026-10-30 10:10:00", None),
        (12, "GOODS012", "三线卫衣布 380g", 6, "380g/㎡/全棉", "千克", 80, 600, "2026-10-30 10:11:00", None),
        (13, "GOODS013", "每日坚果混合装 750g", 8, "750g/30袋装", "盒", 30, 300, "2026-10-30 10:12:00", "需关注保质期"),
        (14, "GOODS014", "苏打饼干 380g", 8, "380g/整箱", "盒", 40, 400, "2026-10-30 10:13:00", "易碎品轻拿轻放"),
        (15, "GOODS015", "矿泉水 550ml*24瓶", 7, "550ml/24瓶装", "箱", 50, 500, "2026-10-30 10:14:00", "直接挂一级分类"),
        (16, "GOODS016", "五层瓦楞纸箱 400*300*200", 10, "400*300*200mm/五层AA", "个", 500, 5000, "2026-10-30 10:15:00", None),
        (17, "GOODS017", "三层快递纸箱 250*180*100", 10, "250*180*100mm/三层", "个", 800, 8000, "2026-10-30 10:16:00", None),
        (18, "GOODS018", "PE缠绕膜 50cm*300m", 11, "50cm*300m/2.5kg", "卷", 50, None, "2026-10-30 10:17:00", None),
        (19, "GOODS019", "封箱胶带 48mm*150m", 11, "48mm*150m/透明", "卷", 200, 2000, "2026-10-30 10:18:00", None),
        (20, "GOODS020", "深沟球轴承 6204-2RS", 12, "6204-2RS/铬钢/双面密封", "个", 40, 400, "2026-10-30 10:19:00", None),
        (21, "GOODS021", "电动角磨机 850W", 12, "850W/100mm", "台", 5, 50, "2026-10-30 10:20:00", "含辅助手柄"),
    ])


def _seed_warehouse(conn) -> None:
    _bulk(conn, "INSERT INTO warehouse (warehouse_id, warehouse_code, warehouse_name, address, create_time, remark) VALUES (?, ?, ?, ?, ?, ?)", [
        (1, "WH001", "中央仓", "四川省成都市新都区工业大道东段520号", "2026-10-30 09:00:00", "总仓，主力发货仓"),
        (2, "WH002", "高新分仓", "四川省成都市郫都区高新西区西芯大道588号", "2026-10-30 09:01:00", "区域配送仓"),
    ])
    _bulk(conn, "INSERT INTO area (area_id, warehouse_id, area_code, area_name, area_type, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (1, 1, "A01", "存储一区", 1, "2026-10-30 09:05:00", "大宗商品主存储区"),
        (2, 1, "A02", "存储二区", 1, "2026-10-30 09:06:00", None),
        (3, 1, "P01", "拣货区", 2, "2026-10-30 09:07:00", "出库拣货作业区"),
        (4, 1, "S01", "收货暂存区", 3, "2026-10-30 09:08:00", "到货暂存待验收"),
        (5, 2, "A01", "存储区", 1, "2026-10-30 09:10:00", "高新分仓主存储区"),
    ])
    _bulk(conn, "INSERT INTO location (location_id, area_id, location_code, location_type, create_time, remark) VALUES (?, ?, ?, ?, ?, ?)", [
        (1, 1, "A01-01", 1, "2026-10-30 09:20:00", "存储一区01库位"),
        (2, 1, "A01-02", 1, "2026-10-30 09:21:00", None),
        (3, 1, "A01-03", 1, "2026-10-30 09:22:00", None),
        (4, 2, "A02-01", 1, "2026-10-30 09:23:00", None),
        (5, 3, "P01-01", 2, "2026-10-30 09:24:00", "拣货库位"),
        (6, 4, "S01-01", 3, "2026-10-30 09:25:00", "收货暂存"),
        (7, 5, "W2-A01-01", 1, "2026-10-30 09:26:00", "高新分仓存储位"),
        (8, 5, "W2-A01-02", 1, "2026-10-30 09:27:00", None),
    ])


def _seed_inventory(conn) -> None:
    _bulk(conn, "INSERT INTO inventory (inventory_id, warehouse_id, location_id, goods_id, batch_no, qty, frozen_qty, create_time, update_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, 1, 1, 1, "B20261001", 320, 20, "2026-10-30 10:00:00", "2026-12-08 15:20:00"),
        (2, 1, 1, 2, "", 680, 0, "2026-10-30 10:00:00", "2026-12-08 14:10:00"),
        (3, 1, 2, 3, "", 260, 0, "2026-10-30 10:00:00", "2026-12-07 16:40:00"),
        (4, 1, 2, 4, "B20261102", 150, 10, "2026-10-30 10:00:00", "2026-12-08 09:30:00"),
        (5, 1, 3, 5, "", 180, 0, "2026-10-30 10:00:00", "2026-12-06 11:05:00"),
        (6, 1, 3, 6, "", 150, 0, "2026-10-30 10:00:00", "2026-12-05 17:25:00"),
        (7, 1, 4, 7, "", 20, 0, "2026-10-30 10:00:00", "2026-12-08 10:15:00"),
        (8, 1, 4, 8, "", 95, 0, "2026-10-30 10:00:00", "2026-12-07 13:50:00"),
        (9, 1, 5, 9, "", 420, 30, "2026-10-30 10:00:00", "2026-12-08 16:00:00"),
        (10, 1, 5, 10, "", 360, 0, "2026-10-30 10:00:00", "2026-12-08 08:45:00"),
        (11, 1, 5, 11, "", 240, 0, "2026-10-30 10:00:00", "2026-12-04 14:30:00"),
        (12, 1, 6, 12, "", 120, 0, "2026-10-30 10:00:00", "2026-12-03 09:15:00"),
        (13, 1, 6, 13, "B20261115", 65, 0, "2026-10-30 10:00:00", "2026-12-08 11:20:00"),
        (14, 1, 6, 14, "", 88, 0, "2026-10-30 10:00:00", "2026-12-07 15:35:00"),
        (15, 2, 7, 15, "", 260, 0, "2026-10-30 10:00:00", "2026-12-08 13:05:00"),
        (16, 2, 7, 16, "", 5200, 0, "2026-10-30 10:00:00", "2026-12-08 17:40:00"),
        (17, 2, 8, 17, "", 8500, 100, "2026-10-30 10:00:00", "2026-12-08 12:10:00"),
        (18, 2, 8, 18, "", 180, 0, "2026-10-30 10:00:00", "2026-12-06 16:55:00"),
        (19, 2, 8, 19, "", 460, 0, "2026-10-30 10:00:00", "2026-12-05 10:20:00"),
        (20, 1, 1, 20, "", 3, 0, "2026-10-30 10:00:00", "2026-12-08 18:00:00"),
        (21, 1, 2, 21, "", 18, 0, "2026-10-30 10:00:00", "2026-12-08 18:05:00"),
    ])
    # 演示流水：近 30 天每日入库 + 出库（与原 fast.sql 递归生成逻辑一致），供趋势图使用
    logs = []
    today = datetime.now().date()
    for n in range(60):
        day = today - timedelta(days=n // 2)
        is_in = n % 2 == 0
        biz_no = f"{'RK' if is_in else 'CK'}{day.strftime('%Y%m%d')}{n // 2 + 1:04d}"
        location_id = (1, 2, 5)[n % 3]
        goods_id = 2 if n % 7 == 0 else n % 19 + 1
        before = 100 + n * 3
        change = 40 + (n * 7) % 60 if is_in else -(20 + (n * 5) % 40)
        created = datetime.combine(day, datetime.min.time()) + timedelta(hours=8 + n % 9)
        logs.append((
            1 if is_in else 2, biz_no, 1, location_id, goods_id, "",
            before, change, before + change, created.strftime("%Y-%m-%d %H:%M:%S"),
        ))
    _bulk(conn, "INSERT INTO inventory_log (biz_type, biz_no, warehouse_id, location_id, goods_id, batch_no, before_qty, change_qty, after_qty, create_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", logs)


def _seed_documents(conn) -> None:
    _bulk(conn, "INSERT INTO stock_in (stock_in_id, stock_in_no, in_type, biz_id, warehouse_id, total_qty, status, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, "RK202612070001", 1, 3, 1, 100, 3, "admin", "2026-12-07 10:00:00", "采购入库已完成"),
        (2, "RK202612080001", 1, 6, 1, 200, 1, "admin", "2026-12-08 09:30:00", "包装材料采购入库"),
        (3, "RK202612080002", 4, None, 2, 50, 0, "admin", "2026-12-08 14:20:00", "其他入库草稿"),
        (4, "RK202612090001", 2, 1, 1, 30, 2, "admin", "2026-12-09 08:10:00", "销售退货入库"),
    ])
    _bulk(conn, "INSERT INTO stock_in_item (stock_in_id, goods_id, qty, price, batch_no, production_date, expire_date, location_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, 1, 60, 45.00, "B20261201", "2026-11-20", "2027-11-19", 1),
        (1, 2, 40, 12.50, "", "2026-11-25", None, 2),
        (2, 16, 120, 3.20, "", None, None, 4),
        (2, 19, 80, 6.80, "", None, None, 5),
        (3, 15, 50, 28.00, "", None, None, 7),
        (4, 7, 30, 320.00, "", None, None, 4),
    ])
    _bulk(conn, "INSERT INTO stock_out (stock_out_id, stock_out_no, out_type, customer_id, warehouse_id, total_qty, status, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, "CK202612070001", 1, 1, 1, 40, 3, "admin", "2026-12-07 15:00:00", "销售出库已完成"),
        (2, "CK202612080001", 1, 2, 1, 60, 1, "admin", "2026-12-08 11:20:00", "销售出库待审核"),
        (3, "CK202612090001", 4, None, 2, 15, 0, "admin", "2026-12-09 08:30:00", "样品领用草稿"),
    ])
    _bulk(conn, "INSERT INTO stock_out_item (stock_out_id, goods_id, qty, batch_no, location_id) VALUES (?, ?, ?, ?, ?)", [
        (1, 1, 25, "B20261001", 1),
        (1, 3, 15, "", 2),
        (2, 2, 60, "", 2),
        (3, 18, 15, "", 8),
    ])
    _bulk(conn, "INSERT INTO stock_adjust (adjust_no, warehouse_id, location_id, goods_id, batch_no, before_qty, change_qty, after_qty, reason, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        ("TZ202612060001", 1, 3, 5, "", 190, -10, 180, "损耗报废", "admin", "2026-12-06 14:00:00", "潮湿损坏"),
        ("TZ202612080001", 2, 7, 15, "", 240, 20, 260, "盘盈调整", "admin", "2026-12-08 10:30:00", None),
    ])
    _bulk(conn, "INSERT INTO stock_move (move_no, warehouse_id, goods_id, batch_no, from_location_id, to_location_id, qty, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        ("YK202612050001", 1, 1, "B20261001", 1, 5, 30, "admin", "2026-12-05 09:40:00", "补货至拣货位"),
        ("YK202612080001", 2, 19, "", 7, 8, 40, "admin", "2026-12-08 16:10:00", None),
    ])
    _bulk(conn, "INSERT INTO stock_check (check_no, scope, warehouse_id, goods_ids, total_items, status, create_by, create_time, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        ("PD202612040001", 4, 1, "3", 1, 3, "admin", "2026-12-04 17:30:00", "月度盘点已完成"),
        ("PD202612080001", 4, 2, "18", 1, 1, "admin", "2026-12-08 15:00:00", "抽盘盘点中"),
    ])
    _bulk(conn, "INSERT INTO stock_check_item (check_id, goods_id, location_id, batch_no, book_qty, actual_qty, diff_qty) VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (1, 3, 2, "", 265, 260, -5),
        (2, 18, 8, "", 175, 180, 5),
    ])


def _seed_material_alias(conn) -> None:
    _bulk(conn, "INSERT INTO material_alias (goods_id, alias_name, normalized_name, source, create_by) VALUES (?, ?, ?, ?, ?)", [
        (1, "PD快充头", "pd快充头", "manual", "admin"),
        (2, "Type-C数据线", "typec数据线", "manual", "admin"),
        (4, "0603电容", "0603电容", "manual", "admin"),
    ])
