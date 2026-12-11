import request from '@/utils/request'

export function selectStockInList(params) {
  return request.get('/wms/stockIn/selectStockInList', { params })
}

export function selectStockInByStockInId(stockInId) {
  return request.get(`/wms/stockIn/selectStockInByStockInId/${stockInId}`)
}

export function insertStockIn(data) {
  return request.post('/wms/stockIn/insertStockIn', data)
}

export function updateStockIn(data) {
  return request.put('/wms/stockIn/updateStockIn', data)
}

export function deleteStockInByStockInIds(ids) {
  return request.delete(`/wms/stockIn/deleteStockInByStockInIds/${ids}`)
}

export function submitStockIn(id) {
  return request.put(`/wms/stockIn/submitStockIn/${id}`)
}

export function auditStockIn(id) {
  return request.put(`/wms/stockIn/auditStockIn/${id}`)
}

export function rejectStockIn(id) {
  return request.put(`/wms/stockIn/rejectStockIn/${id}`)
}

export function cancelStockIn(id) {
  return request.put(`/wms/stockIn/cancelStockIn/${id}`)
}

export function executeStockIn(id) {
  return request.put(`/wms/stockIn/executeStockIn/${id}`)
}
