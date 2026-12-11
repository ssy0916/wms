"""
仓储多 Agent 组装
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

    每个包装工具内部 astream(stream_mode="messages") 消费该专家的流:
    - 捕获专家的数据工具调用(tool_call_chunks 开始 / ToolMessage 完成)并计算耗时,
      工具名经 TOOL_LABELS 转中文动作名后 events.put_nowait(...) 实时冒泡;
    - 累积专家最终文本并返回(主管只能看到结果, 看不到专家内部过程——上下文隔离)。
    事件 dict 不带 seq, 只带步骤链 key(同一次调用的 running/done 同键), 由 SSE 路由层统一编号。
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
    """动态拼装主管 system_prompt: 枚举式描述 4 个专家的名称与职责边界(官方建议 <10 个子 Agent)。"""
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
    """构建调度主管(每轮请求动态构建，闭包捕获本轮事件队列，图组装开销可忽略)。"""
    return create_agent(
        model=get_llm(),  # 与专家共用同一 LLM 单例
        tools=make_subagent_tools(events),  # 4 个专家包装工具(内部把事件冒泡到本轮队列)
        system_prompt=_build_main_prompt(),  # 枚举式职责边界 + 分派与汇总要求
    )