# WMS 仓储管理系统（含多 Agent 智能助手）

基于 **Vue 3 + FastAPI + MySQL + LangChain** 的仓储管理系统，内置一个由「调度主管 + 4 位领域专家」组成的多 Agent 智能助手，支持 SSE 流式对话、步骤级时间线展示和代建单据草稿。

## 功能概览

- **基础资料**：供应商、客户、商品分类、商品
- **仓库建模**：仓库 → 库区 → 库位 三级结构
- **库存业务**：入库单、出库单、移库、调整、盘点、冻结、实时库存与库存流水
- **数据统计**：出入库趋势、仓库库存分布、单据状态、库存结构
- **认证与权限**：用户表 + bcrypt 密码哈希 + JWT 登录/过期校验；管理员读写、普通用户只读（401 未登录 / 403 无权限）
- **AI 智能助手（多 Agent）**：
  - 调度主管 `main_agent`：理解意图、分派任务、汇总结果
  - 库存查询专家 `inventory_agent`：商品搜索 / 实时库存 / 库存流水 / 仓库结构
  - 单据管理专家 `order_agent`：查各类单据、代建入库/出库单**草稿**（仅草稿，需人工审核）
  - 预警分析专家 `analysis_agent`：低库存预警、补货建议
  - 统计分析专家 `stats_agent`：趋势与分布统计
  - 前端时间线实时展示每一步（分派 → 专家接手 → 工具调用 → 回交 → 汇总）

## 技术栈

| 端 | 技术 |
| --- | --- |
| 前端 | Vue 3、Vite、Pinia、Vue Router、Tailwind CSS 4、ECharts、wangeditor |
| 后端 | FastAPI、SQLAlchemy 2.x、PyMySQL、bcrypt、PyJWT、pydantic-settings |
| AI | LangChain 1.x（`create_agent`）、langchain-openai（OpenAI 兼容协议，默认接 DeepSeek） |
| 数据库 | MySQL 8.x（utf8mb4） |

## 目录结构

```
wms/
├── fast.sql              # MySQL 建库建表 + 演示数据脚本
├── fastapi/              # 后端
│   ├── main.py           # 应用入口（启动校验、中间件、异常处理、路由注册）
│   ├── .env              # 唯一配置入口（不入库，见 .env.example）
│   ├── core/             # 配置 / 数据库 / 依赖注入 / 异常 / 统一响应 / 安全与库存原子操作
│   ├── models/           # ORM 模型（wms 业务表 + chat 会话表 + sys_user 用户表）
│   ├── routers/          # REST 路由（/auth/* 认证 + /wms/* 业务 + /agent/* 智能助手）
│   ├── schemas/          # 请求体 / 登录身份视图对象
│   ├── migrations/       # SQL 迁移脚本（用户表、库存约束）
│   ├── tests/            # pytest 测试（独立 wms_test 库）
│   └── agent/            # 多 Agent：llm 单例 / 专家组装 / 注册表 / tools 数据工具
└── vue/                  # 前端
    └── src/
        ├── api/          # 接口封装（wms 业务 + agent 助手）
        ├── views/        # 页面
        └── utils/        # request 封装 / auth 令牌存取
```

## 快速开始

### 1. 准备数据库

```sql
CREATE DATABASE wms DEFAULT CHARSET utf8mb4;
```

然后把 `fast.sql` 导入 `wms` 库（注意脚本头部的源库名是 `fast`，导入时请选择 `wms` 库）：

```bash
mysql -u root -p wms < fast.sql
```

### 2. 配置后端

```bash
cd fastapi
cp .env.example .env   # 然后编辑 .env 填入实际值
```

`.env` 关键配置项：

| 配置 | 说明 |
| --- | --- |
| `DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME` | MySQL 连接信息 |
| `TOKEN_SECRET` / `TOKEN_EXPIRE_MINUTES` | JWT 签名密钥（随机长串）与有效期（分钟） |
| `CORS_ALLOW_ORIGINS` | 跨域白名单，逗号分隔；生产收紧为实际域名 |
| `AGENT_CHAT_TIMEOUT_SECONDS` / `AGENT_MAX_STEPS` | Agent 单轮总超时（默认 120 秒）/ 最大步骤数（默认 80） |
| `LLM_API_KEY/LLM_API_BASE/LLM_NAME` | 大模型接入（默认 DeepSeek：`https://api.deepseek.com` + `deepseek-chat`） |

### 2.1 认证与初始账号

`fast.sql` 已包含 `sys_user` 表及两个种子用户（密码均为 **bcrypt 哈希**，部署后请立即改密）：

| 用户名 | 密码 | 角色 | 权限 |
| --- | --- | --- | --- |
| `admin` | `admin123` | admin | 全部读写、审核、执行、删除 |
| `user` | `user123` | user | 全部查询接口只读，写操作返回 403 |

已有数据库可执行增量迁移（幂等的用户表创建 + 库存 CHECK 约束）：

```bash
mysql -u root -p wms < fastapi/migrations/001_auth_and_constraints.sql
mysql -u root -p wms < fastapi/migrations/002_idempotency_version_inventory_ai.sql
```

> 迁移脚本沿用 `fast.sql` 中已生成的 bcrypt 哈希，不会重置用户密码。

