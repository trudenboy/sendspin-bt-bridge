<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useBridgeStore } from '@/stores/bridge'
import { deviceState, useDeviceStore, SORT_OPTIONS, type BackendFilter } from '@/stores/devices'
import { isPulseSink, resolveAdapter } from '@/utils/deviceBackend'
import { fleetSummary } from '@/utils/fleetSummary'
import { useAudioStore } from '@/stores/audio'
import { useBluetoothStore } from '@/stores/bluetooth'
import { useSourceStore } from '@/stores/source'
import { isSourceSectionDevice, matchesSourceQuery, sectionSourceInputs } from '@/utils/sourceMode'
import { useDeviceSelection } from '@/composables/useDeviceSelection'
import { useRowExpansion } from '@/composables/useRowExpansion'
import { SbFilterBar, SbButton, SbEmptyState, SbDropdown, SbDropdownItem } from '@/kit'
import type { Device } from '@/api/types'
import DeviceCard from '@/components/devices/DeviceCard.vue'
import DeviceListRow from '@/components/devices/DeviceListRow.vue'
import DisabledPlayerRow from '@/components/devices/DisabledPlayerRow.vue'
import DeviceCardSkeleton from '@/components/devices/card/DeviceCardSkeleton.vue'
import DeviceDetailDrawer from '@/components/devices/DeviceDetailDrawer.vue'
import GroupActionBar from '@/components/devices/GroupActionBar.vue'
import AddSpeakerDialog from '@/components/bluetooth/AddSpeakerDialog.vue'
import GuidanceBanner from '@/components/GuidanceBanner.vue'
import SourceSection from '@/components/devices/SourceSection.vue'
import FirstRunChecklist from '@/components/hardware/FirstRunChecklist.vue'
import DisabledPlayerCard from '@/components/devices/DisabledPlayerCard.vue'
import StatusState from '@/components/StatusState.vue'
import { useMediaQuery } from '@/composables/useMediaQuery'
import { useNotificationStore } from '@/stores/notifications'
import { setDevicePlayback } from '@/api/playback'
import { speakerName } from '@/utils/speakerName'
import { Plus, LayoutGrid, List, Rows2, ChevronDown, ArrowUpDown, PauseCircle } from 'lucide-vue-next'

type ViewMode = 'grid' | 'list'
type CardDensity = 'comfortable' | 'compact'
const STORAGE_KEY = 'sb-view-mode'
const DENSITY_KEY = 'sb-card-density'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const bridge = useBridgeStore()
const deviceStore = useDeviceStore()
const sourceStore = useSourceStore()
const notifications = useNotificationStore()

const pausingAll = ref(false)
async function pauseAllPlaying() {
  const targets = bridge.devices.filter((d) => d.playback.playing)
  if (!targets.length) return
  pausingAll.value = true
  try {
    const results = await Promise.allSettled(targets.map((d) => setDevicePlayback(d.id, 'pause')))
    const failed = targets
      .filter((_, i) => results[i]!.status === 'rejected')
      .map((d) => speakerName(d.name, d.bluetooth?.mac ?? d.id))
    if (failed.length) {
      notifications.error(t('devices.bulk.failed', { action: t('devices.pauseAll'), names: failed.join(', ') }))
    }
  } finally {
    pausingAll.value = false
  }
}

const drawerOpen = ref(false)
const selectedId = ref<string | null>(null)
const scanModalOpen = ref(false)
const addMode = ref<'bluetooth' | 'audio' | 'source'>('bluetooth')
const btStore = useBluetoothStore()
const sourceFeed = computed(() => bridge.bridge?.sendspin_source ?? null)
const sourceEnabled = computed(() => !!sourceFeed.value?.enabled)
/** The one input being captured now; its owner's card lives in the Sources section. */
const activeInput = computed(() => sourceFeed.value?.active_input ?? null)
/**
 * A source-mode command in flight pins its card to the section the operator
 * pressed the toggle in; only the command's answer may move it.
 */
