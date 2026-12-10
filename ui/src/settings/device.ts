/**
 * Per-speaker settings (an entry of ``players``), grouped the way the
 * device drawer shows them. Checked against the ``Player`` schema by
 * a unit test, like the bridge layout. Text: ``settings.device.<key>``.
 */
import { getPath, type ConfigDoc, type FieldDef } from './layout'
import { PLAYER_FIELD_META, PULSE_SINK_DEFAULTS, PULSE_SINK_EXCLUDED_OPTIONS } from './schemaMeta'

export { PULSE_SINK_DEFAULTS, PULSE_SINK_EXCLUDED_OPTIONS }

const idle = (mode: string) => (d: ConfigDoc) => (d.idle_mode ?? 'default') === mode

export type PlayerBackend = 'bluetooth_a2dp' | 'pulse_sink'

/** A player field; ``backend`` limits it to one kind of player (all by default). */
export interface DeviceField extends FieldDef {
  backend?: PlayerBackend
}

export interface DeviceGroup {
  id: 'speaker' | 'idle' | 'sync'
  fields: DeviceField[]
}

/** The kind of a config entry; entries without a backend are Bluetooth speakers. */
export function playerBackend(doc: ConfigDoc): PlayerBackend {
  return getPath(doc, 'backend.type') === 'pulse_sink' ? 'pulse_sink' : 'bluetooth_a2dp'
}

/** Whether the field applies to this player's backend and its own visibility rule. */
export function deviceFieldVisible(f: DeviceField, doc: ConfigDoc): boolean {
  return (!f.backend || f.backend === playerBackend(doc)) && (!f.visible || f.visible(doc))
}

/** The field as this player shows it: options and displayed default per backend. */
export function deviceFieldFor(f: DeviceField, doc: ConfigDoc): DeviceField {
  if (playerBackend(doc) !== 'pulse_sink') return f
  const drop = PULSE_SINK_EXCLUDED_OPTIONS[f.key]
  const out: DeviceField = { ...f }
  if (drop && f.options) out.options = f.options.filter((o) => !drop.includes(o))
  if (f.key in PULSE_SINK_DEFAULTS) out.default = PULSE_SINK_DEFAULTS[f.key]
  return out
}

function hydrateDeviceField(f: DeviceField): DeviceField {
  const meta = PLAYER_FIELD_META[f.key]
  if (!meta) return f
  return {
    ...f,
    ...(f.min === undefined && meta.min !== undefined ? { min: meta.min } : {}),
    ...(f.max === undefined && meta.max !== undefined ? { max: meta.max } : {}),
    ...(f.options === undefined && !f.optionsFrom && meta.options !== undefined ? { options: meta.options } : {}),
    ...(f.default === undefined && 'default' in meta ? { default: meta.default } : {}),
  }
}

const RAW_DEVICE_GROUPS: readonly DeviceGroup[] = [
  {
    id: 'speaker',
    fields: [
      { key: 'name', kind: 'text' },
      { key: 'backend.adapter', kind: 'select', optionsFrom: 'adapters', nullable: true, backend: 'bluetooth_a2dp' },
      { key: 'backend.sink', kind: 'select', optionsFrom: 'sinks', backend: 'pulse_sink' },
      { key: 'room_name', kind: 'text' },
      { key: 'room_id', kind: 'text', advanced: true },
      { key: 'volume_controller', kind: 'select', default: 'pa', advanced: true },
      // Off by default: HFP is used only for the microphone or an external call.
      { key: 'allow_call_mode', kind: 'toggle', default: false, backend: 'bluetooth_a2dp' },
      { key: 'listen_port', kind: 'number', nullable: true, placeholder: 'auto', advanced: true },
    ],
  },
  {
    id: 'idle',
    fields: [
      { key: 'idle_mode', kind: 'select', default: 'default' },
      { key: 'power_save_delay_minutes', kind: 'number', unit: 'min', visible: idle('power_save') },
      { key: 'idle_disconnect_minutes', kind: 'number', unit: 'min', visible: idle('auto_disconnect') },
      { key: 'start_in_standby', kind: 'toggle', default: false, backend: 'bluetooth_a2dp' },
      { key: 'keep_alive_method', kind: 'select', default: 'infrasound', visible: idle('keep_alive') },
      { key: 'keepalive_interval', kind: 'number', unit: 's', visible: idle('keep_alive') },
      { key: 'warm_hold_seconds', kind: 'number', unit: 's', advanced: true },
    ],
  },
  {
    id: 'sync',
    fields: [
      { key: 'static_delay_ms', kind: 'number', step: 10, unit: 'ms' },
      { key: 'min_buffer_ms', kind: 'number', step: 50, unit: 'ms', default: 250, advanced: true },
      { key: 'required_lead_time_ms', kind: 'number', step: 50, unit: 'ms', default: 250, advanced: true },
    ],
  },
]

export const DEVICE_GROUPS: readonly DeviceGroup[] = RAW_DEVICE_GROUPS.map((g) => ({
  ...g,
  fields: g.fields.map(hydrateDeviceField),
}))

/** Keys the drawer edits elsewhere (status switches, calibration) or never edits. */
export const DEVICE_MANAGED_KEYS: readonly string[] = [
  // Identity and backend (type / MAC) are fixed once a player exists.
  'id',
  'backend',
  'enabled',
  // Applied at once from its own switch (PATCH), not saved with the form.
  'playout_sync_enabled',
  // Not edited in the app: the bind address and the format hint.
  'listen_host',
  'preferred_format',
  // Derived by the bridge from idle_mode / keepalive_interval.
  'keepalive_enabled',
  // Written by calibration and delay reports.
  'static_delay_source',
  'static_delay_codec',
  'static_delay_calibrated_at',
]

export const DEVICE_FIELDS: readonly DeviceField[] = DEVICE_GROUPS.flatMap((g) => g.fields)
