# WMS 多 Agent 源码阅读与面试讲解指南

> 用途：配合源码中的详细中文注释，准备 AI 应用开发、RAG/Agent、后端/Agent 平台和全栈方向面试。
> 本文以当前仓库代码为准，不复用旧简历中已经过时的 MySQL、工具数和测试数描述。

## 1. 一句话项目定位

这是一个把多 Agent 接入真实仓储业务系统的全栈应用：调度主管根据用户意图分派库存、单据、预警和统计专家，专家通过受权限保护的数据工具访问真实数据库，执行过程经 `asyncio.Queue` 汇聚后以 SSE 推送给 Vue 前端；AI 写操作仅创建草稿，正式审核与库存变更仍由人工业务流程完成。

不要把它只介绍成“WMS + 聊天框”，也不要夸大成“自研完整 Agent Harness、MCP 平台或自动识单系统”。

## 2. 当前源码事实

- 前端：Vue 3、原生 Fetch ReadableStream、MarkdownIt。
- 后端：FastAPI、SQLAlchemy 2.x、SSE、JWT。
- Agent：LangChain 1.x `create_agent`，Supervisor + 4 个领域专家。
- 模型：`ChatOpenAI` 通过 OpenAI 兼容协议默认连接 DeepSeek，`temperature=0`。
- 数据库：当前为 SQLite，WAL、`BEGIN IMMEDIATE`、只读连接、原子 Upsert。
- 工具总数：**16 个**，不是旧简历中的 18 个。
  - 库存工具 4 个；
  - 单据工具 6 个，其中 2 个只创建草稿；
  - 预警工具 2 个；
  - 统计工具 4 个。
- 测试：当前测试文件中有 **30 个测试函数**。
- 会话记忆：数据库读取 user/assistant 历史，不是 LangGraph checkpointer，不是 RAG 长期记忆。
- 识单：当前不内置 OCR，主要接收 OCR 文本，图片 Base64 仅用于计算哈希。

## 3. 完整调用链

```text
Vue 输入问题
  │
  ├─ fetch POST /agent/chat（Bearer JWT）
  │
  ▼
FastAPI LoginUserDep
  ├─ 校验 JWT
  ├─ 回查账号状态和实时角色
  └─ 校验 sessionId 是否属于当前 user_id
  │
  ├─ 保存 user 消息
  ├─ 读取会话历史
  ├─ 校验人工确认令牌并构造 AgentActor
  └─ 关闭请求级数据库 Session
  │
  ▼
stream_chat
  ├─ set_agent_context(actor)
  ├─ 创建本轮 asyncio.Queue
  ├─ build_main_agent(events)
  └─ 后台 Task 消费 main_agent.astream
  │
  ▼
main_agent
  ├─ 简单问题：直接回答
  └─ 业务问题：调用某个专家工具
       │
       ▼
     inventory/order/analysis/stats agent
       ├─ 只接收主管分派的 query
       ├─ 选择自己的业务工具
       │    └─ guard -> 权限矩阵 -> 审计 -> 原始业务函数
       └─ 返回最终领域摘要
  │
  ▼
Queue 汇聚主管外层事件与专家内部事件
  ├─ step：执行时间线
  ├─ token：主管最终答案增量
  ├─ done：耗时、参与专家、工具调用数
  └─ error：可读错误
  │
  ├─ Vue 实时渲染
  └─ 正常结束后保存 assistant 消息和 steps，供历史回放
```

## 4. 推荐阅读顺序

### 第一站：`fastapi/agent/agents.py`

重点看：

- 4 个专家的 system prompt 如何限制职责；
- `create_agent` 如何构建主管和专家；
- `make_subagent_tools` 为什么把专家包装成主管工具；
- 为什么子 Agent 每次只输入 query；
- `call_tag`、`tool_call_id` 如何避免步骤互相覆盖；
- 为什么专家结果返回主管，而不是直接作为用户 token；
- `_build_main_prompt` 如何从注册表生成主管上下文。

核心讲法：

> 这里采用 Supervisor 模式。主管没有业务数据工具，只拥有 4 个专家工具；每个专家只拥有自己的最小工具集合。这样既缩小模型的工具选择空间，也把领域提示词、权限和工具实现分开。代价是调用链更长、延迟和成本更高，所以简单问题由主管直接回答。

### 第二站：`fastapi/routers/agent.py`

重点看：

- `chat`：认证、会话归属、历史加载、确认状态、关闭请求 Session；
- `stream_chat`：Queue、后台 Task、绝对超时、最大步骤数；
- `dispatch_map`、`key_seq`、`steps_map` 三种映射分别解决什么问题；
- 为什么 `finally` 必须取消 Task 并 reset 身份；
- 为什么正常完成后才保存 assistant 和 steps；
- 为什么响应头要禁止 Nginx 缓冲。

核心讲法：

> Queue 在这里不是异步任务持久化队列，而是单轮请求内的异步事件总线。主管流和专家内部流有两个事件来源，路由层作为唯一消费者，把它们合并成统一 SSE 时序。

