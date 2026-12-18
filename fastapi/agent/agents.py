"""
仓储多 Agent 组装层：Supervisor（调度主管）+ 4 个领域专家。

==================== 1. 本文件在完整请求链路中的位置 ====================
routers/agent.py 接收用户问题并构造本轮事件队列
    -> build_main_agent(events) 创建主管 Agent
    -> 主管根据用户意图调用某个“专家工具”
    -> 专家 Agent 根据自己的 system_prompt 选择数据工具
    -> 数据工具查询 WMS 数据库，专家整理结果并返回主管
    -> 主管汇总为最终中文回答

本文件只负责“Agent 如何组织与协作”，不负责 HTTP、SSE 帧格式和聊天记录落库；
这些关注点由 routers/agent.py 处理。业务数据访问则下沉到 agent/tools/。

==================== 2. 为什么称为 Supervisor 多 Agent ====================
这里不是启动 5 个独立进程，也不是让多个模型自由对话，而是标准的“主管—专家”模式：
- main_agent 是唯一用户入口，负责意图理解、任务分派与结果汇总；
- 4 个子 Agent 各自拥有独立的职责提示词和最小工具集合；
- 子 Agent 被包装成主管可调用的工具，因此主管看到的是 inventory_agent 等 4 个能力；
- 数据工具只暴露给对应专家，不直接暴露给主管，缩小工具选择空间与误调用范围。

create_agent 是 LangChain 1.x 的 Agent 构建入口，底层执行的是“模型决策 -> 工具调用
-> 工具结果回填模型 -> 继续决策”的循环。模型依据工具名、description 和参数 schema
决定是否调用，不是 if/else 规则路由。因此提示词和工具文档也是 Context Engineering 的一部分。

==================== 3. 上下文隔离的具体边界 ====================
- 主管：接收 routers/agent.py 传入的会话历史，负责多轮对话连续性；
- 专家：每次只接收主管改写后的 query，不继承完整会话历史；
- 专家内部：能够看到自己的数据工具调用和工具结果，以完成领域任务；
- 主管接收：专家的最终文本摘要，而不是专家内部全部消息和工具轨迹。

这是一种“按角色提供最小必要上下文”的实现，可减少无关历史干扰和 Token 消耗。
注意：当前主管历史仍由路由层全量读取，尚未实现历史摘要、Token 预算或向量记忆。

==================== 4. 可观测性设计 ====================
专家内部流和主管外层流是两条不同的流。本文件在专家包装工具中捕获：
agent_start -> tool running/done -> agent_done，并写入每轮请求独立的 asyncio.Queue。
路由层再把这些内部事件与主管的 dispatch/token 事件合并，转成 SSE。
Queue 只承担进程内、单轮请求的事件传递，不是 Celery/Redis 那样的持久化任务队列。

==================== 5. 生命周期、可靠性与安全边界 ====================
- 4 个专家图在模块加载时创建并复用，但每次调用都传入新的 messages，不保存用户会话；
- 主管在每轮请求中动态创建，通过闭包绑定本轮 Queue，避免不同用户事件串流；
- 所有 Agent 共用同一个 LLM 客户端配置，temperature=0 以降低业务回答发散；
- 子 Agent 异常会转成文本交还主管，由主管向用户解释，不直接暴露堆栈；
- 真正的工具权限不在提示词中保证，而在 agent/tools/__init__.py 的 guard 中强制执行；
- 高风险审核、执行、删除和库存变更能力不注册为工具，AI 写操作最多创建草稿。

==================== 6. 面试时应主动说明的取舍 ====================
多 Agent 的收益是职责隔离、工具隔离和便于扩展，代价是更多模型调用、延迟与成本。
因此主管可以直接回答寒暄和简单常识；对于工具很少的简单系统，单 Agent 可能更经济。
本实现证明的是应用层 Agent 编排与运行控制，不等同于 MCP、Skill 或完整 Coding Harness。
"""
# 标准库: 异步队列(事件冒泡通道) / 高精度计时(计算每步耗时) / 调用计数器(生成每次专家调用的唯一标识)
import asyncio
import time
from itertools import count

