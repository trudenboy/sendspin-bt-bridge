import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { setActivePinia, createPinia } from 'pinia'
import DeviceTimingPanel from '@/components/devices/DeviceTimingPanel.vue'
import en from '@/i18n/locales/en.json'
import { setLatency } from '@/api/devices'
import { makeDevice } from '../../fixtures/device'

vi.mock('@/api/devices', () => ({ setLatency: vi.fn().mockResolvedValue({ field: 'static_delay_ms', value: 0 }) }))
vi.mock('@/api/calibration', () => ({
  getLatencyHistory: vi.fn().mockResolvedValue({ samples: [] }),
}))
let mockBridgeUrl: string | null = 'http://ma:8095'
let mockAddonSlug: string | null = null
vi.mock('@/stores/bridge', () => ({
  useBridgeStore: () => ({
    devices: [],
    bridge: mockBridgeUrl || mockAddonSlug ? { ma_web_url: mockBridgeUrl, ma_addon_slug: mockAddonSlug } : null,
  }),
}))

function mountPanel(overrides: Parameters<typeof makeDevice>[0] = {}) {
  return mount(DeviceTimingPanel, {
    props: { device: makeDevice({ audio: { static_delay_ms: 120, has_sink: true }, ...overrides }) },
    global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
  })
}

describe('DeviceTimingPanel', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mockBridgeUrl = 'http://ma:8095'
    mockAddonSlug = null
  })

  it('applies a new speaker delay at once', async () => {
    const w = mountPanel()
    const input = w.findAll('input[type="number"]').find((i) => (i.element as HTMLInputElement).value === '120')!
    await input.setValue('180')
    await input.trigger('change')
    await flushPromises()
    expect(setLatency).toHaveBeenCalledWith(expect.any(String), 180, expect.objectContaining({ field: 'static_delay_ms', source: 'manual' }))
  })

  it('applies the bridge suggestion with its revision', async () => {
    const w = mountPanel({
      timing: {
        latency_suggestion: {
          suggested_static_delay_ms: 150,
          source: 'bluez_delay_report',
          confidence: 'high',
          explanation: 'The speaker reports 150 ms.',
          revision: 'r1',
          double_count_risk: false,
        },
      },
    })
    expect(w.text()).toContain('Suggested latency compensation: 150 ms')
    await w.findAll('button').find((b) => b.text() === 'Apply')!.trigger('click')
    await flushPromises()
    expect(setLatency).toHaveBeenCalledWith(expect.any(String), 150, expect.objectContaining({ source: 'recommendation', revision: 'r1' }))
  })

  it('has one calibration path: no per-speaker click track or microphone comparison', () => {
    const w = mountPanel()
    expect(w.text()).not.toContain('Click track')
    expect(w.text()).not.toContain('microphone')
    expect(w.findAll('button').some((b) => b.text() === 'Start')).toBe(false)
  })

  it('links to Music Assistant Sendspin Sync for group calibration when MA URL is known', async () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    const w = mountPanel()
    expect(w.text()).toContain('Group sync calibration')
    const btn = w.find('[data-testid="ma-sync-link"]')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    expect(open).toHaveBeenCalledWith('http://ma:8095/#/settings/sendspin/sync', '_blank', 'noopener,noreferrer')
    open.mockRestore()
  })

  it('hides the external button when the Music Assistant URL is absent', () => {
    mockBridgeUrl = null
    const w = mountPanel()
    expect(w.text()).toContain('Group sync calibration')
    expect(w.find('[data-testid="ma-sync-link"]').exists()).toBe(false)
  })
  it('lists the playout measurements including warm hold and measurement mode, with fallback reason when set', () => {
    const playout = { mode: 'measure', state: 'playing', warm: true, warm_s: 90, warmup_s: 60, warm_hold_active: true, measurement_mode: true, error_ms: 0.4, error_p95_ms: 1.1, error_slope_ms_per_s: 0.02, corrections_per_s: 0.5, jumps: 1, underruns: 0, pa_latency_ms: 800, host_latency_ms: 12, sink_rate_ppm: 3, clock_slew_ppm: -2 }
    const w = mountPanel({ timing: { playout } })
    expect(w.text()).toContain('Playout')
    expect(w.text()).toContain('0.4 ms')
    expect(w.text()).toContain('p95')
    expect(w.text()).toContain('Warm hold')
    expect(w.text()).toContain('Measurement mode')
    expect(w.find('[data-testid="timing-latency"]').text()).toContain('800 ms')
    expect(w.find('[data-testid="playout-fallback"]').exists()).toBe(false)
    const f = mountPanel({ timing: { playout: { ...playout, state: 'fallback', fallback_reason: 'no_sink' } } })
    expect(f.find('[data-testid="playout-fallback"]').text()).toContain('no_sink')
  })

  it('hides the playout block when there is no playout timing', () => {
    expect(mountPanel({ timing: { playout: null } }).find('[data-testid="playout-block"]').exists()).toBe(false)
  })

  it('shows PulseAudio latency and clock slew as plain rows, without an empty playout block, in off mode', () => {
    const w = mountPanel({ timing: { playout: { mode: 'off' }, pa_latency_ms: 812, clock_slew_ppm: -1.5 } })
    expect(w.find('[data-testid="playout-block"]').exists()).toBe(false)
    const rows = w.find('[data-testid="timing-latency"]')
    expect(rows.text()).toContain('812 ms')
    expect(rows.text()).toContain('-1.5 ppm')
    expect(w.text()).not.toContain('—')
  })

  it('shows the plain latency rows also when there is no playout status at all', () => {
    const w = mountPanel({ timing: { playout: null, pa_latency_ms: 790 } })
    expect(w.find('[data-testid="timing-latency"]').text()).toContain('790 ms')
    expect(w.find('[data-testid="timing-latency"]').text()).not.toContain('Clock slew')
  })

  it('shows active calibration banner, locks delay edits, and warns when speaker is silent', () => {
    const w = mountPanel({
      audio: { static_delay_ms: 120, has_sink: true, muted: true, volume: 0 },
      timing: { playout: { mode: 'measure', measurement_mode: true } },
    })
    expect(w.find('[data-calibration-active]').exists()).toBe(true)
    expect(w.find('[data-calibration-silent-hint]').exists()).toBe(true)
    const lockable = w.get('[aria-disabled="true"]')
    expect(lockable.find('input[type="number"]').exists()).toBe(true)
  })

  it('opens Music Assistant Sendspin Sync via current HA origin + add-on slug when rendered inside HA Ingress', async () => {
    mockBridgeUrl = 'http://192.168.10.10:8095'
    mockAddonSlug = 'd5369777_music_assistant_dev'
    const prevPath = window.location.pathname
    window.history.replaceState({}, '', '/api/hassio_ingress/test-token/')
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    try {
      const w = mountPanel()
      const btn = w.get('[data-testid="ma-sync-link"]')
      await btn.trigger('click')
      expect(open).toHaveBeenCalledWith(
        `${window.location.origin}/d5369777_music_assistant_dev/settings/sendspin/sync`,
        '_blank',
        'noopener,noreferrer',
      )
    } finally {
      open.mockRestore()
      window.history.replaceState({}, '', prevPath)
    }
  })
})
