import request from '@/utils/request'

//查询某商品在各仓库/库位/批次的库存分布明细
export function selectInventoryByGoodsId(goodsId) {
  return request({
    url: '/wms/inventory/selectInventoryByGoodsId/' + goodsId,
    method: 'get'
  })
}

//分页查询某商品的库存流水(params: goodsId + pageNum/pageSize)
export function selectLogByGoodsId(query) {
  return request({
    url: '/wms/inventory/selectLogByGoodsId',
    method: 'get',
    params: query
  })
}

export function selectInventoryList(params) {
  return request.get('/wms/inventory/selectInventoryList', { params })
}

export function selectInventoryAll(params) {
  return request.get('/wms/inventory/selectInventoryAll', { params })
}

export function selectInventoryLogList(params) {
  return request.get('/wms/inventory/selectInventoryLogList', { params })
}

export function selectStockAlertList(params) {
  return request.get('/wms/inventory/selectStockAlertList', { params })
}

export function adjustStock(data) {
  return request.post('/wms/inventory/adjustStock', data)
}

export function transferStock(data) {
  return request.post('/wms/inventory/transferStock', data)
}

export function createStockCheck(data) {
  return request.post('/wms/inventory/createStockCheck', data)
}

export function selectStockCheckDetail(checkId) {
  return request.get(`/wms/inventory/selectStockCheckDetail/${checkId}`)
}

export function submitStockCheck(data) {
  return request.put('/wms/inventory/submitStockCheck', data)
}

// 兼容旧版单条盘点接口
export function checkStock(data) {
  return request.post('/wms/inventory/checkStock', data)
}

export function selectAdjustList(params) {
  return request.get('/wms/inventory/selectAdjustList', { params })
}

export function selectTransferList(params) {
  return request.get('/wms/inventory/selectTransferList', { params })
}

export function selectCheckList(params) {
  return request.get('/wms/inventory/selectCheckList', { params })
}
