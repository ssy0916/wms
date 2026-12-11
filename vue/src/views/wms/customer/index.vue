<script setup>
import { onMounted, ref, reactive, computed } from 'vue'
import { selectCustomerByCustomerId, exportCustomer, importCustomer, importTemplate, insertCustomer, selectCustomerList, updateCustomer, deleteCustomerByCustomerIds } from '@/api/customer'
import Pagination from '@/components/Pagination/index.vue'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'

const title = ref('')
const open = ref(false)
const errors = reactive({ customerName: '', phone: '' })

const form = reactive({ customerId: null, customerName: '', contact: '', phone: '', address: '', remark: '' })

const handleInsert = () => {
  resetForm()
  open.value = true
  title.value = '新增客户'
}

const handleUpdate = (row) => {
  resetForm()
  const customerId = row ? row.customerId : ids.value[0]
  if (!customerId) return
  selectCustomerByCustomerId(customerId).then(res => {
    Object.assign(form, res.data.data || res.data)
    open.value = true
    title.value = '修改客户'
  })
}

const handleDelete = (row) => {
  const customerIds = row ? [row.customerId] : ids.value
  if (!customerIds || customerIds.length === 0) return
  ElMessageBox.confirm('是否确认删除选中的客户?', '系统提示', {
    confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning'
  }).then(() => {
    deleteCustomerByCustomerIds(customerIds.join(',')).then(() => {
      ElMessage.success('删除成功!')
      getList()
    })
  }).catch(() => {})
}

const resetForm = () => {
  form.customerId = null
  form.customerName = ''
  form.contact = ''
  form.phone = ''
  form.address = ''
  form.remark = ''
  errors.customerName = ''
  errors.phone = ''
}

const submitForm = () => {
  errors.customerName = ''
  errors.phone = ''
  if (!form.customerName || !form.customerName.trim()) {
    errors.customerName = '客户名称不能为空'
    return
  }
  const done = () => {
    ElMessage.success(form.customerId ? '修改成功!' : '新增成功!')
    open.value = false
    getList()
  }
  if (form.customerId) {
    updateCustomer(form).then(done)
  } else {
    insertCustomer(form).then(done)
  }
}

const fileInput = ref(null)
const downloadLoading = ref(false)
const templateLoading = ref(false)
const importLoading = ref(false)

const triggerImport = () => {
  if (!importLoading.value) fileInput.value?.click()
}

const handleFileChange = (event) => {
  const file = event.target.files[0]
  if (!file) return
  if (!/\.(xlsx|xls)$/i.test(file.name)) {
    ElMessage.warning('请选择 .xlsx 或 .xls 格式的 Excel 文件')
    event.target.value = ''
    return
  }
  importLoading.value = true
  const formData = new FormData()
  formData.append('file', file)
  importCustomer(formData).then(res => {
    const data = res.data || res
    importResult.value = data
    ElMessage.success(data.msg || '导入完成')
    getList()
  }).finally(() => {
    importLoading.value = false
    event.target.value = ''
  })
}

const importResult = ref(null)

