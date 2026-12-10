<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useConfigStore } from '@/stores/config'
import { useBridgeStore } from '@/stores/bridge'
import { fetchHaAreas, type HaAdapterMatch, type HaArea } from '@/api/haIntegration'
import { ApiError } from '@/api/client'
import { SbButton } from '@/kit'

const { t } = useI18n()
const configStore = useConfigStore()
const bridge = useBridgeStore()

type AreaMap = Record<string, { area_id: string; area_name?: string }>

const haToken = ref('')
const fetching = ref(false)
const fetchError = ref<string | null>(null)
const areas = ref<HaArea[]>([])
const suggestions = ref<HaAdapterMatch[]>([])

function map(): AreaMap {
  return ((configStore.config?.HA_ADAPTER_AREA_MAP ?? {}) as AreaMap) || {}
}

/** One entry per adapter MAC; clearing the area ID removes the link. */
function set(mac: string, patch: { area_id?: string; area_name?: string }) {
  const next = { ...map() }
  const entry = { ...(next[mac] ?? { area_id: '' }), ...patch }
  if (!entry.area_id.trim()) delete next[mac]
  else next[mac] = { area_id: entry.area_id.trim(), ...(entry.area_name?.trim() ? { area_name: entry.area_name.trim() } : {}) }
  configStore.updateField('HA_ADAPTER_AREA_MAP', next)
}

async function loadAreas() {
  const token = haToken.value.trim()
  if (!token) return
  fetching.value = true
  fetchError.value = null
  try {
    const res = await fetchHaAreas({
      ha_token: token,
      adapters: bridge.adapters.map((a) => ({ id: a.id, mac: a.mac, name: a.name })),
      include_devices: true,
    })
    areas.value = res.areas ?? []
    suggestions.value = res.adapter_matches ?? []
  } catch (e) {
    fetchError.value = e instanceof ApiError ? e.message : t('settings.parts.areaMap.lookupFailed')
  } finally {
    fetching.value = false
  }
}

function selectAreaFor(mac: string, areaId: string) {
  if (!areaId) return
  const found = areas.value.find((a) => a.area_id === areaId)
  set(mac, { area_id: areaId, area_name: found?.name ?? '' })
}

function applySuggestions() {
  for (const s of suggestions.value) {
    if (s.adapter_mac && s.area_id) {
      set(s.adapter_mac, { area_id: s.area_id, area_name: s.area_name ?? '' })
    }
  }
}

const inputClass =
  'h-8 w-full rounded-(--radius-input) border border-border-strong bg-surface-card px-2.5 text-sm text-text-primary focus:border-primary'
</script>

<template>
  <div v-if="configStore.config?.HA_AREA_NAME_ASSIST_ENABLED && bridge.adapters.length" class="py-3">
    <p class="text-sm font-medium text-text-primary">{{ t('settings.parts.areaMap.label') }}</p>
    <p class="mt-0.5 text-[13px] text-text-secondary">{{ t('settings.parts.areaMap.help') }}</p>

    <!-- Optional live lookup from Home Assistant using a transient token -->
    <div data-ha-area-lookup class="mt-3 flex flex-wrap items-center gap-2 rounded-(--radius-card) border border-border bg-surface-secondary/40 p-2.5">
      <input
        v-model="haToken"
        type="password"
        autocomplete="off"
        data-ha-token-input
        :class="[inputClass, 'min-w-[200px] flex-1']"
        :aria-label="t('settings.parts.areaMap.tokenLabel')"
        :placeholder="t('settings.parts.areaMap.tokenPlaceholder')"
      />
      <SbButton
        size="sm"
        variant="outline"
        data-fetch-areas
        :loading="fetching"
        :disabled="!haToken.trim()"
        @click="loadAreas"
      >
        {{ t('settings.parts.areaMap.fetchAreas') }}
      </SbButton>
      <SbButton
        v-if="suggestions.some((s) => s.adapter_mac && s.area_id)"
        size="sm"
        variant="outline"
        data-apply-suggestions
        @click="applySuggestions"
      >
        {{ t('settings.parts.areaMap.applySuggestions') }}
      </SbButton>
      <p v-if="fetchError" role="alert" data-areas-error class="basis-full text-xs text-error">
        {{ fetchError }}
      </p>
      <p v-else-if="areas.length" data-areas-loaded class="basis-full text-xs text-text-secondary">
        {{ t('settings.parts.areaMap.loadedCount', { count: areas.length }) }}
      </p>
    </div>

    <ul class="mt-3 divide-y divide-border rounded-(--radius-card) border border-border">
      <li v-for="a in bridge.adapters" :key="a.id" class="grid gap-2 p-3 sm:grid-cols-[1fr_12rem_12rem] sm:items-center">
        <div>
          <span class="font-medium text-text-primary">{{ a.name || a.id }}</span>
          <p class="font-mono text-xs text-text-secondary">{{ a.mac }}</p>
        </div>
        <select
          v-if="areas.length && a.mac"
          data-area-picker
          :class="[inputClass, 'sm:col-span-2']"
          :aria-label="t('settings.parts.areaMap.pickArea')"
          :value="map()[a.mac]?.area_id ?? ''"
          @change="selectAreaFor(a.mac, ($event.target as HTMLSelectElement).value)"
        >
          <option value="">{{ t('settings.parts.areaMap.chooseArea') }}</option>
          <option v-for="area in areas" :key="area.area_id" :value="area.area_id">
            {{ area.name }} ({{ area.area_id }})
          </option>
        </select>
        <input
          :class="[inputClass, 'font-mono', areas.length && a.mac ? 'sm:col-start-2' : '']"
          :aria-label="t('settings.parts.areaMap.areaId')"
          :placeholder="t('settings.parts.areaMap.areaId')"
          :value="a.mac ? (map()[a.mac]?.area_id ?? '') : ''"
          :disabled="!a.mac"
          @change="a.mac && set(a.mac, { area_id: ($event.target as HTMLInputElement).value })"
        />
        <input
          :class="inputClass"
          :aria-label="t('settings.parts.areaMap.areaName')"
          :placeholder="t('settings.parts.areaMap.areaName')"
          :value="a.mac ? (map()[a.mac]?.area_name ?? '') : ''"
          :disabled="!a.mac || !map()[a.mac]"
          @change="a.mac && set(a.mac, { area_name: ($event.target as HTMLInputElement).value })"
        />
      </li>
    </ul>
  </div>
</template>