接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/auth/login` | body `{username, password}`，返回 `{token, user}`，token 为带 `exp` 的 JWT |
| GET | `/auth/me` | 需 Bearer Token，返回当前用户（角色以数据库实时值为准） |

`/wms/*` 全部要求 Bearer Token：未登录/令牌无效/过期/账号停用 → HTTP **401**；普通用户写操作 → HTTP **403**。前端不再使用 localStorage 模拟账号，登录页调用 `/auth/login`，令牌由 `utils/auth.js` 统一维护。

### 3. 启动后端

```bash
cd fastapi
python -m venv .venv && .venv/Scripts/activate   # Windows
pip install -r requirements.txt
python main.py        # 或 uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

启动时会先校验数据库连接，失败会直接退出并打印原因。接口文档：<http://localhost:8000/docs>

### 4. 启动前端

```bash
cd vue
npm install
npm run dev           # 默认 90 端口
```

Vite 代理：`/wms/*` 与 `/agent/*` → `http://localhost:8000`。

## 多 Agent 架构说明

```
用户提问
   │
   ▼
main_agent（调度主管，每轮请求动态构建）
   │  按职责边界分派（专家被包装成主管的工具，上下文隔离）
   ├──► inventory_agent ──► search_goods / query_inventory / query_inventory_log / query_warehouse_structure
   ├──► order_agent ──────► query_stock_in / query_stock_out / query_other_orders / get_order_detail
   │                        create_stock_in_draft / create_stock_out_draft（仅有的两个写操作，只建草稿）
   ├──► analysis_agent ───► query_low_stock / generate_replenishment_advice
   └──► stats_agent ──────► stats_in_out_trend / stats_warehouse_stock / stats_order_status / stats_inventory_structure
   │
   ▼
主管汇总 → SSE 流式返回（step 步骤帧 / token 文本帧 / done 汇总帧）
```

- 专家内部每步（接手、工具调用开始/完成、回交）通过 `asyncio.Queue` 实时冒泡为 SSE 事件，前端渲染成时间线。
- 聊天记录（含步骤时间线 JSON）落库 `chat_session` / `chat_message` 两张表，支持多轮记忆与历史回放。
- Agent 团队的接口定义在 `routers/agent.py`（前缀 `/agent`），需 `Authorization: Bearer <JWT>`。

### 主要接口（/agent 前缀）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/agent/` | 服务探活 |
| GET | `/agent/agents` | Agent 团队清单 |
| POST | `/agent/chat` | SSE 流式聊天（body: `{sessionId, message}`） |
| GET | `/agent/sessions` | 当前用户会话列表 |
| GET | `/agent/messages?sessionId=` | 会话内全部消息（含步骤时间线） |
| DELETE | `/agent/session/{id}` | 删除会话及消息 |

## 可靠性设计

- **request_id 幂等**：写接口支持 `X-Request-ID` / body `requestId`，数据库唯一约束 + 事务保证重试不重复建单，已处理请求返回首次结果；`version` 乐观锁冲突返回 409 且不覆盖。
- **仓库级库存真相**：`warehouse_inventory(warehouse_id, goods_id)` 唯一；入/出/移/调整/盘点统一走 `core/stock_service.py`；台账支持期初 + 入库 - 出库 + 其他变动 = 期末。
- **AI 权限矩阵**：Agent 仅低风险查询与 `status=0` 草稿；草稿工具需人工确认令牌；调用按真实用户身份审计，高风险动作不注册为工具。
- **识单入口**：`/agent/document/recognize` 只返回物料候选与置信度，`/agent/document/confirm` 人工确认后幂等生成草稿。
- 入库/出库/调整/移库/盘点底层统一走 `core/stock.py::change_inventory`：
  - 扣减用 `UPDATE ... WHERE qty - frozen_qty + delta >= 0` 条件更新 + `rowcount` 校验，冻结库存不可出库，并发下不会超卖；
  - 增加用 `INSERT ... ON DUPLICATE KEY UPDATE` 原子累加，避免并发首次入库唯一键冲突；
  - 单据执行用 `SELECT ... FOR UPDATE` 锁单 + `UPDATE ... WHERE status=2` 条件流转校验行数，重复提交只生效一次；
  - 任一条明细失败抛异常让 `engine.begin()` **整体回滚**，库存与流水在同一事务内一致；
  - 数据库层补充 `qty >= 0`、`frozen_qty >= 0`、`frozen_qty <= qty` 与唯一索引约束。
- Agent 写操作仅创建**草稿单**（status=0），不直接改动库存；带总超时、最大步数、参数边界钳制，SSE 断开会取消后台任务并清理会话连接；聊天会话按 `user_id` 隔离，越权返回业务异常。

## 测试

测试使用独立的 `wms_test` 库（由 `tests/conftest.py` 从 `fast.sql` 自动重建），不会改动开发库 `wms`：

```bash
cd fastapi
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests -q   # 23 个用例
PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests -q --cov=. --cov-report=term-missing --cov-fail-under=35
ruff check fastapi
```

启用本地 hooks：`bash .githooks/install-hooks.sh`。固定 SHA 验收：`python scripts/check_ci_green.py --target-sha <完整40位SHA> --json`。
详细差距分析、接口变更与验收标准见 `docs/WMS_ENHANCEMENT_REPORT.md`。

## 安全说明

- **`.env` 已被 `.gitignore` 忽略**，真实密码/密钥只存在于本地；仓库中只提交 `.env.example` 模板。
- 如果 `.env` 曾经进入过 Git 历史或被分享过，请**立即轮换数据库密码和 API 密钥**（改 `.gitignore` 无法清除历史）。
- 初始账号密码为演示值，生产部署前务必改密或停用种子账号；`TOKEN_SECRET` 变更后所有旧令牌立即失效。
- 登出由前端清除令牌；服务端 JWT 到期自动失效，账号停用会令未过期令牌立即失效。

## 已知待办

- 数据库迁移目前使用 `fastapi/migrations/*.sql` 增量脚本，尚未引入 Alembic 版本管理。
- 生产部署建议：`DOCS_ENABLED=false`、CORS 白名单收紧为实际域名、拆分前后端静态托管。
