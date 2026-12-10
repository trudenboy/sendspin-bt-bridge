import { ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { pickVibrantRgbColor, useArtworkAccent } from '@/composables/useArtworkAccent'
import { makeDevice } from '../../fixtures/device'

describe('pickVibrantRgbColor', () => {
  it('picks vibrant saturated pixels over neutral grays', () => {
    const data = new Uint8ClampedArray([
      // Near-gray background pixels
      128, 128, 130, 255,
      140, 142, 140, 255,
      // Vibrant teal accent pixel
      16, 180, 170, 255,
    ])
    expect(pickVibrantRgbColor(data)).toBe('#10b4aa')
  })

  it('falls back to opaque average when artwork is monochrome', () => {
    const data = new Uint8ClampedArray([
      120, 120, 120, 255,
      140, 140, 140, 255,
      0, 0, 0, 0, // transparent pixel ignored
    ])
    expect(pickVibrantRgbColor(data)).toBe('#828282')
  })

  it('returns null when no opaque pixels exist', () => {
    const data = new Uint8ClampedArray([255, 0, 0, 0, 0, 255, 0, 10])
    expect(pickVibrantRgbColor(data)).toBeNull()
  })
})

describe('useArtworkAccent', () => {
  it('returns native Sendspin color accent or primary when valid hex', () => {
    const dev = ref(makeDevice({ playback: { color: { accent: '#336699', primary: '#112233' } } }))
    const color = useArtworkAccent(dev)
    expect(color.value).toBe('#336699')

    dev.value = makeDevice({ playback: { color: { accent: null, primary: '#112233' } } })
    expect(color.value).toBe('#112233')
  })

  it('ignores malformed hex strings', () => {
    const dev = ref(makeDevice({ playback: { color: { accent: 'not-a-hex', primary: '#123' } } }))
    const color = useArtworkAccent(dev)
    expect(color.value).toBeNull()
  })
})
