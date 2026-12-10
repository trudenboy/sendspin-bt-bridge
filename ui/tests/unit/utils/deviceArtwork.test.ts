import { describe, it, expect } from 'vitest'
import { deviceArtworkUrl } from '@/utils/deviceArtwork'
import { makeDevice } from '../../fixtures/device'

describe('deviceArtworkUrl', () => {
  it('returns undefined when native Sendspin track has no artwork', () => {
    const dev = makeDevice({
      id: 'kitchen',
      playback: { track: { has_artwork: false, artwork_revision: null } },
      music_assistant: { now_playing: { image_url: 'api/ma/img.jpg' } },
    })
    expect(deviceArtworkUrl(dev)).toBeUndefined()
  })

  it('builds the native artwork proxy URL with revision cache-buster when has_artwork is true', () => {
    const dev = makeDevice({
      id: 'kitchen speaker',
      playback: { track: { has_artwork: true, artwork_revision: 'abc123' } },
    })
    expect(deviceArtworkUrl(dev)).toBe('/api/v1/devices/kitchen%20speaker/artwork?v=abc123')
  })

  it('omits query parameter when has_artwork is true without revision', () => {
    const dev = makeDevice({
      id: 'kitchen',
      playback: { track: { has_artwork: true, artwork_revision: null } },
    })
    expect(deviceArtworkUrl(dev)).toBe('/api/v1/devices/kitchen/artwork')
  })
})
