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
import { selectSupplierListAll } from '@/api/supplier'
import { selectCustomerList } from '@/api/customer'
import {
  selectStockInList, selectStockInByStockInId, insertStockIn, updateStockIn,
  deleteStockInByStockInIds, submitStockIn, auditStockIn, rejectStockIn, cancelStockIn, executeStockIn,
} from '@/api/wms/stockIn'

const inTypes = [
  { value: 1, label: '采购入库' },
  { value: 2, label: '销售退货入库' },
  { value: 3, label: '调拨入库' },
  { value: 4, label: '其他入库' },
]
const statusMap = {
  0: { label: '草稿', cls: 'bg-gray-100 text-gray-600' },
  1: { label: '待审核', cls: 'bg-amber-100 text-amber-700' },
  2: { label: '已审核', cls: 'bg-blue-100 text-blue-700' },
  3: { label: '已入库', cls: 'bg-green-100 text-green-700' },
  4: { label: '已取消', cls: 'bg-red-100 text-red-600' },
}

const list = ref([])
const total = ref(0)
const loading = ref(false)
const selected = reactive(new Set())
const query = reactive({
  pageNum: 1, pageSize: 10, stockInNo: '', inType: '', status: '',
  warehouseId: '', beginTime: '', endTime: '', bizName: '',
})

const warehouses = ref([])
const suppliers = ref([])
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
const form = reactive({
  stockInId: null, stockInNo: '', inType: 1, bizId: '', warehouseId: '',
  remark: '', itemList: [],
})

const ids = computed(() => [...selected])
const single = computed(() => ids.value.length !== 1)
const multiple = computed(() => ids.value.length === 0)
const isAllSelected = computed(() => list.value.length > 0 && ids.value.length === list.value.length)
const title = computed(() => (form.stockInId ? '修改入库单' : '新增入库单'))
const totalQty = computed(() => form.itemList.reduce((sum, item) => sum + (Number(item.qty) || 0), 0))
const bizOptions = computed(() => (Number(form.inType) === 2 ? customers.value : suppliers.value))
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
    const [w, s, c, g, l] = await Promise.all([
      selectWarehouseAll(), selectSupplierListAll(),
      selectCustomerList({ pageNum: 1, pageSize: 1000 }),
      selectGoodsListAll(), selectLocationAll(),
    ])
    warehouses.value = rowsOf(payload(w))
    suppliers.value = rowsOf(payload(s))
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
    const data = payload(await selectStockInList(query))
    list.value = rowsOf(data)
    total.value = Number((data?.data ?? data)?.total ?? list.value.length)
    selected.clear()
  } catch (error) {
    showError(error, '入库单加载失败')
    list.value = []
  } finally {
    loading.value = false
  }
}

function handleQuery() {
  query.pageNum = 1
  getList()
}

function resetQuery() {
  Object.assign(query, {
    pageNum: 1, pageSize: 10, stockInNo: '', inType: '', status: '',
    warehouseId: '', beginTime: '', endTime: '', bizName: '',
  })
  getList()
}

function toggleRow(id) {
  if (selected.has(id)) selected.delete(id)
  else selected.add(id)
}

function toggleAll() {
  if (isAllSelected.value) list.value.forEach(item => selected.delete(item.stockInId))
  else list.value.forEach(item => selected.add(item.stockInId))
}

function emptyItem() {
  return { goodsId: '', qty: 1, price: '', batchNo: '', productionDate: '', expireDate: '', locationId: '' }
}

function resetForm() {
  Object.assign(form, {
    stockInId: null, stockInNo: '', inType: 1, bizId: '', warehouseId: '',
    remark: '', itemList: [emptyItem()],
  })
}

async function openCreate() {
  resetForm()
  dialogOpen.value = true
}

