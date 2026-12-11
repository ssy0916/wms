<script setup>
import { computed, ref } from 'vue'

const searchInput = ref('')
const keyword = ref('')
const selectedRow = ref(false)
const selectedAll = ref(false)
const users = [
  { id: 1, username: 'admin', gender: '男', role: 'admin' },
  { id: 2, username: 'xiaoming', gender: '男', role: 'user' },
  { id: 3, username: 'warehouse_admin', gender: '男', role: 'warehouse_admin' },
  { id: 4, username: 'auditor', gender: '男', role: 'auditor' },
]

const filteredUsers = computed(() => {
  const value = keyword.value.trim().toLowerCase()
  return value ? users.filter((user) => user.username.toLowerCase().includes(value)) : users
})

const hasSelection = computed(() => selectedAll.value || selectedRow.value)

function search() {
  keyword.value = searchInput.value
  selectedAll.value = false
  selectedRow.value = false
}

function reset() {
  searchInput.value = ''
  keyword.value = ''
  selectedAll.value = false
  selectedRow.value = false
}

function toggleAll() {
  selectedRow.value = selectedAll.value && filteredUsers.value.length > 0
}
</script>

<template>
  <div class="user-page">
    <form class="search-bar" @submit.prevent="search">
      <label for="user-keyword">用户名称</label>
      <input id="user-keyword" v-model="searchInput" placeholder="请输入用户名称" />
      <button class="button primary" type="submit">
        <span aria-hidden="true">⌕</span> 搜索
      </button>
      <button class="button" type="button" @click="reset">
        <span aria-hidden="true">↻</span> 重置
      </button>
    </form>

    <div class="toolbar">
      <button class="button add-button" type="button">＋ 新增</button>
      <button class="button" type="button" :disabled="!hasSelection">▱ 修改</button>
      <button class="button" type="button" :disabled="!hasSelection">♢ 删除</button>
    </div>

    <div class="table-scroll">
      <table class="data-table">
        <colgroup>
          <col class="select-col" />
          <col />
          <col />
          <col />
          <col />
          <col />
          <col class="action-col" />
        </colgroup>
        <thead>
          <tr>
            <th><input v-model="selectedAll" type="checkbox" aria-label="全选" @change="toggleAll" /></th>
            <th>用户编号</th>
            <th>用户名</th>
            <th>性别</th>
            <th>用户头像</th>
            <th>对应角色</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="user in filteredUsers" :key="user.id">
            <td><input v-model="selectedRow" type="checkbox" :aria-label="`选择 ${user.username}`" /></td>
            <td>{{ user.id }}</td>
            <td>{{ user.username }}</td>
            <td>{{ user.gender }}</td>
            <td>
              <span class="user-avatar" aria-label="默认头像">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="8" r="4" />
                  <path d="M4 21a8 8 0 0 1 16 0" />
                </svg>
              </span>
            </td>
            <td>{{ user.role }}</td>
            <td class="row-actions"><button type="button">修改</button><button class="delete" type="button">删除</button></td>
          </tr>
          <tr v-if="filteredUsers.length === 0">
            <td class="empty" colspan="7">暂无数据</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="pagination">
      <span>共 {{ filteredUsers.length }} 条</span>
      <select aria-label="每页条数"><option>10条/页</option></select>
      <button class="page-arrow" type="button" disabled>‹</button>
      <button class="page-number" type="button">1</button>
      <button class="page-arrow" type="button" disabled>›</button>
      <span>前往</span>
      <input class="page-input" aria-label="页码" />
      <span>页</span>
    </div>
  </div>
</template>

<style scoped>
.search-bar,
.toolbar,
.pagination {
  display: flex;
  align-items: center;
}

.search-bar {
  gap: 12px;
  margin-bottom: 14px;
}

.search-bar label {
  color: #445362;
  font-size: 14px;
}

.search-bar input {
  width: 220px;
  height: 36px;
  padding: 0 13px;
  border: 1px solid #dfe6ea;
  border-radius: 6px;
  outline: none;
  color: #425263;
  font-size: 13px;
}

.search-bar input:focus {
  border-color: #43abe0;
}

.button {
  height: 34px;
  padding: 0 15px;
  border: 1px solid #e0e6ea;
  border-radius: 6px;
  background: white;
  color: #5d6b78;
  font-size: 13px;
  cursor: pointer;
}

.button.primary {
  border-color: #3da9e5;
  background: #3da9e5;
  color: white;
}

.button:disabled {
  color: #c2c8ce;
  cursor: default;
}

.toolbar {
  gap: 10px;
  margin-bottom: 12px;
}

.add-button {
  border-color: #55add9;
  color: #36a3d8;
}

.table-scroll {
  overflow-x: auto;
}

.data-table {
  width: 100%;
  min-width: 800px;
  border: 1px solid #e8edef;
  border-radius: 8px;
  border-spacing: 0;
  overflow: hidden;
  color: #43515f;
  font-size: 13px;
  text-align: center;
}

.data-table th {
  height: 44px;
  background: #fafcfb;
  color: #64717d;
  font-weight: 500;
}

.data-table td {
  height: 58px;
  background: white;
}

.data-table input[type='checkbox'] {
  width: 15px;
  height: 15px;
  accent-color: #3ca9e4;
}

.select-col {
  width: 55px;
}

.action-col {
  width: 110px;
}

.user-avatar {
  display: inline-grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 50%;
  background: #e5f8ed;
  color: #45bb7e;
}

.user-avatar svg {
  width: 33px;
  height: 33px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
}

.row-actions {
  white-space: nowrap;
}

.row-actions button {
  padding: 3px 5px;
  border: 0;
  background: transparent;
  color: #36a4dc;
  font-size: 12px;
  cursor: pointer;
}

.row-actions .delete {
  color: #ef6370;
}

.empty {
  color: #9ba6af;
}

.pagination {
  justify-content: flex-end;
  gap: 10px;
  margin-top: 24px;
  color: #7a8792;
  font-size: 12px;
}

.pagination select {
  height: 32px;
  border: 1px solid #dfe5e9;
  border-radius: 4px;
  background: white;
  color: #5d6b78;
}

.page-arrow {
  border: 0;
  background: transparent;
  color: #b7c0c7;
}

.page-number {
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: 4px;
  background: #3ca9e5;
  color: white;
}

.page-input {
  width: 36px;
  height: 30px;
  border: 1px solid #e1e6e9;
  border-radius: 3px;
  outline: none;
  text-align: center;
}

@media (max-width: 650px) {
  .search-bar {
    flex-wrap: wrap;
  }

  .pagination {
    flex-wrap: wrap;
  }
}
</style>