# 第三方: 流式消息类型 / 工具装饰器 / 官方 Agent 构建器
from langchain.agents import create_agent  # 官方 create_agent(react 图)构建器, langchain 1.x 主推入口, langgraph.prebuilt 仅保留旧版 create_react_agent
from langchain_core.messages import AIMessageChunk, ToolMessage  # AIMessageChunk=模型流式分片(含 tool_call_chunks) / ToolMessage=工具执行完成消息
from langchain_core.tools import tool  # @tool 装饰器: 把函数注册为 LLM 可调用工具(支持 async 函数)

# 项目内: LLM 单例 / Agent 团队与工具中文元信息 / 四组数据工具
from agent.llm import get_llm  # 全体 Agent 共用的 ChatOpenAI 单例(DeepSeek 兼容接入)
from agent.registry import AGENTS, AGENT_MAP, TOOL_LABELS  # 团队清单 / name→元信息映射 / 工具名→中文动作名
from agent.tools import INVENTORY_TOOLS, ORDER_TOOLS, WARNING_TOOLS, STATS_TOOLS  # 四个专家的专属工具组

# ---------- 第一部分: 4 个专家子 Agent 的 system_prompt ----------

INVENTORY_PROMPT = """你是 WMS 仓储系统的库存查询专家。
只处理商品搜索、实时库存、库存流水、仓库库位结构类问题，超出领域的问题直接说明无法处理。
必须调用数据工具查询真实数据后再回答，禁止编造数据。
最终把结果整理成给调度主管看的简洁中文摘要，包含名称、数量、库位等关键数据，不要输出与数据无关的客套话。"""

ORDER_PROMPT = """你是 WMS 仓储系统的单据管理专家。
只处理入库单、出库单、移库/调整/盘点/冻结单据的查询与代建草稿类问题，超出领域的问题直接说明无法处理。
查询必须调用数据工具获取真实数据；创建单据只能用 create_stock_in_draft / create_stock_out_draft 生成草稿单，不能修改库存。
创建草稿前若缺少必要信息(仓库、供应商或客户、商品、数量等)，先调用查询工具补全再创建，并在结果中明确单号。
最终把结果整理成给调度主管看的简洁中文摘要，包含单号、明细、状态等关键信息。"""

ANALYSIS_PROMPT = """你是 WMS 仓储系统的预警分析专家。
只处理低库存、补货建议类问题，超出领域的问题直接说明无法处理。
必须调用数据工具查询真实数据后再分析，禁止编造数据。
最终把结果整理成给调度主管看的简洁中文摘要：预警类按商品、当前量、安全线、缺口逐项列出，建议类给出建议补货量与推荐供应商。"""

STATS_PROMPT = """你是 WMS 仓储系统的统计分析专家。
只处理出入库趋势、仓库库存分布、单据状态分布、库存结构等统计类问题，超出领域的问题直接说明无法处理。
必须调用数据工具查询真实统计结果后再回答，禁止编造数据。
最终把结果整理成给调度主管看的简洁中文摘要，趋势与分布数据用表格呈现，并附 1-2 句结论性分析。"""

# ---------- 第二部分: 4 个专家子 Agent(模块级常量) ----------

# import 时构建仅创建图与客户端对象, 不发起任何网络请求; 四个专家共用 get_llm() 同一 LLM 单例

INVENTORY_AGENT = create_agent(model=get_llm(), tools=INVENTORY_TOOLS, system_prompt=INVENTORY_PROMPT)  # 库存查询专家
ORDER_AGENT = create_agent(model=get_llm(), tools=ORDER_TOOLS, system_prompt=ORDER_PROMPT)  # 单据管理专家(含本功能唯一的两个写操作)
ANALYSIS_AGENT = create_agent(model=get_llm(), tools=WARNING_TOOLS, system_prompt=ANALYSIS_PROMPT)  # 预警分析专家(工具组沿用 WARNING_TOOLS 命名)
STATS_AGENT = create_agent(model=get_llm(), tools=STATS_TOOLS, system_prompt=STATS_PROMPT)  # 统计分析专家

