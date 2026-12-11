<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const form = reactive({ username: '', password: '' })
const showPassword = ref(false)
const errorMessage = ref('')

// 内置账号：手动登录与一键登录共用
const QUICK_ACCOUNT = { username: 'xiaoming', password: '123456' }
const accounts = [
  { username: 'admin', password: 'admin' },
  QUICK_ACCOUNT,
  { username: 'warehouse_admin', password: '123456' },
  { username: 'auditor', password: '123456' },
]

function doLogin(username, password) {
  errorMessage.value = ''

  const matched = accounts.some(
    (account) => account.username === username.trim() && account.password === password
  )
  if (matched) {
    localStorage.setItem('wms_logged_in', 'true')
    localStorage.setItem('wms_user', username.trim())
    router.push('/index')
    return
  }

  errorMessage.value = '用户名或密码错误'
}

function login() {
  doLogin(form.username, form.password)
}

// 一键登录：自动填入默认账号并登录
function quickLogin() {
  form.username = QUICK_ACCOUNT.username
  form.password = QUICK_ACCOUNT.password
  doLogin(form.username, form.password)
}
</script>

<template>
  <main class="login-shell">
    <section class="login-card" aria-labelledby="login-title">
      <div class="login-heading">
        <h1 id="login-title">欢迎回来</h1>
        <p>请输入您的登录信息</p>
      </div>

      <form class="login-form" @submit.prevent="login">
        <label class="field-label" for="username">用户名</label>
        <div class="input-wrap">
          <svg class="input-icon" viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="8" r="4" />
            <path d="M4 21a8 8 0 0 1 16 0" />
          </svg>
          <input
            id="username"
            v-model="form.username"
            type="text"
            placeholder="请输入用户名"
            autocomplete="username"
            autofocus
          />
        </div>

        <label class="field-label" for="password">密码</label>
        <div class="input-wrap">
          <svg class="input-icon" viewBox="0 0 24 24" aria-hidden="true">
            <rect x="4" y="10" width="16" height="11" rx="2" />
            <path d="M8 10V7a4 4 0 0 1 8 0v3" />
          </svg>
          <input
            id="password"
            v-model="form.password"
            :type="showPassword ? 'text' : 'password'"
            placeholder="请输入密码"
            autocomplete="current-password"
          />
          <button
            class="password-toggle"
            type="button"
            :title="showPassword ? '隐藏密码' : '显示密码'"
            :aria-label="showPassword ? '隐藏密码' : '显示密码'"
            @click="showPassword = !showPassword"
          >
            <svg v-if="showPassword" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z" />
              <circle cx="12" cy="12" r="2.5" />
            </svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true">
              <path d="m3 3 18 18M10.6 6.1A10.8 10.8 0 0 1 12 6c6.5 0 10 6 10 6a18 18 0 0 1-2.2 2.8M6.2 6.2C3.4 8 2 12 2 12s3.5 6 10 6a10.7 10.7 0 0 0 5.8-1.8M9.9 9.9a3 3 0 0 0 4.2 4.2" />
            </svg>
          </button>
        </div>

        <p class="login-error" aria-live="polite">{{ errorMessage }}</p>
        <button class="login-button" type="submit">登&nbsp;&nbsp;录</button>
        <div class="quick-login-divider"><span>或使用默认账号</span></div>
        <button class="quick-login-button" type="button" @click="quickLogin">
          一键登录（xiaoming）
        </button>
      </form>

      <p class="register-tip">还没有账户？ <a href="#" @click.prevent>立即注册 →</a></p>
    </section>
  </main>
</template>

<style scoped>
.login-shell {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding: 40px 11vw 90px 32px;
  box-sizing: border-box;
  background:
    radial-gradient(circle at 22% 20%, rgba(255, 255, 255, 0.94), transparent 42%),
    linear-gradient(125deg, #f8fcfd 8%, #edf6f8 58%, #dfeef3 100%);
}

.login-card {
  width: min(460px, 100%);
  padding: 54px 48px 38px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 18px 55px rgba(44, 84, 105, 0.09);
  box-sizing: border-box;
}

.login-heading {
  margin-bottom: 44px;
  text-align: center;
}

.login-heading h1 {
  margin: 0 0 14px;
  color: #111c2c;
  font-size: 30px;
  line-height: 1.3;
}

.login-heading p {
  margin: 0;
  color: #9aa3ad;
  font-size: 15px;
}

.login-form {
  display: flex;
  flex-direction: column;
}

.field-label {
  margin: 0 0 12px;
  color: #263446;
  font-size: 15px;
  font-weight: 600;
}

.input-wrap {
  position: relative;
  display: flex;
  align-items: center;
  margin-bottom: 26px;
}

.input-wrap input {
  width: 100%;
  height: 54px;
  padding: 0 46px;
  border: 1px solid #dce5eb;
  border-radius: 12px;
  outline: none;
  background: #f8fbfd;
  color: #263446;
  font-size: 15px;
  box-sizing: border-box;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.input-wrap input:focus {
  border-color: #18b7d5;
  box-shadow: 0 0 0 3px rgba(24, 183, 213, 0.1);
}

.input-wrap input::placeholder {
  color: #a4afb9;
}

.input-icon {
  position: absolute;
  left: 16px;
  width: 20px;
  height: 20px;
  fill: none;
  stroke: #a6b0ba;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
  pointer-events: none;
}

.password-toggle {
  position: absolute;
  right: 13px;
  display: grid;
  width: 30px;
  height: 30px;
  padding: 4px;
  border: 0;
  background: transparent;
  color: #9aa6b1;
  cursor: pointer;
}

.password-toggle svg {
  width: 100%;
  height: 100%;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

.login-error {
  min-height: 20px;
  margin: -12px 0 8px;
  color: #e15252;
  font-size: 13px;
}

.login-button {
  height: 54px;
  border: 0;
  border-radius: 12px;
  background: linear-gradient(100deg, #08a9dc, #14b8c9);
  box-shadow: 0 8px 18px rgba(5, 176, 207, 0.18);
  color: white;
  font-size: 17px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.2s, filter 0.2s;
}

.login-button:hover {
  filter: brightness(1.04);
  transform: translateY(-1px);
}

.quick-login-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 22px 0 14px;
  color: #a4afb9;
  font-size: 13px;
}

.quick-login-divider::before,
.quick-login-divider::after {
  flex: 1;
  height: 1px;
  background: #e6edf1;
  content: '';
}

.quick-login-button {
  height: 48px;
  border: 1px solid #08a9dc;
  border-radius: 12px;
  background: #fff;
  color: #08a9dc;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s, color 0.2s;
}

.quick-login-button:hover {
  background: #08a9dc;
  color: #fff;
}

.register-tip {
  margin: 32px 0 0;
  color: #9ca6af;
  font-size: 14px;
  text-align: center;
}

.register-tip a {
  margin-left: 8px;
  color: #08aeca;
  font-weight: 600;
  text-decoration: none;
}

@media (max-width: 700px) {
  .login-shell {
    justify-content: center;
    padding: 24px;
  }

  .login-card {
    padding: 40px 28px 30px;
  }
}
</style>
