# WMS 增强改造报告

参考仓库：`https://github.com/SIX2090/wms`（审查时 main 最新提交 `f94fcc57121c4e0b6d04d77f67c5c111a7050655`）
目标仓库：`D:/wms`（FastAPI + Vue3 + MySQL + LangChain 多 Agent）

---

## 1. 差距分析

| 主题 | 参考仓库要求 | 改造前现状 | 差距等级 | 本轮落地 |
|---|---|---|---|---|
| request_id 幂等 | 重试返回首次结果；DB 唯一约束；防重复建单 | 只有已审核单据重复执行的条件状态校验；新建单据无 request_id，重试会重复建单 | P0 | 已落地 |
| version 乐观锁 | 旧页面保存提示“单据已被其他操作更新”，不覆盖 | 仅 `status` 条件流转与 `FOR UPDATE`，无版本号 | P0 | 已落地 |
| 操作记录 | 状态机约束与操作留痕 | 无统一操作记录表 | P1 | 已落地 |
| 仓库级库存口径 | `warehouse_id + material_id` 唯一；查询/报表/汇总/导出同口径 | 只有库位+批次唯一键 `uk_inv`；统计无仓库筛选；存在跨仓汇总风险 | P0 | 已落地 |
| 统一库存服务 | 入/出/移统一服务；流水 append-only；期初+入库-出库=期末 | `change_inventory` 已原子但路由直接调用，且无仓库级真相表/台账 | P1 | 已落地 |
| AI 权限矩阵 | Agent 只查询和建草稿；禁止确认/删除/改库存；工具级校验、身份隔离、审计 | 有草稿约束与会话隔离，但无能力矩阵、无工具审计、无人工确认令牌 | P0 | 已落地 |
| 图片识别 | 物料名称归一化、规格/别名、相似消歧、确认后建草稿 | 无识单入口 | P1 | 已落地（OCR 文本/文件名入口，图片仅留哈希） |
| 工程化 | Git Hooks、GitHub Actions、Ruff、pytest-cov、固定 SHA 验收 | 无 Hooks/Actions/Ruff/cov/SHA 验收 | P1 | 已落地 |
| 测试 | API/DB 约束/AI 越权、隔离、超时、失败污染 | 11 个测试，覆盖认证与库存事务 | P1 | 已落地，共 23 个测试 |

### 重要边界

- 参考仓库是 Flask 单体 + SQLite/Windows 部署体系；本仓库是 FastAPI + MySQL。本轮按现有架构实现等价约束，不移植 Flask 代码。
- 识单入口接受 OCR 文本或文件名；当前仓库未引入 OCR 引擎，图片以 base64 传入时只计算 SHA256，不留存原图。接入真实 OCR 时只需填充 `ocrText`。
- 未执行生产数据库迁移或部署；所有验证在独立 `wms_test` 库进行。

---

## 2. 实现顺序

1. **request_id 幂等（优先）**：DB 唯一约束 → 事务内占位 → 首次结果落库 → 并发重试复用结果。
2. **version 乐观锁**：单据增版本列 → 状态流转/编辑条件更新 → 冲突返回 409 且不覆盖。
3. **操作记录**：所有草稿创建/更新/状态流转/执行写入 append-only 日志。
4. **仓库级库存**：`warehouse_inventory(warehouse_id, goods_id)` 唯一 → 统一库存服务 → 台账与导出同源。
5. **AI 权限**：能力矩阵 → 工具包装层校验 → 用户身份上下文 → 审计 → 确认令牌。
6. **识单草稿**：归一化/别名/规格匹配 → 候选与置信度 → 人工确认 → 幂等建草稿。
7. **工程化与验收**：Ruff / pytest-cov / Hooks / Actions / 固定 SHA 脚本 / 文档。

---

## 3. 改造清单

### 数据库与迁移

- `fast.sql`
  - `stock_in` / `stock_out` 新增 `request_id`（唯一）与 `version`。
  - 新增 `idempotency_record`，`request_id` 全局唯一，保存首次响应与资源定位。
  - 新增 `document_operation_log`，记录动作、前后状态、版本、操作人、request_id。
  - 新增 `warehouse_inventory`，唯一键 `uk_wh_goods(warehouse_id, goods_id)`。
  - 新增 `material_alias`、`ai_tool_audit`、`ai_confirmation`。
  - `inventory_log` 新增 `idx_log_wh_goods_time`。
