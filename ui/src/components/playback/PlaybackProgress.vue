<script setup lang="ts">
import { computed, toRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { usePlaybackProgress } from '@/composables/usePlaybackProgress'
import type { Device } from '@/api/types'

const props = defineProps<{
  device: Device
  slim?: boolean
  inline?: boolean
  /** Click or arrow keys move playback (the player can seek). */
  seekable?: boolean
  /** A command is on its way: no seeking until it lands. */
  disabled?: boolean
}>()

const emit = defineEmits<{ seek: [positionMs: number] }>()

const { t } = useI18n()
const deviceRef = toRef(props, 'device')
const {
  progressPct,
  elapsed,
  duration,
  maxSeekMs,
  effectiveMaxSec,
  elapsedText,
  durationText,
  hasProgress,
  isLive,
  playbackSpeed,
} = usePlaybackProgress(deviceRef)

/** Arrow keys step this many seconds. */
const STEP_S = 5

const seekMaxSec = computed(() => {
  if (maxSeekMs.value !== null && maxSeekMs.value > 0) return maxSeekMs.value / 1000
  return duration.value > 0 ? duration.value : 0
})

const canInteract = computed(() => Boolean(props.seekable) && !props.slim && seekMaxSec.value > 0)

const speedLabel = computed(() => {
  if (playbackSpeed.value === 1 || playbackSpeed.value <= 0) return null
  return `${Number(playbackSpeed.value.toFixed(2))}×`
})

const valueText = computed(() => {
  if (isLive.value && duration.value <= 0) return `${elapsedText.value} · ${t('transport.live')}`
  return `${elapsedText.value} / ${durationText.value}`
})

function seekTo(seconds: number) {
  if (props.disabled || seekMaxSec.value <= 0) return
  const clamped = Math.min(Math.max(seconds, 0), seekMaxSec.value)
  emit('seek', Math.round(clamped * 1000))
}

function onClick(e: MouseEvent) {
  e.stopPropagation()
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const spanSec = effectiveMaxSec.value > 0 ? effectiveMaxSec.value : seekMaxSec.value
  if (rect.width <= 0 || spanSec <= 0) return
  seekTo(((e.clientX - rect.left) / rect.width) * spanSec)
}

function onKeydown(e: KeyboardEvent) {
  const step = { ArrowRight: STEP_S, ArrowUp: STEP_S, ArrowLeft: -STEP_S, ArrowDown: -STEP_S }[e.key]
  if (step !== undefined) seekTo(elapsed.value + step)
  else if (e.key === 'Home') seekTo(0)
  else return
  e.preventDefault()
  e.stopPropagation()
}
</script>

<template>
  <div v-if="hasProgress && inline" data-progress-inline class="flex items-center gap-2">
    <div v-if="(isLive && duration <= 0) || speedLabel" class="flex shrink-0 items-center gap-1">
      <span
        v-if="isLive && duration <= 0"
        data-live-badge
        class="inline-flex items-center gap-1 rounded bg-error/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-error"
      >
        <span class="size-1.5 rounded-full bg-error animate-pulse" aria-hidden="true" />
        {{ t('transport.live') }}
      </span>
      <span
        v-if="speedLabel"
        data-speed-badge
        class="rounded bg-surface-elevated px-1.5 py-0.5 text-[10px] font-medium tabular-nums text-text-secondary"
        :aria-label="t('transport.playbackSpeed', { speed: speedLabel })"
      >
        {{ speedLabel }}
      </span>
    </div>
    <div class="min-w-16 flex-1">
      <div
        v-if="canInteract"
        data-seek
        role="slider"
        tabindex="0"
        class="group relative z-10 -my-1.5 cursor-pointer rounded-full py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        :class="disabled ? 'cursor-wait opacity-60' : ''"
        :aria-label="t('transport.position')"
        aria-valuemin="0"
        :aria-valuemax="Math.round(seekMaxSec)"
        :aria-valuenow="Math.round(elapsed)"
        :aria-valuetext="valueText"
        :aria-disabled="disabled ? 'true' : undefined"
        @click.stop="onClick"
        @keydown="onKeydown"
      >
        <div
          class="h-1 w-full overflow-hidden rounded-full transition-[height] group-hover:h-1.5"
          :style="{ backgroundColor: 'var(--color-surface-secondary, #e5e7eb)' }"
        >
          <div
            class="h-full rounded-full transition-[width] duration-1000 ease-linear"
            :style="{
              width: `${progressPct}%`,
              backgroundColor: 'var(--sb-progress-fill, var(--color-primary))',
            }"
          />
        </div>
      </div>
      <div
        v-else
        class="h-1 w-full overflow-hidden rounded-full"
        :style="{ backgroundColor: 'var(--color-surface-secondary, #e5e7eb)' }"
      >
        <div
          class="h-full rounded-full transition-[width] duration-1000 ease-linear"
          :style="{
            width: `${progressPct}%`,
            backgroundColor: isLive && duration <= 0
              ? 'color-mix(in srgb, var(--sb-progress-fill, var(--color-primary)) 65%, transparent)'
              : 'var(--sb-progress-fill, var(--color-primary))',
          }"
        />
      </div>
    </div>
    <span class="shrink-0 text-[11px] tabular-nums text-text-secondary">
      {{ duration > 0 ? `${elapsedText} / ${durationText}` : elapsedText }}
    </span>
  </div>
  <div v-else-if="hasProgress" class="flex flex-col gap-0.5">
    <!-- Seekable: a taller hit area around the thin bar -->
    <div
      v-if="canInteract"
      data-seek
      role="slider"
      tabindex="0"
      class="group relative z-10 -my-1.5 cursor-pointer rounded-full py-1.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      :class="disabled ? 'cursor-wait opacity-60' : ''"
      :aria-label="t('transport.position')"
      aria-valuemin="0"
      :aria-valuemax="Math.round(seekMaxSec)"
      :aria-valuenow="Math.round(elapsed)"
      :aria-valuetext="valueText"
      :aria-disabled="disabled ? 'true' : undefined"
      @click.stop="onClick"
      @keydown="onKeydown"
    >
      <div
        class="h-1 w-full overflow-hidden rounded-full transition-[height] group-hover:h-1.5"
        :style="{ backgroundColor: 'var(--color-surface-secondary, #e5e7eb)' }"
      >
        <div
          class="h-full rounded-full transition-[width] duration-1000 ease-linear"
          :style="{
            width: `${progressPct}%`,
            backgroundColor: 'var(--sb-progress-fill, var(--color-primary))',
          }"
        />
      </div>
    </div>
    <!-- Progress bar -->
    <div
      v-else
      class="w-full overflow-hidden rounded-full"
      :class="slim ? 'h-0.5' : 'h-1'"
      :style="{ backgroundColor: 'var(--color-surface-secondary, #e5e7eb)' }"
    >
      <div
        class="h-full rounded-full transition-[width] duration-1000 ease-linear"
        :style="{
          width: `${progressPct}%`,
          backgroundColor: isLive && duration <= 0
            ? 'color-mix(in srgb, var(--sb-progress-fill, var(--color-primary)) 65%, transparent)'
            : 'var(--sb-progress-fill, var(--color-primary))',
        }"
      />
    </div>
    <!-- Time labels & speed badge (hidden in slim mode) -->
    <div v-if="!slim" class="flex items-center justify-between gap-2">
      <div class="flex items-center gap-1.5">
        <span
          v-if="isLive && duration <= 0"
          data-live-badge
          class="inline-flex items-center gap-1 rounded bg-error/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-error"
        >
          <span class="size-1.5 rounded-full bg-error animate-pulse" aria-hidden="true" />
          {{ t('transport.live') }}
        </span>
        <span
          v-if="speedLabel"
          data-speed-badge
          class="rounded bg-surface-elevated px-1.5 py-0.5 text-[10px] font-medium tabular-nums text-text-secondary"
          :aria-label="t('transport.playbackSpeed', { speed: speedLabel })"
        >
          {{ speedLabel }}
        </span>
      </div>
      <span class="text-xs tabular-nums text-text-secondary">
        {{ duration > 0 ? `${elapsedText} / ${durationText}` : elapsedText }}
      </span>
    </div>
  </div>
</template>
