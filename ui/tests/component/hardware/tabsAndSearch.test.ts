import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { getHardware } from '@/api/hardware'
import en from '@/i18n/locales/en.json'
import { audio, audioSink, btDevice, controller, mountView, snapshot } from './support'

vi.mock('@/composables/useEventStream', () => ({
  DEFAULT_EVENT_TYPES: ['status', 'job'],
  useEventStream: () => ({ connect: vi.fn(), disconnect: vi.fn() }),
}))
vi.mock('@/api/hardware', () => ({
  getHardware: vi.fn(),
  getHardwareAudioCard: vi.fn(),
  getHardwareAudioSink: vi.fn(),
  getHardwareAudioSource: vi.fn(),
}))

let wrapper: ReturnType<typeof mountView> | null = null

describe('Hardware page: tabs and search', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
    document.body.innerHTML = ''
  })

  it('switches between Bluetooth and Audio tabs with counts', async () => {
    vi.mocked(getHardware).mockResolvedValue(snapshot() as never)
    wrapper = mountView()
    await flushPromises()

    const tabs = wrapper.findAll('[role="tab"]')
    expect(tabs.map((tab) => tab.text())).toEqual([
      expect.stringContaining(en.hardware.tabs.bluetooth),
      expect.stringContaining(en.hardware.tabs.audio),
    ])
    expect(tabs[0]!.attributes('aria-selected')).toBe('true')
    expect(tabs[1]!.attributes('aria-selected')).toBe('false')

    await tabs[1]!.trigger('click')
    expect(tabs[1]!.attributes('aria-selected')).toBe('true')
  })

  it('filters controllers, devices, and audio endpoints without triggering page empty state', async () => {
    vi.mocked(getHardware).mockResolvedValue(
      snapshot({
        controllers: [controller(), controller({ id: 'hci1', mac: 'AA:BB:CC:DD:EE:11', alias: 'Bedroom dongle' })],
        bluetooth_devices: [btDevice(), btDevice({ mac: '11:22:33:44:55:66', name: 'Kitchen Mini', alias: 'Kitchen Mini' })],
        audio: audio({
          sinks: [audioSink(), audioSink({ name: 'hdmi_out', description: 'HDMI Stereo' })],
        }),
      }) as never,
    )

    wrapper = mountView()
    await flushPromises()

    const search = wrapper.get('[data-hardware-search]')
    await search.setValue('Kitchen')
    expect(wrapper.findAll('[data-device-card]')).toHaveLength(1)
    expect(wrapper.text()).toContain('Kitchen Mini')
    expect(wrapper.get('[data-state]').attributes('data-state')).toBe('ready')

    await wrapper.findAll('[role="tab"]')[1]!.trigger('click')
    await search.setValue('HDMI')
    expect(wrapper.findAll('[data-audio-outputs] [data-endpoint-row]')).toHaveLength(1)
    expect(wrapper.text()).toContain('HDMI Stereo')

    await search.setValue('zzz-no-match')
    expect(wrapper.get('[data-hardware-no-matches]').exists()).toBe(true)
  })
})
