import { apiUrl } from '@/api/client'
import type { Device } from '@/api/types'

/**
 * Native Sendspin track artwork URL (from `artwork@v1` frames cached in the
 * daemon and served by `GET /api/v1/devices/{id}/artwork`).
 * Strictly Sendspin-only: never falls back to Music Assistant artwork.
 */
export function deviceArtworkUrl(device: Pick<Device, 'id' | 'playback'>): string | undefined {
  const track = device.playback?.track
  if (!track?.has_artwork && !track?.artwork_revision) return undefined
  const base = `/api/v1/devices/${encodeURIComponent(device.id)}/artwork`
  const rev = track.artwork_revision
  return apiUrl(rev ? `${base}?v=${encodeURIComponent(rev)}` : base)
}