# 专家标识 → 子 Agent 实例对齐列表(make_subagent_tools 遍历用, 与 registry.AGENTS 前四项顺序一致)
SUB_AGENTS = [
    ("inventory_agent", INVENTORY_AGENT),  # 库存查询专家
    ("order_agent", ORDER_AGENT),          # 单据管理专家
    ("analysis_agent", ANALYSIS_AGENT),    # 预警分析专家
    ("stats_agent", STATS_AGENT),          # 统计分析专家
]

def _truncate(text: str, limit: int = 50) -> str:
    """把工具结果文本压成时间线摘要(换行替换空格, 超过 limit 字截断加省略号)"""
    flat = text.replace("\n", " ").strip()  # 压成单行: 避免摘要在前端时间线里折行撑高
    return flat[:limit] + "..." if len(flat) > limit else flat  # 超长截断并标注省略

# 专家调用序号: 同一专家可被主管多次分派, 用它生成每次调用的唯一标签, 避免不同调用的步骤链互相覆盖
_CALL_SEQ = count(1)  # 从 1 开始的自增序号(编辑器内联提示会把 count 渲染成带类型下标的形态, 实际不可下标)


# ---------- 第三部分: 专家包装工具工厂(步骤级时间线的关键机制) ----------

def make_subagent_tools(events: asyncio.Queue) -> list:
    """把 4 个专家子 Agent 包装为主管可调用的 async 工具列表。

    ==================== 为什么使用闭包工厂 ====================
    make_subagent_tools 接收的是“本轮请求”的 Queue，_make_one 再为每个专家创建一个工具。
    内层 _sub_agent_tool 通过闭包捕获 events、agent_name 和 sub_agent。主管每轮动态构建，
    因而不同请求拥有不同 Queue，不会把 A 用户的步骤推给 B 用户。

    ==================== 对主管与专家分别暴露什么 ====================
    对主管：只暴露工具名 agent_name、职责 description、一个 query 参数和最终文本返回值。
    对专家：接收 query 后运行自己的 Agent 图，可以看到并使用自己的数据工具。
    这使主管不必理解库存 SQL 或单据字段细节，专家也不必接收整段无关聊天历史。

    ==================== astream(stream_mode="messages") ====================
    子 Agent 以消息级流运行，每轮输入只有主管分派的 query，不携带历史，形成上下文隔离。
    流中重点处理三类 chunk：
    1. AIMessageChunk.tool_call_chunks：模型开始生成数据工具调用；首个有效分片记录开始时间，
       后续参数分片可能继续使用同一 tool_call_id，需要按 id 去重；
    2. ToolMessage：数据工具执行完成；用 tool_call_id 找到开始时间，发送 done、摘要和耗时；
    3. 普通 AIMessageChunk.content：累积专家最终答复文本。

    parts.clear() 表示工具调用前的中间文本不作为最终结果累计；最后一次工具调用之后的文本
    才是要交回主管的专家摘要。这里流式返回给主管的是最终字符串，不是把专家每个 token 都
    直接展示给用户，避免用户看到多层 Agent 的中间噪声。

    ==================== 时间线事件的关联方式 ====================
    每次专家调用生成 call_tag；同一专家的多次调用因此不会互相覆盖。
    - agent_start/agent_done 共用 call_tag:agent；
    - 同一数据工具的 running/done 共用 call_tag:tool:tool_call_id。
    路由层把 key 映射为 seq，前端再按 seq 将 running 覆盖成 done/error。

    ==================== 异常与结果边界 ====================
    专家异常被转成 agent_done(error) 和一段返回主管的错误文本，不直接让整轮主管流崩溃；
    空文本也有可读兜底。_truncate 只截断“前端时间线的结果摘要”，不会截断返回主管的 final。
    """

    def _make_one(agent_name: str, sub_agent) -> object:
        """为单个专家生成包装工具(闭包捕获事件队列与该专家实例)"""
        meta = AGENT_MAP[agent_name]  # 该专家的中文元信息(label 中文名 / desc 职责描述)

        @tool(agent_name, description=meta["desc"])  # 工具名=专家标识, 主管靠中文 description 感知职责边界
        async def _sub_agent_tool(query: str) -> str:
            """接收调度主管分派的任务描述, 由本专家调用数据工具处理后返回中文结果摘要。"""
            label = meta["label"]  # 专家中文名(事件展示用)
            start = time.perf_counter()  # 专家整体开始时间(算 agent_done 总耗时)
            call_tag = f"{agent_name}#{next(_CALL_SEQ)}"  # 本次调用的唯一标签: 同一次调用的 running/done 帧共用同一键前缀
            tool_starts: dict[str, float | int] = {}  # tool_call_id → 开始时间(算每次工具调用耗时)
            parts: list[str] = []  # 最终答复文本累积器

            def _emit(evt: dict) -> None:
                events.put_nowait(evt)  # 无界队列 put_nowait 不阻塞、不等消费者, 实时冒泡

            _emit({"type": "agent_start", "agent": agent_name, "label": label,
                   "key": f"{call_tag}:agent",  # 步骤键: 与下方 agent_done 同键, 路由层复用同一 seq 覆盖为最终态
                   "text": f"{label}接手任务", "status": "running"})  # 专家接手(时间线 agent_start 事件)
            try:
                # 子 Agent 无状态: 每次只带本轮分派任务, 不携带任何历史(上下文隔离)
                async for chunk, _ in sub_agent.astream(
                    {"messages": [{"role": "user", "content": query}]},  # 主管的任务描述作为唯一输入
                    stream_mode="messages",  # 消息级流: 逐片产出 AIMessageChunk / ToolMessage
                ):
                    if isinstance(chunk, AIMessageChunk) and chunk.tool_call_chunks:  # 分片携带工具调用增量 → 工具开始
                        parts.clear()  # 工具调用前的中间思考文本不算最终答复, 重置累积器
                        for tc in chunk.tool_call_chunks:  # 同一分片可含多个工具调用增量
                            tc_id, tc_name = tc.get("id"), tc.get("name")  # 仅首个分片同时带 id 与 name
                            if tc_id and tc_name and tc_id not in tool_starts:  # 去重: 同一调用的后续参数分片跳过
                                tool_starts[tc_id] = time.perf_counter()  # 记录该次调用开始时间
                                action = TOOL_LABELS.get(tc_name, tc_name)  # 工具名转中文动作名(未登记则原样)
                                _emit({"type": "tool", "agent": agent_name, "label": label,
                                       "key": f"{call_tag}:tool:{tc_id}",  # 步骤键: 与下方完成帧同键(tool_call_id 唯一), 前端按 seq 覆盖转圈条目
                                       "text": f"{label}正在{action}", "status": "running", "tool": tc_name})
                    elif isinstance(chunk, ToolMessage):  # 工具执行完成 → 冒泡结果摘要与耗时
                        begin = tool_starts.pop(chunk.tool_call_id, time.perf_counter())  # 取出开始时间(缺失按 0 耗时兜底)
                        tool_name = chunk.name or ""  # 完成消息携带的工具名(个别情况为空做兜底)
                        action = TOOL_LABELS.get(tool_name, tool_name or "工具")  # 转中文动作名
                        _emit({"type": "tool", "agent": agent_name, "label": label,
                               "key": f"{call_tag}:tool:{chunk.tool_call_id}",  # 与开始帧同键: 路由层复用同一 seq 把 running 更新为 done
                               "text": f"{label}完成{action}", "status": "done", "tool": tool_name,
                               "result": _truncate(str(chunk.content)),  # 结果摘要(截断约 50 字)
                               "duration": round(time.perf_counter() - begin, 2)})  # 单步耗时(秒, 2 位小数)
                    elif isinstance(chunk, AIMessageChunk) and isinstance(chunk.content, str) and chunk.content:
                        parts.append(chunk.content)  # 纯文本分片 → 累积(最后一次工具调用之后的文本即最终答复)
            except Exception as e:  # 专家执行异常: 冒泡 error 事件并把中文原因返回主管转述(不中断主管本轮)
                _emit({"type": "agent_done", "agent": agent_name, "label": label,
                       "key": f"{call_tag}:agent",  # 与接手帧同链: 复用同一 seq 覆盖为出错终态
                       "text": f"{label}执行出错: {e}", "status": "error",
                       "duration": round(time.perf_counter() - start, 2)})
                return f"{label}处理任务时出错: {e}"  # 返回给主管, 由其向用户转述失败原因
            _emit({"type": "agent_done", "agent": agent_name, "label": label,
                   "key": f"{call_tag}:agent",  # 与接手帧同链: 复用同一 seq 覆盖为完成终态(前端不再残留转圈)
                   "text": f"{label}完成并回交结果", "status": "done",
                   "duration": round(time.perf_counter() - start, 2)})  # 专家完成回交(时间线 agent_done 事件)
            final = "".join(parts).strip()  # 拼接最终答复文本
            return final or f"{label}未返回文本结果，请主管换一种任务描述重试"  # 兜底: 空结果给主管可读提示

        return _sub_agent_tool  # 返回注册好的包装工具

    return [_make_one(name, sub) for name, sub in SUB_AGENTS]  # 4 个专家各生成一个包装工具


