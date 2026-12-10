<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Copy, KeyRound } from 'lucide-vue-next'
import type { Device } from '@/api/types'

const props = withDefaults(
  defineProps<{
    device: Device
    compact?: boolean
  }>(),
  { compact: false },
)

const { t } = useI18n()
const copied = ref(false)

const isOpen = computed(() => Boolean(props.device.sendspin.pairing_window_open))
const pin = computed(() => {
  const raw = props.device.sendspin.pairing_pin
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
</script>

<template>
  <div
    v-if="visible"
    data-pairing-pin
    class="relative z-10 flex items-center justify-between gap-2 rounded-(--radius-button) border border-primary/30 bg-primary/10 px-2.5 py-1.5 text-xs"
    @click.stop
  >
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
  </div>
</template>
