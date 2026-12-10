<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { ShieldAlert, X } from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useBridgeStore } from '@/stores/bridge'
import { useTheme } from '@/composables/useTheme'
import { SbButton } from '@/kit'

const STORAGE_KEY = 'sendspin-ui:auth-warning-dismissed'

const { t } = useI18n()
const router = useRouter()
const auth = useAuthStore()
const bridge = useBridgeStore()
const { embedded } = useTheme()

const dismissed = ref(false)
try {
  dismissed.value = sessionStorage.getItem(STORAGE_KEY) === '1'
} catch {
  dismissed.value = false
}

const visible = computed(() => {
  if (dismissed.value) return false
  if (auth.checking || auth.authEnabled || auth.haAddon || embedded.value) return false
  if (!bridge.bridge) return false
  return bridge.bridge.runtime_mode !== 'demo'
})

function dismiss() {
  dismissed.value = true
  try {
    sessionStorage.setItem(STORAGE_KEY, '1')
  } catch {
    /* ignore storage failures */
  }
}

function goToSecurity() {
  void router.push({ path: '/config', hash: '#settings-security' })
}
</script>

<template>
  <div
    v-if="visible"
    data-auth-warning
    role="status"
    class="border-b border-warning/40 bg-warning/10 px-4 py-2.5 text-sm text-text-primary sm:px-6"
  >
    <div class="mx-auto flex max-w-7xl flex-wrap items-center gap-3">
      <ShieldAlert class="size-4 shrink-0 text-warning-text" aria-hidden="true" />
      <p class="min-w-0 flex-1">
        <span class="font-medium">{{ t('authWarning.title') }}</span>
        <span class="text-text-secondary"> — {{ t('authWarning.description') }}</span>
      </p>
      <SbButton variant="outline" size="sm" data-auth-warning-action @click="goToSecurity">
        {{ t('authWarning.action') }}
      </SbButton>
      <button
        type="button"
        data-auth-warning-dismiss
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary"
        :aria-label="t('authWarning.dismiss')"
        @click="dismiss"
      >
        <X class="size-4" aria-hidden="true" />
      </button>
    </div>
  </div>
</template>
