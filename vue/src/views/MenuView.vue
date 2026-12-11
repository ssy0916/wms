<script setup>
import { computed, onMounted, reactive, ref } from 'vue'

import SystemIcon from '../components/SystemIcon.vue'
import {
  selectMenuList, selectMenuByMenuId, selectParentMenuList,
  insertMenu, updateMenu, deleteMenuByMenuId,
} from '../api/system/menu'

const searchInput = ref('')
const keyword = ref('')
const menuList = ref([])
const parentOptions = ref([])
const loading = ref(false)

// 弹窗状态
const dialogOpen = ref(false)
const editing = ref(false)
const submitting = ref(false)
const form = reactive({
  menuId: null,
  parentId: 0,
  menuName: '',
  menuSort: 1,
  path: '',
  component: '',
  menuType: 'M',
  icon: 'menu',
})
const tip = ref('')

// 将平铺列表按 parentId 递归组装成树，并按 menuSort 排序
function buildTree(rows) {
  const map = new Map()
  rows.forEach((r) => map.set(r.menuId, { ...r, children: [] }))
  const roots = []
  map.forEach((node) => {
    if (node.parentId && map.has(node.parentId)) {
      map.get(node.parentId).children.push(node)
    } else {
      roots.push(node)
    }
  })
  const sort = (nodes) => {
    nodes.sort((a, b) => (a.menuSort ?? 0) - (b.menuSort ?? 0) || (a.menuId - b.menuId))
    nodes.forEach((n) => sort(n.children))
  }
  sort(roots)
  return roots
}

// 树拍平为带层级的展示行
function flatten(nodes, level = 0, out = []) {
  nodes.forEach((node) => {
    out.push({ ...node, level, parent: node.children && node.children.length > 0 })
    flatten(node.children || [], level + 1, out)
  })
  return out
}

const allRows = computed(() => flatten(buildTree(menuList.value)))
const filteredMenus = computed(() => {
  const value = keyword.value.trim().toLowerCase()
  if (!value) return allRows.value
  return allRows.value.filter((menu) => (menu.menuName || '').toLowerCase().includes(value))
})

function showTip(msg) {
  tip.value = msg
  window.setTimeout(() => { if (tip.value === msg) tip.value = '' }, 2500)
}

function loadMenus() {
  loading.value = true
  selectMenuList().then((res) => {
    const payload = res.data || res
    menuList.value = payload.data || []
  }).finally(() => { loading.value = false })
}

function loadParents() {
  selectParentMenuList().then((res) => {
    const payload = res.data || res
    parentOptions.value = payload.data || []
  })
}

function search() {
  keyword.value = searchInput.value
}

function reset() {
  searchInput.value = ''
  keyword.value = ''
}

function resetForm() {
  Object.assign(form, {
    menuId: null, parentId: 0, menuName: '', menuSort: 1,
    path: '', component: '', menuType: 'M', icon: 'menu',
  })
}

function openAdd() {
  editing.value = false
  resetForm()
  dialogOpen.value = true
}

function openEdit(row) {
  editing.value = true
  Object.assign(form, {
    menuId: row.menuId,
    parentId: row.parentId ?? 0,
    menuName: row.menuName || '',
    menuSort: row.menuSort ?? 1,
    path: row.path || '',
    component: row.component || '',
    menuType: row.menuType || 'C',
    icon: row.icon || 'menu',
  })
  dialogOpen.value = true
}

function submitForm() {
  if (!form.menuName || !form.menuName.trim()) {
    showTip('请输入菜单名称')
    return
  }
  submitting.value = true
  const api = editing.value ? updateMenu : insertMenu
  api({ ...form }).then((res) => {
    const payload = res.data || res
    if (payload.code && payload.code !== 200) {
      showTip(payload.msg || '操作失败')
      return
    }
    showTip(editing.value ? '修改成功' : '新增成功')
    dialogOpen.value = false
    loadMenus()
    loadParents()
  }).catch(() => {
    showTip('操作失败')
  }).finally(() => { submitting.value = false })
}

