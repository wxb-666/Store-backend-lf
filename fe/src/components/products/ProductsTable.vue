
<template>
  <div class="products-table-wrap">
    <table class="products-table" :aria-busy="loading">
      <thead>
        <tr>
          <th class="checkbox-column">
            <input v-model="allSelected" type="checkbox" aria-label="Select all products" />
          </th>
          <th class="image-column">Product image</th>
          <th>Product name</th>
          <th>Selling price</th>
          <th>Stock</th>
          <th>Categories</th>
          <th>Operation</th>
        </tr>
      </thead>

      <tbody>
        <tr v-for="product in products" :key="product.product_id">
          <td>
            <input
              v-model="selectedIds"
              type="checkbox"
              :value="product.product_id"
              :aria-label="`Select ${product.product_name}`"
            />
          </td>

          <td>
            <img
              class="product-image"
              :src="product.product_image || fallbackImage"
              :alt="product.product_name"
              loading="lazy"
              @error="useFallbackImage"
            />
          </td>

          <td class="product-name-cell">
            <strong>{{ product.product_name }}</strong>
            <small v-if="product.is_listed === 0" class="removed-status">
              ○ Removed
            </small>
          </td>

          <td class="price-cell">
            {{ formatPrice(product.product_price, product.currency_code) }}
          </td>

          <td class="stock-cell">
            {{ product.product_stock === 0 ? 'No use inventory' : product.product_stock }}
          </td>

          <td>
            <div class="tag-list">
              <span
                v-for="item in product.tags.slice(0, 2)"
                :key="item.tag_id"
                class="product-tag"
              >
                {{ item.tag_name }}
              </span>
              <span
                v-if="product.tags.length > 2"
                class="product-tag-overflow"
                :title="product.tags.slice(2).map((item) => item.tag_name).join(', ')"
                :aria-label="`And ${product.tags.length - 2} more categories`"
              >
                ⋯
              </span>
              <span v-if="product.tags.length === 0">—</span>
            </div>
          </td>

          <td>
            <div class="operation-list">
              <button type="button">Copy</button>
              <button type="button">Preview</button>
              <button type="button">Top</button>
            </div>
          </td>
        </tr>

        <tr v-if="loading">
          <td colspan="7" class="empty-cell">Loading products…</td>
        </tr>
        <tr v-else-if="errorMessage">
          <td colspan="7" class="empty-cell error-cell">
            {{ errorMessage }}
            <button type="button" class="retry-button" @click="loadProducts">Retry</button>
          </td>
        </tr>
        <tr v-else-if="products.length === 0">
          <td colspan="7" class="empty-cell">
            No products found.
          </td>
        </tr>
      </tbody>
    </table>

    <footer v-if="!errorMessage" class="pagination">
      <span class="total-count">{{ total }} {{ total === 1 ? 'product' : 'products' }}</span>

      <div class="page-controls">
        <!-- 上一页 -->
        <button
          type="button"
          :disabled="page <= 1 || loading"
          aria-label="Previous page"
          @click="page--"
        >
          <svg
            viewBox="0 0 16 16"
            aria-hidden="true"
          >
            <path
              d="M10 3 5 8l5 5"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>

        <span>Page {{ page }} of {{ totalPages }}</span>

        <!-- 下一页 -->
        <button
          type="button"
          :disabled="page >= totalPages || loading"
          aria-label="Next page"
          @click="page++"
        >
          <svg
            viewBox="0 0 16 16"
            aria-hidden="true"
          >
            <path
              d="M6 3 11 8l-5 5"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>

      <div ref="pageSizeFilter" class="page-size">
        <span>Rows per page</span>
        <div class="page-size-select">
          <button
            class="page-size-trigger"
            type="button"
            aria-haspopup="listbox"
            :aria-expanded="pageSizeOpen"
            @click="pageSizeOpen = !pageSizeOpen"
          >
            {{ pageSize }}
            <span
              class="page-size-chevron"
              :class="{ 'is-open': pageSizeOpen }"
              aria-hidden="true"
            ></span>
          </button>

          <div
            v-if="pageSizeOpen"
            class="page-size-menu"
            role="listbox"
            aria-label="Rows per page"
          >
            <button
              v-for="size in pageSizeOptions"
              :key="size"
              class="page-size-option"
              :class="{ 'is-selected': pageSize === size }"
              type="button"
              role="option"
              :aria-selected="pageSize === size"
              @click="selectPageSize(size)"
            >
              {{ size }}
            </button>
          </div>
        </div>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { fetchProducts, type ProductListItem, type ProductTag } from '../../api/products'

const props = defineProps<{
  activeTab: 'all' | 'on-sale' | 'removed'
  tag: string
  minPrice: string
  maxPrice: string
  domain: string
  query: string
}>()

const emit = defineEmits<{
  tagsUpdated: [tags: ProductTag[]]
}>()

