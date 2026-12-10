<script setup lang="ts">
import { openExternal } from '@/utils/safeUrl'
import { maAppUrl } from '@/utils/maUrl'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useNow } from '@/composables/useNow'
import { useBridgeStore } from '@/stores/bridge'
import { useNotificationStore } from '@/stores/notifications'
import { setLatency } from '@/api/devices'
import { getLatencyHistory, type TimingSample } from '@/api/calibration'
import { PLAYOUT_FAIR_MS, PLAYOUT_GOOD_MS } from '@/utils/deviceChips'
import { ApiError } from '@/api/client'
import { SbBadge, SbButton } from '@/kit'
import SettingField from '@/components/settings/SettingField.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import { DEVICE_GROUPS } from '@/settings/device'
import { technicalDetails } from '@/composables/useTechnicalDetails'
import { signedMs } from '@/utils/deviceChips'
import type { Device } from '@/api/types'

const props = defineProps<{ device: Device }>()

const { t, te } = useI18n()
const bridge = useBridgeStore()
const notifications = useNotificationStore()

const maSyncUrl = computed(() =>
  maAppUrl('settings/sendspin/sync', {
    maWebUrl: bridge.bridge?.ma_web_url,
    maAddonSlug: bridge.bridge?.ma_addon_slug,
  }),
)

function openMaSync() {
  if (maSyncUrl.value) openExternal(maSyncUrl.value)
}

const fields = DEVICE_GROUPS.find((g) => g.id === 'sync')!.fields
const showAdvanced = technicalDetails

/* Live values: timing edits are applied at once, no save step. */
function read(key: string) {
  if (key === 'static_delay_ms') return props.device.audio.static_delay_ms
  if (key === 'min_buffer_ms') return props.device.timing.min_buffer_ms
  if (key === 'required_lead_time_ms') return props.device.timing.required_lead_time_ms
  return undefined
}

async function apply(field: 'static_delay_ms' | 'min_buffer_ms' | 'required_lead_time_ms', value: number, source: 'manual' | 'recommendation' = 'manual', revision?: string) {
  try {
    await setLatency(props.device.id, value, { field, source, revision })
  } catch (e) {
    notifications.error(e instanceof ApiError ? e.message : t('common.error'))
  }
}

function write(key: string, value: unknown) {
  if (inMeasurementMode.value && key === 'static_delay_ms') return
  if (typeof value === 'number') void apply(key as 'static_delay_ms', value)
}

const inMeasurementMode = computed(() => Boolean(props.device.timing.playout?.measurement_mode))
const isSilentForCalibration = computed(
  () => props.device.audio.muted || (typeof props.device.audio.volume === 'number' && props.device.audio.volume <= 0),
)

/* The bridge's own suggestion (BlueZ delay report, codec defaults). */
const suggestion = computed(() => props.device.timing.latency_suggestion)
const canSuggest = computed(
  () => suggestion.value?.suggested_static_delay_ms != null && suggestion.value.suggested_static_delay_ms !== Math.round(props.device.audio.static_delay_ms),
)

/* Recent timing samples, drawn as two small lines. */
const samples = ref<TimingSample[]>([])
async function loadHistory() {
  try {
    samples.value = (await getLatencyHistory(props.device.id)).samples.slice(-120)
  } catch {
    samples.value = []
  }
}
onMounted(loadHistory)

function path(key: keyof TimingSample) {
  const values = samples.value.map((s) => Number(s[key] ?? NaN)).filter((v) => Number.isFinite(v))
  if (values.length < 2) return ''
  const max = Math.max(...values.map(Math.abs), 1)
  return values
    .map((v, i) => `${((i / (values.length - 1)) * 300).toFixed(1)},${(30 - (v / max) * 26).toFixed(1)}`)
    .join(' ')
}
/* The engine's rows; off mode ({mode: 'off'}) has none to show. */
const playout = computed(() => {
  const p = props.device.timing.playout
  return p && p.mode !== 'off' ? p : null
})
const fmt = (v: number | null | undefined, unit: string, digits = 1) => (v == null ? '—' : `${v.toFixed(digits)} ${unit}`)
/* Plain timing rows, shown in every mode when the daemon reports them. */
const latencyRows = computed(() => {
  const timing = props.device.timing
  const p = timing.playout
  const pa = timing.pa_latency_ms ?? p?.pa_latency_ms
  const slew = timing.clock_slew_ppm ?? p?.clock_slew_ppm
  const rows: [string, string][] = []
  if (pa != null) rows.push(['paLatency', fmt(pa, 'ms', 0)])
  if (slew != null) rows.push(['clockSlew', fmt(slew, 'ppm', 1)])
  return rows
})
const playoutRows = computed(() => {
  const p = playout.value
  if (!p) return []
  return [
    ['error', fmt(p.error_ms, 'ms')],
    ['p95', fmt(p.error_p95_ms, 'ms')],
    ['slope', fmt(p.error_slope_ms_per_s, 'ms/s', 2)],
    ['corrections', fmt(p.corrections_per_s, '/s', 2)],
    ['jumps', String(p.jumps ?? 0)],
    ['underruns', String(p.underruns ?? 0)],
    ['hostLatency', fmt(p.host_latency_ms, 'ms')],
    ['sinkRate', fmt(p.sink_rate_ppm, 'ppm', 0)],
    ['warm', p.warm ? t('timing.playout.yes') : p.warm_s != null && p.warmup_s != null ? t('timing.playout.settling', { s: Math.max(0, Math.ceil(p.warmup_s - p.warm_s)) }) : t('timing.playout.no')],
    ['warmHold', p.warm_hold_active ? t('timing.playout.yes') : t('timing.playout.no')],
    ['measurementMode', p.measurement_mode ? t('timing.playout.yes') : t('timing.playout.no')],
  ] as [string, string][]
})
/* The history badge follows the same tones as the sync chip. */
const syncErrorTone = computed(() => {
  const err = syncError.value == null ? null : Math.abs(syncError.value)
  if (err == null) return 'neutral'
  if (err <= PLAYOUT_GOOD_MS) return 'success'
  if (err <= PLAYOUT_FAIR_MS) return 'warning'
  return 'error'
})

