import request from '@/utils/request'
import { getToken } from '@/utils/auth'

//Agent服务探活(验证 FastAPI 后端是否已启动)
export function ping() {
  return request({
    baseURL: '/agent', //覆盖实例默认的 /base，使请求命中 vite 代理的 /agent 规则(转发到 localhost:8000)
    url: '/', //FastAPI 根路径接口，拼接后实际请求 /agent/ -> http://localhost:8000/
    method: 'get',
    headers: {
      isToken: false //公开接口，不需要token
    }
  })
}

//Agent 团队清单(调度主管 + 4 个专家，供页面徽章行展示)
export function getAgents() {
  return request({
    baseURL: '/agent', //命中 vite 代理的 /agent 规则
    url: '/agents',
    method: 'get'
  })
}

//当前用户会话列表(按最后活跃时间倒序)
export function getSessions() {
  return request({
    baseURL: '/agent',
    url: '/sessions',
    method: 'get'
  })
}

//会话内全部消息(含步骤时间线 JSON，供历史回放)
export function getMessages(sessionId) {
  return request({
    baseURL: '/agent',
    url: '/messages',
    method: 'get',
    params: { sessionId }
  })
}

//删除会话及其全部消息
export function deleteSession(sessionId) {
  return request({
    baseURL: '/agent',
    url: `/session/${sessionId}`,
    method: 'delete'
  })
}

/**
 * SSE 流式聊天(原生 fetch，axios 不支持流式读取)
 *
 * 后端以 text/event-stream 逐帧下发: event: {类型}\ndata: {JSON}\n\n
 * 四类事件: step(步骤时间线) / token(回答增量文本) / done(整轮结束统计) / error(错误)
 *
 * @param {Object} options
 * @param {string} options.sessionId 会话ID
 * @param {string} options.message 用户消息
 * @param {Function} options.onStep 步骤事件回调(收到 step 对象)
 * @param {Function} options.onToken 文本增量回调(收到 content 字符串)
 * @param {Function} options.onDone 结束回调(收到 {duration, agents, toolCalls})
 * @param {Function} options.onError 错误回调(收到中文错误信息)
 * @param {AbortSignal} options.signal 中止信号(停止生成时传入)
 */
export async function chatStream({ sessionId, message, onStep, onToken, onDone, onError, signal }) {
  let response
  try {
    //原生 fetch 走 vite 代理; token 手动拼接(绕过 axios 拦截器)
    response = await fetch('/agent/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + getToken() //与 axios 拦截器同格式
      },
      body: JSON.stringify({ sessionId, message }),
      signal //传递中止信号，abort() 时中断连接
    })
  } catch (e) {
    if (signal?.aborted) return //用户主动停止不算错误，静默返回
    onError('AI服务连接失败，请确认后端已启动')
    return
  }

  if (!response.ok) { //非 2xx(如 401 登录过期)
    onError(`AI服务响应异常(${response.status})`)
    return
  }

  const reader = response.body.getReader() //流式读取器
  const decoder = new TextDecoder('utf-8') //流式解码器(中文多字节安全)
  let buffer = '' //分帧缓冲区(TCP 分块可能切断一帧)

  while (true) {
    const { done, value } = await reader.read() //逐块读取
    if (done) break //流结束
    buffer += decoder.decode(value, { stream: true }) //增量解码追加进缓冲
    let idx //缓冲中所有完整帧逐个取出处理
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, idx) //取出一个完整帧
      buffer = buffer.slice(idx + 2) //残包留在缓冲等下一块
      handleFrame(frame, { onStep, onToken, onDone, onError }) //解析并分发
    }
  }
}

//解析单个 SSE 帧并按事件类型分发
function handleFrame(frame, { onStep, onToken, onDone, onError }) {
  let event = 'message' //未标注 event 行时 SSE 默认类型
  let data = ''
  for (const line of frame.split('\n')) { //逐行提取 event 与 data
    if (line.startsWith('event: ')) event = line.slice(7).trim()
    else if (line.startsWith('data: ')) data += line.slice(6)
  }
  if (!data) return //无数据行的帧(如注释心跳)直接跳过
  let payload
  try {
    payload = JSON.parse(data) //data 行是 JSON
  } catch (e) {
    return //解析失败的帧跳过，不中断整个流
  }
  //按事件类型分发到对应回调
  if (event === 'step') onStep?.(payload)
  else if (event === 'token') onToken?.(payload.content)
  else if (event === 'done') onDone?.(payload)
  else if (event === 'error') onError?.(payload.msg || 'AI 处理出错')
}