function inSourceSection(device: Device): boolean {
  return isSourceSectionDevice(
    device,
    activeInput.value,
    sourceStore.transitionFor(device.bluetooth?.mac),
  )
}
const allSourceDevices = computed(() => bridge.devices.filter(inSourceSection))
/** MACs whose card is switching to source: their microphone is already represented. */
const enteringSourceMacs = computed(() =>
  bridge.devices
    .map((device) => device.bluetooth?.mac)
    .filter((mac): mac is string => !!mac && sourceStore.transitionFor(mac) === 'to-source'),
)
const sourceModeMacs = computed(() => {
  const macs = allSourceDevices.value
    .map((device) => device.bluetooth?.mac)
    .filter((mac): mac is string => !!mac)
  // A status frame can turn the input live before the switch answers; that
  // must not add a second card for a microphone the pinned card represents.
  return new Set([...macs, ...enteringSourceMacs.value])
})

function openAdd(mode: 'bluetooth' | 'audio' | 'source' = 'bluetooth') {
  addMode.value = mode
  scanModalOpen.value = true
}
watch(
  () => btStore.scanRequested,
  (requested) => {
    if (!requested) return
    openAdd('bluetooth')
    btStore.scanRequested = false
  },
  { immediate: true },
)
/* Local audio outputs show their output's description; load the list once. */
const audio = useAudioStore()
let sinksRequested = false
watch(
  () => bridge.devices.some(isPulseSink),
  (hasOutput) => {
    if (!hasOutput || sinksRequested || audio.sinks.length) return
    sinksRequested = true
    void audio.fetchSinks()
  },
  { immediate: true },
)

/* Storage can be missing or throw (private windows, blocked site data). */
function readViewMode(): ViewMode {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'list' ? 'list' : 'grid'
  } catch {
    return 'grid'
  }
}
const viewMode = ref<ViewMode>(readViewMode())
function readDensity(): CardDensity {
  try {
    return localStorage.getItem(DENSITY_KEY) === 'compact' ? 'compact' : 'comfortable'
  } catch {
    return 'comfortable'
  }
}
const cardDensity = ref<CardDensity>(readDensity())
function toggleDensity() {
  cardDensity.value = cardDensity.value === 'compact' ? 'comfortable' : 'compact'
  try {
    localStorage.setItem(DENSITY_KEY, cardDensity.value)
  } catch {
    /* ignore */
  }
}
/* The list's columns need a tablet's width; on a phone it is always the grid (the choice is kept). */
const wide = useMediaQuery('(min-width: 640px)')
const shownView = computed<ViewMode>(() => (wide.value ? viewMode.value : 'grid'))

/*
 * One list of cards, partitioned by the mode the link is in: a player whose
 * MAC owns the active headset microphone input renders in the Sources section
 * instead of the players grid. A source-mode command in flight pins its card to
 * the section it was pressed in, so only the command's answer moves it. Counts
 * follow the section a card is in.
 */
const playerDevices = computed(() =>
  bridge.devices.filter((device) => !inSourceSection(device)),
)
const filteredPlayerDevices = computed(() =>
  deviceStore.filteredDevices.filter((device) => !inSourceSection(device)),
)
const filteredSourceDevices = computed(() =>
  deviceStore.filteredDevices.filter((device) => inSourceSection(device)),
)
const playerEntries = computed(() =>
  deviceStore.filteredPlayers.filter(
    (entry) => entry.kind !== 'device' || !inSourceSection(entry.device),
  ),
)

/* Running and disabled players alike: the dashboard shows both. */
const playerCount = computed(() => playerDevices.value.length + deviceStore.disabledPlayers.length)
const sectionInputs = computed(() =>
  sectionSourceInputs(sourceFeed.value?.inputs ?? [], sourceModeMacs.value),
)
const sourceCount = computed(() => sectionInputs.value.length + allSourceDevices.value.length)
/** What the current search leaves in the Sources section (its inputs plus the moved cards). */
const visibleSourceCount = computed(() => {
  const q = deviceStore.filter.search
  const inputs = sectionInputs.value.filter((input) => matchesSourceQuery(input, q))
  return inputs.length + filteredSourceDevices.value.length
})

