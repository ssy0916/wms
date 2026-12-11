<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'
import Pagination from '@/components/Pagination/index.vue'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import { selectWarehouseAll } from '@/api/wms/warehouse'
import { selectGoodsList } from '@/api/goods'
import { selectInventoryByGoodsId } from '@/api/wms/inventory'
import {
  selectStockFreezeList, selectStockFreezeByFreezeId,
  insertStockFreeze, unfreezeStockFreeze,
} from '@/api/wms/stockFreeze'

const freezeTypes = [
  { value: 1, label: '质量存疑' },
  { value: 2, label: '客诉' },
  { value: 3, label: '待报废' },
  { value: 4, label: '其他' },
]
const statusMap = {
  0: { label: '冻结中', cls: 'bg-amber-100 text-amber-700' },
  1: { label: '已解冻', cls: 'bg-green-100 text-green-700' },
}

// ===== 下拉选项 =====
const warehouseOptions = ref([])
const goodsOptions = ref([])
const invList = ref([])

const loadOptions = () => {
  selectWarehouseAll().then((res) => { warehouseOptions.value = res.data || [] })
  selectGoodsList({ pageNum: 1, pageSize: 200 }).then((res) => { goodsOptions.value = res.rows || [] })
}

/* ================= 登记冻结 ================= */
const title = ref('')
const open = ref(false)
const saving = ref(false)
const errors = reactive({ warehouseId: '', goodsId: '', invId: '', qty: '', freezeType: '' })
const form = reactive({
  warehouseId: '', goodsId: '', invId: null, locationId: '', batchNo: '',
  qty: null, freezeType: '', reason: '', remark: '',
})

// 库存维度的可用量：qty - frozenQty
const selectedInv = computed(() => invList.value.find((i) => i.inventoryId === form.invId) || null)
const availableOf = (inv) => (inv ? (Number(inv.qty) || 0) - (Number(inv.frozenQty) || 0) : 0)

// 用户手动切换仓库时：清空商品关联的冻结库存维度，旧仓库的维度不再可用
const onWarehouseChange = () => {
  invList.value = []
  form.goodsId = ''
  form.invId = null
  form.locationId = ''
  form.batchNo = ''
  form.qty = null
  errors.goodsId = ''
  errors.invId = ''
  errors.qty = ''
}

// 商品变化：清空冻结库存维度并重新拉取库存分布(冻结库存下拉的数据源)
const onGoodsChange = () => {
  form.invId = null
  form.locationId = ''
  form.batchNo = ''
  form.qty = null
  errors.invId = ''
  errors.qty = ''
  if (!form.goodsId) {
    invList.value = []
    return
  }
  selectInventoryByGoodsId(form.goodsId).then((res) => {
    const payload = res.data || res
    invList.value = payload.data || []
  })
}

// 选中某个库存维度：带出库位/批次并设置可冻结上限提示
const onInvChange = () => {
  const inv = selectedInv.value
  form.locationId = inv ? inv.locationId : ''
  form.batchNo = inv ? inv.batchNo || '' : ''
  form.qty = null
  errors.invId = ''
  errors.qty = ''
}

const resetForm = () => {
  Object.assign(form, {
    warehouseId: '', goodsId: '', invId: null, locationId: '', batchNo: '',
    qty: null, freezeType: '', reason: '', remark: '',
  })
  invList.value = []
  errors.warehouseId = ''
  errors.goodsId = ''
  errors.invId = ''
  errors.qty = ''
  errors.freezeType = ''
}

const handleInsert = () => {
  resetForm()
  open.value = true
  title.value = '登记冻结'
}

/*
 * 表单校验(内联手动)：仓库/商品/冻结库存/冻结类型必选，数量为正整数且不超过维度可用量
 * 失败时字段标红并弹出第一条错误
 */
