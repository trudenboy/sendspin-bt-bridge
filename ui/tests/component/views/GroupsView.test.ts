import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import GroupsView from '@/views/GroupsView.vue'
import { useBridgeStore } from '@/stores/bridge'
import { useMaStore } from '@/stores/ma'
import en from '@/i18n/locales/en.json'

vi.mock('@/api/ma', () => ({
  getGroups: vi.fn().mockResolvedValue([]),
  getNowPlaying: vi.fn().mockResolvedValue({ connected: false }),
  refreshGroups: vi.fn().mockResolvedValue({ id: 'j', status: 'succeeded' }),
  queueCommand: vi.fn(),
}))

describe('GroupsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('shows a refresh button in the header when MA is connected', async () => {
    const bridge = useBridgeStore()
    bridge.snapshot = { bridge: { ma_connected: true }, devices: [], groups: [] } as never
    const ma = useMaStore()
    const refreshSpy = vi.spyOn(ma, 'refresh').mockResolvedValue()

    const w = mount(GroupsView, {
      global: {
        plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })],
        stubs: { MaGroupList: true, MaLoginFlow: true },
      },
    })
    await flushPromises()

    const btn = w.get('[data-groups-refresh]')
    await btn.trigger('click')
    expect(refreshSpy).toHaveBeenCalledOnce()
  })
})
