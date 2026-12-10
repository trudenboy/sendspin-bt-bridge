import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'
import { deviceArtworkUrl } from '@/utils/deviceArtwork'
import type { Device } from '@/api/types'

export const HEX_COLOR_RE = /^#[0-9a-f]{6}$/i

const MAX_CACHE_ENTRIES = 64
const artworkColorCache = new Map<string, string | null>()

function toHexChannel(value: number): string {
  return Math.max(0, Math.min(255, Math.round(value)))
    .toString(16)
    .padStart(2, '0')
}

function rgbToHex(r: number, g: number, b: number): string {
  return `#${toHexChannel(r)}${toHexChannel(g)}${toHexChannel(b)}`
}

/**
 * Extract a vibrant dominant `#rrggbb` color from raw RGBA pixel data.
 * Prefers saturated mid-luminance tones so artwork highlights pop cleanly,
 * falling back to the opaque pixel average for monochrome art.
 */
export function pickVibrantRgbColor(data: Uint8ClampedArray): string | null {
  let vibR = 0
  let vibG = 0
  let vibB = 0
  let weightSum = 0

  let avgR = 0
  let avgG = 0
  let avgB = 0
  let opaqueCount = 0

  for (let i = 0; i + 3 < data.length; i += 4) {
    const a = data[i + 3]!
    if (a < 128) continue
    const r = data[i]!
    const g = data[i + 1]!
    const b = data[i + 2]!

    avgR += r
    avgG += g
    avgB += b
    opaqueCount += 1

    const max = Math.max(r, g, b)
    const min = Math.min(r, g, b)
    const sat = max - min
    if (max < 32 || min > 235 || sat < 24) continue

    const weight = sat
    vibR += r * weight
    vibG += g * weight
    vibB += b * weight
    weightSum += weight
  }

  if (weightSum > 0) {
    return rgbToHex(vibR / weightSum, vibG / weightSum, vibB / weightSum)
  }
  if (opaqueCount > 0) {
    return rgbToHex(avgR / opaqueCount, avgG / opaqueCount, avgB / opaqueCount)
  }
  return null
}

function cacheSet(url: string, color: string | null) {
  if (artworkColorCache.size >= MAX_CACHE_ENTRIES) {
    const oldest = artworkColorCache.keys().next().value
    if (oldest !== undefined) artworkColorCache.delete(oldest)
  }
  artworkColorCache.set(url, color)
}

function extractColorFromUrl(url: string, onDone: (color: string | null) => void): () => void {
  if (typeof document === 'undefined' || typeof Image === 'undefined') {
    return () => {}
  }

  let cancelled = false
  const img = new Image()
  img.crossOrigin = 'anonymous'

  img.onload = () => {
    if (cancelled) return
    let picked: string | null = null
    try {
      const canvas = document.createElement('canvas')
      canvas.width = 16
      canvas.height = 16
      const ctx = canvas.getContext('2d')
      if (ctx) {
        ctx.drawImage(img, 0, 0, 16, 16)
        const pixels = ctx.getImageData(0, 0, 16, 16).data
        picked = pickVibrantRgbColor(pixels)
      }
    } catch {
      picked = null
    }
    cacheSet(url, picked)
    if (!cancelled) onDone(picked)
  }

  img.onerror = () => {
    if (cancelled) return
    cacheSet(url, null)
    onDone(null)
  }

  img.src = url
  return () => {
    cancelled = true
  }
}

/**
 * Resolve the card/player accent color from native Sendspin `color@v1` frames,
 * falling back to dominant color extraction from the track artwork URL.
 */
export function useArtworkAccent(device: Ref<Device>): ComputedRef<string | null> {
  const nativeColor = computed<string | null>(() => {
    const palette = device.value.playback.color
    if (!palette) return null
    const candidates = [
      palette.accent,
      palette.primary,
      palette.background_dark,
      palette.background_light,
    ]
    for (const raw of candidates) {
      const c = raw?.trim()
      if (c && HEX_COLOR_RE.test(c)) return c
    }
    return null
  })

  const artworkUrl = computed(() => deviceArtworkUrl(device.value) ?? null)
  const extracted = ref<string | null>(null)

  watch(
    [nativeColor, artworkUrl],
    ([native, url], _prev, onCleanup) => {
      if (native || !url) {
        extracted.value = null
        return
      }
      if (artworkColorCache.has(url)) {
        extracted.value = artworkColorCache.get(url) ?? null
        return
      }
      extracted.value = null
      const cancel = extractColorFromUrl(url, (color) => {
        extracted.value = color
      })
      onCleanup(cancel)
    },
    { immediate: true },
  )

  return computed(() => nativeColor.value ?? extracted.value)
}
