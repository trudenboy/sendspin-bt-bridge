# План рефакторинга синхронизации и калибровки звука (`beta`)

## 1. Цель и архитектурная граница

Убрать дублирование функциональности, уже реализованной или внедряемой в Music Assistant / Sendspin (акустическая калибровка колонок, мастер настройки групп, клик-треки, телефонная запись, room correction), и сосредоточить `sendspin-bt-bridge` на том, что **не решается на стороне MA/Sendspin**:

1. **Точное локальное воспроизведение и устранение джиттера хост-стека (PulseAudio/PipeWire + BlueZ + HCI)** — через `PlayoutEngine` + `AirSensor`, приведённые к простому физическому инварианту **$H \to 0$** без хранения $L_{\text{as}}$ и $D_{\text{ref}}$.
2. **Бесшовный транспорт Sendspin (`aiosendspin 13.1.0`)** — корректная обработка `stream/clear` (включая `from_timestamp` для Live DSP MA `#8353`/`#8362` и seek/skip MA `#8842`) и **warm-hold** (удержание открытого `pulsesink` между короткими паузами / свипами с настраиваемым `warm_hold_seconds` в расширенных параметрах устройства).
3. **Совместимость с MA Calibration (`#7976`) и Room Correction (`#8356–#8363`)** — защита от перезаписи `static_delay_ms = 0` во время калибровки MA и автоматический *measurement-safe* режим (заморозка rate/jump и удлинённый warm-hold во время замеров Room Correction).

## 2. Утверждённые решения (`beta`, breaking changes допустимы)

1. **`SYNC_PROFILES` удаляется полностью** — калибровка колонок покрывается MA Sendspin Sync (`#7976`), переключение профилей комнаты — MA Room Correction (`#8362`).
2. **USB-микрофон хоста → MA `/room_correction/capture` отложен** до мержа `music-assistant/server#8359–#8363`.
3. **`warm_hold_seconds` вынесен в расширенные параметры устройства** (группа `idle`, `0..300` с, по умолчанию `30` с; автоматически `120` с в `measurement_mode`; ограничен `idle_mode` `power_save` / отключён при `auto_disconnect`).
4. **Инвариант `AirSensor` / `AirBias`:** $H = t_{\text{air}} - s = e_{\text{pulse}} + P$, $b = e_{\text{pulse}} - H = -P \to H = 0$. Двойная компенсация $L_{\text{as}}$ / $D_{\text{ref}}$ устраняется полностью; лёгкий кэш хост-офсета `air_host_offset` хранится только в volatile `PLAYER_STATE` (`n >= 3`, `MAD <= 15 ms`, без правки настроек игрока).
5. **Удаляются дублирующие подсистемы:** `src/sendspin_sync/`, `src/sendspin_bridge/sync_tuning/`, `application/sync_tuning.py`, `api/routers/sync.py`, `bridge/calibration_metronome.py`, `playout/air_learned.py`, deprecated `/calibration/metronome` & `/calibration/sessions*`, UI `/sync` (`SyncView.vue`, `components/sync/*`). Сохраняются только `GET /calibration/tone.wav` и `POST /calibration/play` для теста колонки при добавлении.
6. **Апгрейд транспорта:** `aiosendspin==13.1.0` (`StreamClearMessage` с `roles` и `from_timestamp`, Noise encryption совместимо с MA `#8842`).

## 3. Фазы реализации

### Фаза 1. Удаление дублирующих подсистем калибровки и Sync Wizard
- Удалить `src/sendspin_sync/`, `src/sendspin_bridge/sync_tuning/`, `application/sync_tuning.py`, `api/routers/sync.py`, `bridge/calibration_metronome.py`, `playout/air_learned.py` и их тесты.
- Очистить `pyproject.toml`, `api/app.py`, `api/routers/diagnostics.py`, `application/calibration.py`, `services/audio/latency_calibration.py`, `services/audio/speaker_timing.py`, `bridge/client.py`.
- Очистить схему конфига (`config/players.py`, `config/schema.json`, `config/migration.py`, `application/*`): убрать `SYNC_PROFILES`, `air_to_sound_latency`, `air_learned_latency`, `calibration_bed`; добавить `Player.warm_hold_seconds` и volatile `PlayerState.air_host_offset`.

