
<template>
  <form class="products-toolbar" @submit.prevent="submitSearch">
    <!-- Product categories -->
    <div ref="tagFilter" class="select-filter">
      <button
        class="filter-control select-field"
        type="button"
        aria-haspopup="listbox"
        :aria-expanded="tagOpen"
        @click="tagOpen = !tagOpen"
      >
        <span :class="{ 'is-placeholder': !tag }">
          {{ selectedTagLabel || 'Product categories' }}
        </span>
        <AppIcon class="select-chevron" name="chevron-down" :size="18" />
      </button>

      <div v-if="tagOpen" class="select-menu" role="listbox" aria-label="Product categories">
        <button
          v-for="option in tagOptions"
          :key="option.value || 'all'"
          class="select-option"
          :class="{ 'is-selected': tag === option.value }"
          type="button"
          role="option"
          :aria-selected="tag === option.value"
          @click="selectTag(option.value)"
        >
          {{ option.label }}
        </button>
      </div>
    </div>

    <!-- Minimum price -->
    <label class="filter-control price-control">
      <span class="currency-symbol">$</span>
      <input
        v-model="minPrice"
        type="number"
        min="0"
        step="0.01"
        placeholder="Minimum"
        aria-label="Minimum price"
      />
    </label>

    <!-- Maximum price -->
    <label class="filter-control price-control">
      <span class="currency-symbol">$</span>
      <input
        v-model="maxPrice"
        type="number"
        min="0"
        step="0.01"
        placeholder="Maximum"
        aria-label="Maximum price"
      />
    </label>

    <!-- Product label: actually used for domain filtering -->
    <div class="filter-control domain-control">
      <input
        v-model="domain"
        type="search"
        placeholder="Product label"
        aria-label="Product label"
      />
    </div>

    <!-- Keyword search -->
    <div class="filter-control search-control">
      <AppIcon name="search" :size="18" />
      <input
        v-model="draftQuery"
        type="search"
        placeholder="Please enter product name, sku, slug, etc"
        aria-label="Product keyword search"
      />
      <button type="submit">Search</button>
    </div>
  </form>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'

interface TagOption {
  label: string
  value: string
}

const props = defineProps<{
  tagOptions: TagOption[]
}>()

const tag = defineModel<string>('tag', { required: true })
const minPrice = defineModel<string>('minPrice', { required: true })
const maxPrice = defineModel<string>('maxPrice', { required: true })
const domain = defineModel<string>('domain', { required: true })
const query = defineModel<string>('query', { required: true })

const draftQuery = ref(query.value)
const tagOpen = ref(false)
const tagFilter = ref<HTMLElement | null>(null)
const selectedTagLabel = computed(() => {
  if (!tag.value) {
    return ''
  }

  return props.tagOptions.find((option) => option.value === tag.value)?.label ?? ''
})

watch(query, (value) => {
  draftQuery.value = value
})

// 当用户清空搜索框时，自动清除实际搜索条件
watch(draftQuery, (value) => {
  if (!value.trim() && query.value) {
    query.value = ''
  }
})

function closeTagMenu(event: PointerEvent) {
  if (event.target instanceof Node && !tagFilter.value?.contains(event.target)) {
    tagOpen.value = false
  }
}

function handleTagMenuKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    tagOpen.value = false
  }
}

function selectTag(value: string) {
  tag.value = value
  tagOpen.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', closeTagMenu)
  document.addEventListener('keydown', handleTagMenuKeydown)
})

onUnmounted(() => {
  document.removeEventListener('pointerdown', closeTagMenu)
  document.removeEventListener('keydown', handleTagMenuKeydown)
})

function submitSearch() {
  query.value = draftQuery.value.trim()
}
</script>

<style scoped>
.products-toolbar {
  display: grid;
  grid-template-columns:
    minmax(145px, 1.05fr)
    minmax(105px, 0.55fr)
    minmax(105px, 0.55fr)
    minmax(150px, 1fr)
    minmax(300px, 2.5fr);
  align-items: center;
  gap: 10px;
  padding: 16px 0;
}

.filter-control {
  display: flex;
  align-items: center;
  width: 100%;
  min-width: 0;
  height: 38px;
  padding: 0 11px;
  color: #555;
  font-size: 14px;
  background: #fff;
  border: 1px solid #d8d8d8;
  border-radius: 5px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 3%);
}

.filter-control:focus-within {
  border-color: #888;
  box-shadow: 0 0 0 2px rgb(0 0 0 / 6%);
  outline: none;
}

.select-filter {
  position: relative;
  min-width: 0;
}

.select-field {
  justify-content: space-between;
  gap: 10px;
  border-radius: 5px;
  text-align: left;
  cursor: pointer;
}

.select-field > span {
  overflow: hidden;
  color: #000;
  font-size: inherit;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.select-field > span.is-placeholder {
  color: #555;
}

.select-chevron {
  flex: 0 0 auto;
  color: #777;
}

.select-menu {
  position: absolute;
  z-index: 20;
  top: calc(100% + 6px);
  right: 0;
  left: 0;
  display: grid;
  gap: 2px;
  padding: 5px;
  background: #fff;
  border: 1px solid #e2e2e2;
  border-radius: 8px;
  box-shadow: 0 6px 18px rgb(0 0 0 / 12%);
}

.select-option {
  min-height: 36px;
  padding: 0 10px;
  color: #333;
  font: inherit;
  text-align: left;
  background: transparent;
  border: 0;
  border-radius: 5px;
  cursor: pointer;
}

.select-option:hover,
.select-option.is-selected {
  background: #f2f2f2;
}

.select-option.is-selected {
  font-weight: 600;
}

.price-control {
  gap: 4px;
}

.currency-symbol {
  flex: 0 0 auto;
  color: #555;
}

.filter-control input {
  width: 100%;
  min-width: 0;
  height: 100%;
  padding: 0;
  color: #303030;
  font: inherit;
  background: transparent;
  border: 0;
  outline: 0;
}

.filter-control::placeholder,
.filter-control input::placeholder {
  color: #555;
  opacity: 1;
}

.price-control input {
  appearance: auto;
}

.domain-control {
  outline: none;
}

.search-control {
  gap: 9px;
  padding-right: 4px;
}

.search-control > svg {
  flex: 0 0 auto;
  color: #555;
}

.search-control input {
  flex: 1;
}

.search-control button {
  flex: 0 0 auto;
  height: 32px;
  padding: 0 16px;
  color: #fff;
  font-size: 14px;
  background: #000;
  border: 1px solid #000;
  border-radius: 4px;
  cursor: pointer;
}

.search-control button:hover {
  background: #252525;
}

@media (max-width: 1100px) {
  .products-toolbar {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .search-control {
    grid-column: 1 / -1;
  }
}

@media (max-width: 650px) {
  .products-toolbar {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .search-control {
    grid-column: 1 / -1;
  }
}
</style>
