import request from '../utils/request'

// 分页查询供应商列表
export function selectSupplierList(query) {
  return request({
    url: '/wms/supplier/selectSupplierList',
    method: 'get',
    params: query,
  })
}

// 查询全部供应商
export function selectSupplierListAll(query) {
  return request({
    url: '/wms/supplier/selectSupplierListAll',
    method: 'get',
    params: query,
  })
}

// 根据供应商ID查询供应商信息
export function selectSupplierBySupplierId(supplierId) {
  return request({
    url: '/wms/supplier/selectSupplierBySupplierId/' + supplierId,
    method: 'get',
  })
}

// 新增供应商
export function insertSupplier(data) {
  return request({
    url: '/wms/supplier/insertSupplier',
    method: 'post',
    data,
  })
}

// 修改供应商
export function updateSupplier(data) {
  return request({
    url: '/wms/supplier/updateSupplier',
    method: 'put',
    data,
  })
}

// 删除供应商，supplierIds 可以是单个ID、ID数组或逗号分隔的ID字符串
export function deleteSupplierBySupplierIds(supplierIds) {
  const ids = Array.isArray(supplierIds) ? supplierIds.join(',') : supplierIds
  return request({
    url: '/wms/supplier/deleteSupplierBySupplierIds/' + ids,
    method: 'delete',
  })
}

// 导入供应商 Excel 表
export function importSupplier(file) {
  const formData = new FormData()
  formData.append('file', file)
  return request({
    url: '/wms/supplier/import',
    method: 'post',
    data: formData,
    timeout: 60000,
  })
}

// 导出供应商 Excel 表
export function exportSupplier(query) {
  return request({
    url: '/wms/supplier/export',
    method: 'get',
    params: query,
    responseType: 'blob',
  })
}
