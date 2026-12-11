import request from '@/utils/request'

// 分页查询库位列表
export function selectLocationList(query) {
  return request({
    url: '/wms/location/selectLocationList',
    method: 'get',
    params: query
  })
}

// 查询全部库位
export function selectLocationAll() {
  return request({
    url: '/wms/location/selectLocationAll',
    method: 'get'
  })
}

// 根据库位ID查询库位信息
export function selectLocationByLocationId(locationId) {
  return request({
    url: '/wms/location/selectLocationByLocationId/' + locationId,
    method: 'get'
  })
}

// 新增库位
export function insertLocation(data) {
  return request({
    url: '/wms/location/insertLocation',
    method: 'post',
    data
  })
}

// 修改库位
export function updateLocation(data) {
  return request({
    url: '/wms/location/updateLocation',
    method: 'put',
    data
  })
}

// 根据库位ID批量删除库位
export function deleteLocationByLocationIds(locationIds) {
  const ids = Array.isArray(locationIds) ? locationIds.join(',') : locationIds
  return request({
    url: '/wms/location/deleteLocationByLocationIds/' + ids,
    method: 'delete'
  })
}
