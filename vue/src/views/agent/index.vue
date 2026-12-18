<template>
  <!--
    仓储多 Agent 聊天页：把“对话内容”和“Agent 执行过程”作为两类并行信息展示。

    页面结构：左侧会话列表 + 右侧聊天区；聊天区又包括专家徽章、当前运行状态、
    消息/步骤时间线、Markdown 正文与输入区。步骤时间线不是模拟动画，所有 step 都来自后端 SSE。

    关键交互：
    1. 发送时先插入 user 和空 assistant 气泡，提供即时反馈；
    2. onStep 按 seq 新增或覆盖步骤，实现 running -> done/error；
    3. onToken 只追加主管最终回答，不直接展示专家内部文本；
    4. onDone 保存耗时、专家和工具调用统计，折叠时间线并刷新会话列表；
    5. 停止生成通过 AbortController 断开流，后端随后取消后台 Agent Task；
    6. 打开历史会话只读取数据库中的消息和 steps，不重新执行 Agent 或工具。

    Context Engineering 对应关系：后端主管使用会话历史，专家只接收分派 query；
    本页面负责呈现最终结果和可观测性事件，不自行拼接或篡改模型上下文。
  -->
  <!-- 仓储多Agent 聊天页: 左会话栏 + 右聊天主区, 整体撑满可视高度(顶栏60+面包屑38+AppMain内边距) -->
  <div class="flex gap-4 h-[calc(100vh-118px)]">

    <!-- ==================== 左栏: 会话列表 ==================== -->
    <div class="w-64 flex-shrink-0 flex flex-col bg-white rounded-xl border border-gray-200">
      <!-- 新会话按钮 -->
      <div class="p-3 pb-2">
        <button @click="newSession" :disabled="sending" class="w-full h-9 rounded-lg text-sm font-medium text-white flex items-center justify-center gap-1.5"
                :class="sending ? 'bg-[var(--color-primary)]/50 cursor-not-allowed' : 'bg-[var(--color-primary)] hover:opacity-90'">
          <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>
          新会话
        </button>
      </div>

      <!-- 会话列表 -->
      <div class="flex-1 overflow-y-auto px-3 pb-3 space-y-1">
        <div v-for="s in sessions" :key="s.sessionId"
             @click="openSession(s)"
             class="group relative rounded-lg px-3 py-2.5 cursor-pointer border"
             :class="s.sessionId === currentSessionId ? 'bg-[var(--color-primary-bg)] border-[var(--color-primary)]/30' : 'border-transparent hover:bg-gray-50'">
          <div class="pr-6">
            <div class="text-sm truncate" :class="s.sessionId === currentSessionId ? 'text-[var(--color-primary)] font-medium' : 'text-gray-700'">{{ s.title }}</div>
            <div class="text-xs text-gray-400 mt-0.5">{{ (s.updateTime || '').slice(5, 16) }} · {{ s.msgCount }}条</div>
          </div>
          <!-- 删除按钮: 悬停浮现 -->
          <button @click.stop="removeSession(s)" title="删除会话"
                  class="absolute right-2 top-1/2 -translate-y-1/2 w-6 h-6 rounded-md flex items-center justify-center text-gray-400 opacity-0 group-hover:opacity-100 hover:text-red-500 hover:bg-red-50">
            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/></svg>
          </button>
        </div>
        <div v-if="!sessions.length" class="text-center text-gray-400 py-20 px-2 text-sm">
          暂无会话
        </div>
      </div>
    </div>

    <!-- ==================== 右栏: 聊天主区 ==================== -->
    <div class="flex-1 min-w-0 flex flex-col bg-white rounded-xl border border-gray-200 overflow-hidden">
      <!-- 标题栏: 团队徽章 -->
      <div class="px-5 py-3 border-b border-gray-100 flex items-center flex-wrap gap-y-2">
        <div class="flex items-center gap-2">
          <svg-icon icon-class="仓储多Agent" class="w-6 h-6"/>
          <span class="text-base font-semibold text-gray-800">仓储多Agent</span>
        </div>
        <!-- 团队徽章: 圆点 + 中文名, 悬停显示职责 -->
        <div class="flex items-center gap-1.5 flex-wrap">
          <span v-for="a in agents" :key="a.name" class="relative group">
            <span class="flex items-center gap-1 px-2 py-0.5 rounded-full text-xs cursor-default"
                  :class="a.name === 'main_agent' ? 'border border-gray-300 bg-gray-50 text-gray-600' : 'border border-gray-200 bg-white text-gray-600'">
              <span class="w-1.5 h-1.5 rounded-full" :class="badgeDot(a.name)"></span>
              {{ a.label }}
            </span>
            <!-- 职责提示气泡 -->
            <span class="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 hidden group-hover:block whitespace-nowrap px-2 py-1 rounded bg-gray-800 text-white text-[11px] z-10">
              {{ a.desc }}
            </span>
          </span>
        </div>
      </div>

      <!-- 运行状态条: 展示最新进行中的步骤 -->
      <div v-if="sending && runningStep" class="px-5 py-1.5 bg-[var(--color-primary-bg)] flex items-center gap-2 text-xs">
        <svg class="w-3.5 h-3.5 animate-spin" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="3" stroke-dasharray="42 15"/></svg>
        <span class="font-medium">{{ runningStep.label }}</span>
        <span class="text-[var(--color-primary)]">{{ runningStep.text }}</span>
      </div>

      <!-- 消息区 -->
      <div ref="scrollRef" class="flex-1 overflow-y-auto px-5 py-4">
        <!-- 空状态: 欢迎语 + 团队介绍 + 快捷提问 -->
        <div v-if="messages.length === 0" class="h-full flex flex-col items-center justify-center">
          <div class="hero-icon"><svg-icon icon-class="仓储多Agent" class="w-16 h-16 block"/></div>
          <div class="text-lg font-semibold text-gray-800">您好，我是仓储多Agent智能助手</div>
          <div class="text-sm text-gray-400 mt-1.5">由调度主管协同 4 位专家为您服务，数据实时准确</div>
          <!-- 团队介绍卡片 -->
          <div class="grid grid-cols-5 gap-2.5 mt-7 w-full max-w-3xl">
            <div v-for="a in agents" :key="a.name" class="border border-gray-200 rounded-lg px-2 py-3 text-center">
              <div class="flex items-center justify-center gap-1.5">
                <span class="w-2 h-2 rounded-full flex-shrink-0" :class="badgeDot(a.name)"></span>
                <span class="text-xs font-medium text-gray-700 truncate">{{ a.label }}</span>
              </div>
              <div class="text-[11px] leading-snug text-gray-400 mt-1.5">{{ a.desc }}</div>
            </div>
          </div>
          <!-- 快捷提问 chips -->
          <div class="flex flex-wrap justify-center gap-2.5 mt-7">
            <button v-for="q in QUICK_ASKS" :key="q" @click="sendMessage(q)"
                    class="px-4 py-2 rounded-full text-xs border border-[var(--color-primary)]/30 bg-[var(--color-primary-bg)] text-[var(--color-primary)] hover:bg-[var(--color-primary)]/10">
              {{ q }}
            </button>
          </div>
        </div>

        <!-- 消息列表 -->
        <div v-else class="space-y-5">
          <div v-for="(msg, i) in messages" :key="i" class="animate-[fade-in_0.25s_ease-out]">

            <!-- 用户气泡: 居右蓝底 -->
            <div v-if="msg.role === 'user'" class="flex justify-end">
              <div class="max-w-[75%] px-4 py-2.5 rounded-2xl rounded-tr-md bg-[var(--color-primary)] text-white text-sm whitespace-pre-wrap">{{ msg.content }}</div>
            </div>

            <!-- AI 气泡: 居左, 头像 + 时间线 + markdown 内容 -->
            <div v-else class="flex gap-3">
              <svg-icon icon-class="仓储多Agent" class="w-8 h-8 flex-shrink-0 mt-0.5"/>
              <div class="max-w-[85%] min-w-0">

                <!-- 执行步骤时间线 -->
                <div v-if="msg.steps && msg.steps.length" class="mb-2.5">
                  <!-- 折叠统计条: 完成后默认折叠, 点击切换 -->
                  <button @click="msg.collapsed = !msg.collapsed"
                          class="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg border border-gray-200 bg-gray-50 text-xs text-gray-600 hover:bg-gray-100">
                    <svg class="w-3.5 h-3.5 transition-transform" :class="msg.collapsed ? '' : 'rotate-90'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 6l6 6-6 6"/></svg>
                    <span v-if="msg.streaming" class="text-[var(--color-primary)]">已协同 {{ stepStat(msg).total }} 步，正在协同处理中...</span>
                    <span v-else>共 {{ stepStat(msg).total }} 步 · 耗时 {{ stepStat(msg).duration }}s · 点击{{ msg.collapsed ? '展开' : '收起' }}</span>
                  </button>
                  <!-- 步骤明细(展开时显示) -->
                  <div v-if="!msg.collapsed" class="mt-2 pl-1 space-y-1">
                    <div v-for="(st, si) in msg.steps" :key="si" class="step-item relative pl-5 py-1 text-xs">
                      <!-- 状态图标: 完成绿勾 / 失败红叉 / 进行中蓝点 -->
                      <svg v-if="st.status === 'done'" class="absolute left-0 top-1.5 w-3.5 h-3.5 text-green-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 12l5 5L20 6"/></svg>
                      <svg v-else-if="st.status === 'error'" class="absolute left-0 top-1.5 w-3.5 h-3.5 text-red-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 6l12 12M18 6L6 18"/></svg>
                      <span v-else class="absolute left-0.5 top-2 w-2.5 h-2.5 rounded-full bg-[var(--color-primary)] animate-pulse"></span>
                      <span class="font-medium text-gray-700">{{ st.label || stepLabel(st) }}</span>
                      <span class="text-gray-600 ml-1">{{ st.text }}</span>
                      <span v-if="st.result" class="block text-[11px] text-gray-400 truncate" :title="st.result">↳ {{ st.result }}</span>
                    </div>
                  </div>
                </div>

                <!-- Markdown 正文 -->
                <div class="md-body text-sm text-gray-700 leading-relaxed" v-html="renderMd(msg.content)"></div>
                <!-- 流式光标 -->
                <span v-if="msg.streaming" class="inline-block w-1.5 h-4 bg-[var(--color-primary)] animate-pulse ml-0.5 align-middle"></span>
                <!-- 完成统计 -->
                <div v-if="msg.stat && !msg.streaming" class="mt-2 text-[11px] text-gray-400">
                  耗时 {{ msg.stat.duration }}s · 参与专家 {{ (msg.stat.agents || []).join('、') || '—' }} · 工具调用 {{ msg.stat.toolCalls }} 次
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 输入区 -->
      <div class="px-5 py-3 border-t border-gray-100 flex items-end gap-3">
        <textarea v-model="inputText"
                  rows="2"
                  placeholder="输入您的问题，Enter 发送，Shift+Enter 换行"
                  @keydown.enter.exact.prevent="sendMessage()"
                  class="flex-1 resize-none px-3.5 py-2.5 rounded-lg border border-gray-200 text-sm focus:outline-none focus:border-[var(--color-primary)]"
                  :class="sending ? 'bg-gray-50 text-gray-400' : 'bg-white'"></textarea>
        <!-- 发送 / 停止按钮 -->
        <button v-if="!sending" @click="sendMessage()" :disabled="!inputText.trim()"
                class="h-[46px] px-5 rounded-lg text-sm font-medium text-white flex items-center gap-1.5"
                :class="inputText.trim() ? 'bg-[var(--color-primary)] hover:opacity-90' : 'bg-gray-300 cursor-not-allowed'">
          <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 12l16-8-6 16-3-6-7-2z"/></svg>
          发送
        </button>
        <button v-else @click="handleStop"
                class="h-[46px] px-5 rounded-lg text-sm font-medium text-red-500 border border-red-300 flex items-center gap-1.5 hover:bg-red-50">
          <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="6" width="12" height="12" rx="1"/></svg>
          停止生成
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import MarkdownIt from 'markdown-it'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import { chatStream, deleteSession, getAgents, getMessages, getSessions } from '@/api/agent/agent.js'

