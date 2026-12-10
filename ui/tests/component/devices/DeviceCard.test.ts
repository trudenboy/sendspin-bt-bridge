import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { setActivePinia, createPinia } from 'pinia'
import DeviceCard from '@/components/devices/DeviceCard.vue'
import en from '@/i18n/locales/en.json'
import type { Device } from '@/api/types'
import { makeDevice } from '../../fixtures/device'

const store = {
  setVolume: vi.fn(),
  setMute: vi.fn(),
  reconnect: vi.fn(),
  standby: vi.fn(),
  wake: vi.fn(),
  remove: vi.fn(),
  release: vi.fn(),
  setEnabled: vi.fn(),
}

vi.mock('@/stores/devices', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/stores/devices')>()),
  useDeviceStore: () => store,
}))
const notes = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn(), undo: vi.fn() }))
vi.mock('@/stores/notifications', () => ({ useNotificationStore: () => notes }))
vi.mock('@/api/playback', () => ({ transport: vi.fn().mockResolvedValue(undefined) }))
vi.mock('@/api/devices', () => ({
  claimAudio: vi.fn().mockResolvedValue(undefined),
  closePairingWindow: vi.fn().mockResolvedValue(undefined),
}))

const streaming = () =>
  makeDevice({ playback: { playing: true, track: { title: 'Song', artist: 'Band' } }, audio: { streaming: true } })

function mountCard(device: Device = makeDevice()) {
  return mount(DeviceCard, {
    props: { device },
    global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
  })
}
function buttonLabelled(w: ReturnType<typeof mountCard>, label: string) {
  return w.findAll('button').find((b) => b.attributes('aria-label') === label)
}
async function openMenu(w: ReturnType<typeof mountCard>) {
  await buttonLabelled(w, 'More actions for Test Speaker')!.trigger('click')
  return w.findAll('button[role="menuitem"]')
}

