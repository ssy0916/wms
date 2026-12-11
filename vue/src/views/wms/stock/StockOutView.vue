<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'
import Pagination from '@/components/Pagination/index.vue'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import { printElement } from '@/utils/print.js'
import { selectWarehouseAll } from '@/api/wms/warehouse'
import { selectLocationAll } from '@/api/wms/location'
import { selectGoodsListAll } from '@/api/goods'
import { selectCustomerList } from '@/api/customer'
import {
  selectStockOutList, selectStockOutByStockOutId, insertStockOut, updateStockOut,
  deleteStockOutByStockOutIds, submitStockOut, auditStockOut, cancelStockOut, executeStockOut,
} from '@/api/wms/stockOut'

const outTypes = [
  { value: 1, label: '销售出库' },
  { value: 2, label: '调拨出库' },
  { value: 3, label: '报废出库' },
  { value: 4, label: '其他出库' },
]
const statusMap = {
  0: { label: '草稿', cls: 'bg-gray-100 text-gray-600' },
  1: { label: '待审核', cls: 'bg-amber-100 text-amber-700' },
  2: { label: '已审核', cls: 'bg-blue-100 text-blue-700' },
  3: { label: '已出库', cls: 'bg-green-100 text-green-700' },
  4: { label: '已取消', cls: 'bg-red-100 text-red-600' },
}

const list = ref([])
const total = ref(0)
const loading = ref(false)
const selected = reactive(new Set())
const query = reactive({
  pageNum: 1, pageSize: 10, stockOutNo: '', outType: '', status: '',
  warehouseId: '', beginTime: '', endTime: '', customerName: '',
})
const warehouses = ref([])
const customers = ref([])
const goods = ref([])
const locations = ref([])

const dialogOpen = ref(false)
const detailOpen = ref(false)
const printOpen = ref(false)
const printDetail = ref(null)
const printArea = ref(null)
const submitting = ref(false)
const detail = ref(null)
const form = reactive({ stockOutId: null, outType: 1, customerId: '', warehouseId: '', remark: '', itemList: [] })

const ids = computed(() => [...selected])
const single = computed(() => ids.value.length !== 1)
const multiple = computed(() => ids.value.length === 0)
const isAllSelected = computed(() => list.value.length > 0 && ids.value.length === list.value.length)
const totalQty = computed(() => form.itemList.reduce((sum, item) => sum + (Number(item.qty) || 0), 0))
const formLocations = computed(() => locations.value.filter(item => (
  form.warehouseId !== '' && String(item.warehouseId) === String(form.warehouseId)
)))

function payload(response) {
  const data = response?.data ?? response
  if (data && typeof data === 'object' && data.code !== undefined && Number(data.code) !== 200) {
    throw new Error(data.msg || '操作失败')
  }
  return data
}

function showError(error, fallback) {
  ElMessage.error(error?.response?.data?.msg || error?.message || fallback)
}

function rowsOf(data) {
  const page = data?.data ?? data
  return page?.rows || page?.records || (Array.isArray(page) ? page : [])
}

async function loadOptions() {
  try {
    const [w, c, g, l] = await Promise.all([
      selectWarehouseAll(), selectCustomerList({ pageNum: 1, pageSize: 1000 }),
      selectGoodsListAll(), selectLocationAll(),
    ])
    warehouses.value = rowsOf(payload(w))
    customers.value = rowsOf(payload(c))
    goods.value = rowsOf(payload(g))
    locations.value = rowsOf(payload(l))
  } catch (error) {
    showError(error, '基础数据加载失败')
  }
}

async function getList() {
  loading.value = true
  try {
    const data = payload(await selectStockOutList(query))
    list.value = rowsOf(data)
    total.value = Number((data?.data ?? data)?.total ?? list.value.length)
    selected.clear()
  } catch (error) {
    showError(error, '出库单加载失败')
    list.value = []
  } finally {
    loading.value = false
  }
}

function handleQuery() { query.pageNum = 1; getList() }
function resetQuery() {
  Object.assign(query, {
    pageNum: 1, pageSize: 10, stockOutNo: '', outType: '', status: '',
    warehouseId: '', beginTime: '', endTime: '', customerName: '',
  })
  getList()
}
function toggleRow(id) {
  if (selected.has(id)) selected.delete(id)
  else selected.add(id)
}
function toggleAll() {
  if (isAllSelected.value) list.value.forEach(item => selected.delete(item.stockOutId))
  else list.value.forEach(item => selected.add(item.stockOutId))
}