const products = ref<ProductListItem[]>([])
const selectedIds = ref<number[]>([])
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)
const loading = ref(false)
const errorMessage = ref('')
const pageSizeOptions = [20, 50, 100]
const pageSizeOpen = ref(false)
const pageSizeFilter = ref<HTMLElement | null>(null)
const fallbackImage = 'data:image/svg+xml,%3Csvg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 52"%3E%3Crect width="48" height="52" fill="%23f1f1f1"/%3E%3Cpath d="M8 38l10-11 7 7 6-6 9 10H8z" fill="%23c8c8c8"/%3E%3Ccircle cx="18" cy="17" r="4" fill="%23c8c8c8"/%3E%3C/svg%3E'
let activeController: AbortController | undefined

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))

const allSelected = computed({
  get: () => products.value.length > 0 && products.value.every((product) => selectedIds.value.includes(product.product_id)),
  set: (checked: boolean) => {
    const currentPageIds = products.value.map((product) => product.product_id)
    selectedIds.value = checked
      ? [...new Set([...selectedIds.value, ...currentPageIds])]
      : selectedIds.value.filter((id) => !currentPageIds.includes(id))
  },
})

watch(
  () => [props.activeTab, props.tag, props.minPrice, props.maxPrice, props.domain, props.query],
  () => {
    page.value = 1
    selectedIds.value = []
    void loadProducts()
  },
)

watch([page, pageSize], () => {
  void loadProducts()
}, { immediate: true })

watch(totalPages, (value) => {
  if (page.value > value) page.value = value
})

