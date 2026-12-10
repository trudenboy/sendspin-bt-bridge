<script setup lang="ts">
import { RouterView, useRoute } from 'vue-router'
import { computed, provide, watch, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBridgeStore } from '@/stores/bridge'
import AppHeader from '@/components/layout/AppHeader.vue'
import AppSidebar from '@/components/layout/AppSidebar.vue'
import RestartBanner from '@/components/layout/RestartBanner.vue'
import ConnectionBanner from '@/components/layout/ConnectionBanner.vue'
import AuthWarningBanner from '@/components/layout/AuthWarningBanner.vue'
import MobileNav from '@/components/layout/MobileNav.vue'
import RuntimeRow from '@/components/layout/RuntimeRow.vue'
import UpdateDialog from '@/components/UpdateDialog.vue'
import ConfirmHost from '@/components/ConfirmHost.vue'
import ShortcutsDialog from '@/components/ShortcutsDialog.vue'
import { SbToastContainer } from '@/kit'
import { KIT_LABELS_KEY, kitLabelsFrom } from '@/kit/labels'
import { useConfigStore } from '@/stores/config'
import { setTechnicalDetailsDefault } from '@/composables/useTechnicalDetails'
import { useTheme } from '@/composables/useTheme'
import { useKeyboardShortcuts } from '@/composables/useKeyboardShortcuts'
import { useMaAutoConnect } from '@/composables/useMaAutoConnect'

useTheme()
useKeyboardShortcuts()
// In the Home Assistant add-on: sign in to Music Assistant on any page, and again when the bridge loses it.
useMaAutoConnect()

const route = useRoute()
const { t, locale } = useI18n()
const bridge = useBridgeStore()
provide(KIT_LABELS_KEY, computed(() => kitLabelsFrom(t)))

// Screen readers pick the voice from <html lang>; the tab title names the page and bridge.
watchEffect(() => {
  document.documentElement.lang = locale.value
  const page = route.meta.title ? t(route.meta.title) : ''
  const name = bridge.bridge?.name || t('app.title')
  document.title = page ? `${page} — ${name}` : name
})

const { embedded } = useTheme()
const hideNav = computed(() => route.meta.hideNav === true)

// The bridge's saved "technical details" default applies until this browser chooses.
const configStore = useConfigStore()
watch(
  () => configStore.originalConfig?.SHOW_TECHNICAL_DETAILS ?? bridge.bridge?.show_technical_details,
  (v) => setTechnicalDetailsDefault(v),
  { immediate: true },
)
watch(
  hideNav,
  (hidden) => {
    if (!hidden && !configStore.config) void configStore.fetchConfig()
  },
  { immediate: true },
)

</script>

<template>
  <div class="min-h-screen bg-surface">
    <a
      href="#main-content"
      class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:rounded-md focus:bg-surface-card focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-text-primary focus:shadow-lg"
    >
      {{ t('a11y.skipToContent') }}
    </a>
    <AppHeader v-if="!hideNav" />
    <div :class="[hideNav ? '' : embedded ? 'pt-11' : 'pt-16']">
      <RuntimeRow v-if="!hideNav" class="hidden md:block" />
      <RestartBanner v-if="!hideNav" />
      <ConnectionBanner v-if="!hideNav" />
      <AuthWarningBanner v-if="!hideNav" />
      <div class="flex">
        <AppSidebar v-if="!hideNav" class="sticky top-(--sb-header-h) hidden lg:flex" />
        <main id="main-content" tabindex="-1" class="min-h-screen min-w-0 flex-1 px-4 pt-6 pb-24 focus:outline-none sm:px-6 lg:pb-10">
          <div class="mx-auto w-full max-w-7xl">
            <RouterView />
          </div>
        </main>
      </div>
    </div>

    <MobileNav v-if="!hideNav" class="lg:hidden" />
    <UpdateDialog />
    <ConfirmHost />
    <ShortcutsDialog />
    <SbToastContainer />
  </div>
</template>