/* Air sensor: null (switch off) shows nothing. */
const air = computed(() => props.device.timing.air_sensor ?? null)
const airReason = computed(() => {
  const reason = air.value?.reason
  if (!reason) return null
  if (reason.startsWith('codec:')) return t('timing.air.reasons.codec', { codec: reason.slice(6).toUpperCase() })
  /* input:<rate>/<bits> from the daemon's tap: the format it cannot read. */
  if (reason.startsWith('input:')) return t('timing.air.reasons.unsupported_input')
  const key = `timing.air.reasons.${reason}`
  return te(key) ? t(key) : t('timing.air.reasons.unknown', { reason })
})
const airHasValues = computed(() => air.value != null && air.value.host_placement_ms != null)
const now = useNow()
const airRows = computed(() => {
  const a = air.value
  if (!a || !airHasValues.value) return []
  const jitter = a.jitter_ms == null ? '' : ` (±${a.jitter_ms.toFixed(1)})`
  const rows: [string, string][] = [['host', `${signedMs(a.host_placement_ms!)} ms${jitter}`]]
  if (a.confidence != null) rows.push(['confidence', `${Math.round(a.confidence * 100)} %`])
  if (a.psr != null) rows.push(['psr', a.psr.toFixed(2)])
  if (a.last_confirmed_at) {
    const ageS = Math.max(0, Math.round((now.value - Date.parse(a.last_confirmed_at)) / 1000))
    if (Number.isFinite(ageS)) rows.push(['lock', t('timing.air.agoSeconds', { s: ageS })])
  }
  return rows
})
/* Host-offset air bias telemetry of a loop-mode speaker. */
const correctionLines = computed(() => {
  const p = playout.value
  if (!p || p.mode !== 'loop' || p.air_bias_state == null) return []
  const lines: string[] = []
  const stateKey = `timing.air.correction.states.${p.air_bias_state}`
  const stateLabel = te(stateKey) ? t(stateKey) : p.air_bias_state
  lines.push(t('timing.air.correction.state', { state: stateLabel }))
  if (p.air_bias_ms != null) lines.push(t('timing.air.correction.bias', { value: signedMs(p.air_bias_ms) }))
  if (p.air_corrections > 0) lines.push(t('timing.air.correction.corrections', { n: p.air_corrections }))
  return lines
})
const syncError = computed(() => props.device.timing.sync_error_ms)
</script>

