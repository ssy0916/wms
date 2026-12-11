<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  selectWarehouseList,
  selectWarehouseAll,
  selectWarehouseTree,
  selectWarehouseByWarehouseId,
  insertWarehouse,
  updateWarehouse,
  deleteWarehouseByWarehouseIds,
} from '@/api/wms/warehouse'
import {
  selectAreaList,
  selectAreaAll,
  selectAreaByAreaId,
  insertArea,
  updateArea,
  deleteAreaByAreaIds,
} from '@/api/wms/area'
import {
  selectLocationList,
  selectLocationByLocationId,
  insertLocation,
  updateLocation,
  deleteLocationByLocationIds,
} from '@/api/wms/location'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'
import Pagination from '@/components/Pagination/index.vue'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import WarehouseTreeNode from './WarehouseTreeNode.vue'
import { selectInventoryList } from '@/api/wms/inventory'

const areaTypes = [
  { value: 1, label: '存储区' },
  { value: 2, label: '拣货区' },
  { value: 3, label: '暂存区' },
  { value: 4, label: '不合格品区' },
  { value: 5, label: '退货区' },
]
const locationTypes = [
  { value: 1, label: '存储' },
  { value: 2, label: '拣货' },
  { value: 3, label: '暂存' },
  { value: 4, label: '不合格' },
]
const typeNames = {
  warehouse: '仓库',
  area: '库区',
  location: '库位',
}
const idKeys = {
  warehouse: 'warehouseId',
  area: 'areaId',
  location: 'locationId',
}

function createListState(query) {
  return reactive({
    list: [],
    total: 0,
    loading: false,
    selectedIds: new Set(),
    query: reactive({ pageNum: 1, pageSize: 10, ...query }),
  })
}

const activeTab = ref('warehouse')
const loadedTabs = reactive({ warehouse: true, area: false, location: false })
const states = {
  warehouse: createListState({ warehouseCode: '', warehouseName: '' }),
  area: createListState({ warehouseId: '', areaCode: '', areaName: '', areaType: '' }),
  location: createListState({ warehouseId: '', areaId: '', locationCode: '', locationType: '' }),
}
const currentState = computed(() => states[activeTab.value])
const currentIds = computed(() => [...currentState.value.selectedIds])
const single = computed(() => currentIds.value.length !== 1)
const multiple = computed(() => currentIds.value.length === 0)
const isAllSelected = computed(() => (
  currentState.value.list.length > 0 && currentIds.value.length === currentState.value.list.length
))

const treeData = ref([])
const treeLoading = ref(false)
const selectedTree = reactive({ type: '', id: null, name: '' })
const warehouseOptions = ref([])
const areaOptions = ref([])
const deleting = reactive({ warehouse: false, area: false, location: false })
const detailLoading = reactive({ warehouse: false, area: false, location: false })

// 仓库 / 库区 / 库位 → 直接查看对应货物库存
const stockModalOpen = ref(false)
const stockLoading = ref(false)
const stockRows = ref([])
const stockScope = reactive({ warehouseId: '', areaId: '', locationId: '', label: '' })

async function openStockScope(type, row = null) {
  if (type === 'selected') {
    if (!selectedTree.type) return
    stockScope.warehouseId = selectedTree.type === 'warehouse' ? selectedTree.id : ''
    stockScope.areaId = selectedTree.type === 'area' ? selectedTree.id : ''
    stockScope.locationId = selectedTree.type === 'location' ? selectedTree.id : ''
    stockScope.label = `${typeNames[selectedTree.type]}：${selectedTree.name || selectedTree.id}`
  } else {
    stockScope.warehouseId = type === 'warehouse' ? row.warehouseId : (row.warehouseId || '')
    stockScope.areaId = type === 'area' ? row.areaId : ''
    stockScope.locationId = type === 'location' ? row.locationId : ''
    const labelValue = type === 'warehouse' ? row.warehouseName
      : type === 'area' ? row.areaName : row.locationCode
    stockScope.label = `${typeNames[type]}：${labelValue || ''}`
  }
  stockModalOpen.value = true
  stockLoading.value = true
  try {
    const response = await selectInventoryList({
      pageNum: 1, pageSize: 100,
      warehouseId: stockScope.warehouseId,
      areaId: stockScope.areaId,
      locationId: stockScope.locationId,
    })
    const data = assertSuccess(response, '库存查询失败')
    const page = data?.data ?? data
    stockRows.value = page?.rows || page?.records || []
  } catch (error) {
    showError(error, '库存查询失败')
    stockRows.value = []
  } finally {
    stockLoading.value = false
  }
}

