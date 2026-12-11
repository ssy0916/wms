// 认证接口：登录与当前用户信息
import request from '@/utils/request'

export function login(username, password) {
  return request.post('/auth/login', { username, password }, { headers: { isToken: false } })
}

export function getMe() {
  return request.get('/auth/me')
}
