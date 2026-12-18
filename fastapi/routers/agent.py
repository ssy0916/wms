"""
仓储多 Agent 的 HTTP/SSE 接口层：连接 Web 请求、Agent 运行图、事件流和聊天持久化。

==================== 1. 六个接口 ====================
- GET    /agent/                        服务探活
- GET    /agent/agents                  Agent 团队清单
- POST   /agent/chat                    SSE 流式聊天
- GET    /agent/sessions                当前用户会话列表
- GET    /agent/messages?sessionId=     会话消息与执行时间线
- DELETE /agent/session/{session_id}    删除会话及消息

==================== 2. 一次 POST /agent/chat 的完整过程 ====================
（1）LoginUserDep 校验 JWT，并回查数据库中的账号状态与实时角色；
（2）按 sessionId + user_id 校验会话归属，避免横向越权；
（3）先保存本轮 user 消息，再读取该会话的 user/assistant 历史；
（4）校验人工确认令牌，构造不可信模型参数之外的 AgentActor；
（5）关闭请求级 DB Session，避免长 SSE 占用事务和 SQLite 写锁；
（6）stream_chat 创建本轮 Queue、主管 Agent 和后台消费 Task；
（7）把主管事件与专家内部事件合并，按发生顺序写为 SSE；
（8）正常结束后保存 assistant 全文和步骤最终态，发送 done。

==================== 3. 为什么需要 asyncio.Queue ====================
main_agent.astream 本身能产出主管的消息流，但专家的 agent_start/tool/agent_done 发生在
被包装工具的更深层。如果只在路由层逐条读取主管流，就拿不到专家内部的实时进度。
本文件创建一个后台 Task 消费主管流，专家包装工具也会向同一个 Queue 写事件，路由层只需
持续 events.get()，就能把两条来源合并成一条有统一时序的输出流。

这里的 Queue 是每轮请求独立的“进程内异步事件通道”，不是持久化消息队列，也不跨进程。
put_nowait 不阻塞生产者；当前实现没有 Queue 容量上限，这是高负载下可继续改进的背压点。

==================== 4. SSE 协议与前端渲染 ====================
每帧格式：event: 类型 + data: JSON + 空行。
- step：plan、dispatch、agent_start、tool、agent_done、summary；
- token：主管最终回答的文本增量，不负责展示中间思考；
- done：整轮耗时、参与专家和工具调用数；
- error：模型、工具、超时或持久化异常的可读提示。

步骤 running/done 共用 seq，前端据此覆盖状态而不是重复追加。plan 帧在进入模型流之前
就返回，使用户立即获得反馈，但源码本身不承诺任何未经测量的固定首帧毫秒数。

==================== 5. 可靠性与资源清理 ====================
- agent_chat_timeout_seconds 是整轮绝对截止时间，不是每个工具独立计时；
- agent_max_steps 限制事件步骤数，降低模型反复调度导致失控的风险；
- 客户端断开或生成器异常都会进入 finally，取消后台 Task 并等待退出；
- 最后 reset ContextVar，防止真实用户身份残留到后续任务；
- StreamingResponse 禁止缓存与 Nginx 缓冲，否则“流式”可能退化为结束后一次返回。

==================== 6. Context Engineering 与当前边界 ====================
主管历史来自数据库消息，专家内部上下文由 agents.py 隔离。当前历史是全量读取，尚无
Token 预算、历史摘要和检索式记忆；生产化还需要更完善的 Agent 路由/工具调用评测、
限流、结构化日志和跨进程事件方案。
"""

# 标准库: 异步队列 / SSE JSON 序列化 / 高精度计时 / 落库时间
import asyncio           # 统一事件队列(主管外层与专家内部事件的汇聚通道)
import contextlib        # suppress: SSE 断开后清理后台任务时抑制取消异常
import json              # SSE data 帧 JSON 序列化(ensure_ascii=False 保证中文原样)
import time              # perf_counter 计算每步耗时与整轮总耗时
from datetime import datetime  # assistant 消息落库时间

