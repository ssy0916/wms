# WMS 仓储管理系统（含多 Agent 智能助手）

基于 **Vue 3 + FastAPI + MySQL + LangChain** 的仓储管理系统，内置一个由「调度主管 + 4 位领域专家」组成的多 Agent 智能助手，支持 SSE 流式对话、步骤级时间线展示和代建单据草稿。

## 功能概览

- **基础资料**：供应商、客户、商品分类、商品
- **仓库建模**：仓库 → 库区 → 库位 三级结构
- **库存业务**：入库单、出库单、移库、调整、盘点、冻结、实时库存与库存流水
- **数据统计**：出入库趋势、仓库库存分布、单据状态、库存结构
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
| 后端 | FastAPI、SQLAlchemy 2.x、PyMySQL、PyJWT、pydantic-settings |
| AI | LangChain 1.x（`create_agent`）、langchain-openai（OpenAI 兼容协议，默认接 DeepSeek） |
| 数据库 | MySQL 8.x（utf8mb4） |

## 目录结构

```
wms/
├── fast.sql              # MySQL 建库建表 + 演示数据脚本
├── fastapi/              # 后端
│   ├── main.py           # 应用入口（启动校验、中间件、异常处理、路由注册）
│   ├── .env              # 唯一配置入口（不入库，见 .env.example）
│   ├── core/             # 配置 / 数据库 / 依赖注入 / 异常 / 统一响应
│   ├── models/           # ORM 模型（wms 业务表 + chat 会话表）
│   ├── routers/          # REST 路由（/wms/* 业务接口 + /agent/* 智能助手）
│   ├── schemas/          # 请求体 / 登录身份视图对象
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
| `TOKEN_SECRET` | JWT 签名密钥，请用随机长字符串 |
| `LLM_API_KEY/LLM_API_BASE/LLM_NAME` | 大模型接入（默认 DeepSeek：`https://api.deepseek.com` + `deepseek-chat`） |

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

## 安全说明

- **`.env` 已被 `.gitignore` 忽略**，真实密码/密钥只存在于本地；仓库中只提交 `.env.example` 模板。
- 如果 `.env` 曾经进入过 Git 历史或被分享过，请**立即轮换数据库密码和 API 密钥**（改 `.gitignore` 无法清除历史）。
- Agent 的两个写操作只创建**草稿单**（status=0），不会直接改动库存，正式生效需人工在管理页面审核。

## 已知待办

- 登录/用户体系尚未实现：`/agent/*` 接口按 JWT 校验登录身份（`core/deps.py`），但后端暂无签发 token 的登录接口与用户表；前端目前是 localStorage 模拟登录。接入真实登录后即可打通。
- 生产部署建议：`DOCS_ENABLED=false`、CORS `allow_origin_regex` 收紧为具体域名、拆分前后端静态托管。
