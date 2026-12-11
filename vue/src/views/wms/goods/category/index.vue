<script setup>
import { onMounted, ref, reactive, computed } from 'vue'
import {
  selectCategoryList, selectCategoryByCategoryId,
  insertCategory, updateCategory, deleteCategoryByCategoryId
} from '@/api/category'
import { ElMessage, ElMessageBox } from '@/utils/toast.js'
import AdminHeader from '@/components/AdminHeader.vue'
import Modal from '@/components/Modal.vue'
import CategoryTreeNode from './CategoryTreeNode.vue'

const title = ref('')
const open = ref(false)
const errors = reactive({ categoryName: '' })
const form = reactive({ categoryId: null, parentId: 0, categoryName: '', sort: 0, remark: '' })

// 后端返回平铺列表，前端按 parentId 递归组装成树形结构展示
const flatList = ref([])
const categoryTree = computed(() => buildTree(flatList.value))

const buildTree = (list) => {
  const map = new Map()
  list.forEach(item => map.set(item.categoryId, { ...item, children: [] }))
  const roots = []
  map.forEach(item => {
    const parent = map.get(item.parentId)
    if (parent && item.parentId !== 0) parent.children.push(item)
    else roots.push(item)
  })
  return roots
}

// 父分类下拉用平铺列表
const parentOptions = computed(() => flatList.value.filter(item => item.categoryId !== form.categoryId))

const handleInsert = () => {
  resetForm()
  open.value = true
  title.value = '新增分类'
}

const handleUpdate = (row) => {
  resetForm()
  const categoryId = row ? row.categoryId : ids.value[0]
  if (!categoryId) return
  selectCategoryByCategoryId(categoryId).then(res => {
    const data = res.data.data || res.data
    Object.assign(form, data)
    if (form.sort == null) form.sort = 0
    open.value = true
    title.value = '修改分类'
  })
}

const handleDelete = (row) => {
  const categoryIds = row ? [row.categoryId] : ids.value
  if (!categoryIds || categoryIds.length === 0) return
  ElMessageBox.confirm('是否确认删除选中的分类?', '系统提示', {
    confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning'
  }).then(async () => {
    try {
      for (const categoryId of categoryIds) {
        const res = await deleteCategoryByCategoryId(categoryId)
        const data = res.data || res
        if (data.code && data.code !== 200) {
          ElMessage.warning(data.msg || '该分类下存在子分类，不能删除')
          return
        }
      }
      ElMessage.success('删除成功!')
      getList()
    } catch (err) {
      const data = err?.response?.data || err
      ElMessage.warning(data?.msg || '该分类下存在子分类，不能删除')
    }
  }).catch(() => {})
}

const resetForm = () => {
  form.categoryId = null
  form.parentId = 0
  form.categoryName = ''
  form.sort = 0
  form.remark = ''
  errors.categoryName = ''
}

const submitForm = () => {
  errors.categoryName = ''
  if (!form.categoryName || !form.categoryName.trim()) {
    errors.categoryName = '分类名称不能为空'
    return
  }
  const done = (res) => {
    const data = res.data || res
    if (data.code && data.code !== 200) {
      ElMessage.warning(data.msg || '操作失败')
      return
    }
    ElMessage.success(form.categoryId ? '修改成功!' : '新增成功!')
    open.value = false
    getList()
  }
  const fail = (err) => {
    const data = err?.response?.data || err
    ElMessage.warning(data?.msg || '操作失败')
  }
  if (form.categoryId) updateCategory(form).then(done).catch(fail)
  else insertCategory(form).then(done).catch(fail)
}

// 批量勾选：基于平铺列表
const ids = ref([])
const selectedIds = reactive(new Set())
const loading = ref(false)
const single = computed(() => ids.value.length !== 1)
const multiple = computed(() => ids.value.length === 0)
const isAllSelected = computed(() => flatList.value.length > 0 && selectedIds.size === flatList.value.length)

