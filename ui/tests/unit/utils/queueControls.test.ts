import { describe, it, expect, vi, beforeEach } from 'vitest'
import { queueControls, nextRepeat, sendQueueCommand } from '@/utils/queueControls'
import { transport } from '@/api/playback'
import { makeDevice } from '../../fixtures/device'

vi.mock('@/api/playback', () => ({ transport: vi.fn().mockResolvedValue(undefined) }))

const NATIVE = [
  'play',
  'pause',
  'stop',
  'next',
  'previous',
  'shuffle',
  'unshuffle',
  'repeat_off',
  'repeat_one',
  'repeat_all',
  'seek',
  'seek_relative',
  'switch',
  'volume',
]
const maQueue = (available: boolean) => ({
  actions: { queue_control: { supported: true, currently_available: available, blocked_reason: available ? null : 'No queue.' } },
})

describe('queueControls (Sendspin-only)', () => {
  it('offers nothing without native Sendspin commands even if MA queue_control is marked available', () => {
    const q = queueControls(
      makeDevice({
        playback: { supported_commands: ['play', 'pause'] },
        music_assistant: { now_playing: { duration: 180, shuffle: true, repeat: 'all' } },
        capabilities: maQueue(true),
      }),
    )
    expect(q.shuffle.available).toBe(false)
    expect(q.repeat.available).toBe(false)
    expect(q.seek.available).toBe(false)
    expect(q.any).toBe(false)
  })

  it('exposes native v13 capabilities from supported_commands and playback state', () => {
    const q = queueControls(
      makeDevice({
        playback: {
          supported_commands: NATIVE,
          track: { duration_ms: 200_000 },
          seek_max_ms: 90_000,
          shuffle: true,
          repeat_mode: 'one',
          group: { id: 'grp-1', name: 'Downstairs', volume: 55, muted: false },
        },
        music_assistant: { now_playing: { shuffle: false, repeat: 'all' } },
      }),
    )
    expect(q.shuffle).toEqual({ available: true, native: true, on: true })
    expect(q.repeat).toEqual({ available: true, native: true, mode: 'one' })
    expect(q.seek).toEqual({ available: true, native: true, maxMs: 90_000 })
    expect(q.seekRelative.available).toBe(true)
    expect(q.stop.available).toBe(true)
    expect(q.switchGroup.available).toBe(true)
    expect(q.groupVolume).toEqual({ available: true, supported: true, level: 55, muted: false })
  })

  it('allows seek when native seek_max_ms is set even if track duration_ms is 0', () => {
    const q = queueControls(
      makeDevice({ playback: { supported_commands: ['seek'], seek_max_ms: 60_000, track: { duration_ms: 0 } } }),
    )
    expect(q.seek).toEqual({ available: true, native: true, maxMs: 60_000 })
  })

  it('cannot seek without knowing duration_ms or seek_max_ms', () => {
    expect(queueControls(makeDevice({ playback: { supported_commands: NATIVE } })).seek.available).toBe(false)
  })

  it('offers nothing while Sendspin is disconnected', () => {
    const q = queueControls(makeDevice({ playback: { supported_commands: NATIVE, server_connected: false } }))
    expect(q.any).toBe(false)
    expect(q.stop.available).toBe(false)
    expect(q.seekRelative.available).toBe(false)
    expect(q.switchGroup.available).toBe(false)
  })
})

describe('nextRepeat', () => {
  it('cycles off, all, one', () => {
    expect([nextRepeat('off'), nextRepeat('all'), nextRepeat('one')]).toEqual(['all', 'one', 'off'])
  })
})

describe('sendQueueCommand (Sendspin-only)', () => {
  beforeEach(() => vi.clearAllMocks())

  const native = (extra = {}) =>
    makeDevice({ id: 'kitchen', playback: { supported_commands: NATIVE, track: { duration_ms: 200_000 }, ...extra } })

  it('toggles shuffle natively', async () => {
    await sendQueueCommand(native({ shuffle: true }), 'shuffle')
    expect(transport).toHaveBeenCalledWith('kitchen', 'unshuffle')
    await sendQueueCommand(native({ shuffle: false }), 'shuffle')
    expect(transport).toHaveBeenLastCalledWith('kitchen', 'shuffle')
  })

  it('cycles repeat natively', async () => {
    await sendQueueCommand(native({ repeat_mode: 'all' }), 'repeat')
    expect(transport).toHaveBeenCalledWith('kitchen', 'repeat_one')
  })

  it('seeks natively in ms and respects seek_max_ms upper bound', async () => {
    await sendQueueCommand(native({ seek_max_ms: 80_000 }), 'seek', 120_000)
    expect(transport).toHaveBeenCalledWith('kitchen', 'seek', 80_000)
  })

  it('dispatches stop, switch, and seek_relative natively', async () => {
    await sendQueueCommand(native(), 'stop')
    expect(transport).toHaveBeenCalledWith('kitchen', 'stop')
    await sendQueueCommand(native(), 'switch')
    expect(transport).toHaveBeenCalledWith('kitchen', 'switch')
    await sendQueueCommand(native(), 'seek_relative', -10_000)
    expect(transport).toHaveBeenCalledWith('kitchen', 'seek_relative', -10_000)
  })

  it('falls back from seek_relative to bounded absolute seek when seek_relative is not advertised', async () => {
    const dev = native({
      supported_commands: ['seek'],
      track: { duration_ms: 100_000, progress_ms: 25_000 },
    })
    await sendQueueCommand(dev, 'seek_relative', 10_000)
    expect(transport).toHaveBeenCalledWith('kitchen', 'seek', 35_000)
  })
})
