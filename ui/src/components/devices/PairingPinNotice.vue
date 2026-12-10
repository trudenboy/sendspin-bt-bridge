<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Copy, KeyRound, ShieldAlert, X } from 'lucide-vue-next'
import { closePairingWindow } from '@/api/devices'
import { useNotificationStore } from '@/stores/notifications'
import type { Device } from '@/api/types'

const props = withDefaults(
  defineProps<{
    device: Device
    compact?: boolean
  }>(),
  { compact: false },
)

const { t } = useI18n()
const notifications = useNotificationStore()
const copied = ref(false)
const closing = ref(false)

const isOpen = computed(() => Boolean(props.device.sendspin.pairing_window_open))
const pin = computed(() => {
  const raw = props.device.sendspin.pairing_pin
  return typeof raw === 'string' && raw.trim().length > 0 ? raw.trim() : null
})
const abortReason = computed(() => {
  const raw = props.device.sendspin.pairing_abort_reason
  return typeof raw === 'string' && raw.trim().length > 0 ? raw.trim() : null
})
const visible = computed(() => isOpen.value || pin.value !== null)

async function copyPin() {
  if (!pin.value) return
  try {
    await navigator.clipboard?.writeText(pin.value)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch {
    copied.value = false
  }
}

async function onClose() {
  if (closing.value) return
  closing.value = true
  try {
    await closePairingWindow(props.device.id)
  } catch {
    notifications.error(t('common.error'))
  } finally {
    closing.value = false
  }
}
</script>

<template>
  <div
    v-if="visible"
    data-pairing-pin
    class="relative z-10 flex flex-col gap-1.5 rounded-(--radius-button) border border-primary/30 bg-primary/10 px-2.5 py-1.5 text-xs"
    @click.stop
  >
    <div class="flex items-center justify-between gap-2">
      <div class="flex min-w-0 items-center gap-1.5">
        <KeyRound class="size-3.5 shrink-0 text-primary-text" aria-hidden="true" />
        <span class="font-medium text-text-primary">{{ t('device.pairingPin.title') }}</span>
        <span
          v-if="pin"
          data-pin-value
          class="rounded bg-surface-card px-1.5 py-0.5 font-mono font-semibold tracking-widest text-text-primary"
        >
          {{ pin }}
        </span>
        <span v-else-if="!compact" class="truncate text-text-secondary">
          {{ t('device.pairingPin.waiting') }}
        </span>
      </div>
      <div class="flex shrink-0 items-center gap-1">
        <button
          v-if="pin"
          type="button"
          class="inline-flex h-6 shrink-0 items-center gap-1 rounded border border-border bg-surface-card px-2 text-xs font-medium text-text-primary transition-colors hover:bg-surface-secondary"
          :aria-label="copied ? t('device.pairingPin.copied') : t('device.pairingPin.copy')"
          @click.stop="copyPin"
        >
          <Check v-if="copied" class="size-3 text-success" aria-hidden="true" />
          <Copy v-else class="size-3" aria-hidden="true" />
          <span v-if="!compact">{{ copied ? t('device.pairingPin.copied') : t('device.pairingPin.copy') }}</span>
        </button>
        <button
          type="button"
          data-pin-close
          class="inline-flex size-6 shrink-0 items-center justify-center rounded border border-border bg-surface-card text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
          :aria-label="t('device.pairingPin.close')"
          :title="t('device.pairingPin.close')"
          :disabled="closing"
          @click.stop="onClose"
        >
          <X class="size-3" aria-hidden="true" />
        </button>
      </div>
    </div>
    <p v-if="!compact" data-pin-trust-hint class="flex items-start gap-1.5 text-[11px] leading-snug text-text-secondary">
      <ShieldAlert class="mt-0.5 size-3 shrink-0 text-warning-text" aria-hidden="true" />
      <span>{{ t('device.pairingPin.trustHint') }}</span>
    </p>
  </div>
  <p
    v-else-if="abortReason"
    data-pin-abort
    class="relative z-10 rounded-(--radius-button) border border-warning/30 bg-warning/10 px-2.5 py-1.5 text-xs text-warning-text"
  >
    {{ t('device.pairingPin.aborted', { reason: abortReason }) }}
  </p>
</template>
