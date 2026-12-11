// 登录令牌存取：统一走 localStorage，键名固定，避免散落各处硬编码
const TOKEN_KEY = 'wms_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function removeToken() {
  localStorage.removeItem(TOKEN_KEY)
}
