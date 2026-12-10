import { ref, computed, watch, onUnmounted, type Ref } from 'vue'
import type { Device } from '@/api/types'

/** Format seconds into M:SS or H:MM:SS. */
export function formatTime(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds))
  const hours = Math.floor(s / 3600)
  const minutes = Math.floor((s % 3600) / 60)
  const seconds = s % 60
  const mm = hours > 0 ? String(minutes).padStart(2, '0') : String(minutes)
  const ss = String(seconds).padStart(2, '0')
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`
}

interface NativeProgressSource {
  elapsedSec: number
  durationSec: number
  maxSeekMs: number | null
  updatedAtSec: number
  playing: boolean
  isLive: boolean
  speed: number
}

function resolveSpeed(raw: number | null | undefined): number {
  if (typeof raw !== 'number' || !Number.isFinite(raw) || raw < 0) return 1
  return raw / 1000
}

function resolveNativeSource(device: Device, fallbackUpdatedAtSec: number): NativeProgressSource | null {
  const track = device.playback.track
  const durationMs = track.duration_ms ?? 0
  const rawSeekMaxMs = device.playback.seek_max_ms
  const maxSeekMs = typeof rawSeekMaxMs === 'number' && rawSeekMaxMs > 0 ? rawSeekMaxMs : durationMs > 0 ? durationMs : null
  const isLive = durationMs <= 0 && (track.title != null || (device.playback.playing && device.audio.streaming))

  if (durationMs <= 0 && !isLive && maxSeekMs === null) return null

  const updatedAtSec =
    typeof track.progress_updated_at === 'number' && Number.isFinite(track.progress_updated_at) && track.progress_updated_at > 0
      ? track.progress_updated_at
      : fallbackUpdatedAtSec

  const speed = resolveSpeed(device.playback.playback_speed)

  return {
    elapsedSec: Math.max(0, (track.progress_ms ?? 0) / 1000),
    durationSec: durationMs > 0 ? durationMs / 1000 : 0,
    maxSeekMs,
    updatedAtSec,
    playing: device.playback.playing && speed > 0,
    isLive,
    speed,
  }
}

export function usePlaybackProgress(deviceRef: Ref<Device>) {
  const elapsed = ref(0)
  const duration = ref(0)
  const maxSeekMs = ref<number | null>(null)
  const hasProgress = ref(false)
  const isLive = ref(false)
  const playbackSpeed = ref(1)

  let fallbackUpdatedAtSec = Date.now() / 1000
  let timerHandle: ReturnType<typeof setInterval> | null = null

  function tick() {
    const src = resolveNativeSource(deviceRef.value, fallbackUpdatedAtSec)
    if (!src) {
      hasProgress.value = false
      elapsed.value = 0
      duration.value = 0
      maxSeekMs.value = null
      isLive.value = false
      playbackSpeed.value = 1
      return
    }

    duration.value = src.durationSec
    maxSeekMs.value = src.maxSeekMs
    isLive.value = src.isLive
    playbackSpeed.value = src.speed

    if (src.playing) {
      const nowSec = Date.now() / 1000
      const deltaSec = Math.max(0, nowSec - src.updatedAtSec)
      const projected = src.elapsedSec + deltaSec * src.speed
      const upperSec = src.durationSec > 0 ? src.durationSec : src.maxSeekMs ? src.maxSeekMs / 1000 : Number.POSITIVE_INFINITY
      elapsed.value = Math.min(projected, upperSec)
    } else {
      elapsed.value = src.elapsedSec
    }

    hasProgress.value = true
  }

  function startTimer() {
    stopTimer()
    tick()
    timerHandle = setInterval(tick, 1000)
  }

  function stopTimer() {
    if (timerHandle !== null) {
      clearInterval(timerHandle)
      timerHandle = null
    }
  }

  watch(
    () => [
      deviceRef.value.playback.track.title,
      deviceRef.value.playback.track.progress_ms,
      deviceRef.value.playback.track.progress_updated_at,
      deviceRef.value.playback.track.duration_ms,
      deviceRef.value.playback.seek_max_ms,
      deviceRef.value.playback.playback_speed,
      deviceRef.value.playback.playing,
      deviceRef.value.audio.streaming,
    ],
    () => {
      fallbackUpdatedAtSec = Date.now() / 1000
      tick()
    },
    { deep: true },
  )

  startTimer()
  onUnmounted(stopTimer)

  const effectiveMaxSec = computed(() => {
    if (duration.value > 0) return duration.value
    if (maxSeekMs.value && maxSeekMs.value > 0) return maxSeekMs.value / 1000
    return 0
  })

  const progressPct = computed(() => {
    const cap = effectiveMaxSec.value
    if (cap > 0) return Math.min(100, (elapsed.value / cap) * 100)
    return isLive.value ? 100 : 0
  })

  const elapsedMs = computed(() => Math.round(elapsed.value * 1000))
  const durationMs = computed(() => Math.round(duration.value * 1000))
  const elapsedText = computed(() => formatTime(elapsed.value))
  const durationText = computed(() => (duration.value > 0 ? formatTime(duration.value) : ''))

  return {
    progressPct,
    elapsed,
    duration,
    elapsedMs,
    durationMs,
    maxSeekMs,
    effectiveMaxSec,
    elapsedText,
    durationText,
    hasProgress,
    isLive,
    playbackSpeed,
  }
}