function handleDelete(row) {
  if (!window.confirm(`是否确认删除菜单「${row.menuName}」？`)) return
  deleteMenuByMenuId(row.menuId).then((res) => {
    const payload = res.data || res
    if (payload.code && payload.code !== 200) {
      showTip(payload.msg || '删除失败')
      return
    }
    showTip('删除成功')
    loadMenus()
    loadParents()
  }).catch(() => showTip('删除失败'))
}

function viewDetail(row) {
  selectMenuByMenuId(row.menuId).then((res) => {
    const payload = res.data || res
    const m = payload.data
    if (m) showTip(`「${m.menuName}」 类型:${m.menuType} 路由:${m.path || '-'} 组件:${m.component || '-'}`)
  })
}

onMounted(() => {
  loadMenus()
  loadParents()
})
</script>

<template>
  <div class="menu-page">
    <div v-if="tip" class="toast">{{ tip }}</div>

    <form class="search-bar" @submit.prevent="search">
      <label for="menu-keyword">菜单名称</label>
      <input id="menu-keyword" v-model="searchInput" placeholder="请输入菜单名称" />
      <button class="button primary" type="submit"><span aria-hidden="true">⌕</span> 搜索</button>
      <button class="button" type="button" @click="reset"><span aria-hidden="true">↻</span> 重置</button>
    </form>

    <div class="toolbar">
      <button class="button add-button" type="button" @click="openAdd">＋ 新增</button>
    </div>

    <div class="table-scroll">
      <table class="data-table">
        <colgroup>
          <col class="name-col" />
          <col class="icon-col" />
          <col class="sort-col" />
          <col />
          <col />
          <col class="action-col" />
        </colgroup>
        <thead>
          <tr>
            <th>菜单名称</th>
            <th>图标</th>
            <th>排序</th>
            <th>路由地址</th>
            <th>组件路径</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="menu in filteredMenus" :key="menu.menuId">
            <td class="menu-name" :class="{ child: menu.level === 1 }">
              <span v-if="menu.parent" class="expand-icon">⌄</span>
              {{ menu.menuName }}
              <span class="type-tag">{{ menu.menuType === 'M' ? '目录' : '菜单' }}</span>
            </td>
            <td><SystemIcon class="menu-icon" :class="`icon-${menu.icon}`" :name="menu.icon" /></td>
            <td>{{ menu.menuSort }}</td>
            <td>{{ menu.path || '-' }}</td>
            <td>{{ menu.component || '-' }}</td>
            <td class="row-actions">
              <button type="button" @click="viewDetail(menu)">详情</button>
              <button type="button" @click="openEdit(menu)">修改</button>
              <button class="delete" type="button" @click="handleDelete(menu)">删除</button>
            </td>
          </tr>
          <tr v-if="filteredMenus.length === 0">
            <td class="empty" colspan="6">{{ loading ? '加载中...' : '暂无数据' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 新增/修改弹窗 -->
    <div v-if="dialogOpen" class="modal-mask" @click.self="dialogOpen = false">
      <div class="modal">
        <div class="modal-head">
          <span>{{ editing ? '修改菜单' : '新增菜单' }}</span>
          <button class="modal-close" type="button" @click="dialogOpen = false">×</button>
        </div>
        <div class="modal-body">
          <div class="form-row">
            <label>上级菜单</label>
            <select v-model.number="form.parentId">
              <option :value="0">主层级</option>
              <option v-for="p in parentOptions" :key="p.menuId" :value="p.menuId">{{ p.menuName }}</option>
            </select>
          </div>
          <div class="form-row">
            <label>菜单类型</label>
            <div class="radio-group">
              <label><input v-model="form.menuType" type="radio" value="M" /> 目录</label>
              <label><input v-model="form.menuType" type="radio" value="C" /> 菜单</label>
            </div>
          </div>
          <div class="form-row">
            <label>菜单图标</label>
            <div class="icon-input">
              <SystemIcon class="menu-icon" :name="form.icon || 'menu'" />
              <input v-model="form.icon" placeholder="如 menu / goods / stock" />
            </div>
          </div>
          <div class="form-row">
            <label>显示排序</label>
            <input v-model.number="form.menuSort" type="number" />
          </div>
          <div class="form-row">
            <label>菜单名称</label>
            <input v-model="form.menuName" placeholder="请输入菜单名称" />
          </div>
          <div class="form-row">
            <label>路由地址</label>
            <input v-model="form.path" placeholder="如 stock / stockin" />
          </div>
          <div class="form-row">
            <label>组件路径</label>
            <input v-model="form.component" placeholder="如 wms/stockIn/index" />
          </div>
        </div>
        <div class="modal-foot">
          <button class="button primary" type="button" :disabled="submitting" @click="submitForm">{{ submitting ? '保存中...' : '保存' }}</button>
          <button class="button" type="button" @click="dialogOpen = false">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.menu-page {
  position: relative;
}

.toast {
  position: fixed;
  top: 76px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 2000;
  padding: 9px 18px;
  border-radius: 6px;
  background: rgba(43, 61, 81, 0.92);
  color: #fff;
  font-size: 13px;
}

.search-bar,
.toolbar {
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

.search-bar input,
.form-row input,
.form-row select {
  width: 220px;
  height: 36px;
  padding: 0 13px;
  border: 1px solid #dfe6ea;
  border-radius: 6px;
  outline: none;
  color: #425263;
  font-size: 13px;
  background: #fff;
}

.search-bar input:focus,
.form-row input:focus,
.form-row select:focus {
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
  opacity: 0.6;
  cursor: not-allowed;
}

.toolbar {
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
  min-width: 820px;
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
  height: 54px;
  border-bottom: 1px solid #edf1f3;
}

.data-table tbody tr:last-child td {
  border-bottom: 0;
}

.name-col {
  width: 30%;
}

.icon-col {
  width: 8%;
}

.sort-col {
  width: 8%;
}

.action-col {
  width: 150px;
}

.menu-name {
  padding-left: 28px;
  text-align: left;
}

.menu-name.child {
  padding-left: 54px;
}

.expand-icon {
  display: inline-block;
  margin-right: 14px;
  color: #8a98a4;
}

.type-tag {
  margin-left: 10px;
  padding: 1px 7px;
  border-radius: 4px;
  background: #eef6fb;
  color: #3a9bd2;
  font-size: 11px;
}

.menu-icon {
  width: 21px;
  height: 21px;
}

.icon-home {
  color: #ed9657;
}

.icon-system {
  color: #65a5d4;
}

.icon-user {
  color: #2ca98c;
}

.icon-role {
  color: #c68a54;
}

.icon-menu {
  color: #c7a24a;
}

.icon-goods {
  color: #ed9657;
}

.icon-warehouse {
  color: #55a6c9;
}

.icon-stock {
  color: #e08a3c;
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

/* 弹窗 */
.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 1500;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(20, 36, 51, 0.42);
}

.modal {
  width: 460px;
  max-width: calc(100vw - 32px);
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 12px 40px rgba(20, 40, 60, 0.2);
  overflow: hidden;
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 50px;
  padding: 0 20px;
  border-bottom: 1px solid #eef1f3;
  color: #35485b;
  font-size: 15px;
  font-weight: 600;
}

.modal-close {
  border: 0;
  background: transparent;
  color: #9aa6b0;
  font-size: 22px;
  line-height: 1;
  cursor: pointer;
}

.modal-body {
  padding: 14px 20px 4px;
}

.form-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 13px;
}

.form-row > label {
  width: 76px;
  flex-shrink: 0;
  color: #5b6a78;
  font-size: 13px;
  text-align: right;
}

.form-row input,
.form-row select {
  flex: 1;
  width: auto;
}

.radio-group {
  flex: 1;
  display: flex;
  gap: 22px;
  color: #425263;
  font-size: 13px;
}

.radio-group label {
  cursor: pointer;
}

.icon-input {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 10px;
  border: 1px solid #dfe6ea;
  border-radius: 6px;
}

.icon-input input {
  border: 0;
  padding-left: 0;
}

.modal-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 20px 18px;
}

@media (max-width: 650px) {
  .search-bar {
    flex-wrap: wrap;
  }
}
</style>