async function loadProducts() {
  activeController?.abort()
  const controller = new AbortController()
  activeController = controller
  loading.value = true
  errorMessage.value = ''

  try {
    const result = await fetchProducts({
      page: page.value,
      pageSize: pageSize.value,
      query: props.query.trim() || undefined,
      domain: props.domain.trim() || undefined,
      minPrice: props.minPrice || undefined,
      maxPrice: props.maxPrice || undefined,
      tagId: props.tag ? Number(props.tag) : undefined,
      isListed: props.activeTab === 'all' ? undefined : props.activeTab === 'on-sale' ? 1 : 0,
    }, controller.signal)

    if (controller.signal.aborted) return
    products.value = result.items
    total.value = result.total
    selectedIds.value = selectedIds.value.filter((id) => result.items.some((product) => product.product_id === id))

    const tags = new Map<number, ProductTag>()
    result.items.forEach((product) => product.tags.forEach((tag) => tags.set(tag.tag_id, tag)))
    emit('tagsUpdated', [...tags.values()].sort((left, right) => left.tag_name.localeCompare(right.tag_name)))
  } catch (error) {
    if (controller.signal.aborted) return
    errorMessage.value = error instanceof Error ? error.message : 'Unable to load products. Please try again.'
    products.value = []
    total.value = 0
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

function closePageSizeMenu(event: PointerEvent) {
  if (!(event.target instanceof Node && pageSizeFilter.value?.contains(event.target))) {
    pageSizeOpen.value = false
  }
}

function selectPageSize(size: number) {
  pageSize.value = size
  page.value = 1
  pageSizeOpen.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', closePageSizeMenu)
})

onUnmounted(() => {
  activeController?.abort()
  document.removeEventListener('pointerdown', closePageSizeMenu)
})

function formatPrice(price: string, currency: string) {
  const value = Number(price)
  if (!Number.isFinite(value)) return `${currency} ${price}`
  try {
    return new Intl.NumberFormat('en-US', { style: 'currency', currency: currency || 'USD' }).format(value)
  } catch {
    return `${currency || 'USD'} ${price}`
  }
}

function useFallbackImage(event: Event) {
  const target = event.target as HTMLImageElement
  target.src = fallbackImage
}
</script>

<style scoped>
.products-table-wrap {
  min-width: 0;
  overflow: auto;
  background: #fff;
  border: 1px solid #ededed;
  border-radius: 7px;
}

.products-table {
  width: 100%;
  min-width: 900px;
  border-spacing: 0;
  border-collapse: separate;
  font-size: 14px;
}

.products-table th {
  height: 56px;
  padding: 0 15px;
  color: #303030;
  font-weight: 500;
  text-align: left;
  white-space: nowrap;
  background: #fafafa;
  border-bottom: 1px solid #e9e9e9;
}

.products-table td {
  height: 78px;
  padding: 9px 15px;
  color: #444;
  white-space: nowrap;
  border-bottom: 1px solid #ededed;
}

.products-table tbody tr:last-child td {
  border-bottom: 0;
}

.products-table tbody tr:hover {
  background: #fffaf4;
}

.checkbox-column {
  width: 46px;
}

.image-column {
  width: 100px;
}

.products-table input[type='checkbox'] {
  appearance: none;
  width: 18px;
  height: 18px;
  vertical-align: middle;
  background: #fff;
  border: 1px solid #c4c4c4;
  border-radius: 5px;
  cursor: pointer;
}

.products-table input[type='checkbox']:checked {
  background: #111;
  border-color: #111;
  box-shadow: inset 0 0 0 4px #fff;
}

.product-image {
  display: grid;
  width: 48px;
  height: 52px;
  overflow: hidden;
  object-fit: cover;
  color: #795f4c;
  font-size: 28px;
  border: 1px solid #e1e1e1;
  border-radius: 5px;
  place-items: center;
}

.image-cream { background: #f4eadb; }
.image-pink { background: #f5e3e7; }
.image-green { background: #e6eee2; }
.image-red { background: #eadbd8; }
.image-beige { background: #eee4d4; }
.image-blue { background: #e4eaf0; }

.product-name-cell {
  min-width: 250px;
}

.product-name-cell strong {
  display: block;
  width: 100%;
  max-width: 1000px;
  overflow: hidden;
  color: #303030;
  font-weight: 500;
  text-overflow: ellipsis;
}

.removed-status {
  display: block;
  margin-top: 5px;
  color: #999;
  font-size: 12px;
}

.price-cell {
  min-width: 120px;
}

.stock-cell {
  min-width: 150px;
  color: #000 !important;
}

.tag-list {
  display: flex;
  align-items: center;
  gap: 5px;
}

.product-tag {
  display: inline-block;
  max-width: 120px;
  overflow: hidden;
  padding: 3px 8px;
  color: #2385a9;
  font-size: 12px;
  text-overflow: ellipsis;
  background: #e9f6fb;
  border: 1px solid #a9d9e9;
  border-radius: 4px;
}

.product-tag-overflow {
  color: #2385a9;
  font-size: 16px;
  line-height: 1;
}

.operation-list {
  display: flex;
  align-items: center;
  gap: 12px;
}

.operation-list button {
  padding: 0;
  color: #d98545;
  font-size: 13px;
  background: transparent;
  border: 0;
  cursor: pointer;
}

.operation-list button:hover {
  color: #b85c20;
  text-decoration: underline;
}

.empty-cell {
  height: 120px !important;
  color: #888 !important;
  text-align: center;
}

.error-cell {
  color: #b42318 !important;
}

.retry-button {
  margin-left: 8px;
  color: inherit;
  background: transparent;
  border: 0;
  text-decoration: underline;
  cursor: pointer;
}

.pagination {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  min-height: 58px;
  padding: 0 16px;
  color: #666;
  font-size: 13px;
  border-top: 1px solid #ececec;
}

.pagination > span {
  grid-column: 1;
  justify-self: start;
}

.page-controls {
  grid-column: 2;
  display: flex;
  align-items: center;
  gap: 10px;
}

.page-controls button {
  display: inline-flex;
  min-width: 32px;
  height: 32px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #444;
  font-size: 20px;
  line-height: 1;
  background: #fff;
  border: 1px solid #dedede;
  border-radius: 6px;
}

.page-controls button svg {
  display: block;
  width: 10px;
  height: 10px;
  flex-shrink: 0;
}

.page-controls button:disabled {
  color: #aaa;
  cursor: not-allowed;
}

.page-size {
  grid-column: 3;
  display: flex;
  align-items: center;
  justify-self: end;
  gap: 8px;
}

.page-size-select {
  position: relative;
}

.page-size-trigger {
  display: inline-flex;
  min-width: 74px;
  height: 32px;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 0 8px 0 10px;
  color: #222;
  font: inherit;
  background: #fff;
  border: 1px solid #dedede;
  border-radius: 6px;
  cursor: pointer;
}

.page-size-chevron {
  width: 7px;
  height: 7px;
  margin-top: -4px;
  border-right: 1.5px solid #555;
  border-bottom: 1.5px solid #555;
  transform: rotate(45deg);
  transition: transform 120ms ease;
}

.page-size-chevron.is-open {
  margin-top: 4px;
  transform: rotate(225deg);
}

.page-size-menu {
  position: absolute;
  z-index: 30;
  right: 0;
  bottom: calc(100% + 6px);
  display: grid;
  width: 100%;
  gap: 2px;
  padding: 5px;
  background: #fff;
  border: 1px solid #e2e2e2;
  border-radius: 10px;
  box-shadow: 0 6px 18px rgb(0 0 0 / 12%);
}

.page-size-option {
  min-height: 32px;
  padding: 0 9px;
  color: #333;
  font: inherit;
  text-align: left;
  background: transparent;
  border: 0;
  border-radius: 7px;
  cursor: pointer;
}

.page-size-option:hover,
.page-size-option.is-selected {
  background: #f2f2f2;
}

.page-size-option.is-selected {
  font-weight: 600;
}
</style>
