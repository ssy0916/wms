import request from '@/utils/request'

// 分页查询仓库列表
export function selectWarehouseList(query) {
  return request({
    url: '/wms/warehouse/selectWarehouseList',
    method: 'get',
    params: query
  })
}

// 查询全部仓库
export function selectWarehouseAll() {
  return request({
    url: '/wms/warehouse/selectWarehouseAll',
    method: 'get'
  })
}

// 查询仓库-库区-库位三级树
export function selectWarehouseTree() {
  return request({
    url: '/wms/warehouse/selectWarehouseTree',
    method: 'get'
  })
}

// 根据仓库ID查询仓库信息
export function selectWarehouseByWarehouseId(warehouseId) {
  return request({
    url: '/wms/warehouse/selectWarehouseByWarehouseId/' + warehouseId,
    method: 'get'
  })
}

// 新增仓库
export function insertWarehouse(data) {
  return request({
    url: '/wms/warehouse/insertWarehouse',
    method: 'post',
    data
  })
}

// 修改仓库
export function updateWarehouse(data) {
  return request({
    url: '/wms/warehouse/updateWarehouse',
    method: 'put',
    data
  })
}

// 删除仓库；存在库区时由后端拦截
export function deleteWarehouseByWarehouseIds(warehouseIds) {
  const ids = Array.isArray(warehouseIds) ? warehouseIds.join(',') : warehouseIds
  return request({
    url: '/wms/warehouse/deleteWarehouseByWarehouseIds/' + ids,
    method: 'delete'
  })
}
