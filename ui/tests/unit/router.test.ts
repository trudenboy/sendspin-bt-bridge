import { describe, it, expect } from 'vitest'
import router from '@/router'

describe('hardware page', () => {
  it('is a route of its own with the navigation title', () => {
    const route = router.resolve('/hardware')
    expect(route.name).toBe('hardware')
    expect(route.meta.title).toBe('nav.hardware')
  })
})

describe('navigation', () => {
  it('highlights matching top-level routes cleanly', async () => {
    const { isActive } = await import('@/router/nav')
    expect(isActive('/groups', '/groups')).toBe(true)
    expect(isActive('/groups', '/config')).toBe(false)
  })

  it('lists Hardware as the fifth place', async () => {
    const { NAV } = await import('@/router/nav')
    expect(NAV).toHaveLength(5)
    expect(NAV[4]).toMatchObject({ to: '/hardware', label: 'nav.hardware', short: 'nav.hardwareShort' })
    expect(NAV[4]!.icon).toBeTruthy()
  })
})
