<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import AdminHeader from '@/components/AdminHeader.vue'
import { ElMessage } from '@/utils/toast.js'
import { statsOverview, statsTrend, warehouseStock, categoryStock } from '@/api/wms/stats'
import { selectStockAlertList } from '@/api/wms/inventory'

const days = ref(7)
const overview = ref({})
const trend = ref(null)
const alerts = ref([])
const trendChart = ref(null)
const warehouseChart = ref(null)
const categoryChart = ref(null)
const loading = ref(false)

let trendInstance = null
let warehouseInstance = null
let categoryInstance = null
const charts = () => [trendInstance, warehouseInstance, categoryInstance].filter(Boolean)

function payload(response) {
  const data = response?.data ?? response
  if (data && typeof data === 'object' && data.code !== undefined && Number(data.code) !== 200) {
    throw new Error(data.msg || '操作失败')
  }
  return data
}

const cards = [
  { key: 'goodsCount', label: '商品种类', unit: '种', color: '#3da9e5', icon: 'M4 7l8-4 8 4-8 4-8-4zM4 7v10l8 4 8-4V7M12 11v10' },
  { key: 'warehouseCount', label: '仓库数量', unit: '个', color: '#7b68ee', icon: 'M3 10l9-6 9 6M5 9v11h14V9M8 20v-7h8v7' },
  { key: 'totalQty', label: '库存总量', unit: '件', color: '#31a272', icon: 'M4 8h16v11H4zM4 8l2-4h12l2 4M9 12h6' },
  { key: 'availableQty', label: '可用库存', unit: '件', color: '#00a6a6', icon: 'M5 12l5 5L20 7' },
  { key: 'todayInQty', label: '今日入库', unit: '件', color: '#e6a23c', icon: 'M12 5v14M5 12h14' },
  { key: 'todayOutQty', label: '今日出库', unit: '件', color: '#e07b39', icon: 'M5 12h14M12 5v14M17 7l3 3-3 3' },
  { key: 'pendingIn', label: '待处理入库', unit: '单', color: '#409eff', icon: 'M4 6h16v12H4zM8 12h8' },
  { key: 'alertCount', label: '库存预警', unit: '项', color: '#d9534f', icon: 'M12 3l10 18H2zM12 9v5M12 17h.01' },
]

function renderTrend() {
  if (!trendInstance || !trend.value) return
  const data = trend.value
  trendInstance.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { data: ['入库数量', '出库数量'], top: 0, right: 0, textStyle: { color: '#6b7c8f' } },
    grid: { left: 12, right: 18, top: 36, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category', boundaryGap: false, data: data.labels,
      axisLine: { lineStyle: { color: '#dfe6ea' } },
      axisLabel: { color: '#8a99a8', fontSize: 11 },
    },
    yAxis: {
      type: 'value', name: '数量',
      nameTextStyle: { color: '#8a99a8', fontSize: 11 },
      splitLine: { lineStyle: { color: '#eef2f5' } },
      axisLabel: { color: '#8a99a8', fontSize: 11 },
    },
    series: [
      {
        name: '入库数量', type: 'line', smooth: true, symbol: 'circle', symbolSize: 6,
        data: data.inQty, lineStyle: { width: 3, color: '#e55656' }, itemStyle: { color: '#e55656' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(229,86,86,0.22)' },
            { offset: 1, color: 'rgba(229,86,86,0.01)' },
          ]),
        },
      },
      {
        name: '出库数量', type: 'line', smooth: true, symbol: 'circle', symbolSize: 6,
        data: data.outQty, lineStyle: { width: 3, color: '#31a272' }, itemStyle: { color: '#31a272' },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(49,162,114,0.20)' },
            { offset: 1, color: 'rgba(49,162,114,0.01)' },
          ]),
        },
      },
    ],
  }, true)
}

function renderWarehouse(rows) {
  if (!warehouseInstance) return
  warehouseInstance.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 12, right: 20, top: 20, bottom: 8, containLabel: true },
    xAxis: { type: 'value', splitLine: { lineStyle: { color: '#eef2f5' } }, axisLabel: { color: '#8a99a8', fontSize: 11 } },
    yAxis: {
      type: 'category', data: rows.map(item => item.warehouseName),
      axisLine: { lineStyle: { color: '#dfe6ea' } }, axisLabel: { color: '#6b7c8f', fontSize: 12 },
    },
    series: [{
      type: 'bar', barWidth: 24, data: rows.map(item => item.qty),
      itemStyle: { color: '#3da9e5', borderRadius: [0, 6, 6, 0] },
      label: { show: true, position: 'right', color: '#6b7c8f', fontSize: 11 },
    }],
  }, true)
}

function renderCategory(rows) {
  if (!categoryInstance) return
  categoryInstance.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: {c} 件 ({d}%)' },
    legend: { type: 'scroll', orient: 'vertical', right: 0, top: 'middle', textStyle: { color: '#6b7c8f', fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['42%', '68%'], center: ['38%', '52%'], avoidLabelOverlap: true,
      itemStyle: { borderColor: '#fff', borderWidth: 2 },
      label: { show: false }, emphasis: { label: { show: true, fontSize: 13, fontWeight: 'bold' } },
      data: rows.map(item => ({ name: item.categoryName, value: item.qty })),
    }],
  }, true)
}

