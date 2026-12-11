import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from '@/utils/auth'

import LoginView from '../views/LoginView.vue'
import IndexView from '../views/IndexView.vue'
import SystemLayout from '../views/SystemLayout.vue'
import UsersView from '../views/UsersView.vue'
import RolesView from '../views/RolesView.vue'
import MenuView from '../views/MenuView.vue'
import SupplierView from '../views/SupplierView.vue'
import CustomerView from '../views/wms/customer/index.vue'
import GoodsView from '../views/wms/goods/index.vue'
import CategoryView from '../views/wms/goods/category/index.vue'
import WarehouseView from '../views/wms/warehouse/index.vue'
import StockInView from '../views/wms/stock/StockInView.vue'
import StockOutView from '../views/wms/stock/StockOutView.vue'
import InventoryView from '../views/wms/stock/InventoryView.vue'
import DashboardView from '../views/wms/stock/DashboardView.vue'
import StockFreezeView from '../views/wms/stockFreeze/index.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/login' },
    { path: '/login', component: LoginView },
    { path: '/index', component: IndexView, meta: { requiresAuth: true } },
    { path: '/wms/supplier', component: SupplierView, meta: { requiresAuth: true, title: '供应商管理' } },
    { path: '/wms/customer', component: CustomerView, meta: { requiresAuth: true, title: '客户管理' } },
    { path: '/wms/goods', component: GoodsView, meta: { requiresAuth: true, title: '商品管理' } },
    { path: '/wms/category', component: CategoryView, meta: { requiresAuth: true, title: '商品分类' } },
    { path: '/wms/warehouse', component: WarehouseView, meta: { requiresAuth: true, title: '仓库管理' } },
    { path: '/wms/stockIn', component: StockInView, meta: { requiresAuth: true, title: '入库单' } },
    { path: '/wms/stockOut', component: StockOutView, meta: { requiresAuth: true, title: '出库单' } },
    { path: '/wms/inventory', component: InventoryView, meta: { requiresAuth: true, title: '库存查询' } },
    { path: '/wms/stockFreeze', component: StockFreezeView, meta: { requiresAuth: true, title: '库存冻结' } },
    { path: '/wms/dashboard', component: DashboardView, meta: { requiresAuth: true, title: '数据统计' } },
    {
      path: '/system',
      component: SystemLayout,
      redirect: '/system/users',
      meta: { requiresAuth: true },
      children: [
        { path: 'users', component: UsersView, meta: { title: '用户管理' } },
        { path: 'roles', component: RolesView, meta: { title: '角色管理' } },
        { path: 'menu', component: MenuView, meta: { title: '菜单管理' } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/login' },
  ],
})

router.beforeEach((to) => {
  const loggedIn = Boolean(getToken())

  if (to.meta.requiresAuth && !loggedIn) {
    return '/login'
  }

  if (to.path === '/login' && loggedIn) {
    return '/index'
  }
})

export default router