function emptyItem() { return { goodsId: '', qty: 1, batchNo: '', locationId: '' } }
function resetForm() {
  Object.assign(form, { stockOutId: null, outType: 1, customerId: '', warehouseId: '', remark: '', itemList: [emptyItem()] })
}
function openCreate() { resetForm(); dialogOpen.value = true }

async function openEdit(row) {
  const target = row || list.value.find(item => item.stockOutId === ids.value[0])
  if (!target) return
  try {
    const data = payload(await selectStockOutByStockOutId(target.stockOutId))
    const detailData = data?.data ?? data
    Object.assign(form, {
      stockOutId: detailData.stockOutId, outType: detailData.outType,
      customerId: detailData.customerId ?? '', warehouseId: detailData.warehouseId,
      remark: detailData.remark || '',
      itemList: (detailData.itemList || []).map(item => ({
        goodsId: item.goodsId, qty: item.qty,
        batchNo: item.batchNo || '', locationId: item.locationId,
      })),
    })
    if (!form.itemList.length) form.itemList.push(emptyItem())
    dialogOpen.value = true
  } catch (error) { showError(error, '明细加载失败') }
}

async function openDetail(row) {
  try {
    const data = payload(await selectStockOutByStockOutId(row.stockOutId))
    detail.value = data?.data ?? data
    detailOpen.value = true
  } catch (error) { showError(error, '明细加载失败') }
}

// ===== 单据打印 =====
async function openPrint(row) {
  const target = row || list.value.find(item => item.stockOutId === ids.value[0])
  if (!target) return
  try {
    const data = payload(await selectStockOutByStockOutId(target.stockOutId))
    printDetail.value = data?.data ?? data
    printOpen.value = true
  } catch (error) {
    showError(error, '明细加载失败')
  }
}

//当前时间格式化 yyyy-MM-dd HH:mm:ss
const formatPrintTime = () => {
  const now = new Date()
  const pad = n => String(n).padStart(2, '0')
  return now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate())
    + ' ' + pad(now.getHours()) + ':' + pad(now.getMinutes()) + ':' + pad(now.getSeconds())
}

//调起浏览器打印(隐藏 iframe 方式，见 utils/print.js)
const doPrint = () => printElement(printArea.value)

function addItem() { form.itemList.push(emptyItem()) }
function removeItem(index) { if (form.itemList.length > 1) form.itemList.splice(index, 1) }

async function submitForm() {
  if (!form.warehouseId) { ElMessage.warning('请选择仓库'); return }
  if (form.outType === 1 && !form.customerId) { ElMessage.warning('销售出库请选择客户'); return }
  for (const [index, item] of form.itemList.entries()) {
    const rowNo = `第${index + 1}行`
    if (!item.goodsId) { ElMessage.warning(`${rowNo}请选择商品`); return }
    if (item.qty == null || item.qty === '' || Number(item.qty) <= 0) { ElMessage.warning(`${rowNo}出库数量必须大于0`); return }
    if (!item.locationId) { ElMessage.warning(`${rowNo}请选择出库库位`); return }
  }
  submitting.value = true
  try {
    //组装提交数据：仅销售出库带客户，调拨/报废/其他出库不带
    const body = {
      stockOutId: form.stockOutId,
      outType: form.outType,
      customerId: form.outType === 1 ? form.customerId : null,
      warehouseId: form.warehouseId,
      remark: form.remark,
      itemList: form.itemList.map(row => ({
        goodsId: row.goodsId,
        qty: row.qty === '' ? null : Number(row.qty),
        batchNo: row.batchNo,
        locationId: row.locationId,
      })),
    }
    payload(form.stockOutId ? await updateStockOut(body) : await insertStockOut(body))
    ElMessage.success(form.stockOutId ? '修改成功' : '新增成功')
    dialogOpen.value = false
    getList()
  } catch (error) { showError(error, '保存失败') } finally { submitting.value = false }
}

async function removeRows() {
  if (!ids.value.length) return
  try {
    await ElMessageBox.confirm(`确认删除选中的 ${ids.value.length} 张出库单？`, '提示', { type: 'warning' })
    payload(await deleteStockOutByStockOutIds(ids.value.join(',')))
    ElMessage.success('删除成功')
    getList()
  } catch (error) { if (error?.message !== 'cancel') showError(error, '删除失败') }
}