### 第三站：Context Engineering

联合阅读：

- `fastapi/agent/agents.py`
- `fastapi/agent/registry.py`
- `fastapi/routers/agent.py`
- `fastapi/agent/tools/order.py`

必须能讲清四层上下文：

1. **会话上下文**：主管接收数据库中的 user/assistant 历史；
2. **任务上下文**：专家只接收主管改写的 query，不继承完整历史；
3. **能力上下文**：主管只看到专家，专家只看到本领域工具；
4. **结果上下文**：主管获得专家摘要，不获得全部内部轨迹；工具结果限量返回。

主动说明当前不足：

> 当前主管历史仍然全量加载，没有 Token 预算、滚动摘要和按需检索。后续可以通过历史压缩、关键事实抽取、路由评测集和工具参数正确率评测继续改进。

### 第四站：工具治理与安全

联合阅读：

- `fastapi/agent/context.py`
- `fastapi/agent/permissions.py`
- `fastapi/agent/tools/__init__.py`
- `fastapi/core/ai_confirm.py`

重点问题：

- 为什么 user_id/role 不能让模型传；
- 为什么 ContextVar 比模块级 current_user 更适合 asyncio；
- guard 怎样在保留原工具 schema 的同时插入权限检查；
- 未登记权限的工具为什么默认拒绝；
- 为什么被拒绝的工具调用也要审计；
- 为什么“AI 只建草稿”仍然需要人工确认；
- `validate_confirm_tokens` 和 `consume_confirm_token` 的区别。

核心讲法：

> Prompt 是软约束，工具 guard 和数据库状态才是硬约束。身份来自服务端 JWT，不来自模型参数；审核、执行、删除和直接改库存不注册为 AI 工具，草稿与正式库存变更之间还有人工业务状态机。

### 第五站：16 个业务工具

阅读：

- `fastapi/agent/tools/inventory.py`
- `fastapi/agent/tools/order.py`
- `fastapi/agent/tools/warning.py`
- `fastapi/agent/tools/stats.py`

重点讲：

- `@tool` 的 docstring 和类型注解会变成模型可见 schema；
- 模型只生成业务参数，不直接生成 SQL；
- 零命中/多命中时要求消歧，不擅自选择；
- 参数边界和结果条数限制也是上下文治理；
- 查询使用只读 Session，写工具主从表同事务；
- 低库存和补货建议由确定性规则计算，LLM 负责调用与表达；
- 统计尽量在数据库聚合，避免把原始流水全部塞入 Prompt。

### 第六站：识单与人工确认

阅读：

- `fastapi/agent/material_rules.py`
- `fastapi/agent/material.py`
- `fastapi/routers/document.py`
- `fastapi/core/ai_confirm.py`
- `fastapi/core/idempotency.py`

重点讲：

- 归一化、别名、规格和启发式评分；
- 候选接近时为什么必须人工消歧；
- 置信度是启发式分数，不是校准概率；
- 确认令牌如何绑定用户、能力、载荷哈希和有效期；
- request_id 幂等和一次性令牌分别解决什么问题；
- 当前版本不内置 OCR，不要夸大为完整图片识别。

### 第七站：前端流式交互

阅读：

- `vue/src/api/agent/agent.js`
- `vue/src/views/agent/index.vue`

重点讲：

- 为什么聊天用 fetch，而不是默认 Axios 请求；
- 为什么一次 `reader.read()` 不等于一条 SSE；
- `TextDecoder(stream:true)` 和 buffer 如何解决中文跨块、拆包和粘包；
- Vue 如何按 seq 把 running 覆盖成 done；
- 为什么 token 只追加主管最终回答；
- AbortController 与后端 Task 清理的对应关系；
- 历史回放为什么不会重新调用模型和工具。

## 5. 与目标 JD 的对应关系

### “对 harness 工程有一定理解”

可以展示：

- Agent 运行图的构建与生命周期；
- 每轮请求状态与上下文隔离；
- 流式事件协议；
- 超时、步数限制和取消清理；
- 工具注册、权限、审计和人工确认；
- 会话与步骤持久化。

必须保留边界：

> 这是应用层轻量 Agent 编排与运行控制，不是 Claude Code、Codex、OpenCode 等完整 Coding Harness 的内部实现。

### “了解 context engineering 实现细节”

可以展示：

- 主管和专家分层上下文；
- 动态主管 Prompt；
- 工具描述、schema 和错误提示设计；
- 工具结果限量；
- 只把最终回答放入后续历史，不把执行步骤重复塞入上下文；
- 当前全量历史的局限和改进方案。

### “基于 skill/mcp 或自定义 skill 做工程化 Agent”

本项目可迁移的经验是工具模块化、能力描述、权限和运行治理，但当前工具是 LangChain StructuredTool，**不是 MCP，也不是 Skill**。

### “参与 AI Agent 开源项目开发、宣传推广”

可以将实现沉淀为：

