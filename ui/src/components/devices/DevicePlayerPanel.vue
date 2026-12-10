<script setup lang="ts">
import { computed, ref, toRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { useDeviceStore } from '@/stores/devices'
import { useBridgeStore } from '@/stores/bridge'
import { useNotificationStore } from '@/stores/notifications'
import { isDeviceConnected } from '@/utils/deviceStatus'
import { speakerName } from '@/utils/speakerName'
import { actionFailure, type ActionKind } from '@/utils/actionFailure'
import { deviceArtworkUrl } from '@/utils/deviceArtwork'
import VolumeSlider from '@/components/playback/VolumeSlider.vue'
import PlaybackProgress from '@/components/playback/PlaybackProgress.vue'
import ArtworkThumb from '@/components/playback/ArtworkThumb.vue'
import PairingPinNotice from './PairingPinNotice.vue'
import SyncChip from './chips/SyncChip.vue'
import SignalChip from './chips/SignalChip.vue'
import GroupChip from './chips/GroupChip.vue'
import LinkChip from './chips/LinkChip.vue'
import ServerChip from './chips/ServerChip.vue'
import StatusState from '@/components/StatusState.vue'
import BlockedHints from './chips/BlockedHints.vue'
import { SbBadge } from '@/kit'
import { technicalDetails } from '@/composables/useTechnicalDetails'
import { useArtworkAccent } from '@/composables/useArtworkAccent'
import { transferChip } from '@/utils/deviceChips'
import {
  Play,
  Pause,
  Square,
  SkipBack,
  SkipForward,
  Shuffle,
  Repeat,
  Repeat1,
} from 'lucide-vue-next'
import { queueControls, sendQueueCommand } from '@/utils/queueControls'
import { transport } from '@/api/playback'
import type { Device } from '@/api/types'

/**
 * A speaker's player block, shared by the device card and the expanded list
 * row: pairing PIN prompt, chips, native Sendspin now-playing with artwork,
 * two-row transport + seek controls, volume, and blocked/recovery hints.
 */
const props = withDefaults(
  defineProps<{
    device: Device
    volume?: boolean
    compact?: boolean
    layout?: 'stacked' | 'inline'
    /** Show secondary row chips (server, signal) in compact expanded panels. */
    showCompactMeta?: boolean
    /** Set false in expanded list rows so table-row chips are not repeated. */
    showChips?: boolean
  }>(),
  { volume: true, compact: false, layout: 'stacked', showCompactMeta: false, showChips: true },
)

defineSlots<{
  actions?: () => unknown
}>()

const { t, te } = useI18n()
const deviceStore = useDeviceStore()
const notifications = useNotificationStore()

const transportLoading = ref(false)
const displayName = computed(() => speakerName(props.device.name, props.device.bluetooth?.mac ?? props.device.id))
const connected = computed(() => isDeviceConnected(props.device))
const isStreaming = computed(() => props.device.playback.playing && props.device.audio.streaming)
const a2dpUnavailable = computed(() => props.device.health?.code === 'a2dp_unavailable')
const microphoneMode = computed(() => props.device.bluetooth?.profile_mode === 'microphone')

/** Track metadata strictly from native Sendspin metadata@v1 payload. */
const nowPlaying = computed(() => {
  const track = props.device.playback.track
  if (!track.title) return null
  return {
    title: track.title,
    artist: track.artist ?? null,
    album: track.album ?? null,
    year: track.year ?? null,
  }
})

const artworkUrl = computed(() => deviceArtworkUrl(props.device) ?? null)
const accentColor = useArtworkAccent(toRef(props, 'device'))
const playerAreaStyle = computed(() => {
  const color = accentColor.value
  if (!color) return undefined
  return {
    '--sb-player-accent': color,
    '--sb-progress-fill': 'color-mix(in srgb, var(--sb-player-accent) 70%, var(--color-primary))',
    backgroundImage:
      'linear-gradient(135deg, color-mix(in srgb, var(--sb-player-accent) 24%, var(--color-surface-secondary)) 0%, color-mix(in srgb, var(--sb-player-accent) 12%, var(--color-surface-secondary)) 55%, color-mix(in srgb, var(--sb-player-accent) 6%, var(--color-surface-secondary)) 100%)',
    borderColor: 'color-mix(in srgb, var(--sb-player-accent) 36%, transparent)',
  }
})

const multichannelLabel = computed(() => {
  const mc = props.device.audio.multichannel
  if (!mc) return null
  return mc.name || (mc.channels.length ? mc.channels.join('/') : mc.id)
})

const transfer = computed(() => transferChip(props.device))
const transferTitle = computed(() => {
  const chip = transfer.value
  if (!chip) return ''
  if (chip.ready) return t('device.chips.transfer.readyTitle')
  const key = `device.chips.transfer.reasons.${chip.reason}`
  return t('device.chips.transfer.notReadyTitle', { reason: te(key) ? t(key) : chip.reason.replace(/_/g, ' ') })
})

const supports = (command: string) => {
  const list = props.device.playback.supported_commands ?? []
  return list.length === 0 || list.includes(command)
}

async function run(action: () => Promise<unknown>, kind: ActionKind) {
  try {
    await action()
  } catch (e) {
    notifications.error(actionFailure(t, kind, speakerName(props.device.name), e))
  }
}

function onVolumeUpdate(level: number) {
  void run(() => deviceStore.setVolume(props.device.id, level), 'volume')
}

function onMuteUpdate(muted: boolean) {
  void run(() => deviceStore.setMute(props.device.id, muted), 'mute')
}

const bridge = useBridgeStore()
const queue = computed(() => queueControls(props.device))
const queueBusy = ref(false)
const canRelativeSeek = computed(() => queue.value.seekRelative.available || queue.value.seek.available)
const hasMediaControls = computed(
  () =>
    connected.value &&
    (!!nowPlaying.value || isStreaming.value || supports('play') || supports('pause')),
)
const shuffleLabel = computed(() => t(queue.value.shuffle.on ? 'transport.shuffleOn' : 'transport.shuffleOff'))
const repeatLabel = computed(() => t(`transport.repeat.${queue.value.repeat.mode}`))

function predict(kind: 'shuffle' | 'repeat', before: ReturnType<typeof queueControls>) {
  const live = bridge.deviceById(props.device.id)
  if (!live) return
  if (kind === 'shuffle' && before.shuffle.native) {
    live.playback.shuffle = !before.shuffle.on
  } else if (kind === 'repeat' && before.repeat.native) {
    live.playback.repeat_mode = ({ off: 'all', all: 'one', one: 'off' } as const)[before.repeat.mode]
  }
}

async function onQueue(kind: 'shuffle' | 'repeat' | 'seek' | 'seek_relative' | 'stop', value?: number) {
  if (queueBusy.value) return
  const before = queue.value
  queueBusy.value = true
  try {
    await sendQueueCommand(props.device, kind, value)
    if (kind === 'shuffle' || kind === 'repeat') predict(kind, before)
  } catch {
    notifications.error(t('transport.failed'))
  } finally {
    queueBusy.value = false
  }
}

async function onTransport(command: 'play' | 'pause' | 'stop' | 'previous' | 'next') {
  transportLoading.value = true
  try {
    await transport(props.device.id, command)
  } catch {
    notifications.error(t('transport.failed'))
  } finally {
    transportLoading.value = false
  }
}
</script>

<template>
  <template v-if="layout === 'inline'">
    <!-- Compact horizontal inline media & actions bar for expanded list rows -->
    <div
      v-if="hasMediaControls && compact"
      data-inline-media
      data-player-area
      :data-accent-color="accentColor ?? undefined"
      :style="playerAreaStyle"
      class="relative z-10 flex flex-col gap-1.5 rounded-(--radius-button) border bg-surface-card/70 px-2.5 py-1.5 transition-[background-image,border-color]"
      :class="accentColor ? '' : 'border-border/60'"
    >
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <ArtworkThumb
          v-if="nowPlaying"
          :url="artworkUrl"
          :alt="nowPlaying.title"
          size-class="size-9"
          icon-class="size-4"
        />
        <div class="min-w-0 flex-1">
          <template v-if="nowPlaying">
            <p class="truncate text-xs font-medium text-text-primary">{{ nowPlaying.title }}</p>
            <p v-if="nowPlaying.artist || nowPlaying.album" class="truncate text-[11px] text-text-secondary">
              <template v-if="nowPlaying.artist">{{ nowPlaying.artist }}</template>
              <template v-if="nowPlaying.artist && nowPlaying.album"> · </template>
              <template v-if="nowPlaying.album">
                {{ nowPlaying.album }}<template v-if="nowPlaying.year"> ({{ nowPlaying.year }})</template>
              </template>
            </p>
          </template>
          <p v-else class="truncate text-xs text-text-secondary">
            {{ t('device.context.nothingPlaying') }}
          </p>
        </div>

        <div
          class="flex shrink-0 items-center gap-0.5"
          role="group"
          :aria-label="t('transport.queue')"
        >
          <button
            v-if="queue.shuffle.available"
            type="button"
            data-queue="shuffle"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-secondary disabled:cursor-wait disabled:opacity-50"
            :class="queue.shuffle.on ? 'text-primary-text' : 'text-text-secondary hover:text-text-primary'"
            :aria-pressed="queue.shuffle.on ? 'true' : 'false'"
            :aria-label="shuffleLabel"
            :title="shuffleLabel"
            :disabled="queueBusy"
            @click.stop="onQueue('shuffle')"
          >
            <Shuffle class="size-3.5" aria-hidden="true" />
          </button>
          <button
            v-if="(isStreaming || nowPlaying) && supports('previous')"
            type="button"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary"
            :aria-label="t('transport.previous')"
            :disabled="transportLoading"
            @click.stop="onTransport('previous')"
          >
            <SkipBack class="size-3.5" aria-hidden="true" />
          </button>
          <button
            v-if="(isStreaming || nowPlaying) && canRelativeSeek"
            type="button"
            data-queue="seek-back"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
            :aria-label="t('transport.seekBackward10s')"
            :title="t('transport.seekBackward10s')"
            :disabled="queueBusy"
            @click.stop="onQueue('seek_relative', -10_000)"
          >
            -10
          </button>
          <button
            v-if="supports('pause') || supports('play')"
            type="button"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-fill text-on-primary transition-colors hover:bg-primary-dark disabled:opacity-50"
            :aria-label="isStreaming ? t('transport.pause') : t('transport.play')"
            :disabled="transportLoading"
            @click.stop="onTransport(isStreaming ? 'pause' : 'play')"
          >
            <Pause v-if="isStreaming" class="size-3.5" aria-hidden="true" />
            <Play v-else class="size-3.5" aria-hidden="true" />
          </button>
          <button
            v-if="(isStreaming || nowPlaying) && canRelativeSeek"
            type="button"
            data-queue="seek-forward"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
            :aria-label="t('transport.seekForward10s')"
            :title="t('transport.seekForward10s')"
            :disabled="queueBusy"
            @click.stop="onQueue('seek_relative', 10_000)"
          >
            +10
          </button>
          <button
            v-if="(isStreaming || nowPlaying) && supports('next')"
            type="button"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary"
            :aria-label="t('transport.next')"
            :disabled="transportLoading"
            @click.stop="onTransport('next')"
          >
            <SkipForward class="size-3.5" aria-hidden="true" />
          </button>
          <button
            v-if="queue.stop.available && (isStreaming || nowPlaying)"
            type="button"
            data-transport="stop"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary"
            :aria-label="t('transport.stop')"
            :disabled="transportLoading"
            @click.stop="onTransport('stop')"
          >
            <Square class="size-3" aria-hidden="true" />
          </button>
          <button
            v-if="queue.repeat.available"
            type="button"
            data-queue="repeat"
            class="inline-flex size-7 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-secondary disabled:cursor-wait disabled:opacity-50"
            :class="queue.repeat.mode !== 'off' ? 'text-primary-text' : 'text-text-secondary hover:text-text-primary'"
            :aria-pressed="queue.repeat.mode !== 'off' ? 'true' : 'false'"
            :aria-label="repeatLabel"
            :title="repeatLabel"
            :disabled="queueBusy"
            @click.stop="onQueue('repeat')"
          >
            <Repeat1 v-if="queue.repeat.mode === 'one'" class="size-3.5" aria-hidden="true" />
            <Repeat v-else class="size-3.5" aria-hidden="true" />
          </button>
        </div>

        <template v-if="$slots.actions">
          <span class="hidden h-5 w-px bg-border lg:block" aria-hidden="true" />
          <slot name="actions" />
        </template>
      </div>

      <PlaybackProgress
        v-if="isStreaming || nowPlaying"
        :device="device"
        :seekable="queue.seek.available"
        :disabled="queueBusy"
        inline
        @seek="onQueue('seek', $event)"
      />
    </div>
    <div v-else-if="compact && $slots.actions" class="relative z-10 flex flex-wrap items-center gap-1.5">
      <slot name="actions" />
    </div>

    <PairingPinNotice :device="device" :compact="compact" />

    <!-- Compact metadata chips strip -->
    <div class="relative z-10 flex min-w-0 flex-wrap items-center gap-1.5 empty:hidden">
      <template v-if="showChips">
        <LinkChip :device="device" />
        <StatusState kind="bluetooth" :status="device.links.bluetooth" only-if-not-ok />
        <StatusState kind="audio_link" :status="device.links.audio_link" only-if-not-ok />
        <GroupChip :device="device" />
        <ServerChip :device="device" />
        <SyncChip :device="device" />
        <SignalChip :device="device" />
      </template>
      <template v-else-if="showCompactMeta">
        <ServerChip :device="device" />
        <SignalChip :device="device" />
      </template>
      <SbBadge v-if="multichannelLabel" data-chip="multichannel" size="sm" tone="info">
        {{ t('device.multichannel', { value: multichannelLabel }) }}
      </SbBadge>
      <SbBadge v-if="device.bluetooth?.microphone_available" data-chip="microphone" size="sm" tone="info">
        {{ t('device.microphone') }}
      </SbBadge>
      <span v-if="technicalDetails && transfer" data-chip="transfer" class="inline-flex" :title="transferTitle">
        <SbBadge :tone="transfer.tone" size="sm">
          {{ transfer.ready ? t('device.chips.transfer.ready') : t('device.chips.transfer.notReady') }}
        </SbBadge>
      </span>
    </div>
  </template>

  <template v-else>
    <PairingPinNotice :device="device" :compact="compact" />

    <!-- Unified status & group chips (no duplicates; expanded list row shows only non-row extras) -->
    <div class="relative z-10 flex min-w-0 flex-wrap items-center gap-1.5 empty:hidden">
      <template v-if="showChips">
        <LinkChip :device="device" />
        <StatusState kind="bluetooth" :status="device.links.bluetooth" only-if-not-ok />
        <StatusState kind="audio_link" :status="device.links.audio_link" only-if-not-ok />
        <GroupChip :device="device" />
        <ServerChip :device="device" />
        <SyncChip :device="device" />
        <SignalChip :device="device" />
      </template>
      <template v-else-if="showCompactMeta">
        <ServerChip :device="device" />
        <SignalChip :device="device" />
      </template>
      <SbBadge v-if="multichannelLabel" data-chip="multichannel" size="sm" tone="info">
        {{ t('device.multichannel', { value: multichannelLabel }) }}
      </SbBadge>
      <SbBadge v-if="device.bluetooth?.microphone_available" data-chip="microphone" size="sm" tone="info">
        {{ t('device.microphone') }}
      </SbBadge>
      <span v-if="technicalDetails && transfer" data-chip="transfer" class="inline-flex" :title="transferTitle">
        <SbBadge :tone="transfer.tone" size="sm">
          {{ transfer.ready ? t('device.chips.transfer.ready') : t('device.chips.transfer.notReady') }}
        </SbBadge>
      </span>
    </div>

    <!-- Compact single-row now playing -->
    <div
      v-if="hasMediaControls && compact"
      data-player-area
      :data-accent-color="accentColor ?? undefined"
      :style="playerAreaStyle"
      class="relative z-10 flex flex-col gap-1.5 rounded-(--radius-button) border bg-surface-secondary px-2.5 py-2 transition-[background-image,border-color]"
      :class="accentColor ? '' : 'border-transparent'"
    >
    <div class="flex items-center gap-2.5">
      <ArtworkThumb
        v-if="nowPlaying"
        :url="artworkUrl"
        :alt="nowPlaying.title"
        size-class="size-8"
        icon-class="size-4"
      />
      <div class="min-w-0 flex-1">
        <template v-if="nowPlaying">
          <p class="truncate text-sm font-medium text-text-primary">{{ nowPlaying.title }}</p>
          <p v-if="nowPlaying.artist" class="truncate text-xs text-text-secondary">{{ nowPlaying.artist }}</p>
        </template>
        <p v-else class="truncate text-sm text-text-secondary">
          {{ t('device.context.nothingPlaying') }}
        </p>
      </div>
      <button
        v-if="supports('pause') || supports('play')"
        type="button"
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-fill text-on-primary transition-colors hover:bg-primary-dark disabled:opacity-50"
        :aria-label="isStreaming ? t('transport.pause') : t('transport.play')"
        :disabled="transportLoading"
        @click.stop="onTransport(isStreaming ? 'pause' : 'play')"
      >
        <Pause v-if="isStreaming" class="size-4" aria-hidden="true" />
        <Play v-else class="size-4" aria-hidden="true" />
      </button>
    </div>
    <PlaybackProgress v-if="isStreaming || nowPlaying" :device="device" slim />
  </div>

  <!-- Comfortable two-row ergonomic media block -->
  <div
    v-else-if="hasMediaControls"
    data-player-area
    :data-accent-color="accentColor ?? undefined"
    :style="playerAreaStyle"
    class="relative z-10 flex flex-col gap-2 rounded-(--radius-button) border bg-surface-secondary p-2.5 transition-[background-image,border-color]"
    :class="accentColor ? '' : 'border-transparent'"
  >
    <!-- Row 1: Artwork + full-width track metadata (or idle prompt + Play button) -->
    <div class="flex items-center gap-3">
      <ArtworkThumb
        v-if="nowPlaying"
        :url="artworkUrl"
        :alt="nowPlaying.title"
        size-class="size-11"
        icon-class="size-4"
      />
      <div class="min-w-0 flex-1">
        <template v-if="nowPlaying">
          <p class="truncate text-sm font-medium text-text-primary">{{ nowPlaying.title }}</p>
          <p v-if="nowPlaying.artist" class="truncate text-xs text-text-secondary">{{ nowPlaying.artist }}</p>
          <p v-if="nowPlaying.album" class="truncate text-[11px] text-text-tertiary">
            {{ nowPlaying.album }}<template v-if="nowPlaying.year"> ({{ nowPlaying.year }})</template>
          </p>
        </template>
        <p v-else class="truncate text-sm text-text-secondary">
          {{ t('device.context.nothingPlaying') }}
        </p>
      </div>
      <button
        v-if="!nowPlaying && !isStreaming && (supports('pause') || supports('play'))"
        type="button"
        class="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-fill text-on-primary transition-colors hover:bg-primary-dark disabled:opacity-50"
        :aria-label="t('transport.play')"
        :disabled="transportLoading"
        @click.stop="onTransport('play')"
      >
        <Play class="size-4" aria-hidden="true" />
      </button>
    </div>

    <!-- Row 2: Full transport & queue bar -->
    <div
      v-if="nowPlaying || isStreaming || queue.any"
      class="flex items-center justify-between gap-1"
      role="group"
      :aria-label="t('transport.queue')"
    >
      <button
        v-if="queue.shuffle.available"
        type="button"
        data-queue="shuffle"
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-card disabled:cursor-wait disabled:opacity-50"
        :class="queue.shuffle.on ? 'text-primary-text' : 'text-text-secondary hover:text-text-primary'"
        :aria-pressed="queue.shuffle.on ? 'true' : 'false'"
        :aria-label="shuffleLabel"
        :title="shuffleLabel"
        :disabled="queueBusy"
        @click.stop="onQueue('shuffle')"
      >
        <Shuffle class="size-4" aria-hidden="true" />
      </button>
      <span v-else class="size-8 shrink-0" aria-hidden="true" />

      <div class="flex items-center gap-0.5">
        <button
          v-if="(isStreaming || nowPlaying) && supports('previous')"
          type="button"
          class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary"
          :aria-label="t('transport.previous')"
          :disabled="transportLoading"
          @click.stop="onTransport('previous')"
        >
          <SkipBack class="size-4" aria-hidden="true" />
        </button>
        <button
          v-if="(isStreaming || nowPlaying) && canRelativeSeek"
          type="button"
          data-queue="seek-back"
          class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary disabled:opacity-50"
          :aria-label="t('transport.seekBackward10s')"
          :title="t('transport.seekBackward10s')"
          :disabled="queueBusy"
          @click.stop="onQueue('seek_relative', -10_000)"
        >
          -10
        </button>
        <button
          v-if="supports('pause') || supports('play')"
          type="button"
          class="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-fill text-on-primary transition-colors hover:bg-primary-dark disabled:opacity-50"
          :aria-label="isStreaming ? t('transport.pause') : t('transport.play')"
          :disabled="transportLoading"
          @click.stop="onTransport(isStreaming ? 'pause' : 'play')"
        >
          <Pause v-if="isStreaming" class="size-4" aria-hidden="true" />
          <Play v-else class="size-4" aria-hidden="true" />
        </button>
        <button
          v-if="(isStreaming || nowPlaying) && canRelativeSeek"
          type="button"
          data-queue="seek-forward"
          class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary disabled:opacity-50"
          :aria-label="t('transport.seekForward10s')"
          :title="t('transport.seekForward10s')"
          :disabled="queueBusy"
          @click.stop="onQueue('seek_relative', 10_000)"
        >
          +10
        </button>
        <button
          v-if="(isStreaming || nowPlaying) && supports('next')"
          type="button"
          class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary"
          :aria-label="t('transport.next')"
          :disabled="transportLoading"
          @click.stop="onTransport('next')"
        >
          <SkipForward class="size-4" aria-hidden="true" />
        </button>
        <button
          v-if="queue.stop.available && (isStreaming || nowPlaying)"
          type="button"
          data-transport="stop"
          class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary"
          :aria-label="t('transport.stop')"
          :disabled="transportLoading"
          @click.stop="onTransport('stop')"
        >
          <Square class="size-3.5" aria-hidden="true" />
        </button>
      </div>

      <button
        v-if="queue.repeat.available"
        type="button"
        data-queue="repeat"
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-card disabled:cursor-wait disabled:opacity-50"
        :class="queue.repeat.mode !== 'off' ? 'text-primary-text' : 'text-text-secondary hover:text-text-primary'"
        :aria-pressed="queue.repeat.mode !== 'off' ? 'true' : 'false'"
        :aria-label="repeatLabel"
        :title="repeatLabel"
        :disabled="queueBusy"
        @click.stop="onQueue('repeat')"
      >
        <Repeat1 v-if="queue.repeat.mode === 'one'" class="size-4" aria-hidden="true" />
        <Repeat v-else class="size-4" aria-hidden="true" />
      </button>
      <span v-else class="size-8 shrink-0" aria-hidden="true" />
    </div>

      <!-- Row 3: Full-width seekable progress bar -->
      <PlaybackProgress
        v-if="isStreaming || nowPlaying"
        :device="device"
        :seekable="queue.seek.available"
        :disabled="queueBusy"
        @seek="onQueue('seek', $event)"
      />
    </div>
  </template>

  <VolumeSlider
    v-if="volume && connected"
    class="relative z-10"
    :mac="device.bluetooth?.mac ?? device.id"
    :name="displayName"
    :volume="device.audio.volume"
    :muted="device.audio.muted"
    :disabled="!device.audio.has_sink"
    @update:volume="onVolumeUpdate"
    @update:muted="onMuteUpdate"
  />

  <p v-if="microphoneMode" class="relative z-10 text-xs font-medium text-warning-text">
    {{ t('device.microphoneMode') }}
  </p>

  <BlockedHints :device="device" class="relative z-10" />

  <div
    v-if="a2dpUnavailable"
    class="relative z-10 rounded-lg border border-warning-border bg-warning-soft"
    :class="compact ? 'p-2 text-xs' : 'p-3 text-sm'"
  >
    <p class="font-medium text-text-primary">{{ t('device.a2dpUnavailable') }}</p>
    <p class="mt-1 text-text-secondary">{{ t('device.a2dpUnavailableHint') }}</p>
    <button
      type="button"
      class="mt-2 rounded-md border border-border bg-surface-card px-3 py-1.5 font-medium text-text-primary hover:bg-surface-secondary"
      @click.stop="run(() => deviceStore.retryA2dpProfile(device.id), 'reconnect')"
    >
      {{ t('device.retryA2dp') }}
    </button>
  </div>

  <slot v-if="layout !== 'inline' && $slots.actions" name="actions" />
</template>
