import request from '@/utils/request'

export function selectStockOutList(params) {
  return request.get('/wms/stockOut/selectStockOutList', { params })
}

export function selectStockOutByStockOutId(stockOutId) {
  return request.get(`/wms/stockOut/selectStockOutByStockOutId/${stockOutId}`)
}

export function insertStockOut(data) {
  return request.post('/wms/stockOut/insertStockOut', data)
}

export function updateStockOut(data) {
  return request.put('/wms/stockOut/updateStockOut', data)
}

export function deleteStockOutByStockOutIds(ids) {
  return request.delete(`/wms/stockOut/deleteStockOutByStockOutIds/${ids}`)
}

export function submitStockOut(id) {
  return request.put(`/wms/stockOut/submitStockOut/${id}`)
}

export function auditStockOut(id) {
  return request.put(`/wms/stockOut/auditStockOut/${id}`)
}

export function cancelStockOut(id) {
  return request.put(`/wms/stockOut/cancelStockOut/${id}`)
}

export function executeStockOut(id) {
  return request.put(`/wms/stockOut/executeStockOut/${id}`)
}