// markdown 实例: 默认配置 html:false(转义输出), 消息内容安全
const md = new MarkdownIt()
const renderMd = (content) => md.render(content || '')

// ==================== 状态 ====================
const agents = ref([])             // 团队清单(主管 + 4 专家)
const sessions = ref([])           // 会话列表
const currentSessionId = ref('')   // 当前会话ID(空=新会话, 首条消息时由后端建会话)
const messages = ref([])           // 当前会话的消息列表
const inputText = ref('')          // 输入框文本
const sending = ref(false)         // 是否正在流式生成
const scrollRef = ref(null)        // 消息区DOM(滚动到底部用)
let abortController = null         // 当前 SSE 请求控制器(停止生成用)

const QUICK_ASKS = [
  '最近一周入库情况怎么样？',
  '哪些商品库存不足，需要补货？',
  '查询一下库存冻结情况',
  '各仓库库存分布如何？',
]

// ==================== 辅助函数 ====================
// 徽章圆点颜色: 主管紫色, 专家绿色
const badgeDot = (name) => name === 'main_agent' ? 'bg-purple-500' : 'bg-green-500'

// 步骤类型中文名(时间线未带 label 时兜底)
const stepLabel = (st) => ({
  plan: '主管分析', dispatch: '任务分派', tool: '工具调用',
  agent_start: '专家接手', agent_done: '专家完成', summary: '汇总答复',
}[st.type] || '执行步骤')

