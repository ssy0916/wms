<script setup>
import { computed } from 'vue'

const props = defineProps({
  pageNum: { type: Number, default: 1 },
  pageSize: { type: Number, default: 10 },
  total: { type: Number, default: 0 },
  pageSizes: { type: Array, default: () => [10, 20, 50] },
})

const emit = defineEmits(['update:pageNum', 'update:pageSize', 'change'])

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))

function changePage(pageNum) {
  if (pageNum < 1 || pageNum > totalPages.value) return
  emit('update:pageNum', pageNum)
  emit('change', { pageNum, pageSize: props.pageSize })
}

function changeSize(event) {
  const pageSize = Number(event.target.value)
  emit('update:pageSize', pageSize)
  emit('change', { pageNum: 1, pageSize })
}
</script>

<template>
  <div class="pagination flex items-center justify-end gap-3 mt-4 text-sm text-gray-500">
    <span>共 {{ total }} 条</span>
    <select
      :value="pageSize"
      class="h-9 px-3 rounded-lg border border-gray-300 text-sm outline-none bg-white"
      aria-label="每页条数"
      @change="changeSize"
    >
      <option v-for="size in pageSizes" :key="size" :value="size">{{ size }} 条/页</option>
    </select>
    <button
      class="h-9 px-3 rounded-lg border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50"
      :disabled="pageNum <= 1"
      @click="changePage(pageNum - 1)"
    >上一页</button>
    <span>{{ pageNum }} / {{ totalPages }}</span>
    <button
      class="h-9 px-3 rounded-lg border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50"
      :disabled="pageNum >= totalPages"
      @click="changePage(pageNum + 1)"
    >下一页</button>
  </div>
</template>
