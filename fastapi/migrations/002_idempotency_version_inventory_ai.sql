-- ============================================================
-- 迁移 002：request_id 幂等 / version 乐观锁 / 仓库级库存 / AI 权限审计
-- 目标库：wms（与 fast.sql 同库）
-- 说明：全部 DDL 按 information_schema 判存后执行，可重复导入；
--       不删除、不重置任何已有业务数据。
-- ============================================================

DROP PROCEDURE IF EXISTS `wms_add_column_if_missing`;
DROP PROCEDURE IF EXISTS `wms_add_index_if_missing`;
DROP PROCEDURE IF EXISTS `wms_add_constraint_if_missing`;

DELIMITER //

CREATE PROCEDURE `wms_add_column_if_missing`(
    IN p_table VARCHAR(64), IN p_column VARCHAR(64), IN p_ddl TEXT
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND COLUMN_NAME = p_column
    ) THEN
        SET @wms_sql = CONCAT('ALTER TABLE `', p_table, '` ADD COLUMN ', p_ddl);
        PREPARE wms_stmt FROM @wms_sql;
        EXECUTE wms_stmt;
        DEALLOCATE PREPARE wms_stmt;
    END IF;
END//

CREATE PROCEDURE `wms_add_index_if_missing`(
    IN p_table VARCHAR(64), IN p_index VARCHAR(64), IN p_ddl TEXT
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND INDEX_NAME = p_index
    ) THEN
        SET @wms_sql = CONCAT('ALTER TABLE `', p_table, '` ADD ', p_ddl);
        PREPARE wms_stmt FROM @wms_sql;
        EXECUTE wms_stmt;
        DEALLOCATE PREPARE wms_stmt;
    END IF;
END//

CREATE PROCEDURE `wms_add_constraint_if_missing`(
    IN p_table VARCHAR(64), IN p_constraint VARCHAR(64), IN p_ddl TEXT
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.TABLE_CONSTRAINTS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND CONSTRAINT_NAME = p_constraint
    ) THEN
        SET @wms_sql = CONCAT('ALTER TABLE `', p_table, '` ADD ', p_ddl);
        PREPARE wms_stmt FROM @wms_sql;
        EXECUTE wms_stmt;
        DEALLOCATE PREPARE wms_stmt;
    END IF;
END//

DELIMITER ;

-- 单据：request_id 唯一 + version 乐观锁（NULLable 保留旧客户端协议）
CALL wms_add_column_if_missing('stock_in', 'request_id',
    "varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '幂等请求ID'");
CALL wms_add_column_if_missing('stock_in', 'version',
    "int NOT NULL DEFAULT 0 COMMENT '乐观锁版本号'");
CALL wms_add_column_if_missing('stock_out', 'request_id',
    "varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL DEFAULT NULL COMMENT '幂等请求ID'");
CALL wms_add_column_if_missing('stock_out', 'version',
    "int NOT NULL DEFAULT 0 COMMENT '乐观锁版本号'");
CALL wms_add_index_if_missing('stock_in', 'uk_stock_in_request_id',
    'UNIQUE INDEX `uk_stock_in_request_id` (`request_id`)');
CALL wms_add_index_if_missing('stock_out', 'uk_stock_out_request_id',
    'UNIQUE INDEX `uk_stock_out_request_id` (`request_id`)');

CALL wms_add_index_if_missing('inventory_log', 'idx_log_wh_goods_time',
    'INDEX `idx_log_wh_goods_time` (`warehouse_id`, `goods_id`, `create_time`)');

