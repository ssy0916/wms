<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  node: { type: Object, required: true },
  level: { type: Number, default: 0 },
  nodeType: { type: String, default: 'warehouse' },
  selectedType: { type: String, default: '' },
  selectedId: { type: [Number, String], default: null },
})

const emit = defineEmits(['select'])
const expanded = ref(true)

const children = computed(() => props.node.children || [])
const childType = computed(() => props.nodeType === 'warehouse' ? 'area' : 'location')
const nodeId = computed(() => {
  if (props.nodeType === 'warehouse') return props.node.warehouseId
  if (props.nodeType === 'area') return props.node.areaId
  return props.node.locationId
})
const code = computed(() => {
  if (props.nodeType === 'warehouse') return props.node.warehouseCode
  if (props.nodeType === 'area') return props.node.areaCode
  return props.node.locationCode
})
const name = computed(() => {
  if (props.nodeType === 'warehouse') return props.node.warehouseName
  if (props.nodeType === 'area') return props.node.areaName
  return props.node.locationName || ''
})
const typeLabel = computed(() => {
  if (props.nodeType === 'warehouse') return '仓库'
  if (props.nodeType === 'area') {
    return ({ 1: '存储区', 2: '拣货区', 3: '暂存区', 4: '不合格品区', 5: '退货区' })[props.node.areaType] || '库区'
  }
  return ({ 1: '存储', 2: '拣货', 3: '暂存', 4: '不合格' })[props.node.locationType] || '库位'
})
const isSelected = computed(() => (
  props.selectedType === props.nodeType && String(props.selectedId) === String(nodeId.value)
))

function selectNode() {
  emit('select', { type: props.nodeType, node: props.node })
}
</script>

<template>
  <div>
    <div
      class="group flex items-center gap-1 rounded-lg py-1.5 pr-2 text-sm cursor-pointer hover:bg-blue-50"
      :class="isSelected ? 'bg-blue-50 text-[var(--color-primary)]' : 'text-gray-600'"
      :style="{ paddingLeft: `${level * 14 + 4}px` }"
    >
      <button
        type="button"
        class="w-5 h-5 flex-shrink-0 grid place-items-center text-gray-400 hover:text-gray-700"
        :class="{ invisible: children.length === 0 }"
        :aria-label="expanded ? '收起' : '展开'"
        :aria-expanded="expanded"
        @click.stop="expanded = !expanded"
      >
        <span class="text-[10px] transition-transform" :class="{ 'rotate-90': expanded }">▶</span>
      </button>
      <button type="button" class="min-w-0 flex-1 flex items-center gap-1.5 text-left" @click="selectNode">
        <span class="min-w-0 flex-1 truncate" :title="`${code || ''} ${name || ''}`">
          <span class="font-medium">{{ code || '-' }}</span>
          <span v-if="name" class="ml-1">{{ name }}</span>
        </span>
        <span class="flex-shrink-0 px-1.5 py-0.5 rounded text-[10px] bg-gray-100 text-gray-400 group-hover:bg-white">
          {{ typeLabel }}
        </span>
      </button>
    </div>
    <div v-if="expanded && children.length">
      <WarehouseTreeNode
        v-for="child in children"
        :key="`${childType}-${childType === 'area' ? child.areaId : child.locationId}`"
        :node="child"
        :level="level + 1"
        :node-type="childType"
        :selected-type="selectedType"
        :selected-id="selectedId"
        @select="emit('select', $event)"
      />
    </div>
  </div>
</template>
