import request from '@/utils/request'

export function statsOverview() {
  return request.get('/wms/stats/overview')
}

export function statsTrend(days) {
  return request.get('/wms/stats/trend', { params: { days } })
}

export function warehouseStock() {
  return request.get('/wms/stats/warehouseStock')
}

export function categoryStock() {
  return request.get('/wms/stats/categoryStock')
}
