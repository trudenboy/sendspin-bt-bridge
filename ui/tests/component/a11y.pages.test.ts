import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import en from '@/i18n/locales/en.json'
import ru from '@/i18n/locales/ru.json'
import ConfigView from '@/views/ConfigView.vue'
import DiagnosticsView from '@/views/DiagnosticsView.vue'
import HardwareView from '@/views/HardwareView.vue'
import { getConfig } from '@/api/config'
import { getHardware } from '@/api/hardware'
import { setTechnicalDetails } from '@/composables/useTechnicalDetails'
import { seriousViolations } from '../helpers/axe'
import { snapshot, capabilities, sourceFeed, btDevice } from './hardware/support'

// Regression guard (UX stage 8): no serious or critical axe violation on the
// Settings and Diagnostics pages, in both languages, with technical details on
// and off.

const BASE = {
  BRIDGE_NAME: 'Kitchen bridge',
  TZ: 'UTC',
  WEB_PORT: 8080,
  LOG_LEVEL: 'INFO',
  SENDSPIN_SERVER: 'auto',
  SENDSPIN_PORT: 9000,
  BASE_LISTEN_PORT: 8928,
  PULSE_LATENCY_MSEC: 600,
  BRUTE_FORCE_PROTECTION: true,
  TRUSTED_PROXIES: [],
  HA_INTEGRATION: { enabled: false, mode: 'off', mqtt: { broker: 'auto', port: 1883 }, rest: {} },
  BLUETOOTH_ADAPTERS: [],
  players: [],
  _password_set: true,
}

vi.mock('@/api/config', () => ({
  getConfig: vi.fn(),
  saveConfig: vi.fn(),
  validateConfig: vi.fn(),
  downloadConfig: vi.fn(),
  uploadConfig: vi.fn(),
  testSendspin: vi.fn(),
}))
vi.mock('@/components/settings/LatencyAssistantSection.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/api/auth', () => ({
  listTokens: vi.fn().mockResolvedValue({ tokens: [] }),
  issueToken: vi.fn(),
  revokeToken: vi.fn(),
  setPassword: vi.fn(),
}))
vi.mock('@/api/haIntegration', () => ({
  getMqttStatus: vi.fn().mockResolvedValue({ running: true, state: 'connected', broker: 'core-mosquitto' }),
  getMosquitto: vi.fn().mockResolvedValue({ available: false }),
  getCustomComponent: vi.fn().mockResolvedValue({ installed: false }),
  getMdns: vi.fn().mockResolvedValue({ advertised: false }),
  probeMqtt: vi.fn(),
  testMqtt: vi.fn(),
  fetchHaAreas: vi.fn(),
}))
vi.mock('@/api/updates', () => ({
  getUpdateInfo: vi.fn().mockResolvedValue({ update_available: false }),
  startUpdateCheck: vi.fn(),
  applyUpdate: vi.fn(),
}))
vi.mock('@/api/status', () => ({ getStatus: vi.fn(), restartBridge: vi.fn().mockResolvedValue({}) }))
vi.mock('@/api/hardware', () => ({ getHardware: vi.fn() }))
vi.mock('@/composables/useEventStream', () => ({
  DEFAULT_EVENT_TYPES: ['status', 'job'],
  useEventStream: () => ({ connect: vi.fn(), disconnect: vi.fn() }),
}))
const confirm = vi.hoisted(() => ({ confirmDialog: vi.fn() }))
vi.mock('@/composables/useConfirm', () => confirm)
import { restartBridge } from '@/api/status'
vi.mock('@/composables/useIngress', () => ({ useIngress: () => ({ basePath: '', apiBase: '' }) }))
vi.mock('vue-router', () => ({
  onBeforeRouteLeave: vi.fn(),
  useRoute: () => ({ hash: '', query: {} }),
  useRouter: () => ({ push: vi.fn() }),
}))