### Фаза 2. Обновление `aiosendspin==13.1.0` и `stream/clear(from_timestamp)`
- Обновить `pyproject.toml`, `services/source/client.py` (`AIOSENDSPIN_PIN`), `uv.lock`, `requirements.txt`.
- Адаптировать `bridge_daemon.py` (`_on_stream_clear`), `PlayoutScheduler.clear(from_play_us=...)`, `PlayoutEngine.clear`, `PlayoutPlayer.clear`, `StreamPlayer.clear`.

### Фаза 3. Перепроектирование `AirSensor` + `AirBias` на чистый инвариант $H \to 0$
- Упростить `air_sensor.py` (`host_placement_ms` / $H$, без `L_as` / `d_out_us`).
- Переписать `air_bias.py`: $b = e_{\text{pulse}} - H = -P$, кламп `±300 ms`, стартовый сид из `PLAYER_STATE["air_host_offset"]`, мягкая коррекция до `15 ms`, сброс `_last_air_error_us` на разрывах и устаревании, `state = "held"` в тишине/`warm-hold`.
- Заменить IPC `SetAirCalibration` → `SetAirHostOffset`.

### Фаза 4. Исправление багов `PlayoutEngine`, `PlayoutScheduler`, `LoopController`, `GstOutput` + Warm-Hold
- Исправить `air_vetoes_steady_jump` (проверка знака + отложенный `commit_jump` без ложного сброса `placed()`).
- Гарантировать сброс `self._rate = 0.0` на всех ранних возвратах и при `measurement_mode=True`.
- Исправить `resync(shift_us != 0)` (аккумуляция `pending_jump`).
- Заменить вставку цифровых нулей при `rate < 0` в `PlayoutScheduler` на интерполяцию / ZOH кадра; сохранять очередь при `set_format()`.
- Исправить ложный `stall` на `pre-open` (`set_format=False`) в `PlayoutPlayer._tick()`.
- Реализовать `warm-hold` (`PlayoutPlayer.end_stream()` + таймер `_warm_hold_handle` в `bridge_daemon.py` с учётом `warm_hold_seconds`, `idle_mode`, `measurement_mode`) и диагностическое предупреждение при `declared_lead_time_ms + static_delay_ms > 1500 ms`.

### Фаза 5. Интеграция с MA Calibration (`#7976`) и Room Correction (`#8356–#8363`)
- В `ma_monitor.py`: обработка `room_correction_session_updated` → `measurement_mode` (с TTL 600 с и сбросом при disconnect) и helper `is_sendspin_calibration_active(player_id)` (`sendspin/calibration/session`).
- В `speaker_timing.py`: при `observe_server(0)` и активной калибровке MA не перезаписывать `static_delay_ms = 0` в `config.json` и включать `measurement_mode`.
- IPC-команды `SetMeasurementMode` и `SetWarmHoldSeconds`.

### Фаза 6. Web UI (`ui/`), OpenAPI и Changelog
- Удалить `SyncView.vue`, `components/sync/*`, `api/sync.ts`, `stores/sync.ts`, `sync/*`, маршрут `/sync`.
- В `ui/src/settings/device.ts` добавить `warm_hold_seconds` в группу `idle` (`advanced: true`).
- Обновить `DeviceTimingPanel.vue` (чистая телеметрия $H$, `air_bias_ms`, `warm_hold_active`, `measurement_mode`, ссылка на MA `/#/settings/sendspin/sync`).
- Перегенерировать OpenAPI + `schema.d.ts`, пересобрать UI, обновить `CHANGELOG.md`, прогнать полный CI-набор проверок.
