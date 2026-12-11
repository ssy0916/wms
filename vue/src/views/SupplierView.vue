<script setup>
import { computed, onMounted, reactive, ref } from 'vue'

import AdminHeader from '../components/AdminHeader.vue'
import { exportSupplier, importSupplier, selectSupplierList } from '../api/supplier'

const loading = ref(false)
const downloadLoading = ref(false)
const importLoading = ref(false)
const fileInput = ref(null)
const supplierList = ref([])
const total = ref(0)
const queryParams = reactive({
  pageNum: 1,
  pageSize: 10,
  supplierCode: '',
  supplierName: '',
  status: '',
})

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / queryParams.pageSize)))

async function getList() {
  loading.value = true
  try {
    const response = await selectSupplierList(queryParams)
    supplierList.value = response.data.rows || []
    total.value = response.data.total || 0
  } catch (error) {
    console.error('查询供应商列表失败', error)
    alert('查询供应商列表失败')
  } finally {
    loading.value = false
  }
}

function handleQuery() {
  queryParams.pageNum = 1
  getList()
}

function resetQuery() {
  queryParams.supplierCode = ''
  queryParams.supplierName = ''
  queryParams.status = ''
  handleQuery()
}

function changePage(pageNum) {
  if (pageNum < 1 || pageNum > totalPages.value) return
  queryParams.pageNum = pageNum
  getList()
}

function triggerImport() {
  if (!importLoading.value) {
    fileInput.value?.click()
  }
}

async function handleFileChange(event) {
  const file = event.target.files[0]
  if (!file) return
  if (!/\.(xlsx|xls)$/i.test(file.name)) {
    alert('请选择 .xlsx 或 .xls 格式的 Excel 文件')
    event.target.value = ''
    return
  }

  importLoading.value = true
  try {
    const response = await importSupplier(file)
    if (response.data.code !== 200) {
      throw new Error(response.data.msg || '导入失败')
    }
    alert(response.data.msg || '导入完成')
    await getList()
  } catch (error) {
    console.error('导入供应商失败', error)
    alert(error.response?.data?.msg || error.message || '导入供应商失败，请稍后重试')
  } finally {
    importLoading.value = false
    event.target.value = ''
  }
}

