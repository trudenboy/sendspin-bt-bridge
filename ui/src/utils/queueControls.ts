import { transport } from '@/api/playback'
import type { Device } from '@/api/types'

export type RepeatMode = 'off' | 'all' | 'one'

export interface QueueControls {
  shuffle: { available: boolean; native: boolean; on: boolean }
  repeat: { available: boolean; native: boolean; mode: RepeatMode }
  seek: { available: boolean; native: boolean; maxMs: number | null }
  seekRelative: { available: boolean }
  stop: { available: boolean }
  switchGroup: { available: boolean }
  groupVolume: { available: boolean; supported: boolean; level: number | null; muted: boolean }
  /** True while Sendspin has native queue/transport controls available on the card/row. */
  any: boolean
}

const REPEAT_CYCLE: RepeatMode[] = ['off', 'all', 'one']

const asRepeat = (value: unknown): RepeatMode | null =>
  value === 'off' || value === 'all' || value === 'one' ? value : null

/** Off → all → one → off, cycling through native Sendspin repeat commands. */
export function nextRepeat(mode: RepeatMode): RepeatMode {
  return REPEAT_CYCLE[(REPEAT_CYCLE.indexOf(mode) + 1) % REPEAT_CYCLE.length]!
}

/**
 * Native Sendspin queue, seek, and controller capabilities for a player.
 * Strictly Sendspin-only: reads state from `device.playback` and dispatches
 * exclusively through `POST /api/v1/devices/{id}/transport`.
 */
export function queueControls(d: Device): QueueControls {
  const commands = d.playback.supported_commands ?? []
  const has = (...names: string[]) => names.every((n) => commands.includes(n))
  const linked = d.playback.server_connected

  const shuffleNative = linked && has('shuffle', 'unshuffle')
  const repeatNative = linked && has('repeat_off', 'repeat_all', 'repeat_one')
  const seekNative = linked && has('seek')
  const seekRelative = linked && has('seek_relative')
  const stopNative = linked && has('stop')
  const switchNative = linked && has('switch')

  const durationMs = d.playback.track.duration_ms ?? 0
  const rawSeekMaxMs = d.playback.seek_max_ms
  const maxMs = typeof rawSeekMaxMs === 'number' && rawSeekMaxMs > 0 ? rawSeekMaxMs : durationMs > 0 ? durationMs : null

  const shuffle = { available: shuffleNative, native: shuffleNative, on: d.playback.shuffle ?? false }
  const repeat = { available: repeatNative, native: repeatNative, mode: asRepeat(d.playback.repeat_mode) ?? 'off' }
  const seek = { available: seekNative && (maxMs ?? 0) > 0, native: seekNative, maxMs }

  return {
    shuffle,
    repeat,
    seek,
    seekRelative: { available: seekRelative },
    stop: { available: stopNative },
    switchGroup: { available: switchNative },
    groupVolume: {
      available: linked && Boolean(d.playback.group?.id),
      supported: has('volume'),
      level: d.playback.group?.volume ?? null,
      muted: d.playback.group?.muted ?? false,
    },
    any: shuffle.available || repeat.available,
  }
}

export type NativeQueueAction = 'shuffle' | 'repeat' | 'seek' | 'seek_relative' | 'stop' | 'switch'

/** Dispatch a native Sendspin controller command for a device. */
export function sendQueueCommand(d: Device, kind: NativeQueueAction, value?: number) {
  const q = queueControls(d)
  if (kind === 'shuffle') {
    return transport(d.id, q.shuffle.on ? 'unshuffle' : 'shuffle')
  }
  if (kind === 'repeat') {
    return transport(d.id, `repeat_${nextRepeat(q.repeat.mode)}`)
  }
  if (kind === 'stop') {
    return transport(d.id, 'stop')
  }
  if (kind === 'switch') {
    return transport(d.id, 'switch')
  }
  if (kind === 'seek_relative') {
    const offset = Math.round(value ?? 0)
    if (q.seekRelative.available) {
      return transport(d.id, 'seek_relative', offset)
    }
    const currentMs = d.playback.track.progress_ms ?? 0
    const capMs = q.seek.maxMs ?? Number.POSITIVE_INFINITY
    const clamped = Math.max(0, Math.min(currentMs + offset, capMs))
    return transport(d.id, 'seek', clamped)
  }
  const rawMs = Math.max(0, Math.round(value ?? 0))
  const boundedMs = q.seek.maxMs !== null && q.seek.maxMs > 0 ? Math.min(rawMs, q.seek.maxMs) : rawMs
  return transport(d.id, 'seek', boundedMs)
}