const validateForm = () => {
  errors.warehouseId = form.warehouseId ? '' : '请选择仓库'
  errors.goodsId = form.goodsId ? '' : '请选择商品'
  errors.invId = !form.invId
    ? '请选择冻结库存'
    : (selectedInv.value && availableOf(selectedInv.value) <= 0 ? '该仓库此商品无可用库存' : '')
  errors.freezeType = form.freezeType ? '' : '请选择冻结类型'

  if (form.qty === null || form.qty === '' || isNaN(form.qty)) {
    errors.qty = '请输入冻结数量'
  } else if (!Number.isInteger(Number(form.qty)) || Number(form.qty) <= 0) {
    errors.qty = '冻结数量必须为大于0的整数'
  } else if (selectedInv.value && Number(form.qty) > availableOf(selectedInv.value)) {
    errors.qty = `冻结数量不能超过该库存可用量(可用${availableOf(selectedInv.value)})`
  }

  const first = errors.warehouseId || errors.goodsId || errors.invId || errors.qty || errors.freezeType
  if (first) {
    ElMessage.warning(first)
    return false
  }
  return true
}

const submitForm = () => {
  if (!validateForm()) return
  saving.value = true
  insertStockFreeze({
    warehouseId: form.warehouseId,
    goodsId: form.goodsId,
    invId: form.invId,
    locationId: form.locationId,
    batchNo: form.batchNo,
    qty: Number(form.qty),
    freezeType: Number(form.freezeType),
    reason: form.reason,
    remark: form.remark,
  }).then((res) => {
    const data = res.data || res
    if (data.code && data.code !== 200) {
      ElMessage.warning(data.msg || '冻结失败')
      return
    }
    ElMessage.success('冻结成功')
    open.value = false
    getList()
  }).catch(() => {
    ElMessage.warning('冻结失败')
  }).finally(() => { saving.value = false })
}

/* ================= 解冻 ================= */
const handleUnfreeze = (row) => {
  const remain = row.qty - (row.unfreezeQty || 0)
  ElMessageBox.prompt(
    `冻结单 ${row.freezeNo} 剩余可解冻 ${remain} 件，请输入本次解冻数量`,
    '解冻',
    { confirmButtonText: '确定', cancelButtonText: '取消', inputPattern: /^\d+$/, inputErrorMessage: '请输入正整数' },
  ).then(({ value }) => {
    const qty = Number(value)
    if (!qty || qty <= 0 || qty > remain) {
      ElMessage.warning(`解冻数量必须为 1 ~ ${remain} 的整数`)
      return
    }
    unfreezeStockFreeze({ freezeId: row.freezeId, thisUnfreezeQty: qty }).then((res) => {
      const data = res.data || res
      if (data.code && data.code !== 200) {
        ElMessage.warning(data.msg || '解冻失败')
        return
      }
      ElMessage.success('解冻成功')
      getList()
    })
  }).catch(() => {})
}

/* ================= 详情 ================= */
const viewDetail = ref(null)
const viewOpen = ref(false)
const viewTitle = ref('')

const handleView = (row) => {
  selectStockFreezeByFreezeId(row.freezeId).then((res) => {
    viewDetail.value = res.data
    viewOpen.value = true
    viewTitle.value = '冻结记录详情 ' + (res.data ? res.data.freezeNo : '')
  })
}

/* ================= 列表查询 ================= */
const query = ref({
  pageNum: 1, pageSize: 10, freezeNo: '', status: '', warehouseId: '',
  goodsKeyword: '', beginTime: '', endTime: '',
})
const freezeList = ref([])
const total = ref(0)
const loading = ref(false)

const handleQuery = () => { query.value.pageNum = 1; getList() }
const resetQuery = () => {
  query.value.freezeNo = ''
  query.value.status = ''
  query.value.warehouseId = ''
  query.value.goodsKeyword = ''
  query.value.beginTime = ''
  query.value.endTime = ''
  handleQuery()
}
const getList = () => {
  loading.value = true
  selectStockFreezeList(query.value).then((res) => {
    freezeList.value = res.rows
    total.value = res.total
  }).finally(() => { loading.value = false })
}
const handlePageChange = ({ pageNum, pageSize }) => {
  query.value.pageNum = pageNum
  query.value.pageSize = pageSize
  getList()
}