// 当前进行中的步骤(顶部状态条展示)
const runningStep = computed(() => {
  const last = messages.value[messages.value.length - 1]
  if (!last || last.role !== 'assistant') return null
  return (last.steps || []).find(s => s.status === 'running') || null
})

// 步骤统计: 折叠条显示总步数/耗时
const stepStat = (msg) => {
  const steps = msg.steps || []
  return {
    total: steps.length,
    duration: Number(steps.reduce((sum, s) => sum + (s.duration || 0), 0).toFixed(1)),
  }
}

// 兜底: 把残留 running 步骤统一收尾(完成/失败), 避免历史消息一直转圈
// 兼容两种调用: settleRunningSteps(msg, 'error') / settleRunningSteps(msg, { status: 'error' })
const settleRunningSteps = (msg, opt = 'done') => {
  const status = typeof opt === 'string' ? opt : (opt.status || 'done')
  for (const st of (msg.steps || [])) {
    if (st.status === 'running') st.status = status
  }
}

// ==================== 会话操作 ====================
const loadSessions = async () => {
  try {
    const res = await getSessions()
    sessions.value = res.data || []
  } catch (e) {
    ElMessage.error('加载会话列表失败')
  }
}

const newSession = () => {
  if (sending.value) return
  currentSessionId.value = ''
  messages.value = []
}