const selection = useDeviceSelection(
  computed(() => filteredPlayerDevices.value),
  computed(() => deviceStore.filteredPlayers.filter((p) => p.kind === 'disabled').map((p) => p.id)),
)
const selectedDisabled = computed(() =>
  deviceStore.disabledPlayers.filter((p) => selection.selectedDisabledIds.value.includes(p.id)),
)

/* Adapter filter options */
const uniqueAdapters = computed(() => {
  const set = new Set<string>()
  for (const d of bridge.devices) {
    if (d.bluetooth?.adapter.hci) set.add(d.bluetooth.adapter.hci)
  }
  // A disabled speaker is filtered by the adapter it is set to, so that adapter must be offered.
  for (const p of deviceStore.disabledPlayers) {
    const hci = !p.output && p.adapter ? resolveAdapter(p.adapter, bridge.adapters ?? []).hci : ''
    if (hci) set.add(hci)
  }
  return [...set].sort()
})

const showGroupBar = computed(() => playerCount.value >= 2)
/* Search and filters earn their space once there are a few devices or multiple adapters/groups. */
const FILTER_FROM = 3
const showFilters = computed(
  () =>
    playerCount.value + sourceCount.value >= FILTER_FROM ||
    uniqueAdapters.value.length > 1 ||
    bridge.groups.length > 0,
)
/* Filters that outlive their bar would leave "No results" with no way out. */
watch(showFilters, (shown) => {
  if (!shown) deviceStore.clearFilters()
})
const showViewToggle = computed(() => playerCount.value >= 1)

/** One line of context above the speakers: Music Assistant, playing, adapters. */
const fleet = computed(() => fleetSummary(bridge.devices))
const selectable = computed(() => playerCount.value >= 2)


function setViewMode(mode: ViewMode) {
  viewMode.value = mode
  try {
    localStorage.setItem(STORAGE_KEY, mode)
  } catch {
    /* not remembered */
  }
}

/* Order (both views) and, on mixed setups, which kind of player to show. */
const showSort = computed(() => playerCount.value >= 2)
const mixedBackends = computed(() => {
  const outputs = bridge.devices.some(isPulseSink) || deviceStore.disabledPlayers.some((p) => p.output)
  const speakers = bridge.devices.some((d) => !isPulseSink(d)) || deviceStore.disabledPlayers.some((p) => !p.output)
  return outputs && speakers
})
/* The filter lives in the store and outlives this view: clear it on return too. */
watch(
  mixedBackends,
  (mixed) => {
    if (!mixed) deviceStore.filter.backend = ''
  },
  { immediate: true },
)
const BACKEND_OPTIONS: { value: BackendFilter; label: string }[] = [
  { value: '', label: 'devices.backendFilter.all' },
  { value: 'bluetooth', label: 'devices.backendFilter.bluetooth' },
  { value: 'output', label: 'devices.backendFilter.output' },
]
const backendLabel = computed(() =>
  t(BACKEND_OPTIONS.find((o) => o.value === deviceStore.filter.backend)?.label ?? 'devices.backendFilter.all'),
)
const triggerClass =
  'inline-flex cursor-pointer items-center gap-1 rounded-(--radius-button) border border-border-strong bg-surface-card px-3 py-2 text-sm text-text-primary transition-colors hover:bg-surface-secondary'

/* List view: one expanded row, the first streaming one on load. */
const expansion = useRowExpansion(computed(() => deviceStore.filteredDevices))