const handleExport = () => {
  downloadLoading.value = true
  exportCustomer({ customerName: query.value.customerName, contact: query.value.contact }).then(res => {
    const blob = new Blob([res.data], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '客户数据.xlsx'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }).finally(() => { downloadLoading.value = false })
}

const downloadImportTemplate = () => {
  templateLoading.value = true
  importTemplate().then(res => {
    const blob = new Blob([res.data], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '客户导入模板.xlsx'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }).finally(() => { templateLoading.value = false })
}

const customerList = ref([])
const total = ref(0)
const query = ref({ pageNum: 1, pageSize: 10, customerName: '', contact: '' })

const ids = ref([])
const selectedIds = reactive(new Set())
const loading = ref(false)

const single = computed(() => ids.value.length !== 1)
const multiple = computed(() => ids.value.length === 0)
const isAllSelected = computed(() => customerList.value.length > 0 && selectedIds.size === customerList.value.length)

const syncSelected = () => { ids.value = [...selectedIds] }
const toggleRow = (id) => {
  if (selectedIds.has(id)) selectedIds.delete(id)
  else selectedIds.add(id)
  syncSelected()
}
const toggleSelectAll = () => {
  if (isAllSelected.value) customerList.value.forEach(r => selectedIds.delete(r.customerId))
  else customerList.value.forEach(r => selectedIds.add(r.customerId))
  syncSelected()
}

const handleQuery = () => { query.value.pageNum = 1; getList() }
const resetQuery = () => { query.value.customerName = ''; query.value.contact = ''; handleQuery() }

const getList = () => {
  loading.value = true
  selectCustomerList(query.value).then(res => {
    const data = res.data || res
    customerList.value = data.rows
    total.value = data.total
    selectedIds.clear()
    syncSelected()
  }).finally(() => { loading.value = false })
}

onMounted(() => getList())
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="customer" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">基础数据 / 客户管理</div>
      <section class="p-5 rounded-xl bg-white shadow-sm">
        <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
          <input v-model.trim="query.customerName" placeholder="客户名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          <input v-model.trim="query.contact" placeholder="联系人" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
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

        <div v-if="importResult && importResult.errors && importResult.errors.length" class="mb-3 p-3 rounded-lg bg-red-50 text-red-600 text-sm">
          <div v-for="(error, index) in importResult.errors" :key="index">{{ error }}</div>
        </div>

        <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
          <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
            <thead>
              <tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-center w-10">
                  <input type="checkbox" :checked="isAllSelected" @change="toggleSelectAll" />
                </th>
                <th class="px-3 py-3 text-left font-semibold">客户名称</th>
                <th class="px-3 py-3 text-left font-semibold">联系人</th>
                <th class="px-3 py-3 text-left font-semibold">联系电话</th>
                <th class="px-3 py-3 text-left font-semibold">地址</th>
                <th class="px-3 py-3 text-left font-semibold">创建者</th>
                <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                <th class="px-3 py-3 text-left font-semibold">备注</th>
                <th class="px-3 py-3 text-left font-semibold">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in customerList" :key="item.customerId" class="border-b border-gray-100 hover:bg-gray-50">
                <td class="px-3 py-3 text-center">
                  <input type="checkbox" :checked="selectedIds.has(item.customerId)" @change="toggleRow(item.customerId)" />
                </td>
                <td class="px-3 py-3">{{ item.customerName }}</td>
                <td class="px-3 py-3">{{ item.contact || '-' }}</td>
                <td class="px-3 py-3">{{ item.phone || '-' }}</td>
                <td class="px-3 py-3">{{ item.address || '-' }}</td>
                <td class="px-3 py-3">{{ item.createBy || '-' }}</td>
                <td class="px-3 py-3">{{ item.createTime || '-' }}</td>
                <td class="px-3 py-3">{{ item.remark || '-' }}</td>
                <td class="px-3 py-3">
                  <button class="text-[var(--color-primary)] hover:underline mr-3" @click="handleUpdate(item)">修改</button>
                  <button class="text-red-500 hover:underline" @click="handleDelete(item)">删除</button>
                </td>
              </tr>
              <tr v-if="!loading && customerList.length === 0">
                <td colspan="9" class="px-3 py-9 text-center text-gray-400">暂无数据</td>
              </tr>
            </tbody>
          </table>
          <div v-if="loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
        </div>

        <Pagination v-model:page-num="query.pageNum" v-model:page-size="query.pageSize" :total="total" @change="getList" />
      </section>
    </main>

    <Modal v-model:open="open" :title="title">
      <form class="space-y-4">
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">客户名称</label>
          <div class="flex-1">
            <input v-model="form.customerName" placeholder="请输入客户名称" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.customerName" class="mt-1 text-xs text-red-500">{{ errors.customerName }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">联系人</label>
          <div class="flex-1">
            <input v-model="form.contact" placeholder="请输入联系人" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">联系电话</label>
          <div class="flex-1">
            <input v-model="form.phone" placeholder="请输入联系电话" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.phone" class="mt-1 text-xs text-red-500">{{ errors.phone }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">地址</label>
          <div class="flex-1">
            <input v-model="form.address" placeholder="请输入地址" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">备注</label>
          <div class="flex-1">
            <textarea v-model="form.remark" placeholder="请输入备注" rows="3" class="w-full px-3 py-2 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] resize-none"></textarea>
          </div>
        </div>
      </form>
      <template #footer>
        <button @click="submitForm" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">保存</button>
        <button @click="open = false" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50">取消</button>
      </template>
    </Modal>
  </div>
</template>