const openSession = async (s) => {
  if (sending.value || s.sessionId === currentSessionId.value) return
  currentSessionId.value = s.sessionId
  try {
    const res = await getMessages(s.sessionId)
    messages.value = (res.data || []).map(m => ({ ...m, collapsed: true, stat: null, streaming: false }))
    scrollToBottom()
  } catch (e) {
    ElMessage.error('加载消息失败')
  }
}

const removeSession = async (s) => {
  try {
    await ElMessageBox.confirm(`确定删除会话「${s.title}」吗？`, '删除会话', { type: 'warning' })
  } catch (e) {
    return // 用户取消
  }
  try {
    await deleteSession(s.sessionId)
    ElMessage.success('会话已删除')
    if (currentSessionId.value === s.sessionId) {
      currentSessionId.value = ''
      messages.value = []
    }
    loadSessions()
  } catch (e) {
    ElMessage.error('删除会话失败')
  }
}

// ==================== 发送消息：乐观插入气泡 + 消费 SSE 回调 ====================
// 这里不使用响应式 SSE 对象，而是把事件写入 aiMsg；Vue 会追踪其 content/steps/stat 的变化。
// 由于 sending 期间禁止切换会话，本函数捕获的 aiMsg 始终对应当前页面最后一条回答。
const sendMessage = async (text) => {
  if (sending.value) return
  const content = (typeof text === 'string' ? text : inputText.value).trim()
  if (!content) return

  const sessionId = currentSessionId.value || ('sess-' + Date.now() + '-' + Math.random().toString(36).slice(2, 8))
  if (!currentSessionId.value) currentSessionId.value = sessionId
  inputText.value = ''

  messages.value.push({ role: 'user', content, steps: [] })
  const aiMsg = { role: 'assistant', content: '', agent: 'main_agent', steps: [], collapsed: false, streaming: true, stat: null }
  messages.value.push(aiMsg)
  sending.value = true
  scrollToBottom()

  abortController = new AbortController()
  await chatStream({
    sessionId,
    message: content,
    signal: abortController.signal,
    // 步骤帧: 按 seq 覆盖为最终态(同一步的 running -> done 共享 seq)
    onStep: (step) => {
      const idx = aiMsg.steps.findIndex(s => s.seq === step.seq)
      if (idx >= 0) aiMsg.steps[idx] = step
      else aiMsg.steps.push(step)
      scrollToBottom()
    },
    // 文本增量: 追加到回答正文
    onToken: (content) => {
      aiMsg.content += content
      scrollToBottom()
    },
    onDone: (stat) => {
      settleRunningSteps(aiMsg) // 兜底: 未收 done 残留的 running 步骤统一收尾为完成
      aiMsg.stat = stat
      aiMsg.streaming = false
      aiMsg.collapsed = true
      sending.value = false
      loadSessions()   // 刷新会话列表(标题/时间/条数已更新)
    },
    // 出错: 提示并恢复输入态(占位气泡无内容则移除)
    onError: (msg) => {
      ElMessage.error(msg)
      settleRunningSteps(aiMsg, { status: 'error' })  // 兜底: 出错轮次残留的 running 步骤标为失败(红叉)
      aiMsg.streaming = false
      if (!aiMsg.content && aiMsg.steps.length === 0) {
        messages.value.splice(messages.value.indexOf(aiMsg), 1)
      }
      sending.value = false
    },
  })
  scrollToBottom()
}

