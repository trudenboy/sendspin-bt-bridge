<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useNotificationStore } from '@/stores/notifications'
import { useDeviceStore, type DisabledPlayer } from '@/stores/devices'
import { useDisabledPlayerActions } from '@/composables/useDisabledPlayerActions'
import { SbSlider } from '@/kit'
import { setVolume, setDevicePlayback } from '@/api/playback'
import { reconnectDevice } from '@/api/devices'
import { confirmAction } from '@/composables/useActionPolicy'
import { useReversibleActions } from '@/composables/useReversibleActions'
import { bulkEligible, type BulkAction } from '@/utils/bulkActions'
import { speakerName } from '@/utils/speakerName'
import { canDo } from '@/utils/supportedActions'
import { canMute, canPause } from '@/utils/bulkActions'
import {
  VolumeX,
  PauseCircle,
  RefreshCw,
  Moon,
  PowerOff,
  LogOut,
  Power,
  Trash2,
} from 'lucide-vue-next'
import type { Device } from '@/api/types'

const props = withDefaults(
  defineProps<{
    devices: Device[]
    total: number
    selectedCount: number
    allSelected: boolean
    someSelected: boolean
    selectedDevices: Device[]
    /** Selected ids (running and disabled players). */
    selectedNames: string[]
    /** Selected disabled players: only Enable and Remove apply to them. */
    selectedDisabled?: DisabledPlayer[]
  }>(),
  { selectedDisabled: () => [] },
)

const emit = defineEmits<{
  toggleAll: []
}>()

const { t } = useI18n()
const notifications = useNotificationStore()
const deviceStore = useDeviceStore()

const groupVolume = ref(50)
const actionLoading = ref(false)
let debounceTimer: ReturnType<typeof setTimeout> | null = null

const averageVolume = computed(() => {
  if (props.selectedDevices.length === 0) return 50
  const sum = props.selectedDevices.reduce((acc, d) => acc + d.audio.volume, 0)
  return Math.round(sum / props.selectedDevices.length)
})

watch(
  () => props.selectedNames.join(','),
  () => {
    groupVolume.value = averageVolume.value
  },
)

function onGroupVolumeChange(vol: number) {
  groupVolume.value = vol
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    applyGroupVolume(vol)
  }, 300)
}

async function applyGroupVolume(vol: number) {
  await Promise.allSettled(props.selectedDevices.map((d) => setVolume(d.id, vol)))
}

const disabledActions = useDisabledPlayerActions()
const busy = computed(() => actionLoading.value || disabledActions.busy.value)

const nameOf = (d: Device) => speakerName(d.name, d.bluetooth?.mac ?? d.id)

/** Run one command on each target and name every speaker it failed for in one toast. */
async function runEach(targets: Device[], label: string, run: (id: string) => Promise<unknown>) {
  if (!targets.length) return
  actionLoading.value = true
  try {
    const results = await Promise.allSettled(targets.map((d) => run(d.id)))
    const failed = targets.filter((_, i) => results[i]!.status === 'rejected').map(nameOf)
    if (failed.length) notifications.error(t('devices.bulk.failed', { action: label, names: failed.join(', ') }))
  } finally {
    actionLoading.value = false
  }
}

const reconnectable = computed(() => props.selectedDevices.filter((d) => canDo(d, 'reconnect')))
/* Only speakers that can take the command: the bridge answers 409 for the rest. */
const mutable = computed(() => props.selectedDevices.filter(canMute))
const pausable = computed(() => props.selectedDevices.filter(canPause))

const reversible = useReversibleActions()

/** Reversible actions run at once on every target that takes them; one toast offers Undo for those. */
async function runUndoable(
  targets: Device[],
  label: string,
  run: (t: { id: string; name: string }[], onFailed: (names: string[]) => void) => Promise<unknown>,
) {
  if (!targets.length) return
  actionLoading.value = true
  try {
    await run(targets.map((d) => ({ id: d.id, name: nameOf(d) })), (names) =>
      notifications.error(t('devices.bulk.failed', { action: label, names: names.join(', ') })),
    )
  } finally {
    actionLoading.value = false
  }
}

function onMuteAll() {
  return runUndoable(mutable.value, t('devices.muteAll'), reversible.muteAll)
}

function onPauseAll() {
  return runEach(pausable.value, t('devices.pauseAll'), (id) => setDevicePlayback(id, 'pause'))
}

function onReconnectAll() {
  return runEach(reconnectable.value, t('devices.reconnectAll'), (id) => reconnectDevice(id))
}

/* Power save, standby and hand-over: only for the selected devices that can take them. */
const BULK: { action: BulkAction; icon: typeof Moon; confirm: boolean }[] = [
  { action: 'power_save', icon: Moon, confirm: false },
  { action: 'standby', icon: PowerOff, confirm: true },
  { action: 'release', icon: LogOut, confirm: true },
]

const eligible = computed(() =>
  Object.fromEntries(
    BULK.map(({ action }) => [action, props.selectedDevices.filter((d) => bulkEligible(d, action))]),
  ) as Record<BulkAction, Device[]>,
)

const bulkButtons = computed(() => BULK.filter(({ action }) => eligible.value[action].length > 0))

function runOne(action: BulkAction, id: string): Promise<unknown> {
  if (action === 'power_save') return deviceStore.setPowerSave(id, true)
  if (action === 'standby') return deviceStore.standby(id)
  return deviceStore.release(id, true)
}

