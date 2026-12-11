<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'
import Pagination from '@/components/Pagination/index.vue'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import { selectWarehouseAll } from '@/api/wms/warehouse'
import { selectAreaAll } from '@/api/wms/area'
import { selectLocationAll } from '@/api/wms/location'
import { selectGoodsListAll } from '@/api/goods'
import { selectCategoryList } from '@/api/category'
import {
  selectInventoryList, selectInventoryLogList, selectStockAlertList,
  adjustStock, transferStock,
  createStockCheck, selectStockCheckDetail, submitStockCheck,
  selectAdjustList, selectTransferList, selectCheckList,
} from '@/api/wms/inventory'

const tabs = [
  { key: 'inventory', label: '库存查询' },
  { key: 'alert', label: '库存预警' },
  { key: 'adjust', label: '调整记录' },
  { key: 'transfer', label: '移库记录' },
  { key: 'check', label: '盘点记录' },
  { key: 'log', label: '库存流水' },
]
const activeTab = ref('inventory')

function createState(query) {
  return reactive({ list: [], total: 0, loading: false, query: reactive({ pageNum: 1, pageSize: 10, ...query }) })
}
const states = {
  inventory: createState({ warehouseId: '', areaId: '', locationId: '', goodsId: '', batchNo: '', keyword: '', stockStatus: '' }),
  alert: createState({ alertType: '' }),
  adjust: createState({ warehouseId: '', goodsId: '' }),
  transfer: createState({ warehouseId: '', goodsId: '' }),
  check: createState({ warehouseId: '', goodsId: '', status: '', scope: '' }),
  log: createState({ bizType: '', bizNo: '', goodsId: '', warehouseId: '', beginTime: '', endTime: '' }),
}
const current = computed(() => states[activeTab.value])

const warehouses = ref([])
const areas = ref([])
const locations = ref([])
const goods = ref([])
const categories = ref([])
const bizTypeNames = { 1: '入库', 2: '出库', 3: '调整', 4: '移库', 5: '盘点' }
const checkScopes = [
  { value: 1, label: '全仓盘点' },
  { value: 2, label: '按库区' },
  { value: 3, label: '按商品分类' },
  { value: 4, label: '按指定商品' },
]
const checkStatusMap = {
  0: { label: '待盘点', cls: 'bg-gray-100 text-gray-600' },
  1: { label: '盘点中', cls: 'bg-amber-100 text-amber-700' },
  2: { label: '待审核', cls: 'bg-blue-100 text-blue-700' },
  3: { label: '已完成', cls: 'bg-green-100 text-green-700' },
  4: { label: '已取消', cls: 'bg-red-100 text-red-600' },
}

const dialog = ref('')
const submitting = ref(false)
const adjustForm = reactive({ warehouseId: '', locationId: '', goodsId: '', batchNo: '', changeQty: '', reason: '', remark: '' })
const transferForm = reactive({ warehouseId: '', fromLocationId: '', toLocationId: '', goodsId: '', batchNo: '', qty: '', remark: '' })
const checkCreateForm = reactive({ warehouseId: '', scope: 1, areaId: '', categoryId: '', goodsIds: [], remark: '' })
const checkSubmit = reactive({ checkId: null, detail: null, itemList: [] })

const modalTitle = computed(() => ({
  adjust: '库存调整', transfer: '库存移库',
  checkCreate: '创建盘点单', checkSubmit: `录入实盘数量${checkSubmit.detail?.checkNo ? '（' + checkSubmit.detail.checkNo + '）' : ''}`,
}[dialog.value] || ''))
const dialogOpen = computed({
  get: () => !!dialog.value,
  set: (value) => { if (!value) dialog.value = '' },
})

