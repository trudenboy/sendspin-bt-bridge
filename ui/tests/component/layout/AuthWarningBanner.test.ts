import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import AuthWarningBanner from '@/components/layout/AuthWarningBanner.vue'
import { useAuthStore } from '@/stores/auth'
import { useBridgeStore } from '@/stores/bridge'
import en from '@/i18n/locales/en.json'

const push = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push }),
}))

const themeEmbedded = { value: false }
vi.mock('@/composables/useTheme', () => ({
  useTheme: () => ({ embedded: themeEmbedded }),
}))

function mountBanner() {
  return mount(AuthWarningBanner, {
    global: {
      plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })],
    },
  })
}

describe('AuthWarningBanner', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    themeEmbedded.value = false
    vi.clearAllMocks()
  })

  it('shows when auth is disabled outside demo/addon/embedded mode', () => {
    const auth = useAuthStore()
    auth.authEnabled = false
    auth.haAddon = false
    const bridge = useBridgeStore()
    bridge.snapshot = { bridge: { runtime_mode: 'production' } } as never

    const w = mountBanner()
    expect(w.find('[data-auth-warning]').exists()).toBe(true)
    expect(w.text()).toContain(en.authWarning.title)
  })

  it('hides when auth is enabled, in demo mode, in addon, or embedded', () => {
    const auth = useAuthStore()
    const bridge = useBridgeStore()
    bridge.snapshot = { bridge: { runtime_mode: 'production' } } as never

    auth.authEnabled = true
    expect(mountBanner().find('[data-auth-warning]').exists()).toBe(false)

    auth.authEnabled = false
    auth.haAddon = true
    expect(mountBanner().find('[data-auth-warning]').exists()).toBe(false)

    auth.haAddon = false
    themeEmbedded.value = true
    expect(mountBanner().find('[data-auth-warning]').exists()).toBe(false)

    themeEmbedded.value = false
    bridge.snapshot = { bridge: { runtime_mode: 'demo' } } as never
    expect(mountBanner().find('[data-auth-warning]').exists()).toBe(false)
  })

  it('navigates to security settings and supports session dismissal', async () => {
    const bridge = useBridgeStore()
    bridge.snapshot = { bridge: { runtime_mode: 'production' } } as never

    const w = mountBanner()
    await w.get('[data-auth-warning-action]').trigger('click')
    expect(push).toHaveBeenCalledWith({ path: '/config', hash: '#settings-security' })

    await w.get('[data-auth-warning-dismiss]').trigger('click')
    expect(w.find('[data-auth-warning]').exists()).toBe(false)
    expect(mountBanner().find('[data-auth-warning]').exists()).toBe(false)
  })
})
