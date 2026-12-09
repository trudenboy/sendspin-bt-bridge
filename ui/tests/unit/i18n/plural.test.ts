import { describe, it, expect, afterEach } from 'vitest'
import { i18n } from '@/i18n'
import { frenchPlural } from '@/i18n/plural'

const t = i18n.global.t

describe('french plural rule', () => {
  it('counts 0 and 1 as singular and 2+ as plural', () => {
    expect(frenchPlural(0, 2)).toBe(0)
    expect(frenchPlural(1, 2)).toBe(0)
    expect(frenchPlural(2, 2)).toBe(1)
    expect(frenchPlural(0, 1)).toBe(0)
  })
})

describe('resync count plural', () => {
  afterEach(() => { i18n.global.locale.value = 'en' })

  it('uses one/other in English', () => {
    i18n.global.locale.value = 'en'
    expect(t('drawer.signal.corrections', 1, { named: { n: 1 } })).toBe('1 correction')
    expect(t('drawer.signal.corrections', 3, { named: { n: 3 } })).toBe('3 corrections')
  })

  it('uses the three Russian forms', () => {
    i18n.global.locale.value = 'ru'
    const say = (n: number) => t('drawer.signal.corrections', n, { named: { n } }).replace(String(n), '#')
    expect(say(1)).toBe(say(21))
    expect(say(2)).toBe(say(4))
    expect(say(2)).toBe(say(22))
    expect(say(5)).toBe(say(11))
    expect(say(5)).toBe(say(12))
    expect(say(5)).toBe(say(0))
    expect(new Set([say(1), say(2), say(5)]).size).toBe(3)
    expect(t('drawer.signal.corrections', 21, { named: { n: 21 } })).toContain('21')
  })
})
