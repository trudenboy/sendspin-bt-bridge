import { describe, it, expect, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import TimezoneInput from '@/components/settings/TimezoneInput.vue'
import GuidancePrefsSection from '@/components/settings/GuidancePrefsSection.vue'
import { useGuidancePrefs } from '@/composables/useGuidancePrefs'
import en from '@/i18n/locales/en.json'

const i18n = () => createI18n({ legacy: false, locale: 'en', messages: { en } })

describe('TimezoneInput', () => {
  it('renders a datalist and live time preview for a valid IANA zone, or warns on invalid input', async () => {
    const w = mount(TimezoneInput, {
      props: { id: 'tz', helpId: 'tz-help', modelValue: 'Europe/Berlin' },
      global: { plugins: [i18n()] },
    })
    expect(w.find('datalist').exists()).toBe(true)
    expect(w.get('[data-tz-preview]').text()).toContain('Local time:')

    await w.get('input').setValue('Invalid/Nowhere')
    await w.get('input').trigger('input')
    expect(w.find('[data-tz-preview]').exists()).toBe(false)
    expect(w.get('[data-tz-invalid]').text()).toContain(en.settings.timezone.invalid)
  })
})

describe('GuidancePrefsSection', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
  })

  it('toggles visibility prefs and resets dismissed notifications', async () => {
    const prefs = useGuidancePrefs()
    prefs.dismissIssue('bt')

    const w = mount(GuidancePrefsSection, {
      global: { plugins: [i18n()] },
    })
    expect(w.get('[data-guidance-reset]').text()).toContain('1')

    await w.get('[data-guidance-onboarding-toggle]').trigger('click')
    expect(prefs.showOnboarding.value).toBe(false)

    await w.get('[data-guidance-reset]').trigger('click')
    expect(prefs.dismissedCount.value).toBe(0)
    expect(w.get('[data-guidance-reset]').attributes('disabled')).toBeDefined()
  })
})
