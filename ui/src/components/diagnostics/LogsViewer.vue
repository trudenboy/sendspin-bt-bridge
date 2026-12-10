<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { SbButton, SbBadge, SbSpinner, SbEmptyState } from '@/kit'
import { RefreshCw, Download, Search, ArrowDownToLine, ClipboardCopy, Check, Radio } from 'lucide-vue-next'
import { copyToClipboard } from '@/utils/clipboard'
import { getLogs, downloadLogs, setLogLevel } from '@/api/diagnostics'
import { useAuthStore } from '@/stores/auth'
import { useConfigStore } from '@/stores/config'
import { useNotificationStore } from '@/stores/notifications'
import { ApiError } from '@/api/client'

type LogLevel = 'ERROR' | 'WARNING' | 'INFO' | 'DEBUG'
type BackendLogLevel = 'INFO' | 'DEBUG'

interface ParsedLine {
  raw: string
  timestamp: string
  level: LogLevel
  message: string
}

const { t } = useI18n()
const authStore = useAuthStore()
const configStore = useConfigStore()
const notifications = useNotificationStore()

const loading = ref(false)
const loadError = ref(false)
const lines = ref<ParsedLine[]>([])
const searchQuery = ref('')
const autoScroll = ref(true)
const live = ref(false)
const lineCount = ref(200)
const logContainer = ref<HTMLElement | null>(null)
const copiedIndex = ref<number | null>(null)

const visibleLevels = ref<Set<LogLevel>>(new Set(['ERROR', 'WARNING', 'INFO', 'DEBUG']))
const selectedLevel = ref<BackendLogLevel>('INFO')
const levelTouched = ref(false)
const applyingLevel = ref(false)

const levelOrder: LogLevel[] = ['ERROR', 'WARNING', 'INFO', 'DEBUG']
const backendLevels: BackendLogLevel[] = ['INFO', 'DEBUG']
const lineOptions = [100, 200, 500]
const LIVE_INTERVAL_MS = 4000
let liveTimer: ReturnType<typeof setInterval> | null = null

watch(
  () => configStore.originalConfig?.LOG_LEVEL,
  (lvl) => {
    if (levelTouched.value) return
    const upper = String(lvl ?? '').toUpperCase()
    selectedLevel.value = upper === 'DEBUG' ? 'DEBUG' : 'INFO'
  },
  { immediate: true },
)

const levelColors: Record<LogLevel, string> = {
  ERROR: 'text-error',
  WARNING: 'text-warning-text',
  INFO: 'text-info',
  DEBUG: 'text-text-secondary',
}

const levelBadgeTone: Record<LogLevel, 'error' | 'warning' | 'info' | 'neutral'> = {
  ERROR: 'error',
  WARNING: 'warning',
  INFO: 'info',
  DEBUG: 'neutral',
}

function parseLevel(raw: string): LogLevel {
  const upper = raw.toUpperCase()
  if (upper.includes('ERROR') || upper.includes('CRITICAL') || upper.includes('FATAL'))
    return 'ERROR'
  if (upper.includes('WARNING') || upper.includes('WARN')) return 'WARNING'
  if (upper.includes('DEBUG')) return 'DEBUG'
  return 'INFO'
}

function parseLine(raw: string): ParsedLine {
  // Common patterns: "2025-01-01 12:00:00 INFO message" or ISO timestamps
  const tsMatch = raw.match(/^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}[^\s]*)/)
  const timestamp = tsMatch ? tsMatch[1] : ''
  const rest = timestamp ? raw.slice(timestamp.length).trim() : raw
  const level = parseLevel(rest)
  const message = rest
    .replace(/^\s*-?\s*(ERROR|WARNING|WARN|INFO|DEBUG|CRITICAL|FATAL)\s*-?\s*/i, '')
    .trim()

  return { raw, timestamp, level, message: message || rest }
}

const filteredLines = computed(() => {
  let result = lines.value.filter((l) => visibleLevels.value.has(l.level))
  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase()
    result = result.filter((l) => l.raw.toLowerCase().includes(q))
  }
  return result
})

async function copyLine(line: ParsedLine, index: number) {
  const ok = await copyToClipboard(line.raw)
  if (!ok) return
  copiedIndex.value = index
  setTimeout(() => {
    if (copiedIndex.value === index) copiedIndex.value = null
  }, 1500)
}

function toggleLevel(level: LogLevel) {
  const next = new Set(visibleLevels.value)
  if (next.has(level)) {
    if (next.size > 1) next.delete(level)
  } else {
    next.add(level)
  }
  visibleLevels.value = next
}