/** Only the states some device is in right now, so every chip filters something. */
const statusFilters = computed(() => {
  const states = playerDevices.value.map(deviceState)
  if (deviceStore.disabledPlayers.length) states.push('disabled')
  const present = [...new Set(states)].sort()
  return present.map((key) => ({
    key,
    label: t(`device.status.${key}`),
    active: deviceStore.filter.status.includes(key),
  }))
})

function onToggleFilter(key: string) {
  const arr = deviceStore.filter.status
  const idx = arr.indexOf(key)
  if (idx >= 0) arr.splice(idx, 1)
  else arr.push(key)
}

const adapterLabel = computed(() =>
  deviceStore.filter.adapter || t('devices.allAdapters'),
)

function setAdapterFilter(adapter: string) {
  deviceStore.filter.adapter = adapter
}

/* Group filter options */
const groupLabel = computed(() => {
  if (!deviceStore.filter.group) return t('devices.allGroups')
  const g = bridge.groups.find((g) => g.id === deviceStore.filter.group)
  return g?.name ?? deviceStore.filter.group
})

function setGroupFilter(groupId: string) {
  deviceStore.filter.group = groupId
  if (groupId) {
    const group = bridge.groups.find((g) => g.id === groupId)
    if (group) {
      selection.selectGroup(group.members.map((m) => m.player_id))
    }
  }
}

function openDetail(id: string) {
  selectedId.value = id
  drawerOpen.value = true
}

/* A hardware refusal links here with ?player=<id>: open that player, not just the list. */
function linkedPlayer(): string | null {
  const value = route.query.player
  return typeof value === 'string' && value ? value : null
}
const pendingPlayer = ref<string | null>(linkedPlayer())

/** Opening the player consumes the query, so a reload does not reopen the drawer. */
function clearPlayerQuery() {
  if (route.query.player === undefined) return
  const query = Object.fromEntries(Object.entries(route.query).filter(([key]) => key !== 'player'))
  void router.replace({ path: route.path, query })
}

/** The link can arrive before the first status event; wait for the player to exist. */
function openPendingPlayer() {
  const id = pendingPlayer.value
  if (!id) return
  const known =
    bridge.devices.some((device) => device.id === id) ||
    deviceStore.disabledPlayers.some((player) => player.id === id)
  if (!known) return
  openDetail(id)
  pendingPlayer.value = null
  clearPlayerQuery()
}

watch(
  () => [bridge.devices.length, deviceStore.disabledPlayers.length] as const,
  openPendingPlayer,
  { immediate: true },
)
/* A query change on the same route is a new link, not the one this page already consumed. */
watch(
  () => route.query.player,
  (value) => {
    if (typeof value !== 'string' || !value) return
    pendingPlayer.value = value
    openPendingPlayer()
  },
)
</script>

