import { ref, computed, watch } from 'vue'

const STORAGE_KEY = 'theme'

const getInitialTheme = () => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'light' || saved === 'dark') return saved
  } catch (e) {
    // localStorage unavailable; fall through to system preference
  }
  try {
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark'
    }
  } catch (e) {
    // ignore
  }
  return 'light'
}

const applyTheme = (value) => {
  document.documentElement.setAttribute('data-theme', value)
}

// Shared theme state (singleton pattern)
const theme = ref(getInitialTheme())
applyTheme(theme.value)

watch(theme, (value) => {
  applyTheme(value)
  try {
    localStorage.setItem(STORAGE_KEY, value)
  } catch (e) {
    // ignore persistence failures
  }
})

export function useTheme() {
  const isDark = computed(() => theme.value === 'dark')

  const toggleTheme = () => {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
  }

  return { theme, isDark, toggleTheme }
}