- `fastapi/migrations/002_idempotency_version_inventory_ai.sql`
  - 按 `information_schema` 判存后执行，可重复导入；不清空/不覆盖已有业务数据；回填仓库级库存缺失行。

### 后端新增/修改

| 文件 | 变更 |
|---|---|
| `core/idempotency.py` | 新增：`run_idempotent`、`validate_request_id`、`request_hash`、`pick_request_id`、`pick_version` |
| `core/audit.py` | 新增：单据操作记录写入 |
| `core/stock.py` | 新增：仓库级库存同步；库存变更同事务维护真相表 |
| `core/stock_service.py` | 新增：入库/出库/移库/期初/调整/盘点的统一服务 |
| `core/ai_confirm.py` | 新增：确认令牌签发、校验、一次性核销 |
| `routers/stock_in.py` / `stock_out.py` | 重写写链路：幂等、版本、状态机、操作记录；查询返回 `version/requestId` |
| `routers/inventory.py` | 写入改走统一服务；新增仓库库存查询、台账、CSV 导出 |
| `routers/stats.py` | 总览/趋势/仓库分布/分类分布统一支持 `warehouseId` |
| `routers/agent.py` | SSE 注入真实用户上下文、校验确认令牌、退出时清理上下文 |
| `routers/document.py` | 新增识单、确认、别名维护接口 |
| `agent/context.py` / `agent/permissions.py` | 新增身份上下文、能力矩阵、工具级校验、调用审计 |
| `agent/tools/__init__.py` | 所有 LangChain 工具经权限包装层导出 |
| `agent/material.py` / `material_rules.py` | 新增归一化、别名/规格匹配、相似消歧 |
| `agent/tools/inventory.py` | 修复原有 `search_goods` 返回未构造的既有缺陷 |
| `schemas/vo.py` | `ChatRequest` 增加 `confirmations` |
| `models/wms.py` | 新增 ORM 映射与单据版本/request_id 字段 |

### 工程化

- `.githooks/pre-commit`、`pre-push`、`install-hooks.sh`
- `.github/workflows/ci.yml`
- `ruff.toml`
- `fastapi/requirements-dev.txt`（ruff / pytest-cov）
- `scripts/check_ci_green.py`
- `docs/WMS_ENHANCEMENT_REPORT.md`

---

## 4. 关键约束

### 幂等与乐观锁

- `request_id`：8–64 位，字母/数字开头，允许 `. _ : -`。优先从 `X-Request-ID` 读取，兼容 body `requestId`。
- 同一 request_id：
  - 同用户同请求内容 → 返回首次结果，业务操作不重放；
  - 同用户不同内容 → HTTP 200 / `code=409`；
  - 不同用户 → `code=403`；
  - 处理中 → `code=409`；超过 2 分钟的悬挂记录允许重试。
- `version`：客户端从单据详情/列表读取；写操作传 body `version` 或 query `version`。
- 版本冲突：`code=409`，文案包含“已被其他操作更新”，**不覆盖**数据库现有内容。
- 草稿状态机保留：`0草稿 → 1待审核 → 2已审核 → 3已入库/已出库`，`1 → 0` 驳回，`0/1/2 → 4` 取消；只有 `status=0` 可编辑/删除。
- 执行失败抛异常触发整体回滚，不写半截流水、不推进状态。

### 库存口径

- 真相表：`warehouse_inventory(warehouse_id, goods_id)` 唯一；库位/批次表仍保留用于拣货与追溯。
- 统一服务：`receive_stock` / `issue_stock` / `transfer_stock` / `opening_balance` / `adjust_stock` / `check_stock_delta`。
- 台账恒等式：`期初 + 入库 - 出库 + 其他变动 = 期末`；`其他变动` 包含调整/移库/盘点/期初流水。
- 查询、报表、汇总、CSV 导出均接受 `warehouseId`，同源 SQL 计算。

### AI 权限矩阵

| 能力 | admin | user | 风险 | 说明 |
|---|---:|---:|---|---|
| 低风险查询（库存/单据/统计/预警/物料搜索） | 允许 | 允许 | read | 工具层校验 + 审计 |
| 创建 `status=0` 草稿 | 允许 | 禁止 | draft | 需工具层放行 + 人工确认令牌 |
| 图片识单候选 | 允许 | 禁止 | draft | 只返回候选，不建单改库存 |
| 提交/审核/执行/删除/作废/直接改库存/改角色 | 禁止 | 禁止 | high | 不注册为 AI 工具 |