<template>
  <div>
    <div class="mb-6 flex items-center justify-between gap-3">
      <h1 class="text-2xl font-semibold tracking-tight text-text-primary">
        {{ t('nav.home') }}
      </h1>
      <div class="flex items-center gap-2">
        <button
          v-if="playerEntries.length > 0"
          type="button"
          data-density-toggle
          class="inline-flex size-9 items-center justify-center rounded-lg border border-border text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary"
          :class="cardDensity === 'compact' ? 'bg-surface-secondary text-primary-text' : ''"
          :aria-label="t('devices.density.label')"
          :aria-pressed="cardDensity === 'compact' ? 'true' : 'false'"
          :title="cardDensity === 'compact' ? t('devices.density.compact') : t('devices.density.comfortable')"
          @click="toggleDensity"
        >
          <Rows2 class="h-4 w-4" aria-hidden="true" />
        </button>
        <!-- View mode toggle -->
        <div v-if="showViewToggle" class="hidden rounded-lg border border-border sm:flex">
          <button
            type="button"
            class="rounded-l-lg p-2.5 transition-colors"
            :class="viewMode === 'grid' ? 'bg-primary-fill text-on-primary' : 'text-text-secondary hover:bg-surface-secondary'"
            :aria-label="t('devices.viewGrid')"
            :aria-pressed="viewMode === 'grid' ? 'true' : 'false'"
            @click="setViewMode('grid')"
          >
            <LayoutGrid class="h-4 w-4" />
          </button>
          <button
            type="button"
            class="rounded-r-lg p-2.5 transition-colors"
            :class="viewMode === 'list' ? 'bg-primary-fill text-on-primary' : 'text-text-secondary hover:bg-surface-secondary'"
            :aria-label="t('devices.viewList')"
            :aria-pressed="viewMode === 'list' ? 'true' : 'false'"
            @click="setViewMode('list')"
          >
            <List class="h-4 w-4" />
          </button>
        </div>

        <SbButton
          v-if="fleet.playing >= 2"
          variant="outline"
          size="sm"
          data-quick-pause-all
          :loading="pausingAll"
          :aria-label="t('devices.pauseAll')"
          @click="pauseAllPlaying"
        >
          <template #icon-left>
            <PauseCircle class="h-4 w-4" aria-hidden="true" />
          </template>
          <span class="hidden sm:inline">{{ t('devices.pauseAll') }}</span>
        </SbButton>

        <SbButton size="sm" :aria-label="t('devices.addDevice')" @click="openAdd('bluetooth')">
          <template #icon-left>
            <Plus class="h-4 w-4" />
          </template>
          <span class="hidden sm:inline">{{ t('devices.addDevice') }}</span>
        </SbButton>
      </div>
    </div>

    <!-- Loading -->
    <!-- Placeholders keep the layout still while the first status arrives -->
    <div v-if="bridge.loading" class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,300px),1fr))] gap-4" aria-busy="true" :aria-label="t('common.loading')">
      <DeviceCardSkeleton v-for="n in 3" :key="n" />
    </div>

    <template v-else>
      <GuidanceBanner />

      <FirstRunChecklist @add-speaker="openAdd('bluetooth')" />

      <SourceSection
        v-if="sourceEnabled"
        :query="deviceStore.filter.search"
        :devices="filteredSourceDevices"
        :represented-macs="enteringSourceMacs"
        @add="openAdd('source')"
      />

      <h2 class="mb-3 text-lg font-semibold text-text-primary">{{ t('devices.outputs') }}</h2>

      <!-- From md up the header's runtime row carries these. -->
      <p v-if="bridge.devices.length" data-home-summary class="mb-4 flex md:hidden flex-wrap items-center gap-x-4 gap-y-1 text-sm text-text-secondary">
        <StatusState kind="ma_account" :status="bridge.maAccount" variant="full" />
        <span>{{ t('home.connected', { n: fleet.connected, total: fleet.total }) }}</span>
        <span v-if="fleet.playing">{{ t('home.playing', { n: fleet.playing }) }}</span>
      </p>

      <!-- Filter bar, order and backend -->
      <div v-if="showFilters || showSort" class="mb-4 flex flex-wrap items-center gap-2">
        <SbFilterBar
          v-if="showFilters"
          v-model="deviceStore.filter.search"
          :placeholder="t('common.search')"
          :filters="statusFilters"
          class="flex-1"
          @toggle-filter="onToggleFilter"
        />

        <!-- Adapter filter dropdown -->
        <SbDropdown v-if="showFilters && uniqueAdapters.length > 1" align="right">
          <template #trigger>
            <button
              type="button"
              data-adapter-filter
              aria-haspopup="true"
              class="inline-flex cursor-pointer items-center gap-1 rounded-(--radius-button) border border-border-strong bg-surface-card px-3 py-2 text-sm text-text-primary transition-colors hover:bg-surface-secondary"
            >
              {{ adapterLabel }}
              <ChevronDown class="h-4 w-4" />
            </button>
          </template>
          <SbDropdownItem @click="setAdapterFilter('')">
            {{ t('devices.allAdapters') }}
          </SbDropdownItem>
          <SbDropdownItem
            v-for="adapter in uniqueAdapters"
            :key="adapter"
            data-adapter-option
            @click="setAdapterFilter(adapter)"
          >
            {{ adapter }}
          </SbDropdownItem>
        </SbDropdown>

        <!-- Group filter dropdown -->
        <SbDropdown v-if="showFilters && bridge.groups.length > 0" align="right">
          <template #trigger>
            <button
              type="button"
              aria-haspopup="true"
              class="inline-flex cursor-pointer items-center gap-1 rounded-(--radius-button) border border-border-strong bg-surface-card px-3 py-2 text-sm text-text-primary transition-colors hover:bg-surface-secondary"
            >
              {{ groupLabel }}
              <ChevronDown class="h-4 w-4" />
            </button>
          </template>
          <SbDropdownItem @click="setGroupFilter('')">
            {{ t('devices.allGroups') }}
          </SbDropdownItem>
          <SbDropdownItem
            v-for="group in bridge.groups"
            :key="group.id ?? ''"
            @click="setGroupFilter(group.id ?? '')"
          >
            {{ group.name }}
          </SbDropdownItem>
        </SbDropdown>

        <SbDropdown v-if="mixedBackends" align="right">
          <template #trigger>
            <button
              type="button"
              data-backend-filter
              aria-haspopup="true"
              :aria-label="`${t('devices.backendFilter.label')}: ${backendLabel}`"
              :class="triggerClass"
            >
              {{ backendLabel }}
              <ChevronDown class="h-4 w-4" aria-hidden="true" />
            </button>
          </template>
          <SbDropdownItem
            v-for="option in BACKEND_OPTIONS"
            :key="option.value"
            :data-backend-option="option.value || 'all'"
            @click="deviceStore.filter.backend = option.value"
          >
            <span :class="deviceStore.filter.backend === option.value ? 'font-medium text-primary-text' : ''">{{ t(option.label) }}</span>
          </SbDropdownItem>
        </SbDropdown>

        <SbDropdown v-if="showSort" align="right" :class="showFilters ? '' : 'ml-auto'">
          <template #trigger>
            <button
              type="button"
              data-sort
              aria-haspopup="true"
              :aria-label="`${t('devices.sort.label')}: ${t(`devices.sort.${deviceStore.sortBy}`)}`"
              :class="triggerClass"
            >
              <ArrowUpDown class="h-4 w-4 text-text-secondary" aria-hidden="true" />
              {{ t(`devices.sort.${deviceStore.sortBy}`) }}
              <ChevronDown class="h-4 w-4" aria-hidden="true" />
            </button>
          </template>
          <SbDropdownItem
            v-for="option in SORT_OPTIONS"
            :key="option"
            :data-sort-option="option"
            @click="deviceStore.setSort(option)"
          >
            <span :class="deviceStore.sortBy === option ? 'font-medium text-primary-text' : ''">{{ t(`devices.sort.${option}`) }}</span>
          </SbDropdownItem>
        </SbDropdown>
      </div>

      <!-- Group action bar -->
      <GroupActionBar
        v-if="showGroupBar && selection.selectedCount.value > 0"
        :devices="filteredPlayerDevices"
        :total="playerEntries.length"
        :selected-count="selection.selectedCount.value"
        :all-selected="selection.allSelected.value"
        :some-selected="selection.someSelected.value"
        :selected-devices="selection.selectedDevices.value"
        :selected-names="selection.selectedNames.value"
        :selected-disabled="selectedDisabled"
        @toggle-all="selection.toggleAll()"
      />

      <!-- Empty state -->
      <SbEmptyState
        v-if="playerCount === 0 && sourceCount === 0"
        :title="t('devices.empty.title')"
        :description="t('devices.empty.description')"
      >
        <template #action>
          <SbButton @click="openAdd('bluetooth')">
            <template #icon-left>
              <Plus class="h-4 w-4" />
            </template>
            {{ t('devices.addDevice') }}
          </SbButton>
        </template>
      </SbEmptyState>

      <!-- Device grid -->
      <div
        v-else-if="shownView === 'grid' && playerEntries.length > 0"
        class="grid gap-4"
        :class="cardDensity === 'compact' ? 'grid-cols-[repeat(auto-fill,minmax(min(100%,280px),1fr))]' : 'grid-cols-[repeat(auto-fill,minmax(min(100%,320px),1fr))]'"
      >
        <template v-for="entry in playerEntries" :key="entry.id">
          <DeviceCard
            v-if="entry.kind === 'device'"
            :device="entry.device"
            :density="cardDensity"
            :selectable="selectable"
            :selected="selection.selected.value.has(entry.id)"
            @open-detail="openDetail"
            @toggle-select="selection.toggle($event)"
          />
          <DisabledPlayerCard
            v-else
            :player="entry.player"
            :density="cardDensity"
            :selectable="selectable"
            :selected="selection.selected.value.has(entry.id)"
            @open-detail="openDetail"
            @toggle-select="selection.toggle($event)"
          />
        </template>
      </div>

      <!-- Device list with the familiar columns; the card grid is the card view. -->
      <div
        v-else-if="shownView === 'list' && playerEntries.length > 0"
        class="overflow-x-auto rounded-lg border border-border"
      >
        <table class="w-full text-left text-sm" :data-density="cardDensity">
          <thead>
            <tr class="border-b border-border bg-surface-secondary text-xs uppercase tracking-wider text-text-secondary">
              <th v-if="selectable" class="w-10 pl-3 pr-1 font-medium" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'" />
              <th class="pl-3 pr-2 font-medium" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'">{{ t('devices.list.name') }}</th>
              <th class="px-2 font-medium" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'">{{ t('devices.list.status') }}</th>
              <th class="px-2 font-medium" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'">{{ t('devices.list.volume') }}</th>
              <th class="px-2 font-medium" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'">{{ t('devices.list.transport') }}</th>
              <th class="hidden px-2 font-medium md:table-cell" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'">{{ t('devices.list.adapter') }}</th>
              <th class="pl-2 pr-3 text-right font-medium" :class="cardDensity === 'compact' ? 'py-1.5' : 'py-2'">{{ t('devices.list.actions') }}</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="entry in playerEntries" :key="entry.id">
              <DeviceListRow
                v-if="entry.kind === 'device'"
                :device="entry.device"
                :density="cardDensity"
                :selectable="selectable"
                :selected="selection.selected.value.has(entry.id)"
                :expanded="expansion.expandedId.value === entry.id"
                @open-detail="openDetail"
                @toggle-select="selection.toggle($event)"
                @toggle-expand="expansion.toggle($event)"
              />
              <DisabledPlayerRow
                v-else
                :player="entry.player"
                :density="cardDensity"
                :selectable="selectable"
                :selected="selection.selected.value.has(entry.id)"
                @open-detail="openDetail"
                @toggle-select="selection.toggle($event)"
              />
            </template>
          </tbody>
        </table>
      </div>

      <!-- No filter results -->
      <div v-else-if="playerEntries.length === 0 && visibleSourceCount === 0" class="flex flex-col items-center gap-3 py-16 text-center text-text-secondary">
        {{ t('common.noResults') }}
        <SbButton variant="outline" size="sm" data-clear-filters @click="deviceStore.clearFilters()">
          {{ t('common.clearFilters') }}
        </SbButton>
      </div>
    </template>

    <!-- Detail drawer -->
    <DeviceDetailDrawer
      :device-id="selectedId"
      :open="drawerOpen"
      @update:open="drawerOpen = $event"
    />

    <!-- BT Scan modal -->
    <AddSpeakerDialog
      :open="scanModalOpen"
      :initial-mode="addMode"
      @update:open="scanModalOpen = $event"
    />
  </div>
</template>
