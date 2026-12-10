<script setup lang="ts">
import { openExternal } from '@/utils/safeUrl'
import { maAppUrl } from '@/utils/maUrl'
import { speakerName } from '@/utils/speakerName'
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useMaStore } from '@/stores/ma'
import { useBridgeStore } from '@/stores/bridge'
import { SbCard, SbBadge, SbButton, SbEmptyState } from '@/kit'
import { ExternalLink } from 'lucide-vue-next'
import SpeakerMultipleIcon from '@/components/icons/SpeakerMultipleIcon.vue'
import MaNowPlaying from './MaNowPlaying.vue'

const { t } = useI18n()
const ma = useMaStore()
const bridge = useBridgeStore()

const maSyncUrl = computed(() =>
  maAppUrl('settings/sendspin/sync', {
    maWebUrl: bridge.bridge?.ma_web_url,
    maAddonSlug: bridge.bridge?.ma_addon_slug,
  }),
)
const maPlayersUrl = computed(() =>
  maAppUrl('settings/players', {
    maWebUrl: bridge.bridge?.ma_web_url,
    maAddonSlug: bridge.bridge?.ma_addon_slug,
  }),
)

function openMaSync() {
  if (maSyncUrl.value) openExternal(maSyncUrl.value)
}

/** Bridge players are named "Speaker @ bridge"; the group already says where it is. */
const memberName = (name: string | null | undefined, id: string) => speakerName(name, id)

function maGroupRouteUrl(groupId: string) {
  return maAppUrl(`player/${encodeURIComponent(groupId)}`, {
    maWebUrl: bridge.bridge?.ma_web_url,
    maAddonSlug: bridge.bridge?.ma_addon_slug,
  })
}

function openInMA(groupId: string) {
  const url = maGroupRouteUrl(groupId)
  if (url) openExternal(url)
}

function createInMA() {
  if (maPlayersUrl.value) openExternal(maPlayersUrl.value)
}

async function discoverGroups() {
  await ma.refresh()
}

/** Playing members show green, members Music Assistant cannot reach amber. */
function memberTone(member: { state?: string; available?: unknown }) {
  if (member.available === false) return 'warning'
  return member.state === 'playing' ? 'success' : 'neutral'
}

onMounted(() => {
  ma.fetchGroups()
})

// The bridge raises a status event when a member starts, stops or drops out
// in Music Assistant; follow it (coalesced) so the members stay current.
let pending: ReturnType<typeof setTimeout> | null = null
watch(
  () => bridge.snapshot,
  () => {
    if (pending) clearTimeout(pending)
    pending = setTimeout(() => void ma.fetchGroups().catch(() => undefined), 250)
  },
)
onUnmounted(() => pending && clearTimeout(pending))
</script>

<template>
  <div class="space-y-4">
    <template v-if="ma.groups.length > 0">
      <SbCard v-for="group in ma.groups" :key="group.id" padding="none">
        <div class="flex items-center gap-3 px-4 pt-3">
          <SpeakerMultipleIcon class="size-5 shrink-0 text-text-secondary" aria-hidden="true" />
          <h2 class="min-w-0 flex-1 truncate font-medium text-text-primary">{{ group.name }}</h2>
          <SbButton v-if="maSyncUrl" variant="outline" size="sm" :aria-label="`${t('timing.maSync.open')}: ${group.name}`" @click="openMaSync">
            {{ t('timing.maSync.open') }} ↗
          </SbButton>
          <button
            v-if="maPlayersUrl"
            type="button"
            class="inline-flex size-10 items-center justify-center rounded-full text-text-secondary transition-colors hover:bg-surface-secondary hover:text-text-primary"
            :title="t('ma.openInMA')"
            :aria-label="t('ma.openInMA')"
            @click="openInMA(group.id)"
          >
            <ExternalLink class="size-4" aria-hidden="true" />
          </button>
        </div>
        <ul class="flex flex-wrap gap-1.5 px-4 pt-1 pb-3" :aria-label="t('ma.groups.members')">
          <li v-for="member in group.members" :key="member.id">
            <SbBadge :tone="memberTone(member)" size="sm" dot :title="member.name ?? member.id">
              {{ memberName(member.name, member.id) }}
            </SbBadge>
          </li>
        </ul>
        <div class="border-t border-border px-4 py-3">
          <MaNowPlaying :group-id="group.id" />
        </div>
      </SbCard>
    </template>

    <SbEmptyState
      v-else
      :title="t('ma.groups.empty')"
      :description="t('ma.groups.emptyDesc')"
    >
      <template #icon>
        <SpeakerMultipleIcon class="h-16 w-16" aria-hidden="true" />
      </template>
      <template #action>
        <SbButton variant="primary" :loading="ma.discovering" @click="discoverGroups">
          {{ t('ma.groups.discover') }}
        </SbButton>
        <SbButton v-if="maPlayersUrl" variant="outline" class="ml-2" @click="createInMA">
          {{ t('ma.groups.create') }} ↗
        </SbButton>
      </template>
    </SbEmptyState>
  </div>
</template>
