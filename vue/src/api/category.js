import request from '@/utils/request'

// 查询商品分类列表(平铺数据，前端组树)
export function selectCategoryList(query) {
  return request({
    url: '/wms/category/selectCategoryList',
    method: 'get',
    params: query
  })
}

// 根据分类ID查询商品分类信息
export function selectCategoryByCategoryId(categoryId) {
  return request({
    url: '/wms/category/selectCategoryByCategoryId/' + categoryId,
    method: 'get'
  })
}

// 新增商品分类
export function insertCategory(data) {
  return request({
    url: '/wms/category/insertCategory',
    method: 'post',
    data: data
  })
}

// 修改商品分类
export function updateCategory(data) {
  return request({
    url: '/wms/category/updateCategory',
    method: 'put',
    data: data
  })
}

// 删除商品分类
export function deleteCategoryByCategoryId(categoryId) {
  return request({
    url: '/wms/category/deleteCategoryByCategoryId/' + categoryId,
    method: 'delete'
  })
}
