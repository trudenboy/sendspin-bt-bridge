<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import SpeakerActionsMenu from "./SpeakerActionsMenu.vue";
import DevicePlayerPanel from "./DevicePlayerPanel.vue";
import SourceCommandError from "./SourceCommandError.vue";
import { BatteryLow, BatteryMedium, BatteryFull } from "lucide-vue-next";
import DeviceCardShell from "./card/DeviceCardShell.vue";
import { playerCardView, sourceToggleAction } from "./card/viewModels";
import { SbBadge } from "@/kit";
import StatusState from "@/components/StatusState.vue";
import { useBridgeStore } from "@/stores/bridge";
import { useSourceStore } from "@/stores/source";
import { useNotificationStore } from "@/stores/notifications";
import { headsetMicId, sourceToggle } from "@/utils/sourceMode";
import type { Device } from "@/api/types";

const props = withDefaults(
  defineProps<{
    device: Device;
    selectable?: boolean;
    selected?: boolean;
    density?: 'comfortable' | 'compact';
  }>(),
  { selectable: false, selected: false, density: 'comfortable' },
);

const emit = defineEmits<{
  openDetail: [id: string];
  toggleSelect: [id: string];
}>();

const { t } = useI18n();
const bridge = useBridgeStore();
const source = useSourceStore();
const notifications = useNotificationStore();

/**
 * One control, two directions. It is the shell's primary action — the same
 * footer button on the same card — labelled "Source" here and "Back to
 * playback" once the card has moved to the Sources section.
 */
const featureEnabled = computed(
  () => !!bridge.bridge?.sendspin_source?.enabled,
);
/** The multi-second HFP switch this card is waiting on, if any. */
const transition = computed(() =>
  source.transitionFor(props.device.bluetooth?.mac),
);
/** The refusal of this card's last source command, shown on the card itself. */
const failure = computed(() => source.failureFor(props.device.bluetooth?.mac));
const toggle = computed(() =>
  sourceToggle(props.device, {
    featureEnabled: featureEnabled.value,
    mode: "player",
    switching: transition.value !== null,
  }),
);
const view = computed(() => {
  const base = playerCardView(props.device, transition.value);
  const primary = sourceToggleAction("source-mode", toggle.value);
  return primary ? { ...base, primary } : base;
});
const microphone = computed(
  () => props.device.bluetooth?.microphone_available === true,
);
const battery = computed(() => props.device.bluetooth?.battery_level ?? null);
const BatteryIcon = computed(() => {
  const level = battery.value;
  if (level == null) return null;
  if (level < 20) return BatteryLow;
  if (level <= 50) return BatteryMedium;
  return BatteryFull;
});
const batteryTone = computed(() => {
  const level = battery.value;
  if (level == null) return "neutral" as const;
  if (level < 20) return "error" as const;
  if (level <= 50) return "warning" as const;
  return "success" as const;
});
const accentColor = computed(
  () => props.device.playback.color?.accent ?? props.device.playback.color?.primary ?? null,
);

function onOpen(id: string) {
  emit("openDetail", id);
}
function onToggle(id: string) {
  emit("toggleSelect", id);
}

/** Make this player's microphone the one active input; the player itself stops. */
async function onAction(id: string) {
  if (id !== "source-mode") return;
  const mac = props.device.bluetooth?.mac;
  if (!mac) return;
  try {
    await source.selectInput(headsetMicId(mac));
  } catch {
    notifications.error(t("devices.sources.toggleFailed"));
  }
}
</script>

<template>
  <DeviceCardShell
    :view="view"
    :density="density"
    :accent-color="accentColor"
    :class="{ 'opacity-60': !device.enabled }"
    :selectable="selectable"
    :selected="selected"
    @open-card="onOpen"
    @toggle-select="onToggle"
    @action="onAction"
  >
    <template #menu><SpeakerActionsMenu :device="device" /></template>
    <template #badges>
      <StatusState kind="bluetooth" :status="device.links.bluetooth" only-if-not-ok />
      <StatusState kind="audio_link" :status="device.links.audio_link" only-if-not-ok />
      <SbBadge v-if="battery != null && BatteryIcon" data-battery-badge size="sm" :tone="batteryTone" :title="t('device.battery', { level: battery })">
        <component :is="BatteryIcon" class="size-3" aria-hidden="true" />
        {{ battery }}%
      </SbBadge>
      <SbBadge v-if="microphone" size="sm" tone="info">{{ t("device.microphone") }}</SbBadge>
    </template>
    <template #context><DevicePlayerPanel :device="device" :compact="density === 'compact'" :volume="density !== 'compact'" /></template>
    <template #extra>
      <SourceCommandError v-if="failure" :failure="failure" />
    </template>
  </DeviceCardShell>
</template>
