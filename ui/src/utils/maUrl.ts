import { safeHttpUrl } from '@/utils/safeUrl'

export interface MaUrlOptions {
  maWebUrl?: string | null
  maAddonSlug?: string | null
  location?: { origin?: string | null; pathname?: string | null } | null
}

/**
 * Build a Music Assistant UI URL.
 *
 * When the bridge UI runs inside Home Assistant Ingress (``/hassio_ingress/...``)
 * and the trusted Music Assistant add-on slug is known, build a direct path on
 * the active HA origin (e.g. ``https://ha.example/d5369777_music_assistant/settings/sendspin/sync``)
 * so HTTPS/secure-context features such as microphone calibration work seamlessly.
 * Outside Ingress, or when no add-on slug is known, fall back to ``ma_web_url/#/route``.
 */
export function maAppUrl(route: string, opts: MaUrlOptions = {}): string | null {
  const cleanRoute = route.replace(/^#?\/+/, '')
  const loc = opts.location ?? (typeof window !== 'undefined' ? window.location : null)
  const inIngress = Boolean(loc?.pathname?.includes('/hassio_ingress/'))
  const slug = (opts.maAddonSlug ?? '').trim().replace(/^\/+|\/+$/g, '')

  if (inIngress && slug && loc?.origin) {
    const origin = safeHttpUrl(loc.origin)
    if (origin) {
      const originRoot = origin.replace(/\/+$/, '')
      return cleanRoute ? `${originRoot}/${encodeURIComponent(slug)}/${cleanRoute}` : `${originRoot}/${encodeURIComponent(slug)}`
    }
  }

  const base = safeHttpUrl(opts.maWebUrl)
  if (!base) return null
  const baseRoot = base.replace(/\/+$/, '')
  return cleanRoute ? `${baseRoot}/#/${cleanRoute}` : baseRoot
}