async function doAction(action, row) {
  const target = row || list.value.find(item => item.stockOutId === ids.value[0])
  if (!target) return
  const labels = { submit: '提交', audit: '审核', execute: '执行出库', cancel: '取消' }
  const apis = { submit: submitStockOut, audit: auditStockOut, execute: executeStockOut, cancel: cancelStockOut }
  try {
    await ElMessageBox.confirm(`确认${labels[action]}出库单 ${target.stockOutNo}？`, '提示', { type: 'warning' })
    const data = payload(await apis[action](target.stockOutId))
    ElMessage.success(data?.msg || `${labels[action]}成功`)
    getList()
  } catch (error) { if (error?.message !== 'cancel') showError(error, `${labels[action]}失败`) }
}

function canAction(row, action) {
  if (['edit', 'delete', 'submit'].includes(action)) return row.status === 0
  if (action === 'audit') return row.status === 1
  if (action === 'execute') return row.status === 2
  if (action === 'cancel') return [0, 1, 2].includes(row.status)
  return false
}

onMounted(() => { loadOptions(); getList() })
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="stockOut" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">库存业务 / 出库单</div>
      <section class="p-5 rounded-xl bg-white shadow-sm">
        <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
          <input v-model.trim="query.stockOutNo" placeholder="出库单号" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" />
          <select v-model="query.outType" class="h-9 px-3 rounded-lg border border-gray-300 bg-white text-sm outline-none">
            <option value="">全部类型</option>
            <option v-for="type in outTypes" :key="type.value" :value="type.value">{{ type.label }}</option>
          </select>
          <select v-model="query.status" class="h-9 px-3 rounded-lg border border-gray-300 bg-white text-sm outline-none">
            <option value="">全部状态</option>
            <option v-for="(item, key) in statusMap" :key="key" :value="key">{{ item.label }}</option>
          </select>
          <select v-model="query.warehouseId" class="h-9 px-3 rounded-lg border border-gray-300 bg-white text-sm outline-none">
            <option value="">全部仓库</option>
            <option v-for="item in warehouses" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseName }}</option>
          </select>
          <input v-model.trim="query.customerName" placeholder="客户名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" />
          <input v-model="query.beginTime" type="date" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" />
          <span class="text-gray-400">~</span>
          <input v-model="query.endTime" type="date" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" />
          <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]">搜索</button>
          <button type="button" class="h-9 px-5 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white" @click="resetQuery">重置</button>
        </form>

        <div class="flex flex-wrap items-center gap-2 mb-3">
          <button class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]" @click="openCreate">新增出库单</button>
          <button class="h-9 px-4 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockOutId === ids[0]) || {}, 'edit')" @click="openEdit()">修改</button>
          <button class="h-9 px-4 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white disabled:opacity-50" :disabled="multiple" @click="removeRows">删除</button>
          <button class="h-9 px-4 rounded-lg text-sm text-amber-700 border border-amber-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockOutId === ids[0]) || {}, 'submit')" @click="doAction('submit')">提交</button>
          <button class="h-9 px-4 rounded-lg text-sm text-blue-700 border border-blue-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockOutId === ids[0]) || {}, 'audit')" @click="doAction('audit')">审核</button>
          <button class="h-9 px-4 rounded-lg text-sm text-green-700 border border-green-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockOutId === ids[0]) || {}, 'execute')" @click="doAction('execute')">执行出库</button>
          <button class="h-9 px-4 rounded-lg text-sm text-red-600 border border-red-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockOutId === ids[0]) || {}, 'cancel')" @click="doAction('cancel')">取消单据</button>
          <button class="h-9 px-4 rounded-lg text-sm text-gray-700 border border-gray-300 bg-white disabled:opacity-50" :disabled="single" @click="openPrint()">打印</button>
        </div>

        <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
          <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
            <thead><tr class="bg-gray-50 text-gray-600">
              <th class="px-3 py-3 text-center w-10"><input type="checkbox" :checked="isAllSelected" @change="toggleAll" /></th>
              <th class="px-3 py-3 text-left font-semibold">出库单号</th><th class="px-3 py-3 text-left font-semibold">类型</th>
              <th class="px-3 py-3 text-left font-semibold">仓库</th><th class="px-3 py-3 text-left font-semibold">客户</th>
              <th class="px-3 py-3 text-left font-semibold">总数量</th><th class="px-3 py-3 text-left font-semibold">状态</th>
              <th class="px-3 py-3 text-left font-semibold">创建时间</th><th class="px-3 py-3 text-left font-semibold">备注</th>
              <th class="px-3 py-3 text-left font-semibold">操作</th>
            </tr></thead>
            <tbody>
              <tr v-for="item in list" :key="item.stockOutId" class="border-b border-gray-100 hover:bg-gray-50">
                <td class="px-3 py-3 text-center"><input type="checkbox" :checked="selected.has(item.stockOutId)" @change="toggleRow(item.stockOutId)" /></td>
                <td class="px-3 py-3 font-medium text-gray-800">{{ item.stockOutNo }}</td>
                <td class="px-3 py-3">{{ item.outTypeName }}</td>
                <td class="px-3 py-3">{{ item.warehouseName || '-' }}</td>
                <td class="px-3 py-3">{{ item.customerName || '-' }}</td>
                <td class="px-3 py-3">{{ item.totalQty }}</td>
                <td class="px-3 py-3"><span class="px-2 py-1 rounded-full text-xs" :class="statusMap[item.status]?.cls">{{ statusMap[item.status]?.label }}</span></td>
                <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                <td class="px-3 py-3">{{ item.remark || '-' }}</td>
                <td class="px-3 py-3 space-x-3">
                  <button class="text-[var(--color-primary)] hover:underline" @click="openDetail(item)">明细</button>
                  <button class="text-gray-600 hover:underline" @click="openPrint(item)">打印</button>
                  <button v-if="canAction(item, 'edit')" class="text-[var(--color-primary)] hover:underline" @click="openEdit(item)">修改</button>
                  <button v-if="canAction(item, 'execute')" class="text-green-600 hover:underline" @click="doAction('execute', item)">执行</button>
                </td>
              </tr>
              <tr v-if="!loading && !list.length"><td colspan="10" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
            </tbody>
          </table>
          <div v-if="loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
        </div>
        <Pagination v-model:page-num="query.pageNum" v-model:page-size="query.pageSize" :total="total" @change="getList" />
      </section>
    </main>

    <Modal v-model:open="dialogOpen" :title="form.stockOutId ? '修改出库单' : '新增出库单'" width="900px">
      <form class="space-y-4" @submit.prevent="submitForm">
        <div class="grid grid-cols-2 gap-4">
          <label class="flex items-center gap-3 text-sm text-gray-600"><span class="w-20 text-right">出库类型</span><select v-model="form.outType" class="flex-1 h-9 px-3 border border-gray-300 rounded-lg text-sm"><option v-for="t in outTypes" :key="t.value" :value="t.value">{{ t.label }}</option></select></label>
          <label class="flex items-center gap-3 text-sm text-gray-600"><span class="w-20 text-right">客户</span><select v-model="form.customerId" :disabled="form.outType !== 1" class="flex-1 h-9 px-3 border border-gray-300 rounded-lg text-sm disabled:bg-gray-100"><option value="">选择客户</option><option v-for="c in customers" :key="c.customerId" :value="c.customerId">{{ c.customerName }}</option></select></label>
          <label class="flex items-center gap-3 text-sm text-gray-600"><span class="w-20 text-right"><span class="text-red-500">*</span> 仓库</span><select v-model="form.warehouseId" class="flex-1 h-9 px-3 border border-gray-300 rounded-lg text-sm"><option value="">请选择</option><option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option></select></label>
          <label class="flex items-center gap-3 text-sm text-gray-600"><span class="w-20 text-right">备注</span><input v-model="form.remark" class="flex-1 h-9 px-3 border border-gray-300 rounded-lg text-sm" placeholder="选填" /></label>
        </div>
        <div class="border border-gray-200 rounded-lg overflow-hidden">
          <div class="flex items-center justify-between px-3 py-2 bg-gray-50"><span class="text-sm font-medium text-gray-700">出库明细（合计 {{ totalQty }}）</span><button type="button" class="text-sm text-[var(--color-primary)]" @click="addItem">+ 添加明细</button></div>
          <table class="w-full text-xs text-gray-600">
            <thead><tr class="bg-gray-50 text-gray-500"><th class="px-2 py-2 text-left">商品</th><th class="px-2 py-2 w-20">数量</th><th class="px-2 py-2 w-24">批次号</th><th class="px-2 py-2 w-28">出库库位</th><th class="px-2 py-2 w-12">操作</th></tr></thead>
            <tbody>
              <tr v-for="(item, index) in form.itemList" :key="index" class="border-t border-gray-100">
                <td class="px-2 py-1"><select v-model="item.goodsId" class="w-full h-8 px-2 border border-gray-300 rounded"><option value="">请选择</option><option v-for="g in goods" :key="g.goodsId" :value="g.goodsId">{{ g.goodsName }}</option></select></td>
                <td class="px-2 py-1"><input v-model="item.qty" type="number" min="1" class="w-full h-8 px-2 border border-gray-300 rounded" /></td>
                <td class="px-2 py-1"><input v-model="item.batchNo" class="w-full h-8 px-2 border border-gray-300 rounded" /></td>
                <td class="px-2 py-1"><select v-model="item.locationId" class="w-full h-8 px-2 border border-gray-300 rounded"><option value="">请选择</option><option v-for="l in formLocations" :key="l.locationId" :value="l.locationId">{{ l.locationCode }}（{{ l.areaName }}）</option></select></td>
                <td class="px-2 py-1 text-center"><button type="button" class="text-red-500" @click="removeItem(index)">×</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="flex justify-end gap-3 pt-2">
          <button type="button" class="h-9 px-5 rounded-lg border border-gray-300 text-sm text-gray-600 bg-white" @click="dialogOpen = false">取消</button>
          <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]" :disabled="submitting">{{ submitting ? '保存中...' : '保存' }}</button>
        </div>
      </form>
    </Modal>

    <Modal v-model:open="detailOpen" title="出库单详情" width="900px">
      <div v-if="detail">
        <div class="grid grid-cols-3 gap-3 mb-4 text-sm">
          <p><span class="text-gray-400">单号：</span>{{ detail.stockOutNo }}</p>
          <p><span class="text-gray-400">类型：</span>{{ detail.outTypeName }}</p>
          <p><span class="text-gray-400">状态：</span>{{ statusMap[detail.status]?.label }}</p>
          <p><span class="text-gray-400">仓库：</span>{{ detail.warehouseName }}</p>
          <p><span class="text-gray-400">客户：</span>{{ detail.customerName || '-' }}</p>
          <p><span class="text-gray-400">总数量：</span>{{ detail.totalQty }}</p>
        </div>
        <table class="w-full text-sm border border-gray-200">
          <thead><tr class="bg-gray-50 text-gray-500"><th class="px-2 py-2 text-left">商品</th><th class="px-2 py-2">数量</th><th class="px-2 py-2">批次</th><th class="px-2 py-2">库位</th></tr></thead>
          <tbody>
            <tr v-for="item in detail.itemList" :key="item.itemId" class="border-t border-gray-100">
              <td class="px-2 py-2">{{ item.goodsName }}（{{ item.goodsCode }}）</td>
              <td class="px-2 py-2 text-center">{{ item.qty }}</td>
              <td class="px-2 py-2 text-center">{{ item.batchNo || '-' }}</td>
              <td class="px-2 py-2 text-center">{{ item.locationCode }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </Modal>

    <!-- 打印预览：根节点用 .print-doc 排版，与打印 iframe 共用同一份样式 -->
    <Modal v-model:open="printOpen" title="打印预览" width="1000px">
      <div v-if="printDetail" ref="printArea" class="print-doc p-6">
        <h1 class="print-doc-title">出库单</h1>
        <p class="print-doc-subtitle">单据编号：{{ printDetail.stockOutNo }}　打印时间：{{ formatPrintTime() }}</p>
        <table class="print-doc-meta">
          <tbody>
            <tr>
              <td class="label">出库类型</td><td class="value">{{ printDetail.outTypeName }}</td>
              <td class="label">仓库</td><td class="value">{{ printDetail.warehouseName || '-' }}</td>
            </tr>
            <tr>
              <td class="label">客户</td><td class="value">{{ printDetail.customerName || '-' }}</td>
              <td class="label">总数量</td><td class="value">{{ printDetail.totalQty }}</td>
            </tr>
            <tr>
              <td class="label">备注</td><td class="value" colspan="3">{{ printDetail.remark || '-' }}</td>
            </tr>
          </tbody>
        </table>
        <div class="print-doc-section-title">出库明细</div>
        <table class="print-doc-table">
          <thead>
            <tr>
              <th>序号</th><th>商品编码</th><th>商品名称</th><th>规格</th>
              <th>数量</th><th>批次号</th><th>库位</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in printDetail.itemList" :key="item.itemId || index">
              <td>{{ index + 1 }}</td>
              <td>{{ item.goodsCode }}</td>
              <td class="left">{{ item.goodsName }}</td>
              <td>{{ item.spec || '-' }}</td>
              <td>{{ item.qty }}</td>
              <td>{{ item.batchNo || '-' }}</td>
              <td>{{ item.locationCode }}</td>
            </tr>
          </tbody>
        </table>
        <div class="print-doc-sign">
          <span>制单人：{{ printDetail.createBy || '-' }}</span>
          <span>审核人：____________</span>
          <span>提货人：____________</span>
        </div>
      </div>
      <template #footer>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]" @click="doPrint">打印</button>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="printOpen = false">关闭</button>
      </template>
    </Modal>
  </div>
</template>
