import { computed, ref } from 'vue'

const STORAGE_KEY = 'sendspin-ui:guidance-prefs'
export const FIRST_RUN_DISMISS_KEY = 'sendspin-ui:first-run-dismissed'

interface StoredGuidancePrefs {
  showOnboarding: boolean
  showRecovery: boolean
  dismissedKeys: string[]
}

const DEFAULT_PREFS: StoredGuidancePrefs = {
  showOnboarding: true,
  showRecovery: true,
  dismissedKeys: [],
}

const showOnboarding = ref(true)
const showRecovery = ref(true)
const dismissedKeys = ref<string[]>([])
const firstRunResetCount = ref(0)

function readFromStorage(): StoredGuidancePrefs {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...DEFAULT_PREFS, dismissedKeys: [] }
    const parsed = JSON.parse(raw) as Partial<StoredGuidancePrefs>
    return {
      showOnboarding: parsed.showOnboarding !== false,
      showRecovery: parsed.showRecovery !== false,
      dismissedKeys: Array.isArray(parsed.dismissedKeys)
        ? parsed.dismissedKeys.filter((k): k is string => typeof k === 'string')
        : [],
    }
  } catch {
    return { ...DEFAULT_PREFS, dismissedKeys: [] }
  }
}

function syncFromStorageIfCleared() {
  try {
    if (localStorage.getItem(STORAGE_KEY) === null) {
      showOnboarding.value = true
      showRecovery.value = true
      dismissedKeys.value = []
    }
  } catch {
    /* ignore */
  }
}

function writeToStorage() {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        showOnboarding: showOnboarding.value,
        showRecovery: showRecovery.value,
        dismissedKeys: dismissedKeys.value,
      } satisfies StoredGuidancePrefs),
    )
  } catch {
    /* private mode */
  }
}

const initial = readFromStorage()
showOnboarding.value = initial.showOnboarding
showRecovery.value = initial.showRecovery
dismissedKeys.value = initial.dismissedKeys

export function useGuidancePrefs() {
  syncFromStorageIfCleared()

  function setShowOnboarding(value: boolean) {
    showOnboarding.value = value
    writeToStorage()
  }

  function setShowRecovery(value: boolean) {
    showRecovery.value = value
    writeToStorage()
  }

  function dismissIssue(key: string) {
    if (!key || dismissedKeys.value.includes(key)) return
    dismissedKeys.value = [...dismissedKeys.value, key]
    writeToStorage()
  }

  function isDismissed(key: string): boolean {
    return dismissedKeys.value.includes(key)
  }

  function resetDismissed() {
    dismissedKeys.value = []
    try {
      localStorage.removeItem(FIRST_RUN_DISMISS_KEY)
    } catch {
      /* ignore */
    }
    firstRunResetCount.value += 1
    writeToStorage()
  }

  const dismissedCount = computed(() => {
    let extra = 0
    try {
      if (localStorage.getItem(FIRST_RUN_DISMISS_KEY) === '1') extra = 1
    } catch {
      /* ignore */
    }
    return dismissedKeys.value.length + extra
  })

  return {
    showOnboarding,
    showRecovery,
    dismissedKeys,
    dismissedCount,
    firstRunResetCount,
    setShowOnboarding,
    setShowRecovery,
    dismissIssue,
    isDismissed,
    resetDismissed,
  }
}
