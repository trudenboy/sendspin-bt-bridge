<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ExternalLink, LogOut, Shuffle, Volume2, VolumeX } from 'lucide-vue-next'
import SpeakerMultipleIcon from '@/components/icons/SpeakerMultipleIcon.vue'
import { SbBadge } from '@/kit'
import { useBridgeStore } from '@/stores/bridge'
import { useNotificationStore } from '@/stores/notifications'
import { groupChip } from '@/utils/deviceChips'
import { queueControls, sendQueueCommand } from '@/utils/queueControls'
import { setGroupVolume, transport } from '@/api/playback'
import { openExternal } from '@/utils/safeUrl'
import type { Device } from '@/api/types'

/**
 * The speaker's Sendspin/MA group chip.
 * When native Sendspin group controls (group volume/mute or `switch`) exist,
 * opens an interactive group popover; otherwise opens the group's settings URL
 * when available.
 */
const props = defineProps<{ device: Device }>()
const { t } = useI18n()
const bridge = useBridgeStore()
const notifications = useNotificationStore()

const open = ref(false)
const busy = ref(false)
const root = ref<HTMLElement | null>(null)

const controls = computed(() => queueControls(props.device))
const chip = computed(() => {
  const base = groupChip(
    props.device,
    bridge.groups,
    bridge.devices,
    bridge.bridge?.ma_web_url ?? null,
    bridge.bridge?.ma_addon_slug ?? null,
  )
  if (base) return base
  const gid = props.device.playback.group?.id
  if (gid && controls.value.switchGroup.available) {
    const name = props.device.playback.group?.name
    return { id: gid, label: name || `#${gid.slice(-4)}`, external: 0, url: null }
  }
  return null
})
const hasNativeGroupControls = computed(
  () =>
    controls.value.switchGroup.available ||
    (controls.value.groupVolume.available &&
      (controls.value.groupVolume.level !== null || controls.value.groupVolume.supported)),
)

const title = computed(() => {
  if (!chip.value) return ''
  const lines = [t('device.chips.group.title', { name: chip.value.label }), chip.value.id]
  if (chip.value.external) lines.push(t('device.chips.group.external', { n: chip.value.external }))
  return lines.join('\n')
})

const openLabel = computed(() => {
  if (!chip.value) return ''
  const visible = chip.value.external ? `${chip.value.label} +${chip.value.external}` : chip.value.label
  return `${visible} — ${t('device.chips.group.openAction')}`
})

function onClick() {
  if (hasNativeGroupControls.value) {
    open.value = !open.value
    return
  }
  openExternal(chip.value?.url)
}

async function onGroupVolume(event: Event) {
  const id = props.device.playback.group?.id
  if (!id) return
  const volume = Number((event.target as HTMLInputElement).value)
  busy.value = true
  try {
    await setGroupVolume(id, volume)
  } catch {
    notifications.error(t('transport.failed'))
  } finally {
    busy.value = false
  }
}

async function onToggleGroupMute() {
  busy.value = true
  try {
    await transport(props.device.id, 'mute', !controls.value.groupVolume.muted)
  } catch {
    notifications.error(t('transport.failed'))
  } finally {
    busy.value = false
  }
}

async function onSwitchGroup() {
  busy.value = true
  try {
    await sendQueueCommand(props.device, 'switch')
    open.value = false
  } catch {
    notifications.error(t('transport.failed'))
  } finally {
    busy.value = false
  }
}

async function onLeaveGroup() {
  busy.value = true
  try {
    await transport(props.device.id, 'leave_group')
    open.value = false
  } catch {
    notifications.error(t('transport.failed'))
  } finally {
    busy.value = false
  }
}

function handleOutsideClick(e: MouseEvent) {
  if (open.value && root.value && !root.value.contains(e.target as Node)) {
    open.value = false
  }
}

onMounted(() => document.addEventListener('click', handleOutsideClick))
onBeforeUnmount(() => document.removeEventListener('click', handleOutsideClick))
</script>

