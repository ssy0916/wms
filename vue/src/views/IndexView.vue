<script setup>
import AdminHeader from '../components/AdminHeader.vue'
</script>

<template>
  <div class="admin-page">
    <AdminHeader active="home" />
    <main class="page-content">
      <div class="breadcrumb">首页</div>
      <section class="content-card">这里是后台首页</section>
    </main>
  </div>
</template>

<style scoped>
.admin-page {
  min-height: 100vh;
  background: #f5f8fa;
}

.page-content {
  padding: 14px 16px 20px;
}

.breadcrumb {
  margin-bottom: 12px;
  color: #697786;
  font-size: 13px;
}

.content-card {
  min-height: calc(100vh - 118px);
  padding: 16px;
  border-radius: 8px;
  background: white;
  box-shadow: 0 2px 10px rgba(43, 68, 84, 0.035);
  color: #344353;
  font-size: 15px;
}
</style>