async function handleExport() {
  downloadLoading.value = true
  try {
    const response = await exportSupplier({
      supplierCode: queryParams.supplierCode,
      supplierName: queryParams.supplierName,
      status: queryParams.status,
    })
    const blob = new Blob([response.data], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '供应商数据.xlsx'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  } catch (error) {
    console.error('导出供应商失败', error)
    alert('导出供应商失败，请稍后重试')
  } finally {
    downloadLoading.value = false
  }
}

onMounted(getList)
</script>

<template>
  <div class="supplier-page">
    <AdminHeader active="supplier" />
    <main class="page-content">
      <div class="breadcrumb">基础数据 / 供应商管理</div>
      <section class="content-card">
        <form class="search-bar" @submit.prevent="handleQuery">
          <input v-model.trim="queryParams.supplierCode" placeholder="供应商编码" />
          <input v-model.trim="queryParams.supplierName" placeholder="供应商名称" />
          <select v-model="queryParams.status" aria-label="供应商状态">
            <option value="">全部状态</option>
            <option :value="1">启用</option>
            <option :value="0">停用</option>
          </select>
          <button class="button primary" type="submit">搜索</button>
          <button class="button" type="button" @click="resetQuery">重置</button>
        </form>

        <div class="toolbar">
          <input ref="fileInput" class="file-input" type="file" accept=".xlsx,.xls" @change="handleFileChange" />
          <button class="button import-button" type="button" :disabled="importLoading" @click="triggerImport">
            <span v-if="importLoading" class="spinner" aria-hidden="true"></span>
            <span v-else aria-hidden="true">⇧</span>
            {{ importLoading ? '导入中...' : '导入' }}
          </button>
          <button class="button export-button" type="button" :disabled="downloadLoading" @click="handleExport">
            <span v-if="downloadLoading" class="spinner" aria-hidden="true"></span>
            <span v-else aria-hidden="true">⇩</span>
            {{ downloadLoading ? '导出中...' : '导出' }}
          </button>
          <span class="import-tip">必填：供应商编码、供应商名称；状态填写“启用”或“停用”</span>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>供应商编码</th>
                <th>供应商名称</th>
                <th>联系人</th>
                <th>联系电话</th>
                <th>地址</th>
                <th>状态</th>
                <th>备注</th>
                <th>创建时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in supplierList" :key="item.supplierId">
                <td>{{ item.supplierCode }}</td>
                <td>{{ item.supplierName }}</td>
                <td>{{ item.contact || '-' }}</td>
                <td>{{ item.phone || '-' }}</td>
                <td>{{ item.address || '-' }}</td>
                <td>
                  <span class="status" :class="{ disabled: item.status === 0 }">
                    {{ item.status === 1 ? '启用' : '停用' }}
                  </span>
                </td>
                <td>{{ item.remark || '-' }}</td>
                <td>{{ item.createTime || '-' }}</td>
              </tr>
              <tr v-if="!loading && supplierList.length === 0">
                <td class="empty" colspan="8">暂无数据</td>
              </tr>
            </tbody>
          </table>
          <div v-if="loading" class="loading">加载中...</div>
        </div>

        <div class="pagination">
          <span>共 {{ total }} 条</span>
          <select v-model.number="queryParams.pageSize" aria-label="每页条数" @change="handleQuery">
            <option :value="10">10 条/页</option>
            <option :value="20">20 条/页</option>
            <option :value="50">50 条/页</option>
          </select>
          <button class="button" type="button" :disabled="queryParams.pageNum <= 1" @click="changePage(queryParams.pageNum - 1)">上一页</button>
          <span>{{ queryParams.pageNum }} / {{ totalPages }}</span>
          <button class="button" type="button" :disabled="queryParams.pageNum >= totalPages" @click="changePage(queryParams.pageNum + 1)">下一页</button>
        </div>
      </section>
    </main>
  </div>
</template>

<style scoped>
.supplier-page {
  min-height: 100vh;
  background: #f5f8fa;
}

.page-content {
  padding: 16px;
}

.breadcrumb {
  margin-bottom: 12px;
  color: #7b8894;
  font-size: 13px;
}

.content-card {
  padding: 20px;
  border-radius: 10px;
  background: white;
  box-shadow: 0 2px 10px rgba(43, 68, 84, 0.035);
}

.search-bar,
.toolbar,
.pagination {
  display: flex;
  align-items: center;
  gap: 10px;
}

.search-bar {
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.search-bar input,
.search-bar select,
.pagination select {
  height: 36px;
  padding: 0 12px;
  border: 1px solid #dfe6ea;
  border-radius: 6px;
  background: white;
  color: #425263;
  outline: none;
}

.search-bar input:focus,
.search-bar select:focus {
  border-color: #43abe0;
}

.button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 15px;
  border: 1px solid #dfe6ea;
  border-radius: 6px;
  background: white;
  color: #536474;
  cursor: pointer;
}

.button.primary,
.export-button {
  border-color: #3da9e5;
  background: #3da9e5;
  color: white;
}

.import-button {
  border-color: #45b98a;
  color: #31a272;
}

.file-input {
  display: none;
}

.import-tip {
  color: #929da7;
  font-size: 12px;
}

.button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.toolbar {
  margin-bottom: 12px;
}

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.45);
  border-top-color: white;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

.import-button .spinner {
  border-color: rgba(49, 162, 114, 0.25);
  border-top-color: #31a272;
}

.table-wrap {
  position: relative;
  overflow-x: auto;
  min-height: 120px;
  border: 1px solid #edf1f3;
  border-radius: 8px;
}

table {
  width: 100%;
  border-collapse: collapse;
  color: #536474;
  font-size: 13px;
  white-space: nowrap;
}

th,
td {
  padding: 12px;
  border-bottom: 1px solid #edf1f3;
  text-align: left;
}

th {
  background: #f8fafb;
  color: #647383;
  font-weight: 600;
}

.status {
  padding: 3px 9px;
  border-radius: 10px;
  background: #e8f7ef;
  color: #31a272;
}

.status.disabled {
  background: #f2f3f5;
  color: #8b949e;
}

.empty,
.loading {
  padding: 36px;
  color: #9aa5af;
  text-align: center;
}

.loading {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgba(255, 255, 255, 0.7);
}

.pagination {
  justify-content: flex-end;
  margin-top: 16px;
  color: #7a8792;
  font-size: 13px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