const syncSelected = () => { ids.value = [...selectedIds] }
const toggleRow = (id) => {
  if (selectedIds.has(id)) selectedIds.delete(id)
  else selectedIds.add(id)
  syncSelected()
}
const toggleSelectAll = () => {
  if (isAllSelected.value) flatList.value.forEach(r => selectedIds.delete(r.categoryId))
  else flatList.value.forEach(r => selectedIds.add(r.categoryId))
  syncSelected()
}

const query = ref({ categoryName: '' })
const handleQuery = () => getList()
const resetQuery = () => { query.value.categoryName = ''; getList() }

const getList = () => {
  loading.value = true
  selectCategoryList(query.value).then(res => {
    const data = res.data || res
    const page = data.data || data
    flatList.value = page.records || page.rows || page || []
    selectedIds.clear()
    syncSelected()
  }).finally(() => { loading.value = false })
}

onMounted(() => getList())
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="category" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">基础数据 / 商品分类</div>
      <section class="p-5 rounded-xl bg-white shadow-sm">
        <form class="flex flex-wrap items-center gap-3 mb-4" @submit.prevent="handleQuery">
          <input v-model.trim="query.categoryName" placeholder="分类名称" class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
          <button type="submit" class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]">搜索</button>
          <button type="button" class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50" @click="resetQuery">重置</button>
        </form>

        <div class="flex flex-wrap items-center gap-3 mb-3">
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-white bg-[var(--color-primary)] hover:bg-[var(--color-primary-dark)]" @click="handleInsert">新增</button>
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="single" @click="handleUpdate()">修改</button>
          <button class="h-9 px-5 rounded-lg text-sm font-medium text-gray-600 border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50" :disabled="multiple" @click="handleDelete()">删除</button>
        </div>

        <div class="relative overflow-x-auto rounded-lg border border-gray-100 min-h-[120px]">
          <table class="w-full border-collapse text-sm text-gray-600 whitespace-nowrap">
            <thead>
              <tr class="bg-gray-50 text-gray-600">
                <th class="px-3 py-3 text-center w-10">
                  <input type="checkbox" :checked="isAllSelected" @change="toggleSelectAll" />
                </th>
                <th class="px-3 py-3 text-left font-semibold">分类名称</th>
                <th class="px-3 py-3 text-left font-semibold">显示排序</th>
                <th class="px-3 py-3 text-left font-semibold">创建时间</th>
                <th class="px-3 py-3 text-left font-semibold">备注</th>
                <th class="px-3 py-3 text-left font-semibold">操作</th>
              </tr>
            </thead>
            <tbody>
              <CategoryTreeNode
                v-for="node in categoryTree"
                :key="node.categoryId"
                :node="node"
                :level="0"
                :selected-ids="selectedIds"
                @toggle-row="toggleRow"
                @update="handleUpdate"
                @delete="handleDelete"
              />
              <tr v-if="!loading && categoryTree.length === 0">
                <td colspan="6" class="px-3 py-9 text-center text-gray-400">暂无数据</td>
              </tr>
            </tbody>
          </table>
          <div v-if="loading" class="absolute inset-0 grid place-items-center bg-white/70 text-gray-400">加载中...</div>
        </div>
      </section>
    </main>

    <Modal v-model:open="open" :title="title">
      <form class="space-y-4">
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">分类名称</label>
          <div class="flex-1">
            <input v-model="form.categoryName" placeholder="请输入分类名称" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
            <p v-if="errors.categoryName" class="mt-1 text-xs text-red-500">{{ errors.categoryName }}</p>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">父分类</label>
          <div class="flex-1">
            <select v-model="form.parentId" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)] bg-white">
              <option :value="0">顶级分类</option>
              <option v-for="p in parentOptions" :key="p.categoryId" :value="p.categoryId">{{ p.categoryName }}</option>
            </select>
          </div>
        </div>
        <div class="flex items-start gap-3">
          <label class="w-20 pt-2 text-sm text-gray-600 text-right flex-shrink-0">显示排序</label>
          <div class="flex-1">
            <input v-model.number="form.sort" type="number" min="0" placeholder="数字越小越靠前" class="w-full h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none focus:border-[var(--color-primary)]" />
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
