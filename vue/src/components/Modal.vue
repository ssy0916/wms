<script setup>
const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '' },
  width: { type: String, default: '640px' },
})

const emit = defineEmits(['update:open', 'close'])

function close() {
  emit('update:open', false)
  emit('close')
}
</script>

<template>
  <div
    v-if="open"
    class="modal-mask fixed inset-0 z-50 flex items-center justify-center bg-black/40"
    @click.self="close"
  >
    <div class="modal-box rounded-xl bg-white shadow-xl" :style="{ width, maxWidth: 'calc(100vw - 32px)' }">
      <div class="flex items-center justify-between px-5 py-4 border-b border-gray-200">
        <h3 class="text-base font-semibold text-gray-800">{{ title }}</h3>
        <button class="text-gray-400 hover:text-gray-600 text-xl leading-none" @click="close">×</button>
      </div>
      <div class="px-5 py-5">
        <slot />
      </div>
      <div v-if="$slots.footer" class="flex justify-end gap-3 px-5 py-4 border-t border-gray-200">
        <slot name="footer" />
      </div>
    </div>
  </div>
</template>