# 第三方: FastAPI 路由与流式响应 / LangChain 消息类型 / SQLAlchemy 查询构件
from fastapi import APIRouter                  # 路由器(统一 /agent 前缀)
from fastapi.responses import StreamingResponse  # SSE 流式响应(text/event-stream)
from langchain_core.messages import AIMessageChunk, ToolMessage  # 主流式分片(含 tool_call_chunks) / 工具执行完成消息
from sqlalchemy import delete, func, select, update  # 删除语句 / 计数列 / 查询构建 / 更新语句

# 项目内: Agent 组装与元信息 / 配套基础设施 / 聊天记录模型与请求体
from agent.agents import build_main_agent      # 调度主管构建工厂(闭包捕获本轮事件队列)
from agent.context import AgentActor, reset_agent_context, set_agent_context  # 工具调用身份上下文
from core.ai_confirm import validate_confirm_tokens  # 人工确认令牌校验
from agent.registry import AGENTS, AGENT_MAP   # 团队清单 / 标识->中文名映射
from core.common import fmt_dt                 # datetime -> 'yyyy-MM-dd HH:mm:ss' 字符串
from core.config import settings               # Agent 超时/最大步数配置
from core.database import SessionLocal         # Session 工厂(SSE 生成器内自建短会话)
from core.deps import DbDep, LoginUserDep      # 请求级数据库会话 / 登录校验依赖别名
from core.exceptions import ApiError           # 业务异常(越权/会话不存在)
from core.response import ajax_success, ajax_success_data, ok  # 统一成功响应构建
from models.chat import ChatMessage, ChatSession  # 聊天消息表/会话表 ORM 模型
from schemas.vo import ChatRequest             # 聊天请求体(sessionId + message)

router = APIRouter(prefix="/agent", tags=["agent"])  # 模块路由器(与前端 baseURL '/agent' 对齐)


