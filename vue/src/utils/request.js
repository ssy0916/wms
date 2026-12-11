import axios from 'axios'
import { getToken } from '@/utils/auth'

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

export default request
