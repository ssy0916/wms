-- ============================================================
-- 迁移 001：认证用户表 + 库存约束
-- 目标库：wms（与 fast.sql 同库）
-- 说明：初始密码 admin/admin123、user/user123，均为 bcrypt 哈希；
--       请在部署后立即修改种子密码。
-- ============================================================

CREATE TABLE IF NOT EXISTS `sys_user` (
  `user_id` bigint NOT NULL AUTO_INCREMENT COMMENT '用户ID',
  `username` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '用户名',
  `password_hash` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL COMMENT '密码哈希(bcrypt)',
  `role` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL DEFAULT 'user' COMMENT '角色(admin管理员 user普通用户)',
  `status` tinyint NOT NULL DEFAULT 1 COMMENT '状态(0停用 1启用)',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uk_sys_user_name` (`username`),
  KEY `idx_sys_user_role` (`role`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='系统用户';

INSERT INTO `sys_user` (`user_id`, `username`, `password_hash`, `role`, `status`) VALUES
(1, 'admin', '$2b$12$.k34Kqs9nsuILLm.8QgceO/g1DkJU8eNeRB/G5MLKlx26elKNUpFK', 'admin', 1),
(2, 'user',  '$2b$12$ivSMfMF5Jqe.MSBi.2QYQO7hUy7MKunwaVfQOnvrSjDL5AN/XB3uW', 'user', 1)
ON DUPLICATE KEY UPDATE `role` = VALUES(`role`), `status` = VALUES(`status`);

-- 库存非负与冻结上限约束（MySQL 8.0.16+ 生效；应用层亦有原子条件更新兜底）
-- 必须用表级 CHECK：MySQL 不支持列级 CHECK 引用其它列
ALTER TABLE `inventory`
  ADD CONSTRAINT `chk_inv_qty_nonneg` CHECK (`qty` >= 0),
  ADD CONSTRAINT `chk_inv_frozen_nonneg` CHECK (`frozen_qty` >= 0),
  ADD CONSTRAINT `chk_inv_frozen_le_qty` CHECK (`frozen_qty` <= `qty`);

-- 单据/流水数量非负
ALTER TABLE `inventory_log`
  ADD CONSTRAINT `chk_log_before_nonneg` CHECK (`before_qty` >= 0),
  ADD CONSTRAINT `chk_log_after_nonneg` CHECK (`after_qty` >= 0);