function inWarehouse(list, warehouseId) {
  return list.filter(item => (
    warehouseId !== '' && String(item.warehouseId) === String(warehouseId)
  ))
}
const adjustLocations = computed(() => inWarehouse(locations.value, adjustForm.warehouseId))
const transferLocations = computed(() => inWarehouse(locations.value, transferForm.warehouseId))
const checkAreas = computed(() => inWarehouse(areas.value, checkCreateForm.warehouseId))
const alertAreas = computed(() => areas.value.filter(item => (
  states.inventory.query.warehouseId === ''
  || String(item.warehouseId) === String(states.inventory.query.warehouseId)
)))
const alertLocations = computed(() => locations.value.filter(item => (
  states.inventory.query.warehouseId === ''
  || String(item.warehouseId) === String(states.inventory.query.warehouseId)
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
    const [w, a, l, g, c] = await Promise.all([
      selectWarehouseAll(), selectAreaAll(), selectLocationAll(),
      selectGoodsListAll(), selectCategoryList({ pageNum: 1, pageSize: 1000 }),
    ])
    warehouses.value = rowsOf(payload(w))
    areas.value = rowsOf(payload(a))
    locations.value = rowsOf(payload(l))
    goods.value = rowsOf(payload(g))
    categories.value = rowsOf(payload(c))
  } catch (error) { showError(error, '基础数据加载失败') }
}

async function loadTab(key) {
  const state = states[key]
  state.loading = true
  try {
    const fetchers = {
      inventory: selectInventoryList, alert: selectStockAlertList,
      adjust: selectAdjustList, transfer: selectTransferList,
      check: selectCheckList, log: selectInventoryLogList,
    }
    const data = payload(await fetchers[key](state.query))
    state.list = rowsOf(data)
    state.total = Number((data?.data ?? data)?.total ?? state.list.length)
  } catch (error) {
    showError(error, '数据加载失败')
    state.list = []
  } finally { state.loading = false }
}

function search(key) { states[key].query.pageNum = 1; loadTab(key) }
function reset(key) {
  const defaults = {
    inventory: { warehouseId: '', areaId: '', locationId: '', goodsId: '', batchNo: '', keyword: '', stockStatus: '' },
    alert: { alertType: '' },
    adjust: { warehouseId: '', goodsId: '' },
    transfer: { warehouseId: '', goodsId: '' },
    check: { warehouseId: '', goodsId: '', status: '', scope: '' },
    log: { bizType: '', bizNo: '', goodsId: '', warehouseId: '', beginTime: '', endTime: '' },
  }
  Object.assign(states[key].query, { pageNum: 1, pageSize: 10, ...defaults[key] })
  loadTab(key)
}

function switchTab(key) {
  activeTab.value = key
  if (!states[key].list.length) loadTab(key)
}

function openDialog(type, row = null) {
  dialog.value = type
  if (type === 'adjust') {
    Object.assign(adjustForm, {
      warehouseId: row?.warehouseId || '', locationId: row?.locationId || '',
      goodsId: row?.goodsId || '', batchNo: row?.batchNo || '',
      changeQty: '', reason: '', remark: '',
    })
  } else if (type === 'transfer') {
    Object.assign(transferForm, {
      warehouseId: row?.warehouseId || '', fromLocationId: row?.locationId || '',
      toLocationId: '', goodsId: row?.goodsId || '', batchNo: row?.batchNo || '',
      qty: '', remark: '',
    })
  } else if (type === 'checkCreate') {
    Object.assign(checkCreateForm, {
      warehouseId: row?.warehouseId || '',
      scope: row ? 4 : 1,
      areaId: '', categoryId: '',
      goodsIds: row?.goodsId ? [String(row.goodsId)] : [],
      remark: '',
    })
  }
}

async function openCheckSubmit(checkId) {
  try {
    const data = payload(await selectStockCheckDetail(checkId))
    const detailData = data?.data ?? data
    if (!detailData) { ElMessage.error('未找到该盘点单'); return }
    checkSubmit.checkId = detailData.checkId
    checkSubmit.detail = detailData
    // 默认实盘数=账面数，用户只需改有差异的行
    checkSubmit.itemList = (detailData.itemList || []).map(item => ({
      ...item,
      actualQty: item.actualQty ?? item.bookQty,
    }))
    dialog.value = 'checkSubmit'
  } catch (error) { showError(error, '盘点单加载失败') }
}

async function submitDialog() {
  submitting.value = true
  try {
    let result
    let successMsg = ''
    if (dialog.value === 'adjust') {
      if (!adjustForm.changeQty || Number(adjustForm.changeQty) === 0) { ElMessage.warning('请输入非零变动数量'); return }
      if (!adjustForm.reason) { ElMessage.warning('请填写调整原因'); return }
      result = await adjustStock({ ...adjustForm, changeQty: Number(adjustForm.changeQty) })
      successMsg = '调整成功'
    } else if (dialog.value === 'transfer') {
      if (!transferForm.fromLocationId || !transferForm.toLocationId) { ElMessage.warning('请选择源库位和目标库位'); return }
      if (!Number(transferForm.qty) || Number(transferForm.qty) <= 0) { ElMessage.warning('移库数量必须大于0'); return }
      result = await transferStock({ ...transferForm, qty: Number(transferForm.qty) })
      successMsg = '移库成功'
    } else if (dialog.value === 'checkCreate') {
      const scope = Number(checkCreateForm.scope)
      if (!checkCreateForm.warehouseId) { ElMessage.warning('请选择仓库'); return }
      if (scope === 2 && !checkCreateForm.areaId) { ElMessage.warning('请选择库区'); return }
      if (scope === 3 && !checkCreateForm.categoryId) { ElMessage.warning('请选择商品分类'); return }
      if (scope === 4 && !checkCreateForm.goodsIds.length) { ElMessage.warning('请选择要盘点的商品'); return }
      result = await createStockCheck({
        warehouseId: checkCreateForm.warehouseId,
        scope,
        areaId: scope === 2 ? checkCreateForm.areaId : null,
        categoryId: scope === 3 ? checkCreateForm.categoryId : null,
        goodsIds: scope === 4 ? checkCreateForm.goodsIds.join(',') : null,
        remark: checkCreateForm.remark,
      })
      const info = payload(result)?.data ?? payload(result)
      await openCheckSubmit(info.checkId)
      ElMessage.success('盘点单已创建，请录入实盘数量')
      // openCheckSubmit 会把 dialog 切成 checkSubmit，此处不关闭
      Object.keys(states).forEach(key => { states[key].list = []; states[key].query.pageNum = 1 })
      loadTab('check')
      return
    } else {
      if (!checkSubmit.itemList.length) { ElMessage.warning('盘点单没有明细'); return }
      for (const [index, item] of checkSubmit.itemList.entries()) {
        if (item.actualQty === '' || item.actualQty == null || Number(item.actualQty) < 0) {
          ElMessage.warning(`第${index + 1}行：请输入有效的实盘数量`); return
        }
      }
      result = await submitStockCheck({
        checkId: checkSubmit.checkId,
        itemList: checkSubmit.itemList.map(row => ({
          itemId: row.itemId, actualQty: Number(row.actualQty),
        })),
      })
      successMsg = '盘点提交成功'
    }
    const data = payload(result)
    ElMessage.success(data?.msg || successMsg || '操作成功')
    dialog.value = ''
    Object.keys(states).forEach(key => { states[key].list = []; states[key].query.pageNum = 1 })
    loadTab(activeTab.value)
    loadTab('inventory')
  } catch (error) { showError(error, '操作失败') } finally { submitting.value = false }
}

function statusClass(row) {
  if (row.stockStatus === 'low') return 'bg-red-100 text-red-700'
  if (row.stockStatus === 'over') return 'bg-amber-100 text-amber-700'
  return 'bg-green-100 text-green-700'
}
function diffClass(value) {
  return value > 0 ? 'text-red-500' : value < 0 ? 'text-green-600' : ''
}

onMounted(() => { loadOptions(); loadTab('inventory') })
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="inventory" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">库存业务 / 库存查询</div>
      <section class="p-5 rounded-xl bg-white shadow-sm">
        <div class="flex flex-wrap gap-2 mb-4 border-b border-gray-200">
          <button v-for="tab in tabs" :key="tab.key"
            class="px-4 py-2 text-sm rounded-t-lg"
            :class="activeTab === tab.key ? 'text-[var(--color-primary)] border-b-2 border-[var(--color-primary)] font-medium bg-blue-50/50' : 'text-gray-500 hover:text-gray-700'"
            @click="switchTab(tab.key)">{{ tab.label }}</button>
        </div>

        <!-- 库存查询 -->
        <template v-if="activeTab === 'inventory'">
          <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="search('inventory')">
            <select v-model="states.inventory.query.warehouseId" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部仓库</option>
              <option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option>
            </select>
            <select v-model="states.inventory.query.areaId" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部库区</option>
              <option v-for="a in alertAreas" :key="a.areaId" :value="a.areaId">{{ a.areaName }}</option>
            </select>
            <select v-model="states.inventory.query.locationId" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部库位</option>
              <option v-for="l in alertLocations" :key="l.locationId" :value="l.locationId">{{ l.locationCode }}</option>
            </select>
            <input v-model.trim="states.inventory.query.keyword" placeholder="商品名称/编码" class="h-9 px-3 border border-gray-300 rounded-lg text-sm" />
            <input v-model.trim="states.inventory.query.batchNo" placeholder="批次号" class="h-9 px-3 border border-gray-300 rounded-lg text-sm" />
            <select v-model="states.inventory.query.stockStatus" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部状态</option><option value="normal">正常</option><option value="low">低于下限</option><option value="over">超出上限</option>
            </select>
            <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white" @click="reset('inventory')">重置</button>
          </form>
          <div class="flex flex-wrap gap-2 mb-3">
            <button class="h-9 px-4 rounded-lg text-sm text-white bg-[var(--color-primary)]" @click="openDialog('adjust')">库存调整</button>
            <button class="h-9 px-4 rounded-lg text-sm text-blue-700 border border-blue-300 bg-white" @click="openDialog('transfer')">移库</button>
            <button class="h-9 px-4 rounded-lg text-sm text-green-700 border border-green-300 bg-white" @click="openDialog('checkCreate')">创建盘点单</button>
          </div>
          <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
            <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
              <thead><tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-left">仓库</th><th class="px-3 py-3 text-left">库区/库位</th>
                <th class="px-3 py-3 text-left">商品</th><th class="px-3 py-3 text-left">规格</th>
                <th class="px-3 py-3 text-left">批次</th><th class="px-3 py-3 text-left">在库</th>
                <th class="px-3 py-3 text-left">冻结</th><th class="px-3 py-3 text-left">可用</th>
                <th class="px-3 py-3 text-left">安全库存</th><th class="px-3 py-3 text-left">状态</th>
                <th class="px-3 py-3 text-left">更新时间</th><th class="px-3 py-3 text-left">操作</th>
              </tr></thead>
              <tbody>
                <tr v-for="row in states.inventory.list" :key="row.inventoryId" class="border-b border-gray-100 hover:bg-gray-50">
                  <td class="px-3 py-3">{{ row.warehouseName }}</td>
                  <td class="px-3 py-3">{{ row.areaName }} / {{ row.locationCode }}</td>
                  <td class="px-3 py-3">{{ row.goodsName }}<span class="text-gray-400 text-xs">（{{ row.goodsCode }}）</span></td>
                  <td class="px-3 py-3">{{ row.spec || '-' }}</td>
                  <td class="px-3 py-3">{{ row.batchNo || '-' }}</td>
                  <td class="px-3 py-3 font-medium">{{ row.qty }}</td>
                  <td class="px-3 py-3">{{ row.frozenQty }}</td>
                  <td class="px-3 py-3">{{ row.availableQty }}</td>
                  <td class="px-3 py-3">{{ row.minStock }} ~ {{ row.maxStock ?? '∞' }}</td>
                  <td class="px-3 py-3"><span class="px-2 py-1 rounded-full text-xs" :class="statusClass(row)">{{ row.statusName }}</span></td>
                  <td class="px-3 py-3">{{ row.updateTime }}</td>
                  <td class="px-3 py-3 space-x-3">
                    <button class="text-[var(--color-primary)] hover:underline" @click="openDialog('adjust', row)">调整</button>
                    <button class="text-blue-600 hover:underline" @click="openDialog('transfer', row)">移库</button>
                    <button class="text-green-600 hover:underline" @click="openDialog('checkCreate', row)">盘点该商品</button>
                  </td>
                </tr>
                <tr v-if="!states.inventory.loading && !states.inventory.list.length"><td colspan="12" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
              </tbody>
            </table>
            <div v-if="states.inventory.loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
          </div>
          <Pagination v-model:page-num="states.inventory.query.pageNum" v-model:page-size="states.inventory.query.pageSize" :total="states.inventory.total" @change="loadTab('inventory')" />
        </template>

        <!-- 预警 -->
        <template v-else-if="activeTab === 'alert'">
          <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="search('alert')">
            <select v-model="states.alert.query.alertType" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部预警</option><option value="low">低于安全库存</option><option value="over">超出库存上限</option>
            </select>
            <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white" @click="reset('alert')">重置</button>
          </form>
          <div class="overflow-x-auto rounded-lg border border-gray-100">
            <table class="w-full text-sm text-gray-600 whitespace-nowrap">
              <thead><tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-left">预警类型</th><th class="px-3 py-3 text-left">商品</th>
                <th class="px-3 py-3 text-left">仓库</th><th class="px-3 py-3 text-left">当前库存</th>
                <th class="px-3 py-3 text-left">安全范围</th><th class="px-3 py-3 text-left">单位</th>
              </tr></thead>
              <tbody>
                <tr v-for="row in states.alert.list" :key="row.goodsId + '-' + row.warehouseId" class="border-b border-gray-100 hover:bg-gray-50">
                  <td class="px-3 py-3"><span class="px-2 py-1 rounded-full text-xs" :class="row.alertType === 'low' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'">{{ row.alertName }}</span></td>
                  <td class="px-3 py-3">{{ row.goodsName }}（{{ row.goodsCode }}）</td>
                  <td class="px-3 py-3">{{ row.warehouseName }}</td>
                  <td class="px-3 py-3 font-medium">{{ row.qty }}</td>
                  <td class="px-3 py-3">{{ row.minStock }} ~ {{ row.maxStock ?? '∞' }}</td>
                  <td class="px-3 py-3">{{ row.unit || '-' }}</td>
                </tr>
                <tr v-if="!states.alert.list.length"><td colspan="6" class="px-3 py-9 text-center text-gray-400">暂无预警</td></tr>
              </tbody>
            </table>
          </div>
          <Pagination v-model:page-num="states.alert.query.pageNum" v-model:page-size="states.alert.query.pageSize" :total="states.alert.total" @change="loadTab('alert')" />
        </template>

        <!-- 调整 / 移库 / 盘点记录 -->
        <template v-else-if="activeTab === 'adjust' || activeTab === 'transfer' || activeTab === 'check'">
          <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="search(activeTab)">
            <select v-model="states[activeTab].query.warehouseId" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部仓库</option>
              <option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option>
            </select>
            <select v-model="states[activeTab].query.goodsId" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部商品</option>
              <option v-for="g in goods" :key="g.goodsId" :value="g.goodsId">{{ g.goodsName }}</option>
            </select>
            <template v-if="activeTab === 'check'">
              <select v-model="states.check.query.scope" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
                <option value="">全部范围</option>
                <option v-for="s in checkScopes" :key="s.value" :value="s.value">{{ s.label }}</option>
              </select>
              <select v-model="states.check.query.status" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
                <option value="">全部状态</option>
                <option v-for="(item, key) in checkStatusMap" :key="key" :value="key">{{ item.label }}</option>
              </select>
            </template>
            <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white" @click="reset(activeTab)">重置</button>
          </form>
          <div class="flex flex-wrap gap-2 mb-3" v-if="activeTab === 'check'">
            <button class="h-9 px-4 rounded-lg text-sm text-green-700 border border-green-300 bg-white" @click="openDialog('checkCreate')">创建盘点单</button>
          </div>
          <div class="overflow-x-auto rounded-lg border border-gray-100">
            <table class="w-full text-sm text-gray-600 whitespace-nowrap">
              <thead><tr class="bg-gray-50 text-gray-600">
                <template v-if="activeTab === 'adjust'">
                  <th class="px-3 py-3 text-left">调整单号</th><th class="px-3 py-3 text-left">商品</th><th class="px-3 py-3 text-left">库位</th>
                  <th class="px-3 py-3 text-left">调整前</th><th class="px-3 py-3 text-left">变动</th><th class="px-3 py-3 text-left">调整后</th>
                  <th class="px-3 py-3 text-left">原因</th><th class="px-3 py-3 text-left">操作人</th><th class="px-3 py-3 text-left">时间</th>
                </template>
                <template v-else-if="activeTab === 'transfer'">
                  <th class="px-3 py-3 text-left">移库单号</th><th class="px-3 py-3 text-left">商品</th><th class="px-3 py-3 text-left">源库位</th>
                  <th class="px-3 py-3 text-left">目标库位</th><th class="px-3 py-3 text-left">数量</th><th class="px-3 py-3 text-left">操作人</th><th class="px-3 py-3 text-left">时间</th>
                </template>
                <template v-else>
                  <th class="px-3 py-3 text-left">盘点单号</th><th class="px-3 py-3 text-left">范围</th>
                  <th class="px-3 py-3 text-left">仓库</th><th class="px-3 py-3 text-left">条件</th>
                  <th class="px-3 py-3 text-left">明细数</th><th class="px-3 py-3 text-left">状态</th>
                  <th class="px-3 py-3 text-left">制单人</th><th class="px-3 py-3 text-left">创建时间</th><th class="px-3 py-3 text-left">操作</th>
                </template>
              </tr></thead>
              <tbody>
                <template v-if="activeTab === 'adjust'">
                  <tr v-for="row in states.adjust.list" :key="row.adjustId" class="border-b border-gray-100 hover:bg-gray-50">
                    <td class="px-3 py-3">{{ row.adjustNo }}</td><td class="px-3 py-3">{{ row.goodsName }}</td>
                    <td class="px-3 py-3">{{ row.locationCode }}</td><td class="px-3 py-3">{{ row.beforeQty }}</td>
                    <td class="px-3 py-3" :class="diffClass(row.changeQty)">{{ row.changeQty > 0 ? '+' : '' }}{{ row.changeQty }}</td>
                    <td class="px-3 py-3">{{ row.afterQty }}</td><td class="px-3 py-3">{{ row.reason }}</td>
                    <td class="px-3 py-3">{{ row.createBy }}</td><td class="px-3 py-3">{{ row.createTime }}</td>
                  </tr>
                </template>
                <template v-else-if="activeTab === 'transfer'">
                  <tr v-for="row in states.transfer.list" :key="row.moveId" class="border-b border-gray-100 hover:bg-gray-50">
                    <td class="px-3 py-3">{{ row.moveNo }}</td><td class="px-3 py-3">{{ row.goodsName }}</td>
                    <td class="px-3 py-3">{{ row.fromLocationCode }}</td><td class="px-3 py-3">{{ row.toLocationCode }}</td>
                    <td class="px-3 py-3">{{ row.qty }}</td><td class="px-3 py-3">{{ row.createBy }}</td><td class="px-3 py-3">{{ row.createTime }}</td>
                  </tr>
                </template>
                <template v-else>
                  <tr v-for="row in states.check.list" :key="row.checkId" class="border-b border-gray-100 hover:bg-gray-50">
                    <td class="px-3 py-3">{{ row.checkNo }}</td>
                    <td class="px-3 py-3">{{ row.scopeName }}</td>
                    <td class="px-3 py-3">{{ row.warehouseName }}</td>
                    <td class="px-3 py-3">{{ row.areaName || row.categoryName || row.goodsIds || '-' }}</td>
                    <td class="px-3 py-3">{{ row.totalItems }}</td>
                    <td class="px-3 py-3"><span class="px-2 py-1 rounded-full text-xs" :class="checkStatusMap[row.status]?.cls">{{ checkStatusMap[row.status]?.label }}</span></td>
                    <td class="px-3 py-3">{{ row.createBy }}</td><td class="px-3 py-3">{{ row.createTime }}</td>
                    <td class="px-3 py-3">
                      <button class="text-green-600 hover:underline" @click="openCheckSubmit(row.checkId)">
                        {{ [0, 1].includes(row.status) ? '录入实盘' : '查看明细' }}
                      </button>
                    </td>
                  </tr>
                </template>
                <tr v-if="!states[activeTab].list.length"><td colspan="10" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
              </tbody>
            </table>
          </div>
          <Pagination v-model:page-num="states[activeTab].query.pageNum" v-model:page-size="states[activeTab].query.pageSize" :total="states[activeTab].total" @change="loadTab(activeTab)" />
        </template>

        <!-- 流水 -->
        <template v-else>
          <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="search('log')">
            <select v-model="states.log.query.bizType" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部业务</option>
              <option v-for="(name, key) in bizTypeNames" :key="key" :value="key">{{ name }}</option>
            </select>
            <select v-model="states.log.query.warehouseId" class="h-9 px-3 border border-gray-300 bg-white rounded-lg text-sm">
              <option value="">全部仓库</option>
              <option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option>
            </select>
            <input v-model.trim="states.log.query.bizNo" placeholder="业务单号" class="h-9 px-3 border border-gray-300 rounded-lg text-sm" />
            <input v-model="states.log.query.beginTime" type="date" class="h-9 px-3 border border-gray-300 rounded-lg text-sm" />
            <span class="text-gray-400">~</span>
            <input v-model="states.log.query.endTime" type="date" class="h-9 px-3 border border-gray-300 rounded-lg text-sm" />
            <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm text-gray-600 border border-gray-300 bg-white" @click="reset('log')">重置</button>
          </form>
          <div class="overflow-x-auto rounded-lg border border-gray-100">
            <table class="w-full text-sm text-gray-600 whitespace-nowrap">
              <thead><tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-left">业务单号</th><th class="px-3 py-3 text-left">业务类型</th>
                <th class="px-3 py-3 text-left">商品</th><th class="px-3 py-3 text-left">仓库/库位</th>
                <th class="px-3 py-3 text-left">变动前</th><th class="px-3 py-3 text-left">变动量</th>
                <th class="px-3 py-3 text-left">变动后</th><th class="px-3 py-3 text-left">时间</th>
              </tr></thead>
              <tbody>
                <tr v-for="row in states.log.list" :key="row.logId" class="border-b border-gray-100 hover:bg-gray-50">
                  <td class="px-3 py-3">{{ row.bizNo }}</td><td class="px-3 py-3">{{ row.bizTypeName }}</td>
                  <td class="px-3 py-3">{{ row.goodsName }}</td>
                  <td class="px-3 py-3">{{ row.warehouseName }} / {{ row.locationCode }}</td>
                  <td class="px-3 py-3">{{ row.beforeQty }}</td>
                  <td class="px-3 py-3" :class="diffClass(row.changeQty)">{{ row.changeQty > 0 ? '+' : '' }}{{ row.changeQty }}</td>
                  <td class="px-3 py-3">{{ row.afterQty }}</td><td class="px-3 py-3">{{ row.createTime }}</td>
                </tr>
                <tr v-if="!states.log.list.length"><td colspan="8" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
              </tbody>
            </table>
          </div>
          <Pagination v-model:page-num="states.log.query.pageNum" v-model:page-size="states.log.query.pageSize" :total="states.log.total" @change="loadTab('log')" />
        </template>
      </section>
    </main>

    <Modal v-model:open="dialogOpen" :title="modalTitle" :width="dialog === 'checkSubmit' ? '980px' : '620px'">
      <form class="space-y-4" @submit.prevent="submitDialog">
        <template v-if="dialog === 'adjust'">
          <div class="grid grid-cols-2 gap-4">
            <label class="text-sm text-gray-600">仓库<select v-model="adjustForm.warehouseId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option></select></label>
            <label class="text-sm text-gray-600">库位<select v-model="adjustForm.locationId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="l in adjustLocations" :key="l.locationId" :value="l.locationId">{{ l.locationCode }}</option></select></label>
            <label class="text-sm text-gray-600">商品<select v-model="adjustForm.goodsId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="g in goods" :key="g.goodsId" :value="g.goodsId">{{ g.goodsName }}</option></select></label>
            <label class="text-sm text-gray-600">批次号<input v-model="adjustForm.batchNo" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" placeholder="选填" /></label>
            <label class="text-sm text-gray-600"><span class="text-red-500">*</span> 变动数量（正数增加/负数减少）<input v-model="adjustForm.changeQty" type="number" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" placeholder="如 10 或 -5" /></label>
            <label class="text-sm text-gray-600"><span class="text-red-500">*</span> 调整原因<input v-model="adjustForm.reason" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" placeholder="如：损耗报废" /></label>
          </div>
          <label class="block text-sm text-gray-600">备注<input v-model="adjustForm.remark" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" /></label>
        </template>
        <template v-else-if="dialog === 'transfer'">
          <div class="grid grid-cols-2 gap-4">
            <label class="text-sm text-gray-600">仓库<select v-model="transferForm.warehouseId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option></select></label>
            <label class="text-sm text-gray-600">商品<select v-model="transferForm.goodsId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="g in goods" :key="g.goodsId" :value="g.goodsId">{{ g.goodsName }}</option></select></label>
            <label class="text-sm text-gray-600">源库位<select v-model="transferForm.fromLocationId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="l in transferLocations" :key="l.locationId" :value="l.locationId">{{ l.locationCode }}</option></select></label>
            <label class="text-sm text-gray-600">目标库位<select v-model="transferForm.toLocationId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="l in transferLocations" :key="l.locationId" :value="l.locationId">{{ l.locationCode }}</option></select></label>
            <label class="text-sm text-gray-600">批次号<input v-model="transferForm.batchNo" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" /></label>
            <label class="text-sm text-gray-600"><span class="text-red-500">*</span> 移库数量<input v-model="transferForm.qty" type="number" min="1" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" /></label>
          </div>
          <label class="block text-sm text-gray-600">备注<input v-model="transferForm.remark" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" /></label>
        </template>
        <template v-else-if="dialog === 'checkCreate'">
          <p class="text-xs text-gray-400">创建时固化当前库存快照，实盘数量在下一步录入；提交后按差异调整库存并写流水。</p>
          <div class="grid grid-cols-2 gap-4">
            <label class="text-sm text-gray-600"><span class="text-red-500">*</span> 仓库<select v-model="checkCreateForm.warehouseId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="w in warehouses" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option></select></label>
            <label class="text-sm text-gray-600"><span class="text-red-500">*</span> 盘点范围<select v-model.number="checkCreateForm.scope" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option v-for="s in checkScopes" :key="s.value" :value="s.value">{{ s.label }}</option></select></label>
            <label v-if="checkCreateForm.scope === 2" class="text-sm text-gray-600"><span class="text-red-500">*</span> 库区<select v-model="checkCreateForm.areaId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="a in checkAreas" :key="a.areaId" :value="a.areaId">{{ a.areaName }}</option></select></label>
            <label v-if="checkCreateForm.scope === 3" class="text-sm text-gray-600"><span class="text-red-500">*</span> 商品分类<select v-model="checkCreateForm.categoryId" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg"><option value="">请选择</option><option v-for="c in categories" :key="c.categoryId" :value="c.categoryId">{{ c.categoryName }}</option></select></label>
            <label v-if="checkCreateForm.scope === 4" class="text-sm text-gray-600 col-span-2"><span class="text-red-500">*</span> 指定商品（可多选）<select v-model="checkCreateForm.goodsIds" multiple size="5" class="w-full px-3 py-1 border border-gray-300 rounded-lg"><option v-for="g in goods" :key="g.goodsId" :value="String(g.goodsId)">{{ g.goodsName }}（{{ g.goodsCode }}）</option></select></label>
          </div>
          <label class="block text-sm text-gray-600">备注<input v-model="checkCreateForm.remark" class="w-full h-9 px-3 mt-1 border border-gray-300 rounded-lg" /></label>
        </template>
        <template v-else>
          <div v-if="checkSubmit.detail" class="text-xs text-gray-500 flex flex-wrap gap-4">
            <span>单号：<b class="text-gray-700">{{ checkSubmit.detail.checkNo }}</b></span>
            <span>范围：{{ checkSubmit.detail.scopeName }}</span>
            <span>仓库：{{ checkSubmit.detail.warehouseName }}</span>
            <span>状态：{{ checkStatusMap[checkSubmit.detail.status]?.label }}</span>
            <span>明细数：{{ checkSubmit.detail.totalItems }}</span>
          </div>
          <div class="border border-gray-200 rounded-lg overflow-hidden">
            <div class="px-3 py-2 bg-gray-50 text-sm font-medium text-gray-700">实盘录入（默认等于账面数，只改有差异的行）</div>
            <div class="max-h-[420px] overflow-y-auto">
              <table class="w-full text-xs text-gray-600">
                <thead class="sticky top-0 bg-gray-50 text-gray-500">
                  <tr><th class="px-2 py-2 text-left">商品</th><th class="px-2 py-2">库位</th><th class="px-2 py-2">批次</th><th class="px-2 py-2">账面数</th><th class="px-2 py-2 w-28">实盘数</th><th class="px-2 py-2">差异</th></tr>
                </thead>
                <tbody>
                  <tr v-for="item in checkSubmit.itemList" :key="item.itemId" class="border-t border-gray-100">
                    <td class="px-2 py-1">{{ item.goodsName }}（{{ item.goodsCode }}）</td>
                    <td class="px-2 py-1 text-center">{{ item.locationCode }}</td>
                    <td class="px-2 py-1 text-center">{{ item.batchNo || '-' }}</td>
                    <td class="px-2 py-1 text-center">{{ item.bookQty }}</td>
                    <td class="px-2 py-1"><input v-model="item.actualQty" type="number" min="0" class="w-full h-8 px-2 border border-gray-300 rounded" /></td>
                    <td class="px-2 py-1 text-center" :class="diffClass(Number(item.actualQty) - item.bookQty)">
                      {{ Number(item.actualQty) - item.bookQty > 0 ? '+' : '' }}{{ Number(item.actualQty) - item.bookQty }}
                    </td>
                  </tr>
                  <tr v-if="!checkSubmit.itemList.length"><td colspan="6" class="px-2 py-6 text-center text-gray-400">暂无明细</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
        <div class="flex justify-end gap-3 pt-2">
          <button type="button" class="h-9 px-5 rounded-lg border border-gray-300 text-sm text-gray-600 bg-white" @click="dialog = ''">取消</button>
          <button type="submit" class="h-9 px-5 rounded-lg text-sm text-white bg-[var(--color-primary)]" :disabled="submitting">
            {{ submitting ? '提交中...' : (dialog === 'checkCreate' ? '生成盘点单' : '确定') }}
          </button>
        </div>
      </form>
    </Modal>
  </div>
</template>
