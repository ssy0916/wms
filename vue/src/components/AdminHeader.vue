<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { getUserInfo, removeToken } from '@/utils/auth'

const userInfo = getUserInfo()
const displayName = computed(() => userInfo.userName || '用户')

defineProps({
  active: {
    type: String,
    default: 'home',
  },
})

const router = useRouter()

function logout() {
  removeToken()
  router.push('/login')
}
</script>

<template>
  <header class="topbar">
    <div class="brand">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 21V9l9-6 9 6v12" />
          <path d="M2 21h20" />
          <path d="M7 21v-8h10v8" />
          <path d="M7 15h10M7 18h10" />
        </svg>
      </span>
      <span class="brand-name">智能WMS仓储系统</span>
    </div>

    <nav class="top-nav" aria-label="后台导航">
      <router-link class="nav-item" :class="{ active: active === 'home' }" to="/index">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="m3 11 9-8 9 8M5 10v10h14V10M9 20v-6h6v6" />
        </svg>
        首页
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'supplier' }" to="/wms/supplier">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 7h18v13H3zM7 7V4h10v3M8 12h8M8 16h5" />
        </svg>
        供应商管理
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'customer' }" to="/wms/customer">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2" />
        </svg>
        客户管理
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'goods' }" to="/wms/goods">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="m4 7 8-4 8 4-8 4-8-4zM4 7v10l8 4 8-4V7M12 11v10" />
        </svg>
        商品管理
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'category' }" to="/wms/category">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 5h7v7H4zM13 5h7v7h-7zM4 14h7v7H4zM13 14h7v7h-7z" />
        </svg>
        商品分类
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'warehouse' }" to="/wms/warehouse">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="m3 10 9-6 9 6M5 9v11h14V9M8 20v-7h8v7M8 9h.01M12 9h.01M16 9h.01" />
        </svg>
        仓库管理
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'stockIn' }" to="/wms/stockIn">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 7h18v13H3zM7 7V4h10v3M8 12h8M8 16h5M12 12v4m-2-2h4" />
        </svg>
        入库单
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'stockOut' }" to="/wms/stockOut">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 7h18v13H3zM7 7V4h10v3M8 12h8M8 16h5m3-3 2 2-2 2" />
        </svg>
        出库单
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'inventory' }" to="/wms/inventory">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 8h16v11H4zM4 8l2-4h12l2 4M9 12h6M9 16h6" />
        </svg>
        库存查询
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'stockFreeze' }" to="/wms/stockFreeze">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3v11m0 0 4-4m-4 4-4-4" />
          <path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" />
        </svg>
        库存冻结
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'dashboard' }" to="/wms/dashboard">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
        </svg>
        数据统计
      </router-link>
      <router-link class="nav-item" :class="{ active: active === 'system' }" to="/system/users">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <circle cx="12" cy="12" r="3" />
          <path d="M12 3v3M12 18v3M3 12h3M18 12h3" />
        </svg>
        系统管理
      </router-link>
    </nav>

    <div class="account-area">
      <span class="welcome">您好: {{ displayName }}</span>
      <button class="logout-button" type="button" @click="logout">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M10 4H4v16h6M14 8l4 4-4 4M8 12h10" />
        </svg>
        退出登录
      </button>
      <span class="avatar" :title="displayName">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21a8 8 0 0 1 16 0" />
        </svg>
      </span>
    </div>
  </header>
</template>

<style scoped>
.topbar {
  height: 64px;
  display: flex;
  align-items: center;
  padding: 0 24px;
  border-bottom: 1px solid #e7edf0;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 2px 9px rgba(46, 74, 91, 0.04);
}

.brand {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.brand-mark {
  display: grid;
  width: 34px;
  height: 38px;
  place-items: center;
  border-radius: 8px;
  background: linear-gradient(145deg, #e9f8ff, #c9e9fa);
  color: #49a8db;
  font-size: 18px;
  font-weight: 700;
}

.brand-mark svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.9;
}

.brand-name {
  margin-left: 10px;
  color: #5db5e8;
  font-size: 22px;
  font-weight: 700;
  white-space: nowrap;
}

.top-nav {
  height: 100%;
  display: flex;
  align-items: center;
  gap: 14px;
  margin-left: 52px;
}

.nav-item {
  height: 38px;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 0 18px;
  border-radius: 6px;
  color: #46586b;
  font-size: 14px;
  text-decoration: none;
  white-space: nowrap;
}

.nav-item svg,
.logout-button svg {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.nav-item.active {
  background: linear-gradient(110deg, #43b9f1, #4b9bea);
  box-shadow: 0 5px 12px rgba(55, 155, 227, 0.2);
  color: white;
}

.account-area {
  display: flex;
  align-items: center;
  gap: 22px;
  margin-left: auto;
}

.welcome {
  color: #7c8792;
  font-size: 13px;
}

.logout-button {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px 0;
  border: 0;
  background: transparent;
  color: #596775;
  font-size: 13px;
  cursor: pointer;
}

.logout-button svg {
  color: #e05e69;
}

.avatar {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 2px solid white;
  border-radius: 50%;
  background: #e3f7ef;
  box-shadow: 0 0 0 1px #b8dfd1;
  color: #47b98a;
}

.avatar svg {
  width: 25px;
  height: 25px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-width: 1.7;
}

@media (max-width: 760px) {
  .topbar {
    height: auto;
    flex-wrap: wrap;
    gap: 12px;
    padding: 12px 16px;
  }

  .top-nav {
    order: 3;
    width: 100%;
    margin-left: 0;
  }

  .account-area {
    gap: 10px;
  }

  .welcome {
    display: none;
  }
}
</style>