-- 幂等记录
CREATE TABLE IF NOT EXISTS `idempotency_record` (
  `idem_id` bigint NOT NULL AUTO_INCREMENT COMMENT '幂等记录ID',
  `request_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '客户端请求ID',
  `scope` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '操作域',
  `actor_id` bigint NOT NULL COMMENT '发起用户ID',
  `request_hash` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '规范化请求体SHA256',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '0处理中 1成功 2业务失败',
  `response_json` text CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL COMMENT '首次结果JSON',
  `resource_type` varchar(32) NULL DEFAULT NULL COMMENT '资源类型',
  `resource_id` bigint NULL DEFAULT NULL COMMENT '资源ID',
  `version` int NOT NULL DEFAULT 0 COMMENT '幂等记录版本',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`idem_id`) USING BTREE,
  UNIQUE KEY `uk_idempotency_request_id` (`request_id`) USING BTREE,
  KEY `idx_idem_actor_scope` (`actor_id`, `scope`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='请求幂等记录' ROW_FORMAT=DYNAMIC;

-- 单据操作记录
CREATE TABLE IF NOT EXISTS `document_operation_log` (
  `operation_id` bigint NOT NULL AUTO_INCREMENT COMMENT '操作记录ID',
  `document_type` varchar(32) NOT NULL COMMENT '单据类型',
  `document_id` bigint NOT NULL COMMENT '单据ID',
  `document_no` varchar(50) NOT NULL COMMENT '单据编号',
  `action` varchar(32) NOT NULL COMMENT '动作',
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
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='单据操作记录' ROW_FORMAT=DYNAMIC;

-- 仓库级库存真相：仓库+物料唯一
CREATE TABLE IF NOT EXISTS `warehouse_inventory` (
  `warehouse_inventory_id` bigint NOT NULL AUTO_INCREMENT COMMENT '仓库级库存ID',
  `warehouse_id` bigint NOT NULL COMMENT '仓库ID',
  `goods_id` bigint NOT NULL COMMENT '物料ID',
  `qty` int NOT NULL DEFAULT 0 COMMENT '仓库级在库量',
  `frozen_qty` int NOT NULL DEFAULT 0 COMMENT '仓库级冻结量',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`warehouse_inventory_id`) USING BTREE,
  UNIQUE KEY `uk_wh_goods` (`warehouse_id`, `goods_id`) USING BTREE,
  CONSTRAINT `chk_wh_inv_qty_nonneg` CHECK (`qty` >= 0),
  CONSTRAINT `chk_wh_inv_frozen_nonneg` CHECK (`frozen_qty` >= 0),
  CONSTRAINT `chk_wh_inv_frozen_le_qty` CHECK (`frozen_qty` <= `qty`)
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='仓库级库存真相' ROW_FORMAT=DYNAMIC;

-- 由库位库存回填仓库级库存（只补缺失行，不覆盖已有真相）
INSERT INTO `warehouse_inventory` (`warehouse_id`, `goods_id`, `qty`, `frozen_qty`)
SELECT i.warehouse_id, i.goods_id, SUM(i.qty), SUM(i.frozen_qty)
FROM `inventory` i
LEFT JOIN `warehouse_inventory` w ON w.warehouse_id = i.warehouse_id AND w.goods_id = i.goods_id
WHERE w.warehouse_inventory_id IS NULL
GROUP BY i.warehouse_id, i.goods_id;

-- 物料别名
CREATE TABLE IF NOT EXISTS `material_alias` (
  `alias_id` bigint NOT NULL AUTO_INCREMENT COMMENT '别名ID',
  `goods_id` bigint NOT NULL COMMENT '物料ID',
  `alias_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '原始别名',
  `normalized_name` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '归一化别名',
  `source` varchar(32) NOT NULL DEFAULT 'manual' COMMENT '来源',
  `create_by` varchar(64) NULL DEFAULT NULL COMMENT '维护人',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`alias_id`) USING BTREE,
  UNIQUE KEY `uk_material_alias_norm` (`goods_id`, `normalized_name`) USING BTREE,
  KEY `idx_alias_norm` (`normalized_name`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='物料别名与规格归一' ROW_FORMAT=DYNAMIC;

INSERT INTO `material_alias` (`goods_id`, `alias_name`, `normalized_name`, `source`, `create_by`)
SELECT 1, 'PD快充头', 'pd快充头', 'manual', 'admin'
WHERE NOT EXISTS (SELECT 1 FROM `material_alias` WHERE goods_id = 1 AND normalized_name = 'pd快充头');
INSERT INTO `material_alias` (`goods_id`, `alias_name`, `normalized_name`, `source`, `create_by`)
SELECT 2, 'Type-C数据线', 'typec数据线', 'manual', 'admin'
WHERE NOT EXISTS (SELECT 1 FROM `material_alias` WHERE goods_id = 2 AND normalized_name = 'typec数据线');

-- AI 工具审计
CREATE TABLE IF NOT EXISTS `ai_tool_audit` (
  `audit_id` bigint NOT NULL AUTO_INCREMENT COMMENT 'AI工具审计ID',
  `user_id` bigint NULL DEFAULT NULL COMMENT '实际调用用户ID',
  `username` varchar(64) NULL DEFAULT NULL COMMENT '实际调用用户名',
  `session_id` varchar(64) NULL DEFAULT NULL COMMENT 'Agent会话ID',
  `tool_name` varchar(64) NOT NULL COMMENT '工具名',
  `capability` varchar(64) NOT NULL COMMENT '能力键',
  `risk_level` varchar(16) NOT NULL COMMENT '风险级别',
  `allowed` tinyint NOT NULL COMMENT '是否放行',
  `reason` varchar(255) NULL DEFAULT NULL COMMENT '判定原因',
  `request_id` varchar(64) NULL DEFAULT NULL COMMENT '关联幂等请求ID',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '调用时间',
  PRIMARY KEY (`audit_id`) USING BTREE,
  KEY `idx_ai_audit_user_time` (`user_id`, `created_at`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='AI工具调用审计' ROW_FORMAT=DYNAMIC;

-- 低置信度人工确认令牌
CREATE TABLE IF NOT EXISTS `ai_confirmation` (
  `confirm_id` bigint NOT NULL AUTO_INCREMENT COMMENT '确认记录ID',
  `confirm_token` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '确认令牌',
  `user_id` bigint NOT NULL COMMENT '令牌所属用户ID',
  `session_id` varchar(64) NULL DEFAULT NULL COMMENT 'Agent会话ID',
  `capability` varchar(64) NOT NULL COMMENT '能力键',
  `payload_hash` varchar(64) NOT NULL COMMENT '待确认载荷哈希',
  `confidence` decimal(5,4) NOT NULL DEFAULT 0 COMMENT '识别置信度',
  `status` tinyint NOT NULL DEFAULT 0 COMMENT '0待确认 1已使用 2已作废',
  `expires_at` datetime NOT NULL COMMENT '过期时间',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`confirm_id`) USING BTREE,
  UNIQUE KEY `uk_ai_confirm_token` (`confirm_token`) USING BTREE
) ENGINE=InnoDB CHARACTER SET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='AI确认令牌' ROW_FORMAT=DYNAMIC;

DROP PROCEDURE IF EXISTS `wms_add_column_if_missing`;
DROP PROCEDURE IF EXISTS `wms_add_index_if_missing`;
DROP PROCEDURE IF EXISTS `wms_add_constraint_if_missing`;