<template>
  <div v-if="chip" ref="root" class="relative inline-flex max-w-full">
    <button
      v-if="chip.url || hasNativeGroupControls"
      type="button"
      data-chip="group"
      class="inline-flex max-w-full rounded-(--radius-badge)"
      :title="title"
      :aria-label="hasNativeGroupControls ? chip.label : openLabel"
      :aria-expanded="hasNativeGroupControls ? (open ? 'true' : 'false') : undefined"
      @click.stop="onClick"
    >
      <SbBadge tone="neutral" size="sm" class="max-w-full hover:brightness-95">
        <SpeakerMultipleIcon class="size-3 shrink-0" aria-hidden="true" />
        <span class="min-w-0 truncate">{{ chip.label }}</span>
        <span v-if="chip.external" class="tabular-nums">+{{ chip.external }}</span>
      </SbBadge>
    </button>
    <span v-else data-chip="group" class="inline-flex max-w-full" :title="title">
      <SbBadge tone="neutral" size="sm" class="max-w-full">
        <SpeakerMultipleIcon class="size-3 shrink-0" aria-hidden="true" />
        <span class="min-w-0 truncate">{{ chip.label }}</span>
        <span v-if="chip.external" class="tabular-nums">+{{ chip.external }}</span>
      </SbBadge>
    </span>

    <div
      v-if="open && hasNativeGroupControls"
      data-group-popover
      class="absolute left-0 top-full z-30 mt-1.5 w-60 rounded-(--radius-card) border border-border bg-surface-card p-3 shadow-lg"
      @click.stop
    >
      <div class="mb-2 flex items-center justify-between gap-2">
        <span class="truncate text-xs font-semibold text-text-primary">{{ chip.label }}</span>
        <button
          v-if="chip.url"
          type="button"
          class="inline-flex size-6 shrink-0 items-center justify-center rounded text-text-secondary hover:bg-surface-secondary hover:text-text-primary"
          :aria-label="openLabel"
          @click.stop="openExternal(chip.url)"
        >
          <ExternalLink class="size-3.5" aria-hidden="true" />
        </button>
      </div>

      <div
        v-if="controls.groupVolume.level !== null || controls.groupVolume.supported"
        class="mb-2 flex items-center gap-2"
      >
        <button
          type="button"
          class="inline-flex size-7 shrink-0 items-center justify-center rounded text-text-secondary hover:bg-surface-secondary hover:text-text-primary"
          :aria-label="controls.groupVolume.muted ? t('transport.groupUnmute') : t('transport.groupMute')"
          :disabled="busy"
          @click.stop="onToggleGroupMute"
        >
          <VolumeX v-if="controls.groupVolume.muted" class="size-4 text-warning-text" aria-hidden="true" />
          <Volume2 v-else class="size-4" aria-hidden="true" />
        </button>
        <input
          type="range"
          min="0"
          max="100"
          class="h-1.5 min-w-0 flex-1 cursor-pointer accent-primary"
          :aria-label="t('transport.groupVolume')"
          :value="controls.groupVolume.level ?? 50"
          :disabled="busy"
          @change.stop="onGroupVolume"
        />
        <span class="w-8 text-right text-xs tabular-nums text-text-secondary">
          {{ controls.groupVolume.level ?? '—' }}%
        </span>
      </div>

      <div v-if="controls.switchGroup.available || props.device.playback.group?.id" class="flex flex-col gap-1.5">
        <button
          v-if="controls.switchGroup.available"
          type="button"
          data-switch-group
          class="inline-flex w-full items-center justify-center gap-1.5 rounded-(--radius-button) border border-border bg-surface-secondary px-2.5 py-1.5 text-xs font-medium text-text-primary transition-colors hover:bg-surface-elevated disabled:opacity-50"
          :disabled="busy"
          @click.stop="onSwitchGroup"
        >
          <Shuffle class="size-3.5" aria-hidden="true" />
          {{ t('transport.switchGroup') }}
        </button>
        <button
          v-if="props.device.playback.group?.id"
          type="button"
          data-group-leave
          class="inline-flex w-full items-center justify-center gap-1.5 rounded-(--radius-button) border border-border bg-surface-secondary px-2.5 py-1.5 text-xs font-medium text-text-secondary transition-colors hover:bg-surface-elevated hover:text-text-primary disabled:opacity-50"
          :disabled="busy"
          @click.stop="onLeaveGroup"
        >
          <LogOut class="size-3.5" aria-hidden="true" />
          {{ t('device.chips.group.leave') }}
        </button>
      </div>
    </div>
  </div>
</template>
