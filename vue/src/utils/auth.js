// 登录令牌与用户信息存取：统一走 localStorage，键名固定，避免散落各处硬编码
const TOKEN_KEY = 'wms_token'
const USER_KEY = 'wms_user_info'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function removeToken() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export function setUserInfo(user) {
  localStorage.setItem(USER_KEY, JSON.stringify(user || {}))
}

export function getUserInfo() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || '{}')
  } catch {
    return {}
  }
}
