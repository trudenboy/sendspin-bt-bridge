import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { setActivePinia, createPinia } from 'pinia'
import DeviceSettingsPanel from '@/components/devices/DeviceSettingsPanel.vue'
import en from '@/i18n/locales/en.json'
import { getConfig } from '@/api/config'
import { patchDeviceSettings } from '@/api/devices'
import { ApiError } from '@/api/client'
import { makeDevice } from '../../fixtures/device'

const stored = () => ({
  BRIDGE_NAME: 'Bridge',
  players: [
    { id: 'cfg-y', name: 'Kitchen', room_name: 'Downstairs', backend: { type: 'bluetooth_a2dp', mac: 'AA:BB:CC:DD:EE:FF', adapter: 'hci0' } },
    { id: 'cfg-other', name: 'Other', backend: { type: 'bluetooth_a2dp', mac: '11:22:33:44:55:66' } },
  ],
})

vi.mock('@/api/config', () => ({
  getConfig: vi.fn(),
}))
vi.mock('@/api/devices', () => ({
  setDeviceEnabled: vi.fn(),
  setDevicePlayoutSync: vi.fn(),
  patchDeviceSettings: vi.fn(),
}))
vi.mock('@/api/audio', () => ({ getAudioSinks: vi.fn().mockResolvedValue([]) }))

async function mountPanel() {
  vi.mocked(getConfig).mockClear()
  vi.mocked(getConfig).mockResolvedValue(structuredClone(stored()) as never)
  setActivePinia(createPinia())
  const w = mount(DeviceSettingsPanel, {
    props: { device: makeDevice({ id: 'runtime-x', config_id: 'cfg-y' }) },
    global: { plugins: [createI18n({ legacy: false, locale: 'en', messages: { en } })] },
  })
  await flushPromises()
  return w
}
/** The speaker's Name field (the first text field of the panel). */
const nameInput = (w: Awaited<ReturnType<typeof mountPanel>>) => w.findAll('input[type="text"]')[0]!
const roomNameInput = (w: Awaited<ReturnType<typeof mountPanel>>) => w.findAll('input[type="text"]')[1]!
const names = (w: Awaited<ReturnType<typeof mountPanel>>) => w.findAll('input[type="text"]').map((i) => (i.element as HTMLInputElement).value)

describe('DeviceSettingsPanel auto-save', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    vi.mocked(patchDeviceSettings).mockReset()
    vi.mocked(patchDeviceSettings).mockResolvedValue({ player: {}, reconfig: {} } as never)
  })
  afterEach(() => vi.useRealTimers())

  it('has no Save or Discard button', async () => {
    const w = await mountPanel()
    const labels = w.findAll('button').map((b) => b.text())
    expect(labels).not.toContain('Save')
    expect(labels).not.toContain('Discard')
  })

  it('patches only the changed field after a short pause, once for quick edits, and says Saved', async () => {
    const w = await mountPanel()
    expect(names(w)[0]).toBe('Kitchen')
    await nameInput(w).setValue('Kit')
    await nameInput(w).trigger('change')
    await nameInput(w).setValue('Kitchen 2')
    await nameInput(w).trigger('change')
    expect(patchDeviceSettings).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(800)
    await flushPromises()
    expect(patchDeviceSettings).toHaveBeenCalledExactlyOnceWith('runtime-x', { name: 'Kitchen 2' })
    expect(getConfig).toHaveBeenCalledTimes(1)
    expect(w.find('[data-save-state="saved"]').text()).toContain(en.settings.autosave.saved)
  })

  it('Undo puts the previous value back and patches it', async () => {
    const w = await mountPanel()
    await nameInput(w).setValue('Kitchen 2')
    await nameInput(w).trigger('change')
    await vi.advanceTimersByTimeAsync(800)
    await flushPromises()
    await w.get('[data-save-undo]').trigger('click')
    await vi.advanceTimersByTimeAsync(800)
    await flushPromises()
    expect(vi.mocked(patchDeviceSettings).mock.calls.at(-1)).toEqual(['runtime-x', { name: 'Kitchen' }])
    expect(names(w)[0]).toBe('Kitchen')
  })

  it('rolls back and shows the server reason when saving fails', async () => {
    vi.mocked(patchDeviceSettings).mockRejectedValue(
      new ApiError({ status: 422, code: 'validation_error', detail: 'Name is already used' }),
    )
    const w = await mountPanel()
    await nameInput(w).setValue('Taken')
    await nameInput(w).trigger('change')
    await vi.advanceTimersByTimeAsync(800)
    await flushPromises()
    const err = w.get('[data-save-state="error"]')
    expect(err.text()).toContain('Name is already used')
    expect(names(w)[0]).toBe('Kitchen')
  })

  it('patches what is pending when the panel goes away (nothing lost on close)', async () => {
    const w = await mountPanel()
    await nameInput(w).setValue('Kitchen 3')
    await nameInput(w).trigger('change')
    w.unmount()
    await flushPromises()
    expect(patchDeviceSettings).toHaveBeenCalledExactlyOnceWith('runtime-x', { name: 'Kitchen 3' })
  })

  it('sends null when clearing an optional field and never submits sibling players or full config', async () => {
    const w = await mountPanel()
    await roomNameInput(w).setValue('')
    await roomNameInput(w).trigger('change')
    await vi.advanceTimersByTimeAsync(800)
    await flushPromises()
    expect(patchDeviceSettings).toHaveBeenCalledExactlyOnceWith('runtime-x', { room_name: null })
    expect(getConfig).toHaveBeenCalledTimes(1)
  })

  it('shows the auto-save hint when idle and saving while pending', async () => {
    const w = await mountPanel()
    expect(w.get('[data-autosave-hint]').text()).toBe(en.settings.autosave.hint)
    await nameInput(w).setValue('Kitchen 2')
    await nameInput(w).trigger('change')
    expect(w.get('[data-autosave-hint]').text()).toBe(en.settings.autosave.saving)
    await vi.advanceTimersByTimeAsync(800)
    await flushPromises()
    expect(w.get('[data-autosave-hint]').text()).toBe(en.settings.autosave.hint)
  })
})
