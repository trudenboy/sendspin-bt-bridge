import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { ref, nextTick } from 'vue'
import { usePlaybackProgress } from '@/composables/usePlaybackProgress'
import { makeDevice } from '../../fixtures/device'

describe('usePlaybackProgress (Sendspin-only)', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-10T12:00:00Z'))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('ticks forward using progress_updated_at and playback_speed without MA fallback', async () => {
    const nowSec = Date.now() / 1000
    const device = ref(
      makeDevice({
        playback: {
          playing: true,
          playback_speed: 1500,
          track: {
            title: 'Track A',
            duration_ms: 120_000,
            progress_ms: 10_000,
            progress_updated_at: nowSec,
          },
        },
        music_assistant: { now_playing: { elapsed: 99, duration: 500, state: 'playing' } },
      }),
    )

    const p = usePlaybackProgress(device)
    expect(p.hasProgress.value).toBe(true)
    expect(p.duration.value).toBe(120)
    expect(p.elapsed.value).toBeCloseTo(10, 1)
    expect(p.playbackSpeed.value).toBe(1.5)

    vi.advanceTimersByTime(4000)
    await nextTick()
    // 10s + 4s * 1.5x = 16s
    expect(p.elapsed.value).toBeCloseTo(16, 1)
  })

  it('advances monotonically when progress_updated_at is missing (fixes frozen timestamp)', async () => {
    const device = ref(
      makeDevice({
        playback: {
          playing: true,
          playback_speed: 1000,
          track: { title: 'Track B', duration_ms: 60_000, progress_ms: 5_000, progress_updated_at: null },
        },
      }),
    )
    const p = usePlaybackProgress(device)
    expect(p.elapsed.value).toBeCloseTo(5, 1)

    vi.advanceTimersByTime(3000)
    await nextTick()
    expect(p.elapsed.value).toBeCloseTo(8, 1)
  })

  it('treats 0-duration tracks with a title as live streams and exposes seek_max_ms', () => {
    const device = ref(
      makeDevice({
        playback: {
          playing: true,
          seek_max_ms: 45_000,
          track: { title: 'Live Radio', duration_ms: 0, progress_ms: 12_000 },
        },
      }),
    )
    const p = usePlaybackProgress(device)
    expect(p.hasProgress.value).toBe(true)
    expect(p.isLive.value).toBe(true)
    expect(p.maxSeekMs.value).toBe(45_000)
    expect(p.durationText.value).toBe('')
  })

  it('does not read MA now_playing when Sendspin track has no duration or title', () => {
    const device = ref(
      makeDevice({
        playback: { playing: false, track: { title: null, duration_ms: null } },
        music_assistant: { now_playing: { state: 'playing', elapsed: 30, duration: 200 } },
      }),
    )
    const p = usePlaybackProgress(device)
    expect(p.hasProgress.value).toBe(false)
  })
})