# ================ SSE 帧与摘要辅助 ==================
def _sse_frame(event: str, data: dict) -> str:
    """把一个事件转为 SSE 帧: 'event: {类型}\ndata: {JSON}\n\n'"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _truncate_text(text: str, limit: int = 50) -> str:
    """把工具结果文本压成时间线摘要(换行替换空格, 超过 limit 字截断加省略号)"""
    flat = text.replace("\n", " ").strip()
    return flat[:limit] + "..." if len(flat) > limit else flat


def _normalize_steps(steps: list | None) -> list:
    """历史时间线归一化: 旧版本专家事件每帧各占一个新 seq, 落库后残留永远 running 的孤儿条目。
    把每个 running 条目与其后最近的同步骤终态条目合并为一条(保留 running 的原位置),
    丢弃重复的终态条目; 新数据 running/done 已共享 seq, 归一化不改变结果。
    """
    src = list(steps or [])
    consumed: set[int] = set()
    for i, cur in enumerate(src):
        if cur.get("status") != "running":
            continue
        for j in range(i + 1, len(src)):
            nxt = src[j]
            if j in consumed or nxt.get("status") == "running" or nxt.get("agent") != cur.get("agent"):
                continue
            if cur.get("type") == "tool":
                matched = nxt.get("type") == "tool" and nxt.get("tool") == cur.get("tool")
            elif cur.get("type") == "agent_start":
                matched = nxt.get("type") == "agent_done"
            else:
                matched = False
            if matched:
                src[i] = {**cur, **nxt, "seq": cur.get("seq")}
                consumed.add(j)
    return [step for i, step in enumerate(src) if i not in consumed]


# ================ 流式响应生成器 ==================
async def stream_chat(session_id: str, messages: list, actor: AgentActor):
    """执行一轮主管 Agent，并把内外层事件统一编码为 SSE。

    参数：
    - session_id：仅用于 assistant 消息与步骤时间线落库，不由模型生成权限身份；
    - messages：当前会话的 user/assistant 历史，最后一条是本轮用户问题；
    - actor：JWT 对应的真实用户、会话与确认状态，通过 ContextVar 传入工具 guard。

    并发模型：_consume_main 在后台 Task 中读取主管 astream，专家包装工具同时向 events 写入
    内部步骤；当前 async generator 是唯一消费者，负责排序、编号、生成帧和持久化。
    这种模式把“Agent 生产事件”和“HTTP 消费事件”解耦，避免为了等待主管流而错过专家进度。

    步骤编号：seq 是单调递增的 SSE 展示编号；key_seq 保证专家同一步的 running/done 共号；
    dispatch_map 用主管 tool_call_id 关联分派开始和 ToolMessage 回交；steps_map 保存最终态，
    排序后整体存入 ChatMessage.steps，供无模型调用的历史回放。

    文本边界：只有主管最终 AIMessageChunk.content 进入 answer_parts 和 token 帧；专家最终文本
    是主管工具结果，不直接作为 token 输出。这样用户看到的是主管整合后的一份答案。

    收尾语义：正常收到 end 哨兵后才保存 assistant 并发送 done；超时、步骤超限、模型异常或
    保存失败发送 error。无论哪条路径，finally 都取消后台 Task、等待清理并 reset 身份上下文。
    """
    context_token = set_agent_context(actor)  # 真实登录身份注入本轮全部工具调用
    events: asyncio.Queue = asyncio.Queue()       # 统一事件队列(主管外层 + 专家内部)
    main_agent = build_main_agent(events)         # 每轮动态构建主管(闭包捕获本轮队列)

    async def _consume_main() -> None:
        """后台任务: 消费主管流把外层元素包装入队, 正常结束/异常各放一个哨兵"""
        try:
            async for item in main_agent.astream(
                {"messages": messages}, stream_mode=["messages", "updates"]
            ):
                events.put_nowait({"outer": True, "item": item})
        except Exception as e:
            events.put_nowait({"outer": True, "error": str(e)})
        else:
            events.put_nowait({"outer": True, "end": True})

    task = asyncio.create_task(_consume_main())
    start = time.perf_counter()
    deadline = start + settings.agent_chat_timeout_seconds  # 整轮对话绝对截止时间
    seq = 0
    steps_map: dict[int, dict] = {}               # seq -> 步骤最终态
    key_seq: dict[str, int] = {}                  # 专家事件步骤键 -> seq
    answer_parts: list[str] = []                  # 主管最终答复文本累积器
    involved: list[str] = []                      # 参与专家标识
    tool_calls = 0                                # 数据工具调用次数
    dispatch_map: dict[str, dict] = {}            # tool_call_id -> {seq, start, to}
    plan_start = time.perf_counter()
    seq += 1
    plan_seq = seq          # plan 步骤的 seq, _finish_plan 复用同一 seq 覆盖为 done
    plan_step = {"seq": seq, "type": "plan", "agent": "main_agent", "label": "调度主管",
                 "text": "主管正在分析问题", "status": "running"}
    steps_map[seq] = plan_step

    def _finish_plan() -> str | None:
        """把 plan 步骤补成 done 帧返回(仅首个有效外层事件到达时返回帧, 之后返回 None)"""
        cur = steps_map[plan_seq]
        if cur.get("status") == "done":
            return None
        step = {**cur, "status": "done", "duration": round(time.perf_counter() - plan_start, 2)}
        steps_map[plan_seq] = step
        return _sse_frame("step", step)

    yield _sse_frame("step", plan_step)

    try:
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:                    # 总超时：终止本轮，避免 SSE 永久挂起
                yield _sse_frame("error", {"msg": "Agent 执行超时，请缩短问题后重试"})
                return
            try:
                evt = await asyncio.wait_for(events.get(), timeout=remaining)
            except asyncio.TimeoutError:
                yield _sse_frame("error", {"msg": "Agent 执行超时，请缩短问题后重试"})
                return
            if seq >= settings.agent_max_steps:   # 最大步数：防 LLM 反复调用工具形成死循环
                yield _sse_frame("error", {"msg": "Agent 步骤数超限，已终止本轮对话"})
                return
            if evt.get("outer"):                  # 主管外层事件: 去掉外层标记还原 payload
                evt.pop("outer")

            step_key = evt.get("key")             # 专家事件的步骤键(同一步骤 running/done 同键)
            if step_key:
                if step_key not in key_seq:       # 首次见到该步骤: 分配新 seq
                    seq += 1
                    key_seq[step_key] = seq
                evt["seq"] = key_seq[step_key]    # 同键复用同一 seq, 前端覆盖转圈条目为终态
                steps_map[evt["seq"]] = evt
                if evt.get("type") == "agent_start" and evt.get("agent") not in involved:
                    involved.append(evt["agent"])  # 记录参与专家(去重, 供 done 帧统计)
                if evt.get("type") == "tool" and evt.get("status") == "running":
                    tool_calls += 1                # 每开始一次数据工具调用计 1 次
                yield _sse_frame("step", evt)
                continue

            if "error" in evt:                    # 主管流异常: 发 error 帧终止本轮
                yield _sse_frame("error", {"msg": f"主管执行出错: {evt['error']}"})
                return

            if evt.get("end"):                    # 主管流结束哨兵: 进入收尾
                break

            mode, data = evt["item"]              # 多模式流格式(模式, 数据), 仅解析 messages
            if mode != "messages":
                continue
            chunk, meta = data
            if isinstance(chunk, AIMessageChunk) and chunk.tool_call_chunks:
                for tc in chunk.tool_call_chunks:
                    tc_id, tc_name = tc.get("id"), tc.get("name")
                    if not (tc_id and tc_name and tc_name in AGENT_MAP and tc_id not in dispatch_map):
                        continue
                    frame = _finish_plan()
                    if frame:
                        yield frame
                    seq += 1
                    dispatch_map[tc_id] = {"seq": seq, "start": time.perf_counter(), "to": tc_name}
                    step = {"seq": seq, "type": "dispatch", "agent": "main_agent",
                            "label": "调度主管",
                            "text": f"分派任务给{AGENT_MAP[tc_name]['label']}", "status": "running",
                            "from": "main_agent", "to": tc_name}
                    steps_map[seq] = step
                    yield _sse_frame("step", step)
            elif isinstance(chunk, ToolMessage):   # 专家工具回交(主管视角的工具完成)
                info = dispatch_map.pop(chunk.tool_call_id, None)
                if info:
                    step = {"seq": info["seq"], "type": "dispatch", "agent": "main_agent",
                            "text": f"{AGENT_MAP[info['to']]['label']}已回交结果", "status": "done",
                            "from": "main_agent", "to": info["to"],
                            "result": _truncate_text(str(chunk.content)),
                            "duration": round(time.perf_counter() - info["start"], 2)}
                    steps_map[info["seq"]] = step
                    yield _sse_frame("step", step)
            elif isinstance(chunk, AIMessageChunk) and isinstance(chunk.content, str) and chunk.content:
                frame = _finish_plan()
                if frame:
                    yield frame
                answer_parts.append(chunk.content)
                yield _sse_frame("token", {"agent": "main_agent", "content": chunk.content})

        frame = _finish_plan()                     # 收尾: plan 若还停在 running 则补 done
        if frame:
            yield frame

        seq += 1                                   # summary 两帧(running 后立即 done)
        yield _sse_frame("step", {"seq": seq, "type": "summary", "agent": "main_agent",
                                  "text": "主管整合最终答复", "status": "running"})
        steps_map[seq] = {"seq": seq, "type": "summary", "agent": "main_agent", "label": "调度主管",
                          "text": "主管整合最终答复", "status": "done", "duration": 0.0}
        yield _sse_frame("step", steps_map[seq])

        steps = [steps_map[k] for k in sorted(steps_map)]   # 同 seq 合并后的最终态时间线
        try:
            with SessionLocal() as db:
                db.add(ChatMessage(session_id=session_id, role="assistant", content="".join(answer_parts),
                                   agent="main_agent", steps=steps, create_time=datetime.now()))
                db.execute(update(ChatSession).where(ChatSession.session_id == session_id)
                           .values(update_time=datetime.now()))
                db.commit()
        except Exception as e:
            yield _sse_frame("error", {"msg": f"聊天记录保存失败: {e}"})
            return

        yield _sse_frame("done", {"duration": round(time.perf_counter() - start, 2),
                                  "agents": involved, "toolCalls": tool_calls})
    finally:
        # 客户端 SSE 断开(GeneratorExit)或异常时，取消后台主管流并等待其退出，避免残留任务/连接
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(task, return_exceptions=True)
        reset_agent_context(context_token)  # 防止身份上下文跨请求污染


# ================ 接口 ==================
@router.get("/")
def ping():
    """Agent 服务探活(前端 baseURL '/agent' + '/' 命中本接口)"""
    return ok(msg="WMS Agent 服务运行中")


@router.get("/agents")
def list_agents(login_user: LoginUserDep):
    """
    查询Agent团队清单
    """
    return ajax_success_data(AGENTS)


@router.post("/chat")
def chat(body: ChatRequest, login_user: LoginUserDep, db: DbDep):
    """创建 SSE 响应：先持久化用户消息与历史，再启动独立的事件生成器。

    会话安全：只比较 sessionId 不够，因为标识可能被猜测或复用；已存在会话必须核对 user_id。
    消息接口和删除接口也执行相同归属校验，形成完整的会话级横向越权防护。

    多轮上下文：这里从数据库按 message_id 正序构造 messages，而不是依赖 LLM 客户端记忆。
    当前只选 user/assistant，不把历史 tool/step 事件重新塞给主管，避免执行时间线占用对话上下文。

    数据库生命周期：DbDep 的请求 Session 在返回 StreamingResponse 前显式关闭；SSE 期间由
    stream_chat 在最终落库时重新创建短 Session。否则一个可能持续 120 秒的响应会一直占用
    连接和事务，尤其容易影响 SQLite 写入。

    身份与确认：role 来自登录依赖的数据库实时值，confirmed 来自服务端令牌校验；两者都
    不接受模型参数。StreamingResponse 返回后，真正的 Agent 执行发生在异步生成器中。
    """
    session = db.get(ChatSession, body.sessionId)
    if session and session.user_id != login_user.userId:
        raise ApiError("无权操作该会话")  # 会话存在但属于他人, 因此要拒绝越权访问
    if session is None:  # 代表这是首次会话, 因此要创建会话
        db.add(ChatSession(session_id=body.sessionId, user_id=login_user.userId, title=body.message[:20]))
    db.add(ChatMessage(session_id=body.sessionId, role="user", content=body.message))  # 在消息表中增加一条数据
    db.commit()
    rows = db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == body.sessionId, ChatMessage.role.in_(["user", "assistant"]))
        .order_by(ChatMessage.message_id)  # 根据消息ID正序排序
    ).scalars().all()
    messages = [{"role": m.role, "content": m.content} for m in rows]  # 实现多轮记忆
    confirmed = validate_confirm_tokens(login_user.userId, body.confirmations)  # 仅核验属于当前用户的令牌
    db.close()  # SSE 流式响应期间不再用库：立即归还连接，避免读事务长期占用 SQLite 写锁
    actor = AgentActor(
        user_id=int(login_user.userId),
        username=(
            (getattr(login_user.user, "userName", None) if login_user.user else None)
            or getattr(login_user, "userName", None)
            or str(login_user.userId)
        ),
        role=login_user.role or "user",
        session_id=body.sessionId,
        confirmed=confirmed,
    )
    return StreamingResponse(
        stream_chat(body.sessionId, messages, actor),  # 事件生成器
        media_type="text/event-stream",  # SSE标准媒体类型
        headers={  # 禁代理缓冲, 否则前端收不到实时步骤
            "Cache-Control": "no-cache",  # 禁用客户端缓存
            "X-Accel-Buffering": "no",  # 禁 Nginx 等代理缓冲(vite 转发链路同样受益)
        },
    )


@router.get("/sessions")
def list_sessions(login_user: LoginUserDep, db: DbDep):
    """当前用户会话列表(按最后活跃时间倒序, 附每个会话的消息数)"""
    sql = (
        select(ChatSession, func.count(ChatMessage.message_id).label("msg_count"))  # 会话全部列 + 消息计数
        .outerjoin(ChatMessage, ChatMessage.session_id == ChatSession.session_id)  # 左连接: 空会话也展示(计数为 0)
        .where(ChatSession.user_id == login_user.userId)  # 只看自己的会话
        .group_by(ChatSession.session_id)  # 按会话分组(主键分组, 其余列函数依赖合法)
        .order_by(ChatSession.update_time.desc())  # 最后活跃时间倒序
    )
    data = []  # 结果列表
    for sess, msg_count in db.execute(sql).all():  # 每行是 (会话实体, 消息数) 元组
        data.append({  # 实体属性手动构建(时间统一格式化)
            "sessionId": sess.session_id,  # 会话ID
            "title": sess.title,  # 会话标题
            "createTime": fmt_dt(sess.create_time),  # 创建时间
            "updateTime": fmt_dt(sess.update_time),  # 最后活跃时间
            "msgCount": msg_count,  # 消息数(user+assistant 合计)
        })
    return ajax_success_data(data)  # 列表可能为空, 空列表也走 data 字段


@router.get("/messages")
def list_messages(sessionId: str, login_user: LoginUserDep, db: DbDep):
    """会话内全部消息(含 steps 时间线 JSON, 供前端历史回放)"""
    session = db.get(ChatSession, sessionId)  # 按主键查会话
    if session is None or session.user_id != login_user.userId:
        raise ApiError("会话不存在或无权访问")  # 不存在/他人会话统一提示(不泄露存在性)
    rows = db.execute(  # 按自增 ID 升序即对话顺序
        select(ChatMessage).where(ChatMessage.session_id == sessionId).order_by(ChatMessage.message_id)
    ).scalars().all()
    data = [  # 逐条构建消息字典
        {
            "messageId": m.message_id,  # 消息ID
            "role": m.role,  # 角色(user/assistant)
            "content": m.content,  # 消息全文(Markdown)
            "agent": m.agent,  # 回答专家标识(assistant 消息为 main_agent)
            "steps": _normalize_steps(m.steps),  # 执行步骤时间线 JSON(归一化后回放, 历史孤儿 running 不再转圈)
            "createTime": fmt_dt(m.create_time),  # 创建时间
        }
        for m in rows
    ]
    return ajax_success_data(data)  # 返回消息列表


@router.delete("/session/{session_id}")
def delete_session(session_id: str, login_user: LoginUserDep, db: DbDep):
    """删除会话及其全部消息(同一事务保证原子性)"""
    session = db.get(ChatSession, session_id)  # 按主键查会话
    if session is None or session.user_id != login_user.userId:
        raise ApiError("会话不存在或无权访问")  # 不存在/他人会话统一提示
    db.execute(delete(ChatMessage).where(ChatMessage.session_id == session_id))  # 先删消息(外键依赖方)
    db.execute(delete(ChatSession).where(ChatSession.session_id == session_id))  # 再删会话
    db.commit()  # 两条删除同一事务提交(任一失败整体回滚)
    return ajax_success("删除成功")  # 无数据返回, 仅提示结果