async function fetchLogs(opts: { silent?: boolean } = {}) {
  if (!opts.silent) {
    loading.value = true
    loadError.value = false
  }
  try {
    const data = await getLogs(lineCount.value)
    lines.value = (data.logs ?? []).map(parseLine)
    loadError.value = false
    if (autoScroll.value) {
      await nextTick()
      scrollToBottom()
    }
  } catch {
    if (!opts.silent) {
      lines.value = []
      loadError.value = true
    }
  } finally {
    if (!opts.silent) loading.value = false
  }
}

function onLogScroll() {
  const el = logContainer.value
  if (!el) return
  const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= 32
  if (!atBottom && autoScroll.value) {
    autoScroll.value = false
  } else if (atBottom && live.value && !autoScroll.value) {
    autoScroll.value = true
  }
}

function stopLive() {
  if (liveTimer) {
    clearInterval(liveTimer)
    liveTimer = null
  }
}

watch(live, (on) => {
  stopLive()
  if (on) {
    void fetchLogs({ silent: true })
    liveTimer = setInterval(() => {
      void fetchLogs({ silent: true })
    }, LIVE_INTERVAL_MS)
  }
})

watch(lineCount, () => {
  void fetchLogs()
})

function scrollToBottom() {
  if (logContainer.value) {
    logContainer.value.scrollTop = logContainer.value.scrollHeight
  }
}

async function applyLogLevel() {
  applyingLevel.value = true
  try {
    const level = selectedLevel.value
    await setLogLevel(level)
    notifications.success(t('diagnostics.logs.levelApplied', { level }))
  } catch (e) {
    notifications.error(e instanceof ApiError ? e.message : t('diagnostics.logs.levelFailed'))
  } finally {
    applyingLevel.value = false
  }
}

onMounted(() => void fetchLogs())
onBeforeUnmount(stopLive)
</script>

