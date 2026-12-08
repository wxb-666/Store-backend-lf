
<template>
  <aside class="sidebar">
    <div class="sidebar__top">
      <span v-if="storeName" class="store-name" :title="storeName">
        {{ storeName }}
      </span>
    </div>

    <button
      class="search-trigger"
      type="button"
      aria-label="Search"
    >
      <AppIcon name="search" :size="19" />
      <span>Search</span>
      <kbd>Ctrl K</kbd>
    </button>

    <nav class="sidebar__navigation" aria-label="Main navigation">
      <SidebarGroup
        class="top-navigation"
        :items="topNavigation"
        :active-item="activeItem"
        @select="handleSelect"
      />

      <SidebarGroup
        class="order-entry"
        :items="orderEntry"
        :active-item="activeItem"
        @select="handleSelect"
      />

      <SidebarGroup
        v-if="activeItem === 'orders'"
        class="order-links"
        :items="orderNavigation"
        :active-item="activeOrderItem"
        @select="handleOrderSelect"
      />

      <!-- Product 一级导航 -->
      <SidebarGroup
        class="product-entry"
        :items="productEntry"
        :active-item="activeItem"
        @select="handleSelect"
      />

      <!-- Product 二级导航 -->
      <SidebarGroup
        v-if="activeItem === 'products'"
        class="product-links"
        :items="productNavigation"
        :active-item="activeProductItem"
        @select="handleProductSelect"
      />

      <p class="sidebar__motto" aria-live="polite">
        <span>{{ motto[0] }}</span>
        <span>{{ motto[1] }}</span>
      </p>
    </nav>

    <div class="sidebar__footer">
      <div class="settings-control">
        <button
          class="nav-item"
          type="button"
          :aria-expanded="showSettings"
          @click="showSettings = !showSettings"
        >
          <AppIcon name="settings" />
          <span>Settings</span>
        </button>

        <Transition name="store-name-panel">
          <div v-if="showSettings" class="settings-panel">
            <label class="settings-field">
              <span>Store name</span>
              <input
                v-model.trim="storeName"
                type="text"
                maxlength="40"
                placeholder="Enter store name"
                aria-label="Store name"
              />
            </label>

            <div class="theme-setting">
              <span>Color theme</span>
              <div class="theme-options" role="group" aria-label="Color theme">
                <button
                  v-for="option in themeOptions"
                  :key="option.value"
                  class="theme-option"
                  :class="{ 'is-selected': theme === option.value }"
                  type="button"
                  :aria-pressed="theme === option.value"
                  @click="setTheme(option.value)"
                >
                  <span class="theme-swatch" :class="`theme-swatch--${option.value}`" />
                  {{ option.label }}
                </button>
              </div>
            </div>
          </div>
        </Transition>
      </div>

      <div class="account">
        <span class="account__avatar">SUP</span>
        <strong>support</strong>
        <button
          class="icon-button account__bell"
          type="button"
          aria-label="Notifications"
        >
          <AppIcon name="bell" :size="19" />
        </button>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon, { type IconName } from '../ui/AppIcon.vue'
import SidebarGroup from './SidebarGroup.vue'
import { useStoreSettings, type ThemeName } from '../../stores/storeSettings'

const route = useRoute()
const router = useRouter()

const activeItem = computed(() =>
  route.path === '/home'
    ? 'home'
    : route.path.includes('orders')
      ? 'orders'
      : route.path.startsWith('/all_products')
        ? 'products'
        : ''
)

const activeOrderItem = computed(() =>
  route.path === '/all_orders'
    ? 'all-orders'
    : route.path === '/abandoned_orders'
      ? 'abandoned-orders'
      : route.path === '/risk_orders'
        ? 'risk-orders'
        : ''
)

const activeProductItem = computed(() => {
  if (route.path === '/all_products') return 'product-list'
  if (route.path === '/all_products/stock') return 'stock-list'
  if (route.path === '/all_products/category') return 'products-category'
  return ''
})

const { storeName, theme, themeOptions, setTheme } = useStoreSettings()
const showSettings = ref(false)
const themeMottos: Record<ThemeName, [string, string]> = {
  classic: ['Dream Big.', 'Start Small.'],
  sage: ['Stay Focused.', 'Keep Growing.'],
  indigo: ['Less Noise.', 'More Progress.'],
  horizon: ['Think Bigger.', 'Go Further.'],
  momentum: ['Calm Energy.', 'Bold Actions.'],
}
const motto = computed(() => themeMottos[theme.value])

type NavigationItem = {
  id: string
  label: string
  icon: IconName
  disabled?: boolean
}

