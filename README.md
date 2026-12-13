# WMS 仓储管理系统（含多 Agent 智能助手）

基于 **Vue 3 + FastAPI + SQLite + LangChain** 的仓储管理系统，内置一个由「调度主管 + 4 位领域专家」组成的多 Agent 智能助手，支持 SSE 流式对话、步骤级时间线展示和代建单据草稿。

数据库使用 **SQLite 单文件库**（`fastapi/data/wms.db`）：无需安装 MySQL、无需启动数据库服务、无需配置账号/密码/IP/端口，首次启动自动建库建表并写入演示数据。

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
| 后端 | FastAPI、SQLAlchemy 2.x、bcrypt、PyJWT、pydantic-settings |
| AI | LangChain 1.x（`create_agent`）、langchain-openai（OpenAI 兼容协议，默认接 DeepSeek） |
| 数据库 | SQLite（Python 内置 sqlite3 驱动，WAL 模式 + BEGIN IMMEDIATE 写事务） |

## 目录结构

```
wms/
├── fastapi/              # 后端
│   ├── main.py           # 应用入口（启动初始化、中间件、异常处理、路由注册）
│   ├── .env              # 唯一配置入口（不入库，见 .env.example）
│   ├── core/             # 配置 / SQLite 连接 / 自动建库与演示数据(init_db) / 依赖注入 / 库存原子操作
│   ├── data/             # SQLite 数据库文件（wms.db 开发库 / wms_test.db 测试库，运行时生成）
│   ├── models/           # ORM 模型（wms 业务表 + chat 会话表 + sys_user 用户表 + menu 菜单表）
│   ├── routers/          # REST 路由（/auth/* 认证 + /wms/* 业务 + /agent/* 智能助手）
│   ├── schemas/          # 请求体 / 登录身份视图对象
│   ├── alembic/          # Alembic 结构迁移（基线全量建表 + 增量版本，启动自动 upgrade head）
│   ├── tests/            # pytest 测试（独立 data/wms_test.db，自动建库与清理）
│   ├── migrate_mysql.py  # 可选工具：MySQL 历史数据迁移到 SQLite
│   └── agent/            # 多 Agent：llm 单例 / 专家组装 / 注册表 / tools 数据工具
└── vue/                  # 前端
    └── src/
        ├── api/          # 接口封装（wms 业务 + agent 助手）
        ├── views/        # 页面
        └── utils/        # request 封装 / auth 令牌存取
```

## 快速开始

### 1. 准备数据库

**无需任何数据库安装与配置。** 后端首次启动时自动完成：

1. 创建 `fastapi/data/` 目录与 `data/wms.db` 数据库文件；
2. 通过 Alembic 迁移创建全部业务表、唯一索引与 CHECK 约束（已有老库自动增量升级，不改动数据）；
3. 空库时写入演示账号与基础数据（后续启动不会重复插入或覆盖用户数据）。

数据库文件默认位置为 `fastapi/data/wms.db`，可在 `.env` 中通过 `DB_PATH` 自定义（一般无需修改）。

### 2. 配置后端

```bash
cd fastapi
cp .env.example .env   # 然后编辑 .env 填入实际值
```

`.env` 关键配置项：

| 配置 | 说明 |
| --- | --- |
| `DB_PATH` | （可选）SQLite 数据库文件路径，默认 `./data/wms.db` |
| `TOKEN_SECRET` / `TOKEN_EXPIRE_MINUTES` | JWT 签名密钥（随机长串）与有效期（分钟） |
| `CORS_ALLOW_ORIGINS` | 跨域白名单，逗号分隔；生产收紧为实际域名 |
| `AGENT_CHAT_TIMEOUT_SECONDS` / `AGENT_MAX_STEPS` | Agent 单轮总超时（默认 120 秒）/ 最大步骤数（默认 80） |
| `LLM_API_KEY/LLM_API_BASE/LLM_NAME` | 大模型接入（默认 DeepSeek：`https://api.deepseek.com` + `deepseek-chat`） |

### 2.1 认证与初始账号

首次启动自动创建 `sys_user` 表及两个种子用户（密码均为 **bcrypt 哈希**，部署后请立即改密）：

| 用户名 | 密码 | 角色 | 权限 |
| --- | --- | --- | --- |
| `admin` | `admin123` | admin | 全部读写、审核、执行、删除 |
| `user` | `user123` | user | 全部查询接口只读，写操作返回 403 |

> 种子数据仅在空库（`sys_user` 无记录）时写入一次，重启不会重置密码或覆盖业务数据。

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