- 技术文章：《如何让多 Agent 安全操作真实业务系统》；
- 架构图：Supervisor、专家、工具 guard、SSE；
- 演示视频：库存预警跨专家协同 + 时间线；
- 测试说明：并发、越权、超时、会话隔离和幂等。

## 6. 简历需要同步修正的地方

### 6.1 数据库技术栈

部分简历仍写 MySQL，但当前 `README.md` 和 `core/database.py` 是 SQLite。AI 应用开发版已经改成 SQLite，其余版本应同步，或者在面试中明确“项目经历过 MySQL 到 SQLite 的迁移，当前演示版本是 SQLite”。

### 6.2 并发实现

旧简历中的：

- `SELECT ... FOR UPDATE`；
- MySQL 原子 Upsert；

不是当前 SQLite 版本的实现。当前应讲：

- `BEGIN IMMEDIATE` 串行化写事务；
- 条件 UPDATE + rowcount；
- SQLite `INSERT ... ON CONFLICT DO UPDATE`；
- WAL、busy_timeout、独立只读连接；
- 状态和 version 条件流转。

### 6.3 工具数量

当前是 **16 个业务工具**，不是 18 个。可以准确说成“4 位领域专家、16 个受权限保护的数据工具”。

### 6.4 测试数量

当前测试文件中能数到 **30 个测试函数**，不再是旧版 11 个。最终对外写数量前，应以实际 CI 运行结果为准。

### 6.5 性能数字

“首帧 <50ms”“核心查询平均响应 <20ms”不能仅从源码推出。如果没有保留测试环境、样本量、并发量、统计口径和原始结果，建议删除；如果保留，面试时必须能解释如何测量。

### 6.6 项目规模数字

“110+ REST 接口、21 张业务表、19 个管理端视图”也应与当前版本重新核对，不要沿用迁移前统计。

### 6.7 功能边界

- 不要声称本项目已经实现 MCP、Skill 或 RAG；
- 不要声称多 Agent 一定比单 Agent 效果更好，当前没有路由效果对比评测；
- 不要声称识单已内置 OCR；
- 不要声称共享 LLM 单例就是共享记忆；
- 不要声称 SQLite 方案适合高并发分布式写入。

## 7. 高频追问与回答提纲

### 为什么不用单 Agent？

领域 Prompt 和工具集合隔离，主管只处理分派与汇总，便于扩展和限制误调用；代价是延迟、Token 和调用链复杂度。工具很少或任务单一时，单 Agent 往往更经济。

### 如何减少幻觉？

业务问题要求工具查询真实数据，模型不能直接写 SQL；工具参数有边界，名称歧义要消歧，结果限量并保留业务口径，主管不得补充专家未返回的数据。但 Prompt 不能提供绝对保证，还需要任务成功率、路由准确率和参数正确率评测。

### 多 Agent 的上下文隔离会不会丢信息？

会有这种风险，所以主管分派时必须把商品、仓库、数量和时间等必要槽位写进 query。隔离不是越少越好，而是提供专家完成任务所需的最小充分上下文。

### Queue 会不会造成不同用户串事件？

Queue 每轮请求创建，主管也每轮构建并通过闭包绑定该 Queue；不是模块级共享 Queue。当前 Queue 是进程内通道，无持久化和跨进程能力，且没有容量上限，生产化需要考虑背压。

### 为什么 SSE 而不是 WebSocket？

当前主要是服务端持续推送步骤和文本，SSE 基于 HTTP、接入简单、代理支持直接。若未来需要复杂双向实时控制、频繁客户端上行事件或协作协议，再考虑 WebSocket。

### 如何防止重复建单和库存超卖？

request_id 幂等解决同一请求重试；条件库存 UPDATE + rowcount 防止可用量不足仍扣减；唯一键和原子 Upsert 处理首次入库；事务保证库存、汇总和流水一致；version/status 条件流转避免重复执行和旧状态覆盖。

### 这个项目下一步最值得做什么？

优先不是继续增加 Agent 数量，而是：

1. 建立路由、参数和任务成功率评测集；
2. 增加历史 Token 预算和滚动摘要；
3. 补齐草稿创建的人工确认前端闭环；
4. 增加限流、Queue 背压和结构化追踪；
5. 如确有需求，再把稳定工具封装为 MCP，并比较接入前后的收益。

## 8. 推荐演示顺序

1. 问“哪些商品库存不足，需要补货？”展示预警专家与工具时间线；
2. 问“各仓库库存分布如何？”展示统计专家；
3. 尝试跨专家问题，展示主管分派与汇总；
4. 打开历史会话，展示消息与 steps 回放；
5. 展示普通用户调用写工具被拒绝的测试，而不是依赖现场模型一定触发写操作；
6. 展示超时、会话隔离和并发测试代码；
7. 最后讲当前限制与下一步，不把演示项目包装成已生产验证的平台。

> 草稿写工具要求 confirmations，但当前 `vue/src/api/agent/agent.js` 的聊天请求体只发送 sessionId 和 message。现场演示聊天建草稿前必须先跑通并补齐确认链路，避免把权限拒绝误当成模型故障。
