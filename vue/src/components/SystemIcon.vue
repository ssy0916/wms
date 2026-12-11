<script setup>
defineProps({
  name: {
    type: String,
    required: true,
  },
})
</script>

<template>
  <svg class="system-icon" viewBox="0 0 24 24" aria-hidden="true">
    <template v-if="name === 'home'">
      <path d="m3 11 9-8 9 8M5 10v10h14V10M9 20v-6h6v6" />
    </template>
    <template v-else-if="name === 'system'">
      <rect x="3" y="3" width="18" height="18" rx="3" />
      <circle cx="12" cy="12" r="3" />
      <path d="M12 3v3M12 18v3M3 12h3M18 12h3" />
    </template>
    <template v-else-if="name === 'user'">
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <circle cx="12" cy="9" r="2.5" />
      <path d="M8 17a4 4 0 0 1 8 0M17 6h2" />
    </template>
    <template v-else-if="name === 'role'">
      <circle cx="9" cy="8" r="3" />
      <path d="M2.5 19a6.5 6.5 0 0 1 13 0M16 5.5a3 3 0 0 1 0 5.8M17 14a5.5 5.5 0 0 1 4.5 5" />
    </template>
    <template v-else-if="name === 'menu'">
      <rect x="3" y="3" width="7" height="7" rx="1" />
      <rect x="14" y="3" width="7" height="7" rx="1" />
      <rect x="3" y="14" width="7" height="7" rx="1" />
      <rect x="14" y="14" width="7" height="7" rx="1" />
    </template>
    <template v-else-if="name === 'goods'">
      <path d="m3 7 9-4 9 4-9 4-9-4Z" />
      <path d="M3 7v10l9 4 9-4V7M12 11v10" />
    </template>
    <template v-else-if="name === 'warehouse'">
      <path d="m3 9 9-6 9 6v12H3V9Z" />
      <path d="M7 21v-8h10v8M7 9h.01M12 9h.01M17 9h.01" />
    </template>
    <template v-else-if="name === 'freeze'">
      <path d="M12 2v20M4 7l16 10M4 17 20 7M8 4l4 3 4-3M8 20l4-3 4 3" />
    </template>
    <template v-else-if="name === 'stock'">
      <path d="M12 3v11m0 0 4-4m-4 4-4-4" />
      <path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" />
    </template>
    <template v-else>
      <rect x="3" y="3" width="18" height="18" rx="3" />
      <circle cx="12" cy="12" r="3" />
    </template>
  </svg>
</template>

<style scoped>
.system-icon {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}
</style>
