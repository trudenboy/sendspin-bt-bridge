<script setup lang="ts">
import { computed, ref } from 'vue'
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
import { transferChip } from '@/utils/deviceChips'
import {
  Play,
  Pause,
  Square,
  SkipBack,
  SkipForward,
  RotateCcw,
  RotateCw,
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
 * full transport + seek controls, volume, and blocked/recovery hints.
 */
const props = withDefaults(
  defineProps<{
    device: Device
    volume?: boolean
    compact?: boolean
  }>(),
  { volume: true, compact: false },
)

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
const showQueueRow = computed(
  () =>
    connected.value &&
    (isStreaming.value || (!!nowPlaying.value && (queue.value.any || queue.value.seek.available || canRelativeSeek.value))),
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
  <PairingPinNotice :device="device" :compact="compact" />

  <!-- Where it plays through, its group, sync and signal -->
  <div class="relative z-10 flex min-w-0 flex-wrap items-center gap-1.5 empty:hidden">
    <LinkChip :device="device" />
    <StatusState kind="bluetooth" :status="device.links.bluetooth" only-if-not-ok />
    <StatusState kind="audio_link" :status="device.links.audio_link" only-if-not-ok />
    <GroupChip :device="device" />
    <ServerChip :device="device" />
    <SyncChip :device="device" />
    <SignalChip :device="device" />
    <SbBadge v-if="multichannelLabel" data-chip="multichannel" size="sm" tone="info">
      {{ t('device.multichannel', { value: multichannelLabel }) }}
    </SbBadge>
    <span v-if="technicalDetails && transfer" data-chip="transfer" class="inline-flex" :title="transferTitle">
      <SbBadge :tone="transfer.tone" size="sm">
        {{ transfer.ready ? t('device.chips.transfer.ready') : t('device.chips.transfer.notReady') }}
      </SbBadge>
    </span>
  </div>

  <!-- Now playing (or idle play trigger) with Sendspin transport controls -->
  <div
    v-if="connected && (nowPlaying || supports('play') || supports('pause'))"
    class="relative z-10 flex items-center gap-2.5 rounded-(--radius-button) bg-surface-secondary px-3 py-2"
  >
    <ArtworkThumb
      v-if="nowPlaying"
      :url="artworkUrl"
      :alt="nowPlaying.title"
      :size-class="compact ? 'size-8' : 'size-10'"
      icon-class="size-4"
    />
    <div class="min-w-0 flex-1">
      <template v-if="nowPlaying">
        <p class="truncate text-sm font-medium text-text-primary">{{ nowPlaying.title }}</p>
        <p v-if="nowPlaying.artist" class="truncate text-xs text-text-secondary">{{ nowPlaying.artist }}</p>
        <p v-if="!compact && nowPlaying.album" class="truncate text-[11px] text-text-tertiary">
          {{ nowPlaying.album }}<template v-if="nowPlaying.year"> ({{ nowPlaying.year }})</template>
        </p>
      </template>
      <p v-else class="truncate text-sm text-text-secondary">
        {{ t('device.context.nothingPlaying') }}
      </p>
    </div>

    <div class="flex shrink-0 items-center gap-1">
      <button
        v-if="!compact && (isStreaming || nowPlaying) && supports('previous')"
        type="button"
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary"
        :aria-label="t('transport.previous')"
        :disabled="transportLoading"
        @click.stop="onTransport('previous')"
      >
        <SkipBack class="size-4" aria-hidden="true" />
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
        v-if="!compact && queue.stop.available && (isStreaming || nowPlaying)"
        type="button"
        data-transport="stop"
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary"
        :aria-label="t('transport.stop')"
        :disabled="transportLoading"
        @click.stop="onTransport('stop')"
      >
        <Square class="size-3.5" aria-hidden="true" />
      </button>
      <button
        v-if="!compact && (isStreaming || nowPlaying) && supports('next')"
        type="button"
        class="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-card hover:text-text-primary"
        :aria-label="t('transport.next')"
        :disabled="transportLoading"
        @click.stop="onTransport('next')"
      >
        <SkipForward class="size-4" aria-hidden="true" />
      </button>
    </div>
  </div>

  <!-- Shuffle, seek (-10s / progress / +10s), repeat -->
  <div
    v-if="showQueueRow"
    class="relative z-10 flex items-center gap-1.5 empty:hidden"
    role="group"
    :aria-label="t('transport.queue')"
  >
    <button
      v-if="queue.shuffle.available"
      type="button"
      data-queue="shuffle"
      class="inline-flex size-8 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-secondary disabled:cursor-wait disabled:opacity-50"
      :class="queue.shuffle.on ? 'text-primary-text' : 'text-text-secondary hover:text-text-primary'"
      :aria-pressed="queue.shuffle.on ? 'true' : 'false'"
      :aria-label="shuffleLabel"
      :title="shuffleLabel"
      :disabled="queueBusy"
      @click.stop="onQueue('shuffle')"
    >
      <Shuffle class="size-4" aria-hidden="true" />
    </button>
    <button
      v-if="!compact && canRelativeSeek"
      type="button"
      data-queue="seek-back"
      class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
      :aria-label="t('transport.seekBackward10s')"
      :title="t('transport.seekBackward10s')"
      :disabled="queueBusy"
      @click.stop="onQueue('seek_relative', -10_000)"
    >
      <RotateCcw class="size-3.5" aria-hidden="true" />
    </button>
    <PlaybackProgress
      v-if="isStreaming || nowPlaying"
      :device="device"
      :slim="compact"
      class="min-w-0 flex-1"
      :seekable="!compact && queue.seek.available"
      :disabled="queueBusy"
      @seek="onQueue('seek', $event)"
    />
    <span v-else class="flex-1" />
    <button
      v-if="!compact && canRelativeSeek"
      type="button"
      data-queue="seek-forward"
      class="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
      :aria-label="t('transport.seekForward10s')"
      :title="t('transport.seekForward10s')"
      :disabled="queueBusy"
      @click.stop="onQueue('seek_relative', 10_000)"
    >
      <RotateCw class="size-3.5" aria-hidden="true" />
    </button>
    <button
      v-if="queue.repeat.available"
      type="button"
      data-queue="repeat"
      class="inline-flex size-8 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-secondary disabled:cursor-wait disabled:opacity-50"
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
  </div>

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

  <div v-if="device.bluetooth?.microphone_available" class="relative z-10 flex flex-wrap items-center gap-1.5">
    <SbBadge size="sm" tone="info">{{ t('device.microphone') }}</SbBadge>
  </div>

  <p v-if="microphoneMode" class="relative z-10 text-xs font-medium text-warning-text">
    {{ t('device.microphoneMode') }}
  </p>

  <BlockedHints :device="device" class="relative z-10" />

  <div v-if="a2dpUnavailable" class="relative z-10 rounded-lg border border-warning-border bg-warning-soft p-3 text-sm">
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
</template>
