<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import {
  selectGoodsList,
  selectGoodsByGoodsId,
  insertGoods,
  updateGoods,
  deleteGoodsByGoodsIds,
  importTemplate,
  importGoods,
  exportGoods
} from '@/api/goods'
import { selectCategoryList } from '@/api/category'
import { selectInventoryByGoodsId, selectLogByGoodsId } from '@/api/wms/inventory'
import Pagination from '@/components/Pagination/index.vue'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'

const goodsList = ref([])
const categoryOptions = ref([])
const total = ref(0)
const loading = ref(false)
const query = reactive({
  pageNum: 1,
  pageSize: 10,
  goodsCode: '',
  goodsName: '',
  categoryId: ''
})

const ids = ref([])
const selectedIds = reactive(new Set())
const single = computed(() => ids.value.length !== 1)
const multiple = computed(() => ids.value.length === 0)
const isAllSelected = computed(() => goodsList.value.length > 0 && selectedIds.size === goodsList.value.length)

// 库存组件：库存分布明细 + 库存流水分页
const stockOpen = ref(false)
const stockGoods = ref(null)
const inventoryList = ref([])
const logQuery = reactive({ pageNum: 1, pageSize: 10, goodsId: null })
const logList = ref([])
const logTotal = ref(0)

const open = ref(false)
const title = ref('')
const submitting = ref(false)
const form = reactive({
  goodsId: null,
  goodsCode: '',
  goodsName: '',
  categoryId: '',
  spec: '',
  unit: '',
  minStock: 0,
  maxStock: null,
  remark: ''
})
const errors = reactive({
  goodsCode: '',
  goodsName: '',
  categoryId: '',
  minStock: '',
  maxStock: ''
})

const fileInput = ref(null)
const downloadLoading = ref(false)
const templateLoading = ref(false)
const importLoading = ref(false)
const categorySelectOpen = ref(false)

// 将后端返回的平铺分类组装成树，用于商品表单的层级分类选择器。
const categoryTree = computed(() => {
  const nodes = categoryOptions.value.map(item => ({ ...item, children: [] }))
  const nodeMap = new Map(nodes.map(item => [item.categoryId, item]))
  const roots = []
  nodes.forEach(item => {
    const parent = nodeMap.get(item.parentId)
    if (parent && item.parentId !== 0 && item.categoryId !== item.parentId) {
      parent.children.push(item)
    } else {
      roots.push(item)
    }
  })
  return roots
})

const categorySelectOptions = computed(() => {
  const result = []
  const flatten = (nodes, level) => {
    nodes.forEach(node => {
      result.push({ ...node, level })
      if (node.children.length) flatten(node.children, level + 1)
    })
  }
  flatten(categoryTree.value, 0)
  return result
})

const findNodeName = (nodes, id) => {
  for (const node of nodes) {
    if (node.categoryId === id) return node.categoryName
    if (node.children?.length) {
      const found = findNodeName(node.children, id)
      if (found) return found
    }
  }
  return ''
}

const selectedCategoryName = computed(() => (
  form.categoryId ? findNodeName(categoryTree.value, form.categoryId) : ''
))

function selectCategory(categoryId) {
  form.categoryId = categoryId
  errors.categoryId = ''
  categorySelectOpen.value = false
}

function assertSuccess(response, fallback = '操作失败') {
  const data = response?.data ?? response
  if (data && typeof data === 'object' && data.code !== undefined && Number(data.code) !== 200) {
    throw new Error(data.msg || fallback)
  }
  return data
}

async function showError(error, fallback) {
  const responseData = error?.response?.data
  let message = responseData?.msg || error?.message || fallback

  // 下载接口的请求异常也可能以 Blob 形式返回业务错误信息。
  if (responseData instanceof Blob && responseData.type.includes('json')) {
    try {
      const data = JSON.parse(await responseData.text())
      message = data.msg || message
    } catch {
      // 无法解析时使用默认错误信息。
    }
  }
  ElMessage.error(message)
}