async function openEdit(row) {
  const target = row || list.value.find(item => item.stockInId === ids.value[0])
  if (!target) return
  try {
    const data = payload(await selectStockInByStockInId(target.stockInId))
    const detailData = data?.data ?? data
    Object.assign(form, {
      stockInId: detailData.stockInId,
      stockInNo: detailData.stockInNo,
      inType: detailData.inType,
      bizId: detailData.bizId ?? '',
      warehouseId: detailData.warehouseId,
      remark: detailData.remark || '',
      itemList: (detailData.itemList || []).map(item => ({
        goodsId: item.goodsId, qty: item.qty, price: item.price ?? '',
        batchNo: item.batchNo || '', productionDate: item.productionDate || '',
        expireDate: item.expireDate || '', locationId: item.locationId,
      })),
    })
    if (!form.itemList.length) form.itemList.push(emptyItem())
    dialogOpen.value = true
  } catch (error) {
    showError(error, '明细加载失败')
  }
}

async function openDetail(row) {
  try {
    const data = payload(await selectStockInByStockInId(row.stockInId))
    detail.value = data?.data ?? data
    detailOpen.value = true
  } catch (error) {
    showError(error, '明细加载失败')
  }
}

// ===== 单据打印 =====
async function openPrint(row) {
  const target = row || list.value.find(item => item.stockInId === ids.value[0])
  if (!target) return
  try {
    const data = payload(await selectStockInByStockInId(target.stockInId))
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

//明细金额显示：数量 × 单价，单价未填显示 '--'
const itemAmountText = item => item.price != null ? (item.qty * item.price).toFixed(2) : '--'

//金额合计(仅统计填了单价的明细，全部未填则为 null)
const totalAmount = computed(() => {
  if (!printDetail.value) return null
  let sum = 0
  let hasPrice = false
  printDetail.value.itemList.forEach(item => {
    if (item.price != null) { sum += item.qty * item.price; hasPrice = true }
  })
  return hasPrice ? sum.toFixed(2) : null
})

//调起浏览器打印(隐藏 iframe 方式，见 utils/print.js)
const doPrint = () => printElement(printArea.value)

function addItem() {
  form.itemList.push(emptyItem())
}

function removeItem(index) {
  if (form.itemList.length > 1) form.itemList.splice(index, 1)
}

function validateForm() {
  if (!form.warehouseId) return '请选择仓库'
  if (!form.itemList.length) return '请至少填写一条明细'
  for (const [index, item] of form.itemList.entries()) {
    const rowNo = `第${index + 1}行`
    if (!item.goodsId) return `${rowNo}请选择商品`
    if (item.qty == null || item.qty === '' || Number(item.qty) <= 0) return `${rowNo}入库数量必须大于0`
    if (item.price != null && item.price !== '' && Number(item.price) < 0) return `${rowNo}单价不能为负数`
    if (!item.locationId) return `${rowNo}请选择上架库位`
    if (item.productionDate && item.expireDate && item.productionDate > item.expireDate) {
      return `${rowNo}生产日期不能晚于失效日期`
    }
  }
  return ''
}

async function submitForm() {
  const error = validateForm()
  if (error) {
    ElMessage.warning(error)
    return
  }
  submitting.value = true
  try {
    //组装提交数据：日期空串转 null，数值兜底，调拨/其他入库不带往来对象
    const body = {
      stockInId: form.stockInId,
      inType: form.inType,
      bizId: (form.inType === 1 || form.inType === 2) ? form.bizId : null,
      warehouseId: form.warehouseId,
      remark: form.remark,
      itemList: form.itemList.map(row => ({
        goodsId: row.goodsId,
        qty: row.qty === '' ? null : Number(row.qty),
        price: (row.price === '' || row.price == null) ? null : Number(row.price),
        batchNo: row.batchNo,
        productionDate: row.productionDate || null,
        expireDate: row.expireDate || null,
        locationId: row.locationId,
      })),
    }
    payload(form.stockInId ? await updateStockIn(body) : await insertStockIn(body))
    ElMessage.success(form.stockInId ? '修改成功' : '新增成功')
    dialogOpen.value = false
    getList()
  } catch (error) {
    showError(error, '保存失败')
  } finally {
    submitting.value = false
  }
}

async function removeRows() {
  if (!ids.value.length) return
  try {
    await ElMessageBox.confirm(`确认删除选中的 ${ids.value.length} 张入库单？`, '提示', { type: 'warning' })
    payload(await deleteStockInByStockInIds(ids.value.join(',')))
    ElMessage.success('删除成功')
    getList()
  } catch (error) {
    if (error?.message !== 'cancel') showError(error, '删除失败')
  }
}

async function doAction(action, row) {
  const target = row || list.value.find(item => item.stockInId === ids.value[0])
  if (!target) return
  const labels = {
    submit: '提交', audit: '审核', reject: '驳回', execute: '执行入库', cancel: '取消',
  }
  const apiMap = {
    submit: submitStockIn, audit: auditStockIn, reject: rejectStockIn,
    execute: executeStockIn, cancel: cancelStockIn,
  }
  try {
    await ElMessageBox.confirm(`确认${labels[action]}入库单 ${target.stockInNo}？`, '提示', { type: 'warning' })
    const result = await apiMap[action](target.stockInId)
    const data = payload(result)
    ElMessage.success(data?.msg || `${labels[action]}成功`)
    getList()
  } catch (error) {
    if (error?.message !== 'cancel') showError(error, `${labels[action]}失败`)
  }
}

function canAction(row, action) {
  if (action === 'edit' || action === 'delete') return row.status === 0
  if (action === 'submit') return row.status === 0
  if (action === 'audit') return row.status === 1
  if (action === 'reject') return row.status === 1
  if (action === 'execute') return row.status === 2
  if (action === 'cancel') return [0, 1, 2].includes(row.status)
  return false
}

function goodsName(id) {
  return goods.value.find(item => String(item.goodsId) === String(id))?.goodsName || id
}

function locationCode(id) {
  return locations.value.find(item => String(item.locationId) === String(id))?.locationCode || id
}

onMounted(() => {
  loadOptions()
  getList()
})
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="stockIn" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">库存业务 / 入库单</div>
      <section class="p-5 rounded-xl bg-white shadow-sm">
        <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
          <input v-model.trim="query.stockInNo" placeholder="入库单号" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          <select v-model="query.inType" aria-label="入库类型" class="h-9 px-3 rounded-lg border border-gray-300 bg-white text-sm outline-none">
            <option value="">全部类型</option>
            <option v-for="type in inTypes" :key="type.value" :value="type.value">{{ type.label }}</option>
          </select>
          <select v-model="query.status" aria-label="状态" class="h-9 px-3 rounded-lg border border-gray-300 bg-white text-sm outline-none">
            <option value="">全部状态</option>
            <option v-for="(item, key) in statusMap" :key="key" :value="key">{{ item.label }}</option>
          </select>
          <select v-model="query.warehouseId" aria-label="仓库" class="h-9 px-3 rounded-lg border border-gray-300 bg-white text-sm outline-none">
            <option value="">全部仓库</option>
            <option v-for="item in warehouses" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseName }}</option>
          </select>
          <input v-model.trim="query.bizName" placeholder="供应商/客户名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          <input v-model="query.beginTime" type="date" aria-label="开始日期" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" />
          <span class="text-gray-400 text-sm">~</span>
          <input v-model="query.endTime" type="date" aria-label="结束日期" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" />
          <button type="submit" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">搜索</button>
          <button type="button" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="resetQuery">重置</button>
        </form>

        <div class="flex flex-wrap items-center gap-2 mb-3">
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)]" @click="openCreate">新增入库单</button>
          <button class="h-9 px-4 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white disabled:opacity-50" :disabled="single" @click="openEdit()">修改</button>
          <button class="h-9 px-4 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white disabled:opacity-50" :disabled="multiple" @click="removeRows">删除</button>
          <button class="h-9 px-4 rounded-lg text-sm text-amber-700 border border-amber-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockInId === ids[0]) || {}, 'submit')" @click="doAction('submit')">提交</button>
          <button class="h-9 px-4 rounded-lg text-sm text-blue-700 border border-blue-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockInId === ids[0]) || {}, 'audit')" @click="doAction('audit')">审核</button>
          <button class="h-9 px-4 rounded-lg text-sm text-orange-700 border border-orange-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockInId === ids[0]) || {}, 'reject')" @click="doAction('reject')">驳回</button>
          <button class="h-9 px-4 rounded-lg text-sm text-green-700 border border-green-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockInId === ids[0]) || {}, 'execute')" @click="doAction('execute')">执行入库</button>
          <button class="h-9 px-4 rounded-lg text-sm text-red-600 border border-red-300 bg-white disabled:opacity-50" :disabled="single || !canAction(list.find(i => i.stockInId === ids[0]) || {}, 'cancel')" @click="doAction('cancel')">取消单据</button>
          <button class="h-9 px-4 rounded-lg text-sm text-gray-700 border border-gray-300 bg-white disabled:opacity-50" :disabled="single" @click="openPrint()">打印</button>
        </div>

        <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
          <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
            <thead>
              <tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-center w-10"><input type="checkbox" :checked="isAllSelected" @change="toggleAll" /></th>
                <th class="px-3 py-3 text-left font-semibold">入库单号</th>
                <th class="px-3 py-3 text-left font-semibold">入库类型</th>
                <th class="px-3 py-3 text-left font-semibold">仓库</th>
                <th class="px-3 py-3 text-left font-semibold">往来对象</th>
                <th class="px-3 py-3 text-left font-semibold">总数量</th>
                <th class="px-3 py-3 text-left font-semibold">状态</th>
                <th class="px-3 py-3 text-left font-semibold">制单人</th>
                <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                <th class="px-3 py-3 text-left font-semibold">备注</th>
                <th class="px-3 py-3 text-left font-semibold">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in list" :key="item.stockInId" class="border-b border-gray-100 hover:bg-gray-50">
                <td class="px-3 py-3 text-center"><input type="checkbox" :checked="selected.has(item.stockInId)" @change="toggleRow(item.stockInId)" /></td>
                <td class="px-3 py-3 font-medium text-gray-800">{{ item.stockInNo }}</td>
                <td class="px-3 py-3">{{ item.inTypeName }}</td>
                <td class="px-3 py-3">{{ item.warehouseName || '-' }}</td>
                <td class="px-3 py-3">{{ item.bizName || '-' }}</td>
                <td class="px-3 py-3">{{ item.totalQty }}</td>
                <td class="px-3 py-3"><span class="px-2 py-1 rounded-full text-xs" :class="statusMap[item.status]?.cls">{{ statusMap[item.status]?.label }}</span></td>
                <td class="px-3 py-3">{{ item.createBy || '-' }}</td>
                <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                <td class="px-3 py-3">{{ item.remark || '-' }}</td>
                <td class="px-3 py-3 space-x-3">
                  <button class="text-[var(--color-primary)] hover:underline" @click="openDetail(item)">明细</button>
                  <button class="text-gray-600 hover:underline" @click="openPrint(item)">打印</button>
                  <button v-if="canAction(item, 'edit')" class="text-[var(--color-primary)] hover:underline" @click="openEdit(item)">修改</button>
                  <button v-if="canAction(item, 'reject')" class="text-orange-600 hover:underline" @click="doAction('reject', item)">驳回</button>
                  <button v-if="canAction(item, 'execute')" class="text-green-600 hover:underline" @click="doAction('execute', item)">执行</button>
                </td>
              </tr>
              <tr v-if="!loading && !list.length"><td colspan="11" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
            </tbody>
          </table>
          <div v-if="loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
        </div>

        <Pagination v-model:page-num="query.pageNum" v-model:page-size="query.pageSize" :total="total" @change="getList" />
      </section>
    </main>

    <Modal v-model:open="dialogOpen" :title="title" width="900px">
      <form class="space-y-4" @submit.prevent="submitForm">
        <div class="grid grid-cols-2 gap-4">
          <label class="flex items-center gap-3 text-sm text-gray-600">
            <span class="w-20 text-right"><span class="text-red-500">*</span> 入库类型</span>
            <select v-model="form.inType" class="flex-1 h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none">
              <option v-for="type in inTypes" :key="type.value" :value="type.value">{{ type.label }}</option>
            </select>
          </label>
          <label class="flex items-center gap-3 text-sm text-gray-600">
            <span class="w-20 text-right">往来对象</span>
            <select v-model="form.bizId" class="flex-1 h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none">
              <option value="">{{ Number(form.inType) === 2 ? '选择客户' : '选择供应商' }}</option>
              <option v-for="item in bizOptions" :key="item.supplierId || item.customerId" :value="item.supplierId || item.customerId">
                {{ item.supplierName || item.customerName }}
              </option>
            </select>
          </label>
          <label class="flex items-center gap-3 text-sm text-gray-600">
            <span class="w-20 text-right"><span class="text-red-500">*</span> 仓库</span>
            <select v-model="form.warehouseId" class="flex-1 h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none">
              <option value="">请选择</option>
              <option v-for="item in warehouses" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseName }}</option>
            </select>
          </label>
          <label class="flex items-center gap-3 text-sm text-gray-600">
            <span class="w-20 text-right">备注</span>
            <input v-model="form.remark" class="flex-1 h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none" placeholder="选填" />
          </label>
        </div>

        <div class="border border-gray-200 rounded-lg overflow-hidden">
          <div class="flex items-center justify-between px-3 py-2 bg-gray-50">
            <span class="text-sm font-medium text-gray-700">入库明细（合计 {{ totalQty }}）</span>
            <button type="button" class="text-sm text-[var(--color-primary)] hover:underline" @click="addItem">+ 添加明细</button>
          </div>
          <table class="w-full text-xs text-gray-600">
            <thead><tr class="bg-gray-50 text-gray-500">
              <th class="px-2 py-2 text-left">商品</th><th class="px-2 py-2 w-20">数量</th>
              <th class="px-2 py-2 w-20">单价</th><th class="px-2 py-2 w-24">批次号</th>
              <th class="px-2 py-2 w-32">生产日期</th><th class="px-2 py-2 w-32">失效日期</th>
              <th class="px-2 py-2 w-28">上架库位</th><th class="px-2 py-2 w-12">操作</th>
            </tr></thead>
            <tbody>
              <tr v-for="(item, index) in form.itemList" :key="index" class="border-t border-gray-100">
                <td class="px-2 py-1"><select v-model="item.goodsId" class="w-full h-8 px-2 border border-gray-300 rounded text-xs"><option value="">请选择</option><option v-for="g in goods" :key="g.goodsId" :value="g.goodsId">{{ g.goodsName }}</option></select></td>
                <td class="px-2 py-1"><input v-model="item.qty" type="number" min="1" class="w-full h-8 px-2 border border-gray-300 rounded text-xs" /></td>
                <td class="px-2 py-1"><input v-model="item.price" type="number" step="0.01" class="w-full h-8 px-2 border border-gray-300 rounded text-xs" /></td>
                <td class="px-2 py-1"><input v-model="item.batchNo" class="w-full h-8 px-2 border border-gray-300 rounded text-xs" /></td>
                <td class="px-2 py-1"><input v-model="item.productionDate" type="date" class="w-full h-8 px-2 border border-gray-300 rounded text-xs" /></td>
                <td class="px-2 py-1"><input v-model="item.expireDate" type="date" class="w-full h-8 px-2 border border-gray-300 rounded text-xs" /></td>
                <td class="px-2 py-1"><select v-model="item.locationId" class="w-full h-8 px-2 border border-gray-300 rounded text-xs"><option value="">请选择</option><option v-for="l in formLocations" :key="l.locationId" :value="l.locationId">{{ l.locationCode }}（{{ l.areaName }}）</option></select></td>
                <td class="px-2 py-1 text-center"><button type="button" class="text-red-500" @click="removeItem(index)">×</button></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="flex justify-end gap-3 pt-2">
          <button type="button" class="h-9 px-5 rounded-lg border border-gray-300 text-sm text-gray-600 bg-white" @click="dialogOpen = false">取消</button>
          <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)] disabled:opacity-50" :disabled="submitting">{{ submitting ? '保存中...' : '保存' }}</button>
        </div>
      </form>
    </Modal>

    <Modal v-model:open="detailOpen" title="入库单详情" width="900px">
      <div v-if="detail">
        <div class="grid grid-cols-3 gap-3 mb-4 text-sm">
          <p><span class="text-gray-400">单号：</span>{{ detail.stockInNo }}</p>
          <p><span class="text-gray-400">类型：</span>{{ detail.inTypeName }}</p>
          <p><span class="text-gray-400">状态：</span>{{ statusMap[detail.status]?.label }}</p>
          <p><span class="text-gray-400">仓库：</span>{{ detail.warehouseName }}</p>
          <p><span class="text-gray-400">往来对象：</span>{{ detail.bizName || '-' }}</p>
          <p><span class="text-gray-400">总数量：</span>{{ detail.totalQty }}</p>
        </div>
        <table class="w-full text-sm border border-gray-200">
          <thead><tr class="bg-gray-50 text-gray-500">
            <th class="px-2 py-2 text-left">商品</th><th class="px-2 py-2">数量</th><th class="px-2 py-2">单价</th>
            <th class="px-2 py-2">批次</th><th class="px-2 py-2">库位</th>
          </tr></thead>
          <tbody>
            <tr v-for="item in detail.itemList" :key="item.itemId" class="border-t border-gray-100">
              <td class="px-2 py-2">{{ item.goodsName }} <span class="text-gray-400">（{{ item.goodsCode }}）</span></td>
              <td class="px-2 py-2 text-center">{{ item.qty }}</td>
              <td class="px-2 py-2 text-center">{{ item.price ?? '-' }}</td>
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
        <h1 class="print-doc-title">入库单</h1>
        <p class="print-doc-subtitle">单据编号：{{ printDetail.stockInNo }}　打印时间：{{ formatPrintTime() }}</p>
        <table class="print-doc-meta">
          <tbody>
            <tr>
              <td class="label">入库类型</td><td class="value">{{ printDetail.inTypeName }}</td>
              <td class="label">仓库</td><td class="value">{{ printDetail.warehouseName || '-' }}</td>
            </tr>
            <tr>
              <td class="label">往来对象</td><td class="value">{{ printDetail.bizName || '-' }}</td>
              <td class="label">总数量</td><td class="value">{{ printDetail.totalQty }}</td>
            </tr>
            <tr>
              <td class="label">备注</td><td class="value" colspan="3">{{ printDetail.remark || '-' }}</td>
            </tr>
          </tbody>
        </table>
        <div class="print-doc-section-title">入库明细</div>
        <table class="print-doc-table">
          <thead>
            <tr>
              <th>序号</th><th>商品编码</th><th>商品名称</th><th>规格</th>
              <th>数量</th><th>单价</th><th>金额</th><th>批次号</th>
              <th>生产日期</th><th>失效日期</th><th>库位</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in printDetail.itemList" :key="item.itemId || index">
              <td>{{ index + 1 }}</td>
              <td>{{ item.goodsCode }}</td>
              <td class="left">{{ item.goodsName }}</td>
              <td>{{ item.spec || '-' }}</td>
              <td>{{ item.qty }}</td>
              <td>{{ item.price ?? '-' }}</td>
              <td>{{ itemAmountText(item) }}</td>
              <td>{{ item.batchNo || '-' }}</td>
              <td>{{ item.productionDate || '-' }}</td>
              <td>{{ item.expireDate || '-' }}</td>
              <td>{{ item.locationCode }}</td>
            </tr>
          </tbody>
        </table>
        <div class="print-doc-summary">金额合计：{{ totalAmount ?? '-' }}</div>
        <div class="print-doc-sign">
          <span>制单人：{{ printDetail.createBy || '-' }}</span>
          <span>审核人：____________</span>
          <span>经手人：____________</span>
        </div>
      </div>
      <template #footer>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]" @click="doPrint">打印</button>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="printOpen = false">关闭</button>
      </template>
    </Modal>
  </div>
</template>