<template>
  <div class="space-y-4">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h2 class="text-lg font-semibold text-text-primary">
        {{ t('diagnostics.logs.title') }}
      </h2>
      <div class="flex flex-wrap items-center gap-2">
        <!-- Backend log level -->
        <label class="flex items-center gap-2 text-sm text-text-secondary">
          {{ t('diagnostics.logs.logLevel') }}
          <select
            v-model="selectedLevel"
            data-log-level-select
            class="h-8 rounded-md border border-border bg-surface-primary px-2 text-sm text-text-primary"
            @change="levelTouched = true"
          >
            <option v-for="lvl in backendLevels" :key="lvl" :value="lvl">{{ lvl }}</option>
          </select>
        </label>
        <SbButton variant="outline" size="sm" :loading="applyingLevel" @click="applyLogLevel">
          {{ t('diagnostics.logs.apply') }}
        </SbButton>
      </div>
    </div>
    <!-- The add-on's own log_level option is applied again on restart (#476). -->
    <p v-if="authStore.haAddon" class="text-[13px] leading-snug text-text-secondary">
      {{ t('settings.fields.LOG_LEVEL.addonHelp') }}
    </p>

    <!-- Toolbar -->
    <div class="flex flex-wrap items-center gap-2">
      <!-- Level filters -->
      <template v-for="lvl in levelOrder" :key="lvl">
        <button
          :aria-pressed="visibleLevels.has(lvl)"
          class="rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors"
          :class="
            visibleLevels.has(lvl)
              ? 'border-transparent bg-surface-secondary text-text-primary'
              : 'border-border bg-transparent text-text-tertiary opacity-50'
          "
          @click="toggleLevel(lvl)"
        >
          <SbBadge :tone="levelBadgeTone[lvl]" size="sm" dot>{{ lvl }}</SbBadge>
        </button>
      </template>

      <span class="mx-1" />

      <!-- Search -->
      <div class="relative flex-1" style="min-width: 160px; max-width: 280px">
        <Search class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-tertiary" aria-hidden="true" />
        <input
          v-model="searchQuery"
          type="search"
          :placeholder="t('diagnostics.logs.search')"
          :aria-label="t('diagnostics.logs.search')"
          class="h-8 w-full rounded-md border border-border bg-surface-primary pl-8 pr-3 text-sm text-text-primary placeholder:text-text-tertiary"
        />
      </div>

      <span class="flex-1" />

      <!-- Line count -->
      <select
        v-model.number="lineCount"
        data-log-lines-select
        :aria-label="t('diagnostics.logs.lines')"
        class="h-8 rounded-md border border-border bg-surface-primary px-2 text-xs text-text-primary"
      >
        <option v-for="n in lineOptions" :key="n" :value="n">{{ n }}</option>
      </select>

      <!-- Live polling -->
      <button
        type="button"
        role="switch"
        :aria-checked="live"
        data-live-toggle
        class="flex items-center gap-1.5 rounded-md px-2 py-1 text-xs transition-colors"
        :class="
          live
            ? 'bg-primary/10 text-primary-text'
            : 'text-text-secondary hover:text-text-primary'
        "
        @click="live = !live"
      >
        <Radio class="h-3.5 w-3.5" aria-hidden="true" />
        {{ t('diagnostics.logs.live') }}
      </button>

      <!-- Auto-scroll -->
      <button
        type="button"
        role="switch"
        :aria-checked="autoScroll"
        data-autoscroll-toggle
        class="flex items-center gap-1.5 rounded-md px-2 py-1 text-xs transition-colors"
        :class="
          autoScroll
            ? 'bg-primary/10 text-primary-text'
            : 'text-text-secondary hover:text-text-primary'
        "
        @click="autoScroll = !autoScroll"
      >
        <ArrowDownToLine class="h-3.5 w-3.5" aria-hidden="true" />
        {{ t('diagnostics.logs.autoScroll') }}
      </button>

      <!-- Refresh -->
      <SbButton variant="outline" size="sm" :loading="loading" @click="() => fetchLogs()">
        <template #icon-left><RefreshCw class="h-4 w-4" /></template>
        {{ t('diagnostics.logs.refresh') }}
      </SbButton>

      <!-- Download -->
      <SbButton variant="outline" size="sm" @click="downloadLogs()">
        <template #icon-left><Download class="h-4 w-4" /></template>
        {{ t('diagnostics.logs.download') }}
      </SbButton>
    </div>

    <!-- Line count -->
    <p class="text-xs text-text-tertiary">
      {{
        t('diagnostics.logs.showingLines', {
          shown: filteredLines.length,
          total: lines.length,
        })
      }}
    </p>

    <!-- Loading -->
    <div v-if="loading && lines.length === 0" class="flex justify-center py-12">
      <SbSpinner size="lg" />
    </div>

    <div
      v-else-if="loadError"
      data-logs-error
      role="alert"
      class="flex flex-wrap items-center gap-3 rounded-lg border border-error/40 bg-error/10 px-4 py-3 text-sm text-text-primary"
    >
      <span class="flex-1">{{ t('diagnostics.logs.loadFailed') }}</span>
      <SbButton variant="outline" size="sm" @click="fetchLogs">{{ t('common.retry') }}</SbButton>
    </div>

    <!-- Empty -->
    <SbEmptyState
      v-else-if="filteredLines.length === 0"
      :title="t('diagnostics.logs.noLogs')"
    />

    <!-- Log lines -->
    <div
      v-else
      ref="logContainer"
      tabindex="0"
      :aria-label="t('diagnostics.logs.title')"
      class="max-h-[600px] overflow-y-auto rounded-lg border border-border bg-surface-secondary"
      @scroll="onLogScroll"
    >
      <div class="divide-y divide-border/40">
        <div
          v-for="(line, idx) in filteredLines"
          :key="idx"
          class="group flex gap-2 px-3 py-1.5 font-mono text-sm"
          :class="idx % 2 === 0 ? 'bg-surface-secondary' : 'bg-surface-primary/40'"
        >
          <!-- Timestamp -->
          <span
            v-if="line.timestamp"
            class="shrink-0 whitespace-nowrap text-text-tertiary"
          >
            {{ line.timestamp }}
          </span>

          <!-- Level badge -->
          <span class="shrink-0">
            <SbBadge :tone="levelBadgeTone[line.level]" size="sm">{{ line.level }}</SbBadge>
          </span>

          <!-- Message -->
          <span :class="levelColors[line.level]" class="min-w-0 break-all">
            {{ line.message }}
          </span>

          <!-- Copy the raw line, for pasting into a ticket without the surrounding noise. -->
          <button
            type="button"
            data-copy-line
            class="ml-auto inline-flex size-7 shrink-0 items-center justify-center rounded-(--radius-button) text-text-tertiary opacity-0 transition-opacity hover:bg-surface-card hover:text-text-primary focus:opacity-100 group-hover:opacity-100"
            :aria-label="t('diagnostics.logs.copyLine')"
            @click="copyLine(line, idx)"
          >
            <Check v-if="copiedIndex === idx" class="size-3.5 text-success" aria-hidden="true" />
            <ClipboardCopy v-else class="size-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