// 停止生成: 中断 SSE 连接, 本轮已生成内容保留
const handleStop = () => {
  abortController?.abort()
  const aiMsg = messages.value[messages.value.length - 1]
  if (aiMsg?.streaming) {
    settleRunningSteps(aiMsg, 'error') // 兜底: 用户中断时残留的 running 步骤标为失败(红叉)
    aiMsg.streaming = false
    aiMsg.collapsed = true
  }
  sending.value = false
  ElMessage.info('已停止生成')
}

// 消息区滚动到底部
const scrollToBottom = () => {
  nextTick(() => {
    const el = scrollRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

// ==================== 初始化 ====================
onMounted(() => {
  getAgents().then(res => { agents.value = res.data || [] })
  loadSessions()
  newSession()  // 进入页面默认开一个新会话
})
</script>

<style scoped>
/* 空状态大图标: SvgIcon 组件 scoped 样式(font-size:25px)优先级高于工具类, 需深度覆盖放大 */
.hero-icon :deep(.svg-icon) { font-size: 60px; }

/* markdown 内容样式: 表格/代码块/段落间距(v-html 内容需 :deep) */
.md-body :deep(p) { margin: 6px 0; line-height: 1.75; }
.md-body :deep(table) { border-collapse: collapse; margin: 10px 0; width: 100%; font-size: 13px; }
.md-body :deep(th), .md-body :deep(td) { border: 1px solid #e5e7eb; padding: 6px 12px; text-align: left; }
.md-body :deep(th) { background: #f9fafb; font-weight: 600; white-space: nowrap; }
.md-body :deep(tr:hover td) { background: #fafbfc; }
.md-body :deep(code) { background: #f3f4f6; padding: 2px 6px; border-radius: 4px; font-size: 12.5px; color: #d63384; }
.md-body :deep(pre) { background: #f6f8fa; padding: 12px 14px; border-radius: 8px; overflow-x: auto; margin: 10px 0; }
.md-body :deep(pre code) { background: none; padding: 0; color: #24292f; }
.md-body :deep(ul), .md-body :deep(ol) { padding-left: 22px; margin: 6px 0; line-height: 1.75; }
.md-body :deep(li) { margin: 3px 0; }
.md-body :deep(blockquote) { border-left: 3px solid var(--color-primary-border); background: #f8f9fc; padding: 8px 14px; margin: 10px 0; color: var(--color-primary); text-decoration: none; }
.md-body :deep(a:hover) { text-decoration: underline; }
.md-body :deep(h1), .md-body :deep(h2), .md-body :deep(h3), .md-body :deep(h4) { font-weight: 600; margin: 14px 0 8px; line-height: 1.4; }
.md-body :deep(h1) { font-size: 18px; }
.md-body :deep(h2) { font-size: 16px; }
.md-body :deep(h3) { font-size: 15px; }
.md-body :deep(h4) { font-size: 14px; }
.md-body :deep(hr) { border: none; border-top: 1px solid #e5e7eb; margin: 12px 0; }
.md-body :deep(strong) { font-weight: 600; }

/* 时间线竖线与图标对齐: 图标中心压在 border-l 竖线上 */
.step-item::before {
  content: '';
  position: absolute;
  left: 7px;
  top: 28px;
  bottom: -6px;
  width: 2px;
  background: #f0f1f3;
}
.step-item:last-child::before { display: none; }
</style>
