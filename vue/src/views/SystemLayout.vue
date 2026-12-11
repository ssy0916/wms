<script setup>
import { useRoute } from 'vue-router'

import AdminHeader from '../components/AdminHeader.vue'
import SystemIcon from '../components/SystemIcon.vue'

const route = useRoute()
</script>

<template>
  <div class="system-page">
    <AdminHeader active="system" />
    <div class="system-body">
      <aside class="sidebar">
        <router-link class="side-item" to="/system/users">
          <SystemIcon name="user" />
          用户管理
        </router-link>
        <router-link class="side-item" to="/system/roles">
          <SystemIcon name="role" />
          角色管理
        </router-link>
        <router-link class="side-item" to="/system/menu">
          <SystemIcon name="menu" />
          菜单管理
        </router-link>
      </aside>

      <main class="system-main">
        <div class="breadcrumb">
          <router-link to="/index">首页</router-link>
          <span>/</span>
          <span>系统管理</span>
          <span>/</span>
          <strong>{{ route.meta.title }}</strong>
        </div>
        <section class="content-panel">
          <router-view />
        </section>
      </main>
    </div>
  </div>
</template>

<style scoped>
.system-page {
  min-height: 100vh;
  background: #f5f8fa;
}

.system-body {
  display: flex;
  min-height: calc(100vh - 64px);
}

.sidebar {
  width: 230px;
  flex-shrink: 0;
  padding: 12px 8px;
  border-right: 1px solid #edf1f3;
  background: white;
}

.side-item {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 48px;
  padding: 0 18px;
  border-radius: 5px;
  color: #425263;
  font-size: 14px;
  text-decoration: none;
}

.side-item:nth-child(1) {
  color: #2ca98c;
}

.side-item:nth-child(2) {
  color: #c68a54;
}

.side-item:nth-child(3) {
  color: #c7a24a;
}

.side-item.router-link-active {
  background: #edf7fc;
  color: #269dd1;
  font-weight: 600;
}

.system-main {
  min-width: 0;
  flex: 1;
  padding: 14px 16px 22px;
}

.breadcrumb {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 0 13px 4px;
  color: #a2abb4;
  font-size: 12px;
}

.breadcrumb a {
  color: #929da7;
  text-decoration: none;
}

.breadcrumb strong {
  color: #465463;
  font-weight: 600;
}

.content-panel {
  padding: 20px;
  border-radius: 10px;
  background: white;
  box-shadow: 0 2px 10px rgba(43, 68, 84, 0.035);
}

@media (max-width: 760px) {
  .sidebar {
    width: 150px;
    padding-inline: 5px;
  }

  .side-item {
    padding-inline: 10px;
  }

  .system-main {
    padding-inline: 10px;
  }

  .content-panel {
    padding: 12px;
  }
}
</style>