async function loadData() {
  loading.value = true
  try {
    const [sum, trendData, wh, cat, alertData] = await Promise.all([
      statsOverview(), statsTrend(days.value), warehouseStock(), categoryStock(),
      selectStockAlertList({ pageNum: 1, pageSize: 6 }),
    ])
    overview.value = payload(sum)?.data || {}
    trend.value = payload(trendData)?.data
    const whRows = payload(wh)?.data || []
    const catRows = payload(cat)?.data || []
    const alertPage = payload(alertData)
    alerts.value = alertPage?.rows || alertPage?.data?.rows || []
    await nextTick()
    renderTrend()
    renderWarehouse(whRows)
    renderCategory(catRows)
  } catch (error) {
    ElMessage.error(error?.message || '统计数据加载失败')
  } finally {
    loading.value = false
  }
}

async function changeDays(value) {
  days.value = value
  try {
    trend.value = payload(await statsTrend(value))?.data
    renderTrend()
  } catch (error) {
    ElMessage.error(error?.message || '趋势数据加载失败')
  }
}

function handleResize() {
  charts().forEach(chart => chart.resize())
}

onMounted(async () => {
  await nextTick()
  trendInstance = echarts.init(trendChart.value)
  warehouseInstance = echarts.init(warehouseChart.value)
  categoryInstance = echarts.init(categoryChart.value)
  window.addEventListener('resize', handleResize)
  loadData()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  charts().forEach(chart => chart.dispose())
})
</script>

<template>
  <div class="min-h-screen bg-gray-50">
    <AdminHeader active="dashboard" />
    <main class="p-4">
      <div class="mb-3 text-sm text-gray-500">库存业务 / 数据统计</div>

      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
        <div v-for="card in cards" :key="card.key" class="p-4 rounded-xl bg-white shadow-sm flex items-center gap-4">
          <div class="w-12 h-12 rounded-lg grid place-items-center flex-shrink-0" :style="{ background: card.color + '18', color: card.color }">
            <svg viewBox="0 0 24 24" class="w-6 h-6 fill-none stroke-current" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="card.icon" /></svg>
          </div>
          <div>
            <p class="text-xs text-gray-400">{{ card.label }}</p>
            <p class="text-2xl font-semibold text-gray-800 mt-1">{{ overview[card.key] ?? 0 }}<span class="text-xs text-gray-400 ml-1">{{ card.unit }}</span></p>
          </div>
        </div>
      </div>

      <section class="p-5 rounded-xl bg-white shadow-sm mb-4">
        <div class="flex items-center justify-between mb-4">
          <div>
            <h2 class="text-base font-semibold text-gray-800">出入库趋势</h2>
            <p class="text-xs text-gray-400 mt-1">按库存流水统计每日入库与出库数量</p>
          </div>
          <div class="flex gap-2">
            <button v-for="option in [7, 30]" :key="option"
              class="h-8 px-4 rounded-lg text-sm"
              :class="days === option ? 'text-white bg-[var(--color-primary)]' : 'text-gray-600 border border-gray-300 bg-white'"
              @click="changeDays(option)">近{{ option }}天</button>
          </div>
        </div>
        <div ref="trendChart" class="w-full h-[320px]"></div>
      </section>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
        <section class="p-5 rounded-xl bg-white shadow-sm">
          <h2 class="text-base font-semibold text-gray-800 mb-1">各仓库库存分布</h2>
          <p class="text-xs text-gray-400 mb-3">按仓库汇总在库数量</p>
          <div ref="warehouseChart" class="w-full h-[260px]"></div>
        </section>
        <section class="p-5 rounded-xl bg-white shadow-sm">
          <h2 class="text-base font-semibold text-gray-800 mb-1">分类库存占比</h2>
          <p class="text-xs text-gray-400 mb-3">按商品分类汇总库存（TOP 10）</p>
          <div ref="categoryChart" class="w-full h-[260px]"></div>
        </section>
      </div>

      <section class="p-5 rounded-xl bg-white shadow-sm">
        <div class="flex items-center justify-between mb-3">
          <div>
            <h2 class="text-base font-semibold text-gray-800">库存预警</h2>
            <p class="text-xs text-gray-400 mt-1">低于安全库存或超出库存上限的商品</p>
          </div>
          <span class="px-2 py-1 rounded-full text-xs bg-red-100 text-red-700">{{ overview.alertCount ?? 0 }} 项预警</span>
        </div>
        <div class="overflow-x-auto rounded-lg border border-gray-100">
          <table class="w-full text-sm text-gray-600 whitespace-nowrap">
            <thead><tr class="bg-gray-50 text-gray-600">
              <th class="px-3 py-3 text-left">预警类型</th><th class="px-3 py-3 text-left">商品</th>
              <th class="px-3 py-3 text-left">仓库</th><th class="px-3 py-3 text-left">当前库存</th>
              <th class="px-3 py-3 text-left">安全范围</th>
            </tr></thead>
            <tbody>
              <tr v-for="row in alerts" :key="row.goodsId + '-' + row.warehouseId" class="border-b border-gray-100">
                <td class="px-3 py-3"><span class="px-2 py-1 rounded-full text-xs" :class="row.alertType === 'low' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'">{{ row.alertName }}</span></td>
                <td class="px-3 py-3">{{ row.goodsName }}</td><td class="px-3 py-3">{{ row.warehouseName }}</td>
                <td class="px-3 py-3">{{ row.qty }} {{ row.unit || '' }}</td>
                <td class="px-3 py-3">{{ row.minStock }} ~ {{ row.maxStock ?? '∞' }}</td>
              </tr>
              <tr v-if="!alerts.length"><td colspan="5" class="px-3 py-8 text-center text-gray-400">暂无预警</td></tr>
            </tbody>
          </table>
        </div>
      </section>
      <div v-if="loading" class="fixed bottom-5 right-5 px-4 py-2 rounded-lg bg-gray-800 text-white text-sm shadow-lg">数据加载中...</div>
    </main>
  </div>
</template>