<template>
  <div class="py-2">
    <p
      v-if="inMeasurementMode"
      data-calibration-active
      class="mb-3 rounded-(--radius-button) border border-primary/30 bg-primary/10 px-3 py-2 text-xs text-text-primary"
    >
      {{ t('timing.calibrationActive') }}
    </p>
    <div data-timing-main class="divide-y divide-border">
      <template v-for="f in fields" :key="f.key">
        <div
          :aria-disabled="inMeasurementMode && f.key === 'static_delay_ms' ? 'true' : undefined"
          :class="inMeasurementMode && f.key === 'static_delay_ms' ? 'pointer-events-none opacity-60' : ''"
        >
          <SettingField v-if="!f.advanced" :field="f" i18n-base="settings.device" :read="read" :write="write" />
        </div>
      </template>
      <SettingsRow
        v-if="canSuggest"
        :label="t('timing.suggestion', { value: suggestion!.suggested_static_delay_ms })"
        :help="suggestion!.explanation"
      >
        <SbButton
          variant="outline"
          size="sm"
          :disabled="inMeasurementMode"
          @click="apply('static_delay_ms', suggestion!.suggested_static_delay_ms!, 'recommendation', suggestion!.revision ?? undefined)"
        >{{ t('timing.applySuggestion') }}</SbButton>
      </SettingsRow>
      <SettingsRow :label="t('timing.maSync.label')" :help="t('timing.maSync.help')">
        <SbButton v-if="maSyncUrl" variant="outline" size="sm" data-testid="ma-sync-link" @click="openMaSync">
          {{ t('timing.maSync.open') }} ↗
        </SbButton>
      </SettingsRow>
      <p v-if="isSilentForCalibration" data-calibration-silent-hint class="py-2 text-xs text-warning-text">
        {{ t('timing.calibrationSilentHint') }}
      </p>
    </div>

    <details v-if="technicalDetails" data-timing-details class="mt-4 rounded-(--radius-card) border border-border">
      <summary class="cursor-pointer px-3 py-2 text-sm font-medium text-text-primary">{{ t('timing.details') }}</summary>
      <div class="px-3 pb-3">
        <div class="divide-y divide-border">
          <template v-for="f in fields" :key="f.key">
            <SettingField v-if="f.advanced && showAdvanced" :field="f" i18n-base="settings.device" :read="read" :write="write" />
          </template>
        </div>

    <dl v-if="latencyRows.length" class="mt-4 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm" data-testid="timing-latency">
      <template v-for="[key, value] in latencyRows" :key="key">
        <dt class="text-text-secondary">{{ t(`timing.playout.rows.${key}`) }}</dt>
        <dd class="tabular-nums text-text-primary">{{ value }}</dd>
      </template>
    </dl>

    <section v-if="playout" class="mt-4" data-testid="playout-block">
      <h3 class="text-xs font-semibold uppercase tracking-wide text-text-secondary">{{ t('timing.playout.title') }}</h3>
      <p v-if="playout.state === 'fallback'" class="mt-1 text-sm text-warning-text" data-testid="playout-fallback">
        {{ t('timing.playout.fallback', { reason: playout.fallback_reason ?? t('timing.playout.unknownReason') }) }}
      </p>
      <dl class="mt-2 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
        <template v-for="[key, value] in playoutRows" :key="key">
          <dt class="text-text-secondary">{{ t(`timing.playout.rows.${key}`) }}</dt>
          <dd class="tabular-nums text-text-primary">{{ value }}</dd>
        </template>
      </dl>
    </section>

    <section v-if="air" class="mt-4" data-testid="air-sensor-block">
      <h3 class="text-xs font-semibold uppercase tracking-wide text-text-secondary">{{ t('timing.air.title') }}</h3>
      <dl class="mt-2 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
        <dt class="text-text-secondary">{{ t('timing.air.rows.state') }}</dt>
        <dd class="text-text-primary">{{ te(`timing.air.states.${air.state}`) ? t(`timing.air.states.${air.state}`) : air.state }}</dd>
        <template v-for="[key, value] in airRows" :key="key">
          <dt class="text-text-secondary">{{ t(`timing.air.rows.${key}`) }}</dt>
          <dd class="tabular-nums text-text-primary">{{ value }}</dd>
        </template>
      </dl>
      <p v-if="airReason" class="mt-1 text-sm text-text-secondary" data-testid="air-sensor-reason">{{ airReason }}</p>
    </section>

    <ul v-if="correctionLines.length" class="mt-4 space-y-1 text-sm tabular-nums text-text-primary" data-testid="air-correction">
      <li v-for="line in correctionLines" :key="line">{{ line }}</li>
    </ul>

    <section class="mt-4">
      <div class="flex items-center justify-between">
        <h3 class="text-xs font-semibold uppercase tracking-wide text-text-secondary">{{ t('timing.history.title') }}</h3>
        <SbBadge v-if="syncError != null" :tone="syncErrorTone" size="sm">
          {{ t('timing.history.syncError', { ms: syncError.toFixed(1) }) }}
        </SbBadge>
      </div>
      <svg v-if="path('buffered_audio_ms')" viewBox="0 0 300 32" class="mt-2 h-16 w-full" preserveAspectRatio="none" role="img" :aria-label="t('timing.history.title')">
        <polyline :points="path('buffered_audio_ms')" fill="none" class="stroke-primary" stroke-width="1.5" vector-effect="non-scaling-stroke" />
        <polyline :points="path('playback_sync_error_ms')" fill="none" class="stroke-warning" stroke-width="1.5" vector-effect="non-scaling-stroke" />
      </svg>
      <p v-else class="mt-2 text-sm text-text-secondary">{{ t('timing.history.empty') }}</p>
      <p v-if="path('buffered_audio_ms')" class="mt-1 flex gap-4 text-xs text-text-secondary">
        <span><span class="mr-1 inline-block size-2 rounded-full bg-primary" />{{ t('timing.history.buffer') }}</span>
        <span><span class="mr-1 inline-block size-2 rounded-full bg-warning" />{{ t('timing.history.error') }}</span>
      </p>
    </section>

      </div>
    </details>
  </div>
</template>