const topNavigation: NavigationItem[] = [
  { id: 'home', label: 'Home', icon: 'home' },
]

const orderEntry: NavigationItem[] = [
  { id: 'orders', label: 'Orders', icon: 'orders' },
]

const orderNavigation: NavigationItem[] = [
  { id: 'all-orders', label: 'All orders', icon: 'orders' },
  {
    id: 'abandoned-orders',
    label: 'Abandoned orders',
    icon: 'orders',
  },
  {
    id: 'risk-orders',
    label: 'Risk orders',
    icon: 'orders',
  },
]

const productEntry: NavigationItem[] = [
  { id: 'products', label: 'Products', icon: 'tag' },
]

const productNavigation: NavigationItem[] = [
  { id: 'product-list', label: 'Product list', icon: 'tag' },
  { id: 'stock-list', label: 'Stock list', icon: 'tag' },
  {
    id: 'products-category',
    label: 'Products category',
    icon: 'tag',
  },
]

const handleSelect = (label: string) => {
  if (label === 'home') {
    void router.push({ name: 'home' })
  }

  if (label === 'orders') {
    void router.push({ name: 'allOrders' })
  }

  if (label === 'products') {
    void router.push({ name: 'productList' })
  }
}

const handleOrderSelect = (label: string) => {
  if (label === 'all-orders') {
    void router.push({ name: 'allOrders' })
  }
}

const handleProductSelect = (label: string) => {
  if (label === 'product-list') {
    void router.push({ name: 'productList' })
  }

  if (label === 'stock-list') {
    void router.push({ name: 'stockList' })
  }

  if (label === 'products-category') {
    void router.push({ name: 'productsCategory' })
  }
}
</script>

