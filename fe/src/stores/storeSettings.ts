import { computed, ref, watch } from 'vue'

const STORE_NAME_STORAGE_KEY = 'shopify-admin-store-name'

function readStoredStoreName() {
  if (typeof window === 'undefined') {
    return ''
  }

  try {
    return window.localStorage.getItem(STORE_NAME_STORAGE_KEY) ?? ''
  } catch {
    return ''
  }
}

const storeName = ref(readStoredStoreName())

watch(storeName, (value) => {
  if (typeof window === 'undefined') {
    return
  }

  try {
    if (value.trim()) {
      window.localStorage.setItem(STORE_NAME_STORAGE_KEY, value)
    } else {
      window.localStorage.removeItem(STORE_NAME_STORAGE_KEY)
    }
  } catch {
    // Store settings remain usable for the current session if storage is unavailable.
  }
})

const storeDomain = computed(() => {
  const normalizedName = storeName.value
    .trim()
    .replace(/\s+/g, '')
    .toLowerCase()
    .replace(/\.com$/i, '')

  return normalizedName ? `${normalizedName}.com` : ''
})

export function useStoreSettings() {
  return { storeName, storeDomain }
}