async function onBulk(action: BulkAction, ask: boolean) {
  const targets = eligible.value[action]
  if (!targets.length) return
  if (ask) {
    const names = targets.map(nameOf).join(', ')
    const consequences =
      action === 'standby'
        ? [t('consequence.disconnects', { names }), t('consequence.stopsPlayback', { names }), t('consequence.wakeFromMenu')]
        : [t('consequence.noReconnect', { names })]
    const ok = await confirmAction(action === 'standby' ? 'devices.standbyMany' : 'devices.releaseMany', {
      title: t(`devices.bulk.${action}.confirmTitle`, { count: targets.length }),
      consequences,
      confirmLabel: t(`devices.bulk.${action}.label`),
    })
    if (!ok) return
  }
  if (action === 'power_save') return runUndoable(targets, t('devices.bulk.power_save.label'), reversible.powerSaveAll)
  await runEach(targets, t(`devices.bulk.${action}.label`), (id) => runOne(action, id))
}

const selectionLabel = computed(() => {
  if (props.selectedCount === 0) return t('devices.noneSelected')
  return t('devices.selected', {
    count: props.selectedCount,
    total: props.total,
  })
})

const checkboxRef = ref<HTMLInputElement | null>(null)

watch(
  () => props.someSelected,
  (indeterminate) => {
    if (checkboxRef.value) {
      checkboxRef.value.indeterminate = indeterminate
    }
  },
  { flush: 'post' },
)
</script>

<template>
  <div class="mb-4 rounded-lg border border-border bg-surface-card p-3">
    <!-- Row 1: Selection -->
    <div class="flex items-center gap-3">
      <label class="flex cursor-pointer items-center gap-2">
        <input
          ref="checkboxRef"
          type="checkbox"
          :checked="allSelected"
          class="h-4 w-4 cursor-pointer rounded border-border-strong text-primary-text accent-primary"
          :aria-label="t('devices.selectAll')"
          @change="emit('toggleAll')"
        />
        <span class="text-sm text-text-secondary">
          {{ selectionLabel }}
        </span>
      </label>
    </div>

    <!-- Row 2: Actions (visible when any selected) -->
    <div
      v-if="selectedCount > 0"
      class="mt-3 flex flex-wrap items-center gap-3 border-t border-border pt-3"
    >
      <!-- Group Volume Slider -->
      <div v-if="selectedDevices.length" class="flex min-w-[200px] flex-1 items-center gap-3">
        <span class="shrink-0 text-sm font-medium text-text-secondary">
          {{ t('devices.groupVolume') }}
        </span>
        <SbSlider
          :model-value="groupVolume"
          :min="0"
          :max="100"
          :step="1"
          :show-value="true"
          :aria-label="t('devices.groupVolume')"
          class="flex-1"
          @update:model-value="onGroupVolumeChange"
        />
      </div>

      <!-- Action buttons -->
      <div class="flex flex-wrap items-center gap-1">
        <button
          v-if="mutable.length"
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
          :disabled="busy"
          data-bulk="mute"
          :title="t('devices.muteAll')"
          :aria-label="t('devices.muteAll')"
          @click="onMuteAll"
        >
          <VolumeX class="h-4 w-4" aria-hidden="true" />
          <span class="hidden sm:inline">{{ t('devices.muteAll') }}</span>
        </button>
        <button
          v-if="pausable.length"
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
          :disabled="busy"
          data-bulk="pause"
          :title="t('devices.pauseAll')"
          :aria-label="t('devices.pauseAll')"
          @click="onPauseAll"
        >
          <PauseCircle class="h-4 w-4" aria-hidden="true" />
          <span class="hidden sm:inline">{{ t('devices.pauseAll') }}</span>
        </button>
        <button
          v-if="reconnectable.length"
          type="button"
          data-bulk="reconnect"
          class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
          :disabled="busy"
          :title="t('devices.reconnectAll')"
          :aria-label="t('devices.reconnectAll')"
          @click="onReconnectAll"
        >
          <RefreshCw class="h-4 w-4" aria-hidden="true" />
          <span class="hidden sm:inline">{{ t('devices.reconnectAll') }}</span>
        </button>
        <button
          v-for="b in bulkButtons"
          :key="b.action"
          type="button"
          :data-bulk="b.action"
          class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
          :disabled="busy"
          :title="t(`devices.bulk.${b.action}.title`, { count: eligible[b.action].length, total: selectedCount })"
          :aria-label="t(`devices.bulk.${b.action}.label`)"
          @click="onBulk(b.action, b.confirm)"
        >
          <component :is="b.icon" class="h-4 w-4" aria-hidden="true" />
          <span class="hidden sm:inline">{{ t(`devices.bulk.${b.action}.label`) }}</span>
        </button>
        <template v-if="selectedDisabled.length">
          <button
            type="button"
            data-bulk="enable"
            class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary disabled:opacity-50"
            :disabled="busy"
            :title="t('devices.bulk.enable.title', { count: selectedDisabled.length, total: selectedCount })"
            :aria-label="t('devices.bulk.enable.label')"
            @click="disabledActions.enable(selectedDisabled)"
          >
            <Power class="h-4 w-4" aria-hidden="true" />
            <span class="hidden sm:inline">{{ t('devices.bulk.enable.label') }}</span>
          </button>
          <button
            type="button"
            data-bulk="remove"
            class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-error transition-colors hover:bg-surface-secondary disabled:opacity-50"
            :disabled="busy"
            :title="t('devices.bulk.remove.title', { count: selectedDisabled.length, total: selectedCount })"
            :aria-label="t('devices.bulk.remove.label')"
            @click="disabledActions.remove(selectedDisabled)"
          >
            <Trash2 class="h-4 w-4" aria-hidden="true" />
            <span class="hidden sm:inline">{{ t('devices.bulk.remove.label') }}</span>
          </button>
        </template>
      </div>
    </div>
  </div>
</template>
