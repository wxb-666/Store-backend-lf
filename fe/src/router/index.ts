import { createRouter, createWebHistory } from 'vue-router'
import { watch } from 'vue'
import { useStoreSettings } from '../stores/storeSettings'
import DashboardView from '../views/DashboardView.vue'
import OrdersView from '../views/OrdersView.vue'
import OrderDetailView from '../views/OrderDetailView.vue'
import ProductsView from '../views/ProductsView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/home' },
    { path: '/home', name: 'home', component: DashboardView, meta: { title: 'Home' } },
    { path: '/all_orders', name: 'allOrders', component: OrdersView, meta: { title: 'All orders' } },
    { path: '/orders/:orderNumber', name: 'orderDetail', component: OrderDetailView, props: true, meta: { title: 'Order details' } },
    // Keep unimplemented order sections safe until their pages are ready.
    { path: '/all_products', name: 'productList', component: ProductsView, meta: { title: 'Product list' } },
    { path: '/abandoned_orders', redirect: { name: 'allOrders' } },
    { path: '/risk_orders', redirect: { name: 'allOrders' } },
    { path: '/:pathMatch(.*)*', redirect: '/home' },
  ],
})

const { storeName } = useStoreSettings()

watch(
  () => [router.currentRoute.value.meta.title, storeName.value] as const,
  ([pageTitle, currentStoreName]) => {
    if (typeof document === 'undefined') {
      return
    }

    const title = typeof pageTitle === 'string' ? pageTitle : 'Store admin'
    const name = currentStoreName.trim()
    document.title = name ? `${title} - ${name}` : title
  },
  { immediate: true },
)

export default router