const dialog = reactive({ open: false, type: 'warehouse' })
const submitting = ref(false)
const warehouseForm = reactive({ warehouseId: null, warehouseCode: '', warehouseName: '', address: '', remark: '' })
const areaForm = reactive({ areaId: null, warehouseId: '', areaCode: '', areaName: '', areaType: '', remark: '' })
const locationForm = reactive({ locationId: null, warehouseId: '', areaId: '', locationCode: '', locationType: '', remark: '' })
const warehouseErrors = reactive({ warehouseCode: '', warehouseName: '', address: '', remark: '' })
const areaErrors = reactive({ warehouseId: '', areaCode: '', areaName: '', areaType: '', remark: '' })
const locationErrors = reactive({ warehouseId: '', areaId: '', locationCode: '', locationType: '', remark: '' })
const dialogTitle = computed(() => {
  const form = dialog.type === 'warehouse' ? warehouseForm : dialog.type === 'area' ? areaForm : locationForm
  return `${form[idKeys[dialog.type]] ? '修改' : '新增'}${typeNames[dialog.type]}`
})
const locationAreaOptions = computed(() => areaOptions.value.filter(item => (
  locationForm.warehouseId !== '' && String(item.warehouseId) === String(locationForm.warehouseId)
)))
const locationQueryAreaOptions = computed(() => areaOptions.value.filter(item => (
  states.location.query.warehouseId === ''
  || String(item.warehouseId) === String(states.location.query.warehouseId)
)))

function assertSuccess(response, fallback = '操作失败') {
  const data = response?.data ?? response
  if (data && typeof data === 'object' && data.code !== undefined && Number(data.code) !== 200) {
    throw new Error(data.msg || fallback)
  }
  return data
}

function showError(error, fallback) {
  ElMessage.error(error?.response?.data?.msg || error?.message || fallback)
}

function getRows(payload) {
  const page = payload?.data ?? payload
  return page?.rows || page?.records || (Array.isArray(page) ? page : [])
}

function getTotal(payload, rowCount) {
  const page = payload?.data ?? payload
  return Number(page?.total ?? rowCount)
}

function clearErrors(errors) {
  Object.keys(errors).forEach(key => { errors[key] = '' })
}

function sameId(left, right) {
  return left !== '' && left !== null && left !== undefined && String(left) === String(right)
}

function warehouseName(id, fallback = '') {
  return fallback || warehouseOptions.value.find(item => sameId(item.warehouseId, id))?.warehouseName || '-'
}

function areaName(id, fallback = '') {
  return fallback || areaOptions.value.find(item => sameId(item.areaId, id))?.areaName || '-'
}

function areaTypeName(type) {
  return areaTypes.find(item => item.value === Number(type))?.label || '-'
}

function locationTypeName(type) {
  return locationTypes.find(item => item.value === Number(type))?.label || '-'
}

async function loadTree() {
  treeLoading.value = true
  try {
    const payload = assertSuccess(await selectWarehouseTree(), '仓库树加载失败')
    const data = payload?.data ?? payload
    treeData.value = Array.isArray(data) ? data : data?.rows || []
  } catch (error) {
    treeData.value = []
    showError(error, '仓库树加载失败')
  } finally {
    treeLoading.value = false
  }
}

async function loadWarehouseOptions() {
  try {
    const payload = assertSuccess(await selectWarehouseAll(), '仓库下拉数据加载失败')
    const data = payload?.data ?? payload
    warehouseOptions.value = Array.isArray(data) ? data : data?.rows || []
  } catch (error) {
    warehouseOptions.value = []
    showError(error, '仓库下拉数据加载失败')
  }
}

async function loadAreaOptions() {
  try {
    const payload = assertSuccess(await selectAreaAll(), '库区下拉数据加载失败')
    const data = payload?.data ?? payload
    areaOptions.value = Array.isArray(data) ? data : data?.rows || []
  } catch (error) {
    areaOptions.value = []
    showError(error, '库区下拉数据加载失败')
  }
}

async function loadList(type) {
  const state = states[type]
  const request = {
    warehouse: selectWarehouseList,
    area: selectAreaList,
    location: selectLocationList,
  }[type]
  const fallback = `${typeNames[type]}列表加载失败`
  state.loading = true
  try {
    const payload = assertSuccess(await request(state.query), fallback)
    state.list = getRows(payload)
    state.total = getTotal(payload, state.list.length)
    state.selectedIds.clear()
  } catch (error) {
    state.list = []
    state.total = 0
    state.selectedIds.clear()
    showError(error, fallback)
  } finally {
    state.loading = false
  }
}

function changeTab(type) {
  activeTab.value = type
  if (!loadedTabs[type]) {
    loadedTabs[type] = true
    loadList(type)
  }
}

function handleQuery() {
  currentState.value.query.pageNum = 1
  loadList(activeTab.value)
}

function resetQuery(type = activeTab.value) {
  const query = states[type].query
  if (type === 'warehouse') {
    Object.assign(query, { warehouseCode: '', warehouseName: '' })
  } else if (type === 'area') {
    Object.assign(query, { warehouseId: '', areaCode: '', areaName: '', areaType: '' })
  } else {
    Object.assign(query, { warehouseId: '', areaId: '', locationCode: '', locationType: '' })
  }
  query.pageNum = 1
  if (activeTab.value === type) loadList(type)
}

function handlePageChange({ pageNum, pageSize }) {
  currentState.value.query.pageNum = pageNum
  currentState.value.query.pageSize = pageSize
  loadList(activeTab.value)
}

function clearTreeFilter() {
  selectedTree.type = ''
  selectedTree.id = null
  selectedTree.name = ''
  resetQuery()
}