onMounted(() => {
  getList()
  loadOptions()
})
</script>

<template>
  <div class="min-h-screen bg-[var(--color-bg,#f5f7fa)]">
    <AdminHeader active="stockFreeze" />

    <div class="p-6">
      <div class="mb-4">
        <h1 class="text-xl font-semibold text-gray-800">库存冻结</h1>
        <p class="mt-1 text-sm text-gray-400">登记冻结立即锁定库存可用量，支持多次部分解冻</p>
      </div>

      <div class="rounded-xl bg-white p-5 shadow-sm">
        <!-- 查询区 -->
        <div class="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
          <input v-model="query.freezeNo" class="h-9 rounded-lg border border-gray-300 px-3 text-sm" placeholder="冻结单号" @keyup.enter="handleQuery" />
          <select v-model="query.status" class="h-9 rounded-lg border border-gray-300 px-3 text-sm">
            <option value="">全部状态</option>
            <option value="0">冻结中</option>
            <option value="1">已解冻</option>
          </select>
          <select v-model="query.warehouseId" class="h-9 rounded-lg border border-gray-300 px-3 text-sm">
            <option value="">全部仓库</option>
            <option v-for="w in warehouseOptions" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option>
          </select>
          <input v-model="query.goodsKeyword" class="h-9 rounded-lg border border-gray-300 px-3 text-sm" placeholder="商品编码/名称" @keyup.enter="handleQuery" />
          <div class="flex items-center gap-2 md:col-span-4">
            <input v-model="query.beginTime" type="date" class="h-9 rounded-lg border border-gray-300 px-3 text-sm" />
            <span class="text-gray-400">至</span>
            <input v-model="query.endTime" type="date" class="h-9 rounded-lg border border-gray-300 px-3 text-sm" />
            <button class="h-9 rounded-lg bg-[var(--color-primary)] px-5 text-sm font-medium text-white" @click="handleQuery">搜索</button>
            <button class="h-9 rounded-lg border border-gray-300 bg-white px-5 text-sm font-medium text-gray-600" @click="resetQuery">重置</button>
          </div>
        </div>

        <!-- 工具栏 -->
        <div class="mb-3 flex items-center gap-3">
          <button class="h-9 rounded-lg bg-[var(--color-primary)] px-5 text-sm font-medium text-white" @click="handleInsert">＋ 登记冻结</button>
        </div>

        <!-- 列表 -->
        <div class="relative overflow-x-auto rounded-lg border border-gray-100">
          <table class="w-full text-sm">
            <thead>
              <tr class="bg-gray-50 text-gray-500">
                <th class="px-3 py-3 text-left font-semibold">冻结单号</th>
                <th class="px-3 py-3 text-left font-semibold">仓库</th>
                <th class="px-3 py-3 text-left font-semibold">库位</th>
                <th class="px-3 py-3 text-left font-semibold">商品</th>
                <th class="px-3 py-3 text-left font-semibold">批次</th>
                <th class="px-3 py-3 text-left font-semibold">冻结数量</th>
                <th class="px-3 py-3 text-left font-semibold">已解冻</th>
                <th class="px-3 py-3 text-left font-semibold">冻结类型</th>
                <th class="px-3 py-3 text-left font-semibold">状态</th>
                <th class="px-3 py-3 text-left font-semibold">冻结时间</th>
                <th class="px-3 py-3 text-left font-semibold">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in freezeList" :key="row.freezeId" class="border-t border-gray-100 hover:bg-gray-50">
                <td class="px-3 py-3">{{ row.freezeNo }}</td>
                <td class="px-3 py-3">{{ row.warehouseName || '-' }}</td>
                <td class="px-3 py-3">{{ row.locationCode || '-' }}</td>
                <td class="px-3 py-3">{{ row.goodsName || row.goodsCode || '-' }}</td>
                <td class="px-3 py-3">{{ row.batchNo || '-' }}</td>
                <td class="px-3 py-3">{{ row.qty }}</td>
                <td class="px-3 py-3">{{ row.unfreezeQty || 0 }}</td>
                <td class="px-3 py-3">{{ freezeTypes.find(t => t.value === row.freezeType)?.label || '-' }}</td>
                <td class="px-3 py-3">
                  <span class="rounded px-2 py-0.5 text-xs" :class="statusMap[row.status]?.cls">{{ statusMap[row.status]?.label || '-' }}</span>
                </td>
                <td class="px-3 py-3">{{ row.createTime || '-' }}</td>
                <td class="px-3 py-3">
                  <button class="mr-3 text-[var(--color-primary)] hover:underline" @click="handleView(row)">详情</button>
                  <button v-if="row.status === 0" class="text-green-600 hover:underline" @click="handleUnfreeze(row)">解冻</button>
                </td>
              </tr>
              <tr v-if="!loading && freezeList.length === 0">
                <td colspan="11" class="px-3 py-9 text-center text-gray-400">暂无数据</td>
              </tr>
            </tbody>
          </table>
        </div>

        <Pagination :total="total" :page-num="query.pageNum" :page-size="query.pageSize" @change="handlePageChange" />
      </div>
    </div>

    <!-- 登记冻结弹窗 -->
    <Modal v-model="open" :title="title" width="560px">
      <div class="space-y-4">
        <div>
          <label class="mb-1 block text-sm text-gray-600">仓库 <span class="text-red-500">*</span></label>
          <select v-model="form.warehouseId" class="h-9 w-full rounded-lg border px-3 text-sm" :class="errors.warehouseId ? 'border-red-400' : 'border-gray-300'" @change="onWarehouseChange">
            <option value="">请选择仓库</option>
            <option v-for="w in warehouseOptions" :key="w.warehouseId" :value="w.warehouseId">{{ w.warehouseName }}</option>
          </select>
          <p v-if="errors.warehouseId" class="mt-1 text-xs text-red-500">{{ errors.warehouseId }}</p>
        </div>
        <div>
          <label class="mb-1 block text-sm text-gray-600">商品 <span class="text-red-500">*</span></label>
          <select v-model="form.goodsId" class="h-9 w-full rounded-lg border px-3 text-sm" :class="errors.goodsId ? 'border-red-400' : 'border-gray-300'" @change="onGoodsChange">
            <option value="">请选择商品</option>
            <option v-for="g in goodsOptions" :key="g.goodsId" :value="g.goodsId">{{ g.goodsCode }} {{ g.goodsName }}</option>
          </select>
          <p v-if="errors.goodsId" class="mt-1 text-xs text-red-500">{{ errors.goodsId }}</p>
        </div>
        <div>
          <label class="mb-1 block text-sm text-gray-600">冻结库存 <span class="text-red-500">*</span></label>
          <select v-model="form.invId" class="h-9 w-full rounded-lg border px-3 text-sm" :class="errors.invId ? 'border-red-400' : 'border-gray-300'" @change="onInvChange">
            <option :value="null">请选择冻结库存</option>
            <option v-for="inv in invList" :key="inv.inventoryId" :value="inv.inventoryId">
              {{ inv.locationCode }} / 批次{{ inv.batchNo || '无' }} / 可用{{ (Number(inv.qty)||0)-(Number(inv.frozenQty)||0) }}
            </option>
          </select>
          <p v-if="errors.invId" class="mt-1 text-xs text-red-500">{{ errors.invId }}</p>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-sm text-gray-600">冻结数量 <span class="text-red-500">*</span></label>
            <input v-model="form.qty" type="number" class="h-9 w-full rounded-lg border px-3 text-sm" :class="errors.qty ? 'border-red-400' : 'border-gray-300'" placeholder="大于0的整数" />
            <p v-if="errors.qty" class="mt-1 text-xs text-red-500">{{ errors.qty }}</p>
          </div>
          <div>
            <label class="mb-1 block text-sm text-gray-600">冻结类型 <span class="text-red-500">*</span></label>
            <select v-model="form.freezeType" class="h-9 w-full rounded-lg border px-3 text-sm" :class="errors.freezeType ? 'border-red-400' : 'border-gray-300'">
              <option value="">请选择冻结类型</option>
              <option v-for="t in freezeTypes" :key="t.value" :value="t.value">{{ t.label }}</option>
            </select>
            <p v-if="errors.freezeType" class="mt-1 text-xs text-red-500">{{ errors.freezeType }}</p>
          </div>
        </div>
        <div>
          <label class="mb-1 block text-sm text-gray-600">冻结原因</label>
          <input v-model="form.reason" class="h-9 w-full rounded-lg border border-gray-300 px-3 text-sm" placeholder="选填" />
        </div>
        <div>
          <label class="mb-1 block text-sm text-gray-600">备注</label>
          <input v-model="form.remark" class="h-9 w-full rounded-lg border border-gray-300 px-3 text-sm" placeholder="选填" />
        </div>
      </div>
      <template #footer>
        <button class="h-9 rounded-lg bg-[var(--color-primary)] px-5 text-sm font-medium text-white disabled:opacity-50" :disabled="saving" @click="submitForm">{{ saving ? '保存中...' : '保存' }}</button>
        <button class="h-9 rounded-lg border border-gray-300 bg-white px-5 text-sm font-medium text-gray-600" :disabled="saving" @click="open = false">取消</button>
      </template>
    </Modal>

    <!-- 详情弹窗 -->
    <Modal v-model="viewOpen" :title="viewTitle" width="560px">
      <div v-if="viewDetail" class="grid grid-cols-2 gap-y-3 text-sm">
        <div><span class="text-gray-400">冻结单号：</span>{{ viewDetail.freezeNo }}</div>
        <div><span class="text-gray-400">状态：</span>{{ statusMap[viewDetail.status]?.label }}</div>
        <div><span class="text-gray-400">仓库：</span>{{ viewDetail.warehouseName }}</div>
        <div><span class="text-gray-400">库位：</span>{{ viewDetail.locationCode }}</div>
        <div><span class="text-gray-400">商品：</span>{{ viewDetail.goodsName }}</div>
        <div><span class="text-gray-400">批次：</span>{{ viewDetail.batchNo || '无' }}</div>
        <div><span class="text-gray-400">冻结数量：</span>{{ viewDetail.qty }}</div>
        <div><span class="text-gray-400">已解冻：</span>{{ viewDetail.unfreezeQty || 0 }}</div>
        <div><span class="text-gray-400">冻结类型：</span>{{ freezeTypes.find(t => t.value === viewDetail.freezeType)?.label }}</div>
        <div><span class="text-gray-400">冻结人：</span>{{ viewDetail.createBy || '-' }}</div>
        <div><span class="text-gray-400">解冻人：</span>{{ viewDetail.unfreezeBy || '-' }}</div>
        <div><span class="text-gray-400">冻结时间：</span>{{ viewDetail.createTime }}</div>
        <div class="col-span-2"><span class="text-gray-400">冻结原因：</span>{{ viewDetail.reason || '-' }}</div>
        <div class="col-span-2"><span class="text-gray-400">备注：</span>{{ viewDetail.remark || '-' }}</div>
      </div>
      <template #footer>
        <button class="h-9 rounded-lg border border-gray-300 bg-white px-5 text-sm font-medium text-gray-600" @click="viewOpen = false">关闭</button>
      </template>
    </Modal>
  </div>
</template>