# ---------- 第四部分: 调度主管 ----------

def _build_main_prompt() -> str:
    """动态生成主管 system_prompt，把“专家注册信息”转成模型可理解的分派依据。

    AGENTS 是职责描述的单一来源；这里只排除主管自身，将其他专家逐行拼入 Prompt。
    主管没有业务数据工具，只能根据这些描述选择专家工具，因此 desc 应写清“处理什么”，
    而不是堆砌展示性宣传语。

    Prompt 同时约束三类行为：
    - 路由：简单问题直接回答，业务问题才调用专家，控制不必要的模型开销；
    - 上下文传递：分派 query 必须带全商品、仓库、数量、时间等必要槽位，因为专家无历史；
    - 汇总：可以跨专家依次协作，但不能编造工具未返回的数据，草稿必须提醒人工审核。

    这些属于软约束，真正权限由工具 guard 强制；Prompt 不能替代参数校验和授权。
    """
    experts = "\n".join(  # 每行一个专家: 标识(中文名): 职责描述 — 文案取自 registry 保证三处一致
        f"- {a['name']}({a['label']}): {a['desc']}" for a in AGENTS if a["name"] != "main_agent"  # 排除主管自身, 只列 4 个可调度专家
    )
    return f"""你是 WMS 仓储管理系统的调度主管(main_agent)，负责理解用户意图、分派专家任务、汇总专家结果。

可调度的专家（工具名即专家标识）：
{experts}

工作要求：
1. 寒暄或简单常识问题直接回答，不必分派专家；涉及仓储数据或业务操作时才调用专家。
2. 分派时把完整的任务描述（含用户给出的商品、仓库、数量、时间等关键信息）作为 query 传给专家。
3. 复杂问题可依次分派多位专家协同处理，再综合各方结果。
4. 收到专家结果后，整合成结构清晰的中文 Markdown 回答（善用表格、列表），绝不编造专家未提供的数据。
5. 专家创建的单据草稿，回答中必须明确单号，并提醒用户到对应管理页面进行人工审核。"""


def build_main_agent(events: asyncio.Queue):
    """为一轮 SSE 请求创建主管 Agent，并把本轮事件队列绑定到所有专家包装工具。

    专家图可以复用，因为它们每次收到独立 messages；主管工具闭包捕获 events，必须按请求构建，
    否则复用同一个主管会导致不同请求向同一个 Queue 发送步骤。这里不做跨请求对话状态缓存，
    多轮历史由路由层显式传入，生命周期更清晰，也便于请求结束时取消和清理。
    """
    return create_agent(
        model=get_llm(),  # 与专家共用同一 LLM 单例
        tools=make_subagent_tools(events),  # 4 个专家包装工具(内部把事件冒泡到本轮队列)
        system_prompt=_build_main_prompt(),  # 枚举式职责边界 + 分派与汇总要求
    )