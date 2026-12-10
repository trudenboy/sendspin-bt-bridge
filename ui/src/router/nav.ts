import type { Component } from 'vue'
import { Speaker, Settings, Activity, CircuitBoard } from 'lucide-vue-next'
import SpeakerMultipleIcon from '@/components/icons/SpeakerMultipleIcon.vue'

export interface NavItem {
  to: string
  /** Full label (sidebar) and short label (phone bottom bar). */
  label: string
  short: string
  icon: Component
}

/** The five places of the app, shared by the sidebar and the bottom bar. */
export const NAV: readonly NavItem[] = [
  { to: '/', label: 'nav.home', short: 'nav.homeShort', icon: Speaker },
  { to: '/groups', label: 'nav.groups', short: 'nav.groupsShort', icon: SpeakerMultipleIcon },
  { to: '/config', label: 'nav.settings', short: 'nav.settingsShort', icon: Settings },
  { to: '/diagnostics', label: 'nav.diagnostics', short: 'nav.diagnosticsShort', icon: Activity },
  { to: '/hardware', label: 'nav.hardware', short: 'nav.hardwareShort', icon: CircuitBoard },
]

export function isActive(path: string, to: string) {
  if (to === '/') return path === '/'
  return path.startsWith(to)
}