function handleTreeSelect({ type, node }) {
  selectedTree.type = type
  selectedTree.name = node.warehouseName || node.areaName || node.locationCode || ''
  if (type === 'warehouse') {
    selectedTree.id = node.warehouseId
    activeTab.value = 'area'
    loadedTabs.area = true
    states.area.query.warehouseId = node.warehouseId
    states.area.query.pageNum = 1
    loadList('area')
  } else if (type === 'area') {
    selectedTree.id = node.areaId
    activeTab.value = 'location'
    loadedTabs.location = true
    states.location.query.warehouseId = node.warehouseId ?? ''
    states.location.query.areaId = node.areaId
    states.location.query.pageNum = 1
    loadList('location')
  } else {
    selectedTree.id = node.locationId
    activeTab.value = 'location'
    loadedTabs.location = true
    states.location.query.warehouseId = node.warehouseId ?? ''
    states.location.query.areaId = node.areaId ?? ''
    states.location.query.pageNum = 1
    loadList('location')
  }
}

function toggleRow(id) {
  const selected = currentState.value.selectedIds
  if (selected.has(id)) selected.delete(id)
  else selected.add(id)
}

function toggleSelectAll() {
  const state = currentState.value
  const idKey = idKeys[activeTab.value]
  if (isAllSelected.value) state.list.forEach(item => state.selectedIds.delete(item[idKey]))
  else state.list.forEach(item => state.selectedIds.add(item[idKey]))
}

function resetWarehouseForm() {
  Object.assign(warehouseForm, { warehouseId: null, warehouseCode: '', warehouseName: '', address: '', remark: '' })
  clearErrors(warehouseErrors)
}

function resetAreaForm() {
  Object.assign(areaForm, {
    areaId: null,
    warehouseId: states.area.query.warehouseId || '',
    areaCode: '',
    areaName: '',
    areaType: '',
    remark: '',
  })
  clearErrors(areaErrors)
}

function resetLocationForm() {
  const query = states.location.query
  let warehouseId = query.warehouseId || ''
  if (!warehouseId && query.areaId) {
    warehouseId = areaOptions.value.find(item => sameId(item.areaId, query.areaId))?.warehouseId ?? ''
  }
  const areaId = query.areaId && areaOptions.value.some(item => (
    sameId(item.areaId, query.areaId) && sameId(item.warehouseId, warehouseId)
  )) ? query.areaId : ''
  Object.assign(locationForm, {
    locationId: null,
    warehouseId,
    areaId,
    locationCode: '',
    locationType: '',
    remark: '',
  })
  clearErrors(locationErrors)
}

function handleInsert(type) {
  if (type === 'warehouse') resetWarehouseForm()
  else if (type === 'area') resetAreaForm()
  else resetLocationForm()
  dialog.type = type
  dialog.open = true
}

async function handleUpdate(type, row) {
  if (detailLoading[type]) return
  const idKey = idKeys[type]
  const id = row ? row[idKey] : currentIds.value[0]
  if (!id) return
  detailLoading[type] = true
  const fallback = `${typeNames[type]}详情加载失败`
  try {
    let payload
    if (type === 'warehouse') {
      payload = assertSuccess(await selectWarehouseByWarehouseId(id), fallback)
      const data = payload?.data ?? payload
      resetWarehouseForm()
      Object.assign(warehouseForm, {
        warehouseId: data.warehouseId,
        warehouseCode: data.warehouseCode || '',
        warehouseName: data.warehouseName || '',
        address: data.address || '',
        remark: data.remark || '',
      })
    } else if (type === 'area') {
      payload = assertSuccess(await selectAreaByAreaId(id), fallback)
      const data = payload?.data ?? payload
      resetAreaForm()
      Object.assign(areaForm, {
        areaId: data.areaId,
        warehouseId: data.warehouseId ?? '',
        areaCode: data.areaCode || '',
        areaName: data.areaName || '',
        areaType: data.areaType ?? '',
        remark: data.remark || '',
      })
    } else {
      payload = assertSuccess(await selectLocationByLocationId(id), fallback)
      const data = payload?.data ?? payload
      resetLocationForm()
      Object.assign(locationForm, {
        locationId: data.locationId,
        warehouseId: data.warehouseId ?? '',
        areaId: data.areaId ?? '',
        locationCode: data.locationCode || '',
        locationType: data.locationType ?? '',
        remark: data.remark || '',
      })
    }
    dialog.type = type
    dialog.open = true
  } catch (error) {
    showError(error, fallback)
  } finally {
    detailLoading[type] = false
  }
}

async function refreshAfterMutation(type) {
  const requests = [loadList(type), loadTree()]
  if (type === 'warehouse') requests.push(loadWarehouseOptions())
  if (type === 'area') requests.push(loadAreaOptions())
  await Promise.all(requests)
}

