import request from '@/utils/request'

// 分页查询库区列表
export function selectAreaList(query) {
  return request({
    url: '/wms/area/selectAreaList',
    method: 'get',
    params: query
  })
}

// 查询全部库区
export function selectAreaAll() {
  return request({
    url: '/wms/area/selectAreaAll',
    method: 'get'
  })
}

// 根据库区ID查询库区信息
export function selectAreaByAreaId(areaId) {
  return request({
    url: '/wms/area/selectAreaByAreaId/' + areaId,
    method: 'get'
  })
}

// 新增库区
export function insertArea(data) {
  return request({
    url: '/wms/area/insertArea',
    method: 'post',
    data
  })
}

// 修改库区
export function updateArea(data) {
  return request({
    url: '/wms/area/updateArea',
    method: 'put',
    data
  })
}

// 删除库区；存在库位时由后端拦截
export function deleteAreaByAreaIds(areaIds) {
  const ids = Array.isArray(areaIds) ? areaIds.join(',') : areaIds
  return request({
    url: '/wms/area/deleteAreaByAreaIds/' + ids,
    method: 'delete'
  })
}