async function downloadBlob(response, filename) {
  const data = response?.data ?? response
  if (!(data instanceof Blob)) {
    assertSuccess(response, '下载失败')
    throw new Error('下载失败，服务器未返回文件')
  }

  // HTTP 200 也可能返回 JSON 业务错误，下载前需识别。
  const isJson = data.type.includes('json') || (await data.slice(0, 1).text()) === '{'
  if (isJson) {
    let result
    try {
      result = JSON.parse(await data.text())
    } catch {
      throw new Error('下载失败，文件格式不正确')
    }
    throw new Error(result.msg || '下载失败')
  }

  const blob = new Blob([data], {
    type: data.type || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function syncSelected() {
  ids.value = [...selectedIds]
}

function toggleRow(id) {
  if (selectedIds.has(id)) selectedIds.delete(id)
  else selectedIds.add(id)
  syncSelected()
}

function toggleSelectAll() {
  if (isAllSelected.value) goodsList.value.forEach(item => selectedIds.delete(item.goodsId))
  else goodsList.value.forEach(item => selectedIds.add(item.goodsId))
  syncSelected()
}

function clearSelected() {
  selectedIds.clear()
  syncSelected()
}

async function getList() {
  loading.value = true
  try {
    const data = assertSuccess(await selectGoodsList(query), '商品列表加载失败')
    const page = data.data ?? data
    goodsList.value = page.rows || page.records || (Array.isArray(page) ? page : [])
    total.value = Number(page.total ?? goodsList.value.length)
    clearSelected()
  } catch (error) {
    goodsList.value = []
    total.value = 0
    clearSelected()
    await showError(error, '商品列表加载失败')
  } finally {
    loading.value = false
  }
}

async function getCategoryOptions() {
  try {
    const data = assertSuccess(await selectCategoryList({}), '分类列表加载失败')
    const page = data.data ?? data
    categoryOptions.value = Array.isArray(page) ? page : page.records || page.rows || []
  } catch (error) {
    categoryOptions.value = []
    await showError(error, '分类列表加载失败')
  }
}

function handleQuery() {
  query.pageNum = 1
  getList()
}

function resetQuery() {
  query.goodsCode = ''
  query.goodsName = ''
  query.categoryId = ''
  handleQuery()
}

function handlePageChange({ pageNum }) {
  query.pageNum = pageNum
  getList()
}

// 打开库存组件：加载该商品的库存分布明细与库存流水
async function openStock(row) {
  stockGoods.value = row
  stockOpen.value = true
  try {
    const res = await selectInventoryByGoodsId(row.goodsId)
    const data = assertSuccess(res, '库存明细加载失败')
    inventoryList.value = (data?.data ?? data) || []
  } catch (error) {
    inventoryList.value = []
    await showError(error, '库存明细加载失败')
  }
  logQuery.goodsId = row.goodsId
  logQuery.pageNum = 1
  getLogList()
}

function getLogList() {
  selectLogByGoodsId({
    goodsId: logQuery.goodsId,
    pageNum: logQuery.pageNum,
    pageSize: logQuery.pageSize
  }).then(res => {
    const data = assertSuccess(res, '库存流水加载失败')
    const page = data?.data ?? data
    logList.value = page.rows || page.records || []
    logTotal.value = Number(page.total ?? logList.value.length)
  }).catch(error => {
    logList.value = []
    logTotal.value = 0
    showError(error, '库存流水加载失败')
  })
}

function handleLogPageChange({ pageNum, pageSize }) {
  logQuery.pageNum = pageNum
  logQuery.pageSize = pageSize
  getLogList()
}

function resetForm() {
  Object.assign(form, {
    goodsId: null,
    goodsCode: '',
    goodsName: '',
    categoryId: '',
    spec: '',
    unit: '',
    minStock: 0,
    maxStock: null,
    remark: ''
  })
  Object.keys(errors).forEach(key => { errors[key] = '' })
  categorySelectOpen.value = false
}

function handleInsert() {
  resetForm()
  title.value = '新增商品'
  open.value = true
}

async function handleUpdate(row) {
  const goodsId = row ? row.goodsId : ids.value[0]
  if (!goodsId) return
  resetForm()
  try {
    const result = assertSuccess(await selectGoodsByGoodsId(goodsId), '商品详情加载失败')
    const data = result.data ?? result
    Object.assign(form, {
      goodsId: data.goodsId,
      goodsCode: data.goodsCode || '',
      goodsName: data.goodsName || '',
      categoryId: data.categoryId ?? '',
      spec: data.spec || '',
      unit: data.unit || '',
      minStock: data.minStock ?? 0,
      maxStock: data.maxStock ?? null,
      remark: data.remark || ''
    })
    title.value = '修改商品'
    open.value = true
  } catch (error) {
    await showError(error, '商品详情加载失败')
  }
}

async function handleDelete(row) {
  const goodsIds = row ? [row.goodsId] : [...ids.value]
  if (goodsIds.length === 0) return

  try {
    await ElMessageBox.confirm('是否确认删除选中的商品?', '系统提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch {
    return
  }

  try {
    assertSuccess(await deleteGoodsByGoodsIds(goodsIds.join(',')), '删除失败')
    ElMessage.success('删除成功!')
    if (goodsList.value.length === goodsIds.length && query.pageNum > 1) {
      query.pageNum -= 1
    }
    await getList()
  } catch (error) {
    await showError(error, '删除失败')
  }
}

async function submitForm() {
  if (submitting.value) return
  Object.keys(errors).forEach(key => { errors[key] = '' })

  const goodsCode = String(form.goodsCode || '').trim()
  const goodsName = String(form.goodsName || '').trim()
  if (!goodsCode) errors.goodsCode = '商品编码不能为空'
  if (!goodsName) errors.goodsName = '商品名称不能为空'
  if (form.categoryId === '' || form.categoryId === null || form.categoryId === undefined) {
    errors.categoryId = '请选择商品分类'
  }

  const minStock = form.minStock === '' || form.minStock === null || form.minStock === undefined
    ? 0
    : Number(form.minStock)
  const hasMaxStock = form.maxStock !== '' && form.maxStock !== null && form.maxStock !== undefined
  const maxStock = hasMaxStock ? Number(form.maxStock) : null

  if (!Number.isInteger(minStock) || minStock < 0) {
    errors.minStock = '库存下限必须为不小于 0 的整数'
  }
  if (hasMaxStock && (!Number.isInteger(maxStock) || maxStock < 0)) {
    errors.maxStock = '库存上限必须为不小于 0 的整数'
  } else if (hasMaxStock && Number.isInteger(minStock) && maxStock < minStock) {
    errors.maxStock = '库存上限不能低于库存下限'
  }

  if (Object.values(errors).some(Boolean)) return

  const category = categoryOptions.value.find(item => item.categoryId === form.categoryId)
  const payload = {
    goodsId: form.goodsId,
    goodsCode,
    goodsName,
    categoryId: form.categoryId,
    categoryName: category?.categoryName || '',
    spec: form.spec.trim(),
    unit: form.unit.trim(),
    minStock,
    maxStock,
    remark: form.remark.trim()
  }

  submitting.value = true
  try {
    const request = form.goodsId ? updateGoods(payload) : insertGoods(payload)
    assertSuccess(await request, form.goodsId ? '修改失败' : '新增失败')
    ElMessage.success(form.goodsId ? '修改成功!' : '新增成功!')
    open.value = false
    await getList()
  } catch (error) {
    await showError(error, form.goodsId ? '修改失败' : '新增失败')
  } finally {
    submitting.value = false
  }
}

function triggerImport() {
  if (!importLoading.value) fileInput.value?.click()
}

async function handleFileChange(event) {
  const file = event.target.files[0]
  if (!file) return
  if (!/\.(xlsx|xls)$/i.test(file.name)) {
    ElMessage.warning('请选择 .xlsx 或 .xls 格式的 Excel 文件')
    event.target.value = ''
    return
  }

  importLoading.value = true
  try {
    const formData = new FormData()
    formData.append('file', file)
    const data = assertSuccess(await importGoods(formData), '导入失败')
    await getList()
    if (data.errors?.length) {
      ElMessageBox.alert(data.errors.join('\n'), data.msg || '导入完成', {
        confirmButtonText: '知道了',
        type: 'warning'
      })
    } else {
      ElMessage.success(data.msg || '导入完成')
    }
  } catch (error) {
    await showError(error, '导入失败')
  } finally {
    importLoading.value = false
    event.target.value = ''
  }
}

async function handleExport() {
  downloadLoading.value = true
  try {
    const response = await exportGoods({
      goodsCode: query.goodsCode,
      goodsName: query.goodsName,
      categoryId: query.categoryId
    })
    await downloadBlob(response, '商品数据.xlsx')
  } catch (error) {
    await showError(error, '导出失败')
  } finally {
    downloadLoading.value = false
  }
}

async function downloadImportTemplate() {
  templateLoading.value = true
  try {
    await downloadBlob(await importTemplate(), '商品导入模板.xlsx')
  } catch (error) {
    await showError(error, '模板下载失败')
  } finally {
    templateLoading.value = false
  }
}

onMounted(() => {
  getList()
  getCategoryOptions()
})
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="goods" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">基础数据 / 商品管理</div>
      <section class="p-5 rounded-xl bg-white shadow-sm">
        <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
          <input v-model.trim="query.goodsCode" placeholder="商品编码" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          <input v-model.trim="query.goodsName" placeholder="商品名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          <select v-model="query.categoryId" aria-label="商品分类" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
            <option value="">全部分类</option>
            <option v-for="category in categoryOptions" :key="category.categoryId" :value="category.categoryId">
              {{ category.categoryName }}
            </option>
          </select>
          <button type="submit" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">搜索</button>
          <button type="button" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="resetQuery">重置</button>
        </form>

        <div class="flex flex-wrap items-center gap-3 mb-3">
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]" @click="handleInsert">新增</button>
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="single" @click="handleUpdate()">修改</button>
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="multiple" @click="handleDelete()">删除</button>
          <input ref="fileInput" class="hidden" type="file" accept=".xlsx,.xls" @change="handleFileChange" />
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-green-700 border border-green-300 bg-white hover:bg-green-50 disabled:opacity-50" :disabled="importLoading" @click="triggerImport">{{ importLoading ? '导入中...' : '导入' }}</button>
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="templateLoading" @click="downloadImportTemplate">{{ templateLoading ? '下载中...' : '下载模板' }}</button>
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)] disabled:opacity-50" :disabled="downloadLoading" @click="handleExport">{{ downloadLoading ? '导出中...' : '导出' }}</button>
        </div>

        <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
          <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
            <thead>
              <tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-center w-10">
                  <input type="checkbox" :checked="isAllSelected" @change="toggleSelectAll" />
                </th>
                <th class="px-3 py-3 text-left font-semibold">商品编码</th>
                <th class="px-3 py-3 text-left font-semibold">商品名称</th>
                <th class="px-3 py-3 text-left font-semibold">商品分类</th>
                <th class="px-3 py-3 text-left font-semibold">规格</th>
                <th class="px-3 py-3 text-left font-semibold">单位</th>
                <th class="px-3 py-3 text-left font-semibold">当前库存</th>
                <th class="px-3 py-3 text-left font-semibold">可用库存</th>
                <th class="px-3 py-3 text-left font-semibold">库存下限</th>
                <th class="px-3 py-3 text-left font-semibold">库存上限</th>
                <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                <th class="px-3 py-3 text-left font-semibold">备注</th>
                <th class="px-3 py-3 text-left font-semibold">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in goodsList" :key="item.goodsId" class="border-b border-gray-100 hover:bg-gray-50">
                <td class="px-3 py-3 text-center">
                  <input type="checkbox" :checked="selectedIds.has(item.goodsId)" @change="toggleRow(item.goodsId)" />
                </td>
                <td class="px-3 py-3">{{ item.goodsCode || '-' }}</td>
                <td class="px-3 py-3">{{ item.goodsName || '-' }}</td>
                <td class="px-3 py-3">{{ item.categoryName || '-' }}</td>
                <td class="px-3 py-3">{{ item.spec || '-' }}</td>
                <td class="px-3 py-3">{{ item.unit || '-' }}</td>
                <td class="px-3 py-3 font-medium">{{ item.totalQty ?? 0 }}</td>
                <td class="px-3 py-3">{{ item.availableQty ?? 0 }}</td>
                <td class="px-3 py-3">{{ item.minStock ?? 0 }}</td>
                <td class="px-3 py-3">{{ item.maxStock ?? '-' }}</td>
                <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                <td class="px-3 py-3">{{ item.remark || '-' }}</td>
                <td class="px-3 py-3 whitespace-nowrap">
                  <button class="text-[var(--color-primary)] hover:underline mr-3" @click="handleUpdate(item)">修改</button>
                  <button class="text-green-600 hover:underline mr-3" @click="openStock(item)">库存</button>
                  <button class="text-red-500 hover:underline" @click="handleDelete(item)">删除</button>
                </td>
              </tr>
              <tr v-if="!loading && goodsList.length === 0">
                <td colspan="13" class="px-3 py-9 text-center text-gray-400">暂无数据</td>
              </tr>
            </tbody>
          </table>
          <div v-if="loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
        </div>

        <Pagination v-model:page-num="query.pageNum" v-model:page-size="query.pageSize" :total="total" @change="handlePageChange" />
      </section>
    </main>

    <Modal v-model:open="open" :title="title" width="680px">
      <form class="space-y-4" @submit.prevent="submitForm">
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 商品编码</label>
          <div class="flex-1">
            <input v-model="form.goodsCode" placeholder="请输入商品编码" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.goodsCode" class="mt-1 text-xs text-red-500">{{ errors.goodsCode }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 商品名称</label>
          <div class="flex-1">
            <input v-model="form.goodsName" placeholder="请输入商品名称" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.goodsName" class="mt-1 text-xs text-red-500">{{ errors.goodsName }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 商品分类</label>
          <div class="flex-1">
            <div class="relative" @keydown.esc="categorySelectOpen = false">
              <button
                type="button"
                class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white flex items-center justify-between disabled:opacity-50"
                :disabled="categoryOptions.length === 0"
                @click="categorySelectOpen = !categorySelectOpen"
              >
                <span :class="selectedCategoryName ? 'text-gray-700' : 'text-gray-400'">
                  {{ selectedCategoryName || '请选择商品分类' }}
                </span>
                <span class="text-gray-400">▾</span>
              </button>
              <div v-if="categorySelectOpen" class="absolute z-20 w-full mt-1 py-1 rounded-lg border border-gray-200 bg-white shadow-lg max-h-64 overflow-y-auto">
                <button
                  v-for="category in categorySelectOptions"
                  :key="category.categoryId"
                  type="button"
                  class="w-full py-2 pr-3 text-left text-sm hover:bg-gray-50"
                  :class="form.categoryId === category.categoryId ? 'text-[var(--color-primary)] bg-blue-50' : 'text-gray-600'"
                  :style="{ paddingLeft: `${12 + category.level * 18}px` }"
                  @click="selectCategory(category.categoryId)"
                >
                  {{ category.level > 0 ? '└ ' : '' }}{{ category.categoryName }}
                </button>
              </div>
            </div>
            <p v-if="errors.categoryId" class="mt-1 text-xs text-red-500">{{ errors.categoryId }}</p>
          </div>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label class="block mb-1 text-sm text-gray-600">规格</label>
            <input v-model="form.spec" placeholder="请输入规格" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          </div>
          <div>
            <label class="block mb-1 text-sm text-gray-600">单位</label>
            <input v-model="form.unit" placeholder="请输入单位" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          </div>
          <div>
            <label class="block mb-1 text-sm text-gray-600">库存下限</label>
            <input v-model.number="form.minStock" type="number" min="0" step="1" placeholder="默认 0" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.minStock" class="mt-1 text-xs text-red-500">{{ errors.minStock }}</p>
          </div>
          <div>
            <label class="block mb-1 text-sm text-gray-600">库存上限</label>
            <input v-model.number="form.maxStock" type="number" min="0" step="1" placeholder="可为空" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.maxStock" class="mt-1 text-xs text-red-500">{{ errors.maxStock }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0">备注</label>
          <div class="flex-1">
            <textarea v-model="form.remark" placeholder="请输入备注" rows="3" class="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] resize-none"></textarea>
          </div>
        </div>
      </form>
      <template #footer>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)] disabled:opacity-50" :disabled="submitting" @click="submitForm">{{ submitting ? '保存中...' : '保存' }}</button>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" :disabled="submitting" @click="open = false">取消</button>
      </template>
    </Modal>

    <!-- 库存组件：库存分布明细 + 库存流水 -->
    <Modal v-model:open="stockOpen" :title="`库存 - ${stockGoods?.goodsName || ''}`" width="960px">
      <div v-if="stockGoods" class="space-y-4">
        <div class="grid grid-cols-3 gap-3 text-sm">
          <p><span class="text-gray-400">商品编码：</span>{{ stockGoods.goodsCode }}</p>
          <p><span class="text-gray-400">当前库存：</span>{{ stockGoods.totalQty ?? 0 }}</p>
          <p><span class="text-gray-400">可用库存：</span>{{ stockGoods.availableQty ?? 0 }}</p>
        </div>

        <div>
          <div class="mb-2 text-sm font-medium text-gray-700">库存分布明细（仓库 / 库位 / 批次）</div>
          <div class="relative overflow-x-auto rounded-lg border border-gray-100">
            <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
              <thead>
                <tr class="bg-gray-50 text-gray-600">
                  <th class="px-3 py-2 text-center">仓库</th>
                  <th class="px-3 py-2 text-center">库位</th>
                  <th class="px-3 py-2 text-center">批次号</th>
                  <th class="px-3 py-2 text-center">在库数量</th>
                  <th class="px-3 py-2 text-center">冻结数量</th>
                  <th class="px-3 py-2 text-center">可用数量</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in inventoryList" :key="item.inventoryId" class="border-t border-gray-100">
                  <td class="px-3 py-2 text-center">{{ item.warehouseName || '-' }}</td>
                  <td class="px-3 py-2 text-center">{{ item.locationCode || '-' }}</td>
                  <td class="px-3 py-2 text-center">{{ item.batchNo || '-' }}</td>
                  <td class="px-3 py-2 text-center font-medium">{{ item.qty ?? 0 }}</td>
                  <td class="px-3 py-2 text-center">{{ item.frozenQty ?? 0 }}</td>
                  <td class="px-3 py-2 text-center">{{ (item.qty ?? 0) - (item.frozenQty ?? 0) }}</td>
                </tr>
                <tr v-if="inventoryList.length === 0">
                  <td colspan="6" class="px-3 py-6 text-center text-gray-400">暂无库存记录</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div>
          <div class="mb-2 text-sm font-medium text-gray-700">库存流水（最新在前）</div>
          <div class="relative overflow-x-auto rounded-lg border border-gray-100">
            <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
              <thead>
                <tr class="bg-gray-50 text-gray-600">
                  <th class="px-3 py-2 text-center">业务类型</th>
                  <th class="px-3 py-2 text-center">业务单号</th>
                  <th class="px-3 py-2 text-center">仓库</th>
                  <th class="px-3 py-2 text-center">库位</th>
                  <th class="px-3 py-2 text-center">批次号</th>
                  <th class="px-3 py-2 text-center">变动前</th>
                  <th class="px-3 py-2 text-center">变动数量</th>
                  <th class="px-3 py-2 text-center">变动后</th>
                  <th class="px-3 py-2 text-center">操作时间</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="log in logList" :key="log.logId" class="border-t border-gray-100">
                  <td class="px-3 py-2 text-center">{{ log.bizType }}</td>
                  <td class="px-3 py-2 text-center">{{ log.bizNo || '-' }}</td>
                  <td class="px-3 py-2 text-center">{{ log.warehouseName || '-' }}</td>
                  <td class="px-3 py-2 text-center">{{ log.locationCode || '-' }}</td>
                  <td class="px-3 py-2 text-center">{{ log.batchNo || '-' }}</td>
                  <td class="px-3 py-2 text-center">{{ log.beforeQty }}</td>
                  <!-- 变动数量：入库为正显示绿色，出库为负显示红色 -->
                  <td class="px-3 py-2 text-center font-medium" :class="log.changeQty >= 0 ? 'text-green-600' : 'text-red-600'">{{ log.changeQty }}</td>
                  <td class="px-3 py-2 text-center">{{ log.afterQty }}</td>
                  <td class="px-3 py-2 text-center">{{ log.createTime || '-' }}</td>
                </tr>
                <tr v-if="logList.length === 0">
                  <td colspan="9" class="px-3 py-6 text-center text-gray-400">暂无流水记录</td>
                </tr>
              </tbody>
            </table>
          </div>
          <Pagination v-model:page-num="logQuery.pageNum" v-model:page-size="logQuery.pageSize" :total="logTotal" @change="handleLogPageChange" />
        </div>
      </div>
      <template #footer>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="stockOpen = false">关闭</button>
      </template>
    </Modal>
  </div>
</template>