vi.mock('@/stores/diagnostics', () => ({
  useDiagnosticsStore: () => ({ fetchDiagnostics: vi.fn(), fetchRecovery: vi.fn(), loading: false, recovery: null }),
}))
vi.mock('@/components/BugReportDialog.vue', () => ({ default: { template: '<div />' } }))

let mounted: VueWrapper | null = null
afterEach(() => {
  mounted?.unmount()
  mounted = null
  document.body.innerHTML = ''
})
const plugin = (locale: 'en' | 'ru') => createI18n({ legacy: false, locale, messages: { en, ru } })

describe('accessibility: pages', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
  })

  for (const locale of ['en', 'ru'] as const) {
    for (const technical of [true, false]) {
      it(`Settings has no serious violations (${locale}, technical details ${technical ? 'on' : 'off'})`, async () => {
        setTechnicalDetails(technical)
        vi.mocked(getConfig).mockResolvedValue(structuredClone(BASE) as never)
        mounted = mount(ConfigView, {
          global: { plugins: [plugin(locale)], stubs: { MaLoginFlow: true, Teleport: true } },
          attachTo: document.body,
        })
        await flushPromises()
        expect(await seriousViolations()).toEqual([])
      })
    }

    it(`Diagnostics has no serious violations (${locale})`, async () => {
      mounted = mount(DiagnosticsView, {
        global: {
          plugins: [plugin(locale)],
          stubs: { HealthSummary: true, EventTimeline: true, RecoveryPanel: true, LogsViewer: true, SystemPanel: true, BugReportDialog: true },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(snapshot() as never)
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware with the source strip has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({
          source: sourceFeed({
            state: 'streaming',
            phone_mac: 'FC:58:FA:EB:08:6C',
            relays: ['eneby20'],
          }),
        }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware with a bond down has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({ bluetooth_devices: [btDevice({ connected: false })] }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(document.body.querySelector('[data-connect-device]')).not.toBeNull()
      expect(document.body.querySelector('[data-pair-device]')).not.toBeNull()
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware with a failed source has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({ source: sourceFeed({ state: 'error', error: 'port_in_use' }) }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware unavailable has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({
          controllers: [],
          bluetooth_devices: [],
          capabilities: capabilities({
            bluetooth: false,
            dbus: false,
            reasons: { bluetooth: 'bluetooth_unavailable', dbus: 'dbus_unavailable' },
          }),
          degraded: [{ section: 'controllers', code: 'dbus_unavailable', detail: 'D-Bus did not answer.' }],
        }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(mounted.get('[data-capability-banner]').exists()).toBe(true)
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware empty has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({ controllers: [], bluetooth_devices: [] }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(mounted.get('[data-state]').attributes('data-state')).toBe('empty')
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware audio unavailable has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({
          audio: { cards: [], sinks: [], sources: [] },
          capabilities: capabilities({ audio_server: 'none', default_sink: false }),
          degraded: [
            {
              section: 'audio',
              code: 'pulse_unavailable',
              detail: 'No PulseAudio-compatible server answered; cards, sinks and sources cannot be read.',
            },
          ],
        }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(mounted.get('[data-audio-unavailable]').exists()).toBe(true)
      expect(await seriousViolations()).toEqual([])
    })

    it(`Hardware degraded has no serious violations (${locale})`, async () => {
      vi.mocked(getHardware).mockResolvedValue(
        snapshot({
          capabilities: capabilities({ dbus: false, reasons: { dbus: 'dbus_unavailable' } }),
          degraded: [{ section: 'controllers', code: 'dbus_unavailable', detail: 'D-Bus did not answer.' }],
        }) as never,
      )
      mounted = mount(HardwareView, {
        global: {
          plugins: [plugin(locale)],
          components: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
        },
        attachTo: document.body,
      })
      await flushPromises()
      expect(mounted.get('[data-capability-banner]').exists()).toBe(true)
      expect(await seriousViolations()).toEqual([])
    })
  }
})
