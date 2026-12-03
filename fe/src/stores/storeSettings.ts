import { computed, ref, watch } from 'vue'

const STORE_NAME_STORAGE_KEY = 'shopify-admin-store-name'
const THEME_STORAGE_KEY = 'shopify-admin-theme'

export type ThemeName = 'classic' | 'sage' | 'indigo' | 'horizon' | 'momentum'

export const themeOptions: { label: string; value: ThemeName }[] = [
  { label: 'Classic', value: 'classic' },
  { label: 'Sage', value: 'sage' },
  { label: 'Indigo', value: 'indigo' },
  { label: 'Horizon', value: 'horizon' },
  { label: 'Momentum', value: 'momentum' },
]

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
const theme = ref<ThemeName>(readStoredTheme())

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

watch(theme, (value) => {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = value
  }

  if (typeof window === 'undefined') {
    return
  }

  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, value)
  } catch {
    // The selected theme remains active for the current session if storage is unavailable.
  }
}, { immediate: true })

const storeDomain = computed(() => {
  const normalizedName = storeName.value
    .trim()
    .replace(/\s+/g, '')
    .toLowerCase()
    .replace(/\.com$/i, '')

  return normalizedName ? `${normalizedName}.com` : ''
})

export function useStoreSettings() {
  return {
    storeName,
    storeDomain,
    theme,
    themeOptions,
    setTheme: (value: ThemeName) => {
      theme.value = value
    },
  }
}

function readStoredTheme(): ThemeName {
  if (typeof window === 'undefined') {
    return 'classic'
  }

  try {
    const storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY)
    return themeOptions.some((option) => option.value === storedTheme)
      ? storedTheme as ThemeName
      : 'classic'
  } catch {
    return 'classic'
  }
}