- 身份从 JWT 解析后写入 `ContextVar`，随 SSE 任务继承，结束即 reset。
- 所有工具调用写 `ai_tool_audit`，含 `user_id/username/session_id/tool/capability/risk/allowed/reason/request_id`。
- 确认令牌：按用户隔离、15 分钟有效、一次性核销；识单草稿必须确认后创建。
- 高风险动作集合 `FORBIDDEN_AI_ACTIONS` 由测试断言不得出现在工具列表。

---

## 5. 接口变更点

### 兼容变更

- `GET /wms/stockIn/selectStockInList`、`GET /wms/stockOut/selectStockOutList`、详情：新增 `version`、`requestId`。
- `POST /wms/stockIn/insertStockIn`、`insertStockOut`：响应 `data` 从 `null` 变为 `{documentType, documentId, stockInId|stockOutId, stockInNo|stockOutNo, version}`；旧前端忽略即可。
- `PUT /wms/stockIn/*`、`/wms/stockOut/*`：可选 body `{version, requestId}`；未传仍按旧协议（仅状态机校验）。
- `GET /wms/stats/overview|trend|warehouseStock|categoryStock`：新增可选 `warehouseId`。
- `POST /agent/chat`：新增可选 `confirmations: string[]`。

### 新增接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/wms/inventory/selectWarehouseInventoryList?warehouseId=` | 仓库级库存真相 |
| GET | `/wms/inventory/warehouseLedger?warehouseId=&goodsId=&beginTime=&endTime=` | 期初/入库/出库/期末台账 |
| GET | `/wms/inventory/exportWarehouseLedger?...` | 同源 CSV 导出 |
| POST | `/agent/document/recognize` | 识单候选与确认令牌（不建单） |
| POST | `/agent/document/confirm` | 人工确认后幂等生成 `status=0` 草稿 |
| GET | `/agent/document/aliases` | 查询物料别名 |
| POST | `/agent/document/alias` | 新增物料别名 |

### 请求头

- `X-Request-ID: <8-64位>`：所有建单/状态流转写接口支持；同一次业务意图重试必须复用。

---

## 6. 验收标准

1. **幂等**：同 request_id 并发重试只建一张单；重试返回首次结果；不同 payload/不同用户被拒绝；失败请求不污染业务表。
2. **乐观锁**：携带旧 version 的写请求返回 `409`，库存、状态、明细、操作记录均不变。
3. **状态机**：已完成/已作废单据不能编辑、删除或重复执行；状态跳转仅按允许集合。
4. **库存**：仓库+物料唯一；所有库存写入同步仓库级真相；台账公式成立；仓库筛选在查询/报表/导出一致。
5. **AI**：user 角色调用草稿工具/识单接口被拒；审计记录包含真实身份；确认令牌不可跨用户/不可复用；未确认不建单；超时有明确 SSE error 帧。
6. **工程化**：`ruff check` 通过；`pytest --cov` 通过且覆盖率不低于 35%；Hooks 可安装；Actions 配置包含 MySQL 服务、迁移文件校验与覆盖率阈值。
7. **固定 SHA**：推送后执行 `python scripts/check_ci_green.py --target-sha <完整40位SHA> --json`，`WMS CI` 必须 success；无参数实时 main 不代替目标 SHA 验收。

---

## 7. 测试清单（23 项）

| 文件 | 覆盖 |
|---|---|
| `tests/test_wms.py`（11） | 登录/401/403、正常出入库、库存不足、冻结库存、重复执行、并发出库、异常回滚 |
| `tests/test_idempotency.py`（5） | 重试返回首次结果、payload 冲突、失败不污染、并发生成单、version 冲突不覆盖 |
| `tests/test_inventory_ledger.py`（3） | 仓库+物料唯一约束、期初+入-出=期末与流水追溯、统一服务移库/调整 |
| `tests/test_ai_permissions.py`（4） | 读放行/草稿越权拒绝与审计、高风险动作未注册、识单别名/隔离/确认、SSE 超时 |

执行命令：

```bash
cd fastapi
PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests -q
PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests -q --cov=. --cov-report=term-missing --cov-fail-under=35
ruff check fastapi
```

---

## 8. 提交与验收记录

- 本轮实现提交：`34e8a68c64a5cc46c25009199fafca575a02f5d1`（代码与测试）；最终验收 SHA 以 `git rev-parse HEAD` 为准。
- 参考仓库审查基线：`f94fcc57121c4e0b6d04d77f67c5c111a7050655`
- 生产部署状态：**未执行**。代码/测试通过不等于已推送或已部署。
