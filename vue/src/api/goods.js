import request from '@/utils/request'

// 分页查询商品列表
export function selectGoodsList(query) {
  return request({
    url: '/wms/goods/selectGoodsList',
    method: 'get',
    params: query
  })
}

// 查询全部商品
export function selectGoodsListAll(query) {
  return request({
    url: '/wms/goods/selectGoodsListAll',
    method: 'get',
    params: query
  })
}

// 根据商品ID查询商品信息
export function selectGoodsByGoodsId(goodsId) {
  return request({
    url: '/wms/goods/selectGoodsByGoodsId/' + goodsId,
    method: 'get'
  })
}

// 新增商品
export function insertGoods(data) {
  return request({
    url: '/wms/goods/insertGoods',
    method: 'post',
    data
  })
}

// 修改商品
export function updateGoods(data) {
  return request({
    url: '/wms/goods/updateGoods',
    method: 'put',
    data
  })
}

// 删除商品，goodsIds 可以是单个ID、ID数组或逗号分隔的ID字符串
export function deleteGoodsByGoodsIds(goodsIds) {
  const ids = Array.isArray(goodsIds) ? goodsIds.join(',') : goodsIds
  return request({
    url: '/wms/goods/deleteGoodsByGoodsIds/' + ids,
    method: 'delete'
  })
}

// 下载商品导入模板（响应类型为二进制文件流）
export function importTemplate() {
  return request({
    url: '/wms/goods/importTemplate',
    method: 'get',
    responseType: 'blob'
  })
}

// 上传导入商品 Excel
export function importGoods(data) {
  return request({
    url: '/wms/goods/importData',
    method: 'post',
    data,
    headers: { repeatSubmit: false },
    timeout: 60000
  })
}

// 按条件导出商品 Excel（响应类型为二进制文件流）
export function exportGoods(query) {
  return request({
    url: '/wms/goods/export',
    method: 'get',
    params: query,
    responseType: 'blob'
  })
}
