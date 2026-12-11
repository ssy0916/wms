import request from '../../utils/request'

// 查询菜单列表(平铺全量，前端组装树)
export function selectMenuList(query) {
  return request({
    url: '/system/menu/selectMenuList',
    method: 'get',
    params: query
  })
}

// 按ID查询菜单
export function selectMenuByMenuId(menuId) {
  return request({
    url: '/system/menu/selectMenuByMenuId/' + menuId,
    method: 'get'
  })
}

// 查询上级菜单下拉(仅目录)
export function selectParentMenuList() {
  return request({
    url: '/system/menu/selectParentMenuList',
    method: 'get'
  })
}

// 新增菜单
export function insertMenu(data) {
  return request({
    url: '/system/menu/insertMenu',
    method: 'post',
    data
  })
}

// 修改菜单
export function updateMenu(data) {
  return request({
    url: '/system/menu/updateMenu',
    method: 'put',
    data
  })
}

// 删除菜单
export function deleteMenuByMenuId(menuId) {
  return request({
    url: '/system/menu/deleteMenuByMenuId/' + menuId,
    method: 'delete'
  })
}