async function handleDelete(type, row) {
  if (deleting[type]) return
  const idKey = idKeys[type]
  const ids = row ? [row[idKey]] : currentIds.value
  if (!ids.length) return
  try {
    await ElMessageBox.confirm(`是否确认删除选中的 ${ids.length} 条${typeNames[type]}数据？`, '系统提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }

  deleting[type] = true
  try {
    let response
    if (type === 'warehouse') response = await deleteWarehouseByWarehouseIds(ids)
    else if (type === 'area') response = await deleteAreaByAreaIds(ids)
    else response = await deleteLocationByLocationIds(ids)
    assertSuccess(response, '删除失败')
    ElMessage.success('删除成功!')

    const state = states[type]
    const currentPageIds = new Set(state.list.map(item => item[idKey]))
    const deletedOnPage = ids.filter(id => currentPageIds.has(id)).length
    if (state.list.length === deletedOnPage && state.query.pageNum > 1) state.query.pageNum -= 1
    await refreshAfterMutation(type)
  } catch (error) {
    showError(error, '删除失败')
  } finally {
    deleting[type] = false
  }
}

function validateText(value, field, label, maxLength, required, errors) {
  const text = String(value || '').trim()
  if (required && !text) errors[field] = `${label}不能为空`
  else if (text.length > maxLength) errors[field] = `${label}长度不能超过${maxLength}个字符`
  return text
}

function validateType(value, allowed, field, label, errors) {
  const number = Number(value)
  if (value === '' || value === null || value === undefined || !Number.isInteger(number) || !allowed.includes(number)) {
    errors[field] = `请选择有效的${label}`
    return null
  }
  return number
}

async function submitWarehouse() {
  clearErrors(warehouseErrors)
  const warehouseCode = validateText(warehouseForm.warehouseCode, 'warehouseCode', '仓库编码', 50, true, warehouseErrors)
  const warehouseNameValue = validateText(warehouseForm.warehouseName, 'warehouseName', '仓库名称', 100, true, warehouseErrors)
  const address = validateText(warehouseForm.address, 'address', '仓库地址', 255, false, warehouseErrors)
  const remark = validateText(warehouseForm.remark, 'remark', '备注', 500, false, warehouseErrors)
  if (Object.values(warehouseErrors).some(Boolean)) return

  submitting.value = true
  try {
    const payload = { ...warehouseForm, warehouseCode, warehouseName: warehouseNameValue, address, remark }
    const response = warehouseForm.warehouseId ? await updateWarehouse(payload) : await insertWarehouse(payload)
    assertSuccess(response, warehouseForm.warehouseId ? '修改失败' : '新增失败')
    ElMessage.success(warehouseForm.warehouseId ? '修改成功!' : '新增成功!')
    dialog.open = false
    await refreshAfterMutation('warehouse')
  } catch (error) {
    showError(error, warehouseForm.warehouseId ? '修改失败' : '新增失败')
  } finally {
    submitting.value = false
  }
}

async function submitArea() {
  clearErrors(areaErrors)
  const areaCode = validateText(areaForm.areaCode, 'areaCode', '库区编码', 50, true, areaErrors)
  const areaNameValue = validateText(areaForm.areaName, 'areaName', '库区名称', 100, true, areaErrors)
  const remark = validateText(areaForm.remark, 'remark', '备注', 500, false, areaErrors)
  if (areaForm.warehouseId === '' || areaForm.warehouseId === null || areaForm.warehouseId === undefined) {
    areaErrors.warehouseId = '请选择所属仓库'
  }
  const areaType = validateType(areaForm.areaType, areaTypes.map(item => item.value), 'areaType', '库区类型', areaErrors)
  if (Object.values(areaErrors).some(Boolean)) return

  submitting.value = true
  try {
    const payload = { ...areaForm, areaCode, areaName: areaNameValue, areaType, remark }
    const response = areaForm.areaId ? await updateArea(payload) : await insertArea(payload)
    assertSuccess(response, areaForm.areaId ? '修改失败' : '新增失败')
    ElMessage.success(areaForm.areaId ? '修改成功!' : '新增成功!')
    dialog.open = false
    await refreshAfterMutation('area')
  } catch (error) {
    showError(error, areaForm.areaId ? '修改失败' : '新增失败')
  } finally {
    submitting.value = false
  }
}

async function submitLocation() {
  clearErrors(locationErrors)
  const locationCode = validateText(locationForm.locationCode, 'locationCode', '库位编码', 50, true, locationErrors)
  const remark = validateText(locationForm.remark, 'remark', '备注', 500, false, locationErrors)
  if (locationForm.warehouseId === '' || locationForm.warehouseId === null || locationForm.warehouseId === undefined) {
    locationErrors.warehouseId = '请选择所属仓库'
  }
  if (locationForm.areaId === '' || locationForm.areaId === null || locationForm.areaId === undefined) {
    locationErrors.areaId = '请选择所属库区'
  } else {
    const area = areaOptions.value.find(item => sameId(item.areaId, locationForm.areaId))
    if (!area || !sameId(area.warehouseId, locationForm.warehouseId)) {
      locationErrors.areaId = '所选库区不属于当前仓库'
    }
  }
  const locationType = validateType(locationForm.locationType, locationTypes.map(item => item.value), 'locationType', '库位类型', locationErrors)
  if (Object.values(locationErrors).some(Boolean)) return

  submitting.value = true
  try {
    const payload = { ...locationForm, locationCode, locationType, remark }
    const response = locationForm.locationId ? await updateLocation(payload) : await insertLocation(payload)
    assertSuccess(response, locationForm.locationId ? '修改失败' : '新增失败')
    ElMessage.success(locationForm.locationId ? '修改成功!' : '新增成功!')
    dialog.open = false
    await refreshAfterMutation('location')
  } catch (error) {
    showError(error, locationForm.locationId ? '修改失败' : '新增失败')
  } finally {
    submitting.value = false
  }
}

function submitForm() {
  if (submitting.value) return
  if (dialog.type === 'warehouse') submitWarehouse()
  else if (dialog.type === 'area') submitArea()
  else submitLocation()
}

function setDialogOpen(open) {
  if (!submitting.value) dialog.open = open
}

function handleLocationQueryWarehouseChange() {
  const query = states.location.query
  const area = areaOptions.value.find(item => sameId(item.areaId, query.areaId))
  if (query.areaId && (!area || !sameId(area.warehouseId, query.warehouseId))) query.areaId = ''
}

watch(() => locationForm.warehouseId, () => {
  const area = areaOptions.value.find(item => sameId(item.areaId, locationForm.areaId))
  if (locationForm.areaId && (!area || !sameId(area.warehouseId, locationForm.warehouseId))) {
    locationForm.areaId = ''
  }
  locationErrors.warehouseId = ''
  locationErrors.areaId = ''
})

onMounted(() => {
  loadTree()
  loadWarehouseOptions()
  loadAreaOptions()
  loadList('warehouse')
})
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="warehouse" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">基础数据 / 仓库管理</div>
      <div class="flex flex-col xl:flex-row items-start gap-4">
        <aside class="w-full xl:w-80 flex-shrink-0 p-4 rounded-xl bg-white shadow-sm">
          <div class="flex items-center justify-between mb-3">
            <h2 class="text-sm font-semibold text-gray-700">仓库层级</h2>
            <div class="flex items-center gap-3">
              <button
                type="button"
                class="text-xs text-green-600 hover:underline disabled:opacity-50"
                :disabled="!selectedTree.type"
                @click="openStockScope('selected')"
              >查看库存</button>
              <button
                type="button"
                class="text-xs text-[var(--color-primary)] hover:underline disabled:opacity-50"
                :disabled="!selectedTree.type"
                @click="clearTreeFilter"
              >查看全部</button>
            </div>
          </div>
          <div class="max-h-[680px] overflow-auto pr-1">
            <div v-if="treeLoading" class="py-10 text-center text-sm text-gray-400">加载中...</div>
            <div v-else-if="treeData.length === 0" class="py-10 text-center text-sm text-gray-400">暂无仓库数据</div>
            <WarehouseTreeNode
              v-for="warehouse in treeData"
              v-else
              :key="warehouse.warehouseId"
              :node="warehouse"
              :selected-type="selectedTree.type"
              :selected-id="selectedTree.id"
              @select="handleTreeSelect"
            />
          </div>
          <p class="mt-3 pt-3 border-t border-gray-100 text-xs leading-5 text-gray-400">
            点击仓库查看其库区，点击库区或库位查看对应库位。
          </p>
        </aside>

        <section class="w-full min-w-0 flex-1 p-5 rounded-xl bg-white shadow-sm">
          <div class="flex border-b border-gray-200 mb-4">
            <button
              v-for="type in ['warehouse', 'area', 'location']"
              :key="type"
              type="button"
              class="px-6 py-3 text-sm font-medium border-b-2 -mb-px"
              :class="activeTab === type
                ? 'text-[var(--color-primary)] border-[var(--color-primary)]'
                : 'text-gray-500 border-transparent hover:text-gray-700'"
              @click="changeTab(type)"
            >{{ typeNames[type] }}管理</button>
          </div>

          <form v-if="activeTab === 'warehouse'" class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
            <input v-model.trim="states.warehouse.query.warehouseCode" placeholder="仓库编码" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <input v-model.trim="states.warehouse.query.warehouseName" placeholder="仓库名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <button type="submit" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="resetQuery('warehouse')">重置</button>
          </form>

          <form v-else-if="activeTab === 'area'" class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
            <select v-model="states.area.query.warehouseId" aria-label="所属仓库" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
              <option value="">全部仓库</option>
              <option v-for="item in warehouseOptions" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseCode }} {{ item.warehouseName }}</option>
            </select>
            <input v-model.trim="states.area.query.areaCode" placeholder="库区编码" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <input v-model.trim="states.area.query.areaName" placeholder="库区名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <select v-model="states.area.query.areaType" aria-label="库区类型" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
              <option value="">全部类型</option>
              <option v-for="item in areaTypes" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
            <button type="submit" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="resetQuery('area')">重置</button>
          </form>

          <form v-else class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
            <select v-model="states.location.query.warehouseId" aria-label="所属仓库" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white" @change="handleLocationQueryWarehouseChange">
              <option value="">全部仓库</option>
              <option v-for="item in warehouseOptions" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseCode }} {{ item.warehouseName }}</option>
            </select>
            <select v-model="states.location.query.areaId" aria-label="所属库区" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
              <option value="">全部库区</option>
              <option v-for="item in locationQueryAreaOptions" :key="item.areaId" :value="item.areaId">{{ item.areaCode }} {{ item.areaName }}</option>
            </select>
            <input v-model.trim="states.location.query.locationCode" placeholder="库位编码" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <select v-model="states.location.query.locationType" aria-label="库位类型" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
              <option value="">全部类型</option>
              <option v-for="item in locationTypes" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
            <button type="submit" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">搜索</button>
            <button type="button" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="resetQuery('location')">重置</button>
          </form>

          <div class="flex flex-wrap items-center gap-3 mb-3">
            <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]" @click="handleInsert(activeTab)">新增</button>
            <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="single || detailLoading[activeTab]" @click="handleUpdate(activeTab)">{{ detailLoading[activeTab] ? '加载中...' : '修改' }}</button>
            <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="multiple || deleting[activeTab]" @click="handleDelete(activeTab)">{{ deleting[activeTab] ? '删除中...' : '删除' }}</button>
            <span class="text-xs text-gray-400">已选择 {{ currentIds.length }} 项</span>
          </div>

          <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[160px]">
            <table v-if="activeTab === 'warehouse'" class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
              <thead>
                <tr class="bg-gray-50 text-gray-600">
                  <th class="px-3 py-3 text-center w-10"><input type="checkbox" aria-label="全选仓库" :checked="isAllSelected" @change="toggleSelectAll" /></th>
                  <th class="px-3 py-3 text-left font-semibold">仓库编码</th>
                  <th class="px-3 py-3 text-left font-semibold">仓库名称</th>
                  <th class="px-3 py-3 text-left font-semibold">仓库地址</th>
                  <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                  <th class="px-3 py-3 text-left font-semibold">备注</th>
                  <th class="px-3 py-3 text-left font-semibold">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in currentState.list" :key="item.warehouseId" class="border-b border-gray-100 hover:bg-gray-50">
                  <td class="px-3 py-3 text-center"><input type="checkbox" :checked="currentState.selectedIds.has(item.warehouseId)" @change="toggleRow(item.warehouseId)" /></td>
                  <td class="px-3 py-3">{{ item.warehouseCode || '-' }}</td>
                  <td class="px-3 py-3">{{ item.warehouseName || '-' }}</td>
                  <td class="px-3 py-3 max-w-56 truncate" :title="item.address">{{ item.address || '-' }}</td>
                  <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                  <td class="px-3 py-3 max-w-48 truncate" :title="item.remark">{{ item.remark || '-' }}</td>
                  <td class="px-3 py-3">
                    <button class="text-green-600 hover:underline mr-3" @click="openStockScope('warehouse', item)">查看库存</button>
                    <button class="text-[var(--color-primary)] hover:underline mr-3 disabled:opacity-50" :disabled="detailLoading.warehouse || deleting.warehouse" @click="handleUpdate('warehouse', item)">修改</button>
                    <button class="text-red-500 hover:underline disabled:opacity-50" :disabled="deleting.warehouse" @click="handleDelete('warehouse', item)">删除</button>
                  </td>
                </tr>
                <tr v-if="!currentState.loading && currentState.list.length === 0"><td colspan="7" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
              </tbody>
            </table>

            <table v-else-if="activeTab === 'area'" class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
              <thead>
                <tr class="bg-gray-50 text-gray-600">
                  <th class="px-3 py-3 text-center w-10"><input type="checkbox" aria-label="全选库区" :checked="isAllSelected" @change="toggleSelectAll" /></th>
                  <th class="px-3 py-3 text-left font-semibold">所属仓库</th>
                  <th class="px-3 py-3 text-left font-semibold">库区编码</th>
                  <th class="px-3 py-3 text-left font-semibold">库区名称</th>
                  <th class="px-3 py-3 text-left font-semibold">库区类型</th>
                  <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                  <th class="px-3 py-3 text-left font-semibold">备注</th>
                  <th class="px-3 py-3 text-left font-semibold">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in currentState.list" :key="item.areaId" class="border-b border-gray-100 hover:bg-gray-50">
                  <td class="px-3 py-3 text-center"><input type="checkbox" :checked="currentState.selectedIds.has(item.areaId)" @change="toggleRow(item.areaId)" /></td>
                  <td class="px-3 py-3">{{ warehouseName(item.warehouseId, item.warehouseName) }}</td>
                  <td class="px-3 py-3">{{ item.areaCode || '-' }}</td>
                  <td class="px-3 py-3">{{ item.areaName || '-' }}</td>
                  <td class="px-3 py-3"><span class="px-2 py-1 rounded bg-blue-50 text-xs text-blue-600">{{ areaTypeName(item.areaType) }}</span></td>
                  <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                  <td class="px-3 py-3 max-w-48 truncate" :title="item.remark">{{ item.remark || '-' }}</td>
                  <td class="px-3 py-3">
                    <button class="text-green-600 hover:underline mr-3" @click="openStockScope('area', { ...item, warehouseId: item.warehouseId })">查看库存</button>
                    <button class="text-[var(--color-primary)] hover:underline mr-3 disabled:opacity-50" :disabled="detailLoading.area || deleting.area" @click="handleUpdate('area', item)">修改</button>
                    <button class="text-red-500 hover:underline disabled:opacity-50" :disabled="deleting.area" @click="handleDelete('area', item)">删除</button>
                  </td>
                </tr>
                <tr v-if="!currentState.loading && currentState.list.length === 0"><td colspan="8" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
              </tbody>
            </table>

            <table v-else class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
              <thead>
                <tr class="bg-gray-50 text-gray-600">
                  <th class="px-3 py-3 text-center w-10"><input type="checkbox" aria-label="全选库位" :checked="isAllSelected" @change="toggleSelectAll" /></th>
                  <th class="px-3 py-3 text-left font-semibold">所属仓库</th>
                  <th class="px-3 py-3 text-left font-semibold">所属库区</th>
                  <th class="px-3 py-3 text-left font-semibold">库位编码</th>
                  <th class="px-3 py-3 text-left font-semibold">库位类型</th>
                  <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                  <th class="px-3 py-3 text-left font-semibold">备注</th>
                  <th class="px-3 py-3 text-left font-semibold">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in currentState.list" :key="item.locationId" class="border-b border-gray-100 hover:bg-gray-50">
                  <td class="px-3 py-3 text-center"><input type="checkbox" :checked="currentState.selectedIds.has(item.locationId)" @change="toggleRow(item.locationId)" /></td>
                  <td class="px-3 py-3">{{ warehouseName(item.warehouseId, item.warehouseName) }}</td>
                  <td class="px-3 py-3">{{ areaName(item.areaId, item.areaName) }}</td>
                  <td class="px-3 py-3">{{ item.locationCode || '-' }}</td>
                  <td class="px-3 py-3"><span class="px-2 py-1 rounded bg-emerald-50 text-xs text-emerald-600">{{ locationTypeName(item.locationType) }}</span></td>
                  <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                  <td class="px-3 py-3 max-w-48 truncate" :title="item.remark">{{ item.remark || '-' }}</td>
                  <td class="px-3 py-3">
                    <button class="text-green-600 hover:underline mr-3" @click="openStockScope('location', { ...item, warehouseId: item.warehouseId })">查看库存</button>
                    <button class="text-[var(--color-primary)] hover:underline mr-3 disabled:opacity-50" :disabled="detailLoading.location || deleting.location" @click="handleUpdate('location', item)">修改</button>
                    <button class="text-red-500 hover:underline disabled:opacity-50" :disabled="deleting.location" @click="handleDelete('location', item)">删除</button>
                  </td>
                </tr>
                <tr v-if="!currentState.loading && currentState.list.length === 0"><td colspan="8" class="px-3 py-9 text-center text-gray-400">暂无数据</td></tr>
              </tbody>
            </table>
            <div v-if="currentState.loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
          </div>

          <Pagination
            v-model:page-num="currentState.query.pageNum"
            v-model:page-size="currentState.query.pageSize"
            :total="currentState.total"
            @change="handlePageChange"
          />
        </section>
      </div>
    </main>

    <Modal :open="dialog.open" :title="dialogTitle" width="640px" @update:open="setDialogOpen">
      <form v-if="dialog.type === 'warehouse'" class="space-y-4" @submit.prevent="submitForm">
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 仓库编码</label>
          <div class="flex-1">
            <input v-model="warehouseForm.warehouseCode" maxlength="50" placeholder="请输入仓库编码" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="warehouseErrors.warehouseCode" class="mt-1 text-xs text-red-500">{{ warehouseErrors.warehouseCode }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 仓库名称</label>
          <div class="flex-1">
            <input v-model="warehouseForm.warehouseName" maxlength="100" placeholder="请输入仓库名称" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="warehouseErrors.warehouseName" class="mt-1 text-xs text-red-500">{{ warehouseErrors.warehouseName }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0">仓库地址</label>
          <div class="flex-1">
            <input v-model="warehouseForm.address" maxlength="255" placeholder="请输入仓库地址" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="warehouseErrors.address" class="mt-1 text-xs text-red-500">{{ warehouseErrors.address }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0">备注</label>
          <div class="flex-1">
            <textarea v-model="warehouseForm.remark" maxlength="500" placeholder="请输入备注" rows="3" class="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] resize-none"></textarea>
            <p v-if="warehouseErrors.remark" class="mt-1 text-xs text-red-500">{{ warehouseErrors.remark }}</p>
          </div>
        </div>
      </form>

      <form v-else-if="dialog.type === 'area'" class="space-y-4" @submit.prevent="submitForm">
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 所属仓库</label>
          <div class="flex-1">
            <select v-model="areaForm.warehouseId" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white" @change="areaErrors.warehouseId = ''">
              <option value="">请选择所属仓库</option>
              <option v-for="item in warehouseOptions" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseCode }} {{ item.warehouseName }}</option>
            </select>
            <p v-if="areaErrors.warehouseId" class="mt-1 text-xs text-red-500">{{ areaErrors.warehouseId }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 库区编码</label>
          <div class="flex-1">
            <input v-model="areaForm.areaCode" maxlength="50" placeholder="请输入库区编码" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="areaErrors.areaCode" class="mt-1 text-xs text-red-500">{{ areaErrors.areaCode }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 库区名称</label>
          <div class="flex-1">
            <input v-model="areaForm.areaName" maxlength="100" placeholder="请输入库区名称" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="areaErrors.areaName" class="mt-1 text-xs text-red-500">{{ areaErrors.areaName }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 库区类型</label>
          <div class="flex-1">
            <select v-model="areaForm.areaType" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white" @change="areaErrors.areaType = ''">
              <option value="">请选择库区类型</option>
              <option v-for="item in areaTypes" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
            <p v-if="areaErrors.areaType" class="mt-1 text-xs text-red-500">{{ areaErrors.areaType }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0">备注</label>
          <div class="flex-1">
            <textarea v-model="areaForm.remark" maxlength="500" placeholder="请输入备注" rows="3" class="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] resize-none"></textarea>
            <p v-if="areaErrors.remark" class="mt-1 text-xs text-red-500">{{ areaErrors.remark }}</p>
          </div>
        </div>
      </form>

      <form v-else class="space-y-4" @submit.prevent="submitForm">
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 所属仓库</label>
          <div class="flex-1">
            <select v-model="locationForm.warehouseId" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
              <option value="">请选择所属仓库</option>
              <option v-for="item in warehouseOptions" :key="item.warehouseId" :value="item.warehouseId">{{ item.warehouseCode }} {{ item.warehouseName }}</option>
            </select>
            <p v-if="locationErrors.warehouseId" class="mt-1 text-xs text-red-500">{{ locationErrors.warehouseId }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 所属库区</label>
          <div class="flex-1">
            <select v-model="locationForm.areaId" :disabled="locationForm.warehouseId === ''" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white disabled:bg-gray-50 disabled:text-gray-400" @change="locationErrors.areaId = ''">
              <option value="">{{ locationForm.warehouseId === '' ? '请先选择所属仓库' : '请选择所属库区' }}</option>
              <option v-for="item in locationAreaOptions" :key="item.areaId" :value="item.areaId">{{ item.areaCode }} {{ item.areaName }}</option>
            </select>
            <p v-if="locationErrors.areaId" class="mt-1 text-xs text-red-500">{{ locationErrors.areaId }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 库位编码</label>
          <div class="flex-1">
            <input v-model="locationForm.locationCode" maxlength="50" placeholder="请输入库位编码" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="locationErrors.locationCode" class="mt-1 text-xs text-red-500">{{ locationErrors.locationCode }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0"><span class="text-red-500">*</span> 库位类型</label>
          <div class="flex-1">
            <select v-model="locationForm.locationType" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white" @change="locationErrors.locationType = ''">
              <option value="">请选择库位类型</option>
              <option v-for="item in locationTypes" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
            <p v-if="locationErrors.locationType" class="mt-1 text-xs text-red-500">{{ locationErrors.locationType }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-24 pt-2 text-sm text-gray-600 text-right flex-shrink-0">备注</label>
          <div class="flex-1">
            <textarea v-model="locationForm.remark" maxlength="500" placeholder="请输入备注" rows="3" class="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] resize-none"></textarea>
            <p v-if="locationErrors.remark" class="mt-1 text-xs text-red-500">{{ locationErrors.remark }}</p>
          </div>
        </div>
      </form>
      <template #footer>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)] disabled:opacity-50" :disabled="submitting" @click="submitForm">{{ submitting ? '保存中...' : '保存' }}</button>
        <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="submitting" @click="setDialogOpen(false)">取消</button>
      </template>
    </Modal>

    <Modal :open="stockModalOpen" :title="`查看库存 - ${stockScope.label}`" width="940px" @update:open="stockModalOpen = $event">
      <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
        <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
          <thead><tr class="bg-gray-50 text-gray-600">
            <th class="px-3 py-3 text-left">仓库</th><th class="px-3 py-3 text-left">库区/库位</th>
            <th class="px-3 py-3 text-left">商品编码</th><th class="px-3 py-3 text-left">商品名称</th>
            <th class="px-3 py-3 text-left">批次</th><th class="px-3 py-3 text-left">在库</th>
            <th class="px-3 py-3 text-left">可用</th><th class="px-3 py-3 text-left">状态</th>
          </tr></thead>
          <tbody>
            <tr v-for="row in stockRows" :key="row.inventoryId" class="border-b border-gray-100 hover:bg-gray-50">
              <td class="px-3 py-3">{{ row.warehouseName }}</td>
              <td class="px-3 py-3">{{ row.areaName }} / {{ row.locationCode }}</td>
              <td class="px-3 py-3">{{ row.goodsCode }}</td>
              <td class="px-3 py-3">{{ row.goodsName }}</td>
              <td class="px-3 py-3">{{ row.batchNo || '-' }}</td>
              <td class="px-3 py-3 font-medium">{{ row.qty }}</td>
              <td class="px-3 py-3">{{ row.availableQty }}</td>
              <td class="px-3 py-3">
                <span class="px-2 py-1 rounded-full text-xs"
                  :class="row.stockStatus === 'low' ? 'bg-red-100 text-red-700' : row.stockStatus === 'over' ? 'bg-amber-100 text-amber-700' : 'bg-green-100 text-green-700'">
                  {{ row.statusName }}
                </span>
              </td>
            </tr>
            <tr v-if="!stockLoading && !stockRows.length"><td colspan="8" class="px-3 py-9 text-center text-gray-400">该范围暂无库存</td></tr>
          </tbody>
        </table>
        <div v-if="stockLoading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
      </div>
    </Modal>
  </div>
</template>
