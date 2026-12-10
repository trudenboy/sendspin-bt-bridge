<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{
  id: string
  helpId: string
  modelValue: string
  placeholder?: string
  invalid?: boolean
}>()

const emit = defineEmits<{
  commit: [value: string]
}>()

const { t, locale } = useI18n()
const listId = `tz-list-${useId()}`

const draft = ref(props.modelValue)
watch(
  () => props.modelValue,
  (v) => {
    draft.value = v
  },
)

const timezones = computed<string[]>(() => {
  try {
    const intl = Intl as typeof Intl & { supportedValuesOf?: (key: string) => string[] }
    if (typeof intl.supportedValuesOf === 'function') {
      return intl.supportedValuesOf('timeZone')
    }
  } catch {
    /* fallback below */
  }
  return ['UTC', 'Europe/Berlin', 'Europe/London', 'America/New_York', 'Australia/Melbourne', 'Asia/Tokyo']
})

const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | null = null
onMounted(() => {
  timer = setInterval(() => {
    now.value = Date.now()
  }, 30_000)
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})

const preview = computed<{ ok: true; text: string } | { ok: false } | null>(() => {
  const tz = draft.value.trim()
  if (!tz) return null
  try {
    const formatted = new Intl.DateTimeFormat(locale.value, {
      timeZone: tz,
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(now.value))
    return { ok: true, text: formatted }
  } catch {
    return { ok: false }
  }
})

function onInput(e: Event) {
  draft.value = (e.target as HTMLInputElement).value
}

function onChange(e: Event) {
  const val = (e.target as HTMLInputElement).value
  draft.value = val
  emit('commit', val)
}
</script>

<template>
  <div class="flex flex-col items-end gap-1">
    <input
      :id="id"
      type="text"
      autocomplete="off"
      :list="listId"
      class="h-9 w-full rounded-(--radius-input) border border-border-strong bg-surface-card px-3 text-sm text-text-primary transition-colors placeholder:text-text-disabled focus:border-primary sm:w-64 sm:max-w-full"
      :value="draft"
      :placeholder="placeholder"
      :aria-describedby="helpId"
      :aria-invalid="invalid"
      @input="onInput"
      @change="onChange"
    />
    <datalist :id="listId">
      <option v-for="tz in timezones" :key="tz" :value="tz" />
    </datalist>
    <p
      v-if="preview?.ok"
      data-tz-preview
      class="text-xs tabular-nums text-text-secondary"
    >
      {{ t('settings.timezone.preview', { time: preview.text }) }}
    </p>
    <p
      v-else-if="preview && !preview.ok"
      data-tz-invalid
      class="text-xs text-warning-text"
    >
      {{ t('settings.timezone.invalid') }}
    </p>
  </div>
</template>