启动时会自动初始化 SQLite 数据库（建库建表 + 空库播种演示数据），失败会直接退出并打印原因。接口文档：<http://localhost:8000/docs>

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
  - 增加用 SQLite `INSERT ... ON CONFLICT DO UPDATE`（唯一键 `uk_inv`）原子累加，避免并发首次入库唯一键冲突；
  - 写事务以 **BEGIN IMMEDIATE** 开始（`core/database.py` 的 `begin` 事件钩子），写操作在 SQLite 内串行执行，替代原 MySQL `SELECT ... FOR UPDATE` 行锁；再配合 `UPDATE ... WHERE status=2 AND version=:v` 条件流转校验行数，重复提交只生效一次；
  - `busy_timeout=15000` + WAL 模式：写锁竞争时等待锁释放而非立即报错，读写不互斥；纯查询走独立**只读引擎/只读 Session**（延迟 BEGIN + `PRAGMA query_only=ON` 强制只读），读事务不占用写锁，误用于写入会被数据库直接拒绝；
  - 任一条明细失败抛异常让 `engine.begin()` **整体回滚**，库存与流水在同一事务内一致；
  - 数据库层保留 `qty >= 0`、`frozen_qty >= 0`、`frozen_qty <= qty` CHECK 约束与唯一索引（由 ORM 模型 `__table_args__` 声明，建库时自动创建）。
- Agent 写操作仅创建**草稿单**（status=0），不直接改动库存；带总超时、最大步数、参数边界钳制，SSE 断开会取消后台任务并清理会话连接；聊天会话按 `user_id` 隔离，越权返回业务异常。

## 测试

测试使用独立的 SQLite 测试库 `fastapi/data/wms_test.db`（`tests/conftest.py` 自动建库、播种并在会话结束清理），不依赖任何数据库服务，不会改动开发库 `data/wms.db`：

```bash
cd fastapi
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests -q   # 32 个用例（含 SQLite 并发/锁竞争/会话隔离/读写分离/Alembic 专项）
PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests -q --cov=. --cov-report=term-missing --cov-fail-under=35
ruff check fastapi
```

启用本地 hooks：`bash .githooks/install-hooks.sh`。固定 SHA 验收：`python scripts/check_ci_green.py --target-sha <完整40位SHA> --json`。
详细差距分析、接口变更与验收标准见 `docs/WMS_ENHANCEMENT_REPORT.md`。

## 数据库结构升级（Alembic）

启动时自动执行 `alembic upgrade head`：新库由基线 `0001` 全量建表，老库按版本增量升级（基线对已有表自动跳过，仅登记版本号），无需手工操作。

日常开发变更表结构：

```bash
cd fastapi
# 1. 修改 models/ 中的 ORM 模型后，生成增量迁移（SQLite 下自动用批量模式重建表）
alembic revision --autogenerate -m "变更说明"
# 2. 检查 alembic/versions/ 下生成的脚本并提交，下次启动自动应用
# 常用查看命令：
alembic current   # 当前库结构版本
alembic check     # 检查 ORM 模型与库结构是否有差异
```

## MySQL 历史数据迁移（可选）

如果迁移前已有 MySQL 业务数据，可用一次性工具导入（应用运行不依赖 MySQL 驱动）：

```bash
cd fastapi
pip install pymysql   # 仅迁移工具需要
python migrate_mysql.py --host 127.0.0.1 --port 3306 --user root --password 你的密码 --database wms
```

工具保留原表主键 ID，单事务导入并逐表校验行数；目标库已有数据时拒绝覆盖（确认重建可加 `--overwrite`）。

## 数据库备份

数据库就是单个文件 `fastapi/data/wms.db`，备份方式任选：

```bash
# 方式一：停止后端后直接复制文件（最简单）
cp fastapi/data/wms.db fastapi/data/wms.db.bak

# 方式二：在线备份（不停止服务，使用 SQLite 备份 API，自动处理 WAL）
python -c "import sqlite3; src=sqlite3.connect('fastapi/data/wms.db'); dst=sqlite3.connect('wms_backup.db'); src.backup(dst); dst.close(); src.close()"
```

恢复：停止后端，用备份文件替换 `fastapi/data/wms.db`（同时删除残留的 `wms.db-wal` / `wms.db-shm`），再重启即可。

## 安全说明

- **`.env` 已被 `.gitignore` 忽略**，真实密码/密钥只存在于本地；仓库中只提交 `.env.example` 模板。
- 如果 `.env` 曾经进入过 Git 历史或被分享过，请**立即轮换 API 密钥**（改 `.gitignore` 无法清除历史）。
- 初始账号密码为演示值，生产部署前务必改密或停用种子账号；`TOKEN_SECRET` 变更后所有旧令牌立即失效。
- 登出由前端清除令牌；服务端 JWT 到期自动失效，账号停用会令未过期令牌立即失效。

## 已知待办

- SQLite 为单写者模型：写事务串行执行（BEGIN IMMEDIATE + busy_timeout），适合中小规模部署；高并发写入场景建议迁移到客户端-服务器型数据库。
- 生产部署建议：`DOCS_ENABLED=false`、CORS 白名单收紧为实际域名、拆分前后端静态托管。