describe('DeviceCard', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('shows the name and room, with only a short technical id', () => {
    const w = mountCard(makeDevice({ name: 'Kitchen Boom @ HP-ProDesk', room: { name: 'Kitchen' } }))
    expect(w.text()).toContain('Kitchen Boom')
    expect(w.text()).not.toContain('@ HP-ProDesk')
    expect(w.text()).toContain('Kitchen')
    expect(w.text()).toContain('#EEFF')
    expect(w.text()).not.toContain('AA:BB:CC:DD:EE:FF')
  })

  it('says its state in plain words', () => {
    expect(mountCard().text()).toContain('Connected')
    expect(mountCard(streaming()).text()).toContain('Playing')
    expect(mountCard(makeDevice({ health: { state: 'degraded' } })).text()).toContain('Problem')
    expect(mountCard(makeDevice({ bluetooth: { standby: true } })).text()).toContain('Standby')
  })

  it('exposes full player controls in comfortable mode and streamlines in compact mode', () => {
    const dev = makeDevice({
      playback: {
        playing: true,
        supported_commands: ['play', 'pause', 'previous', 'next', 'stop', 'shuffle', 'unshuffle', 'repeat_off', 'repeat_all', 'repeat_one', 'seek', 'seek_relative'],
        track: { title: 'Song', artist: 'Band', album: 'Album LP', duration_ms: 180_000, progress_ms: 30_000 },
      },
      audio: { streaming: true },
    })
    const comfortable = mountCard(dev)
    expect(comfortable.find('input[type="range"]').exists()).toBe(true)
    expect(buttonLabelled(comfortable, 'Next track')).toBeDefined()
    expect(buttonLabelled(comfortable, 'Previous track')).toBeDefined()
    expect(comfortable.text()).toContain('Album LP')

    const compact = mount(DeviceCard, {
      props: { device: dev, density: 'compact' },
      global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
    })
    expect(compact.find('input[type="range"]').exists()).toBe(false)
    expect(buttonLabelled(compact, 'Next track')).toBeUndefined()
    expect(buttonLabelled(compact, 'Previous track')).toBeUndefined()
    expect(buttonLabelled(compact, 'Pause')).toBeDefined()
    expect(compact.text()).not.toContain('Album LP')
  })

  it('shows Sendspin v13 color accent bar, highlights the whole player area, pairing PIN notice, and Bluetooth battery badge', async () => {
    const { closePairingWindow } = await import('@/api/devices')
    const dev = makeDevice({
      bluetooth: { battery_level: 85, microphone_available: true },
      sendspin: { pairing_window_open: true, pairing_pin: '4829' },
      playback: { color: { accent: '#336699' } },
    })
    const w = mountCard(dev)
    expect(w.find('[data-accent-bar]').exists()).toBe(true)
    const area = w.get('[data-player-area]')
    expect(area.attributes('data-accent-color')).toBe('#336699')
    expect(area.attributes('style')).toContain('--sb-player-accent: #336699')
    expect(w.find('[data-pairing-pin]').text()).toContain('4829')
    expect(w.find('[data-pin-trust-hint]').exists()).toBe(true)
    await w.get('[data-pin-close]').trigger('click')
    expect(closePairingWindow).toHaveBeenCalledWith('dev-1')
    expect(w.find('[data-battery-badge]').text()).toContain('85%')
    // Each status/feature badge renders once (never duplicated between shell and player panel)
    expect(w.findAll('[data-status-state="bluetooth"]')).toHaveLength(1)
    expect(w.findAll('[data-status-state="audio_link"]')).toHaveLength(1)
    expect(w.findAll('[data-chip="microphone"]')).toHaveLength(1)

    const aborted = mountCard(
      makeDevice({
        sendspin: { pairing_window_open: false, pairing_pin: null, pairing_abort_reason: 'cancelled' },
      }),
    )
    expect(aborted.get('[data-pin-abort]').text()).toContain('cancelled')

    const compact = mount(DeviceCard, {
      props: { device: dev, density: 'compact' },
      global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
    })
    expect(compact.get('[data-player-area]').attributes('data-accent-color')).toBe('#336699')
  })

  it('offers play/pause while streaming and sends it by device id', async () => {
    const { transport } = await import('@/api/playback')
    const w = mountCard(streaming())
    await buttonLabelled(w, 'Pause')!.trigger('click')
    expect(transport).toHaveBeenCalledWith('dev-1', 'pause')
    expect(mountCard().find('button[aria-label="Play"]').exists()).toBe(true)
  })

  it('dims a disabled speaker', () => {
    expect(mountCard(makeDevice({ enabled: false })).classes()).toContain('opacity-60')
    expect(mountCard().classes()).not.toContain('opacity-60')
  })

  it.each([
    [true, 'Disable', false],
    [false, 'Enable', true],
  ])('toggles enabled (%s → %s)', async (enabled, item, next) => {
    const items = await openMenu(mountCard(makeDevice({ enabled })))
    await items.find((b) => b.text().includes(item))!.trigger('click')
    expect(store.setEnabled).toHaveBeenCalledWith('dev-1', next)
    expect(notes.undo).toHaveBeenCalledTimes(1)
  })

  it('releases and reclaims through the device store', async () => {
    let items = await openMenu(mountCard())
    await items.find((b) => b.text() === 'Release speaker')!.trigger('click')
    expect(store.release).toHaveBeenCalledWith('dev-1', true)
    items = await openMenu(mountCard(makeDevice({ bluetooth: { management_enabled: false } })))
    await items.find((b) => b.text() === 'Reclaim speaker')!.trigger('click')
    expect(store.release).toHaveBeenCalledWith('dev-1', false)
  })

  it('asks before removing the speaker', async () => {
    const { confirmState, settleConfirm } = await import('@/composables/useConfirm')
    let items = await openMenu(mountCard())
    await items.find((b) => b.text().includes('Remove speaker'))!.trigger('click')
    expect(confirmState.open).toBe(true)
    settleConfirm(false)
    await new Promise((r) => setTimeout(r, 0))
    expect(store.remove).not.toHaveBeenCalled()
    items = await openMenu(mountCard())
    await items.find((b) => b.text().includes('Remove speaker'))!.trigger('click')
    settleConfirm(true)
    await new Promise((r) => setTimeout(r, 0))
    expect(store.remove).toHaveBeenCalledWith('dev-1')
  })

  it('opens the details from the title and in selection mode toggles instead', async () => {
    const open = mountCard()
    await open.findAll('button').find((b) => b.text() === 'Test Speaker')!.trigger('click')
    expect(open.emitted('openDetail')?.[0]).toEqual(['dev-1'])

    const select = mount(DeviceCard, {
      props: { device: makeDevice(), selectable: true },
      global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
    })
    await select.get('input[type="checkbox"]').setValue(true)
    expect(select.emitted('toggleSelect')?.[0]).toEqual(['dev-1'])
    await select.findAll('button').find((b) => b.text() === 'Test Speaker')!.trigger('click')
    expect(select.emitted('openDetail')?.[0]).toEqual(['dev-1'])
  })

  it('shows what is playing with a play control', () => {
    const text = mountCard(streaming()).text()
    expect(text).toContain('Song')
    expect(text).toContain('Band')
    expect(mountCard(streaming()).find('button[aria-label="Pause"]').exists()).toBe(true)
  })
})
