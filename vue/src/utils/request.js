import axios from 'axios'
import { getToken, removeToken } from '@/utils/auth'
import { ElMessage } from '@/utils/toast'

const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 10000,
})

// 请求拦截器：除显式标记 isToken: false 的公开接口外，统一携带 Bearer Token
request.interceptors.request.use((config) => {
  if (config.headers?.isToken !== false) {
    const token = getToken()
    if (token) {
      config.headers.Authorization = 'Bearer ' + token
    }
  }
  return config
})

// 响应拦截器：401 清令牌并跳登录页；403 提示无权限
function handleUnauthorized() {
  removeToken()
  if (window.location.pathname !== '/login') {
    window.location.href = '/login'
  }
}

request.interceptors.response.use(
  (response) => {
    const data = response.data
    if (data && data.code === 401) {
      handleUnauthorized()
    } else if (data && data.code === 403) {
      ElMessage.error(data.msg || '无权限执行该操作')
    }
    return response
  },
  (error) => {
    const status = error.response?.status
    if (status === 401) {
      handleUnauthorized()
    } else if (status === 403) {
      ElMessage.error('无权限执行该操作')
    }
    return Promise.reject(error)
  }
)

export default request
