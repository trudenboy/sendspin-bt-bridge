import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import AreaMapSection from '@/components/settings/AreaMapSection.vue'
import { useConfigStore } from '@/stores/config'
import { useBridgeStore } from '@/stores/bridge'
import en from '@/i18n/locales/en.json'

const api = vi.hoisted(() => ({ fetchHaAreas: vi.fn() }))
vi.mock('@/api/haIntegration', () => api)

function mountAreaMap() {
  const cfg = useConfigStore()
  cfg.config = {
    HA_AREA_NAME_ASSIST_ENABLED: true,
    HA_ADAPTER_AREA_MAP: {},
  } as never
  const bridge = useBridgeStore()
  bridge.adapters = [{ id: 'hci0', mac: 'AA:BB:CC:DD:EE:01', name: 'Dongle', powered: true }] as never
  return mount(AreaMapSection, {
    global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
  })
}

describe('AreaMapSection', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('fetches HA areas with a transient token and lets the user pick an area for an adapter', async () => {
    api.fetchHaAreas.mockResolvedValue({
      areas: [{ area_id: 'kitchen', name: 'Kitchen' }],
      adapter_matches: [{ adapter_mac: 'AA:BB:CC:DD:EE:01', area_id: 'kitchen', area_name: 'Kitchen' }],
    })

    const w = mountAreaMap()
    await w.get('[data-ha-token-input]').setValue('secret-ha-token')
    await w.get('[data-fetch-areas]').trigger('click')
    await flushPromises()

    expect(api.fetchHaAreas).toHaveBeenCalledWith({
      ha_token: 'secret-ha-token',
      adapters: [{ id: 'hci0', mac: 'AA:BB:CC:DD:EE:01', name: 'Dongle' }],
      include_devices: true,
    })
    expect(w.get('[data-areas-loaded]').text()).toContain('1')

    await w.get('[data-area-picker]').setValue('kitchen')
    expect(useConfigStore().config?.HA_ADAPTER_AREA_MAP).toEqual({
      'AA:BB:CC:DD:EE:01': { area_id: 'kitchen', area_name: 'Kitchen' },
    })
  })

  it('applies returned adapter suggestions in one click and reports errors', async () => {
    api.fetchHaAreas.mockRejectedValueOnce(new Error('bad token')).mockResolvedValueOnce({
      areas: [{ area_id: 'living_room', name: 'Living Room' }],
      adapter_matches: [{ adapter_mac: 'AA:BB:CC:DD:EE:01', area_id: 'living_room', area_name: 'Living Room' }],
    })

    const w = mountAreaMap()
    await w.get('[data-ha-token-input]').setValue('tok')
    await w.get('[data-fetch-areas]').trigger('click')
    await flushPromises()
    expect(w.get('[data-areas-error]').exists()).toBe(true)

    await w.get('[data-fetch-areas]').trigger('click')
    await flushPromises()
    await w.get('[data-apply-suggestions]').trigger('click')
    expect(useConfigStore().config?.HA_ADAPTER_AREA_MAP).toEqual({
      'AA:BB:CC:DD:EE:01': { area_id: 'living_room', area_name: 'Living Room' },
    })
  })
})
