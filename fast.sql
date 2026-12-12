/*
Navicat Premium Data Transfer

Source Server         : localhost
Source Server Type    : MySQL
Source Server Version : 80044
Source Host           : localhost:3306
Source Schema         : fast

Target Server Type    : MySQL
Target Server Version : 80044
File Encoding         : 65001
*/

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------
-- Table structure for menu
-- ----------------------------
DROP TABLE IF EXISTS `menu`;
CREATE TABLE `menu` (
  `menu_id` int NOT NULL AUTO_INCREMENT COMMENT '菜单ID',
  `menu_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '菜单名称',
  `parent_id` int NULL DEFAULT 0 COMMENT '父菜单ID',
  `menu_sort` int NOT NULL COMMENT '菜单排序',
  `path` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '路由地址',
  `component` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '组件路径',
  `menu_type` varchar(10) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '菜单类型(M目录 C菜单)',
  `icon` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '菜单图标',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`menu_id`) USING BTREE,
  UNIQUE INDEX `menu_id` (`menu_id` ASC) USING BTREE
);

-- ----------------------------
-- Records of menu
-- ----------------------------
INSERT INTO `menu` (`menu_id`, `menu_name`, `parent_id`, `menu_sort`, `path`, `component`, `menu_type`, `icon`) VALUES
(6, '基础数据', 0, 2, NULL, NULL, 'M', 'menu'),
(7, '商品管理', 6, 4, 'goods', 'wms/goods/index', 'C', 'goods'),
(8, '仓库管理', 6, 5, 'warehouse', 'wms/warehouse/index', 'C', 'warehouse'),
(9, '入库管理', 0, 3, 'stock', NULL, 'M', 'stock'),
(10, '入库单', 9, 1, 'stockin', 'wms/stockIn/index', 'C', 'stock'),
(11, '库存管理', 0, 4, 'inventory', NULL, 'M', 'warehouse'),
(12, '库存冻结', 11, 6, 'stockFreeze', 'wms/stockFreeze/index', 'C', 'freeze'),
(13, '仓储多Agent', 0, 7, 'aiAgent', 'agent/index', 'C', '仓储多Agent');

-- ----------------------------
-- Table structure for supplier
-- ----------------------------
DROP TABLE IF EXISTS `supplier`;
CREATE TABLE `supplier` (
  `supplier_id` bigint NOT NULL AUTO_INCREMENT COMMENT '供应商ID',
  `supplier_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '供应商编码',
  `supplier_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '供应商名称',
  `contact` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '联系人',
  `phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '联系电话',
  `address` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '地址',
  `status` tinyint NOT NULL DEFAULT 1 COMMENT '状态(0停用 1启用)',
  `create_by` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '创建者',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_by` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '更新者',
  `update_time` datetime NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`supplier_id`) USING BTREE,
  UNIQUE INDEX `uk_supplier_code` (`supplier_code`) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '供应商' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Records of supplier
-- ----------------------------
INSERT INTO `supplier` (`supplier_code`, `supplier_name`, `contact`, `phone`, `address`, `status`, `create_by`, `create_time`, `remark`) VALUES
('SUP001', '华东钢铁贸易有限公司', '张伟', '13812345678', '上海市宝山区铁山路188号', 1, 'admin', '2026-10-01 09:15:00', '主打螺纹钢、角钢，月结30天'),
('SUP002', '广州塑胶原料有限公司', '李娜', '13923456789', '广东省广州市黄埔区科学大道52号', 1, 'admin', '2026-10-03 10:30:00', 'ABS、PP原料稳定供货'),
('SUP003', '深圳市华芯电子元器件有限公司', '王强', '13634567890', '广东省深圳市南山区科技园南区', 1, 'admin', '2026-10-06 14:20:00', '芯片、电容需提前两周下单'),
('SUP004', '京诚五金机电批发部', '陈静', '010-56781234', '北京市丰台区成寿寺路甲12号', 1, 'admin', '2026-10-09 11:00:00', NULL),
('SUP005', '苏州锦华纺织面料厂', '刘洋', '13745678901', '江苏省苏州市吴中区东吴南路299号', 1, 'admin', '2026-10-12 15:45:00', '纯棉、涤纶面料，支持小批量'),
('SUP006', '杭州安稳包装材料有限公司', '赵敏', '13556789012', '浙江省杭州市余杭区良渚街道7号桥', 1, 'admin', '2026-10-15 09:50:00', '纸箱、缠绕膜，当日达'),
('SUP007', '东莞市精工机械配件厂', '孙磊', '13867890123', '广东省东莞市长安镇霄边社区工业区', 1, 'admin', NULL, NULL),
('SUP008', '蜀汉化工原料贸易有限公司', '周涛', '13978901234', '四川省成都市青白江区工业集中发展区', 1, 'admin', NULL, NULL),
('SUP009', '江城汽车零部件供应商', '吴桂芳', '027-87654321', NULL, 1, 'admin', NULL, NULL),
('SUP010', '甬城日用百货批发部', '郑浩', '13789012345', '浙江省宁波市鄞州区中兴路518号', 1, 'admin', NULL, NULL);

-- ----------------------------
-- Table structure for customer
-- ----------------------------
DROP TABLE IF EXISTS `customer`;
CREATE TABLE `customer` (
  `customer_id` bigint NOT NULL AUTO_INCREMENT COMMENT '客户ID',
  `customer_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '客户名称',
  `contact` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '联系人',
  `phone` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '联系电话',
  `address` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '地址',
  `create_by` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '创建者',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`customer_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 11 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '客户' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Records of customer
-- ----------------------------
INSERT INTO `customer` (`customer_id`, `customer_name`, `contact`, `phone`, `address`, `create_by`, `create_time`, `remark`) VALUES
(1, '深圳中科智联电子有限公司', '刘志明', '13811112222', '广东省深圳市南山区科技园科苑路15号', 'admin', '2026-10-02 09:20:00', '智能硬件方案商，月结15天'),
(2, '杭州云脉信息技术有限公司', '王芳', '13922223333', '浙江省杭州市西湖区文三路90号', 'admin', '2026-10-04 10:15:00', '软件服务商，办公设备采购大户'),
(3, '成都锦程商贸有限公司', '李建国', '13633334444', '四川省成都市高新区天府大道北段1700号', 'admin', '2026-10-07 14:30:00', '日用百货批发，现款现结'),
(4, '北京华宇建设工程有限公司', '张德福', '010-66667777', '北京市大兴区亦庄经济技术开发区荣华中路10号', 'admin', '2026-10-10 11:00:00', '项目制采购，需分批送货到工地'),
(5, '武汉三江机电设备有限公司', '陈红梅', '13755556666', '湖北省武汉市东湖新技术开发区光谷大道77号', 'admin', '2026-10-13 15:45:00', '机电设备集成商'),
(6, '苏州隆盛精密制造有限公司', '赵永刚', '13566667777', '江苏省苏州市工业园区星塘街200号', 'admin', '2026-10-16 09:50:00', '精密零部件定制，月订单稳定'),
(7, '广州市绿源家电连锁有限公司', '孙晓丽', '13877778888', '广东省广州市天河区体育西路维多利广场', 'admin', NULL, NULL),
(8, '青岛海诺进出口贸易有限公司', '周文杰', '0532-88889999', '山东省青岛市市南区香港中路20号', 'admin', NULL, NULL),
(9, '西安大唐百货批发中心', '吴建军', '13999990000', '陕西省西安市未央区凤城五路26号', 'admin', NULL, NULL),
(10, '长沙湘江数控设备有限公司', '郑晓燕', '13600001111', '湖南省长沙市岳麓区麓谷高新区麓天路', 'admin', NULL, NULL);

-- ----------------------------
-- Table structure for goods_category
-- ----------------------------
DROP TABLE IF EXISTS `goods_category`;
CREATE TABLE `goods_category` (
  `category_id` bigint NOT NULL AUTO_INCREMENT COMMENT '分类ID',
  `parent_id` bigint NOT NULL DEFAULT 0 COMMENT '父分类ID(0=顶级分类)',
  `category_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '分类名称',
  `sort` int NOT NULL DEFAULT 0 COMMENT '显示排序',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`category_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 13 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '商品分类' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Records of goods_category
-- ----------------------------
INSERT INTO `goods_category` (`category_id`, `parent_id`, `category_name`, `sort`, `create_time`, `remark`) VALUES
(1, 0, '电子产品', 1, '2026-10-30 09:00:00', '数码电子产品总分类'),
(2, 1, '手机配件', 1, '2026-10-30 09:01:00', '充电器、数据线、手机壳等'),
(3, 1, '电子元器件', 2, '2026-10-30 09:02:00', '芯片、电阻、电容等'),
(4, 0, '服装面料', 2, '2026-10-30 09:03:00', '纺织类原料'),
(5, 4, '梭织面料', 1, '2026-10-30 09:04:00', '纯棉、涤棉梭织布'),
(6, 4, '针织面料', 2, '2026-10-30 09:05:00', '卫衣布、罗纹布等'),
(7, 0, '食品饮料', 3, '2026-10-30 09:06:00', '需关注保质期'),
(8, 7, '休闲食品', 1, '2026-10-30 09:07:00', '饼干、坚果、糖果'),
(9, 7, '包装耗材', 4, '2026-10-30 09:08:00', '纸箱、胶带、标签'),
(10, 9, '纸箱纸盒', 1, '2026-10-30 09:09:00', '各种规格纸箱纸盒'),
(11, 9, '缝纫胶袋', 2, '2026-10-30 09:10:00', NULL),
(12, 0, '五金机电', 5, '2026-10-30 09:11:00', '轴承、电机等');

-- ----------------------------
-- Table structure for goods
-- ----------------------------
DROP TABLE IF EXISTS `goods`;
CREATE TABLE `goods` (
  `goods_id` bigint NOT NULL AUTO_INCREMENT COMMENT '商品ID',
  `goods_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '商品编码',
  `goods_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '商品名称',
  `category_id` bigint NOT NULL COMMENT '商品分类ID',
  `spec` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '规格型号',
  `unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '基本单位(个/条/盒/米...)',
  `min_stock` int NOT NULL DEFAULT 0 COMMENT '安全库存下限(低库存预警依据)',
  `max_stock` int NULL DEFAULT NULL COMMENT '库存上限(超储预警依据，NULL=不设上限)',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`goods_id`) USING BTREE,
  UNIQUE INDEX `uk_goods_code` (`goods_code` ASC) USING BTREE,
  INDEX `idx_goods_category` (`category_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '商品' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Records of goods
-- ----------------------------
INSERT INTO `goods` (`goods_id`, `goods_code`, `goods_name`, `category_id`, `spec`, `unit`, `min_stock`, `max_stock`, `create_time`, `remark`) VALUES
(1, 'GOODS001', '快充充电器 20W 黑色', 2, '20W/USB-C/黑色', '个', 50, 500, '2026-10-30 10:00:00', '支持QC/PD协议'),
(2, 'GOODS002', 'USB-C 编织数据线 1米', 2, '1米/60W/尼龙编织', '条', 100, 1000, '2026-10-30 10:01:00', NULL),
(3, 'GOODS003', '磨砂保护壳 iPhone 15', 2, '磨砂/黑色/全包', '个', 80, 600, '2026-10-30 10:02:00', NULL),
(4, 'GOODS004', '贴片电容 100nF 0603', 3, '0603/50V/±10%', '盒', 20, 200, '2026-10-30 10:03:00', '每盒4000粒'),
(5, 'GOODS005', '贴片电阻 10KΩ 0805', 3, '0805/1%精度', '卷', 30, 300, '2026-10-30 10:04:00', '每卷5000粒'),
(6, 'GOODS006', '电解电容 470μF/25V', 3, '6.3x11mm/25V', '个', 200, 2000, '2026-10-30 10:05:00', '主板电源滤波'),
(7, 'GOODS007', '无线蓝牙耳机 Pro', 1, '白色/蓝牙5.3', '副', 30, 300, '2026-10-30 10:06:00', '直接挂一级分类'),
(8, 'GOODS008', '智能手环 6', 1, '黑色/1.47英寸', '个', 20, 200, '2026-10-30 10:07:00', '直接挂一级分类'),
(9, 'GOODS009', '纯棉梭织面料 32S', 5, '32S/幅宽130cm/180g', '米', 200, NULL, '2026-10-30 10:08:00', '不设库存上限'),
(10, 'GOODS010', '涤塔夫四面弹面料', 5, '190T/幅宽150cm', '米', 150, 1500, '2026-10-30 10:09:00', NULL),
(11, 'GOODS011', '涤纶针织罗纹布', 6, 'CJ40D/180g', '千克', 100, 800, '2026-10-30 10:10:00', NULL),
(12, 'GOODS012', '三线卫衣布 380g', 6, '380g/㎡/全棉', '千克', 80, 600, '2026-10-30 10:11:00', NULL),
(13, 'GOODS013', '每日坚果混合装 750g', 8, '750g/30袋装', '盒', 30, 300, '2026-10-30 10:12:00', '需关注保质期'),
(14, 'GOODS014', '苏打饼干 380g', 8, '380g/整箱', '盒', 40, 400, '2026-10-30 10:13:00', '易碎品轻拿轻放'),
(15, 'GOODS015', '矿泉水 550ml*24瓶', 7, '550ml/24瓶装', '箱', 50, 500, '2026-10-30 10:14:00', '直接挂一级分类'),
(16, 'GOODS016', '五层瓦楞纸箱 400*300*200', 10, '400*300*200mm/五层AA', '个', 500, 5000, '2026-10-30 10:15:00', NULL),
(17, 'GOODS017', '三层快递纸箱 250*180*100', 10, '250*180*100mm/三层', '个', 800, 8000, '2026-10-30 10:16:00', NULL),
(18, 'GOODS018', 'PE缠绕膜 50cm*300m', 11, '50cm*300m/2.5kg', '卷', 50, NULL, '2026-10-30 10:17:00', NULL),
(19, 'GOODS019', '封箱胶带 48mm*150m', 11, '48mm*150m/透明', '卷', 200, 2000, '2026-10-30 10:18:00', NULL),
(20, 'GOODS020', '深沟球轴承 6204-2RS', 12, '6204-2RS/铬钢/双面密封', '个', 40, 400, '2026-10-30 10:19:00', NULL),
(21, 'GOODS021', '电动角磨机 850W', 12, '850W/100mm', '台', 5, 50, '2026-10-30 10:20:00', '含辅助手柄');

-- ----------------------------
-- Table structure for warehouse
-- ----------------------------
DROP TABLE IF EXISTS `warehouse`;
CREATE TABLE `warehouse` (
  `warehouse_id` bigint NOT NULL AUTO_INCREMENT COMMENT '仓库ID',
  `warehouse_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '仓库编码',
  `warehouse_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '仓库名称',
  `address` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '仓库地址',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`warehouse_id`) USING BTREE,
  UNIQUE INDEX `uk_warehouse_code` (`warehouse_code` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '仓库' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for area
-- ----------------------------
DROP TABLE IF EXISTS `area`;
CREATE TABLE `area` (
  `area_id` bigint NOT NULL AUTO_INCREMENT COMMENT '库区ID',
  `warehouse_id` bigint NOT NULL COMMENT '所属仓库ID',
  `area_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '库区编码(仓库内唯一)',
  `area_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '库区名称',
  `area_type` tinyint NOT NULL COMMENT '库区类型(1存储区 2拣货区 3暂存区 4不合格品区 5退货区)',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`area_id`) USING BTREE,
  UNIQUE INDEX `uk_area_code` (`warehouse_id` ASC, `area_code` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '库区' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for location
-- ----------------------------
DROP TABLE IF EXISTS `location`;
CREATE TABLE `location` (
  `location_id` bigint NOT NULL AUTO_INCREMENT COMMENT '库位ID',
  `area_id` bigint NOT NULL COMMENT '所属库区ID',
  `location_code` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '库位编码(库区内唯一)',
  `location_type` tinyint NOT NULL COMMENT '库位类型(1存储 2拣货 3暂存 4不合格)',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`location_id`) USING BTREE,
  UNIQUE INDEX `uk_location_code` (`area_id` ASC, `location_code` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '库位' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Records of warehouse
-- ----------------------------
INSERT INTO `warehouse` (`warehouse_id`, `warehouse_code`, `warehouse_name`, `address`, `create_time`, `remark`) VALUES
(1, 'WH001', '中央仓', '四川省成都市新都区工业大道东段520号', '2026-10-30 09:00:00', '总仓，主力发货仓'),
(2, 'WH002', '高新分仓', '四川省成都市郫都区高新西区西芯大道588号', '2026-10-30 09:01:00', '区域配送仓');

-- ----------------------------
-- Records of area
-- ----------------------------
INSERT INTO `area` (`area_id`, `warehouse_id`, `area_code`, `area_name`, `area_type`, `create_time`, `remark`) VALUES
(1, 1, 'A01', '存储一区', 1, '2026-10-30 09:05:00', '大宗商品主存储区'),
(2, 1, 'A02', '存储二区', 1, '2026-10-30 09:06:00', NULL),
(3, 1, 'P01', '拣货区', 2, '2026-10-30 09:07:00', '出库拣货作业区'),
(4, 1, 'S01', '收货暂存区', 3, '2026-10-30 09:08:00', '到货暂存待验收');

-- ----------------------------
-- Table structure for stock_in
-- ----------------------------
DROP TABLE IF EXISTS `stock_in`;
CREATE TABLE `stock_in` (
  `stock_in_id` bigint NOT NULL AUTO_INCREMENT COMMENT '入库单ID',
  `stock_in_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '入库单号(RK+日期+4位流水)',
  `in_type` int NOT NULL COMMENT '入库类型(1采购入库 2销售退货入库 3调拨入库 4其他入库)',
  `biz_id` bigint NULL DEFAULT NULL COMMENT '往来对象ID(采购=供应商ID，退货=客户ID，调拨/其他=NULL)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID(关联warehouse.warehouse_id)',
  `total_qty` int NOT NULL DEFAULT 0 COMMENT '总数量(明细汇总)',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '状态(0草稿 1待审核 2已审核 3已入库 4已取消)',
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '制单人',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  `request_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '幂等请求ID(客户端重试必须复用)',
  `version` int NOT NULL DEFAULT 0 COMMENT '乐观锁版本号(每次状态/内容变更+1)',
  PRIMARY KEY (`stock_in_id`) USING BTREE,
  UNIQUE INDEX `uk_stock_in_no` (`stock_in_no` ASC) USING BTREE,
  UNIQUE INDEX `uk_stock_in_request_id` (`request_id` ASC) USING BTREE,
  INDEX `idx_stock_in_warehouse` (`warehouse_id` ASC) USING BTREE,
  INDEX `idx_stock_in_status` (`status` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '入库单' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_in_item
-- ----------------------------
DROP TABLE IF EXISTS `stock_in_item`;
CREATE TABLE `stock_in_item` (
  `item_id` bigint NOT NULL AUTO_INCREMENT COMMENT '明细ID',
  `stock_in_id` bigint NOT NULL COMMENT '入库单ID(关联stock_in.stock_in_id)',
  `goods_id` bigint NOT NULL COMMENT '商品ID(关联goods.goods_id)',
  `qty` int NOT NULL COMMENT '入库数量',
  `price` decimal(12,2) NULL DEFAULT NULL COMMENT '单价(选填)',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号(选填，未填存空串)',
  `production_date` date NULL DEFAULT NULL COMMENT '生产日期(选填)',
  `expire_date` date NULL DEFAULT NULL COMMENT '失效日期(选填)',
  `location_id` bigint NOT NULL COMMENT '上架库位ID(关联location.location_id)',
  PRIMARY KEY (`item_id`) USING BTREE,
  INDEX `idx_item_stock_in` (`stock_in_id` ASC) USING BTREE,
  INDEX `idx_item_goods` (`goods_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '入库单明细' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for inventory
-- ----------------------------
DROP TABLE IF EXISTS `inventory`;
CREATE TABLE `inventory` (
  `inventory_id` bigint NOT NULL AUTO_INCREMENT COMMENT '库存ID',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `location_id` bigint NOT NULL COMMENT '库位ID',
  `goods_id` bigint NOT NULL COMMENT '商品ID',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号(无批次商品存空串)',
  `qty` int NOT NULL DEFAULT 0 COMMENT '在库数量',
  `frozen_qty` int NOT NULL DEFAULT 0 COMMENT '冻结数量(P1预留)，可用数量=qty-frozen_qty',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最后变动时间(数据库自动维护)',
  PRIMARY KEY (`inventory_id`) USING BTREE,
  UNIQUE INDEX `uk_inv` (`warehouse_id` ASC, `location_id` ASC, `goods_id` ASC, `batch_no` ASC) USING BTREE,
  INDEX `idx_inv_goods` (`goods_id` ASC) USING BTREE,
  CONSTRAINT `chk_inv_qty_nonneg` CHECK (`qty` >= 0),
  CONSTRAINT `chk_inv_frozen_nonneg` CHECK (`frozen_qty` >= 0),
  CONSTRAINT `chk_inv_frozen_le_qty` CHECK (`frozen_qty` <= `qty`)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '实时库存' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for inventory_log
-- ----------------------------
DROP TABLE IF EXISTS `inventory_log`;
CREATE TABLE `inventory_log` (
  `log_id` bigint NOT NULL AUTO_INCREMENT COMMENT '流水ID',
  `biz_type` tinyint NOT NULL COMMENT '业务类型(1入库 2出库 3调整 4移库 5盘点)',
  `biz_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '业务单号',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `location_id` bigint NOT NULL COMMENT '库位ID',
  `goods_id` bigint NOT NULL COMMENT '商品ID',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号',
  `before_qty` int NOT NULL COMMENT '变动前数量',
  `change_qty` int NOT NULL COMMENT '变动数量(入库+ 出库-)',
  `after_qty` int NOT NULL COMMENT '变动后数量',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  PRIMARY KEY (`log_id`) USING BTREE,
  INDEX `idx_log_goods_time` (`goods_id` ASC, `create_time` ASC) USING BTREE,
  INDEX `idx_log_wh_goods_time` (`warehouse_id` ASC, `goods_id` ASC, `create_time` ASC) USING BTREE,
  INDEX `idx_log_biz_no` (`biz_no` ASC) USING BTREE,
  CONSTRAINT `chk_log_before_nonneg` CHECK (`before_qty` >= 0),
  CONSTRAINT `chk_log_after_nonneg` CHECK (`after_qty` >= 0)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '库存流水' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_freeze
-- ----------------------------
DROP TABLE IF EXISTS `stock_freeze`;
CREATE TABLE `stock_freeze` (
  `freeze_id` bigint NOT NULL AUTO_INCREMENT COMMENT '冻结单ID',
  `freeze_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '冻结单号(DJ+yyyyMMdd+4位流水)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID(关联warehouse.warehouse_id)',
  `location_id` bigint NOT NULL COMMENT '库位ID(关联location.location_id)',
  `goods_id` bigint NOT NULL COMMENT '商品ID(关联goods.goods_id)',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号(无批次商品存空串，与inventory表约定一致)',
  `qty` int NOT NULL COMMENT '冻结数量(正数)',
  `unfreeze_qty` int NOT NULL DEFAULT 0 COMMENT '累计已解冻数量(0<=unfreeze_qty<=qty，累计等于qty时状态翻为已解冻)',
  `freeze_type` tinyint NOT NULL COMMENT '冻结类型(1质量存疑 2客诉 3待报废 4其他)',
  `reason` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '冻结原因说明',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '状态(0冻结中 1已解冻)',
  `unfreeze_by` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '解冻人(最后一次解冻)',
  `unfreeze_time` datetime NULL DEFAULT NULL COMMENT '解冻时间(最后一次解冻)',
  `create_by` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '冻结人',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '冻结时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`freeze_id`) USING BTREE,
  UNIQUE INDEX `uk_freeze_no` (`freeze_no` ASC) USING BTREE,
  INDEX `idx_freeze_goods` (`goods_id` ASC) USING BTREE,
  INDEX `idx_freeze_warehouse` (`warehouse_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '库存冻结记录' ROW_FORMAT = DYNAMIC;

SET FOREIGN_KEY_CHECKS = 1;
SET NAMES utf8mb4;

-- ============================================================
-- 业务扩展：出库单 / 库存调整 / 移库 / 盘点 + 示例数据
-- ============================================================

-- ----------------------------
-- Table structure for stock_out
-- ----------------------------
DROP TABLE IF EXISTS `stock_out`;
CREATE TABLE `stock_out` (
  `stock_out_id` bigint NOT NULL AUTO_INCREMENT COMMENT '出库单ID(自增)',
  `stock_out_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '出库单号(CK+yyyyMMdd+4位流水，全局唯一)',
  `out_type` int NOT NULL COMMENT '出库类型(1销售出库 2调拨出库 3报废出库 4其他出库)',
  `customer_id` bigint NULL DEFAULT NULL COMMENT '客户ID(销售出库必填，其余类型NULL)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID(整单共用一个仓库)',
  `total_qty` int NOT NULL DEFAULT 0 COMMENT '总数量(明细汇总)',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '状态(0草稿 1待审核 2已审核 3已出库 4已取消)',
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '制单人',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间(库端默认)',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  `request_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '幂等请求ID(客户端重试必须复用)',
  `version` int NOT NULL DEFAULT 0 COMMENT '乐观锁版本号(每次状态/内容变更+1)',
  PRIMARY KEY (`stock_out_id`) USING BTREE,
  UNIQUE INDEX `uk_stock_out_no` (`stock_out_no` ASC) USING BTREE,
  UNIQUE INDEX `uk_stock_out_request_id` (`request_id` ASC) USING BTREE,
  INDEX `idx_stock_out_warehouse` (`warehouse_id` ASC) USING BTREE,
  INDEX `idx_stock_out_status` (`status` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '出库单' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_out_item
-- ----------------------------
DROP TABLE IF EXISTS `stock_out_item`;
CREATE TABLE `stock_out_item` (
  `item_id` bigint NOT NULL AUTO_INCREMENT COMMENT '明细ID(自增)',
  `stock_out_id` bigint NOT NULL COMMENT '出库单ID(关联stock_out)',
  `goods_id` bigint NOT NULL COMMENT '商品ID(关联goods)',
  `qty` int NOT NULL COMMENT '出库数量',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号(选填，未填存空串)',
  `location_id` bigint NOT NULL COMMENT '拣货库位ID(关联location)',
  PRIMARY KEY (`item_id`) USING BTREE,
  INDEX `idx_item_stock_out` (`stock_out_id` ASC) USING BTREE,
  INDEX `idx_item_out_goods` (`goods_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '出库单明细' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_adjust
-- ----------------------------
DROP TABLE IF EXISTS `stock_adjust`;
CREATE TABLE `stock_adjust` (
  `adjust_id` bigint NOT NULL AUTO_INCREMENT COMMENT '调整单ID',
  `adjust_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '调整单号(TZ+日期+4位流水)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `location_id` bigint NOT NULL COMMENT '库位ID',
  `goods_id` bigint NOT NULL COMMENT '商品ID',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号',
  `before_qty` int NOT NULL COMMENT '调整前数量',
  `change_qty` int NOT NULL COMMENT '变动数量(可正可负)',
  `after_qty` int NOT NULL COMMENT '调整后数量',
  `reason` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '调整原因',
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '操作人',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`adjust_id`) USING BTREE,
  UNIQUE INDEX `uk_adjust_no` (`adjust_no` ASC) USING BTREE,
  INDEX `idx_adjust_goods` (`goods_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '库存调整单' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_move
-- ----------------------------
DROP TABLE IF EXISTS `stock_move`;
CREATE TABLE `stock_move` (
  `move_id` bigint NOT NULL AUTO_INCREMENT COMMENT '移库单ID(自增)',
  `move_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '移库单号(YK+yyyyMMdd+4位流水，全局唯一)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID(移库不跨仓)',
  `goods_id` bigint NOT NULL COMMENT '商品ID',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号(空串=无批次商品)',
  `from_location_id` bigint NOT NULL COMMENT '源库位ID',
  `to_location_id` bigint NOT NULL COMMENT '目标库位ID',
  `qty` int NOT NULL COMMENT '移库数量(整数)',
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '操作人',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间(库端默认)',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`move_id`) USING BTREE,
  UNIQUE INDEX `uk_move_no` (`move_no` ASC) USING BTREE,
  INDEX `idx_move_goods` (`goods_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '移库单' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_check
-- ----------------------------
DROP TABLE IF EXISTS `stock_check`;
CREATE TABLE `stock_check` (
  `check_id` bigint NOT NULL AUTO_INCREMENT COMMENT '盘点单ID(自增)',
  `check_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '盘点单号(PD+yyyyMMdd+4位流水，全局唯一)',
  `scope` tinyint NOT NULL COMMENT '盘点范围(1全仓 2按库区 3按商品分类 4按指定商品)',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `area_id` bigint NULL DEFAULT NULL COMMENT '库区ID(scope=2时必填，其余NULL)',
  `category_id` bigint NULL DEFAULT NULL COMMENT '商品分类ID(scope=3时必填，其余NULL)',
  `goods_ids` varchar(1000) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '指定商品ID集合(scope=4时必填，逗号分隔)',
  `total_items` int NOT NULL DEFAULT 0 COMMENT '盘点明细条数(快照时固化)',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '状态(0待盘点 1盘点中 2待审核 3已完成 4已取消)',
  `create_by` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '制单人',
  `create_time` datetime NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间(库端默认)',
  `remark` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '备注',
  PRIMARY KEY (`check_id`) USING BTREE,
  UNIQUE INDEX `uk_check_no` (`check_no` ASC) USING BTREE,
  INDEX `idx_check_warehouse` (`warehouse_id` ASC) USING BTREE,
  INDEX `idx_check_status` (`status` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '盘点单' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for stock_check_item
-- ----------------------------
DROP TABLE IF EXISTS `stock_check_item`;
CREATE TABLE `stock_check_item` (
  `item_id` bigint NOT NULL AUTO_INCREMENT COMMENT '明细ID(自增)',
  `check_id` bigint NOT NULL COMMENT '盘点单ID(关联stock_check)',
  `goods_id` bigint NOT NULL COMMENT '商品ID',
  `location_id` bigint NOT NULL COMMENT '库位ID',
  `batch_no` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT '' COMMENT '批次号(空串=无批次商品)',
  `book_qty` int NOT NULL COMMENT '账面数量(快照固化)',
  `actual_qty` int NULL DEFAULT NULL COMMENT '实盘数量(未录入为NULL)',
  `diff_qty` int NULL DEFAULT NULL COMMENT '差异数量(实盘-账面，提交时计算)',
  PRIMARY KEY (`item_id`) USING BTREE,
  INDEX `idx_item_check` (`check_id` ASC) USING BTREE,
  INDEX `idx_check_item_goods` (`goods_id` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_bin COMMENT = '盘点单明细' ROW_FORMAT = DYNAMIC;

-- ----------------------------
-- Table structure for chat_session
-- ----------------------------
DROP TABLE IF EXISTS `chat_session`;
CREATE TABLE `chat_session` (
  `session_id` varchar(64) NOT NULL COMMENT '会话ID(前端UUID)',
  `user_id` int NOT NULL COMMENT '所属用户ID',
  `title` varchar(100) NOT NULL DEFAULT '新会话' COMMENT '会话标题(首条消息截断生成)',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`session_id`),
  INDEX `idx_chat_session_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='AI会话';

-- ----------------------------
-- Table structure for chat_message
-- ----------------------------
DROP TABLE IF EXISTS `chat_message`;
CREATE TABLE `chat_message` (
  `message_id` bigint NOT NULL AUTO_INCREMENT COMMENT '消息ID',
  `session_id` varchar(64) NOT NULL COMMENT '会话ID',
  `role` varchar(10) NOT NULL COMMENT '角色(user/assistant)',
  `content` mediumtext NOT NULL COMMENT '消息文本',
  `agent` varchar(50) NULL DEFAULT NULL COMMENT '回答专家标识(assistant消息)',
  `steps` json NULL DEFAULT NULL COMMENT '执行步骤时间线JSON(assistant消息)',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`message_id`),
  INDEX `idx_chat_message_session` (`session_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='AI消息';

-- ============================================================
-- 示例数据
-- ============================================================

-- 库位（fast.sql 中只有库区，这里补齐库位）
INSERT INTO `location` (`location_id`, `area_id`, `location_code`, `location_type`, `create_time`, `remark`) VALUES
(1, 1, 'A01-01', 1, '2026-10-30 09:20:00', '存储一区01库位'),
(2, 1, 'A01-02', 1, '2026-10-30 09:21:00', NULL),
(3, 1, 'A01-03', 1, '2026-10-30 09:22:00', NULL),
(4, 2, 'A02-01', 1, '2026-10-30 09:23:00', NULL),
(5, 3, 'P01-01', 2, '2026-10-30 09:24:00', '拣货库位'),
(6, 4, 'S01-01', 3, '2026-10-30 09:25:00', '收货暂存'),
(7, 5, 'W2-A01-01', 1, '2026-10-30 09:26:00', '高新分仓存储位'),
(8, 5, 'W2-A01-02', 1, '2026-10-30 09:27:00', NULL);

-- 高新分仓库区
INSERT INTO `area` (`area_id`, `warehouse_id`, `area_code`, `area_name`, `area_type`, `create_time`, `remark`) VALUES
(5, 2, 'A01', '存储区', 1, '2026-10-30 09:10:00', '高新分仓主存储区');

-- 实时库存：覆盖正常、低于安全库存、超上限三种状态
INSERT INTO `inventory` (`inventory_id`, `warehouse_id`, `location_id`, `goods_id`, `batch_no`, `qty`, `frozen_qty`, `create_time`, `update_time`) VALUES
(1, 1, 1, 1, 'B20261001', 320, 20, '2026-10-30 10:00:00', '2026-12-08 15:20:00'),
(2, 1, 1, 2, '', 680, 0, '2026-10-30 10:00:00', '2026-12-08 14:10:00'),
(3, 1, 2, 3, '', 260, 0, '2026-10-30 10:00:00', '2026-12-07 16:40:00'),
(4, 1, 2, 4, 'B20261102', 150, 10, '2026-10-30 10:00:00', '2026-12-08 09:30:00'),
(5, 1, 3, 5, '', 180, 0, '2026-10-30 10:00:00', '2026-12-06 11:05:00'),
(6, 1, 3, 6, '', 150, 0, '2026-10-30 10:00:00', '2026-12-05 17:25:00'),
(7, 1, 4, 7, '', 20, 0, '2026-10-30 10:00:00', '2026-12-08 10:15:00'),
(8, 1, 4, 8, '', 95, 0, '2026-10-30 10:00:00', '2026-12-07 13:50:00'),
(9, 1, 5, 9, '', 420, 30, '2026-10-30 10:00:00', '2026-12-08 16:00:00'),
(10, 1, 5, 10, '', 360, 0, '2026-10-30 10:00:00', '2026-12-08 08:45:00'),
(11, 1, 5, 11, '', 240, 0, '2026-10-30 10:00:00', '2026-12-04 14:30:00'),
(12, 1, 6, 12, '', 120, 0, '2026-10-30 10:00:00', '2026-12-03 09:15:00'),
(13, 1, 6, 13, 'B20261115', 65, 0, '2026-10-30 10:00:00', '2026-12-08 11:20:00'),
(14, 1, 6, 14, '', 88, 0, '2026-10-30 10:00:00', '2026-12-07 15:35:00'),
(15, 2, 7, 15, '', 260, 0, '2026-10-30 10:00:00', '2026-12-08 13:05:00'),
(16, 2, 7, 16, '', 5200, 0, '2026-10-30 10:00:00', '2026-12-08 17:40:00'),
(17, 2, 8, 17, '', 8500, 100, '2026-10-30 10:00:00', '2026-12-08 12:10:00'),
(18, 2, 8, 18, '', 180, 0, '2026-10-30 10:00:00', '2026-12-06 16:55:00'),
(19, 2, 8, 19, '', 460, 0, '2026-10-30 10:00:00', '2026-12-05 10:20:00'),
(20, 1, 1, 20, '', 3, 0, '2026-10-30 10:00:00', '2026-12-08 18:00:00'),
(21, 1, 2, 21, '', 18, 0, '2026-10-30 10:00:00', '2026-12-08 18:05:00');

-- 库存流水：近 30 天每日入库 + 出库，供趋势图使用
INSERT INTO `inventory_log` (`biz_type`, `biz_no`, `warehouse_id`, `location_id`, `goods_id`, `batch_no`, `before_qty`, `change_qty`, `after_qty`, `create_time`)
WITH RECURSIVE seq(n) AS (SELECT 0 UNION ALL SELECT n + 1 FROM seq WHERE n < 59)
SELECT
  CASE WHEN MOD(n, 2) = 0 THEN 1 ELSE 2 END,
  CASE WHEN MOD(n, 2) = 0 THEN CONCAT('RK', DATE_FORMAT(DATE_SUB(CURDATE(), INTERVAL FLOOR(n / 2) DAY), '%Y%m%d'), LPAD(FLOOR(n / 2) + 1, 4, '0'))
       ELSE CONCAT('CK', DATE_FORMAT(DATE_SUB(CURDATE(), INTERVAL FLOOR(n / 2) DAY), '%Y%m%d'), LPAD(FLOOR(n / 2) + 1, 4, '0')) END,
  1,
  CASE WHEN MOD(n, 3) = 0 THEN 1 WHEN MOD(n, 3) = 1 THEN 2 ELSE 5 END,
  CASE WHEN MOD(n, 7) = 0 THEN 2 ELSE MOD(n, 19) + 1 END,
  '',
  100 + n * 3,
  CASE WHEN MOD(n, 2) = 0 THEN 40 + MOD(n * 7, 60) ELSE -(20 + MOD(n * 5, 40)) END,
  100 + n * 3 + CASE WHEN MOD(n, 2) = 0 THEN 40 + MOD(n * 7, 60) ELSE -(20 + MOD(n * 5, 40)) END,
  DATE_SUB(CURDATE(), INTERVAL FLOOR(n / 2) DAY) + INTERVAL (8 + MOD(n, 9)) HOUR
FROM seq;

-- 入库单示例
INSERT INTO `stock_in` (`stock_in_id`, `stock_in_no`, `in_type`, `biz_id`, `warehouse_id`, `total_qty`, `status`, `create_by`, `create_time`, `remark`) VALUES
(1, 'RK202612070001', 1, 3, 1, 100, 3, 'admin', '2026-12-07 10:00:00', '采购入库已完成'),
(2, 'RK202612080001', 1, 6, 1, 200, 1, 'admin', '2026-12-08 09:30:00', '包装材料采购入库'),
(3, 'RK202612080002', 4, NULL, 2, 50, 0, 'admin', '2026-12-08 14:20:00', '其他入库草稿'),
(4, 'RK202612090001', 2, 1, 1, 30, 2, 'admin', '2026-12-09 08:10:00', '销售退货入库');

INSERT INTO `stock_in_item` (`stock_in_id`, `goods_id`, `qty`, `price`, `batch_no`, `production_date`, `expire_date`, `location_id`) VALUES
(1, 1, 60, 45.00, 'B20261201', '2026-11-20', '2027-11-19', 1),
(1, 2, 40, 12.50, '', '2026-11-25', NULL, 2),
(2, 16, 120, 3.20, '', NULL, NULL, 4),
(2, 19, 80, 6.80, '', NULL, NULL, 5),
(3, 15, 50, 28.00, '', NULL, NULL, 7),
(4, 7, 30, 320.00, '', NULL, NULL, 4);

-- 出库单示例
INSERT INTO `stock_out` (`stock_out_id`, `stock_out_no`, `out_type`, `customer_id`, `warehouse_id`, `total_qty`, `status`, `create_by`, `create_time`, `remark`) VALUES
(1, 'CK202612070001', 1, 1, 1, 40, 3, 'admin', '2026-12-07 15:00:00', '销售出库已完成'),
(2, 'CK202612080001', 1, 2, 1, 60, 1, 'admin', '2026-12-08 11:20:00', '销售出库待审核'),
(3, 'CK202612090001', 4, NULL, 2, 15, 0, 'admin', '2026-12-09 08:30:00', '样品领用草稿');

INSERT INTO `stock_out_item` (`stock_out_id`, `goods_id`, `qty`, `batch_no`, `location_id`) VALUES
(1, 1, 25, 'B20261001', 1),
(1, 3, 15, '', 2),
(2, 2, 60, '', 2),
(3, 18, 15, '', 8);

-- 调整 / 移库 / 盘点示例
INSERT INTO `stock_adjust` (`adjust_no`, `warehouse_id`, `location_id`, `goods_id`, `batch_no`, `before_qty`, `change_qty`, `after_qty`, `reason`, `create_by`, `create_time`, `remark`) VALUES
('TZ202612060001', 1, 3, 5, '', 190, -10, 180, '损耗报废', 'admin', '2026-12-06 14:00:00', '潮湿损坏'),
('TZ202612080001', 2, 7, 15, '', 240, 20, 260, '盘盈调整', 'admin', '2026-12-08 10:30:00', NULL);

INSERT INTO `stock_move` (`move_no`, `warehouse_id`, `goods_id`, `batch_no`, `from_location_id`, `to_location_id`, `qty`, `create_by`, `create_time`, `remark`) VALUES
('YK202612050001', 1, 1, 'B20261001', 1, 5, 30, 'admin', '2026-12-05 09:40:00', '补货至拣货位'),
('YK202612080001', 2, 19, '', 7, 8, 40, 'admin', '2026-12-08 16:10:00', NULL);

-- 盘点主表（scope=4 按指定商品；示例两条各 1 条明细）
INSERT INTO `stock_check` (`check_no`, `scope`, `warehouse_id`, `goods_ids`, `total_items`, `status`, `create_by`, `create_time`, `remark`) VALUES
('PD202612040001', 4, 1, '3', 1, 3, 'admin', '2026-12-04 17:30:00', '月度盘点已完成'),
('PD202612080001', 4, 2, '18', 1, 1, 'admin', '2026-12-08 15:00:00', '抽盘盘点中');

INSERT INTO `stock_check_item` (`check_id`, `goods_id`, `location_id`, `batch_no`, `book_qty`, `actual_qty`, `diff_qty`) VALUES
(1, 3, 2, '', 265, 260, -5),
(2, 18, 8, '', 175, 180, 5);

-- ============================================================
-- 认证用户表（密码为 bcrypt 哈希，初始密码 admin/admin123、user/user123）
-- 角色：admin 管理员（读写） / user 普通用户（只读）
-- ============================================================
DROP TABLE IF EXISTS `sys_user`;
CREATE TABLE `sys_user` (
  `user_id` bigint NOT NULL AUTO_INCREMENT COMMENT '用户ID',
  `username` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '用户名',
  `password_hash` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '密码哈希(bcrypt)',
  `role` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT 'user' COMMENT '角色(admin/user)',
  `status` tinyint NOT NULL DEFAULT 1 COMMENT '状态(0停用 1启用)',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`user_id`) USING BTREE,
  UNIQUE KEY `uk_sys_user_name` (`username`) USING BTREE,
  KEY `idx_sys_user_role` (`role`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='系统用户' ROW_FORMAT=DYNAMIC;

INSERT INTO `sys_user` (`user_id`, `username`, `password_hash`, `role`, `status`) VALUES
(1, 'admin', '$2b$12$.k34Kqs9nsuILLm.8QgceO/g1DkJU8eNeRB/G5MLKlx26elKNUpFK', 'admin', 1),
(2, 'user',  '$2b$12$ivSMfMF5Jqe.MSBi.2QYQO7hUy7MKunwaVfQOnvrSjDL5AN/XB3uW', 'user', 1);

-- ============================================================
-- 幂等、乐观锁审计、仓库级库存、AI 权限与识单确认
-- ============================================================
DROP TABLE IF EXISTS `idempotency_record`;
CREATE TABLE `idempotency_record` (
  `idem_id` bigint NOT NULL AUTO_INCREMENT COMMENT '幂等记录ID',
  `request_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '客户端请求ID(全局唯一)',
  `scope` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '操作域(stock_in.insert等)',
  `actor_id` bigint NOT NULL COMMENT '发起用户ID(按用户隔离)',
  `request_hash` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '规范化请求体SHA256',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '0处理中 1成功 2业务失败',
  `response_json` text CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL COMMENT '首次结果JSON(成功或业务失败)',
  `resource_type` varchar(32) NULL DEFAULT NULL COMMENT '资源类型',
  `resource_id` bigint NULL DEFAULT NULL COMMENT '资源ID',
  `version` int NOT NULL DEFAULT 0 COMMENT '幂等记录版本',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`idem_id`) USING BTREE,
  UNIQUE KEY `uk_idempotency_request_id` (`request_id`) USING BTREE,
  KEY `idx_idem_actor_scope` (`actor_id`, `scope`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='请求幂等记录' ROW_FORMAT=DYNAMIC;

DROP TABLE IF EXISTS `document_operation_log`;
CREATE TABLE `document_operation_log` (
  `operation_id` bigint NOT NULL AUTO_INCREMENT COMMENT '操作记录ID',
  `document_type` varchar(32) NOT NULL COMMENT '单据类型(stock_in/stock_out)',
  `document_id` bigint NOT NULL COMMENT '单据ID',
  `document_no` varchar(50) NOT NULL COMMENT '单据编号',
  `action` varchar(32) NOT NULL COMMENT '动作(insert/update/submit/audit/reject/cancel/execute)',
  `from_status` tinyint NULL DEFAULT NULL COMMENT '变更前状态',
  `to_status` tinyint NULL DEFAULT NULL COMMENT '变更后状态',
  `version_before` int NOT NULL DEFAULT 0 COMMENT '变更前版本',
  `version_after` int NOT NULL DEFAULT 0 COMMENT '变更后版本',
  `actor_id` bigint NULL DEFAULT NULL COMMENT '操作人ID',
  `actor_name` varchar(64) NULL DEFAULT NULL COMMENT '操作人名称',
  `request_id` varchar(64) NULL DEFAULT NULL COMMENT '关联幂等请求ID',
  `detail` varchar(500) NULL DEFAULT NULL COMMENT '补充说明',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  PRIMARY KEY (`operation_id`) USING BTREE,
  KEY `idx_doc_op_doc` (`document_type`, `document_id`) USING BTREE,
  KEY `idx_doc_op_request` (`request_id`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='单据操作记录(append-only)' ROW_FORMAT=DYNAMIC;

DROP TABLE IF EXISTS `warehouse_inventory`;
CREATE TABLE `warehouse_inventory` (
  `warehouse_inventory_id` bigint NOT NULL AUTO_INCREMENT COMMENT '仓库级库存ID',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `goods_id` bigint NOT NULL COMMENT '物料ID',
  `qty` int NOT NULL DEFAULT 0 COMMENT '仓库级在库量(库位/批次汇总)',
  `frozen_qty` int NOT NULL DEFAULT 0 COMMENT '仓库级冻结量',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`warehouse_inventory_id`) USING BTREE,
  UNIQUE KEY `uk_wh_goods` (`warehouse_id`, `goods_id`) USING BTREE,
  CONSTRAINT `chk_wh_inv_qty_nonneg` CHECK (`qty` >= 0),
  CONSTRAINT `chk_wh_inv_frozen_nonneg` CHECK (`frozen_qty` >= 0),
  CONSTRAINT `chk_wh_inv_frozen_le_qty` CHECK (`frozen_qty` <= `qty`)
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='仓库级库存真相(仓库+物料唯一)' ROW_FORMAT=DYNAMIC;

DROP TABLE IF EXISTS `material_alias`;
CREATE TABLE `material_alias` (
  `alias_id` bigint NOT NULL AUTO_INCREMENT COMMENT '别名ID',
  `goods_id` bigint NOT NULL COMMENT '物料ID',
  `alias_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '原始别名',
  `normalized_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '归一化别名',
  `source` varchar(32) NOT NULL DEFAULT 'manual' COMMENT '来源(manual/ocr/history)',
  `create_by` varchar(64) NULL DEFAULT NULL COMMENT '维护人',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`alias_id`) USING BTREE,
  UNIQUE KEY `uk_material_alias_norm` (`goods_id`, `normalized_name`) USING BTREE,
  KEY `idx_alias_norm` (`normalized_name`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='物料别名与规格归一' ROW_FORMAT=DYNAMIC;

INSERT INTO `material_alias` (`goods_id`, `alias_name`, `normalized_name`, `source`, `create_by`) VALUES
(1, 'PD快充头', 'pd快充头', 'manual', 'admin'),
(2, 'Type-C数据线', 'typec数据线', 'manual', 'admin'),
(4, '0603电容', '0603电容', 'manual', 'admin');

DROP TABLE IF EXISTS `ai_tool_audit`;
CREATE TABLE `ai_tool_audit` (
  `audit_id` bigint NOT NULL AUTO_INCREMENT COMMENT 'AI工具审计ID',
  `user_id` bigint NULL DEFAULT NULL COMMENT '实际调用用户ID',
  `username` varchar(64) NULL DEFAULT NULL COMMENT '实际调用用户名',
  `session_id` varchar(64) NULL DEFAULT NULL COMMENT 'Agent会话ID',
  `tool_name` varchar(64) NOT NULL COMMENT '工具名',
  `capability` varchar(64) NOT NULL COMMENT '能力键',
  `risk_level` varchar(16) NOT NULL COMMENT '风险级别(read/draft/high)',
  `allowed` tinyint NOT NULL COMMENT '是否放行(0拒绝 1放行)',
  `reason` varchar(255) NULL DEFAULT NULL COMMENT '判定原因',
  `request_id` varchar(64) NULL DEFAULT NULL COMMENT '关联幂等请求ID',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '调用时间',
  PRIMARY KEY (`audit_id`) USING BTREE,
  KEY `idx_ai_audit_user_time` (`user_id`, `created_at`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='AI工具调用审计' ROW_FORMAT=DYNAMIC;

DROP TABLE IF EXISTS `ai_confirmation`;
CREATE TABLE `ai_confirmation` (
  `confirm_id` bigint NOT NULL AUTO_INCREMENT COMMENT '确认记录ID',
  `confirm_token` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '确认令牌',
  `user_id` bigint NOT NULL COMMENT '令牌所属用户ID(身份隔离)',
  `session_id` varchar(64) NULL DEFAULT NULL COMMENT 'Agent会话ID',
  `capability` varchar(64) NOT NULL COMMENT '能力键',
  `payload_hash` varchar(64) NOT NULL COMMENT '待确认载荷哈希',
  `confidence` decimal(5,4) NOT NULL DEFAULT 0 COMMENT '识别置信度',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '0待确认 1已使用 2已作废',
  `expires_at` datetime NOT NULL COMMENT '过期时间',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`confirm_id`) USING BTREE,
  UNIQUE KEY `uk_ai_confirm_token` (`confirm_token`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='AI低置信度人工确认令牌' ROW_FORMAT=DYNAMIC;