<style scoped>
.sidebar { display: flex; flex: 0 0 250px; flex-direction: column; min-width: 0; height: 100%; padding: 20px 16px 16px; color: #b8b8b8; background: #0c0c0c; }
.sidebar__top { display: flex; align-items: center; min-width: 0; height: 34px; gap: 12px; margin: 0 4px 24px; }
.store-name { overflow: hidden; color: #f1f1f1; font-size: 20px; font-weight: 600; text-overflow: ellipsis; text-transform: uppercase; white-space: nowrap; }
.icon-button { display: inline-grid; padding: 6px; color: inherit; background: transparent; border: 0; border-radius: 7px; place-items: center; }
.icon-button:hover { color: white; background: #2a2a2a; }
.search-trigger { display: flex; align-items: center; width: 100%; height: 36px; gap: 9px; padding: 0 11px; margin-bottom: 18px; color: #bebebe; text-align: left; background: #303030; border: 0; border-radius: 12px; }.search-trigger span { flex: 1; font-size: 14px; }.search-trigger kbd { color: #bbb; font: inherit; font-size: 13px; }
.sidebar__navigation { display: flex; flex: 1; flex-direction: column; min-height: 0; overflow-y: auto; scrollbar-width: none; }.sidebar__navigation::-webkit-scrollbar { display: none; }.sidebar__navigation :deep(.nav-group + .nav-group) { margin-top: 18px; }.sidebar__navigation :deep(.nav-group__title) { padding: 5px 7px 10px; margin: 0; color: #999; font-size: 13px; }.sidebar__navigation :deep(.nav-group__title::after) { margin-left: 5px; content: '›'; }.sidebar__navigation :deep(.nav-group__divider) { height: 1px; margin: 13px 7px; background: #2b2b2b; }
.sidebar__motto { position: relative; display: grid; align-content: center; min-height: 210px; gap: 8px; overflow: hidden; padding: 22px 13px 22px 16px; margin: auto 0; color: #d7a578; background: linear-gradient(145deg, rgb(255 255 255 / 6%), rgb(255 255 255 / 1%)); border: 1px solid rgb(255 255 255 / 10%); border-radius: 17px; box-shadow: inset 0 1px rgb(255 255 255 / 4%); }.sidebar__motto::before { position: absolute; top: -29px; right: -30px; width: 116px; height: 116px; content: ''; border: 1px solid rgb(255 255 255 / 11%); border-radius: 50%; box-shadow: 0 0 0 12px rgb(255 255 255 / 2%), 0 0 0 27px rgb(255 255 255 / 2%); }.sidebar__motto::after { position: absolute; top: 22px; bottom: 22px; left: 0; width: 3px; content: ''; background: linear-gradient(180deg, transparent, #eb873f 20% 80%, transparent); border-radius: 4px; }.sidebar__motto span { position: relative; z-index: 1; display: block; font-family: Georgia, 'Times New Roman', serif; font-size: 21px; line-height: 1.15; letter-spacing: -.35px; white-space: nowrap; }.sidebar__motto span:first-child { color: #d7a578; font-size: 19px; font-style: italic; font-weight: 500; }.sidebar__motto span:last-child { color: #fff; font-size: 24px; font-weight: 700; letter-spacing: -.75px; text-shadow: 0 2px 12px rgb(0 0 0 / 28%); }
.sidebar__navigation :deep(.nav-item), .nav-item { display: flex; align-items: center; width: 100%; gap: 11px; min-height: 38px; padding: 0 9px; color: #bebebe; font-size: 15px; text-align: left; background: transparent; border: 0; border-radius: 12px; }.sidebar__navigation :deep(.nav-item:hover), .nav-item:hover { color: #fff; background: #252525; }.sidebar__navigation :deep(.nav-item.is-active) { color: #fff; background: linear-gradient(180deg, #353535, #2d2d2d); box-shadow: inset 0 1px #4a4a4a; }
.order-entry { margin-top: 0 !important; }.order-links { margin: 2px 0 0 18px !important; }.order-links :deep(.nav-item) { min-height: 34px; font-size: 14px; }.order-links :deep(.nav-item svg) { display: none; }.after-order-navigation { margin-top: 4px !important; }
.sidebar__footer { padding-top: 12px; border-top: 1px solid #292929; }.settings-control { position: relative; }.settings-panel { position: absolute; bottom: calc(100% + 7px); left: 0; z-index: 10; display: grid; width: 100%; gap: 12px; padding: 10px; color: #aaa; font-size: 12px; background: #292929; border: 1px solid #494949; border-radius: 9px; box-shadow: 0 10px 24px rgb(0 0 0 / 28%); }.settings-field, .theme-setting { display: grid; gap: 6px; }.settings-field input { width: 100%; height: 34px; padding: 0 10px; color: #f1f1f1; font: inherit; font-size: 14px; background: #1d1d1d; border: 1px solid #414141; border-radius: 6px; outline: 0; }.settings-field input::placeholder { color: #888; }.settings-field input:focus { border-color: #777; box-shadow: 0 0 0 2px rgb(255 255 255 / 8%); }.theme-options { display: grid; gap: 4px; }.theme-option { display: flex; align-items: center; gap: 8px; min-height: 30px; padding: 0 7px; color: #ddd; text-align: left; background: transparent; border: 1px solid transparent; border-radius: 6px; }.theme-option:hover, .theme-option.is-selected { background: #353535; }.theme-option.is-selected { border-color: #555; }.theme-swatch { width: 16px; height: 16px; flex: 0 0 auto; border: 1px solid rgb(255 255 255 / 30%); border-radius: 50%; }.theme-swatch--classic { background: linear-gradient(135deg, #171717 50%, #eb873f 50%); }.theme-swatch--sage { background: linear-gradient(135deg, #19372e 50%, #78977a 50%); }.theme-swatch--indigo { background: linear-gradient(135deg, #17243d 50%, #6478d2 50%); }.store-name-panel-enter-active, .store-name-panel-leave-active { transition: opacity .16s ease, transform .16s ease; }.store-name-panel-enter-from, .store-name-panel-leave-to { opacity: 0; transform: translateY(6px) scale(.97); }.account { display: flex; align-items: center; gap: 7px; min-height: 43px; padding: 8px 6px 0; color: #ddd; font-size: 15px; white-space: nowrap; }.account__avatar { display: grid; width: 26px; height: 24px; color: white; font-size: 8px; font-weight: 800; background: #8659eb; border-radius: 7px; place-items: center; }.account__badge { padding: 3px 8px; color: #aaa; font-size: 12px; background: #333; border-radius: 10px; }.account__bell { margin-left: auto; }
.sidebar__navigation :deep(.nav-item:disabled) { color: #777; cursor: not-allowed; }
.sidebar__navigation :deep(.nav-item:disabled:hover) { color: #777; background: transparent; }
.order-links :deep(.nav-item:disabled), .order-links :deep(.nav-item:disabled:hover) { color: #bebebe; cursor: default; }
.product-links {
  margin: 2px 0 6px 18px !important;
}

.product-links :deep(.nav-item) {
  min-height: 34px;
  font-size: 14px;
}

.product-links :deep(.nav-item svg) {
  display: none;
}

.product-entry {
  margin-top: 1px !important;
}
.theme-swatch--horizon {
  background: linear-gradient(135deg, #251b35 50%, #7657e8 50%);
}

.theme-swatch--momentum {
  background: linear-gradient(135deg, #493629 38%, #f2f5fc 38% 68%, #315efb 68%);
}
</style>
