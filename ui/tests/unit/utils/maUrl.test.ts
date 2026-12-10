import { describe, expect, it } from 'vitest'
import { maAppUrl } from '@/utils/maUrl'

describe('maAppUrl', () => {
  it('builds a same-origin HA panel path without hash when opened inside HA Ingress with a known MA add-on slug', () => {
    expect(
      maAppUrl('settings/sendspin/sync', {
        maWebUrl: 'http://192.168.10.10:8095',
        maAddonSlug: 'd5369777_music_assistant_dev',
        location: { origin: 'https://ha.nevskiy.su', pathname: '/api/hassio_ingress/abc123token/' },
      }),
    ).toBe('https://ha.nevskiy.su/d5369777_music_assistant_dev/settings/sendspin/sync')
  })

  it('uses direct ma_web_url with hash route outside HA Ingress even when slug is set', () => {
    expect(
      maAppUrl('settings/sendspin/sync', {
        maWebUrl: 'http://192.168.10.10:8095/',
        maAddonSlug: 'd5369777_music_assistant_dev',
        location: { origin: 'http://192.168.10.10:8080', pathname: '/' },
      }),
    ).toBe('http://192.168.10.10:8095/#/settings/sendspin/sync')
  })

  it('falls back to ma_web_url inside HA Ingress when no MA add-on slug is known', () => {
    expect(
      maAppUrl('/settings/players', {
        maWebUrl: 'http://192.168.10.10:8095',
        maAddonSlug: null,
        location: { origin: 'https://ha.nevskiy.su', pathname: '/api/hassio_ingress/abc123token/' },
      }),
    ).toBe('http://192.168.10.10:8095/#/settings/players')
  })

  it('rejects non-http(s) URLs', () => {
    expect(
      maAppUrl('settings/sendspin/sync', {
        maWebUrl: 'javascript:alert(1)',
        maAddonSlug: 'd5369777_music_assistant_dev',
        location: { origin: 'javascript://bad', pathname: '/api/hassio_ingress/token/' },
      }),
    ).toBeNull()
  })
})
