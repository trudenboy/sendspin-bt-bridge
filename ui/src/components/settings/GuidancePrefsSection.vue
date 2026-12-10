<script setup lang="ts">
import { useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { SbButton, SbToggle } from '@/kit'
import SettingsRow from './SettingsRow.vue'
import { useGuidancePrefs } from '@/composables/useGuidancePrefs'

const { t } = useI18n()
const prefs = useGuidancePrefs()

const onboardingId = `guidance-onboarding-${useId()}`
const recoveryId = `guidance-recovery-${useId()}`
const resetHelpId = `guidance-reset-${useId()}`
</script>

<template>
  <div data-guidance-prefs class="divide-y divide-border">
    <SettingsRow
      :for="onboardingId"
      :help-id="`${onboardingId}-help`"
      :label="t('settings.parts.guidancePrefs.showOnboarding.label')"
      :help="t('settings.parts.guidancePrefs.showOnboarding.help')"
    >
      <SbToggle
        :id="onboardingId"
        :model-value="prefs.showOnboarding.value"
        :aria-describedby="`${onboardingId}-help`"
        data-guidance-onboarding-toggle
        @update:model-value="prefs.setShowOnboarding"
      />
    </SettingsRow>

    <SettingsRow
      :for="recoveryId"
      :help-id="`${recoveryId}-help`"
      :label="t('settings.parts.guidancePrefs.showRecovery.label')"
      :help="t('settings.parts.guidancePrefs.showRecovery.help')"
    >
      <SbToggle
        :id="recoveryId"
        :model-value="prefs.showRecovery.value"
        :aria-describedby="`${recoveryId}-help`"
        data-guidance-recovery-toggle
        @update:model-value="prefs.setShowRecovery"
      />
    </SettingsRow>

    <SettingsRow
      :help-id="resetHelpId"
      :label="t('settings.parts.guidancePrefs.reset.label')"
      :help="t('settings.parts.guidancePrefs.reset.help')"
    >
      <SbButton
        size="sm"
        variant="outline"
        data-guidance-reset
        :disabled="prefs.dismissedCount.value === 0"
        @click="prefs.resetDismissed"
      >
        {{
          prefs.dismissedCount.value > 0
            ? t('settings.parts.guidancePrefs.reset.actionWithCount', { count: prefs.dismissedCount.value })
            : t('settings.parts.guidancePrefs.reset.action')
        }}
      </SbButton>
    </SettingsRow>
  </div>
</template>
