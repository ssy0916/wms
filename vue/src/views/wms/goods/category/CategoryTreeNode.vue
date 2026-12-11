<script setup>
import { ref } from 'vue'

const props = defineProps({
  node: { type: Object, required: true },
  level: { type: Number, default: 0 },
  selectedIds: { type: Object, required: true },
})

const emit = defineEmits(['toggle-row', 'update', 'delete'])

// 默认展开，点击后加入集合表示收起
const collapsed = ref(new Set())
const isExpanded = (id) => !collapsed.value.has(id)
const toggleExpand = (id) => {
  if (collapsed.value.has(id)) collapsed.value.delete(id)
  else collapsed.value.add(id)
  collapsed.value = new Set(collapsed.value)
}
</script>

<template>
  <tr class="border-b border-gray-100 hover:bg-gray-50" :class="level === 0 ? '' : 'bg-gray-50/40'">
    <td class="px-3 py-3 text-center">
      <input type="checkbox" :checked="selectedIds.has(node.categoryId)" @change="emit('toggle-row', node.categoryId)" />
    </td>
    <td class="px-3 py-3" :class="level === 0 ? 'font-semibold text-gray-800' : ''" :style="{ paddingLeft: (12 + level * 24) + 'px' }">
      <button v-if="node.children && node.children.length" class="mr-1 text-gray-400 hover:text-gray-600" @click="toggleExpand(node.categoryId)">
        {{ isExpanded(node.categoryId) ? '▾' : '▸' }}
      </button>
      <span v-if="level > 0" class="text-gray-300">└ </span>{{ node.categoryName }}
    </td>
    <td class="px-3 py-3">{{ node.sort ?? 0 }}</td>
    <td class="px-3 py-3">{{ node.createTime || '-' }}</td>
    <td class="px-3 py-3">{{ node.remark || '-' }}</td>
    <td class="px-3 py-3">
      <button class="text-[var(--color-primary)] hover:underline mr-3" @click="emit('update', node)">修改</button>
      <button class="text-red-500 hover:underline" @click="emit('delete', node)">删除</button>
    </td>
  </tr>
  <!-- 递归渲染子节点 -->
  <template v-if="isExpanded(node.categoryId)">
    <CategoryTreeNode
      v-for="child in node.children"
      :key="child.categoryId"
      :node="child"
      :level="level + 1"
      :selected-ids="selectedIds"
      @toggle-row="emit('toggle-row', $event)"
      @update="emit('update', $event)"
      @delete="emit('delete', $event)"
    />
  </template>
</template>
