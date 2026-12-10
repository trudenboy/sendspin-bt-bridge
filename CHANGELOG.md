# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.3.1-beta.6] - 2026-12-10

### Added

- Playback startup diagnostics now warn when an active Bluetooth audio sink reports zero sink latency, helping identify a stalled A2DP transport or Bluetooth adapter that needs a speaker reconnect or adapter restart.

### Changed

- The playout synchronization engine now falls back automatically to the legacy player when an audio sink suffers chronic underrun starvation within a short window instead of repeating recovery jumps indefinitely.

### Fixed

- Non-audio stream start messages (such as album artwork or visualizer streams opened while idle) no longer mark speakers as playing, preventing false zombie-playback daemon restarts and skipped Music Assistant device metadata refreshes.
- Pre-opening a playout output while idle no longer emits an empty stream-start timing diagnostic line before audio starts, and logs accurately when a real audio stream arrives while pre-opening is still in progress.

## [3.3.1-beta.5] - 2026-12-10

### Added

- Per-device settings updates can now be saved directly from the web interface without resending the full bridge configuration.

### Changed

- Consolidated bridge configuration validation, defaults, and schema metadata into a single source of truth so settings forms and API responses stay consistent.
- Hardened parent-to-daemon command validation and runtime state ownership across speakers, playback controls, and Music Assistant standby wake handling.

### Fixed

- Plain-text diagnostics reports now display the actual Music Assistant now-playing and sync-group member playback states instead of `?`.

## [3.3.1-beta.4] - 2026-12-10

### Added

- Automatic local Home Assistant add-on pairing so unpaired speakers can pair with Music Assistant without entering a PIN when running on Supervisor.
- Multichannel group speaker assignments now survive bridge restarts and reconnects.
- Native Leave group control on speaker group chips, explicit Close action and abort diagnostics in the pairing PIN banner, and an active calibration notice in speaker timing settings that locks manual delay edits and warns when a speaker is muted or at zero volume.

### Changed

- Active Music Assistant Sendspin calibration sessions now freeze synchronization adjustments across all participating speakers (including speakers at zero delay), preserve that state through repeated measurement rounds, and persist a finalized zero-millisecond delay only when calibration finishes.
- Server-initiated volume and mute commands now wait for PulseAudio confirmation before reporting state back to Music Assistant, rolling back if the audio sink rejects the update.
- Active Sendspin source streams now detect digital silence via peak level hysteresis and report signal absence after a short hold while still resuming immediately when audio returns.
- Speakers now report temporary output unavailability to Music Assistant on audio sink loss and restoration.

### Fixed

- Links from the web interface to Music Assistant (Sendspin Sync calibration, group pages, and player settings) now open through the active Home Assistant Ingress origin when viewed inside Home Assistant, preserving HTTPS access for browser microphone calibration.
- Track transitions and empty artwork updates now clear stale album cover art and accent colors before the next track's metadata arrives.

## [3.3.1-beta.3] - 2026-12-10

### Added

- Compact display density mode for both Grid and List views, including a horizontal inline expanded row layout with seekable progress and quick actions.
- Animated equalizer playback indicator in place of the speaker icon on active players in both Grid and List views.
- Full player-area artwork color tinting across Grid cards and expanded List rows, with automatic color extraction from track artwork when the server does not send a color palette.

### Changed

- Simplified player cards and expanded List rows by removing duplicate status badges and chips, organizing comfortable card transport controls into a dedicated row, and refreshing the Groups icon to match Music Assistant.
- Demo mode tracks now include album names and cover accent colors for local UI previews.

### Fixed

- Fixed the "Show technical details by default" setting so the web interface applies the configured server default on load, clears stale browser overrides when the setting changes, and offers a one-click reset to the server default in the header.

## [3.3.1-beta.2] - 2026-12-10

### Changed

- Bluetooth AVRCP/MPRIS speaker displays now receive track metadata, playback state, and volume directly from the Sendspin protocol instead of polling Music Assistant queues.
- The Music Assistant live monitor now runs automatically whenever Music Assistant API credentials are configured, focusing on sync groups, Room Correction measurement mode, and Sendspin calibration protection without polling solo player queues.

### Removed

- Removed the obsolete Volume via Music Assistant, Mute via Music Assistant, and Live updates from Music Assistant toggles from Settings, configuration schema, and add-on documentation (legacy configuration files containing these keys continue to load cleanly).

## [3.3.1-beta.1] - 2026-12-10

### Added

- Native Sendspin album artwork streaming, dynamic track color accents on player cards, relative ±10 s seek controls, native seek-range bounds, live stream indicator, playback speed display, multichannel group badges, and pairing code banner with one-click copy.
- Full Grid and List player parity: comfortable Grid cards now include full transport, seek, queue, volume, and Bluetooth battery controls; collapsed List rows show track summary, paused Play/Pause, and pairing code badges, while expanded List rows add the Source-mode toggle; group chips offer a popover with native group volume, mute, and group switching.
- Web UI quality-of-life additions: unauthenticated mode warning banner, timezone picker with search, guidance notification preferences, Home Assistant area mapping editor, first-run onboarding checklist, keyboard shortcuts, and expanded device detail drawer metadata.

### Changed

- Player playback metadata, track progress, artwork, buffering state, seek bounds, queue controls, and group/all playback commands now use the Sendspin protocol natively instead of falling back to the Music Assistant API.
- Improved accessibility and ergonomics across dialogs, drawers, dropdowns, filter bars, and touch targets.

### Removed

- Removed legacy Music Assistant API fallbacks from individual player cards, progress bars, seek bounds, and group playback controls (sync-group management remains in the Groups view).

### Fixed

- Fixed native track progress stalling when server updates omit an explicit progress timestamp, and aligned elapsed-time ticking with variable playback speeds.

## [3.3.0-beta.1] - 2026-12-09

### Added

- Bluetooth and audio outputs now keep their sink open for a configurable warm-hold period (`warm_hold_seconds`, default 30 s in advanced idle settings) so back-to-back tracks and calibration sweeps start without a cold stream reopen.
- Music Assistant Room Correction sessions and active Sendspin calibrations now automatically place affected speakers into measurement-safe mode, freezing rate/jump adjustments and extending warm-hold while measurements run.
- Playout diagnostics now log a warning when a speaker's declared lead time plus static delay exceeds 1500 ms.

### Changed

- Upgraded the Sendspin transport dependency to `aiosendspin` 13.1.0 and added partial `stream/clear` (`from_timestamp`) splice support so live DSP updates and seeks trim only queued audio from the cut point onward.
- Redesigned the Bluetooth air sensor to eliminate host-side audio placement offset directly toward zero while Music Assistant owns speaker acoustic delay compensation, backed by a volatile per-session host-offset cache.
- Device Timing and Sync Groups views now link directly to Music Assistant's built-in Sendspin Sync calibration settings.

### Removed

- Removed the built-in Sync Wizard, sync profiles, click-track acoustic calibration, and stored air-to-sound/learned latency settings in favor of Music Assistant Sendspin Calibration and Room Correction; kept the onboarding speaker test tone.

### Fixed

- Prevented false steady-jump veto and reset cycles, smoothed negative playout rate adjustments via frame interpolation instead of digital zeros, preserved queued audio across mid-stream format changes, and fixed false stall detection on pre-opened sinks.
- Prevented Music Assistant Sendspin calibration from overwriting a speaker's saved `static_delay_ms` with `0` during active calibration sessions.

## [3.2.0-beta.29] - 2026-12-09

### Added

- Web UI bind address can now be restricted to a specific IP address or `localhost` via the `WEB_HOST` environment variable or configuration option (non-Home Assistant add-on deployments).
- Bluetooth players can now be configured with `start_in_standby` so a bridge restart parks the player on the standby sink instead of grabbing the speaker over Bluetooth before Music Assistant starts playback.
- Speakers using `auto_disconnect` idle mode now park on the standby sink after an unexpected Bluetooth disconnect as well, keeping the player visible in Music Assistant for play-triggered wake instead of tearing it down.

## [3.2.0-beta.28] - 2026-12-08

### Changed

- The Sendspin library and Music Assistant client are updated for Music Assistant 2.11 (`aiosendspin` 12.1.1 and `music-assistant-client` 1.10.0), and Python 3.13+ is now required.

### Removed

- Built-in anonymous GitHub issue submission has been removed; bug reports now use the diagnostics download and direct GitHub issue flow.

### Fixed

- Containers started without optional Bluetooth capabilities (`CAP_NET_ADMIN` or `CAP_NET_RAW`) now start cleanly and degrade RSSI and AVRCP monitoring instead of entering a restart loop.
- Starting the bridge on a host with a physical default audio output no longer switches the system default sink to the bridge's fallback null sink.
- Restoring a previously released Bluetooth speaker at startup no longer triggers a blocking disconnect on the event loop.
- Leaving the Bluetooth adapter set to the default controller now resolves its controller name reliably instead of leaving it blank.

### Security

- Removed the embedded GitHub App private key from Docker images and release workflows.
- Saving configuration no longer allows overwriting server-owned signing keys or password hashes, redacts the Music Assistant API token on read, and excludes bearer token hashes from configuration exports.
- Home Assistant Ingress authentication and add-on pairing now accept requests only from Home Assistant Supervisor and Core, and the Home Assistant add-on panel is restricted to administrators.
- Artwork proxying now serves only raster image formats with a sandboxed Content-Security-Policy, and MQTT and Sendspin connection tests plus redirect handling enforce network safety rules.

## [3.2.0-beta.27] - 2026-11-09

### Added

- Group sync can verify the applied compensation with a fresh phone or bridge-input recording, reporting the measured residual without applying another proposal. Predictions are labelled as predictions; a partial check, skipped missing speaker or timing change during the check cannot report success.

### Fixed

- Cancelling a group-sync measurement stops its bridge-input recorder promptly, including while the microphone is still opening. Recording no longer blocks another group's upload from being decoded, and a disconnected request cannot release the session's recording lock while its worker is still running.
- Saving an old configuration no longer overwrites newer speaker compensation, buffers or air calibrations. Player documents carry a revision; stale saves are refused with a reload message, older clients retain current timing, and bridge-only settings saves keep players added or changed while validation ran.
- Speaker timing changes share validation, live application and persistence across the Timing panel, Home Assistant and automatic initialization. External edits are refused during group tuning, and a delay changed directly in Music Assistant invalidates the old measurement before planning or applying it. Delayed observations cannot overwrite newer manual settings.
- Bluetooth delay suggestions and automatic initialization no longer add an absolute delay on top of group-relative, manual or air-targeted compensation. Automatic suggestions wait until Music Assistant has supplied the speaker identity and group context.

## [3.2.0-beta.26] - 2026-11-07

### Fixed

- A new `PULSE_LATENCY_MSEC` saved in Settings now takes effect when the speakers restart, instead of only after the whole bridge restarts; its lowest accepted value is 1 ms everywhere.
- The latency assistant in Diagnostics now sees the latency compensation each speaker has, instead of reporting a tuned multi-room group as having none and suggesting a larger PulseAudio buffer.
- A local audio output's latency compensation and buffer settings set in its Timing panel are now saved and survive a restart, as a Bluetooth speaker's always were.
- Group sync measures quiet clicks precisely even when the microphone adds a DC offset or mains hum, instead of falling back to its coarser estimate.
- Group sync measures a noisy room from a phone or bridge-input recording instead of reporting every speaker as not heard: when no single click stands out, the sequence is placed from all the clicks together.
- Group sync compensates for a recording clock running slightly fast or slow when several speakers' clicks confirm the same rate, so speakers measured later in the sequence are not skewed by it.
- Keep-awake audio stops when group tuning finishes or times out, and tuning another group no longer stops the first group's keep-awake audio.
- Manual tuning now explains that delay changes are applied and saved live, even when the page closes; Finish tuning stops the clicks, while Discard changes explicitly restores the starting values.
- The air sensor recognises 12-block SBC at 44.1 and 48 kHz, requires a valid frame before identifying a new SBC stream, and counts truncated monitor records instead of using incomplete data.

## [3.2.0-beta.25] - 2026-11-07

### Fixed

- The Diagnostics page, the guidance and recovery panels and the diagnostics bundle attached to a bug report now report the same health as the header: disabled speakers no longer turn "All devices disabled" into "Waiting for setup", and the recovery and latency panels use the same host check the header does.
- A speaker's state badge, its Bluetooth chip, the list filters and the fleet counts now agree: a speaker waking from standby reads Reconnecting and Connecting rather than Reconnecting beside Standby, and a speaker whose Bluetooth link is down is never shown as Ready or counted as connected.
- Group sync no longer measures the wrong speakers when the last speaker in the sequence stays silent (muted, asleep or at volume 0): each speaker's phase is taken from its own solo, and a recording whose timing cannot be told apart is reported as not heard instead of being guessed.
- Saving a bridge setting no longer puts back a speaker's latency compensation, air calibration or learned latency from the moment the Settings page was opened.
- Measuring a speaker again, or skipping it, after group sync has proposed delays withdraws that proposal, so applying always writes delays computed from the latest measurements.
- A group sync sequence no longer fails part-way with "clicker stopped" late in the click track: when the clicks would end before the last speaker's solo, they start over before the sequence begins (skipped speakers stay skipped), and a sequence too long for the click track is refused up front.
- Measuring a group with a bridge input now records the whole sequence: the bridge starts recording before the first speaker plays and stops only after the last one has finished, and uses the moment it started recording to tell which speaker played when.
- Recording the same group sync sequence again no longer throws away speakers the first recording heard when the second one hears fewer, and measuring with this device's microphone after a sequence starts a fresh round instead of comparing phases taken on two different clocks.

## [3.2.0-beta.24] - 2026-11-06

### Added

- Group sync can measure with any input the bridge knows — a line-in, a headset microphone or a paired phone — instead of requiring a phone browser. The input is borrowed for the measurement, so whatever you were listening to keeps playing.
- A device that can carry input now has a **Source** switch on its own card. Turning it on moves the card into Sources, stops its player and shows the input's gain, mute and a live level; turning it off returns the device to playback with its A2DP output restored.
- The Sources section shows what is an input right now — paired phones, saved line-in and microphone inputs, and devices switched into source mode — with their input gain, mute and level.

### Changed

- A speaker's microphone is no longer a separate entry in Sources: it is that device's card in source mode, so one device never appears twice with two different actions.
- Device counts, the filter bar and the empty state follow the section a card is currently in, and bulk volume/mute skip devices in source mode while keeping them visible.
- Bluetooth source pairing stays open when switching pages or closing the input picker, until pairing succeeds, it is cancelled, or its window expires. Settings and device pages share the same pairing countdowns.

### Fixed

- A headset microphone input is found on hosts where `wpctl status` prints the device's name instead of the node name: discovery now reads the authoritative node list from `pw-dump` and falls back to `wpctl`.
- Source inputs and hardware status share discovery results, so newly paired or forgotten devices appear consistently and failed refreshes retain the last known hardware state.
- Leaving headset microphone mode resumes music only after the A2DP output is confirmed ready. A failed restoration keeps playback stopped and reports an error for manual recovery.

## [3.2.0-beta.23] - 2026-11-05

### Fixed

- With two or more speakers, clicking a card now opens its details even though the bulk-selection checkbox is visible. The checkbox still selects; it no longer turns the whole card into a selection toggle.

## [3.2.0-beta.22] - 2026-11-05

### Fixed

- Clicking a speaker card now reliably opens the right-hand details panel again, including when several speakers are shown.
- The List view keeps its familiar columns (name, status, volume, transport, adapter, actions); the unified cards are the Grid view.

### Changed

- The device drawer now uses the same identity, role and status header as the card.

## [3.2.0-beta.21] - 2026-11-05

### Changed

- Player, disabled, Bluetooth and source cards now share one visual shell: identity, a single semantic status, one role badge, room/adapter/short id, one reserved context line and consistent actions.
- Player cards are summary-first: now playing and play/pause stay on the card, while volume, seek, queue controls and technical chips live in the detail drawer.
- Bluetooth device actions (Add as speaker, Disconnect, Forget) moved to the card's overflow menu; the primary action is Connect or Details.
- Source cards use the same shell and keep Use/Active as the primary action.

### Fixed

- Selecting cards for bulk actions no longer conflicts with opening device details.

## [3.2.0-beta.20] - 2026-11-05

### Changed

- The audio source is now labelled **Experimental** throughout Settings, Sources and Add device. It remains off by default.
- The Sponsor and Help buttons are available again in the Home Assistant ingress header.

## [3.2.0-beta.19] - 2026-11-03

### Fixed

- Source status no longer reads the PulseAudio card list on the bridge event loop. The repeated "coroutine was never awaited" warnings are gone, and opening the Devices page cannot stall audio handling.

## [3.2.0-beta.18] - 2026-11-03

### Added

- Headset microphones now appear as an audio source input. Selecting one switches the headset from A2DP music to the HFP profile, captures the microphone into Music Assistant, and returns it to A2DP when the source stops.
- A headset microphone cannot be selected as the Music Assistant playback target while it is capturing, preventing an acoustic feedback loop.

### Changed

- Per-device settings now use **Allow call mode** instead of the old headset-profile switch. It controls whether the HFP profile may be used for the microphone or an external call.

### Removed

- The old per-device `allow_hfp_profile` setting is gone. Existing values are ignored; music playback continues on A2DP.

## [3.2.0-beta.17] - 2026-11-03

### Fixed

- A Bluetooth device that only registers a hands-free/call profile is no longer started as a music player. It now reports A2DP unavailable, stays visible in Devices, and offers Retry A2DP instead of silently playing to an HFP sink (#586).

## [3.2.0-beta.16] - 2026-11-03

### Fixed

- The Music Assistant target list now marks players that cannot accept live audio sources, and choosing one is refused with a clear reason. This prevents the generic "feature not supported" failure from universal players.

## [3.2.0-beta.15] - 2026-11-03

### Added

- Local audio inputs can now feed the source alongside Bluetooth devices: line-in, USB, microphone and virtual PulseAudio/PipeWire sources. System-audio monitor inputs are opt-in because they can create feedback.
- The main page is now **Devices**, with separate **Sources** and **Outputs** sections. A source card can be selected, renamed (local only), or removed; Bluetooth removal forgets the bond while keeping the Music Assistant pairing.
- The Add device dialog has an **Audio source** tab for pairing a Bluetooth source or saving a local input, independent of the source switch and Music Assistant pairing.
- Source inputs and the active choice survive an add-on restart; a legacy Bluetooth source keeps the automatic phone selection until the operator picks an input explicitly.

### Changed

- Source pairing no longer lives on the Hardware page and no longer depends on Music Assistant having paired the bridge. Hardware now shows the physical layer only; a source-only phone is marked and no longer offers "Add as speaker".
- Switching the active input keeps the same Music Assistant live input and target; if no target is pinned, the page asks the operator to start playback in Music Assistant.

## [3.2.0-beta.14] - 2026-11-03

### Fixed

- The Music Assistant player list loads only when the target selector is opened, and a successful list is cached for a minute. Bridge status updates no longer restart the loading.
- The Hardware page no longer offers "Add as speaker" for a source-only phone: a phone exposes A2DP Source, not a sink, so that action added a player that could not connect.

## [3.2.0-beta.13] - 2026-11-03

### Added

- The audio source can start automatically on a chosen Music Assistant player or group. The choice lives under Settings → Audio source; “Choose in Music Assistant” remains the default.
- Changing the target while a device is streaming moves the live input there, and the choice survives an add-on restart.

### Changed

- Without a Music Assistant API token the target selector stays visible but disabled with a link to the Music Assistant settings, so the source itself keeps working and the target can be chosen inside Music Assistant.

## [3.2.0-beta.12] - 2026-11-03

### Added

- An optional Audio source mode in Settings. It is off by default and starts or stops the source immediately, without a bridge restart.
- The source settings pair the bridge with Music Assistant, list paired Bluetooth source devices (phone, tablet or laptop) and offer Use and Forget for each.

### Changed

- Music Assistant pairing now lives with the audio source and is hidden while the source is off. The Hardware page shows the Bluetooth source devices only after that pairing succeeds.
- Source labels no longer assume a phone, and the source is no longer a required first-run step or a Home card before Music Assistant pairing.

## [3.2.0-beta.11] - 2026-11-03

### Fixed

- The language and preferences menus stay open while their own list scrolls, so the last languages remain reachable with a mouse wheel or a finger; scrolling the page still closes them.

## [3.2.0-beta.10] - 2026-11-02

### Added

- The web interface now speaks Italian, Spanish, German, French, Simplified Chinese, Japanese, Korean and Turkish alongside English and Russian. The first pass is machine-assisted and community review continues on Weblate; a string without a translation falls back to English.

### Changed

- The language menu lists languages by their native names and marks the current language for screen readers; arrow keys now reach the radio and checkbox items in that menu.

### Fixed

- Dates and times in the device drawer, the standby badge and the diagnostic event timeline follow the selected interface language instead of the browser's.
- French messages use the singular after 0 and 1.
- Long translated labels in the first-run checklist and the Music Assistant account line wrap on phones instead of widening the page.

## [3.2.0-beta.9] - 2026-11-02

### Changed

- The add-on form now covers only what the bridge needs before its UI is reachable: Music Assistant server and port, bridge name, timezone, HA area naming, reconnect threshold, log level, adapters and the HA integration block. Audio tuning and Music Assistant credentials moved to the web UI, and existing values survive the upgrade.
- Settings sections whose fields need a restart say so before saving.

### Fixed

- The add-on no longer overwrites the Music Assistant token with the `ma_api_token` option value on every restart: the option is gone and the UI-issued token is kept.
- The update badge in the header is a full 24 px pointer target on phones.

## [3.2.0-beta.8] - 2026-11-02

### Changed

- The Diagnostics verdict now names the first cause and offers its recovery action in the same block, instead of showing "Degraded" alone.
- Each log line has a copy button, the level filters expose their pressed state to assistive tech, and rows are a little roomier.

## [3.2.0-beta.7] - 2026-11-02

### Added

- A first-run checklist on the Speakers page: add a speaker, sign in to Music Assistant, enable and pair the phone source. It tracks progress and can be hidden.

### Changed

- The Speakers page shows its bulk-action bar only when something is selected, and a problem appears once — as the actionable banner — instead of also as a duplicate header pill on that page.
- Music Assistant pairing moved from the Hardware page to Settings → Music Assistant, next to the account it belongs to; the Hardware page keeps the connection status and links there.
- After the phone pairs over Bluetooth, the Hardware page points to the Music Assistant pairing when the bridge is not paired yet, instead of leaving two unrelated actions on one screen.

### Fixed

- Status colours, in-text links and dimmed meta text now meet WCAG 2.2 AA in both themes: the axe scan reports zero violations across seven routes in light, dark and mobile.
- The log level selector has an accessible name, the log list scrolls with the keyboard, Recovery Guidance follows the page's heading order, and chips announce their visible labels (group counter included).
- The Sendspin port help no longer says 9000: the default is 8927.
- The phone source no longer claims PipeWire-only capture: PulseAudio works on Home Assistant OS.

## [3.2.0-beta.6] - 2026-11-02

### Fixed

- The bridge no longer exhausts its file-descriptor limit while the Hardware page is open, which used to break configuration writes and Bluetooth control within minutes: live hardware updates are built on the bridge's own event loop instead of a throwaway loop per update.
- A helper event loop created on a short-lived worker thread is closed when that thread ends instead of being kept until shutdown.
- The phone source stays enabled across a Home Assistant add-on restart instead of switching itself off, because the add-on options do not carry that choice.

## [3.2.0-beta.5] - 2026-11-01

### Changed

- The default Sendspin port is now 8927, matching Music Assistant's Sendspin provider; existing configurations keep their own value.

### Fixed

- The phone pairing window closes as soon as the phone bonds, instead of counting down a window that already did its job and still asking for a phone.
- A busy PulseAudio host no longer leaks file descriptors while the source polls it for the phone: helper commands run in a worker thread and close their pipes.

## [3.2.0-beta.4] - 2026-11-01

### Fixed

- The Hardware page enables the phone source in place instead of pointing at Settings → Music Assistant, which no longer holds those controls.

## [3.2.0-beta.3] - 2026-11-01

### Fixed

- The Hardware page no longer reports the phone input as unavailable on a host that can capture: a phone that is not streaming is a waiting source, not a broken capture. Only a host without the recording tools shows the unavailable banner.
- On Home Assistant OS the capture reason names the missing Bluetooth source instead of blaming PipeWire's `wpctl`, which that host does not use.

## [3.2.0-beta.2] - 2026-11-01

### Added

- The phone source now works on Home Assistant OS: the bridge records the phone's Bluetooth audio through the host's PulseAudio capture source, not only through PipeWire.
- Pairing the bridge with Music Assistant from the Hardware page: an eight-digit code, its countdown, and a way to forget the pairing.

### Changed

- The phone source is a Sendspin source client of Music Assistant instead of its own Sendspin server. Music Assistant owns playback and routing: the phone appears there as a source and can be played on any player, including this bridge's speakers.
- The source strip shows the Music Assistant connection and pairing state; the local "play on this speaker" control is gone because routing happens in Music Assistant.

### Removed

- The bridge's own source server and its listening port, the per-speaker relay, and the source "play on this speaker" action. Use Music Assistant's source playback instead.

### Fixed

- A capture process that ignores termination is killed instead of left running.
- Pairing a phone no longer trusts a hard-coded speaker address.
- The source identity is written atomically with owner-only permissions.

## [3.2.0-beta.1] - 2026-11-01

### Added

- A **Hardware** page in the web UI: the Bluetooth adapters, the devices paired to them with the role of each link (the bridge plays to the device, or the device sends audio in), and the computer's own audio devices with their outputs and inputs. Each entry opens a detail panel, and the page says why something is unavailable instead of showing an empty list.
- Local audio outputs can be set from that page: volume, mute, the default output, and pausing an output to free it. Inputs are shown with their kind (microphone, line-in, monitor, or a phone streaming into the bridge).
- A sound card's profile and an output's port can be switched from the same panel. Both ask first and name the outputs that may go silent; a Bluetooth card's profile is left to the connection and is not offered.
- A device paired to an adapter can be connected, disconnected, added as a speaker and forgotten from the page. Forgetting a bond a player depends on is refused, and the refusal names that player and links to it.
- The phone that streams into the bridge has its own strip on the page: whether it waits, streams or failed, the players it feeds, and a pairing countdown that survives a page reload.

### Changed

- Paired Bluetooth devices and their details moved out of the add-speaker dialog and the speaker menu into the Hardware page; adding an already-paired speaker and forgetting a bond are still available there.
- The phone-source controls moved from **Settings → Music Assistant** to the Hardware page; Settings keeps a link to them.

### Fixed

- The built-in demo mode starts again, so the documented screenshot stand works once more.

## [3.1.0-beta.26] - 2026-10-31

### Added

- The Bluetooth source has its own controls in Settings: **Pair a phone** opens the adapters for two minutes (and can be stopped), **Start now** / **Stop** run the source without a bridge restart, and **Play the phone here** plays the phone on one of the bridge's speakers (a direct PipeWire relay) or sends it back with **Back to Music Assistant**.
- A phone pairs with the bridge by numeric comparison, and the source keeps its own Bluetooth agent while it runs, so a phone that reconnects hours later still gets its audio profile authorised.
- A speaker set to play the phone keeps doing so: the choice survives a bridge restart and the relay resumes by itself when the phone reconnects.

## [3.1.0-beta.25] - 2026-10-31

### Added

- The bridge can act as a **Sendspin source**: a phone paired to it over Bluetooth becomes a live stream that other Sendspin players can play. Turn it on in Settings (Music Assistant section, "Accept a phone as a source") or with `SENDSPIN_SOURCE=1`; players connect to port 8940 (`ws://<bridge>:8940/sendspin`). The settings row shows whether a phone is playing, and the capture is PipeWire-native because PulseAudio never exports the phone's input as a source.

### Fixed

- A speaker that is also an audio source (an Amazon Echo) gets its audio sink back without a lucky second connect: the bridge asks for the sink profile first, retries the profile switch while BlueZ answers "Input/output error" (a known BlueZ ordering bug, [bluez/bluez#1898](https://github.com/bluez/bluez/issues/1898)), and reconnects a speaker whose link is up without a sink up to twice in ten minutes. The whole recovery is on by default now (it was the "Recover a missing audio sink" experiment); a speaker that never offers a sink does not loop.

## [3.1.0-beta.24] - 2026-10-30

### Added

- Playout sync can remove small timing drift by playing a hair faster or slower (400 ppm at most, under a cent of pitch) instead of by a corrective jump every half a minute. It is off by default for now: set `PLAYOUT_RATE=1` in the bridge's environment to try it, and the Diagnostics timing panel shows the applied rate as ppm.

### Changed

- A speaker's playout output is now opened as soon as its bridge player starts, before any stream, so the first stream does not pay the one second a Bluetooth output takes to open: nothing of the first second is dropped and the sound starts with the group. The output is closed again when no stream arrives within three minutes, and the pre-open is skipped for speakers set to power save or auto-disconnect.

- The sync badge keeps its green and yellow tones for errors that are actually audible: green up to 20 ms (25 ms in measure mode) and yellow up to 40 ms (50 ms) instead of 1/5 ms, which painted working Bluetooth speakers red. The Timing panel's history badge uses the same tones.
- With no stored air calibration the air sensor block shows the learned target ("Air target ≈219 ms (learned)") instead of "Needs calibration": the loop is correcting, there is simply no calibrated figure to report.

### Fixed

- Group tuning now says why a member was not heard: a clipped phone recording ("the phone was too close or the speaker too loud") and an almost silent one ("hold the phone closer") get their own hints instead of the generic "Not heard", and the clicks lost in room noise say so too.

- A speaker whose Bluetooth clock reads a false ±25 ms offset (another speaker on the same adapter disconnecting does that) no longer gets pushed around by it: a steady jump is now refused when the air sensor says the speaker is in time (within 10 ms). Logged as "steady jump … refused — the air error is …".

## [3.1.0-beta.23] - 2026-10-30

### Fixed

- An Echo-style speaker now gets its audio sink on the first connect after pairing: when BlueZ answers "busy", the bridge asks again a few seconds later on a growing schedule instead of waiting for a signal that never comes. It also asks for the sink before switching the sound card profile on a reconnect, which used to fail with "Input/output error".
- A speaker that reconnects without an audio sink no longer starts a silent player on the default output; the device card says the sink is missing and what to do about it.
- A speaker that drops its Bluetooth link while the bridge is still waiting for its sound card no longer delays the reconnect: the search stops at once, so a freshly paired speaker becomes ready in about 15 seconds instead of nearly a minute.
- The group tuning clicks are 6 dB louder and can be heard on speakers that stay silent after a pause (the Lenco LS-500 never un-mutes for a short chirp): a new "Keep this speaker awake during tuning" switch plays a soft noise into that speaker only while a tuning session runs, so its amplifier is open when the clicks arrive; the other speakers keep clean clicks.
- Learned air latency no longer stops learning when the starts of a cheap speaker scatter by more than the 15 ms band (they were seen 20–40 ms apart): the reference then falls back to the median start, so the speaker reaches its third start and the air correction switches on.
- The air sensor works on Python 3.14: that version refuses to read Bluetooth monitor sockets with `recvmsg`, so the bridge now falls back to plain reads and says the air times come from the receive time instead of the kernel's microsecond stamp.
- Playback now stays on A2DP by default: when the host restores a saved headset (calls) profile, the bridge switches the speaker back and says so, instead of silently playing 8 kHz mono sound with the microphone off-limits. A new "Allow the headset profile (calls)" switch in a speaker's settings keeps the headset profile when you want calls through that speaker.

## [3.1.0-beta.21] - 2026-10-30

### Changed

- Manual tuning in group sync is now one screen with no steps: Start clicks (stops the group's music after asking, then plays the clicks) with the click type, a volume slider and a latency compensation control per speaker, and Save. Opening the tab starts nothing; changes are heard live, Save keeps them and ends the session, Discard changes puts the old values back, and leaving with unsaved changes asks whether to keep them. Solo and compare-two moved into a collapsed section, and the save-as-profile offer on leaving is gone (profiles are still saved from the Group tab).
- The speaker's sync error is now shown from the first second instead of a "Warming" chip; a "Settling" tone appears only while the error is out of tolerance or a jump happened, and warm-up ends as soon as the sync has held steady for about 3 seconds (60 seconds at most) instead of always after 60 seconds. A short underrun under one second no longer restarts the warm-up.

### Fixed

- The web UI reconnects by itself after Home Assistant ingress idles; no more stale "connection lost". It polls meanwhile, retries with backoff, reconnects when the tab or network returns, reloads once if the session expired, and offers a Reload button after 30 seconds.

## [3.1.0-beta.19] - 2026-10-30

### Added

- The web interface now starts in your Home Assistant language when you have not picked one, loads only the language you use, and its translations are ready for community contributions (see `docs/translations.md`).
- Playout sync can now be set to "Measure and correct" in Settings; it corrects each start's placement using the experimental air sensor and behaves like measure without it.
- Handing over or disabling a single speaker now runs at once and shows an Undo button in the confirmation toast.

### Changed

- Turning an adapter off or rebooting it, importing a configuration, restarting the bridge and updating the bridge now ask first and say what stops (the speakers on the adapter, playback, what is playing).
- Actions now follow one rule: standby, wake, enable, mute all and power save run at once with Undo, while removing a speaker, forgetting a Bluetooth pairing, resetting an adapter, importing a configuration (with a link to download the current one first), restarting and updating ask first and list what happens. Bluetooth scan, pairing, update and restart show what is running, for how long, Cancel where possible, and a next step when they fail; an update says "Updating… the bridge restarts".
- Error notifications stay until dismissed, the others pause while hovered or focused, and text fields use the same keyboard focus outline as buttons.
- Speaker actions and states now have consistent names in English and Russian: Release / Reclaim, Power save, Standby / Wake, Enable / Disable, Speaker latency compensation, and Air-to-sound latency.
- Messages from the bridge (guidance, recovery cards, the header status, action buttons, event timeline and blocked-control reasons) now follow the chosen language instead of always being English.
- Connection status now uses three separate names everywhere (header, cards, speaker details, Diagnostics): Audio link, Music Assistant account and Bluetooth connection, instead of one "Connected"; the Diagnostics verdict and the header status come from the same list of issues, so Healthy no longer appears above warnings.
- The speaker panel now has four tabs that fit a phone: Overview (state, the one main action, the audio path and the latest events), Settings, Timing (one value, a link to tune with the group, technical details folded) and History. Settings save as you change them with Saved and Undo (a refused change goes back and shows the reason), recovery tools sit under Troubleshoot (Pair again now asks first), and adapter power and reboot moved to Settings, Bluetooth.
- Calibration now has one path: a speaker's Timing tab no longer has its own click track or microphone comparison and instead offers "Tune with your group" (or explains how to make a sync group); opening the Manual tab no longer starts a tuning session, the wizard stops the music and starts the clicks in one confirmed step, and the measured Bluetooth latency is shown as a result ("Bluetooth latency measured: N ms, saved"). The matching API endpoints remain and are marked deprecated for the web UI.
- The web UI now has a "Show technical details" preference (preferences menu, and a default in Settings): off for new installs and on for installs that already had speakers, it hides signal levels, sync counters, Playout, server IDs, the audio path and advanced settings, and shows the Bluetooth and Audio link chips only when something is wrong. Inside Home Assistant the page drops its own brand header and Sponsor link, folds the runtime row into one status pill, starts with a collapsed sidebar, and replaces Security and update settings with "Signed in through Home Assistant" and "Updates come from the Home Assistant add-on store".
- The Web UI guide (English and Russian) is rewritten for the new interface: pages, the three connection states, the speaker panel, the action rules, Show technical details and the Home Assistant layout.

### Fixed

- An update that never finishes now says so after 3 minutes ("The update did not finish") and points to the logs, instead of showing "Updating…" forever.
- Signing in with a correct password now takes you to the home page
  instead of leaving you on the sign-in page with an error, and opening
  the sign-in page while no sign-in is required goes to the home page
  instead of showing a blank screen.
- Bug report: the minimum title and description lengths are shown up front, a diagnostics load error appears inside the dialog with Retry, and the submit button says what it will do (open a GitHub issue, send, or copy).
- Logs: a failed load says so with Retry instead of "No log entries", and applying the log level confirms or reports the result.
- Music Assistant sign-in prefills the server address from the speakers' Sendspin server and says when Auto-Discover finds nothing; the empty Groups page links to Music Assistant to create a group.
- "No results" on the speaker list offers Clear filters, and filters are cleared when the filter bar hides.
- Close buttons, the sidebar toggle and the device drawer's signal path are translated (RU) and the sidebar toggle announces its state; about 130 unused texts were removed.
- Accessibility and legibility in the web UI: keyboard focus is now visible on every control, warning text and the secondary and tertiary grey text meet WCAG AA contrast in both themes, dialog, drawer and toast close buttons have a 40 px touch target, and the selection volume slider and the phone update badge have accessible names.
- Recovery actions on Diagnostics are buttons you can press, the restart error banner can be dismissed and opens the logs, Cancel works while a speaker is recording or the phone sequence plays, "Require sign-in" cannot be switched on before a password exists, and volume, mute and hand-over failures name the speaker and the reason.
- Diagnostics: the Recovery toolbar wraps on phones instead of widening the page, and the tabs and copy buttons follow the interface language. The air sensor setting stays off until playout sync is in measure or loop mode, and its "seconds ago" value keeps counting.

## [3.1.0-beta.18] - 2026-10-29

### Added

- Diagnostics warn when the host suspends a Bluetooth speaker's audio sink
  between songs (PipeWire's suspend timeout, PulseAudio's suspend-on-idle);
  speakers can shift by tens of ms after such a pause. The bridge never
  changes the host setting.
- Experimental air sensor (`EXPERIMENTAL_AIR_SENSOR`, off by default):
  for SBC Bluetooth speakers in playout sync `measure` mode the bridge
  measures when the audio it wrote actually leaves over the air, shows
  this host placement in the device's timing panel, and the group sync
  wizard can calibrate each speaker's air-to-sound latency against an
  on-schedule reference (the panel lists it, with Forget). It does not
  change playback, needs the `CAP_NET_RAW` capability, and takes effect
  after a bridge restart.
- Playout sync `loop` mode now corrects Bluetooth speakers from the
  experimental air sensor (`EXPERIMENTAL_AIR_SENSOR`): each start is placed
  where the speaker's audio really leaves over the air, on the schedule when
  the speaker's latency is calibrated in the group sync wizard, otherwise
  where it played on average in its previous starts. The speaker's delay
  setting keeps working as a trim: changing it moves the speaker by exactly
  the change. The timing panel shows the correction, and Forget also clears
  the learned latency. Diagnostics tell when a `loop` speaker runs without
  its air correction.

### Fixed

- In playout sync a delay change now moves the sound by exactly the change;
  before, it also removed a small leftover offset (up to the dead band).
- After an underrun, playout sync could place the recovered audio up to
  100 ms late.
- A delay change during an inserted silence could freeze the playout
  controller.

## [3.1.0-beta.17] - 2026-10-28

### Added

- Device details show the delay a Bluetooth speaker reports for itself
  (A2DP Delay Reporting) when the speaker supports it, and the log notes
  when that reported delay appears or changes by 1 ms or more; speakers
  that do not report a delay show nothing extra.

### Changed

- **Recover a missing audio sink** (experimental): a speaker that is
  both an audio source and an audio sink, such as an Amazon Echo, is
  asked for its audio sink as soon as it connects, including when it
  reconnects on its own, before it can start sending audio to the
  bridge. When no audio output appears, the bridge asks again while the
  speaker's source stays connected, and only if that is refused drops
  the source and asks once more; each step and BlueZ's reason for a
  refusal is logged. Such a speaker that refuses and drops the link is
  no longer disconnected and reconnected, which locked an Echo out
  until it was paired again
  ([#476](https://github.com/trudenboy/sendspin-bt-bridge/issues/476)).
- Under the Home Assistant add-on, the Log level setting and the log
  viewer note that the add-on's own `log_level` option sets the level
  again on every restart
  ([#476](https://github.com/trudenboy/sendspin-bt-bridge/issues/476)).

### Fixed

- Refused Bluetooth profile requests now log BlueZ's reason instead of
  a bare "refused", and a failed A2DP sink request on connect is logged
  with its reason ([#476](https://github.com/trudenboy/sendspin-bt-bridge/issues/476)).

## [3.1.0-beta.16] - 2026-10-27

### Fixed

- `PLAYOUT_SYNC=measure`: steady corrections now need the timing error
  to persist for 5 s, so the sawtooth of the PipeWire output clock no
  longer triggers them; real drift is still corrected
  ([#556](https://github.com/trudenboy/sendspin-bt-bridge/issues/556)).
- `PLAYOUT_SYNC=measure`: one steady correction moves the audio by at
  most 50 ms; a larger persistent error is corrected in several steps
  instead of one large jump that could drop up to half a second of audio
  ([#556](https://github.com/trudenboy/sendspin-bt-bridge/issues/556)).
- `PLAYOUT_SYNC=measure`: after an underrun or a stalled output, the
  timing error is measured from a fresh, stable baseline before steady
  corrections resume, so an offset that appears while the output
  recovers is reported instead of corrected; one over 50 ms shows as a
  warning and a degraded state
  ([#556](https://github.com/trudenboy/sendspin-bt-bridge/issues/556)).

## [3.1.0-beta.15] - 2026-10-27

### Fixed

- Group sync tuning now measures speakers with ordinary microphones in
  noisy rooms (a headset or laptop microphone), where it reported "not
  heard" although the speakers were clearly audible. All clicks of a
  recording are added up, so speakers are measured even when each single
  click is lost in the room's noise; the short 6-second measurement at a
  speaker still needs its clicks a few dB above the room's noise
  ([#553](https://github.com/trudenboy/sendspin-bt-bridge/issues/553)).

## [3.1.0-beta.14] - 2026-10-27

### Fixed

- In `PLAYOUT_SYNC=measure` the output now opens at the speaker's own sample
  rate. It read a wrong rate (for example 32681 Hz) and resampled every
  stream needlessly.

## [3.1.0-beta.13] - 2026-10-27

### Added

- Playout telemetry for every player: PulseAudio stream latency and system
  clock slew in the timing panel.
- Experimental `PLAYOUT_SYNC=measure`: the bridge times Bluetooth playout
  itself and shows the playout error against the Sendspin clock. On a seek
  or skip the old audio still in the output buffer is muted.
- A per-speaker "Playout sync" switch to opt a single speaker out of the
  bridge's own playout timing while `PLAYOUT_SYNC` is on.

## [3.1.0-beta.12] - 2026-10-27

### Added

- With "Recover a missing audio sink" turned on, a speaker that is also an
  audio source, such as an Amazon Echo, is asked to stop sending audio to the
  bridge and to accept it instead, before the disconnect/reconnect. Echo
  devices could connect but never got an audio output.
- The log now lists the profiles a speaker offers when it connects, and the
  profiles its sound card has when the bridge switches it to audio output,
  so a report about a missing audio sink shows what the speaker can do.

## [3.1.0-beta.11] - 2026-10-26

### Changed

- The Sendspin library is updated to aiosendspin 10.2.1. Its fixes include
  reconnecting to a client at its new address after an IP change and no
  playback gaps when a client's network addresses change.

## [3.1.0-beta.10] - 2026-10-26

### Added

- Speakers now offer Music Assistant 24-bit audio at 44.1, 48 and 96 kHz
  besides 16-bit. A player set to a hi-res output format in Music Assistant
  gets it instead of falling back to 16-bit; players left at their default
  stay on 16-bit 48 kHz.

### Fixed

- Saving the settings no longer revokes the tokens issued for the Home
  Assistant integration. Each save dropped them from the configuration, so
  Home Assistant lost access to the bridge until it was paired again.
- Home Assistant no longer waits 60 seconds at startup for the Sendspin
  Bridge integration ("Setup timed out for bootstrap"). Its event listener
  now runs in the background.

### Security

- Updated aiohttp to 3.14.5, Pillow to 13.0.0, certifi to 2026.10.23 and
  cryptography to 50.0.2, which fix published vulnerabilities in those
  libraries.

## [3.1.0-beta.9] - 2026-10-17

### Fixed

- Changing a speaker's delay while it plays no longer restarts its audio
  stream. Each change used to open a new stream, and a Bluetooth speaker
  buffers every new stream by a different amount, so each change landed at
  a random offset of up to hundreds of ms and a speaker could not be tuned by
  ear. A change of up to 2 s now applies to the stream that is playing: the
  audio already sent to the speaker plays out, then the bridge inserts
  silence (later) or skips audio (earlier) to the exact sample, with a 5 ms
  fade so nothing clicks. The new delay is heard after the audio already
  buffered, typically a few hundred ms. Larger changes still restart the
  stream. The log says which was done, for example `Output delay changed
  283→112 ms; shifted in place (inserted 171 ms)`.

- A speaker's process no longer grows by a whole audio pipeline with every
  stream start or output rebuild: the pipelines it closed were never freed.
  When a delay change does restart the stream, the new stream is now opened
  in the background, like at a stream start, so the speaker's process
  (time sync, volume and stop commands included) is not held meanwhile.

## [3.1.0-beta.8] - 2026-10-17

### Fixed

- On a Bluetooth speaker the first audio of every stream reached the player
  0.7–1.6 s after its play time: opening the audio output, which waits for
  the speaker's Bluetooth link, held the speaker's process (time sync,
  volume and stop commands included) while Music Assistant's first audio
  waited unread. The output is now opened in the background and the audio
  that arrives meanwhile waits for it. With the default
  **Compensate the audio buffer latency**, audio whose play time has passed
  by the time the output is ready is dropped to the exact sample instead of
  being handed to the audio server, at a start or after a dropout. The audio
  server still clips the few tens of ms just ahead of what the speaker is
  playing (about 60 ms on Bluetooth). A speaker whose output is slow to open
  therefore joins a group stream in time, a moment after the others; the lead
  time declared to Music Assistant is unchanged. The FLAC decoder is loaded
  in the background a few seconds after the speaker starts, not on its first
  stream. The `Stream start timing:` line now also gives the overdue audio
  dropped, how late the first kept sample reached the output, how long the
  output took to open, and how long the start held the speaker's process.

## [3.1.0-beta.7] - 2026-10-16

### Added

- Timing diagnostics in the log, for setting beside a phone measurement:
  every stream start logs one `Stream start timing:` line (pipeline latency,
  PulseAudio stream latency, time sync offset and error, how early the first
  audio arrived, output delay); every Bluetooth connect logs the speaker's
  transport once (`BT transport …`: codec, the speaker's reported Delay or
  "absent", Volume); while playing, a `Clock diag:` line gives the system
  clock rate against the Sendspin clock (every 10 s at debug level, once a
  minute at info). Settings → Audio → **Playback clock diagnostics**
  (`PLAYOUT_DIAG`, advanced) adds the rate of the sink's own audio clock.

### Fixed

- Speakers played behind the schedule by the PulseAudio buffer's latency,
  an amount that depended on `PULSE_LATENCY_MSEC` and the audio server
  (on PulseAudio 17 about 110 ms at 200 ms, 310 ms at the default 600 ms and
  410 ms at 800 ms; PipeWire reports other values). The bridge now fixes that
  latency and takes it out of the schedule, so audio leaves the audio server
  at its scheduled time whatever `PULSE_LATENCY_MSEC` is. Groups do not start
  later: the lead time and buffer declared to Music Assistant stay as
  configured, and the lead is raised only if a sink is measured to need more.
  Delays tuned before this release absorbed the old offset and need tuning
  again (lower by the `sink min` value the new start line shows). Settings →
  Audio → **Compensate the audio buffer latency** (`COMPENSATE_OUTPUT_LATENCY`,
  advanced, on by default) turned off restores the old timing. In Docker the
  `SENDSPIN_COMPENSATE_OUTPUT_LATENCY` and `SENDSPIN_PLAYOUT_DIAG` environment
  variables override both settings.

## [3.1.0-beta.6] - 2026-10-16

### Added

- Group sync tuning: manual tuning, and the fine-tuning by ear after a
  measurement is applied, have a choice of sound to listen to —
  **Clicks** (one woodblock-like click a second, the new default), **Clicks
  with accent** (every 4th click louder and higher, to catch speakers hundreds
  of milliseconds off) and **Noise** (pink noise, for the last few
  milliseconds between two speakers heard from midway). Switching while it
  plays starts the new sound and keeps the muted and soloed speakers. While
  speakers are measured the measurement's own click track plays. A sound file
  that cannot be written (full disk) is reported as such. New `PUT
  /api/v1/sync/sessions/{id}/sound` endpoint and `sound` in the session.

### Fixed

- In the Home Assistant add-on, signing in to Music Assistant through Home
  Assistant finds a Music Assistant add-on installed in the local add-on
  folder (for example `local_music_assistant_dev_local`), not only the
  official one, when the configured Music Assistant address is that add-on's.
  An add-on from another repository is used only when named in the new
  `ma_addon_slug` option (`MA_ADDON_SLUG`); an add-on is never trusted for
  calling itself Music Assistant, and when several match, none is used. The
  error lists the add-ons found.
- In the Home Assistant add-on, the bridge signs in to Music Assistant by
  itself on any page of its web UI, and again as soon as Music Assistant stops
  accepting the stored token, instead of only on the Groups page. Repeated
  sign-ins back off, the bridge revokes its own older tokens in Music
  Assistant instead of piling them up, and `ma_auto_silent_auth` turned off
  now stops it.
- When Music Assistant has no Home Assistant OAuth sign-in configured, the
  error now points to the automatic add-on sign-in or to pasting a Music
  Assistant token instead of only to the password sign-in.

## [3.1.0-beta.5] - 2026-10-16

### Added

- Settings → Music Assistant can connect with a pasted token: choose "Use a
  token instead" and paste a long-lived token created in Music Assistant →
  Settings → Profile. The bridge checks the token with Music Assistant before
  saving it.
- Group sync tuning: align the Sendspin players of a Music Assistant sync
  group from the bridge — manual tuning by ear with a click track, solo and
  compare-two listening, or a measurement with a microphone after which the
  measured delays are applied and fine-tuned by ear on the same screen; named
  delay profiles (`SYNC_PROFILES`). The group is stopped for a session, the
  click track ("Sendspin sync clicks") replaces the group's queue, solo mutes
  the other members, and the volumes changed for the clicks go back at the
  end. Speakers that cannot be muted, are
  unavailable, silent or muted are flagged before anything is touched. New
  `/api/v1/sync/*` endpoints and `sync` events.
- Measure with a phone: a link and QR code open a capture page on the
  bridge; press Start on the phone and the bridge plays each speaker alone in
  turn while the phone records once. Over HTTPS (a separate port with a
  self-signed certificate, `SYNC_CAPTURE_HTTPS_PORT`) the phone records in the
  browser and stops by itself; over plain HTTP it uses the phone's recorder
  with a countdown. The link only lets the phone follow the measurement,
  start its sequence and send its recording, expires after 30 minutes and
  stops working when the measurement ends.

### Fixed

- Signing in to Music Assistant with Home Assistant works again with current
  Music Assistant, which secures that sign-in with PKCE. It used to fail after
  the password or two-factor code with "Failed to exchange HA code for MA
  token". Older Music Assistant keeps signing in as before.

- A delay changed for a player in Music Assistant is now kept by the bridge:
  the player shows it, saves it to its settings, and starts with it after a
  restart, so Music Assistant and the bridge agree. This works for audio
  outputs as well as Bluetooth speakers.

- Changing a speaker's delay, in Music Assistant or on the bridge, takes
  effect at once and exactly, even for a few milliseconds. Small changes used
  to do nothing and large ones arrived late, as a jump. The speaker may go
  silent for a moment when the delay changes.

## [3.1.0-beta.4] - 2026-10-15

### Added

- Shuffle and repeat buttons on a playing speaker, and seeking by clicking or
  using the arrow keys on its progress bar.
- Each speaker shows which Music Assistant it is connected to, and warns when
  that is not the bridge's own Music Assistant.
- A bridge accepts only its own Music Assistant (the one in its settings, or
  one on the same machine) when another Music Assistant on the network tries
  to take a speaker. Refusals are listed in the speaker's details. The
  `SENDSPIN_OWN_SERVER_ONLY` setting turns this off.

### Changed

- Disabled speakers appear as regular cards and rows, dimmed, in the same
  grid or list, filters and sorting, instead of a separate list.
- Enabling a speaker starts it at once, without a bridge restart.
- The grid/list switch is available from the first speaker.

### Fixed

- A list row keeps its volume slider and actions menu in view, and its status
  on one line.
- Removing a disabled audio output takes it off the dashboard at once.

## [3.1.0-beta.3] - 2026-10-14

### Added

- Speaker cards show what the previous interface showed: album art (click to
  enlarge), a sync badge with the drift and re-anchor count, the Music
  Assistant group (opens the group in Music Assistant), the Bluetooth adapter
  (opens its settings) or the audio output, signal-strength bars that grey out
  when the reading is old, how long a speaker has been in standby, and whether
  it was released automatically or handed over.
- More precise speaker states: buffering, muted output, stopping and
  reconnecting.
- A short "Why?" note on a card when an action is unavailable for a reason
  its status does not already show.
- In the list view a row opens in place to show playback, controls and
  details; the most active speaker opens on load.
- Sorting by activity (playing first, members of a Music Assistant group kept
  together), by name or by status, remembered in the browser, and a filter for
  Bluetooth speakers or audio outputs when both are present.
- Power save, standby and hand-over for the selected speakers. Bulk actions
  skip speakers they cannot apply to and name each speaker that failed.
- A runtime line under the header: install type, host name, IP address,
  uptime, connected speakers, Music Assistant and playback.
- The API reports when a speaker's signal strength was last measured
  (`bluetooth.rssi_at`).

### Fixed

- In the list view, local audio outputs show an output icon instead of a
  Bluetooth one.
- On narrow screens the guidance banner puts its button under the text
  instead of squeezing the text into a narrow column.

## [3.1.0-beta.2] - 2026-10-14

### Changed

- The Sendspin library is updated to aiosendspin 10.0.2, which carries the
  upstream bug fixes since 10.0.0, including pairing records that stay
  readable and match after an interrupted pairing.

## [3.1.0-beta.1] - 2026-10-14

### Added

- Local audio output players: besides Bluetooth speakers, the bridge can play
  to an audio output of the computer it runs on (a USB DAC, a sound card,
  HDMI) as its own Music Assistant player. Add one from the new "Audio output"
  tab of the Add speaker dialog. The output is found again by its hardware
  identity, so it keeps working after a replug or a rename. When it is
  unplugged the card shows "Output missing" and playback waits for it; when it
  comes back the player resumes by itself.
- The bridge's own volume control is used for outputs by default, so a shared
  sound card's volume is not changed unless the player is set to use the
  system volume. Diagnostics warn when an output is muted, at zero volume or
  unplugged, and the optional `PULSE_SINK_RESET_ON_START` setting wakes
  each output once when the bridge starts.

### Changed

- The configuration file moves to a new format on the first start: speakers
  are stored as players, and their saved volume, audio output and "released"
  state are kept apart from the settings. A copy of the previous file is saved
  as `config.v5.bak.json`. Going back to a 2.x version after this update starts
  without speakers. On Docker and LXC installs, restore `config.v5.bak.json` as
  `config.json` before going back to keep them. In the Home Assistant add-on,
  go back by restoring the add-on backup Home Assistant offers to take before
  the update.
- The bridge's HTTP API (v1) now reads and writes speakers as `players` (each
  with a stable id and a backend) instead of `BLUETOOTH_DEVICES`; scripts that
  edit the configuration through the API need the new shape. Configuration
  files in the old format are still accepted by import.

### Removed

- The Home Assistant add-on no longer lists speakers in its Configuration tab.
  Speakers are added, changed and removed in the bridge's web interface; the
  speakers already set up are kept when updating, and the add-on's old list is
  ignored from then on.

### Fixed

- A speaker's power-save delay outside 0-60 minutes (for example after
  updating from a long legacy delay) is corrected to the nearest limit instead
  of blocking every settings save.
- Saving the settings without changing anything no longer restarts the running
  speakers.
- Duplicate-device warnings name the speaker instead of showing its Bluetooth
  address.
- In the Home Assistant add-on, the bridge kept asking to connect Music
  Assistant ("Music Assistant API URL is not configured") although Music
  Assistant was found automatically and connected. The check now follows
  the live connection, and "Revalidate MA link" uses the address found
  automatically.

## [3.0.0-beta.21] - 2026-10-11

### Changed

- Disabling a speaker moves it to the disabled speakers at once instead of
  leaving it among the speakers as "Disabled / Handed over" until the
  bridge restarts; enabling it there brings it back without a restart.

### Fixed

- Removing a speaker that is running answered "Unknown device" and left it
  in place; removing it from its menu or its settings now works.
- A removed speaker no longer stays on the page as "Handed over" until the
  bridge restarts, including one that was disabled since the last start
  (by hand, or by the bridge after failed reconnects).
- The confirmation for removing a speaker from its settings opened behind
  the speaker's panel and could not be clicked.

## [3.0.0-beta.20] - 2026-10-10

### Fixed

- A speaker connected to a Music Assistant server set by address
  (`SENDSPIN_SERVER`) showed "Sendspin is not connected" and, after half a
  minute, "Cannot connect to Sendspin server" while it played. Such
  connections are now shown as connected.
- Music Assistant no longer logs "Invalid command: subscribe_events" each
  time the bridge connects; the bridge stopped asking for a subscription MA
  does not have (it sends its events to every signed-in client).

## [3.0.0-beta.19] - 2026-10-10

### Fixed

- A removed speaker no longer stays listed as disabled until the bridge
  restarts.
- Signing in to Music Assistant with the Home Assistant account works again
  in the add-on. Newer Music Assistant versions refuse the add-on's direct
  sign-in request; the bridge now signs in through Home Assistant instead.

## [3.0.0-beta.18] - 2026-10-10

### Added

- Speakers can be removed from the bridge again — from a speaker's menu,
  at the end of its settings, or from the list of disabled speakers. Its
  player leaves Music Assistant and its Bluetooth pairing is removed.
- Disabled speakers are listed under the speakers, where they can be
  enabled again or removed.

### Changed

- A speaker's actions read the same everywhere and are grouped by what
  they affect: its connection (reconnect, standby, active source), its
  place on the bridge (hand over to other devices or take back, disable)
  and removal. "Forget Bluetooth bond", which left the speaker on the
  bridge trying to reconnect, is replaced by removal; "Pair again" in the
  speaker's details still repairs a broken pairing.
- A speaker handed over to other devices shows as "Handed over", and the
  power-saving action is called "Suspend audio output" so it is not mixed
  up with handing the speaker over.

### Fixed

- Settings did not open on installs whose speakers have keep-alive off
  (an interval of 0): loading them failed and the page kept spinning. The
  settings now load such configurations, and if loading ever fails the
  page says so and offers to try again.
- The container's health check asked for an address the new API no longer
  had, so Docker reported the bridge as unhealthy.
- Volume changed on the bridge — a speaker's or a group's slider, or the
  speaker's own buttons — now reaches Music Assistant. MA kept showing the
  old level and could restore it later.
- Speakers of one Music Assistant sync group show as one group on the
  Groups page, and group volume and pause act on all of them. Each speaker
  used to appear in a group of its own with no id.
- Each group on the Groups page shows its own track. One group's track
  (often a stale one from an idle group) used to appear on every card; an
  idle group's last track is now marked as not playing.
- Play/pause on a group card goes through the group's own Music Assistant
  queue, so it works for groups whose speakers are on another bridge.
- Group members on the Groups page show their state again: green while
  playing, amber when Music Assistant cannot reach them. The page follows
  changes made in Music Assistant without a reload.

## [3.0.0-beta.17] - 2026-10-10

### Added

- "Add speaker" is a guided flow: the search starts by itself, a found
  speaker pairs with one click, then you give it a name and a room and play
  a test sound. Compatibility options and already-paired speakers are one
  step away for when the speaker is not found.
- Settings can be searched, and edited-but-unsaved options are marked.
  Section headings stand apart from the options under them.
- A notice appears when the page loses its live connection to the bridge,
  so stale information is not mistaken for current.
- Keyboard shortcuts: 1–4 switch places, A adds a speaker, / searches, ?
  lists them.

### Changed

- Four places instead of five: Speakers (the former dashboard and device
  list in one), Groups (Music Assistant groups, each with its now playing
  and controls), Settings and Diagnostics. Old addresses still work.
- The header shows the product name and logo (the same as the stable
  release, also as the browser icon), this bridge's name, its status and
  a Sponsor link with a heart; help
  (documentation, GitHub, bug report, version) and preferences (language,
  theme) are in two menus.
- Diagnostics has three tabs — Overview (health, what needs attention,
  recent events), Logs and System — and a "File bug report" button.
- Search and filters on the speakers page appear once there are enough
  speakers to need them.
- Speaker cards lead with what matters: the name without the bridge
  suffix, room, battery and signal in words, what is playing with its
  controls, and the volume. Status reads Playing, Connected, Standby, Not
  connected or Problem. The whole card opens the speaker's details; the
  MAC address and adapter moved there.
- Fewer pop-up confirmations for actions whose result is already visible.

- Buttons, links and status text keep readable contrast (WCAG AA) in the
  light theme; the bright blue stays for icons and sliders.
- Confirmations (forgetting a speaker, revoking a token, leaving unsaved
  settings, applying a measured delay) appear in the page's own dialog
  instead of the browser's.
- Phone layout: shorter labels in the bottom bar, one "+" to add a speaker,
  larger touch targets for menus and mute.
- Screen readers announce each speaker's volume slider by name and read
  the page in the chosen language; the browser tab shows the page and the
  bridge's name.

### Fixed

- Dividers in dialogs were drawn black.
- "Up to date" and "Update started" messages showed internal text keys.
- On a phone with Russian selected the devices page scrolled sideways.
- "Connected" and "Healthy" showed in blue instead of green, and health
  checks said "ok" untranslated.

## [3.0.0-beta.16] - 2026-10-10

### Added

- Settings cover every option of the bridge again, in sections named
  after what they do: Music Assistant (connection test, player control),
  Audio, Bluetooth (adapter names and device class, reconnect limits,
  recovery switches), Home Assistant (MQTT broker detection and test,
  integration status, rooms by adapter), Security (password, sign-in
  lockout, trusted proxies, API tokens), Updates, Guidance and Backup.
  Rarely needed options appear under "Show advanced settings". The audio
  buffer offers the latency assistant's presets with its recommendation.
- The web interface follows Home Assistant's dark mode and accent colour
  when opened from its sidebar.
- Each speaker's settings are back in its details panel: name, adapter,
  room, idle behaviour (power save, disconnect, keep awake and its signal),
  volume control and player port.
- A Timing tab per speaker: the delay applies at once, the bridge's
  suggested delay can be applied in one click, a click track helps compare
  speakers by ear, a microphone measurement compares two speakers and sets
  the later one's delay, and recent buffer and sync-error history is drawn.
- The dashboard shows what needs attention, as the bridge's guidance
  sees it, with the suggested fix one click away (open the right settings
  section, reconnect or re-enable speakers, unmute an audio output, run a
  check again, scan for speakers).
- A System tab in Diagnostics: uptime, memory, platform, audio server
  and BlueZ versions, each player process with its memory and restarts,
  all downloads in one place (diagnostics report, service log, recovery
  timeline, configuration) and webhooks for device and bridge events.
- Recovery actions per speaker — reconnect, pair again, let Music
  Assistant pair, unmute the audio output, release or resume audio — in
  the details panel's menu.

### Changed

- On a touch screen a tap on a volume bar changes the volume by one step
  toward the tap instead of jumping to the tapped level; dragging works as
  before. A stray touch can no longer turn a speaker up to full volume.
- Links that come from the bridge or Music Assistant (update notes, add-on
  install pages, Music Assistant's player page, filed bug reports) open
  only when they are ordinary web addresses.
- The web interface uses Home Assistant's colours, type and card shapes
  and Music Assistant's buttons, so it looks at home next to both.

### Fixed

- Changing the web interface password now uses the current password and
  takes effect at once; the settings screen used to put the new password
  into the configuration, which the bridge ignored.

- The settings no longer fail to load when a Bluetooth adapter is linked
  to a Home Assistant area: the API described that link as plain text and
  rejected the bridge's own answer.

## [3.0.0-beta.15] - 2026-10-09

### Added

- A new web interface, rebuilt as a single-page app on top of a public,
  versioned API (API v1 at `/api/v1`, documented at `/api/v1/docs`). The
  same API serves the web interface, the Home Assistant integration and
  your own scripts: bearer tokens from the security settings work for
  every endpoint.
- Live updates over one event stream: device status, the progress of long
  operations (scans, pairing, reconnects, update checks, Music Assistant
  discovery) and the service log arrive as they happen, over Server-Sent
  Events or a WebSocket.
- Long operations run as jobs you can follow or cancel, instead of
  each endpoint having its own way of reporting progress.
- Adding a speaker is one flow: pick the Bluetooth adapter, scan, then
  "Pair & add" puts it on the bridge. The compatibility options (pairing
  without a PIN prompt, allowing the hands-free profile, briefly
  disconnecting the other speakers on the adapter) apply to that attempt
  only.
- Sign-in offers every method the bridge supports — the bridge password,
  a Music Assistant account or a Home Assistant account, including Home
  Assistant's two-factor step.

### Changed

- The beta channel now carries everything released on the stable and
  release-candidate channels up to 2.77.0-rc.2, including Sendspin 1.0
  through aiosendspin 10 (Music Assistant 2.11 or later is required).

- Errors from the API are Problem Details documents with a stable `code`
  that clients can act on, and malformed requests are answered with the
  fields at fault.
- Speakers are addressed by their stable player id everywhere, never by
  name or by their position in a list, so commands keep reaching the
  right speaker after one is renamed, added or removed.
- Changing the local password asks for the current one.

### Removed

- The previous web interface and its private endpoints. The Home
  Assistant integration keeps working unchanged: the endpoints it uses are
  still served at their old addresses.

### Fixed

- Bug reports sent from the web interface without a GitHub account keep
  their log lines. The report is shortened to fit GitHub's size limit and
  the logs came last, so they were cut off entirely; they now come before
  the raw diagnostics data.
- The sign-in lockout can no longer be dodged behind a reverse proxy that
  does not name the client: each failed password attempt with a different
  user name used to start a fresh count.
- Importing a configuration file can no longer switch authentication on
  without a password, which would have locked everyone out.

### Security

- A Home Assistant ingress visit no longer leaves a signed-in session
  cookie behind. Browsers send cookies to every port of a host, so the
  cookie also opened the bridge's own port on the same machine.
- Cross-site pages cannot drive the API of a bridge without
  authentication, and the event WebSocket refuses other origins.

## [2.77.0-rc.2] - 2026-10-09

### Fixed

- A speaker that is already connected when the bridge starts gets its
  player even if the Bluetooth adapter was busy at that moment. It used to
  stay connected but silent, with no player in Music Assistant, until its
  link dropped and came back.
- Updating an LXC or bare-metal install to a chosen version, including from
  the web interface, installs that version. When the update script first
  updated itself it lost the requested version and installed the newest
  development snapshot instead, which could be a release candidate. An
  update started by an older script now stops with "run the update again"
  rather than guessing; the second run installs the version asked for.

## [2.77.0-rc.1] - 2026-10-09

### Changed

- The bridge now speaks the Sendspin 1.0 protocol through aiosendspin 10 and
  needs Music Assistant 2.11 or later (currently in beta). Music Assistant
  2.10 cannot accept these connections; stay on the stable channel until
  2.11 is released. Music Assistant no longer reports the bridge as a
  non-compliant client.
- Speakers that require Sendspin pairing may need to be paired with Music
  Assistant again after upgrading, because the stored pairing record format
  changed.
- Scanning for, pairing and inspecting Bluetooth speakers now talks to
  BlueZ directly instead of running `bluetoothctl`. With the web UI open
  the bridge no longer starts a `bluetoothctl` process every few seconds,
  and pairing can no longer be answered by `bluetoothctl`'s own agent
  instead of the bridge's, which made the confirmation time out on some
  speakers. `bluetoothctl` is still used as a fallback when BlueZ's
  system bus cannot be reached.

### Fixed

- Artwork hosted outside Music Assistant, such as radio station logos on
  Wikimedia, shows in the web interface again. Addresses that were already
  encoded were encoded a second time, and some hosts refused the request
  without a proper client name. An image a host refuses is no longer asked
  for again on every status refresh, which filled the log with a warning
  every few seconds.

## [2.76.2] - 2026-10-09

### Fixed

- A speaker that is already connected when the bridge starts gets its
  player even if the Bluetooth adapter was busy at that moment. It used to
  stay connected but silent, with no player in Music Assistant, until its
  link dropped and came back.

## [2.76.1] - 2026-10-09

### Fixed

- Updating an LXC or bare-metal install to a chosen version, including from
  the web interface, installs that version. When the update script first
  updated itself it lost the requested version and installed the newest
  development snapshot instead, which could be a release candidate. An
  update started by an older script now stops with "run the update again"
  rather than guessing; the second run installs the version asked for.
- Artwork hosted outside Music Assistant, such as radio station logos on
  Wikimedia, shows in the web interface again. Addresses that were already
  encoded were encoded a second time, and some hosts refused the request
  without a proper client name. An image a host refuses is no longer asked
  for again on every status refresh, which filled the log with a warning
  every few seconds.

## [2.76.0] - 2026-10-09

### Added

- Speakers play through GStreamer to a named PulseAudio sink. Music Assistant pairing is optional and off by default, so a speaker plays as soon as Music Assistant finds it. Turn on Require Sendspin pairing to ask for a PIN.
- FLAC from Music Assistant is decoded before it reaches the speaker.

### Changed

- The bridge uses much less CPU on hosts where it can watch Bluetooth traffic to tell which speaker's buttons were pressed. On Home Assistant with two speakers connected, the add-on dropped from about 40% to about 12% of a CPU core.
- A bridge that cannot reach the system Bluetooth service now says so on the speaker's card instead of quietly falling back to a slower way of asking the same question. A speaker the service simply does not know is reported as that, which is a different thing and no longer looks like a broken setup.
- Connecting, disconnecting, trusting and forgetting a speaker, and powering a controller, now go to the system Bluetooth service directly instead of through the command-line tool. The service is told which controller by name, so an operation aimed at one adapter can no longer be applied to another — the failure that could switch off the wrong controller on a two-adapter host. The command-line tool still runs when the service cannot answer at all, so installs without it keep working.
- A failed Bluetooth operation now reports the reason the system gave for it — a speaker that is out of range, a bond that is already gone — rather than a reason inferred from the wording of a command's output.
- Installing the bridge no longer builds a native D-Bus extension. It was the last thing that needed the D-Bus development headers, so container and manual installs have one fewer build dependency and one fewer thing that can fail to compile on a 32-bit Raspberry Pi.
- Disconnecting a speaker that Bluetooth declines to disconnect now reports the reason it gave, instead of a generic failure.
- The Sendspin client library is 9.1.1, which works with Music Assistant 2.10 and 2.11.
- Music Assistant lists each speaker as a new player after updating from 2.75, because the bridge now identifies itself the way the current Sendspin protocol requires. The old players stay behind as unavailable: remove them in Music Assistant and add the new ones to your sync groups again.

### Removed

- The `sendspin` application package is no longer installed or used.

### Fixed

- After signing in to Music Assistant again, for example when it was reinstalled and the old token stopped working, the bridge reconnects straight away instead of waiting up to a minute.
- Switching a speaker's idle mode to keep-alive in the settings now starts the keep-alive signal straight away, and switching away stops it. Previously the change only took effect after the bridge restarted, so the speaker could still power itself off.
- Saving the settings without changing anything no longer restarts every speaker's player. On configurations written by an older version, settings the file did not list yet were counted as changed, so Music Assistant had to reconnect to every speaker.
- A speaker removed from the fleet and added back, for example from a new scan that pairs it on another Bluetooth adapter, now connects on the adapter it was added with instead of retrying the old one forever. Changing a speaker's adapter in the configuration also takes effect without restarting the bridge.
- Stopping a speaker's player, for example when its Bluetooth link drops, no longer kills the player halfway through its own shutdown and logs two errors each time.
- The warning that says no local audio backend has claimed Bluetooth audio is no longer shown when the bridge could not check at all. It is an actionable claim, and it used to be made on the strength of an unreachable service.
- A speaker whose link flaps no longer has each reconnect processed more than once. Repeated attempts left listeners behind, so one reconnect could correct the audio routing of every other speaker several times over.
- Consecutive tracks continue playing after the previous stream finishes.
- Stopping or restarting the bridge now closes each speaker process promptly instead of waiting for a timeout and forcibly killing it.
- A speaker that keeps accepting the Bluetooth link without ever offering audio, such as a JBL PartyBox switched off but still on mains power, now reaches the auto-release threshold instead of reconnecting forever ([#414](https://github.com/trudenboy/sendspin-bt-bridge/issues/414)).
- A speaker that came back on its own after an auto-release no longer sends the bridge into a tight loop that grew its memory until the system killed it ([#470](https://github.com/trudenboy/sendspin-bt-bridge/issues/470)).
- A speaker that reconnected while another Bluetooth operation held the adapter now gets its player started again instead of staying connected but silent ([#460](https://github.com/trudenboy/sendspin-bt-bridge/issues/460)).
- Music Assistant no longer loses an idle speaker 20 seconds after every connection. The bridge reconnected any player whose Music Assistant record did not repeat the bridge's own product name, but each speaker advertises its own name, so the check failed every time. Only a record from a different bridge version now triggers a reconnect ([#477](https://github.com/trudenboy/sendspin-bt-bridge/issues/477)).
- Pause and Stop in Music Assistant now silence the speaker at once instead of playing on for 5 to 30 seconds. Audio already sent ahead is discarded when the stream ends, as the Sendspin protocol requires ([#464](https://github.com/trudenboy/sendspin-bt-bridge/issues/464)).
- A volume or mute change from Music Assistant is now reported back, so the slider no longer jumps to the old level after Pause or Stop while the speaker keeps the new one ([#464](https://github.com/trudenboy/sendspin-bt-bridge/issues/464)).
- Pair and Add no longer fails with `AuthenticationFailed` on speakers that pair fine from the host. The bridge's own pairing agent now answers the confirmation instead of the one built into the pairing session ([#471](https://github.com/trudenboy/sendspin-bt-bridge/issues/471)).
- Commands the bridge sends through the Music Assistant API, such as syncing mute after a reconnect, reach the speaker again. They were addressed to an id Music Assistant no longer uses for the player, so it ignored them; speakers in a sync group are also recognised by id again instead of only by name.
- Music Assistant now reconnects to a speaker by itself after the bridge restarts, reloads its configuration or loses and regains the Bluetooth link. The bridge told Music Assistant it was shutting down for good each time, so the speaker stayed unavailable until the Sendspin provider was reloaded. The metadata refresh reconnect was affected the same way.
- The bridge's memory no longer creeps up while the web interface is open. Each open dashboard tab could hold up to 16 MB of status updates that had already been sent.
- An open web interface no longer keeps the bridge busy. It re-checked the host every two seconds, starting three bluetoothctl processes and two PulseAudio connections each time; it now checks every 30 seconds and right after a speaker connects or disconnects.
- Updating an LXC or bare-metal install from 2.75 now installs the GStreamer audio stack the new version plays through. Without it the update failed while installing Python packages. Hosts older than Debian 13 or Ubuntu 24.04 cannot run it; the update now stops with that explanation and leaves the current version installed. The update also no longer fails on hosts where the distribution already provides PyGObject.

### Security

- Debug logging no longer includes Music Assistant authentication payloads.
- Updated PyJWT to 2.15.1, urllib3 to 2.8.0, Werkzeug to 3.1.9 and multidict to 6.9.1 to pick up fixes for published vulnerabilities.

## [2.75.2] - 2026-10-08

### Fixed

- A speaker that keeps accepting the Bluetooth link without ever offering
  audio, such as a JBL PartyBox switched off but still on mains power, now
  reaches the auto-release threshold instead of reconnecting forever
  ([#414](https://github.com/trudenboy/sendspin-bt-bridge/issues/414)).
- Updating an LXC or bare-metal install to 2.76 installs the GStreamer audio
  stack the new version plays through. Hosts older than Debian 13 or Ubuntu
  24.04 cannot run it; the update stops with that explanation and leaves
  2.75 installed.

## [2.75.1] - 2026-10-08

### Fixed

- Music Assistant no longer loses an idle speaker 20 seconds after every
  connection. The bridge reconnected any player whose Music Assistant record
  did not repeat the bridge's own product name, but each speaker advertises
  its own name, so the check failed every time. Only a record from a
  different bridge version now triggers a reconnect
  ([#477](https://github.com/trudenboy/sendspin-bt-bridge/issues/477)).
- A speaker that came back on its own after an auto-release no longer sends
  the bridge into a tight loop that grew its memory until the system killed it
  ([#470](https://github.com/trudenboy/sendspin-bt-bridge/issues/470)).
- A speaker that reconnected while another Bluetooth operation held the
  adapter now gets its player started again instead of staying connected but
  silent ([#460](https://github.com/trudenboy/sendspin-bt-bridge/issues/460)).
- Pair and Add no longer fails with `AuthenticationFailed` on speakers that
  pair fine from the host. The bridge's own pairing agent now answers the
  confirmation instead of the one built into the pairing session
  ([#471](https://github.com/trudenboy/sendspin-bt-bridge/issues/471)).

### Security

- Updated PyJWT to 2.15.1, urllib3 to 2.8.0, Werkzeug to 3.1.9 and multidict
  to 6.9.1 to pick up fixes for published vulnerabilities.

## [2.75.0] - 2026-08-26

### Changed

- Pairing a speaker, repairing it through reset-and-reconnect, and the automatic re-pair after a lost bond now all run the same pairing sequence, so an option or fix that helps one of them helps all three.
- Live status updates no longer re-probe the host on every tick. The Bluetooth, audio and D-Bus checks behind the status payload are now sampled at a bounded rate and shared between listeners, which takes a status update from about 62 ms to about 6 ms — the saving multiplies by every open browser tab. Diagnostics, the setup verification page and the operator checks still measure the host when asked, and a saved config or an adapter power toggle makes the next update measure again.

### Fixed

- Disconnecting a speaker from the web UI now targets the controller that speaker is paired to, instead of whichever controller Bluetooth happened to have selected. On multi-adapter systems this could disconnect the wrong device.
- Disconnecting a speaker now reports failure when the Bluetooth command itself failed, instead of treating a command that produced no output as a completed disconnect.
- Powering a Bluetooth controller on or off from the web UI now works when the controller is picked by its `hci` name, which previously failed on Home Assistant OS and LXC installs.
- Bluetooth commands aimed at a controller by its `hci` name now reach that controller on hosts where the system does not publish the controller's address, instead of falling back to an ordering that can point at a different adapter. Powering a controller off could switch off the wrong one.
- Powering a controller on or off now reports the state the controller actually ends up in, instead of reporting a failure whenever Bluetooth confirmed the change too late to be seen.
- Pairing and reset-and-reconnect now identify the chosen controller through the kernel's own adapter numbering, with the Bluetooth service as a second opinion. On hosts with more than one adapter these paths could otherwise run against the wrong controller, which showed up as a speaker that paired "successfully" and then refused every connection.
- Pairing a speaker that is still bonded to another controller on the same host now fails with an explanation instead of reporting success while the bond stays where it was — including when the chosen controller reports it does not know the speaker at all.
- A speaker's controller is now identified through the kernel's own numbering, with a retry if the Bluetooth service starts after the bridge. A bridge that started first used to run without the faster Bluetooth path until it was restarted, and a controller that could not be identified could be addressed by position — which on multi-adapter hosts is a different controller.
- A speaker paired on a second Bluetooth controller is counted again: setup guidance used to announce that no paired speakers were available while such a speaker was connected and streaming.
- Forcing a reconnect from the web UI and disconnecting from Home Assistant now wait for a scan or pairing to finish, so two Bluetooth operations can no longer drive the controller at once and corrupt each other's results.
- Automatic reconnect now defers to an in-progress scan or pairing instead of competing with it.
- Automatic re-pairing after a lost bond now starts pairing as soon as the speaker appears instead of always waiting out a fixed discovery window, and honours the pairing options chosen in the web UI. Previously only manual pairing did.
- Repairing a speaker through reset-and-reconnect now retries the common PINs, answers older speakers' PIN prompts, and reports why pairing failed, matching manual pairing.
- A controller that refuses to start a scan is now reported as a failure instead of looking like an empty room.
- The Bluetooth scan cooldown now starts when a scan finishes rather than when it begins, so the controller actually gets its rest period between scans.
- A Bluetooth command that times out or cannot reach the controller is no longer reported as the speaker disconnecting. Such a failure used to drop the speaker's media controls, count against the reconnect limit and could eventually disable the device on its own.
- Bluetooth status reads from different parts of the bridge no longer share one connection to the system service, which was an unguarded source of the intermittent errors above.
- A speaker that reconnects repeatedly no longer leaks a system connection and an orphaned media registration on every bounce. Bluetooth kept routing the speaker's hard-key presses at a player that no longer existed, and the leak grew until the bridge was restarted.
- The media controls of a speaker whose link flaps are no longer left registered after it disconnects, which previously made its buttons appear to work while nothing was listening.
- The sink name WirePlumber publishes on Ubuntu 26.04 is understood everywhere it appears. The bridge already selected that name when connecting a speaker, but the code that reads sink names back did not recognise it.
- Entering standby, waking a speaker and the connect at startup no longer freeze the web UI and the status stream for several seconds, and no longer collide with a scan or pairing that is already running.
- Speaker processes no longer survive a bridge that was killed outright — by the system running out of memory, by a container stop, or by the Home Assistant watchdog. A survivor held onto its network port and the next start failed with an address-in-use error until someone found and killed it by hand.
- Two restarts arriving together can no longer leave a second audio daemon running unwatched, holding the speaker's audio sink and its port.
- A speaker no longer becomes silently uncontrollable after an unusually large status update. The bridge stopped reading that speaker's output, its process filled its pipe and froze, and audio kept playing while volume, pause and stop did nothing.
- A speaker whose audio daemon lost its log reader is restarted instead of wedging. The daemon blocks once nothing drains its output, which stopped it responding to volume, stop and reconnect while it still looked healthy — seen on a live bridge, where one sat blocked for eleven minutes with nothing in the log.
- Stopping a speaker now lets it say goodbye to Music Assistant and finish playing out its buffer, instead of always being cut off mid-sentence.
- A speaker's status is now published as a whole. A reader could previously catch a resynchronisation half-recorded and show a count that had gone up while the speaker was still reported as steady.
- A command the speaker process cannot carry out now reports back instead of being silently dropped, and a bridge and speaker process from mismatched versions refuse to run together rather than pretending to understand each other.
- Device state reports the audio sink a speaker is actually playing through. It read the sink name from a field nothing ever filled, so every device showed no sink name while reporting, in the same breath, that it had one.
- The live status stream and the Home Assistant event stream no longer stop working after a monitoring probe or link preview touches them: such requests used to occupy a listener slot they never released — and leave a live subscription filling a queue nobody was reading — until the bridge restarted. Both streams now share one budget.
- Saving settings while the configuration file is unreadable or corrupted now fails with an explanation instead of reporting success and replacing the file — which previously erased the web UI password, the session secret and the stored Music Assistant tokens.
- A configuration file holding valid JSON that is not a settings object is now backed up before the bridge falls back to defaults, as an unreadable one already was. Previously it was replaced with nothing to recover from.
- A speaker removed from the settings page is now unpaired only once the change has been saved. If saving failed — a full disk, a read-only configuration folder — the speaker was unpaired anyway, so a change reported as failed still had to be undone by hand.
- A change to the trusted-proxy setting now takes effect immediately instead of at the next restart. Until then the login page and the sign-in lockout could disagree about who was behind the proxy.
- The recovery card and the guidance card no longer describe the same speaker differently. Each had its own copy of the reconnect sentence reading a different source, so one screen could report a different attempt count from the other.
- The diagnostics page and the downloadable bug report now describe a speaker the same way the status page does. They took a different path through the same code and could list different problems, a different history and a different explanation for one device.
- The diagnostics bundle no longer reports that the bridge cannot reach D-Bus on a host where Bluetooth is working; it now measures the runtime it describes, so the bundle and the dashboard agree.
- Diagnostics no longer break on hosts without systemd, no longer report a device as absent when the Bluetooth tooling itself failed, and distinguish a broken Bluetooth setup from a working one with no controllers.
- When the bridge is waiting for Music Assistant to connect to it, connection diagnostics now say so and point at network discovery, instead of naming a server address that does not exist and sending the operator to the wrong end of the link.
- A pairing, scan, reconnect or reset request whose background worker fails to start no longer leaves every later Bluetooth operation reporting "another operation is already in progress" until the bridge restarts.
- Cleaning up a stale Bluetooth cache entry no longer logs a warning on installs without write access to it; the cleanup is optional and only matters for the next pairing attempt.
- The Bluetooth device-info window no longer shows terminal control codes or prompt fragments among the device's properties.
- Connection-failure log lines no longer quote the command that was sent as if it were the error reported by Bluetooth.
- Queue controls work for a speaker that is not in a Music Assistant sync group. The bridge used to guess that speaker's queue address instead of asking Music Assistant for it, so every queue command reached nothing and the device card claimed Music Assistant was disconnected while it was connected.
- Queue controls work immediately after the bridge connects to Music Assistant, rather than after the first minute. Which Music Assistant player belongs to which speaker is now learned as part of connecting.
- Queue commands are no longer reported as failed when Music Assistant is busy. The bridge waited for an answer through at most ten messages, and a household with several speakers can put more than ten update notifications on the wire between a command and its acknowledgement; the command had in fact been carried out.
- A speaker Music Assistant has no queue for is now described as exactly that, with an action that can help. It used to be reported as "Music Assistant API is not connected" — on a bridge whose connection was fine — and offered a settings page that could not fix it.
- A Music Assistant queue that is removed stops being reported. The bridge kept the last snapshot it had seen, so a speaker went on showing a queue it no longer had and offering controls for it.

### Security

- Login lockout is now counted per user behind a Home Assistant ingress or any reverse proxy given as an address range. Previously everyone behind such a proxy shared one lockout counter, so five failed logins by one person locked out the whole household.
- A login lockout now lasts its full configured duration. It was measured from the first failed attempt rather than from the moment the lockout began, so someone who spread their attempts out served a shorter lockout than someone who did not.
- Logs and bug reports no longer carry Music Assistant access tokens. Three places recorded an entire server response when it arrived in an unexpected shape — the exact case where a token is most likely to be in it — and those records reached the downloadable log and the bug-report bundle intact.
- Album art fetched through the bridge no longer carries the Music Assistant access token to a redirect target on a different host.
- Changing a speaker's volume or mute from the web interface no longer fails when the bridge is about to wake that speaker from power saving. The web request and the wake-up ran on different threads, and the combination aborted the change.

## [2.74.0] - 2026-08-07

### Changed
- The documentation site now uses Astro 7 and current Starlight, Mermaid, and image-processing releases, with diagram code loaded only on pages that need it.
- Python, container, CI, and developer tooling dependencies were refreshed and now use uv 0.12.2 consistently, including the Home Assistant and ARMv7 build paths.
- Render deployments now use Python 3.13.

### Fixed
- Documentation diagrams now preserve their source formatting and avoid duplicate initialization, so architecture and multiroom diagrams render reliably on desktop and mobile.
- Local type checking now follows the same application-package scope as CI.
- Updated `cryptography` to 50.0.0 to address `PYSEC-2026-3552` and restore a clean dependency audit.
- Bluetooth adapter selection now resolves `hci1`, `hci2`, etc. via each adapter's own D-Bus address instead of counting positions in `bluetoothctl list` output, whose ordering does not always match ascending adapter index (for example after hot-plugging a second adapter). Previously this could silently select the wrong physical adapter.
- Bluetooth sink-not-found diagnostics now ask BlueZ directly whether any local audio backend has registered an A2DP media endpoint for the device, instead of only guessing based on WirePlumber config files that aren't visible from inside a Docker container. This catches a real headless-host failure mode (WirePlumber running, but its Bluetooth monitor never registering an endpoint) that the previous file-based checks silently missed.
- Onboarding and diagnostics now recognize a headless host where the PulseAudio/PipeWire socket was never created (not just refused), and surface the same `loginctl enable-linger` guidance for it.

### Security
- The documentation dependency tree no longer reports known npm audit findings, and externally loaded Mermaid assets are bundled or pinned with integrity metadata.

## [2.73.4] - 2026-07-23

### Fixed

- **Slow Sendspin handshakes no longer restart the player daemon.** Timing telemetry now waits for clock synchronization before reading uncertainty, and optional observability tasks cannot terminate playback if metric collection fails. ([#403](https://github.com/trudenboy/sendspin-bt-bridge/issues/403))

## [2.73.3] - 2026-07-23

### Changed

- Updated `aiohttp` to 3.14.3, `certifi` to 2026.7.22, `websockets` to 16.1.1, Ruff to 0.15.22, and the Docker uv stage to 0.11.31. CI now verifies installed exact dev-tool pins against project metadata.

### Fixed

- **Bluetooth volume now uses one gain stage.** Bridge-owned sink-inputs are normalized to 100% when streams start or move, while the Bluetooth sink remains the only volume-control point; unrelated application streams are left untouched.
- **The Render demo now preserves the required `aiosendspin` override.** Demo dependencies install first and `sendspin` installs with `--no-deps`, preventing its stale 6.0.x constraint from replacing `aiosendspin` 6.1.1.

## [2.73.2] - 2026-07-23

### Fixed

- **Docker images now retain the required `aiosendspin` 6.1.1 override.** Installing `sendspin` can no longer silently downgrade the already pinned client library to 6.0.5, and every release image now fails its smoke test if the installed version drifts from `requirements.txt`.
- **Bluetooth reconnect failures now expose the actual BlueZ error.** Diagnostics preserve `bluetoothctl` stderr and discard the harmless `Agent registered` banner, while the duplicate-bridge warning validates Linux process identity before treating a reused Docker PID as another running instance. ([forum report](https://community.home-assistant.io/t/sendspin-bluetooth-bridge-turn-any-bt-speaker-into-an-ma-player-and-ha/993762/146))

## [2.73.1] - 2026-07-22

### Fixed

- **Fresh installs and upgrades on x86_64 LXC no longer fail while resolving Python dependencies.** The installer preserves the required `aiosendspin` 6.1.1 override and installs `sendspin` separately instead of asking pip to resolve its stale dependency metadata. ([#393](https://github.com/trudenboy/sendspin-bt-bridge/issues/393))

## [2.73.0] - 2026-07-22

### Added

- **Per-speaker synchronization telemetry and guided latency tuning.** Device cards can show the AVDTP delay reported by the Bluetooth speaker, offer codec-based starting values when no report exists, apply ±10/±50 ms corrections live, play calibration clicks, and run an opt-in three-trial browser-microphone comparison between two speakers.
- **Live Sendspin timing and buffer controls.** Backend output latency, buffered audio, playback error, clock offset/uncertainty, and rolling re-anchor counts now flow through device status, history API, diagnostics, and Home Assistant entities. Per-device startup lead and minimum buffer settings hot-apply without a player restart when supported by the installed client library.
- **Advanced Bluetooth recovery controls now report whether they can work on the current host.** The UI distinguishes PipeWire from classic PulseAudio, verifies the loaded Bluetooth discovery module, Linux networking capabilities, rfkill access, and USB-reset access, then disables unavailable controls with a concrete reason.
- **Adapter recovery now has structured runtime status.** Diagnostics can show when recovery ran, which adapter it targeted, its current stage, result, and failure reason without scraping log wording.

### Changed

- **Experimental features are now presented as narrowly scoped advanced compatibility tools.** Stable RSSI, room labels, pairing peer-quiesce, and microphone calibration remain visible normally; the Class of Device workaround appears only when already configured or when diagnostics identify the matching Samsung failure; recovery workarounds retain their warnings and restart requirements.
- **Risky pairing compatibility choices are now one-shot and target-bound.** Just-Works and HFP/HSP authorization apply only to the selected request, reset in the UI immediately after it starts, and the BlueZ pairing agent rejects every device other than the selected MAC. Temporarily making an adapter quiet is now accurately described as disconnecting its other speakers rather than pausing them.
- **Bluetooth discovery now starts only after explicit confirmation on one concrete adapter.** Checklist and empty-state Scan actions open the modal and emphasize **Start Scan** without starting automatically; the first detected controller is selected and the ambiguous all-adapters scope is removed. The room-handoff readiness badge is shortened to **Transfer**.
- **Test clicks now toggles a continuous synchronized metronome.** Multiple speakers join one shared 120-BPM woodblock phase, active buttons switch to Stop clicks, and live delay adjustments rejoin the shared phase with the new compensation value while microphone comparison keeps its bounded recording chirp. PipeWire uses a low-latency native stream, while an inaudible carrier and short gate pre-roll keep DSP-heavy speakers active between clicks.
- **Latency recommendations are now one-shot defaults for newly registered devices.** The first available BlueZ delay report or codec fallback is applied and persisted automatically, then permanently yields to live nudges, microphone calibration, and every other manual value. Existing devices are never changed by this initialization path.
- **Delay tuning now lives with each device's configuration actions.** The duplicate grid/list controls and standalone Delay column are replaced by one compact minus/value/plus stepper before Bluetooth actions, with a shared ±10/±50 selector, press-and-hold adjustment, metronome, and microphone controls. Microphone comparison is now a stable always-available workflow instead of an experimental opt-in.
- **Latency Assistant now uses runtime instability, not configuration alone.** Repeated re-anchors during playback produce an evidence-backed buffer recommendation, while confirmed manual or microphone calibration remains distinct from advisory Bluetooth and codec estimates.

### Removed

- **Persisted global defaults for Just-Works and HFP/HSP pairing authorization.** Legacy saved values are discarded during configuration migration so an earlier troubleshooting choice cannot silently weaken or alter later pairing attempts.

### Fixed

- **Standalone lifecycle and installation labels are now accurate.** **Save & Restart** launches a detached successor before stopping a directly started Python process, while the header reports `Standalone` unless the host exposes an actual Home Assistant, Docker, LXC, or installed systemd-service marker.
- **Live latency tuning now remains applied and renders correctly for every speaker.** Successful changes are reflected in the daemon's next status snapshot instead of being overwritten by an older value, devices without AVDTP delay reporting show their numeric codec fallback, microphone comparison accepts a Bluetooth-connected speaker from a different Music Assistant group while rejecting disconnected peers before recording begins, calibration audio waits for suspended Bluetooth sinks to wake before emitting an audible chirp, comparison uses the acoustic energy envelope so speakers with different frequency responses still correlate, and a recovered status stream clears stale backend-unavailable warnings without exhausting the web server's request workers.
- **Each Sendspin player now stays routed to its own Bluetooth speaker on PipeWire.** Bluetooth subprocesses use the PulseAudio-compatible PortAudio output that honors their explicit target sink, instead of PipeWire's shared ALSA default, and route correction remains active for later streams rather than expiring shortly after startup.

## [2.72.1] - 2026-07-13

### Added

- **A per-speaker "Reclaim" button in the Home Assistant integration.** Exposes the web-UI Reclaim action as a Home Assistant button, so you can take an auto-released speaker back over — or trigger it from an automation when the speaker comes back — without opening the bridge web UI. ([#357](https://github.com/trudenboy/sendspin-bt-bridge/issues/357))

### Changed

- **A speaker left off for a long time no longer floods the log with reconnect attempts.** The repeated "reconnecting… (attempt N)" message is now logged as a warning only on the first attempt and quietly at debug level thereafter, so the saturated-back-off retries of an unavailable speaker don't bury the rest of the log. ([#322](https://github.com/trudenboy/sendspin-bt-bridge/issues/322))

## [2.72.0] - 2026-07-13

### Added

- **Auto-released speakers now reclaim themselves when they reconnect on their own.** Once a device hit the auto-release threshold ("N consecutive failed reconnects") or the churn guard, it stayed released until someone pressed Reclaim in the web UI — so a speaker switched off overnight needed a manual click every morning. The bridge now watches released devices: when the speaker re-establishes the Bluetooth link, management is reclaimed automatically, audio is configured and the player restarts. Only automatic releases are eligible — an operator release stays released, including across restarts. A one-minute quiet period after each auto-release prevents flapping. ([#349](https://github.com/trudenboy/sendspin-bt-bridge/issues/349), [#350](https://github.com/trudenboy/sendspin-bt-bridge/issues/350))
- **WirePlumber 0.5 headless systems (Raspberry Pi OS Trixie) no longer silently fail to create Bluetooth sinks.** WirePlumber 0.5 gates Bluetooth node creation on an active logind seat by default, so on a headless box a speaker connected at the BlueZ level while no sink ever appeared. The bridge now detects the condition and logs the exact fix, the Raspberry Pi install script ships the disabling drop-in automatically, and the troubleshooting guide covers the new configuration format. ([#331](https://github.com/trudenboy/sendspin-bt-bridge/issues/331), [#347](https://github.com/trudenboy/sendspin-bt-bridge/issues/347))
- **Pairing failures caused by HFP-default speakers now explain themselves.** When BlueZ reports that no audio profile could be brought up (typical for mic-equipped speakers that insist on the headset profile first, on hosts without an HFP backend — LXC containers especially), the failure reason in logs and the web UI now names the cause and links the recipe instead of a bare BlueZ error code. The troubleshooting guide gained a host-side-fix section and the community speaker list documents the Tribit StormBox 2 fingerprint. ([#355](https://github.com/trudenboy/sendspin-bt-bridge/issues/355))

### Changed

- **Dependency modernization across the 2.72.0 cycle.** Core protocol stack `sendspin` 7.3.1 → 7.5.0 and its Sendspin client `aiosendspin` 5.3.0 → 6.1.1 (a newer, gentler audio sync corrector — the previous fixed-window startup mute is gone; see Removed), `music-assistant-client` 1.3.5 → 1.4.3, and `pulsectl-asyncio` → 1.3.2 (official Python 3.13 support plus a leaked-file-descriptor fix relevant to [#345](https://github.com/trudenboy/sendspin-bt-bridge/issues/345)). Also refreshed `dbus-fast`, `zeroconf`, `websockets`, `bluetooth-adapters`, `usb-devices`, `bluetooth-auto-recovery`, the developer toolchain, and routine transitive updates. The dependency audit stays clean.
- **The Home Assistant integration re-pairs once after this upgrade.** API access tokens for the Home Assistant custom component now use a faster verification scheme that also removes a per-request processing cost on every authenticated call. Existing tokens are retired as part of the upgrade, so the integration prompts you to re-pair a single time — a click in the add-on's Home Assistant panel, after which everything reconnects normally.

### Removed

- **The brief startup mute at the start of playback has been removed.** The bridge used to mute the speaker for the first couple of seconds of a fresh stream to hide the audio engine's sync-correction artefacts; with the updated, gentler corrector that mute (and its transport-state gating) is gone, so playback is audible immediately. Sink-routing correction is unchanged. ([#341](https://github.com/trudenboy/sendspin-bt-bridge/issues/341))

### Fixed

- **Bluetooth scan now runs on — and labels results with — the adapter actually selected in the UI.** On hosts with several adapters where the kernel's hci numbering differs from BlueZ's registration order (typically after USB hotplug), selecting an adapter could silently scan a different physical adapter and show devices under the wrong adapter name. Adapter selection now resolves through the same kernel mapping the adapter list uses, and per-adapter attribution runs in dedicated sessions. ([#340](https://github.com/trudenboy/sendspin-bt-bridge/issues/340))
- **A sick speaker daemon can no longer flood the bridge with tens of thousands of log lines per second.** When a daemon subprocess entered a pathological state (such as file-descriptor exhaustion after long disconnected periods), the bridge re-emitted every log line it produced — reported at ~22 000 lines/s, maxing a CPU core and drowning the log ring. Forwarded daemon logs are now rate-limited (50 lines/s sustained, 200-line burst) with a periodic "N lines suppressed" summary; status and error messages are never dropped. The underlying file-descriptor leak was fixed by the `pulsectl-asyncio` 1.3.2 upgrade. ([#345](https://github.com/trudenboy/sendspin-bt-bridge/issues/345))
- **Music Assistant volume, mute and transport state sync reliably again.** Current Music Assistant servers advertise a `seek_relative` transport command that the previously bundled protocol client did not recognise, which made it drop *every* controller-state update (volume / mute / play state) and flood the log with parse errors. The updated client understands the command, so state stays in sync.
- **A Home Assistant MQTT command no longer briefly freezes the whole bridge.** Pressing a button or moving a slider exposed through the MQTT integration could stall every speaker's audio sync and status updates for several seconds — and in the worst case dead-lock the bridge — while the command was handled. Commands now run off the main processing loop, so playback and status stay responsive.
- **Music Assistant volume ramps no longer trigger a burst of disk writes that can stutter audio.** Rapid volume and delay changes from the daemon are now coalesced into a single debounced save that runs off the audio path, instead of rewriting the config file on every step.
- **One speaker's slow Bluetooth stack no longer hitches the others.** Blocking system operations — adapter recovery, battery-level reads, device-name lookups, standby-sink creation, network name resolution and MQTT/config file access — were moved off the main loop, so they can't momentarily stall playback or status updates for unrelated speakers.
- **Background audio-routing corrections and monitor-loop errors are now logged with full detail** instead of failing silently, making intermittent Bluetooth issues easier to diagnose from the logs.
- **A malformed value in an uploaded or hand-edited configuration file no longer stops the bridge from starting.** Non-numeric values in legacy numeric fields fall back to a safe default with a warning instead of crashing the load in a boot loop.
- **The status and diagnostics views now correctly report whether Music Assistant is configured and which update channel is selected**, instead of always showing "not configured" and the stable channel.
- **Changing the Music Assistant server address or token now correctly asks for a restart to take effect**, rather than reporting the change as applied while the bridge kept using the old connection.
- **A speaker process that can't be stopped gracefully is now reliably force-stopped and reaped**, so its audio port is freed for the next start (fixes occasional "address already in use" after a restart).
- **Hardened the status channel between the bridge and each speaker process** so heavy log/status traffic can't interleave and corrupt a message, and a status update mid-change can no longer crash the reporter.
- **Bluetooth reconnect handling no longer accumulates duplicate signal handlers across reconnects** (which caused repeated reconnect and Home Assistant re-registration work), and audio is now configured immediately after a reconnect instead of after a fixed delay.
- **A forced reconnect or reset now waits behind an in-progress scan or pairing** instead of driving the Bluetooth adapter at the same time, and returns a clear "operation already in progress" response.
- **Saved per-speaker volumes are no longer lost when the stored address differs only in letter case** from the configured device.
- **Unrecognised on/off payloads sent to a switch entity are now rejected instead of defaulting to "on".**
- **Corrected Home Assistant entity categories and internal status labels** that an earlier refactor had mangled, so the custom component's configuration entities are categorised correctly again.
- **The Home Assistant integration now recovers on its own after the bridge restarts** — it pulls a fresh snapshot as soon as the event stream reconnects and polls on a slow safety-net interval, instead of showing stale entity states until the next event.
- **Rotating or invalidating the bridge's API token now prompts Home Assistant to re-authenticate** instead of the integration silently freezing until a restart.
- **Adding the integration is more robust to a slow or unreachable bridge** — connection timeouts and non-JSON responses during setup now surface a clean error instead of an unhandled failure.
- **A malformed or partially-written addon configuration can no longer prevent startup**: the option translator preserves prior settings on a best-effort basis and writes the generated configuration atomically, so an interrupted run can't leave a truncated file.
- **A Bluetooth adapter's saved name is no longer lost (or duplicated) when its address is stored in a different letter case** than the detected hardware.
- **The auto-disable reconnect threshold no longer resets to 5 when you set it to 0.** Saving `0` (unlimited reconnects, opting out of auto-disable) from the settings form used to be silently reverted to the default on the next save/reload, because a one-time upgrade migration re-ran on every save. The setting now sticks. ([#332](https://github.com/trudenboy/sendspin-bt-bridge/issues/332))

### Security

- **Security dependency bumps closing every CVE flagged by the dependency audit.** `aiohttp` 3.13.5 → 3.14.1 (eleven advisories spanning request-smuggling, header-parsing and resource-exhaustion fixes), `cryptography` 48.0.0 → 49.0.0 (GHSA-537c-gmf6-5ccf), and `PyJWT` 2.12.1 → 2.13.0 (five PYSEC-2026 advisories in the token-verification path). `dbus-fast` bumped 5.0.3 → 5.0.22, carrying further D-Bus message-parser hardening, and `pillow` 12.2.0 → 12.3.0 (five advisories). The CVE audit reports a clean tree. ([#333](https://github.com/trudenboy/sendspin-bt-bridge/pull/333), [#336](https://github.com/trudenboy/sendspin-bt-bridge/pull/336))
- **The web-UI password can no longer be bypassed on standalone (non-Home-Assistant) installs.** The automatic sign-in used for Home Assistant's ingress is now honored only when the bridge actually runs as a Home Assistant add-on. On plain Docker / LXC deployments a local process on the host can no longer present an ingress marker to skip the login prompt.
- **A local process on a standalone host can no longer mint a full-access API token.** The one-shot Home Assistant pairing endpoint now operates only when running as a Home Assistant add-on, matching where legitimate pairing actually happens.
- **Revoking an API token now requires the same anti-forgery token as creating one**, so a malicious web page can no longer silently delete your tokens.
- **The MQTT "Test connection" button no longer sends your saved broker password to a different broker.** When the password field keeps its masked placeholder, the saved password is reused only if the host and port match the saved broker; testing against any other broker requires entering the password explicitly.
- **Outgoing event webhooks are re-checked at delivery time, not just when they are added.** Delivery now verifies the address actually connected to, blocking a webhook host that later resolves to a loopback, private-network, or cloud-metadata address (DNS-rebinding).
- **Server-side link checks now correctly handle IPv4-mapped IPv6 addresses**, closing a path that could have reached loopback or cloud-metadata endpoints through a crafted address.
- **The bug-report submission rate limit can no longer be bypassed by spoofing a forwarding header** — the client address is trusted from a forwarding header only when the request arrives through a trusted proxy.
- **Authentication and token exchange responses are no longer written to debug logs**, so a long-lived token or authorization code can't leak into captured log output.

## [2.71.2] - 2026-05-29

### Changed

- **Connect-failure log lines now carry the underlying BlueZ error.** When a configured speaker is paired/bonded/trusted but won't connect, the bridge used to log only `Failed to connect (not connected after 5 status checks)` and discard `bluetoothctl`'s stdout — hiding the actual reason (`br-connection-page-timeout`, `br-connection-already-active`, `Profile unavailable`, link-key mismatch, …) behind a generic warning. The failure warning now includes a single-line excerpt of the connect output, so the operator can distinguish "speaker is off / out of range" from "speaker is already paired with another host" without a follow-up bug report. ([#302](https://github.com/trudenboy/sendspin-bt-bridge/issues/302))
- **Dependency bumps**: `aiosendspin` 5.2.0 → 5.3.0, `dbus-fast` 4.0.4 → 5.0.3, `zeroconf` 0.148.0 → 0.149.16, `certifi` 2026.4.22 → 2026.5.20, and the `ruff` dev pin 0.15.12 → 0.15.13. The `dbus-fast` 5.x series adds denial-of-service hardening to its D-Bus message parser (container nesting and message-size bounds); its only behavioural change defers the socket connect from construction to `connect()`, which the bridge already calls, so no code changes were required.

### Fixed
- **Battery-powered Bluetooth speakers: audio configuration is now triggered immediately when the speaker auto-reconnects.** Previously, when a configured speaker had been off long enough for the reconnect backoff to saturate at five minutes, the bridge would still wait out the entire remaining backoff before noticing the speaker had come back via `PropertiesChanged: Connected`, then take another `bt_check_interval` seconds to schedule the next attempt. The visible symptom was "I turn the speaker on, but it's three to five minutes before I can play anything." The failed-reconnect backoff sleep is now interrupted by an external connect event, so audio routing is configured within a couple of seconds of the speaker rejoining the bus. ([#312](https://github.com/trudenboy/sendspin-bt-bridge/issues/312))
- **Proxmox LXC: fail-loud at startup if an incompatible `sendspin` package is installed.** When `deployment/lxc/upgrade.sh` couldn't replace an older `sendspin` — for example 7.0.0 left over from a 2.57.x→2.66.x install — the bridge would start with a stale dependency whose daemon entry-point still takes an extra argument that the bridge dropped in v2.69.0. The daemon then crashed every 5 s in a tight restart loop with an obscure `TypeError`, with no hint that the actual problem was a pip-install that silently failed during the previous upgrade. The bridge now resolves the installed `sendspin` version at startup and refuses to start, with a single-line remediation command pointing at `pip3 install --break-system-packages -U "sendspin>=7.3.0,<8.0.0"`, when it falls outside the supported range. ([#324](https://github.com/trudenboy/sendspin-bt-bridge/issues/324))
- **Proxmox LXC `upgrade.sh` no longer silently swallows `pip install` failures.** The four `pip3 install` calls in the dependency-update and editable-install steps previously chained `2>/dev/null || true`, so a transient PyPI hiccup or a constraint conflict against `--break-system-packages` would leave stale dependencies on disk and the script would report success. Each call now surfaces its exit code via `die`, with a message that names which step failed — root cause of the silent path that led to [#324](https://github.com/trudenboy/sendspin-bt-bridge/issues/324).
- **Ubuntu 26.04 / WirePlumber: Bluetooth audio sinks published with a raw colon-separated MAC are now discovered.** WirePlumber's newer naming convention publishes BT outputs as `bluez_output.XX:XX:XX:XX:XX:XX` (raw MAC, no `.1` / `.a2dp-sink` suffix). The bridge previously tried four PipeWire/PulseAudio patterns based on the underscore-substituted MAC and missed this variant, falling back to the default audio device with no audible cue. The pattern is now included in the discovery list, last so the more specific PipeWire/PulseAudio shapes still win when both forms exist. ([#314](https://github.com/trudenboy/sendspin-bt-bridge/issues/314))
- **BlueZ 5.82 + PipeWire: card-profile auto-switch and cycle helpers no longer false-warn on already-correct cards.** PipeWire publishes the A2DP sink profile as `a2dp-sink` (with a dash) while classic PulseAudio uses `a2dp_sink` (underscore); both are accepted by `pactl set-card-profile`. The bridge's profile auto-switch was hard-coded to the underscore form, so on PipeWire hosts it logged `BlueZ card … has no a2dp_sink profile available` even when the card already exposed `a2dp-sink` and was active on it. Both spellings are now treated as equivalent, and whichever variant the card advertises is the one passed through to pactl. ([#314](https://github.com/trudenboy/sendspin-bt-bridge/issues/314))

## [2.71.1] - 2026-05-15

### Added
- **New documentation page: Bluetooth Speakers** — consolidates field datapoints on the speakers and headphones that have been driven through the bridge. Three tiers (confirmed working / working with caveats / documented quirks), every row linked back to the originating issue or to the production-fleet inventory. Initial roster covers IKEA ENEBY / VAPPEBY / Kallsup, Yandex Mini 2, Lenco LS-500, Sony WH-1000XM4 (BlueZ ≥ 5.82 caveat), Samsung Q910B (CoD `0x00010c` workaround), Synergy S65 (BlueZ 5.85 floor), JBL PartyBox Encore 2 (solo-only), HMDX Jam, EDIFIER B3, Anker Soundcore 2/3, Xiaomi Mi, Sony STR-DN1080, HK Onyx Studio 3 quirk. Mirrored in EN + RU and added to the sidebar. ([#166](https://github.com/trudenboy/sendspin-bt-bridge/issues/166), [#172](https://github.com/trudenboy/sendspin-bt-bridge/issues/172), [#191](https://github.com/trudenboy/sendspin-bt-bridge/issues/191), [#210](https://github.com/trudenboy/sendspin-bt-bridge/issues/210), [#213](https://github.com/trudenboy/sendspin-bt-bridge/issues/213), [#269](https://github.com/trudenboy/sendspin-bt-bridge/issues/269), [#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))

### Changed
- **Documentation: x86_64 CPU baseline (`x86-64-v2` / SSE4.2 + POPCNT) is now spelled out** on the Docker, LXC and HA addon installation pages, and there is a dedicated **CPU-baseline crash (SIGILL / signal=4)** section in the troubleshooting guide with a one-line `grep /proc/cpuinfo` check and resolution paths for bare-metal, QEMU/KVM, and Docker `--platform` cases. The bundled audio path (PyAV / ffmpeg / NumPy) has been on this baseline since the v2.50.x NumPy 2.x bump, but the requirement was only mentioned in journey-log entries until now; v2.71.0's daemon-exit observability finally surfaces the underlying `SIGILL` instead of presenting it as a silent ~10 s restart loop. Mirrored in EN + RU. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Bluetooth Adapters docs: community-tested adapter block added** with four Amazon ASINs verified by the field ([#295](https://github.com/trudenboy/sendspin-bt-bridge/issues/295)) — `B08R8992YC` (UGREEN 80889) and `B09C25VRXD` (TP-Link UB500 Nano UK) as recommended buys; `B0DHJHMHFS` (TP-Link UB500 **Plus**, external antenna) and `B0CP5WQ7L8` (ZEXMTE 180 m long-range) added to the avoid list with the pattern documented: long-range / high-gain-antenna BT 5.3 variants currently underperform for A2DP streaming compared to plain RTL8761B BT 5.0 nano sticks. aptX / Snapdragon Sound transmitters such as the Creative BT-W6 are now called out in the avoid list since the bridge streams strictly via A2DP/SBC. Mirrored in EN + RU.

### Fixed
- **Proxmox LXC update path now works again, both from the web UI button and from the standalone `bash <(curl …)` runner.** The same April 29 deployment reorg that broke fresh-install (fixed in v2.71.0) also broke updates: the in-app resolver still looked for `upgrade.sh` at `/opt/sendspin-client/lxc/` instead of `/opt/sendspin-client/deployment/lxc/`, so the **Update now** button responded `upgrade.sh not found` on every install made after the reorg; the runner script's own `install_systemd_units` step copied two systemd unit files from a `lxc/` subdirectory of the staged tree that no longer exists, dying with `cp: cannot stat '…/app-stage/lxc/pulseaudio-system.service'`; and the script's chicken-and-egg self-update fetch (designed to pull a fresh `upgrade.sh` before running, so a bug in the current upgrader can be fixed remotely) was hitting a 404 against `/lxc/upgrade.sh` on `raw.githubusercontent.com`. All three pointers now reference `deployment/lxc/`; the in-app resolver keeps the legacy `/opt/sendspin-client/lxc/` location as a fallback so pre-reorg installs can still update. ([#309](https://github.com/trudenboy/sendspin-bt-bridge/issues/309))
- **Proxmox LXC `upgrade.sh` no longer leaves the service in a `No module named sendspin_bridge` restart loop** when the swap completes successfully. The editable bridge package (`pip install -e`) was being registered against the temporary `mktemp -d` staging directory **before** the staged tree was moved to `/opt/sendspin-client`; once the script exited, the `trap cleanup EXIT` deleted the staging directory, leaving the `.pth` in `site-packages` pointing at a path that no longer existed. Rollback couldn't recover either, because it didn't re-register the editable install for the restored old tree (the `.pth` had already been clobbered during the upgrade attempt). The editable install now runs **after** the `mv` swap, against the final `/opt/sendspin-client` path, and the rollback path does the same against the restored backup. Reported by @Pauld-1 in #309.
- **Proxmox LXC `upgrade.sh` self-update no longer corrupts process-substitution invocations.** When the script was launched as `bash <(curl -fsSL …/deployment/lxc/upgrade.sh)` — exactly the form the README and the in-bridge update guidance recommend — `${BASH_SOURCE[0]}` is `/dev/fd/N` (a pipe), so the self-update step's `cp ${new} ${BASH_SOURCE[0]}` silently failed against the read-only pipe and the follow-up `exec bash ${BASH_SOURCE[0]}` re-read the partially-consumed pipe, producing a `syntax error near unexpected token '('` somewhere in the middle of the script rather than running the upgrade. The self-update step now early-returns when `${BASH_SOURCE[0]}` is not a regular file — the curl invocation that fed bash already fetched the latest copy, so the in-script self-update is redundant in that case anyway. Reported by @Pauld-1 in #309.

## [2.71.0] - 2026-05-15

### Added
- **Strict validation for the `SENDSPIN_SERVER` config field.** Values with a scheme prefix (`http://`), embedded port (`:8095`), path/slash, or whitespace are now rejected with a clear, field-specific error — both in the web-UI form (inline message + native `pattern` check) and via `POST /api/config`. A startup pre-flight gate in the bridge also refuses to spawn the daemon when a raw config edit slipped a malformed value past the form, populating the device's banner with the same actionable message instead of looping silently. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Daemon-exit events now surface exit code, signal, lifetime, and a tail of the daemon output** in the parent log and on the device card. The same data is recorded into a per-device spawn-history ring that the diagnostics report renders in the new **`--- SENDSPIN CONNECTION ---`** block, with resolved target URL, reachability probe result, and the last 5 spawn cycles annotated as expected/unexpected. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Automatic detection of repeating-interval daemon exits.** When the last three unexpected daemon exits land within ±1 s of each other (the connection-handshake-timeout signature behind the silent-10s-loop class of bug), the bridge raises a specific guidance banner — "Sendspin daemon exits every ~Ns" — instead of cycling restart-loop warnings forever. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Test connection button on the Music Assistant settings card.** Probes the configured host/port (or the value currently in the form) and reports OK, port-shift warning, malformed-config error, or unreachable — without persisting anything. Backed by `POST /api/sendspin/test`. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Two new operator-guidance issues**: one fires when the SENDSPIN_SERVER value is malformed (config error, caught at validation or pre-flight); the other fires when the recurring-interval daemon-exit pattern is detected (runtime). Both carry targeted remediation actions to the matching settings card. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Raspberry Pi installer auto-enables `loginctl enable-linger`** for the audio user when PipeWire is detected, so the user systemd manager (which owns WirePlumber and the `bluez_*` sinks) survives logout and reboots without an interactive session. Previously the install completed cleanly but the bridge lost its audio sinks on next reboot until the user logged in once.
- **Raspberry Pi preflight check now flags missing `libspa-0.2-bluetooth`** when PipeWire is the active audio system. The diagnostic surfaces a single-line install command instead of leaving the operator to deduce it from "speaker pairs but no audio sink appears" symptoms.

### Changed
- **Default Sendspin port is now `8927`** to match Music Assistant's actual upstream Sendspin provider. Configs that explicitly pin the legacy `9000` keep working — the port probe now runs on every daemon spawn, dials the configured port first, and auto-shifts to `8927` when the configured port is closed. The HA addon description has been corrected to stop claiming `9000` "matches the MA default". ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Troubleshooting docs now document the BlueZ version requirement for the v2.70.0 AVDTP-collision fix.** The fix decides whether to skip the A2DP stabilization delay by reading `org.bluez.MediaTransport1.State` after a Bluetooth reconnect — that is only reliable on BlueZ ≥ 5.79. On Raspberry Pi OS Bookworm (BlueZ 5.66) the transport state returns `idle` prematurely during AVDTP setup, so the bridge takes the fast-path anyway and the Sony WH-1000XM4 reconnect storm continues. The new section in the English and Russian troubleshooting pages explains the symptom, the version split, and the recommended upgrade path (Debian Trixie / fresh Raspberry Pi OS 12 / HAOS 17.1+ all ship BlueZ ≥ 5.82). Community-verified by @arisonpl. ([#269](https://github.com/trudenboy/sendspin-bt-bridge/issues/269))
- **Proxmox VM installer apt list now includes `libspa-0.2-bluetooth`** so PipeWire on the freshly-provisioned VM has a Bluetooth audio backend out of the box — Ubuntu 24.04 ships PipeWire as the default audio system but doesn't pull this plugin in by default.
- **Headless-PipeWire docs now start with the `libspa-0.2-bluetooth` install step** before the linger / `with-logind` workarounds; whichever fix you needed before, the package install was a silent prerequisite. Mirrored in EN + RU Docker installation and troubleshooting pages.
- **`sendspin` upstream bumped 7.1.0 → 7.3.1.** Pulls in upstream fixes that affect this bridge directly: the server-command listener is no longer lost after a daemon reconnect, `sendspin serve` no longer crashes on Python 3.12, the audio-sync delta is now correct after a server-driven delay change, mid-stream joins no longer trigger an unwanted catch-up burst, and the ALSA backend now closes its device cleanly. Also includes PulseAudio/PipeWire integration improvements and brings `stream/clear` / `stream/end` back into spec compliance with the role-version fields removed.
- **Other dependency bumps**: `cryptography` 47.0.0 → 48.0.0, `requests` 2.33.1 → 2.34.1, `idna` 3.13 → 3.15, `propcache` 0.4.1 → 0.5.2, and the `astral-sh/uv` Docker base image 0.11.11 → 0.11.14.
- **"Base player listen port" hint in the Settings UI shortened** so it fits on a single line at standard widths instead of wrapping.

### Fixed
- **The bridge no longer silently constructs malformed WebSocket URLs** such as `ws://http://host:port:port/sendspin` when `SENDSPIN_SERVER` is set to a full URL by mistake. The Sendspin daemon used to exit at the websockets open_timeout (~10 s) with no Python traceback, no exit-code log, and no `last_error` on the device card, leaving operators no signal to act on — debug threads on this could take many round-trips. The bridge now fails fast with a clear, field-specific error before spawning the daemon. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))
- **Proxmox LXC fresh-install one-liner now works again.** The April 29 reorganization moved deployment scripts from `lxc/` into `deployment/lxc/` but missed updating the internal download URL inside the Proxmox helper script and the file-copy paths inside the LXC installer itself; the four supporting files (PulseAudio configs and the two systemd units) were silently `cp`-failed and the installer aborted before reaching the first runnable bridge. The installer scripts, the Proxmox helper, the LXC quick-install docs (en + ru) and the deployment README all now point at the canonical `deployment/lxc/` path, so `bash <(curl -fsSL .../proxmox-create.sh)` completes end-to-end.
- **LXC installer missing build dependencies for `dbus-python`.** `dbus-python` has no binary wheel on PyPI and pip therefore builds it from source; the build needs `pkg-config`, `libdbus-1-dev` and `libglib2.0-dev` which the installer's `apt-get install` list didn't include, so the install failed at the `pip install -r requirements.txt` step with a `meson` "Did not find pkg-config" error. The three packages have been added to the installer's system-package list.
- **LXC installer: bulk pip install switched to `--ignore-installed`** instead of patching a per-package allow-list every time a new Debian-shipped Python package without a `RECORD` file shows up. The whole "Cannot uninstall X, RECORD not found" class of bug (seen on `typing-extensions`, `blinker`, `requests`, `Pygments`, `rich`) now resolves once and for all — pip installs bridge dependencies into `/usr/local/lib/.../site-packages/` over the Debian originals without touching them.

## [2.70.1] - 2026-05-12

### Changed
- **Documentation: the `static_delay_ms` per-device setting now reads as the Sendspin protocol actually implements it.** The previous wording described it as "additional forward delay" added on top of the bridge's own latency compensation, with guidance to "raise the value for speakers that consistently play *ahead* of the rest of a group". The Sendspin client actually does the opposite — it *subtracts* `static_delay_ms` from each chunk's play-time, so audio is emitted to the kernel earlier by exactly that amount, and the speaker's hardware latency then adds it back. The right framing is "declares how much extra latency this speaker's hardware adds beyond the audio sink"; raise it for speakers that play *behind* the group (their real hardware latency exceeds what the current setting compensates), lower it for those that play ahead. Affects [Per-device fine-tuning](/devices/#per-device-fine-tuning), the MassDroid measurement workflow, and the configuration reference. ([#284](https://github.com/trudenboy/sendspin-bt-bridge/issues/284))

### Fixed
- **A Sendspin daemon WebSocket failure that has already recovered no longer rings as a current concern in *Recent Errors*.** When the bridge addon started a few seconds ahead of Music Assistant's Sendspin server, the daemon's connection watchdog wrote `Cannot connect to Sendspin server at ws://…/sendspin. Check that SENDSPIN_PORT matches your Music Assistant Sendspin port.` to the device's last error, then cleared it once the next attempt succeeded. The original `runtime-error` event, however, stayed in the per-device recent-events ring buffer for the whole uptime — so the bug-report excerpt and the recovery timeline kept presenting a long-since-resolved boot race as an active failure, sending operators to chase a non-existent port mismatch. The bridge now emits a follow-up `runtime-error-cleared` event when the underlying condition resolves, the recovery timeline downgrades the earlier error to an info-level "(recovered)" annotation, and the bug-report excerpt no longer surfaces it as an error. ([#296](https://github.com/trudenboy/sendspin-bt-bridge/issues/296))
- **Raspberry Pi install guide no longer 404s on the quick-start one-liner.** The English and Russian Raspberry Pi installation pages, and the installer script's own self-documentation comment, all pointed `curl …` at a `scripts/` directory that hasn't existed since the installer moved under `deployment/raspberry-pi/`. The one-liner therefore piped a GitHub 404 page into `bash` and failed in confusing ways — typically users reported that the script "couldn't install Docker." All three pointers now reference the actual path. ([#283](https://github.com/trudenboy/sendspin-bt-bridge/discussions/283))
- **Raspberry Pi one-liner installer now writes the initial bridge configuration to the directory the container actually reads.** The canonical compose file binds `/etc/docker/Sendspin` into the container as the config directory, but the installer was writing its generated configuration under `~/sendspin-bt-bridge/config/` instead — so any pre-populated speakers, server, or timezone were silently ignored and the first start ran with an empty configuration. The installer now provisions `/etc/docker/Sendspin` with the correct ownership before writing the initial configuration, and the bridge's "Config write: ✓ writable" startup banner is satisfied out of the box. ([#283](https://github.com/trudenboy/sendspin-bt-bridge/discussions/283))
- **Raspberry Pi one-liner installer no longer fails the very first `docker compose pull` when it just installed Docker itself.** Right after `get.docker.com` + `usermod -aG docker`, the new `docker` group is not yet active in the running shell, so the follow-up compose call hit `permission denied on /var/run/docker.sock` and the user concluded that Docker installation itself had failed. The installer now detects this case and either falls back to `sudo` for the remaining docker steps or aborts with an explicit "log out and back in, then re-run" message. ([#283](https://github.com/trudenboy/sendspin-bt-bridge/discussions/283))
- **Raspberry Pi pre-flight check no longer prints invalid JSON in its recommended configuration block.** The previous output left a trailing comma after the last `BLUETOOTH_DEVICES` entry and embedded a `# Add speakers via web UI` hint inside the JSON document, so users who copy-pasted the recommendation got a JSON parse error. The block now emits valid JSON; the hint is printed after the JSON document.
- **Raspberry Pi `.env` generated by the installer now includes `AUDIO_GID`** alongside `AUDIO_UID`. Without it, hosts whose audio user is in a non-default group fell back to GID 1000, which could lock the bridge process out of the user-scoped audio socket. The pre-flight check script already recommended both; the installer is now consistent with it.
- **Manual Raspberry Pi install steps now include the BlueZ prerequisite.** On a fresh Raspberry Pi OS Lite image (Trixie in particular) `bluez`, `bluez-tools` and `rfkill` are not present by default and Bluetooth is soft-blocked, which manifested later as "no controller detected" inside the container. The manual install path now installs the BlueZ stack and runs `rfkill unblock` + `systemctl enable --now bluetooth` before the Compose step. The one-liner installer already handled this; only the manual path was missing it. ([#283](https://github.com/trudenboy/sendspin-bt-bridge/discussions/283))

### Security
- **urllib3 bumped from 2.6.3 to 2.7.0** to clear CVE-2026-44431 and CVE-2026-44432, both surfaced by `pip-audit` in CI on 2026-05-12. urllib3 is an indirect dependency pulled in via `requests`/`aiohttp`; no code changes were required on our side.

## [2.70.0] - 2026-05-11

### Added
- **Recovery banner distinguishes "never paired" from "paired but offline"** so the remediation hint is correct out of the box: a device that has never appeared in BlueZ now shows a dedicated card with a Start pairing primary action instead of the generic "needs re-pairing" / "is disconnected" text. ([#260](https://github.com/trudenboy/sendspin-bt-bridge/issues/260))
- **Start pairing button on device cards for never-paired devices.** Visible only when the bridge has flagged the device as never-paired in this session; deep-links to the Bluetooth scan modal with the device MAC pre-highlighted in the paired list. The Reconnect button on the same card is disabled in this state because reconnect is futile until pairing succeeds. ([#261](https://github.com/trudenboy/sendspin-bt-bridge/issues/261))
- **Pre-submit "likely causes" hint in the bug-report modal.** When diagnostics match a known pattern — never-paired device, audio sink missing, Music Assistant not connected, or no Bluetooth adapter detected — the bridge surfaces a hint block above the form with a one-click remediation link. A "Report anyway" dismiss keeps genuine bug paths unblocked. The classifier runs locally on the bridge, so it works offline before the bridge can reach GitHub. ([#262](https://github.com/trudenboy/sendspin-bt-bridge/issues/262))
- **Never-paired devices are now auto-disabled** after the bridge exhausts `BT_MAX_RECONNECT_FAILS` attempts on a configured MAC that BlueZ has no record of. The flip persists to `config.json` (and to the HA addon `options.json`) so the reconnect storm doesn't resume across bridge restarts. The recovery banner surfaces a Re-enable action that clears the state and lets the operator retry pairing. ([#263](https://github.com/trudenboy/sendspin-bt-bridge/issues/263))

### Changed
- **`BT_MAX_RECONNECT_FAILS` default changed from 0 (unlimited) to 5.** Existing configs that still carry the legacy 0 are migrated to 5 automatically on first load so the new never-paired auto-disable feature engages without an explicit operator action. Operators who want unlimited reconnects can set the value back to 0 after the upgrade — the migration is one-shot. ([#263](https://github.com/trudenboy/sendspin-bt-bridge/issues/263))
- Documentation: troubleshooting guide now covers audio stuttering from WiFi+Bluetooth co-existence on hosts with an integrated combo radio such as the Intel NUC N100, with an `rfkill block wifi` workaround for Ethernet-wired hosts. ([#287](https://github.com/trudenboy/sendspin-bt-bridge/pull/287))
- Documentation: PipeWire installation guide now explains that WirePlumber's `with-logind` integration also causes Bluetooth to drop on SSH/desktop logout (in addition to the 10-second endpoint churn already documented), and routes both symptoms to the existing per-user override. ([#286](https://github.com/trudenboy/sendspin-bt-bridge/pull/286))

### Fixed
- **MQTT discovery for per-device configuration controls now works on Home Assistant 2026.5+.** The bridge was publishing a non-standard `entity_category` value (`sendspin_bridge.config`) for the eight settings entities — `Enabled`, `BT management`, `Standby`, `Power save`, `Idle mode`, `Keep-alive method`, `Static delay`, `Power save delay`. Earlier Home Assistant releases silently dropped the value; 2026.5 strictly validates against the `EntityCategory` enum and rejected each discovery message with `expected EntityCategory or one of 'config', 'diagnostic'`, breaking those entities and flooding the HA core log with one error per entity every 30 seconds. The bridge now ships the standard `config` category, which also groups those controls under the *Configuration* section on the HA device card.
- **AVDTP-collision reconnect loop on Sony WH-1000XM4 and similar A2DP sinks no longer pins reconnect attempts in a permanent loop on PipeWire stacks.** When the cached sink name was still valid after a Bluetooth reconnect, the bridge took a fast-path that skipped the 3-second A2DP stabilization delay even though BlueZ's underlying AVDTP transport hadn't finished settling. With certain peers the anti-pop sink mute then raced with the peer's own AVDTP-Suspend, producing a cluster of `cancel_request() Start: Operation canceled` and `SEP in bad state` errors in `bluetoothd` and an immediate disconnect roughly fourteen seconds after each reconnect. The bridge now queries `org.bluez.MediaTransport1.State` before taking the fast-path and only does so when the transport is `idle` or unknown; an `active` transport falls back to the regular delayed-discovery path. ([#269](https://github.com/trudenboy/sendspin-bt-bridge/issues/269))
- **The anti-pop sink mute applied during daemon startup is now deferred until the Bluetooth peer has opened (or is opening) its A2DP stream endpoint.** Sony WH-1000XM4 and a few other A2DP sinks treat silence on a half-formed transport as "no inbound stream" and proactively send AVDTP-Suspend; if Music Assistant subsequently starts streaming, PipeWire's AVDTP-Start collides with that Suspend. The daemon now polls `MediaTransport1.State` for up to 1.5 seconds and only mutes when state is `pending` or `active`, with a safety fallback that mutes anyway on timeout so anti-pop coverage isn't lost on adapters where transport state cannot be introspected. ([#269](https://github.com/trudenboy/sendspin-bt-bridge/issues/269))
- **The startup unmute watchdog no longer burns eight seconds on doomed retries after the Bluetooth sink has already been torn down.** Previously, every failed reconnect produced four `aset_sink_mute: sink ... not found` warnings spaced two seconds apart. The watchdog now probes the sink list once after the first failure and short-circuits the retry loop when the sink has disappeared; transient failures with the sink still present keep the existing three-retry behavior. ([#269](https://github.com/trudenboy/sendspin-bt-bridge/issues/269))
- **RSSI refresh task no longer dies on permission-constrained sandboxes.** On Proxmox LXC (or any environment without `CAP_NET_RAW`) the kernel denies the `AF_BLUETOOTH` raw-socket bind and the underlying `btsocket` library raises `BluetoothSocketError("Unable to open PF_BLUETOOTH socket")` — a class that inherits from `BaseException` rather than `Exception`, so the existing safety net let it slip through and kill the per-device RSSI refresh task on its very first tick. The signal-strength chip then stopped updating for the lifetime of the bridge process. The wrapper now degrades silently for every failure mode of the socket open while still propagating cooperative-shutdown signals (task cancellation, `KeyboardInterrupt`, `SystemExit`, `GeneratorExit`). Audio playback was unaffected; this purely restores the RSSI badge on LXC. ([#291](https://github.com/trudenboy/sendspin-bt-bridge/issues/291))

## [2.69.0] - 2026-05-08

### Changed
- **Bumped the bundled Sendspin audio engine from 7.1.0 to 7.3.0.** Pulls in upstream PulseAudio / PipeWire integration improvements and better audio device discovery (7.2.0), plus two playback-stability fixes that show up regularly in this bridge's flows: mid-stream joins (after a Bluetooth reconnect or a hot config save that triggers a speaker restart) no longer audibly catch up, and changing the per-player sync delay from Music Assistant no longer produces a brief audio glitch from a wrong sync delta. No configuration changes required.

### Fixed
- **Speakers no longer crash on every connect after the 2.69.0-rc.3 release.** A signature drift between the bundled Sendspin 7.3.0 audio engine and the bridge's WebSocket-heartbeat override produced a `TypeError` the moment the daemon tried to start its server-initiated listener, so the speaker subprocess died, restarted in 30 s, died again, and never got past the connect step. The override now matches the new upstream signature and a regression test locks the contract so the next upstream bump fails fast in CI instead of in production.
- **HA addon: "Release Bluetooth" toggle now survives an addon or Home Assistant restart.** Previously the released state was forgotten on restart, the bridge silently re-grabbed the BT device, and only released it again after the configured idle timeout — which interrupted whatever else was using the speaker (for example a TV soundbar over HDMI/ARC). The released flag now carries forward in the addon's options-to-config rebuild so reclaiming requires an explicit user action. ([#276](https://github.com/trudenboy/sendspin-bt-bridge/issues/276))
- **Hot-apply settings now stay consistent with the speaker process.** When a settings save couldn't reach a speaker's audio process (process exiting, broken pipe), the bridge previously updated its own copy of the value anyway, so the UI showed a value the speaker had never received. The save path now writes the command to the speaker process first and only commits the bridge-side value after that write succeeds — failures are surfaced as an error in the save summary instead of a silent split-brain.
- **Changing the log level in the main settings form now switches the bridge process logs immediately.** Previously only the speaker subprocesses picked up the new level, while the bridge itself stayed on the old level until the next restart. The dedicated log-level toggle on the dashboard already worked correctly; the main settings form is now consistent with it.
- **Hot-apply settings that don't ack within the response window are no longer flagged as errors.** A busy audio loop (HAOS-VM, multi-speaker churn) could push the IPC ack past the 500 ms cap and the UI would show a red "Errors" banner even though the change later landed. The cap is raised to 1.5 s to absorb realistic latency and slow acks now appear in a neutral "Pending live" group with a wait icon.
- **Saving a global setting no longer triggers a simultaneous reconnect storm on every speaker.** When a global field changed, all active speakers had their audio process restarted in parallel; on multi-speaker setups this overwhelmed BlueZ/PulseAudio and produced spurious disconnects. Restarts are now spaced 300 ms apart between starts so the cascade is absorbed smoothly without serializing total wall time.
- **Saving the MQTT password concurrently from two browser sessions can no longer lose the new value.** The save path was reading the existing config twice — once before locking, once under the lock — and a parallel save slipping in between could be silently overwritten. The existing config is now read exactly once under the lock and shared by every consumer in the save flow.

## [2.68.0] - 2026-05-02

### Added
- **Music Assistant can now set the per-player sync delay (0–5000 ms)
  for bridged Bluetooth speakers directly from the player settings
  panel.**  Until now the bridge persisted a per-device static delay
  internally (configurable via the bridge Web UI), but never advertised
  the capability to MA — so the "Static playback delay (ms)" slider
  never appeared next to the bridged BT player.  The bridge now
  advertises `set_static_delay` via `client/state`, applies inbound
  changes from MA without restarting the audio stream, persists the
  new value to the device config so it survives a restart, and pushes
  Web-UI-driven changes back to MA so both UIs stay aligned.  On HA
  addon restarts, the MA-driven delay is preserved across the
  options-to-config rebuild so the value isn't silently reset on every
  Supervisor reload.  In the bridge Web UI, the per-device delay input
  tracks the last-applied baseline and refuses to overwrite a typed
  but unsaved edit when MA pushes a new value.  Use it to compensate
  when a Bluetooth speaker plays audibly later than Sonos / AirPlay
  players in the same MA sync group: increase the delay on the
  *other* (faster) players to match the slowest BT one.
  ([#237](https://github.com/trudenboy/sendspin-bt-bridge/issues/237))
- Project support channels documented in README — Liberapay, Ko-fi, NOWPayments, and direct crypto (Lightning, BTC, USDT). Boosty kept on Russian-language surfaces only.
- Documentation site now has a dedicated **Sponsor the project** page (English + Russian) with the full crypto address table, scannable QR codes (including Ko-fi profile QR), FAQ, and non-monetary contribution options.
- Web UI header now includes a discreet **Sponsor** link next to Report / Docs / GitHub, opening the documentation site's Sponsor page in a new tab.

### Changed
- **Each bridged Bluetooth speaker now shows its own model and
  manufacturer in Music Assistant's player card.**  Previously every
  bridged speaker (ENEBY20, JBL Charge, WH-1000XM4, …) appeared as the
  same `Sendspin BT Bridge vX` from the bridge host — there was no way
  to tell them apart in MA without checking the player ID.  The bridge
  now reads each speaker's BlueZ alias and Modalias at subprocess
  spawn and surfaces them as the per-player `model` / `manufacturer`
  in MA, with a curated vendor map covering common consumer brands
  (Sony, Bose, JBL/Harman, IKEA/Sonos, Apple, Samsung, Yandex,
  Beats, Skullcandy, Garmin, Logitech, …).  Unknown vendor IDs fall
  back to the bridge host name (the prior behaviour, no regression).
  The `software_version` field now consistently carries the bridge
  release plus the underlying `aiosendspin` library version, so
  operators can correlate behaviour across players from a single
  glance at the MA UI.

## [2.67.2] - 2026-05-01

### Fixed
- **HA Configuration tab — connection-status banner now repaints
  immediately on mode switch.**  Clicking a different transport radio
  (Off / MQTT / Direct REST) only updated the form layout; the
  green/yellow status banner kept showing the previous mode's text
  ("Connected via REST to <host_id>" or similar) for up to 10 s
  until the next periodic poll, which several operators read as
  "save didn't take" or "mode never changed".  The radio-change
  handler now (a) synthesises a "Configured for <mode> but not
  connected yet" / "Off — pick a transport below to connect."
  message in-place via ``_setHaStatus`` and (b) kicks an immediate
  ``_refreshHaIntegrationStatus`` so the banner converges to live
  publisher / mDNS state without the lag.  The bare Save (no
  restart) submit handler does the same refresh post-save.

## [2.67.1] - 2026-05-01

### Added
- **HACS custom_component now ships its own brand icon.**  Home
  Assistant 2026.3+ supports local brand images for custom
  integrations via a `brand/` directory inside the integration —
  bypassing the `home-assistant/brands` repo, which no longer
  accepts PRs for custom integrations.  The icon (256×256 + 512×512)
  ships in `custom_components/sendspin_bridge/brand/` and appears
  automatically in the HA UI after a HACS update.  Older HA
  versions render no icon (no functional change).
- **HACS custom_component manifest now bumps automatically on each
  release.**  The release workflow's version-sync step writes
  `VERSION` into `custom_components/sendspin_bridge/manifest.json`
  alongside the existing `sendspin_bridge.config` update.  HACS reads
  the manifest version to decide whether to offer an update — without
  this sync the integration sat at v2.66.13 even after the bridge had
  shipped 2.67.0, so HACS users wouldn't see the update prompt.

### Changed
- **HA Configuration tab — REST status card no longer shows MQTT
  fields.**  In REST mode the Broker URL and Last connect rows are
  hidden — those belong to the MQTT publisher's lifecycle and have no
  meaning when the bridge is the HTTP server (HA pulls from us, not
  the other way round).
- **HA Configuration tab — Access tokens (HACS only) card hidden in
  Off / MQTT modes.**  Tokens are only consumed by the HACS REST path,
  so showing the card outside REST was misleading.  Tokens persist
  across mode flips; revoke them inside REST mode.
- **HA Configuration tab — friendlier hint right after HACS pairing.**
  When a token was issued in the last 15 min but hasn't been used
  yet, the inline transport hint now reads "Pairing detected.  Finish
  setup in Home Assistant → Settings → Devices & Services if the
  bridge hasn't been added there yet." instead of the alarming
  "paired before but isn't currently active" — the latter still fires
  for tokens older than 15 min that have gone quiet.
- **Onboarding banner now leads with the host-side fix when the
  Bluetooth daemon is down.**  The bridge already knew bluetoothd was
  inactive (Service Status section of diagnostics), but the operator-
  facing onboarding step still suggested generic "Refresh adapters" /
  "verify passthrough" actions, sending people on a UI wild-goose
  chase for a problem they could only fix on the host.  Preflight now
  probes `systemctl is-active bluetooth` when no controller surfaces;
  when the daemon comes back as `inactive` / `failed`, the onboarding
  step renames to "Bluetooth daemon (bluetoothd) is not running on
  the host" and the leading action is the actual fix:
  `sudo systemctl start bluetooth` (plus `enable` for persistence).
- **Class of Device override warning text rewritten to clarify the
  failure isn't blocking adapter detection.**  The original "CoD: hci0
  Write_Class_Of_Device timed out or failed" looked like a hard
  blocker — operators on issue #254 misread it as the cause of their
  adapter-not-detected problem and went down a CoD-tweaking
  rabbit-hole.  Reworded to "no Command Complete event from
  controller (controller may be unpowered or bluetoothd inactive —
  fix adapter access first; CoD override is independent)" so the
  symptom-vs-cause direction is obvious.  The CoD picker tooltip in
  the bridge UI gained a matching note: "Won't help if the adapter
  itself isn't detected — fix Bluetooth daemon / passthrough first".

### Fixed
- **Live demo deployment on Render broken since the v2.62 package
  move.**  The Render service's start command still pointed at the
  long-removed legacy entry-point script at the repo root, and the
  build command pulled only a hand-picked subset of deps that was
  missing several pure-Python packages the bridge expects.  The
  Render Blueprint manifest now sits at the repo root (where
  Render's discovery actually looks), installs from a curated demo
  requirements list — the runtime dependency set minus the Linux-BT
  / D-Bus packages that need apt-installable system headers Render's
  Native Python runtime can't provide — and starts the bridge with
  the demo simulator on the import path so the dashboard, scan list,
  and now-playing fixtures render again.
- **Album artwork now renders when the daemon already has its own
  track metadata.**  The artwork-fallback path was gated on
  ``!daemonHasTrack`` (a guard meant for ynison-style sourceplugin
  providers where MA's queue might disagree with what the daemon is
  actually playing) — but the daemon never ships its own
  ``artwork_url``, so the gate just left an empty placeholder
  whenever the daemon had a track name.  Demo mode hit this every
  card.  Artwork now falls back to MA's image whenever the device is
  MA-active, regardless of daemon-track presence; text fields keep
  the original "daemon takes priority" semantics.
- **HA → Direct REST: auto-detected host no longer leaks `127.0.1.1`.**
  On Debian / Ubuntu the system hostname maps to a `127.0.1.1` loopback
  alias in `/etc/hosts`, so `gethostbyname(hostname)` returned that
  unreachable address as the auto-detected advertise host.  Resolution
  now filters loopback results and falls back to the standard
  open-UDP-socket-and-read-`getsockname` trick to discover the LAN IP
  the kernel would actually use to reach the network.

## [2.67.0] - 2026-05-01

### Added
- **HA → Direct REST: auto-fill of advertised address.** The REST
  card now mirrors the MQTT card's address-handling flow: a Use
  auto-detect toggle disables the Bridge host / Bridge port inputs
  and surfaces the resolved values as a read-only preview; a
  "Suggest from hostname" button calls a new `GET /api/ha/rest/probe`
  endpoint and pre-fills the override fields with what the bridge
  would advertise right now.  Use the override fields when the bridge
  sits behind a reverse proxy or NAT and the auto-detected hostname
  isn't routable from Home Assistant.  Allow Supervisor pairing
  toggle is now hidden outside HA add-on mode — the Supervisor proxy
  isn't reachable in standalone Docker / LXC so the toggle had no
  effect there.
- **HA → MQTT broker "Test connection" button.** A pre-flight check
  inside the HA Configuration tab calls a new `GET /api/ha/mqtt/test`
  endpoint, which does a TCP probe + full `aiomqtt` CONNACK round-trip
  against the values currently in the form (not the saved config) with
  a hard 15 s timeout.  Surfaces unreachable-broker / auth-failure /
  TLS-mismatch errors inline so operators can iterate without saving
  partial configs and watching the publisher fail in the status panel.
- **HA → MQTT publisher status detail in the connection card.** The
  status banner now renders broker URL, connected-since timestamp, and
  last error when present, sourced from the existing
  `/api/ha/mqtt/status` payload.
- **HA → Direct REST advertised host/port overrides.** The REST card
  now exposes optional Bridge host / Bridge port fields, written into
  the mDNS SRV record at advertise time.  Empty values keep the
  existing auto-detect behaviour.  Use these when the bridge sits
  behind a reverse proxy or NAT and the auto-detected hostname is not
  reachable from Home Assistant.
- **HA → Direct REST: HACS custom_component install indicator.** A new
  `GET /api/ha/custom_component/status` endpoint and an inline hint
  next to the Direct REST radio surface whether the HACS integration
  has paired with the bridge and whether it's currently active —
  mirrors the Mosquitto add-on indicator for the MQTT path.  Detection
  is heuristic: presence of an issued bearer token implies the
  integration paired at least once; recent ``last_used`` implies it's
  currently connected.
- **Class of Device dropdown — four documented presets.** The
  per-adapter CoD override widget now ships preset entries covering
  the speaker families that filter incoming connections by the
  initiator's class: Computer/Laptop (`0x00010c` — Samsung Q-series),
  Computer/generic (`0x000100` — broad fallback), A/V Loudspeaker
  (`0x000414` — LG-style filters), and A/V Headset (`0x240404` —
  Anker Soundcore family). Each value corresponds to a documented
  case where that exact CoD unblocked pairing. The custom-hex field
  is still available for values outside the list.
- **Troubleshooting reference — Class of Device override preset
  table.** New section in the troubleshooting docs listing which
  speakers each preset is reported to fix, plus a secondary table of
  spec-valid but undocumented values for the custom-hex path. Each
  row links to the upstream bug tracker, ArchWiki entry, or forum
  thread that surfaced the value, so support tickets can reference
  the lineage of every override directly.

### Changed
- **HA Configuration tab — UX overhaul.** Mode picker replaced with a
  three-option segmented control (Off / MQTT / Direct REST) so all
  transports are visible without opening a dropdown.  MQTT form
  regrouped into Broker address (host + port + TLS), Authentication
  (user + password + Test button), and Advanced (discovery prefix
  collapsed under a `<details>` disclosure).  TLS toggle moved next to
  the host with an automatic 8883 port nudge.  The `auto` host
  plain-text trick replaced by an explicit "Use auto-detect" toggle.
  Mosquitto add-on running indicator collapsed into an inline hint next
  to the MQTT option (HAOS).  Naming card moved to the bottom of the
  tab.  Access tokens card hidden unless mode = Direct REST (HACS) or
  tokens already exist — they have no role in the MQTT setup flow.
  Password field no longer pre-fills with `***REDACTED***` — empty +
  placeholder hint instead, with the wire-protocol marker still
  preserved on save when the field is left untouched.  Card titles
  renamed for plain English (Direct REST connection / Access tokens).
  ARIA `role="switch"` + `aria-checked` and explicit `<label for>`
  associations added to controls in this tab; broader sweep tracks
  separately.  No config schema changes — form save round-trip and
  password preserve semantics unchanged.

### Fixed
- **HA MQTT publisher now hard-bounds the initial connect (15 s).** The
  v2.66.18 fix added `timeout=10` to `aiomqtt.Client(...)`, but in
  `aiomqtt` 2.5.x that parameter only bounds CONNACK and per-operation
  acks — the underlying `paho.connect()` runs via `run_in_executor`
  without a wait_for, so a broker that silently drops SYN packets
  (e.g. HAOS Mosquitto add-on listening only on the Docker bridge,
  or a host firewall blocking the bridge container's IP) could leave
  the publisher stuck in `state="connecting"` indefinitely with no
  error log and the UI permanently showing "Configured but not
  connected yet". The connect phase is now wrapped in
  `asyncio.timeout(15)`; failures surface as a regular exception,
  the reconnect loop logs them and backs off, and an explicit
  `HA MQTT: connected to host:port` line marks successful connects.
  Reported in [#249](https://github.com/trudenboy/sendspin-bt-bridge/issues/249).
- **HA MQTT publisher now reconnects deterministically on mid-session
  drops.** When the broker dropped a connected session (network
  flake, NAT timeout, WiFi-BT coexistence on Pi Zero W-class boards),
  the command-loop task died with `Disconnected during message
  iteration` but the publisher kept blocking on the stop event,
  relying on aiomqtt's internal disconnect detection to bubble up via
  side effects.  In practice that meant unpredictable multi-minute
  gaps before reconnect, and could silently leave both worker tasks
  dead while the UI still showed "connected".  The publisher now
  awaits the first of `stop_event` / command-loop / publish-loop to
  finish (`asyncio.wait(..., FIRST_COMPLETED)`), and any worker-task
  exception is raised so the outer reconnect loop can log it and
  back off normally.  Surfaced from #249 forum diagnostics.
- **Demo mode crashed every per-device task at startup.** The
  simulated Bluetooth layer was missing the live-RSSI refresh hook
  the real layer now ships, so each device's run loop died with an
  `AttributeError` immediately after coming up. The simulated layer
  now mirrors the full surface as a no-op coroutine.
- **Demo mode now installs cleanly under `python -m sendspin_bridge`.**
  The previous install path required the legacy single-file entry
  point to be the Python `__main__`; the new path resolves runtime
  classes directly so demo works regardless of how the bridge is
  started.
- **Demo dashboard — RSSI badges on every connected fixture device.**
  Cards now exercise the full delta-mode colour scale (4 bars green
  through 1 bar error). Disconnected and released fixtures correctly
  render no badge.
- **Demo BT scan — twelve discoverable devices returned** (each with
  an absolute dBm value covering the full signal-strength scale), so
  scan-result chips render the same way they would on real hardware.

## [2.66.20] - 2026-05-01

### Fixed
- Scan results list now scrolls correctly when many Bluetooth devices are
  found (third and final fix, follow-up to v2.66.17 and v2.66.19).
  Previous attempts targeted `.bt-scan-results-box`, but a later CSS rule
  (`overflow: visible !important`) intentionally resets overflow on that
  element so the split-menu dropdown can escape clipping — that rule won
  the cascade and `overflow-y: auto` never engaged.  Fixed by applying
  `overflow-y: auto; max-height: min(380px, 44vh)` to the inner
  `#scan-results-list` element directly, which is not subject to the
  `overflow: visible` override.  The split-menu dropdown is repositioned
  via `position: fixed` in JavaScript so it can still escape the scroll
  container without requiring `overflow: visible` on any ancestor.

## [2.66.19] - 2026-05-01

### Fixed
- Scan results list now scrolls correctly when many devices are found
  (follow-up to v2.66.17).  The v2.66.17 fix added `min-height: 0` to
  the modal body, but the body is a flex column (`.ui-stack`) whose
  children use the default `flex-shrink: 1` — so the results box shrank
  to fit rather than overflowing.  The scrollbar never engaged.  Fixed
  by capping `.bt-scan-results-box` directly at `min(420px, 45vh)` with
  `overflow-y: auto`, making the list the scroll target instead of the
  body.

## [2.66.18] - 2026-04-30

### Fixed
- HA MQTT publisher now logs `connecting to host:port` at startup and
  applies a 10-second connection timeout (`aiomqtt` default is `None` —
  no timeout — which caused the initial connection attempt to hang
  silently for up to 2 minutes when the broker was unreachable, with no
  log output and the UI permanently showing "not connected yet").

## [2.66.17] - 2026-04-30

### Fixed
- Scan results list now scrolls when more devices are discovered than fit
  in the visible modal area.  The modal body was missing `min-height: 0`
  on its flex container, which prevented the browser from engaging
  `overflow-y: auto` — content was clipped by the parent's
  `overflow: hidden` with no scrollbar.

## [2.66.16] - 2026-04-30

### Fixed
- Docker HEALTHCHECK now probes the actual bound port instead of always
  falling back to `:8080`.  In HA addon mode the web server binds on the
  dynamically assigned Supervisor ingress port (e.g. 65217); the old
  `${WEB_PORT:-8080}` fallback never matched, so every health-check curl
  request failed.  After 60 s start-period + 3 × 30 s retries Docker
  marked the container `(unhealthy)`, and users with the Watchdog toggle
  enabled experienced a restart loop every ~2 minutes.  The fix writes
  the resolved port to `/tmp/sendspin-web-port` at startup; the
  HEALTHCHECK reads it with a safe `:8080` fallback for non-addon
  deployments where the file may not exist yet.

## [2.66.15] - 2026-04-30

### Fixed
- The HA-coordinator event stream (`/api/status/events`) no longer
  spams `AssertionError: Connection is a "hop-by-hop" header` in
  the bridge log on every reconnect.  The route was setting an
  explicit `Connection: keep-alive` response header, which WSGI
  applications are forbidden from setting (PEP 3333 / RFC 2616
  §13.5.1).  Waitress correctly enforced the rule and tore the
  stream down — coordinators were reconnecting roughly once a
  minute.  Header removed; canonical `/api/status/stream` was
  already correct.
- HACS pair form's CTA link on HAOS deployments where HA's zeroconf
  hands back the bridge's mDNS hostname (e.g.
  `sendspin-bridge-XXX.local`) instead of the resolved
  `172.30.32.x` IP now correctly resolves to the absolute HA URL
  (`https://ha.example.com/api/hassio_ingress/.../`).  Earlier,
  the v2.66.14 CIDR check skipped the Supervisor lookup whenever
  `host` failed to parse as an IP, so the form rendered the bare
  `.local` URL — which most browsers can't open.

## [2.66.14] - 2026-04-30

### Added
- HA panel highlights fields that the bridge needs filled in for the
  selected integration mode.  When *Mode = MQTT*, the **Broker host**
  label gets a red asterisk and the field is flagged as required;
  attempting to save with it empty surfaces a clear toast ("MQTT
  broker host is required.  Use 'auto' or enter a hostname / IP, or
  switch the integration mode to Off") and scrolls focus to the
  field.  Inline error styling matches the rest of the form, and
  starts typing clears it immediately.  Saving MQTT mode with empty
  username **and** password also pops a soft confirm
  ("Most brokers require credentials.  Save anyway?") so the
  anonymous-broker edge case still works without nagging operators
  who already filled the fields.
- HA Custom Component: the **MQTT broker host** field now accepts
  full broker URIs.  Pasting `mqtt://host:1883`,
  `mqtts://broker.example.com:8883`, `ssl://`, `tls://`, `ws://`,
  `wss://`, `http://`, or `https://` works the same as a bare
  hostname — the scheme is stripped, the URL port populates the
  Port field, and TLS schemes (`mqtts`, `ssl`, `tls`, `https`,
  `wss`) flip the TLS toggle automatically.  The broker host
  blur handler flashes a transient hint summarising what changed
  ("Cleaned up scheme · TLS enabled · port 8883").  Bare
  hostnames, IPs, and `auto` pass through unchanged.

### Fixed
- HACS custom_component **auto-pair on HAOS** no longer falls back
  to the manual-token form.  The bridge's pair endpoint
  (`/api/auth/ha-pair`) previously trusted only a handful of
  explicit IPs, but Supervisor presents addon-side requests with
  source IPs anywhere in the hassio Docker `/23` network.  The
  trust list now covers the whole network, so configuring the
  custom_component on HAOS works with zero input — no need to
  open the bridge UI and copy a token.
- HACS config-flow **CTA link** is now a recognisable URL.  On
  HAOS the link is prefixed with the operator's HA Frontend URL
  (`https://ha.example.com/api/hassio_ingress/.../`), matching
  the URL they already see in their browser address bar.  On
  standalone bridges with mDNS, the link prefers the friendly
  hostname (`<bridge_id>.local`) over the discovered IP.
  Previously the link rendered as a raw ingress path or a
  Supervisor-internal IP, both unrecognisable.

## [2.66.13] - 2026-04-30

### Added
- Standalone-bridge **MQTT broker auto-suggest** from the configured
  Music Assistant URL.  When the bridge runs outside HAOS (no
  Supervisor), the *Auto-detect MQTT add-on* button now derives the
  broker host from the MA URL (the common case where MA is an HA
  add-on and Mosquitto sits on the same host) instead of returning
  the misleading "Install and start the official Mosquitto add-on"
  hint.  The runtime resolver does the same: `broker = "auto"` on a
  standalone deployment falls back to the MA host before disabling
  the publisher.  The operator only has to type the Mosquitto
  username / password — host / port are pre-filled.

### Changed
- The HA panel's *MQTT broker* card adapts copy to the deployment
  mode: HAOS keeps the "click Auto-detect to fill from the
  Mosquitto add-on" hint, standalone shows "set Broker host to
  your HA host's IP / hostname (`auto` requires HA add-on mode)"
  and a `homeassistant.local` placeholder.  The Auto-detect
  button label becomes *Suggest broker host* on standalone.

## [2.66.12] - 2026-04-30

### Fixed
- The CSRF-token inline `<script>` block in `index.html` had a JS
  comment that referenced `</script>` literally inside backticks.
  HTML parsers close `<script>` on that sequence regardless of JS
  comment context, so v2.66.11 leaked the orphaned tail of the
  block — including the rendered CSRF token — into the page as
  visible text.  Comment rephrased to avoid the literal sequence,
  with a regression test that walks every inline `<script>` block
  and rejects nested `</script` substrings.
- `app.js` was shipped uncompressed despite the v2.66.11 gzip
  middleware — Flask's `send_file` infers `text/javascript` for
  `.js` (RFC 9239 / modern IANA preferred), but the middleware's
  gzippable-prefix list only had `application/javascript`.  Both
  forms are now covered, restoring the ~70 % cold-load reduction
  for the largest single asset.

## [2.66.11] - 2026-04-30

### Added
- gzip compression for text responses (HTML, JS, CSS, JSON, SVG).
  Cold load through HA Ingress / Nabu Casa drops from ~960 KB
  uncompressed (`app.js` 620 KB + `style.css` 330 KB + small JSON)
  to ~200 KB on the wire — multi-second improvement on the path
  that previously felt like "the addon never started".  Skips SSE
  streams (the v2.63.0-rc.4 ingress no-transform handshake stays
  intact) and bodies under 1 KB.
- Focused HACS landing page (`info.md`) replaces the verbose
  repository README that HACS used to render as the integration
  description.
- HACS config-flow dialog now embeds a clickable link to the
  bridge's *Settings → Home Assistant → Bearer tokens for HA
  custom_component* card on the discovery, manual, and reauth
  steps.
- HACS **manual** add-integration flow now auto-pairs on HAOS
  when the operator leaves the token field blank — the same
  Supervisor-mediated mint that the zeroconf path already used.
  No more "I have to copy a token across two tabs" round-trip.

### Fixed
- HACS auto-pair on HAOS no longer gets rejected with 403.  The
  ``/api/auth/ha-pair`` endpoint trusted only the Supervisor
  container (`172.30.32.2`), but the call originates from
  **HA Core** (`172.30.32.1` on the same `hassio` network).
  Operators on HAOS were therefore always pushed through the
  manual token form even though the bridge was already
  configured.  HA Core's IP is now in the default trusted-proxy
  set.
- "Invalid CSRF token" when clicking **Generate token** under
  *Settings → Home Assistant → Bearer tokens for HA
  custom_component* in HA add-on mode.  The frontend reads
  `window._csrfToken` but the template never set it, so JSON
  POSTs sent an empty CSRF and the server rejected them.  The
  template now exposes the per-session token via that global
  (Docker / standalone deployments were unaffected because the
  global auth gate is off there).
- The **Bearer tokens for HA custom_component** card is now
  always visible on the *Settings → Home Assistant* tab.
  Previously it disappeared as soon as the bridge auto-paired
  via MQTT on HAOS, forcing operators to click **Reconfigure**
  to find the *Generate token* button.  Tokens are an
  HACS-side concern independent of the bridge's own MA
  integration mode, so collapsing them with the connection
  card was wrong.

## [2.66.10] - 2026-04-30

### Added
- "Previous run ended ungracefully" card at the top of the
  Diagnostics tab — surfaces the breadcrumb-derived `exit_kind`,
  last reached startup phase, last log message, and exit
  code/signal from the prior run.  Hidden when the previous run
  was graceful or there is no history yet.  Backed by a new
  `last_run` field in `/api/diagnostics`.

### Fixed
- s6 finish now normalises s6-supervise's `256` sentinel exit code
  ("killed by signal — see `$2`") into the conventional
  `128 + signal` value used by every shell, so the breadcrumb's
  `exit_code` matches what users see in `docker ps` /  `$?` /
  journald (e.g. `137` for SIGKILL, `143` for SIGTERM).
  Cosmetic — `exit_signal` was already authoritative.

## [2.66.9] - 2026-04-30

### Added
- Boot/exit breadcrumb files persisted under
  `<CONFIG_DIR>/breadcrumbs/`, surfaced as a new
  **LAST RUN SUMMARY** section in the diagnostics bundle (and the
  in-UI **Report** button output).  The bridge writes
  `boot.json` incrementally during startup; the s6 finish script
  writes `exit.json` with the actual exit code and signal.  On the
  next boot the two are paired into a derived `exit_kind` —
  `graceful`, `sigkill`, `crash_unhandled_exception`,
  `terminated_during_startup`, `unknown_no_finish`,
  `shutdown_interrupted`, `unknown_corrupt`, or `unknown_schema` —
  and a single WARNING line lands in the ring buffer when the
  previous run wasn't graceful.  Pure stdlib, atomic writes;
  read-only filesystems degrade silently.  Pays off the first time
  a user reports "the addon keeps restarting": the diagnostics they
  attach already describes how the prior run died.

## [2.66.8] - 2026-04-30

### Changed
- **Upgrade sendspin 7.0.0 → 7.1.0** — fixes audio underflow at the
  start of a stream by buffering before playback (upstream PR #238),
  and scopes ALSA `get_state()` to Playback channels on mixed
  Capture/Playback controls (upstream PR #237). The remaining 7.1.0
  changes (`--interface` CLI flag, multi-worker serve mode for
  Sendspin Party) don't apply to the bridge — it consumes the
  Python API as a receiver, not the CLI or the server side.

### Fixed
- armv7 Docker build no longer fails on Debian 13 trixie. The
  `libpng16-16` package was renamed to `libpng16-16t64` as part of
  the 64-bit `time_t` ABI transition (same migration that already
  affected `libglib2.0-0t64` and `libcurl4t64`); the v2.66.7 release
  job aborted at apt-get with `Package 'libpng16-16' has no
  installation candidate`. amd64 / arm64 are unaffected — they don't
  enter the armv7 branch in the Dockerfile.

## [2.66.7] - 2026-04-30

### Changed
- HACS custom_component now declares MA's own device identifier
  (`("music_assistant", "up<uuid>")`) alongside its native one, so
  Home Assistant's device_registry merges Sendspin diagnostics into
  the same device card MA already owns for each speaker. Previously
  the bridge relied on a Bluetooth-MAC connection match, but MA's
  Sendspin provider doesn't populate `connections` on its device, so
  the merge silently failed and operators saw two cards per speaker.
  Verified against a HAOS production deployment (issue #210
  follow-up). The MQTT path still produces a separate card —
  Home Assistant's MQTT discovery hardcodes the identifier domain to
  `mqtt`, so this fix only lands on the REST / custom_component path.

### Fixed
- armv7 runtime image now ships `libopenblas0`, `libjpeg62-turbo`,
  `libpng16-16`, `libtiff6`, `libwebp7`, `libfreetype6`. piwheels'
  cp313 wheels for `numpy` / `pillow` are dynamically linked against
  the distro libraries (unlike PyPI's manylinux wheels which bundle
  their own under `numpy.libs/`), so the v2.66.6 image crashed at
  `import numpy` with `libopenblas.so.0: cannot open shared object
  file`. amd64 / arm64 are unaffected.

## [2.66.6] - 2026-04-30

### Fixed
- Restore the supplementary armv7 (RPi 1 / Zero W) Docker image
  (fourth attempt). uv defaults to "first index that lists a package
  wins", so once piwheels returned an empty page for `dbus-fast` the
  resolver stopped looking and never consulted PyPI for the sdist.
  Adding `--index-strategy unsafe-best-match` to the armv7 install
  step lets uv consider PyPI alongside piwheels for every package —
  matching pip's default behaviour. Both indexes are trusted upstream
  registries so the "unsafe" in the strategy name is a misnomer here.

## [2.66.5] - 2026-04-30

### Changed
- Unify the experimental Class of Device override widget styling with
  every other experimental row — same pale-red shadow, badge, and
  border-radius, replacing the bespoke dashed border + inline ⚠ icon
  it carried before.

### Fixed
- Restore the supplementary armv7 (RPi 1 / Zero W) Docker image (third
  attempt). v2.66.4 still failed under `--only-binary :all:` because
  four packages publish no `linux_armv7l` wheel anywhere — `dbus-fast`
  (Cython, x86_64/aarch64 wheels only), and `dbus-python`,
  `mpris-api`, `pyric` (sdist-only on PyPI, never built by piwheels).
  The armv7 install step now whitelists those four via `--no-binary`
  so they build from sdist while the protective `--only-binary :all:`
  still guards against silent multi-minute source compiles of
  `numpy`, `aiohttp`, `cryptography`, and `pillow`. Adds ~3 minutes
  to the armv7 release build (Cython compile of `dbus-fast`).

## [2.66.4] - 2026-04-30

### Fixed
- Restore the supplementary armv7 (RPi 1 / Zero W) Docker image. The
  v2.66.3 release shipped on `python:3.13-slim` to match piwheels'
  cp313 wheel coverage, but `yarl` was the one transitive whose cp313
  armv7 wheel piwheels hadn't built for the latest published version
  (1.23.0). Capped at `yarl<1.23` so the lockfile resolves to 1.22.0,
  the latest piwheels-built cp313 wheel. Lift the cap when piwheels
  catches up.

## [2.66.3] - 2026-04-30

### Changed
- Container base image bumped from `python:3.12-slim` to `python:3.13-slim`
  (HA add-on, Docker Hub / GHCR, LXC pip path unaffected). piwheels skips
  even Python versions, so `python:3.12-slim` could not satisfy the armv7
  release build under `--only-binary :all:` for native packages like
  `aiohttp`, `pillow`, `cryptography`, `numpy`. Switching to 3.13 picks
  up piwheels' cp313 wheel coverage and unblocks future armv7 releases.
  Source code still targets `requires-python = ">=3.12"`, so LXC operators
  on Ubuntu 24.04's system Python 3.12 are unaffected.

### Fixed
- Persist the per-adapter Class of Device override on the HA add-on path.
  Operators who set the Samsung Q-series workaround (CoD `0x00010c`)
  via the bridge UI lost the value on every restart: the entrypoint
  rebuilt `BLUETOOTH_ADAPTERS` from `options.json` + `bluetoothctl list`
  and dropped the operator-saved `device_class`, so the HCI
  `Write_Class_Of_Device` was never sent and the soundbar kept
  refusing connections with `0x0d (Connection Rejected)`. The HA add-on
  options schema now carries `device_class` per adapter, and the
  translation step preserves a previously-saved value when the
  add-on options don't specify one.

## [2.66.2] - 2026-04-30

### Fixed
- Restored the supplementary armv7 (RPi 1 / Zero W) Docker image. The
  v2.66.0 / v2.66.1 release builds failed at the dependency-install
  step because the regenerated `requirements.txt` pinned `av==17.0.1`,
  for which neither piwheels nor PyPI ships an armv7 wheel. PyAV is
  now capped below 17 via a uv constraint so the lockfile resolves to
  `av==16.1.0` (the latest piwheels armv7 abi3 wheel) on every arch.
  Lifting the cap requires a piwheels build of a newer av release.

## [2.66.1] - 2026-04-29

### Fixed
- Restored the supplementary armv7 (RPi 1 / Zero W) Docker image. The
  v2.66.0 build failed for armv7 because the upstream uv image
  (`ghcr.io/astral-sh/uv`) ships no `linux/arm/v7` manifest, so the
  Dockerfile's `COPY --from` errored with "no match for platform in
  manifest". The Dockerfile now picks up uv from a `pip install`-based
  source stage on armv7, while amd64/arm64 keep using the upstream
  image directly. No runtime behaviour change; only the v2.66.0
  armv7 image was missing from GHCR for users on RPi 1 / Zero W.

## [2.66.0] - 2026-04-29

### Changed
- **⚠️ Breaking — repository moved to PyPA src-layout.** The Python
  source tree moved from the flat repo-root layout into
  `src/sendspin_bridge/`. Runtime behaviour is unchanged; only the
  install / upgrade path is affected. **Docker** and **HA Add-on**
  users — no action, the image rebuild handles it. **LXC users** —
  the pre-2.66 `upgrade.sh` cannot apply this release; run the
  one-shot bootstrap helper once, then resume normal upgrades:
  `curl -fsSL https://raw.githubusercontent.com/trudenboy/sendspin-bt-bridge/main/deployment/lxc/migrate-to-src-layout.sh | sh`.
  The canonical entry point is now `python -m sendspin_bridge`.
- Build system declared via PEP 621 with version sourced from
  `VERSION`; `pip install .` and `pip install -e .` now work without
  side files.
- Dependency management migrated to [uv](https://docs.astral.sh/uv/).
  Local development uses `uv venv` + `uv sync --frozen --extra dev`;
  `uv.lock` is the canonical resolved-deps file. CI install drops from
  ~30-45 s to 3-8 s. Pre-commit + CI guardrails enforce that
  `requirements.txt` stays a regenerated artefact of `uv.lock`.
- pip-audit now runs via `uv run --with pip-audit pip-audit` so the
  CVE scan sees the actual installed project venv.
- Changelog discipline enforced. `scripts/lint_changelog.py` (rules
  R1–R10) runs as a pre-commit hook and a CI step in `_lint.yml`;
  forward-only style rules apply to `[Unreleased]`. A one-off
  rc-consolidation pass folded historical rc/beta entries into their
  stable releases (`CHANGELOG.md` shrinks ~31 %). Compare-links footer
  is regenerated automatically on every release. Full ruleset and
  rationale live in `CONTRIBUTING.md` § Changelog Discipline; an
  agent-facing summary lives in `CLAUDE.md`.
- **Per-adapter CoD override surface gated on "Show experimental
  features".** The dedicated `EXPERIMENTAL_BT_DEVICE_CLASS_OVERRIDE`
  toggle (briefly added in rc.7–rc.9) is gone. The adapter row's
  Class of Device dropdown now appears only when **Show experimental
  features** is on (top of Configuration), styled with a red dashed
  outline and ⚠ icon to flag it as experimental. The runtime always
  honours configured `device_class` values regardless of the UI
  toggle, so existing setups don't need to flip anything to keep
  working. Targets the Samsung Q-series quirk (bluez/bluez#1025); the
  adapter row also shows the live CoD read back after each apply.

### Removed
- `dev-requirements.txt` and `scripts/sync_requirements.py` — replaced
  by `uv sync --extra dev` and the `astral-sh/uv-pre-commit` hooks.

### Fixed
- **Samsung Q-series soundbar pairing (bluez/bluez#1025, issue #210).**
  v2.65.1-rc.1 added a per-adapter `device_class` override for this
  quirk, but the underlying applier sent the wrong kernel mgmt opcode
  (`0x002C` is `MGMT_OP_SET_SCAN_PARAMS`, not `MGMT_OP_SET_DEV_CLASS =
  0x000E`). Even with the correct opcode, the mgmt API path returned
  `Invalid Parameters (0x0d)` on every adapter tested (CSR8510 A10,
  RTL8761B). The applier now sends a raw HCI `Write_Class_Of_Device`
  command (OGF=0x03, OCF=0x0024) on a `BTPROTO_HCI/HCI_CHANNEL_RAW`
  socket — verified working on both adapters. The override is also
  re-applied immediately before each outbound pair attempt so an
  intervening `bluetoothd` power-cycle doesn't undo it before the
  soundbar's CoD filter inspects the initiator.
- **CoD startup applier skipped adapter when config stored `id` key.**
  Adapter config entries use `id` for the HCI label (`hci0` etc.) but
  the startup applier was only looking for a `hci` key, so it always
  fell back to sysfs MAC lookup. On Docker hosts where
  `/sys/class/bluetooth/hciN/address` is not mounted, that lookup
  returned nothing and the override was silently skipped. The applier
  now accepts both `hci` and `id` as the HCI label source.
- **CoD applier timed out on every Command Complete read.** The raw
  HCI socket on `HCI_CHANNEL_RAW` ships with a zero-mask kernel filter
  that drops every event before it reaches userspace, so the
  `Write_Class_Of_Device` / `Read_Class_Of_Device` Command Complete
  reply never arrived and we logged a misleading "timed out or failed"
  warning. The applier now installs an `HCI_FILTER` `setsockopt` that
  lets event packets through (matching what `hciconfig` does
  internally), so the override actually lands and the live CoD
  readback works.
- The per-adapter Class of Device dropdown now sits inline on the
  same row as the adapter id / MAC / custom name (right of the name
  input) instead of breaking onto its own line. The live CoD
  readback chip stays next to the dropdown for at-a-glance
  confirmation.
- **MAC→hci lookup falls back to `hciconfig -a` when sysfs is
  unmounted.** Docker images that don't pass `-v /sys:/sys:ro` had
  `/sys/class/bluetooth/hciN/address` missing, so the per-adapter CoD
  startup applier and the live CoD readback for the adapter row
  silently no-op'd. The fallback parses `hciconfig -a` (which talks
  to the kernel via the BlueZ control socket) so both paths now work
  in the typical Docker setup without extra mounts.
- **CoD `HCI_FILTER` setsockopt rejected with `EINVAL`.** The packed
  filter buffer was 14 bytes, but the kernel's `struct hci_filter`
  pads its trailing `__le16 opcode` to a 16-byte boundary; the
  `bt_copy_from_sockptr` size check rejected the short buffer and
  the failure surfaced as a misleading "Write_Class_Of_Device timed
  out or failed" warning. The pack format is now `=IIIH2x` (16
  bytes), which the kernel accepts.
- **`/api/logs` no longer reports "docker CLI not available" inside
  containers.** The fallback used to look up the in-memory ring log
  handler via `sys.modules['__main__']`, which only worked when the
  bridge was launched as a script. Under v2.66's PyPA src-layout the
  entry point is `python -m sendspin_bridge`, so that lookup always
  failed and the UI showed only the boilerplate placeholder. The
  endpoint now imports the ring buffer directly so live and
  bug-report log views show the bridge's own logs as expected.

## [2.65.1-rc.1] - 2026-04-29

### Added — Per-adapter Class of Device override (Samsung Q-series workaround)

Samsung HW-Q910B / Q990B / similar Q-series soundbars reject incoming BR/EDR connections whose initiator Class of Device they don't recognise — see [bluez/bluez#1025](https://github.com/bluez/bluez/issues/1025) and tracking [#210](https://github.com/trudenboy/sendspin-bt-bridge/issues/210). The on-the-wire signature is `HCI Connect Complete status=0x0d` → `MGMT No Resources (0x07)` → `org.bluez.Error.AuthenticationCanceled`, identical across different USB BT adapter chipsets.

This release adds an opt-in CoD override per adapter:

- **Configuration → Bluetooth → adapter row → Class of Device dropdown.** Choose **Computer/Laptop (0x00010c) — Samsung-compat** (the value documented in the BlueZ thread) or pick **Custom hex** for a different override. Default leaves the kernel/bluetoothd value untouched.
- The override is applied at bridge startup via the kernel mgmt API (`MGMT_OP_SET_DEV_CLASS`, opcode `0x002C`). Runtime-only, non-persistent across host reboots — the bridge reapplies it on every start.
- New helper `services/bt_class_of_device.py` shares the raw mgmt-socket transport with `services/bt_rssi_mgmt`. No new capability beyond the `CAP_NET_ADMIN` the bridge already holds.
- New config field `BLUETOOTH_ADAPTERS[].device_class` (six-hex-digit form, e.g. `"0x00010c"`). Empty default. Migration accepts existing configs without injecting the field.

### Added — Pair-failure fingerprint surfaced as operator guidance

When a pair attempt fails, the bridge now classifies the captured `bluetoothctl` output and `PairingAgent.telemetry`. A confident match against the Samsung Q-series fingerprint (AuthenticationCanceled + "No Resources" / `status 0x0d` + zero pairing-agent method calls) writes `pair_failure_kind="samsung_cod_filter"` to the device status and surfaces a targeted recovery card in the operator-guidance panel:

> Pair rejected by Class of Device filter — set `device_class` to `0x00010c` on this adapter in Settings → Bluetooth and re-pair.

The card takes precedence over the generic `repair_required` / `disconnected` cards because the operator action is different (set CoD, not re-pair).

### Docs

- New troubleshooting section: **Samsung Q-series soundbar refuses to pair** in `docs-site/src/content/docs/troubleshooting.md`.

### Code-review polish

- `bluetooth_manager.pair_device` now clears `pair_failure_kind` / `pair_failure_adapter_mac` / `pair_failure_at` at the start of every attempt, so a previous run's `samsung_cod_filter` fingerprint never outlives a successful re-pair or a different failure shape.
- `recovery_assistant` additionally gates the Samsung CoD card on the device being currently disconnected, so a stale fingerprint from before the operator applied the workaround can't keep the banner lit on a working speaker.
- Adapter-row "?" help affordance is a real `<button type="button">` with `aria-label`, reachable from keyboard and announced by screen readers.

## [2.65.0] - 2026-04-28
**Sendspin BT Bridge now talks to Home Assistant directly.**  No more
running everything through Music Assistant just to reach a dashboard
toggle or fire an automation on a Bluetooth speaker.

### What you get
- Every speaker shows up in HA on the same device card Music Assistant already made for it — signal strength, battery, audio codec, link status, sync health, last error.  Nothing duplicates what MA already exposes.
- Switches for the things you'd actually automate: enable, standby, power save, BT management.  Toggle them, read their state in conditions, like any other HA switch.
- Buttons for one-shot actions: reconnect, disconnect, claim audio (steal a multipoint speaker back from a phone).
- Per-device config writable from HA: idle mode, keep-alive method, static delay, power-save delay.
- Disabled or sleeping speakers stay reachable — the toggle to wake or re-enable a speaker is always live.

### Two ways to wire it up — pick one
- **MQTT.**  Install the official Mosquitto add-on, then open Settings → Home Assistant in the bridge web UI and pick **MQTT**. On HAOS the broker is auto-detected — one click and you're done.
- **HACS custom_component.**  Add this repo to HACS, install "Sendspin BT Bridge".  HA discovers the bridge automatically; on HAOS it auto-pairs, otherwise paste a token from the bridge UI.

### Added — Settings → Home Assistant tab
- Toggle the master ``HA_INTEGRATION.enabled`` flag and pick ``mode`` (``off`` / ``mqtt`` / ``rest`` / ``both``).
- Auto-detect the HAOS Mosquitto add-on (one click; populates broker host / port / username / TLS).
- Edit broker URL / port / username / password / discovery prefix / TLS for self-hosted brokers.
- Toggle mDNS advertisement and Supervisor pair acceptance for the REST + custom_component path.
- See live publisher state (idle / connected / error) and discovery payload count.
- Mint long-lived bearer tokens for the custom_component (label, reveal-once, copy button); list issued tokens and revoke any of them in place. The MQTT password masking pattern matches Music Assistant's: ``GET /api/config`` reports ``***REDACTED***`` whenever a password is set (and an empty string when none), and a POST that echoes back the redacted marker preserves the existing password instead of clearing it.  ``AUTH_TOKENS`` is dropped from the GET payload entirely; the UI fetches it from ``/api/auth/tokens`` so the bearer-token list never flows through the config form. Round-trip tests in ``tests/test_api_config_ha_integration.py`` cover the redaction, password preservation, explicit overwrite, and the per-config-key download sanitization.

### Changed — HA: fleet-based visibility + per-class entity availability
- ``config``: online whenever the device is in the fleet.  Used for the ``enabled`` switch, all command buttons (``reconnect``, ``wake``, ``standby``, ``power_save_toggle``, ``claim_audio``), and every config knob (``idle_mode``, ``static_delay_ms``, etc.).
- ``runtime``: online only when the BT link is up.  Used for live diagnostics whose values are meaningless when the speaker is unreachable (``rssi_dbm``, ``battery_level``, ``audio_format``, ``audio_streaming``, ``reanchoring``).
- ``cumulative``: shares the ``config`` availability gate so HA dashboards keep showing last-known values through standby. Used for counters and last-error fields (``reanchor_count``, ``last_error``, ``health_state``, ``bt_standby``, ``bt_power_save``). MQTT discovery payloads now route each entity to one of two per-device availability topics: ``sendspin/<pid>/availability/config`` and ``sendspin/<pid>/availability/runtime``.  The legacy ``sendspin/<pid>/availability`` topic is still published (and now tracks runtime) for backwards compat with rc.1–rc.3 HA caches. The HACS custom_component coordinator gains parallel ``device_runtime_available`` / ``device_config_available`` / ``device_lifecycle`` accessors; the entity base picks the right one via ``availability_class``. Side benefit: standby devices now show ``device_lifecycle="standby"`` and disabled devices show ``"disabled"`` in the projection JSON, so HA dashboards can highlight parked / dormant speakers without parsing multiple binary sensors.

### Changed — HA integration panel: dropdown-master + connected banner + Mosquitto guidance
- **Dropdown replaces toggle.** The "Enable HA integration" checkbox is gone; the existing transport dropdown (off / mqtt / rest) is now the single source of truth.  Picking a transport implicitly enables the integration, picking ``off`` disables it — no two-step flow where the master switch can disagree with the picked transport.  Saved configs with an inconsistent ``enabled=true, mode=off`` (or vice versa) load as ``off`` in the new dropdown so the user makes the choice explicit on first save.
- **Connection-status banner.** A new card at the top of the panel shows "Off / Connecting / Connected via MQTT to <broker> / Configured for REST but not connected yet / Error: …" with the same colour palette the MA panel uses.  Once the publisher is ``connected`` the transport-specific cards collapse; the operator sees only the banner with a "Reconfigure" button to expand the form again.
- **Mosquitto guidance banner.** When in HA addon mode, the panel detects the Mosquitto broker add-on state via the new ``GET /api/ha/mosquitto/status`` endpoint: * mode == ``mqtt`` and the add-on is missing or stopped → shows install/start instructions with a deep-link to the official Mosquitto add-on page (Supervisor add-on install needs ``manager`` role, which our add-on doesn't request, so the link rather than a one-click install is the safe path). * mode == ``off`` and the add-on is installed and started → offers a "Set up automatically" CTA that flips the dropdown to ``mqtt``, leaves the broker on ``auto`` (Supervisor auto-resolves credentials), saves, and hot-applies — one click from "off" to "connected" without typing anything. The auto-config CTA is gated on the form being clean (no other unsaved changes elsewhere on the page) so saving doesn't silently flush unrelated dirty state.

### Fixed — Copilot review on PR #218 (v2.65.0-rc.4)
- **Legacy availability topic stuck on stale value.** ``services/ha_mqtt_publisher.py`` only published the legacy ``sendspin/<pid>/availability`` topic on device removal — the full / delta paths skipped it.  HA caches from rc.1–rc.3 that still subscribe to the legacy topic kept the last retained value forever. ``_publish_full_state`` and ``_publish_delta`` now mirror the runtime channel into the legacy topic so older caches stay in sync.
- **Disabled-device entities showed hard-coded defaults.** ``services/ha_state_projector._project_disabled_device`` synthesised ``idle_mode=default``, ``static_delay_ms=0``, etc., regardless of what the operator had saved — so HA displayed misleading values for disabled devices and a write-back from HA could silently overwrite the saved settings.  ``bridge_orchestrator.initialize_devices`` now enriches each ``disabled_devices`` entry with the saved per-device config knobs (``idle_mode``, ``keep_alive_method``, ``static_delay_ms``, ``power_save_delay_minutes``, ``bt_management_enabled``, ``preferred_format``, ``room_id``, ``room_name``); the projector uses what's there and falls back to defaults only for legacy entries that pre-date the enrichment.
- **``GET /api/ha/mosquitto/status`` exception path hid the banner.** The 500 fallback hardcoded ``available=False``, which made the UI silently drop the install banner inside HA addon mode — exactly when the operator most needed actionable hints.  Now derives ``available`` from ``SUPERVISOR_TOKEN`` even on the error branch and reuses the ``MOSQUITTO_ADDON_SLUG`` / ``MOSQUITTO_ADDON_DEEP_LINK`` constants from ``services.ha_addon`` instead of duplicating them.
- **Runtime availability ignored daemon liveness.** ``availability_runtime`` only mirrored ``device.bluetooth_connected``, so a dead daemon subprocess with BlueZ still reporting the link up would leave RSSI / battery / audio_format reading the last cached value forever.  Now gated on ``device.connected AND device.bluetooth_connected`` — if either is false, runtime entities go ``unavailable``.
- **Legacy ``enabled=false, mode=mqtt`` auto-enabled on UI load.** ``static/app.js:_populateHaIntegrationForm`` populated the dropdown from ``block.mode`` regardless of ``block.enabled``, so a saved config where the operator had toggled the master off but left the transport at ``mqtt`` would silently re-enable on the first save through the new UI.  Now treats ``enabled=false`` as off in *both* directions: ``enabled=true, mode=off`` stays off, and ``enabled=false, mode=mqtt|rest`` is also forced off — the operator must explicitly pick a transport to opt back in.

### Changed — HA: standby + power-save switches replace button + binary-sensor pairs
- ``switch.<player>_standby`` — ON = device is in standby, OFF = active. Toggle wakes / parks the speaker; flipping is idempotent so an automation that re-asserts the target state never produces a 409. State mirrors the daemon's ``bt_standby`` flag, so it also flips to ON automatically when the bridge enters standby on its own (e.g. ``idle_mode=auto_disconnect``).
- ``switch.<player>_power_save`` — ON = PA sink suspended, OFF = active. Toggle drives ``command_power_save_toggle(enter=…)`` with the target value; same idempotent semantics. Net entity count drops by 3 per device: -2 binary sensors, -3 buttons, +2 switches. HA automations that used to read ``binary_sensor.<player>_bt_standby`` should switch to the ``switch.<player>_standby`` ``state``; same for power-save. Both switches use the ``cumulative`` availability gate so they remain controllable while the BT link is down — exactly when an operator is most likely to wake a speaker from a dashboard. The legacy buttons shipped in v2.65.0-rc.1 only two days ago, so the removal is a clean rc-cycle change without operator-facing deprecation noise.

## [2.64.3] - 2026-04-27

### Fixed — Group ID no longer overflows the device card

When a Music Assistant syncgroup has no friendly name, the
group badge fell back to rendering the raw group UUID (e.g.
`b6b07ca7-79bf-4d75-a949-81c7dcff691b`).  The full UUID was
wider than the player name and visibly obscured it on smaller
cards.  The badge now shows only a short `#suffix` taken from
the last hyphen segment of the UUID; the full id is still
available in the badge tooltip.

### Fixed — Release pipeline could not publish GitHub Releases

Release builds for v2.64.1 and v2.64.2 produced the Docker
images and synced the Home Assistant addon directories
correctly, but the final "Create GitHub Release" step crashed
with `Argument list too long` once the cumulative body grew
past the runner's `execve()` argv limit.  The workflow now
passes the release body to `actions/github-script` through an
environment variable instead of inlining it into the script
source, so the script payload stays small regardless of how
large the notes get.  v2.64.1 and v2.64.2 GitHub Releases
were backfilled manually after the fact.

## [2.64.2] - 2026-04-27

### Fixed — Now-playing progress bar resetting every ~15 s

The progress bar on a device card was visibly jumping backward
roughly every fifteen seconds during playback even though the
audio itself never stuttered.  Two parallel sources of progress
existed — Music Assistant's polled `elapsed_time` and the bridge
daemon's native `track_progress_ms` — and the UI preferred the
MA value.  MA's elapsed only refreshes on the monitor's 15 s
poll cycle, which is exactly the interval at which the bar
appeared to lurch.

The native sendspin path already delivers the same data with
one less hop.  Removed the MA progress branch from the UI so
the bar is driven only by the bridge daemon's metadata events.
Track / artist / album / artwork still come from MA when
sendspin hasn't filled them in.

## [2.64.1] - 2026-04-27

### Changed — RSSI badge thresholds tuned for connected speakers

The signal-strength chip on a device card now uses different
buckets depending on whether the value comes from an inquiry
scan (absolute dBm) or from a connected link (delta from the
controller's Golden Receive Power Range).  Previously the same
shared thresholds made a perfectly typical −23 Δ dB reading
render as full-red "bad" 1-bar even when the speaker was
streaming cleanly — misleading.

New thresholds for connected-link Δ dB:

- ≥ 0 — green, 4 bars (in golden range)
- ≥ −10 — green, 3 bars (strong)
- ≥ −20 — amber, 2 bars (fair)
- ≥ −25 — amber, 1 bar (poor — margin shrinking but link still works)
- < −25 — red, 1 bar (bad — likely audio issues)

Inquiry-scan thresholds (absolute dBm) are unchanged.

## [2.64.0] - 2026-04-27

### Added — Bulk actions for all selected devices

A new **Bulk actions ▾** dropdown in the device toolbar lets you act
on every selected speaker at once:

- **Reconnect all** — force a Bluetooth reconnect cycle.
- **Power save all** — suspend audio streaming while keeping the
  Bluetooth link alive (saves codec power on idle speakers).
- **Standby all** — fully disconnect Bluetooth so the speaker can
  power down its radio.
- **Release all** — hand BT management back to the OS.

### Added — Live signal strength (RSSI) badge enabled by default

Every connected speaker now shows a coloured signal-strength chip in
its device card, updated every 30 s.  Can be turned off under
*Connection recovery* in Settings.

### Changed — Scan modal asks before scanning

Opening *Scan nearby* no longer starts a scan automatically.  The
**Start Scan** button is highlighted so it's obvious what to press,
letting you adjust adapter and audio-only filter first.

### Changed — *Pair and Add* is now the default action for discovered devices

In scan results, the primary action is *Pair and Add* — the safe
default for most speakers.  A small ▾ button exposes *Add to fleet*
for devices you've already paired elsewhere.

### Changed — Show experimental features toggle has a visual warning

The master switch that reveals in-development settings now has an
amber border and a ⚠ icon so it reads as the cautionary control
it is.

### Fixed — Speaker buttons mis-route to the wrong device when multiple speakers share an adapter

When two or more Bluetooth speakers are on the same adapter, every
speaker's button presses now reach the correct player — including
Next/Previous, which the previous workaround missed entirely.

### Fixed — Physical volume knob on speaker didn't update the bridge slider

Turning the volume knob now immediately moves the corresponding slider
in the bridge UI.  Previously only the MA slider tracked it.

### Fixed — "Reconnect all" silently did nothing on a healthy fleet

The button now forces a reconnect cycle on selected speakers regardless
of their current connection state, matching the per-device button.

### Fixed — Transport commands routed to the wrong device after a bridge restart

Play/Pause/Next from the UI now use a stable per-device identifier
and can no longer land on the wrong speaker after a restart.

## [2.63.2-rc.1] - 2026-04-27

### Review follow-ups (Copilot on PR #206)

- ``services/recovery_assistant._build_config_writable_issue`` now
  accepts an optional ``preflight`` parameter and is called with the
  already-collected payload from
  ``routes/api_status._build_recovery_assistant_payload`` — avoids
  rerunning the bluetoothctl + audio probes a second time per
  ``/api/status`` request.
- ``services/preflight_status._build_config_writable_payload`` no
  longer silently returns ``ok`` when ``$CONFIG_DIR`` doesn't exist;
  attempts ``mkdir(parents=True, exist_ok=True)`` and classifies any
  resulting ``OSError`` via ``collection_error_payload`` so non-
  container deployments without a pre-created config dir surface
  the issue instead of hiding it.
- ``routes/_helpers.config_write_error_response`` now derives the
  reported path from ``exc.filename`` (most accurate) with a fallback
  to ``config.CONFIG_DIR`` (live, monkey-patchable) instead of
  ``os.environ["CONFIG_DIR"]`` — keeps the response consistent with
  the actual config location across HA addon mode and tests.
- ``entrypoint.sh`` chown-failure ERROR line updated to say "fail
  with 500 responses because config cannot be persisted" instead of
  the now-misleading "return generic 500" — the new structured 500
  is exactly what Layer 2 ships.
- ``routes/ma_auth._save_ma_token_and_rediscover`` gains an explicit
  ``None | tuple[Response, int]`` return annotation so the new
  contract is grep-able.

One new test in ``tests/test_preflight_config_writable.py``
(mkdir-failure classification) + autouse fixture in
``tests/test_recovery_assistant.py`` to neutralise the global
preflight collector so existing tests don't surface a false-positive
``config_dir_not_writable`` card on dev machines.

### Fixed — defense in depth: detect & surface non-writable ``$CONFIG_DIR``

Issue [#190](https://github.com/trudenboy/sendspin-bt-bridge/issues/190)
spent significant time at "MA OAuth returns Internal Server Error" with
no actionable diagnostic — root cause was the bind-mount target left
as ``root:root`` while the bridge process runs as UID 1000, so the
first config write (``_save_ma_token_and_rediscover`` →
``update_config``) raised ``PermissionError`` and Flask defaulted to
the generic 500 HTML page.

Three layers of defense so the next operator gets a single-glance
diagnosis:

1. **Startup banner** — entrypoint now probes ``$CONFIG_DIR`` with
   touch/unlink as the *runtime* UID (via ``setpriv`` / ``gosu``) and
   adds a ``Config write: ✓ writable`` / ``✗ NOT writable`` row to the
   banner.  On failure, also emits an ``ERROR:`` line in journald with
   the exact ``chown`` command operators can copy verbatim.
2. **Actionable 500** — every Flask handler that writes to the config
   directory now wraps the write in ``try/except OSError`` and returns
   a structured JSON 500 with a ``remediation`` block (chown for
   ``EACCES``, remount for ``EROFS``, generic for the rest) instead of
   Flask's default ``Internal Server Error`` HTML.  Wrapped sites:
   ``_save_ma_token_and_rediscover`` (5 OAuth callers), ``POST
   /api/config``, ``POST /api/config/upload``, ``POST /api/set-password``,
   ``POST /api/settings/log_level``.
3. **Diagnostics surface** — ``services/preflight_status`` adds a
   ``config_writable`` slice (status / writable / config_dir / uid /
   remediation).  ``services/recovery_assistant`` reads it and renders
   a ``config_dir_not_writable`` recovery card with the chown command
   in the summary so it appears in the UI Diagnostics panel without
   operators reading container logs.  ``services/operator_check_runner``
   adds a ``config_writable`` re-runnable check so the "Re-run check"
   button flips the card green as soon as the operator runs the chown.
   ``services/guidance_issue_registry`` registers the new issue at
   priority 15 (between ``runtime_access`` and ``bluetooth``).

Helper: ``routes/_helpers.config_write_error_response(exc, context=...)``
builds the structured response.  Distinguishes ``EACCES`` /
``EROFS`` / unknown ``OSError`` so each gets the correct hint;
non-OSError exceptions still raise so real bugs aren't masked.

``docker-compose.yml`` gains a comment block above the ``/config``
volume mount documenting the pre-start ``chown -R 1000:1000`` step.

Tests: 5 + 4 + 5 + 2 + 2 new in
``tests/test_config_write_error_response.py``,
``tests/test_ma_auth_config_write.py``,
``tests/test_preflight_config_writable.py``,
``tests/test_operator_check_runner.py``, and
``tests/test_recovery_assistant.py``.  Full suite 1719 passing.

## [2.63.1] - 2026-04-26

### Fixed — LXC deployments on v2.50.x–v2.62.x can upgrade again

The v2.50.x–v2.62.x ``lxc/upgrade.sh`` copies a fixed list of
top-level directories from the downloaded GitHub release tarball,
including ``demo/``, with no ``[[ -d ]]`` existence guard:

```bash
for dir in services routes demo templates static lxc scripts; do
    rm -rf "${dest_root}/${dir}"
    cp -a "${src_root}/${dir}" "${dest_root}/${dir}"   # ← exits 1 here
done
```

The 2.63 series added ``demo/ export-ignore`` to ``.gitattributes``
to trim the release tarball — but ``git archive`` honours that, so
the directory disappears from
``github.com/.../archive/refs/tags/<tag>.tar.gz`` for every release
from 2.63.0 onward.  Result: every operator on v2.50.x–v2.62.x who
hits "Apply update" gets ``cp: cannot stat '.../demo': No such file
or directory`` and the upgrade aborts.  The deployed scripts have
no self-update path either, so they're stuck **until a tarball that
contains ``demo/`` ships**.

Reverted ``demo/ export-ignore`` in this release so the v2.63.1
tarball includes the directory and the legacy upgrade scripts can
copy it.  Cost: +188 KB on the release archive.  The newer
``upgrade.sh`` on ``main`` already drops ``demo`` from the loop
*and* guards every copy with ``[[ -d ]]``, so this exclusion can be
restored once every LXC in the wild has updated past that script
(realistically after the next major release cycle).

## [2.63.0] - 2026-04-26
Stable release promoting rc.1 → rc.9 from main.  Headline themes
(see the per-rc sections below for the full diff per fix):

- **MPRIS hardware integration for connected speakers** (rc.1 +
  rc.5 + rc.6).  The bridge now exports a per-device
  ``org.mpris.MediaPlayer2.Player`` interface and registers it with
  BlueZ via ``org.bluez.Media1.RegisterPlayer(path, properties)``,
  which is what BlueZ actually uses to route AVRCP passthrough
  commands.  Physical Play / Pause / Next / Previous / Volume on
  the speaker now propagate to MA in ~50 ms via direct IPC instead
  of needing the operator to drive playback exclusively from the HA
  side.  rc.1-rc.5 had the wrong architecture (system-bus
  well-known name + canonical ``/org/mpris/MediaPlayer2`` path);
  rc.6 fixed it after VM 105 manual validation showed nothing was
  wired through.
- **Live RSSI badge for connected BR/EDR speakers** (rc.7 + rc.8 +
  rc.9, opt-in via ``EXPERIMENTAL_RSSI_BADGE``).  Polls the kernel
  mgmt socket (opcode 0x0031) every 30 s, gated by the shared
  ``bt_operation_lock`` so a pair / scan / reconnect can never be
  starved.  Required swapping ``gosu`` for ``setpriv`` in the
  entrypoint so ``CAP_NET_ADMIN`` survives the UID drop — gosu was
  silently clobbering capabilities, which is why every prior
  attempt at connected-link RSSI returned ``MGMT_STATUS_PERMISSION_DENIED``
  (rc.3 / rc.5 had wrong source; rc.7 had right source + wrong
  encoding via btsocket; rc.8 finally hand-rolls the wire packet
  and ships).  UI chip uses a monochrome 4-bar SVG matching the
  battery icon idiom.
- **HA addon settings persistence fixed** (rc.9, regression-class).
  ``scripts/translate_ha_config.py`` rebuilds ``config.json`` from
  ``options.json`` on every addon start; the preservation list
  missed all 5 EXPERIMENTAL_* flags plus AUTH_ENABLED,
  BRUTE_FORCE_PROTECTION, MA_WEBSOCKET_MONITOR, AUTO_UPDATE,
  CHECK_UPDATES, SMOOTH_RESTART, ALLOW_HFP_PROFILE, TRUSTED_PROXIES.
  Every restart silently rewrote those toggles to defaults — looked
  to operators like the controls "didn't save".  All 13 fields now
  preserved.
- **Settings UI experimental block reorganised** (rc.9).  Moved
  out of Connection recovery into a dedicated "Experimental
  features" card with amber accent + ⚠ icon.  ALLOW_HFP_PROFILE
  exposed as the fifth toggle in that card (was previously
  hand-edit-only).
- **BT info modal renders full ``bluetoothctl info``** (rc.9).
  Backend always collected every line in ``info["raw"]``; modal
  used to drop UUIDs, Modalias, LegacyPairing — the load-bearing
  diagnostic for "does this speaker actually advertise A2DP Sink".
  Now renders raw verbatim with bluetoothctl piped-stdin noise
  filtered client-side.
- **MA server version in diagnostics** (rc.9).  Bug-report env
  block + post-handshake INFO banner line — issue #190 was slow
  to triage because we couldn't tell which MA build the operator
  ran.
- **HA Supervisor SSE corruption fix under ingress** (rc.4).
  Adds ``Cache-Control: no-cache, no-transform`` +
  ``Content-Encoding: identity`` to the SSE response so the
  ingress proxy stops deflate-compressing the event stream
  (RFC 7234 §5.2.2.4).  Status updates in HA addon mode now
  arrive without truncation again.
- **Pre-existing bugs surfaced and fixed** during the rc cycle:
  MA syncgroup multi-membership lookup (a player belonging to two
  syncgroups got pinned to the first one iterated, breaking
  on/off-target playback routing); ``_apply_connected_state``
  centralised so the BT-monitor D-Bus path actually fires the
  ``on_connected`` hook (rc.1 MPRIS regression); shared
  ``bt_operation_lock`` promoted from per-module singletons.

### Changed
- ``BluetoothManager`` gains ``on_connected`` / ``on_disconnected`` transition callbacks (false→true, true→false) which fire exactly once per transition; existing callers without these kwargs keep working unchanged.
- ``bluetooth_manager._run_rssi_burst`` removed.  External callers inside the project: none.
- ``btsocket==0.3.0`` added to ``requirements.txt``.  Linux-only transitively; ``services.bt_rssi_mgmt`` catches ``ImportError`` so developer macOS test runs stay green without it.
- ``bluetooth_manager.py`` rc.6 docblock replaced; ``asyncio`` lifted out of the ``TYPE_CHECKING`` block (now used at runtime by ``run_rssi_refresh_loop``).

### Tests
- ``tests/test_bt_manager.py`` — 8 new tests covering connect / disconnect transition fires, idempotency, and exception isolation.
- ``tests/test_mpris_player.py`` — 7 new tests for ``MprisRegistry`` (lookup, MAC-case normalisation, replace semantics) + 1 Variant wrapping regression + 1 concurrent register/iterate stress test.
- ``tests/test_ma_monitor_mpris_bridge.py`` — solo + syncgroup → MPRIS bridging, idle→Stopped state mapping, MA→xesam metadata translation.
- ``tests/test_api_bt_claim.py`` — Claim Audio endpoint contract (success, no-player → 404, malformed MAC → 400, MAC-case tolerance, dash / no-separator MAC normalisation).
- ``tests/test_device_activation.py`` — 2 new tests fixing the MPRIS object path to the canonical ``/org/mpris/MediaPlayer2`` and asserting per-device well-known bus names.
- ``tests/test_bt_scan_rssi.py`` — 8 new tests covering both bluetoothctl RSSI formats, the ``_extract_rssi_from_info`` helper, legacy active-MAC contract preservation, and ``DeviceStatus`` field defaults.
- ``tests/test_pairing_agent.py`` — 7 new tests for the HFP gate (default-rejects all four UUIDs, opt-in accepts, A2DP unaffected either way).
- ``tests/test_standby_daemon.py`` — 4 new tests for ``_generate_keepalive_buffer`` (infrasound parity, silence is zeros, none is empty, unknown falls back).
- ``tests/test_ma_runtime_state.py`` — 5 new tests covering the multi-syncgroup lookup contract (active-state preference, paused preferred over idle, all-idle falls back to cached mapping, single-group case unchanged, unknown player returns ``None``).
- ``tests/test_status_ws.py`` — 11 new tests covering the ``status_ws_iter`` and ``log_stream_iter`` generators (initial snapshot, change pushes, heartbeats, max iterations / lifetime, subscriber cleanup, atomic subscribe-with-snapshot, bounded queue).
- ``tests/test_ring_log_handler_subscribe.py`` — 10 new tests for the ring buffer subscribe/unsubscribe/snapshot API + multi-subscriber fan-out + bad-subscriber isolation + concurrent snapshot/emit stress + atomicity of ``subscribe_with_snapshot``.
- ``tests/test_bt_rssi_refresh.py`` — 9 new tests for the parser and the ``run_rssi_refresh`` orchestration (push on hit, no-op on miss, skip on user scan, swallow burst failures).
- ``tests/test_bt_manager.py`` — 3 new tests for ``_apply_connected_state`` (transition fire, thread-safety stress, AST-based ``bt_monitor`` source audit).
- ``tests/test_bt_rssi_refresh.py`` — 4 tests rewired to mock ``_run_bluetoothctl`` for the new info-query path; 1 new test asserting ``info <MAC>`` is the actual command issued.
- ``read_conn_info`` is the public API — sentinel/sign handling. Mocked at ``_query_rssi_byte`` to feed it specific raw bytes.
- ``_query_rssi_byte`` is the syscall layer — mocked at ``_open_mgmt_socket`` with a fake socket that replays pre-baked ``CommandComplete`` blobs, exercising the wire-format parser and the event-skipping loop. 14 cases in ``tests/test_bt_rssi_mgmt.py`` (was 9 in rc.7) cover: the wire-byte parse, opcode/index/addr-type packet shape, the event-skipping loop, ``CommandStatus`` failures, non-zero ``CommandComplete`` status, ``ImportError`` and other open failures, malformed MAC, plus the original sentinel/sign/short-circuit logic.

### Fixes from initial review (PR #195)
- **``services/mpris_player.py``** — wrap MPRIS ``Metadata`` values in ``Variant`` before ``emit_properties_changed``; previous code forwarded a flat dict and would have crashed dbus_fast on the ``a{sv}`` signature.
- **``services/mpris_player.py``** — guard ``MprisRegistry`` with a ``threading.Lock`` and iterate over snapshots; the singleton is touched by BT manager threads, Flask request threads, and the asyncio loop simultaneously.
- **``routes/api_bt.py``** — canonicalise MAC before validation in ``POST /api/bt/claim/<mac>`` so dash-separated and compact (no separator) forms match the registry's normalisation.
- **``services/device_activation.py``** — claim a per-device well-known ``org.mpris.MediaPlayer2.sendspin_<MAC>`` bus name and export at the canonical ``/org/mpris/MediaPlayer2`` object path; without the well-known name BlueZ' MPRIS bridge and other MPRIS clients can't discover the player.

### Added — RSSI / signal strength badge (plan item 3)
- ``routes/api_bt.py`` — ``_parse_scan_output`` now returns a ``rssi_by_mac: dict[str, int]`` alongside the existing tuple, capturing every ``[CHG] Device <MAC> RSSI: <dB>`` event.  Both modern decimal (``-43``) and legacy parenthesised hex (``0xff... (-43)``) formats parse to the same signed int.  ``_extract_rssi_from_info`` reads the matching ``RSSI:`` line out of ``bluetoothctl info <MAC>`` for already connected peers that don't appear in the live scan stream.
- ``sendspin_client.py:DeviceStatus`` — new ``rssi_dbm`` and ``rssi_at_ts`` fields.  Status snapshots include them by default; the values come back as ``None`` when no reading has been captured yet.
- ``static/app.js`` — new ``_renderRssiChip`` helper renders the colour bands (green ≥ -65, yellow -75…-65, red ≤ -75, grey when stale > 90 s) on both scan-result rows and per-device cards (``drssi-N`` slot). ``static/style.css`` — matching ``rssi-good`` / ``rssi-fair`` / ``rssi-bad`` / ``rssi-stale`` palette.

### Added — Block HSP/HFP profiles by default (plan item 7)
- ``services/pairing_agent.py`` — split out a new ``_HFP_SERVICE_UUIDS`` frozenset (HSP Headset / HSP AG / HFP Hands-Free / HFP AG) and gate it behind a per-agent ``allow_hfp`` flag (default ``False``).  Some DSPs (Bose QC, AKG Y500) prefer HFP over A2DP when both are accepted, collapsing the link to an 8 kHz mono call codec — block by default to preserve A2DP stereo.
- ``config.py:DEFAULT_CONFIG`` — new ``ALLOW_HFP_PROFILE`` boolean (default ``False``).  Set to ``True`` to restore the pre-rc.2 behaviour for HFP-only headphones (rare).
- ``bluetooth_manager.py``, ``routes/api_bt.py`` — every ``PairingAgent(...)`` construction reads the live config flag and threads it into the agent.

### Added — keep_alive_method enum (plan item 8 polish)
- ``sendspin_client.py:_generate_keepalive_buffer(method)`` selects the PCM payload for the keepalive burst: ``infrasound`` (default — existing 2 Hz subsonic stereo at -50 dB), ``silence`` (zero PCM, same length, for speakers that misbehave on the 2 Hz tone), or ``none`` (skip — let the speaker time out naturally).  Unknown values fall back to ``infrasound`` so a typo in per-device config can't silently disable keepalive.
- ``services/device_activation.py`` — reads ``keep_alive_method`` from per-device config and threads it into ``SendspinClient``.
- ``config.schema.json`` — new ``keep_alive_method`` device option with the three-value enum.

### Fixed
- ``services/ma_runtime_state.py:get_ma_group_for_player_id`` — when a bridge player is a member of multiple MA syncgroups simultaneously, the lookup now walks ``_ma_all_groups`` and prefers whichever syncgroup has an active now-playing state (``playing`` / ``paused`` / ``buffering``) over an idle sibling.  Falls back to the first-write-wins ``_ma_groups`` mapping when none are active. Symptom on VM 105: ENEBY Portable @ DOCKER (member of both "Sendspin BT" and "Sendspin RC") was permanently labelled "Sendspin BT" with no track metadata even while the speaker was actively streaming as part of the "Sendspin RC" syncgroup.
- ``routes/api_status.py`` — set ``Cache-Control: no-transform`` (RFC 7234 §5.2.2.4) + ``Content-Encoding: identity`` on the SSE response so HA Supervisor ingress no longer applies deflate compression that corrupts ``text/event-stream`` payloads.
- **MPRIS ``on_connected`` hook never fired** (rc.1 regression). ``bluetooth_manager.py`` and ``bt_monitor.py`` mutated ``self.connected`` / ``mgr.connected`` directly in ~10 sites (D-Bus PropertiesChanged path, reconnect loop, dance recovery, ``_connect_device_inner``), bypassing ``_fire_connection_transition``.  The on_connected callback — the path that registers the per-device MprisPlayer — silently never ran on the primary D-Bus connect signal, so physical AVRCP buttons on connected speakers had no effect in production. Fix: introduce ``BluetoothManager._apply_connected_state(value)`` as the single setter that bookkeeps both the cached state and the transition fire.  Replaced every direct assignment with a call to this helper.  Regression test ``test_apply_connected_state_called_by_dbus_props_changed_path`` parses ``bt_monitor.py`` source and asserts no remaining direct ``mgr.connected = X`` sites — kills this whole class of drift in future patches.
- **RSSI background refresh always returned ``None``** (rc.3 design flaw).  ``_run_rssi_burst`` ran ``bluetoothctl scan bredr`` for 5 s then parsed ``[CHG] Device <MAC> RSSI:`` events.  Already- connected BR/EDR peers stop advertising after the ACL link is established, so the burst window saw zero events for our MAC and the parser returned ``None`` every tick — connected device cards never showed an RSSI badge despite the loop running every 60 s. Fix: read RSSI from ``bluetoothctl info <MAC>`` instead, which exposes the live ACL link RSSI from BlueZ's connection cache. New parser ``_parse_rssi_from_info`` handles both bluetoothctl formats (decimal + parenthesised hex).  ``_run_rssi_burst`` removed (was dead code after the switch).  The kernel mgmt-socket ``MGMT_OP_GET_CONN_INFO`` would be the cleanest source long-term but adds raw-socket complexity not justified for this rc.

### Fixes from initial review (PR #196)
- ``static/app.js:_renderRssiChip`` — relabel chip + tooltip to ``dBm`` (Bluetooth RSSI is dBm by spec, was rendering as ``dB``).
- ``sendspin_client.py:DeviceStatus`` — rewrite the ``rssi_dbm`` / ``rssi_at_ts`` field comment to reflect that scan-path population is the only writer in rc.2; the periodic background refresh that keeps connected device cards warm is deferred to rc.3.  Behaviour unchanged.
- ``config.schema.json`` — declare top-level ``ALLOW_HFP_PROFILE`` boolean so the schema documents the runtime config key added in this rc.  ``tests/test_config.py`` gains a regression test that asserts every ``DEFAULT_CONFIG`` key (other than the internal ``CONFIG_SCHEMA_VERSION``) is declared in ``config.schema.json``, catching this whole class of drift in future rcs.

### Added — WebSocket status stream
- ``routes/api_ws.py:status_ws_iter`` — pure generator yielding the initial snapshot, then per-change snapshots, then heartbeats on idle ticks; matches the SSE 30-min lifetime cap.
- ``routes/api_ws.py:register_ws_routes`` registers ``/api/status/ws`` on a ``flask-sock`` ``Sock(app)`` instance wired in ``web_interface.py`` (best-effort: SSE keeps serving on dev hosts without the dep).
- ``static/app.js`` — UI prefers WS first, falls back to the existing SSE handler then 2 s polling, with capped retry / backoff.
- ``requirements.txt`` — new ``flask-sock>=0.7.0,<1.0`` (pulls ``simple-websocket`` / ``wsproto`` / ``h11``).

### Added — Live log stream
- ``sendspin_client._RingLogHandler.subscribe`` / ``unsubscribe`` /  ``snapshot`` — the in-process ring buffer now fans out per-emit lines to subscribed queues so the WS endpoint can push new log lines without polling.
- ``routes/api_ws.py:log_stream_iter`` — yields a ``snapshot`` frame on connect (full ring contents), then ``append`` frames per emit; unsubscribes via ``finally`` so closed clients can't leak fan-out work.
- ``routes/api_ws.py`` registers ``/api/logs/stream``.
- ``static/app.js:startLogsWebsocket`` /  ``stopLogsWebsocket`` — Auto-Refresh toggle now drives a WS subscription for real-time appends and falls back to a 5 s safety-net poll (was 2 s) only if WS connect fails.

### Added — Periodic RSSI refresh (rc.2 follow-up)
- ``bluetooth_manager.py:_parse_own_rssi_from_burst`` — pure parser for the most-recent ``[CHG] Device <MAC> RSSI: <dB>`` event in a ``bluetoothctl`` burst window (handles modern decimal + legacy parenthesised hex formats).
- ``bluetooth_manager.BluetoothManager.run_rssi_refresh`` runs a 5 s ``scan bredr`` burst, parses our MAC's most recent RSSI, pushes ``rssi_dbm`` + ``rssi_at_ts`` onto host status.  Skips when a user-triggered scan owns BlueZ discovery (via ``services.async_job_state.is_scan_running``).
- ``run_rssi_refresh_loop`` is the async wrapper, spawned alongside ``monitor_and_reconnect`` from ``sendspin_client._run_async`` so the interval ticks every 60 s for every connected speaker.

### Fixes from initial review (PR #197)
- ``sendspin_client._RingLogHandler`` — single ``self._lock`` now guards both ``records`` and ``_subscribers`` so ``snapshot()`` no longer races ``emit()`` (Copilot flagged the deque-iteration hazard).  New ``subscribe_with_snapshot()`` exposes an atomic take-snapshot-then-register pair so the WS log stream cannot drop lines emitted in the gap between the two ops.
- ``routes/api_ws.log_stream_iter`` — uses ``subscribe_with_snapshot`` (no race), bounds the per-client queue at ``LOG_STREAM_QUEUE_MAXSIZE`` (newest line drops at the ``put_nowait`` step when a stalled browser tab fills the queue; the ring buffer covers the gap on the client's next reconnect).
- ``routes/api_ws._api_logs_stream`` — explicit ``stream.close()`` in ``finally`` so the generator's unsubscribe hook always runs even when ``ws.send`` raises on client disconnect (no leaked subscribers).
- ``web_interface.py`` — narrow the WS-import soft-fallback to ``ImportError``/``ModuleNotFoundError``; any other exception now surfaces via ``logger.exception`` and re-raise so real bugs in ``routes/api_ws`` aren't silently swallowed.
- ``static/app.js`` — single ``beforeunload`` handler (was added on every reconnect, leaking duplicate listeners); status WS ``session_expired`` now closes the current socket and lets ``onclose`` drive reconnect (no overlapping sockets); logs WS tracks its reconnect timer id and clears it in ``stopLogsWebsocket`` so toggling Auto-Refresh off can't reconnect later.

### Second-round review fixes (PR #197)
- ``routes/api_ws.py`` — both WS handlers now catch ``simple_websocket.ConnectionClosed`` explicitly (debug-logged) and route any other exception through ``logger.exception`` so real bugs (JSON encoding errors, payload build errors) surface in production instead of being silently swallowed.  ``LOG_STREAM_QUEUE_MAXSIZE`` comment rewritten to describe the actual drop-newest-at-producer policy (the previous wording mistakenly described drop-oldest).
- ``web_interface.py`` — drop redundant ``ModuleNotFoundError`` from the WS-import except clause (it's a subclass of ``ImportError``).
- ``tests/test_status_ws.py`` — fixture ``_reset_status_version`` now waits for ``notify_status_changed``'s 100 ms debounce timer to flush before yielding so the heartbeat-vs-change tests don't race the timer under load.  Renamed ``test_log_stream_iter_queue_is_bounded_drops_oldest_on_overflow`` → ``..._drops_newest_when_full`` to match the actual implementation.

### Third-round review fixes (PR #197)
- ``routes/api_ws.py:status_ws_iter`` — capture ``get_status_version`` BEFORE building the initial snapshot.  The previous order let a status change landing between snapshot build and version capture silently slip through: ``last_version`` would already record the post-change number, so ``wait_for_status_change`` never fired for it and clients silently saw stale state until the next change.  Regression test injects a notify during snapshot construction and asserts the next yield is a change frame.
- ``services/bt_operation_lock.py`` (new) — extracts the ``_bt_operation_lock`` previously private to ``routes/api_bt.py`` into a shared module so background callers can also acquire it. ``BluetoothManager.run_rssi_refresh`` now acquires it non-blocking and skips the burst when held — its 60 s cadence makes a missed tick cheap, and it can no longer corrupt a parallel pair / reset / standalone-scan session by sharing BlueZ's discovery state.
- ``static/app.js`` — reset ``_logsWsRetries`` in both ``startLogsWebsocket`` and ``stopLogsWebsocket`` so a previous exhausted retry budget can't silently block reconnect when the user toggles Auto-Refresh off then back on.

### Reverted from rc.3
- ``web_interface.py`` — drop ``Sock(app)`` + ``register_ws_routes``; ``flask-sock`` dropped from ``requirements.txt``.
- ``static/app.js`` — UI back to SSE-only for status, polling-only for logs.

### Kept
- ``services/bt_operation_lock.py`` shared lock + RSSI background refresh + ``_RingLogHandler.subscribe_with_snapshot`` API.  All work without WS and stay tested.  ``routes/api_ws.py`` generators kept as dormant contracts for a future ASGI revival.

### Fixes from initial review (PR #199)
- ``bluetooth_manager._apply_connected_state`` — guard the check-then-set sequence with ``self._connected_state_lock`` so the asyncio D-Bus monitor thread and the BT executor thread cannot both observe ``self.connected==False``, both pass the check, and both fire ``on_connected`` (would surface as duplicate MprisPlayer D-Bus exports).  Callback runs OUTSIDE the lock so a slow callback can't block a concurrent disconnect handler.
- ``bluetooth_manager.py`` — rewrite the misleading ``_RSSI_LINE_RE`` doc-comment that referenced ``routes/api_bt.py`` (which keeps its own near-identical regex rather than importing this one).
- ``tests/test_bt_manager.py`` — replace the substring-based ``bt_monitor`` source-audit with an ``ast``-based walk that catches ``Assign`` / ``AugAssign`` / ``AnnAssign`` nodes targeting ``mgr.connected``; immune to false positives in docstrings / log strings and to false negatives from non-standard whitespace.

### Fixed — MPRIS AVRCP forwarding actually works now
- Drop the well-known name request entirely (was failing silently and not needed).
- Per-device path moved to a unique ``/org/sendspin/players/<MAC>`` so multiple speakers on the same adapter can each register without clashing.
- After ``bus.export(...)``, call ``org.bluez.Media1.RegisterPlayer(path, properties)`` on the device's adapter (``/org/bluez/<hciN>``).  The properties dict carries the AVRCP advertisement (PlaybackStatus, CanPlay, etc). BlueZ then routes inbound AVRCP passthrough commands to the exported MPRIS Player methods.
- Symmetric ``Media1.UnregisterPlayer`` on the disconnect hook before un-exporting, so BlueZ doesn't keep a dangling pointer.
- ``services/mpris_player.py`` ``_on_play`` / ``_on_pause`` / ``_on_play_pause`` / ``_on_stop`` / ``_on_next`` / ``_on_previous`` now log INFO ``MprisPlayer[<MAC>]: AVRCP <command>`` so support has a single grep to confirm the round-trip lands. Verified end-to-end on VM 105: pressing Pause on the ENEBY Portable's physical button produces an ``MprisPlayer[6C:5C:...]: AVRCP Pause`` log line and the bridge forwards the transport command to MA. Tests: ``test_mpris_object_path_is_per_device_unique_for_bluez_register_player`` and ``test_bluez_adapter_path_returns_org_bluez_hci_form`` lock the new contract.  ``_mpris_well_known_name`` removed (test for it deleted).

### Removed — periodic RSSI background refresh
- ``BluetoothManager.run_rssi_refresh`` / ``run_rssi_refresh_loop`` deleted.
- ``_RSSI_LINE_RE`` / ``_RSSI_INFO_LINE_RE`` / ``_parse_own_rssi_from_burst`` / ``_parse_rssi_from_info`` / ``_RSSI_REFRESH_INTERVAL_S`` deleted.
- ``rssi_task`` spawn in ``sendspin_client._run_async`` removed.
- ``tests/test_bt_rssi_refresh.py`` deleted (parsers were only exercised here; scan-time RSSI in ``routes/api_bt.py`` keeps its own independent parser + tests). Kept: ``DeviceStatus.rssi_dbm`` / ``rssi_at_ts`` fields, the UI ``_renderRssiChip`` helper, and the scan-time RSSI population in ``routes/api_bt.py``.  All work without WS dependencies and stay ready for the future mgmt-socket revival to fill them in for connected devices.

### Added — connected-device RSSI via kernel mgmt socket
- ``services/bt_rssi_mgmt.read_conn_info(adapter_index, mac)`` — sync wrapper, returns signed dBm or ``None``.  Every failure mode (peer not connected, EPERM, ENODEV, status != Success, sentinel 127, btsocket missing on non-Linux test envs, garbage adapter index) collapses to ``None`` so callers' contract is "fresh value or keep last known — never propagate an exception".
- ``BluetoothManager.run_rssi_refresh_loop`` (every 30 s) + ``_rssi_refresh_tick`` — short-circuits when the link is down, when the shared ``bt_operation_lock`` is held by a pair / scan / reconnect, or when the adapter index can't be resolved from ``adapter_hci_name``.  Spawned alongside ``monitor_and_reconnect`` in ``sendspin_client._run_async``.
- ``BluetoothManager.__init__`` gains an ``on_rssi_update`` callback; ``services/device_activation.activate_device`` wires it to ``SendspinClient._update_status({"rssi_dbm": …, "rssi_at_ts": …})`` so values flow through the existing SSE pipeline into the UI chip (``_renderRssiChip``) that's been there since rc.2. Tests: ``tests/test_bt_rssi_mgmt.py`` (8 cases pinning every short-circuit and the unsigned→signed byte fold); ``tests/test_bt_rssi_refresh.py`` (9 cases covering adapter-index resolution and every refresh-tick branch including lock contention and callback exceptions).

### Fixed — preserve CAP_NET_ADMIN across UID drop
- ``--reuid`` / ``--regid`` perform the UID drop
- ``--inh-caps=+net_admin`` puts ``CAP_NET_ADMIN`` in the inheritable set
- ``--ambient-caps=+net_admin`` puts it in the ambient set so it survives both ``execve`` and the ``setresuid`` Result: the Python process runs as UID 1000 with ``CapEff=0x1000`` (``CAP_NET_ADMIN`` only — every other cap dropped, no escalation beyond the strict minimum).  ``gosu`` is kept as a fall-back when ``setpriv`` is unavailable; in that case RSSI degrades to the existing fail-soft "no fresh value, keep last known". Verified end-to-end on VM 105: bridge process ``CapEff=0000000000001000``, mgmt socket bound trusted, ``CommandComplete`` arrives with the expected payload, ``DeviceStatus.rssi_dbm`` populates and flows through SSE to the UI chip.

### Fixed — HA addon: web-UI-only settings now survive restart
- `EXPERIMENTAL_A2DP_SINK_RECOVERY_DANCE`, `EXPERIMENTAL_PA_MODULE_RELOAD`, `EXPERIMENTAL_PAIR_JUST_WORKS`, `EXPERIMENTAL_ADAPTER_AUTO_RECOVERY`, `EXPERIMENTAL_RSSI_BADGE` — the entire experimental-flags family.
- `AUTH_ENABLED`, `BRUTE_FORCE_PROTECTION` — auth toggles.
- `MA_WEBSOCKET_MONITOR` — MA real-time sync toggle.
- `AUTO_UPDATE`, `CHECK_UPDATES`, `SMOOTH_RESTART` — update / restart behaviour.
- `ALLOW_HFP_PROFILE` — HFP/HSP authorisation override.
- `TRUSTED_PROXIES` — X-Forwarded-For accept list. Two new tests in `tests/test_translate_ha_config.py` pin the experimental-flags group and the broader web-UI-only group so a future field added to either family doesn't silently regress on addon-mode restarts.

### Diagnostics — surface MA server version
- `routes/api_status._collect_environment` — new `ma_server_version` key, sourced from the cached value populated at WS handshake; falls back to `"unknown"` if the bridge hasn't connected to MA yet (matches the existing `bluez` / `audio_server` pattern so the key always appears in the markdown body).
- `services/ma_monitor` — emits one INFO line right after the handshake in the form `MA server: version=<x> schema=<y> url=<z>` so operators can grep for it without trawling subprocess logs.  Mirrors the `entrypoint.sh` banner's style (the entrypoint can't include the version because it runs before any Python / WS connection). Three new tests in `tests/test_bugreport_environment.py` pin both the present-when-known and unknown-when-pre-handshake branches plus the existing runtime-deps key.

### UI follow-ups on rc.8 RSSI badge
- ``_getRssiBadgeRenderData`` / ``_renderRssiBadgeHtml`` gain a ``mode`` argument so the chip label matches the underlying measurement.  Connected-link RSSI from mgmt 0x0031 is BR/EDR delta-from-Golden-Receive-Power-Range — labelled "Δ dB". Scan-result RSSI from BlueZ inquiry stays absolute "dBm".  Tooltip spells out the unit either way.
- Stale ``_renderRssiChip`` reference scrubbed from the ``services/bt_rssi_mgmt`` module docstring; now points at the current UI helpers.
- Default RSSI refresh interval gated by ``EXPERIMENTAL_RSSI_BADGE`` remains opt-in (no behaviour change in this section).

## [2.62.0] - 2026-04-25
Stable release promoting rc.5 → rc.13 from main.  Headline themes
(see the per-rc sections below for the full diff per fix):

- **MA volume / mute sync simplified to a single source of truth**
  (rc.7 + rc.8).  Sendspin's ``PulseVolumeController.start_monitoring``
  now does real two-way PA→MA sync via
  ``pulsectl_asyncio.subscribe_events('sink')``; the bridge's parallel
  MA-proxy / parent-side push paths (``Route volume through MA`` /
  ``Route mute through MA`` toggles, ``_set_volume_via_ma`` /
  ``_set_mute_via_ma`` helpers, ``VOLUME_VIA_MA`` / ``MUTE_VIA_MA``
  config keys) are gone.  Fixes the forum-reported "MA player stuck
  muted; volume slider greyed out in HA" symptom.
- **Sendspin artwork relay + legacy <5.5.0 fallback removed**
  (rc.9).  The web UI consumes MA's ``image_url`` via the HMAC-signed
  ``/api/ma/artwork`` proxy since v2.50, so the monkey-patched
  binary-frame artwork interceptor in ``BridgeDaemon`` was dead
  code.  ``requirements.txt`` pins ``sendspin==7.0.0``, so the
  ``_has_upstream_volume_controller`` / ``_sync_bt_sink_volume``
  fallback for sendspin <5.5.0 (``use_hardware_volume`` kwarg)
  collapsed too.  Net -218 LoC across daemon + tests.
- **Multi-adapter UI listing fixes** (rc.5, #193).  ``GET /api/bt/adapters``
  now resolves the kernel ``hciN`` via ``/sys/class/bluetooth/<hci>/address``
  (BlueZ registration order disagrees with kernel numbering after USB
  hotplug) and reads the per-adapter alias via the explicit
  ``bluetoothctl show <MAC>`` form (the previous ``select <MAC>; show``
  recipe surfaced the **default** controller's alias for every adapter
  in piped-stdin mode).
- **HA addon ``Disable PA rescue-streams`` no longer silently resets**
  (rc.6).  The option key was missing from all three
  ``ha-addon*/config.yaml`` schemas; Supervisor stripped it on every
  restart.  Added matching options + schema entries plus a parametrised
  regression test covering all three addon variants.
- **HA addon mute-on-spawn desync fixed** (rc.7).
  ``_sync_unmute_to_ma(force=True)`` on post-spawn bypasses the
  "already in sync" early-exit because the bridge's local mute flag
  doesn't reflect MA's ``volume_muted=True`` reading from the
  ~15 s startup PA-mute window.
- **Online activation of new BT devices without bridge restart**
  (delivered earlier in rc.1-rc.4 cycle, this stable confirms it).
  ``ReconfigOrchestrator.START_CLIENT`` builds a new client via the
  shared ``services/device_activation.DeviceActivationContext``
  factory, registers it, and schedules ``client.run()`` on the main
  asyncio loop — no Save & Restart prompt.
- **Copilot review polish** (rc.10).  ``GET /api/bt/adapters`` dropped
  to O(n) via the new ``services.bluetooth.build_hci_map()`` helper;
  ``PulseVolumeController._handle_sink_event`` reuses the
  subscribe-loop's ``PulseAsync`` instead of opening a fresh client
  per event; ``stop_monitoring`` logs non-CancelledError exceptions
  instead of swallowing them silently.
- **Dependency hygiene pass** (rc.11) — five Dependabot PRs (#185,
  #186, #187, #188, #189): cryptography ``>=3.4.0`` → ``>=46.0.7``
  (CVE coverage), pytest ``>=8.0.0`` → ``>=9.0.3``, pytest-asyncio
  ``>=0.23.0`` → ``>=1.3.0``, mypy ``>=1.20.1`` → ``>=1.20.2``,
  ruff ``==0.15.10`` → ``==0.15.12``.  armv7 wheel availability for
  cryptography 46 verified against the ``python:3.12-slim`` base.
- **Update modal release-notes parser rewritten** (rc.12).  The
  regex-strip-then-textContent path mangled GitHub release bodies —
  RST-style ``\`\`code\`\`` spans showed literally, ``###`` section
  headings collapsed to blank lines orphaning the bullets that
  followed.  Replaced with ``_renderReleaseNotes(md, container)``
  that builds proper DOM (``<code>``, ``<strong>``, ``<a>``,
  ``<ul><li>`` with multi-line bullet continuation, skips the
  auto-generated "🤖 Generated with Claude Code" footer).
- **Docker image slim** (rc.13).  ~38 MB removed from the runtime
  stage: pip leftover from base image (6.6 MB, builder strip didn't
  cover it), unused ``/usr/lib/udev/hwdb*`` (22 MB, no udevd inside
  container), unreachable ``/usr/lib/systemd`` (5.6 MB, s6-overlay
  is PID 1), package documentation (4.4 MB).  Smoke-tested live
  inside a running container.

### Changed since 2.61.1
- Test suite: 1494 → 1547 tests, +53 net new across the rc cycle (28 deletions of obsolete tests covered by rc.8/rc.9 removals, plus new coverage for build_hci_map, aread_sink_state, HA addon schema sync, etc.).

### Added
- **Native BlueZ authentication agent** (`services/pairing_agent.py`) — a ``PairingAgent`` context manager that exports ``org.bluez.Agent1`` on the system bus via ``dbus-fast``. All 8 Agent1 methods are implemented; ``RequestConfirmation`` auto-confirms SSP Numeric Comparison passkeys directly from the BlueZ callback, eliminating the bluetoothctl-stdout parse/answer race that lost to BlueZ's internal agent timeout on slow-advertising speakers.
- **DisplayYesNo default capability** — matches what manual ``bluetoothctl`` advertises (the path that reached ``Bonded: yes`` in the #168 reproduction). ``EXPERIMENTAL_PAIR_JUST_WORKS`` still forces ``NoInputNoOutput`` for Just-Works callers.
- **Native agent now wired into every pair path** — the scope-guard that left ``bluetooth_manager.pair_device`` (monitor-loop re-pair after bond loss) and ``routes/api_bt._run_reset_reconnect`` (Reset & Reconnect button) on the legacy stdin-``yes`` agent is gone. All three pair sites now construct a ``PairingAgent`` with ``DisplayYesNo`` capability before spawning ``bluetoothctl``, fall back to the legacy agent on hosts where ``dbus-fast`` / SystemBus isn't reachable, and expose the same telemetry shape.
- **Pair-agent telemetry** — ``PairingAgent.telemetry`` property returns a stable-keys snapshot (capability, ordered method-call list, last passkey shown, authorized/rejected service UUIDs, peer-cancel flag). Each pair site logs a structured one-liner with this data and attaches it to the scan-job result payload so future support-triage can answer "which IO capability won on this device?" without a DEBUG log. Foundation for the roadmap's full pair-trace timeline (see ``ROADMAP.bluez-agent.md`` #10).
- **AuthorizeService scope** — the agent's ``AuthorizeService`` callback used to auto-authorize any UUID the peer asked for. Now it accepts only audio profiles (A2DP Source/Sink, AVRCP Controller/Target, HSP, HFP, their AG counterparts) plus universally-advertised accessory services (GAP, GATT, Device Information, Battery) and raises ``org.bluez.Error.Rejected`` on everything else. Rejected UUIDs are logged and surfaced via the telemetry channel. Expands device support for multi-profile peers (some DSPs preferred HFP over A2DP when both were blanket- authorized); adds a small security scope-guard against unexpected service binds.
- **Online activation of newly-added devices** — saving a config with a just-added ``BLUETOOTH_DEVICES`` entry now wires up the ``SendspinClient`` + ``BluetoothManager`` pair, registers it in the device registry, and schedules ``client.run()`` on the main loop without a bridge restart. ``ReconfigSummary.started`` is surfaced in the UI as a green "Live added: <name>" toast; ``restart_required`` stays empty for the add-device case.
- **Live re-enable of disabled devices** — toggling a device's ``enabled`` flag back to ``true`` at runtime now reclaims BT management on the existing client instead of trying to construct a duplicate one. ``config_diff`` emits ``START_CLIENT`` for the ``false → true`` transition; ``_apply_start_client`` detects the existing released client by MAC and calls ``set_bt_management_enabled(True)`` — same path the ``/api/bt/management`` route uses — instead of running the factory. Without this the UI's re-enable toggle silently no-op'd after the online-activation patch.
- **`services/device_activation.py`** — reusable factory (``DeviceActivationContext`` + ``activate_device``) shared between ``bridge_orchestrator.initialize_devices`` and the new ``ReconfigOrchestrator._apply_start_client`` path, so both entry points apply the same port math, keepalive clamps, sink-monitor wiring, and volume restore semantics.
- **`services/bridge_runtime_state.set_activation_context` / `get_activation_context`** — cross-thread handoff so Flask request threads can reach the startup-captured factories.

### Changed
- **`_run_standalone_pair_inner` uses the native agent by default** — when the D-Bus agent registers successfully, ``agent on`` / ``default-agent`` are no longer sent to bluetoothctl (avoids two competing agents). If ``dbus-fast`` is missing or ``RegisterAgent`` fails, the pair flow logs a warning and falls back to the legacy bluetoothctl stdin-agent path unchanged — the patch is safe on hosts without a reachable SystemBus.
- **`ReconfigOrchestrator.__init__` accepts an optional `activation_context`** — needed to materialize new clients online. Old callers (unit tests, dev scripts) can keep passing just ``(loop, snapshot)``; START_CLIENT actions then fall back to the legacy ``restart_required`` behaviour.
- **`bridge_orchestrator.initialize_devices` now delegates per-device wiring to `services.device_activation.activate_device`** and publishes the factory context via `set_activation_context` so the reconfig path can reuse it. Behaviour-preserving refactor — all existing `test_bridge_orchestrator` assertions hold.
- ``POST /api/volume`` and ``POST /api/mute`` always take the direct pactl path now.  Sendspin's ``PulseVolumeController`` subscribes to PA sink change events and pushes any external state change to MA via the volume_controller callback, so MA's UI stays in sync without the bridge round-tripping through ``players/cmd/volume_set``.
- ``sendspin_client._sync_unmute_to_ma`` no longer reads ``get_mute_via_ma`` (toggle removed); only checks ``is_ma_connected`` before pushing.  Kept as belt-and-suspenders for the post-spawn initial sync because sendspin's controller-callback path takes a short window to settle on first connection.
- ``scripts/translate_ha_config.py`` no longer reads ``volume_via_ma`` from Supervisor options.
- ``BridgeDaemon._handle_server_command`` is now a thin status mirror: it forwards the call to ``super()._handle_server_command`` (so sendspin's ``PulseVolumeController`` is invoked) and then copies ``volume`` / ``muted`` into ``bridge_status``.  No more branching on whether an upstream controller exists.
- ``GET /api/bt/adapters`` no longer walks ``/sys/class/bluetooth`` once per adapter.  New ``services.bluetooth.build_hci_map()`` scans sysfs once per request and returns a ``{normalised_mac: hciN}`` map, dropping the endpoint from O(n²) to O(n) in the number of adapters.  ``resolve_hci_for_mac`` now thinly wraps the same helper so its single-MAC use cases (``scripts/translate_ha_config.py``) stay backward-compatible.
- ``services.pa_volume_controller._handle_sink_event`` now takes the already-open ``PulseAsync`` connection from the subscribe loop and reads sink state via the new ``services.pulse.aread_sink_state`` helper.  Each PA sink event used to spawn a fresh ``PulseAsync`` client through the one-shot ``aget_sink_volume`` / ``aget_sink_mute`` helpers — under frequent updates that meant noticeable connection churn against the PA daemon.  The subscribe loop's own connection now serves both the event stream and the per-event read.
- ``PulseVolumeController.stop_monitoring`` no longer swallows every exception when awaiting the cancelled monitor task.  ``CancelledError`` is still treated as the expected outcome; any other exception is logged at DEBUG so a subscribe-loop crash during shutdown leaves a trace instead of disappearing silently.
- ``cryptography`` floor in ``requirements.txt``: ``>=3.4.0`` → ``>=46.0.7``.  Production dependency, transitively used by PyJWT (HA login_flow / TOTP) and ``music-assistant-client``.  The 3.4.x series (2021) carries multiple known CVEs (e.g. CVE-2023-50782, CVE-2024-26130); raising the floor forces fresh installs onto a patched version while keeping the upper bound open.  armv7 compatibility verified: ``cryptography==46.0.7`` ships ``manylinux_2_31_armv7l`` wheels which install cleanly on the bridge's ``python:3.12-slim`` (Debian Bookworm, glibc 2.36) base used for both the standalone Docker image and the HA addon armv7 build.
- ``pytest`` floor: ``>=8.0.0`` → ``>=9.0.3`` (dev only).
- ``pytest-asyncio`` floor: ``>=0.23.0`` → ``>=1.3.0`` (dev only; major-version bump through the 1.0 break, fully validated by the existing 1547-test suite that has been green on ``1.3.0`` locally for the rc cycle).
- ``mypy`` floor: ``>=1.20.1`` → ``>=1.20.2`` (dev only).
- ``ruff`` exact pin in ``pyproject.toml``: ``==0.15.10`` → ``==0.15.12`` (Dependabot picked the freshest patch during the rebase window).
- ``static/app.js`` — replaced the four-step regex strip in ``_showUpdateDialog`` (``replace(/^## .+/)``, ``replace(/^### .+/g)`` …) with a small DOM-building markdown renderer ``_renderReleaseNotes(md, container)``.  Handles ``##`` and ``###`` headings (rendered as section labels instead of erased), single and double backtick code spans, ``**bold**``, ``[text](url)`` links, and ``- `` bullets with multi-line continuation (continuation lines indented 2+ spaces fold into the preceding ``<li>``).  Also skips the auto-generated "🤖 Generated with Claude Code" footer.
- ``static/style.css`` — added classes for the new DOM: ``.update-modal-md-h2``, ``.update-modal-md-h3``, ``.update-modal-md-p``, ``.update-modal-md-list``, ``.update-modal-inline-code``.  Dropped ``white-space: pre-line`` from ``.update-modal-release-copy`` (the renderer now controls whitespace via semantic blocks) but kept it on ``.update-modal-instructions-copy`` where the textContent path still renders.

### Fixed
- **Scan-add no longer creates silent duplicate device rows** — the backend validator correctly rejected ``POST /api/config`` when two ``BLUETOOTH_DEVICES`` entries shared a MAC, but the UI only showed a single toast with no visual cue to which rows collided. Now:
- ``addFromScan`` / ``addFromPaired`` short-circuit when a row for the MAC already exists: the scan modal closes, the existing row is highlighted, and a warning toast reports ``Already in device list: <name>``.
- On a ``Duplicate MAC address: ...`` validation error at save time the client parses the ``errors[]`` payload and applies a red ``duplicate-conflict`` pulse to **every** matching row (not just the first), then scrolls the first offender into view.
- **Multi-device START_CLIENT data loss** — when the config diff produced several ``START_CLIENT`` actions in a single ``POST /api/config`` (user adds three speakers at once), each call read ``existing_clients`` from the snapshot captured at the top of ``apply()`` and wrote ``set_clients([*snapshot, new])`` — silently overwriting any clients appended by earlier iterations. Orchestrator now re-reads the live registry on every iteration and keeps ``clients_by_mac`` in sync, so all added devices land.
- **Start-client ``base_listen_port + index`` mismatch** — the fallback used ``len(existing_clients)`` as the device index, which could differ from the device's position in ``BLUETOOTH_DEVICES`` when disabled devices sit in front of the new one. Fixed by passing ``device_index`` through the action payload from ``config_diff`` and preferring it over the live-registry length. Avoids port collisions on setups with disabled devices.
- **PairingAgent cleanup on registration failure** — ``_thread_main`` exited early when ``_register()`` raised (e.g. ``AgentManager1.RegisterAgent`` refused because another agent held the default), leaking the SystemBus connection and asyncio loop per failed attempt. Now always runs through a ``try/finally`` that closes the loop and best-effort unregisters if ``_bus`` was set.
- **Agent leak when ``bluetoothctl`` subprocess fails to launch** — in both ``_run_standalone_pair_inner`` and ``_run_reset_reconnect`` the native-agent cleanup lived inside a ``finally`` that only ran after ``subprocess.Popen`` succeeded. ``PairingAgent.__exit__`` is now in an outer ``finally`` that always runs, guaranteeing the agent thread / SystemBus socket is torn down even when bluetoothctl can't start.
- **Stale activation context at shutdown** — ``publish_shutdown_complete`` now calls ``set_activation_context(None)`` alongside the existing ``set_main_loop(None)`` so Flask threads that outlive the bridge process in tests / graceful shutdown can't materialize new clients against torn-down factories.
- **Empty assertion in ``test_activate_device_honours_effective_bridge_suffix``** — the test's comment promised "verify the suffix was applied" but didn't actually assert anything. Added the explicit ``captured["device_name"] == "Kitchen @ Home"`` check so the suffix wiring is properly regression-tested.
- **Default-player-name inconsistency between startup and online activation** — when a ``BLUETOOTH_DEVICES`` entry omitted ``player_name``, the startup path defaulted to ``Sendspin-<hostname>`` (or ``$SENDSPIN_NAME`` / caller-override), but online activation hardcoded ``"Sendspin"``.  The client would rename itself on the next bridge restart, breaking the MA/UI identity mapping for that device.  ``DeviceActivationContext`` now carries ``default_player_name`` captured at startup, and ``_apply_start_client`` uses it — so live-add and restart produce the same name.
- **``PairingAgent.RequestPasskey`` ignored the configured PIN** — method used to return a hardcoded ``0`` and never mark ``pin_attempted``.  The legacy bluetoothctl path already handled both "enter pin code" and "enter passkey" prompts by writing the configured PIN, so devices that drove ``RequestPasskey`` instead of ``RequestPinCode`` failed under the native agent where the legacy path succeeded.  Agent now parses ``self.pin`` as an int, validates the 0–999999 range BlueZ requires, and returns it (or falls back to ``0`` with a warning if the PIN is non-numeric / out of range).  ``pin_attempted`` is marked either way so ``_run_standalone_pair_inner``'s popular-PIN retry loop still kicks in.
- **Race in ``PairingAgent.__enter__`` error path** — when ``_register()`` raised, ``__enter__`` called ``_force_stop()`` which ran ``loop.stop()`` while the agent thread was already inside its ``finally`` running ``loop.run_until_complete(_unregister())``.  The stop interrupted the cleanup with "Event loop stopped before Future completed", leaking the SystemBus connection and the exported agent object.  Now ``_force_stop`` only calls ``loop.stop()`` while the thread is in ``run_forever()`` (tracked via a new ``_running_forever`` flag), and the ``__enter__`` error path waits on ``self._thread.join()`` to let cleanup finish naturally instead of forcing a stop.
- **Read-modify-write race on the active-clients registry** — ``_apply_start_client`` snapshotted ``state.get_clients_snapshot()`` then ``state.set_clients([*snapshot, new])``.  Two parallel ``POST /api/config`` request threads (Waitress runs ``WEB_THREADS=8`` by default) could each diff a different new device and clobber each other's append.  Replaced with a new ``services.device_registry.mutate_active_clients(fn)`` that takes the registry lock and runs the mutator atomically.  ``rollback`` paths use the same primitive — atomic remove-by-identity instead of overwriting with a stale snapshot.
- **Cross-request duplicate guard** — even with the atomic mutate, two parallel saves could both target the same MAC.  The mutator now also checks for an existing client with the same MAC inside the lock and drops the just-built duplicate so the registry never holds two clients fighting for one adapter.  The dropped attempt skips ``client.run()`` scheduling so the daemon-spawn race is avoided too.
- **Adapter alias swap on multi-adapter hosts** (#193) — the ``GET /api/bt/adapters`` endpoint pieced together ``bluetoothctl select <MAC>; show`` per adapter and grabbed the **first** ``Alias:`` line it found in the combined stdout.  In piped-stdin mode ``bluetoothctl`` interleaves the **default** controller's info ahead of the freshly-selected block, so the parser surfaced the wrong controller's alias for every non-default adapter.  Two-adapter systems (e.g. Pi built-in BT + USB BT500 stick) saw the alias of one adapter shown next to the MAC of the other. Replaced with the explicit ``show <MAC>`` form via the new ``services.bluetooth.get_adapter_alias`` helper — one targeted bluetoothctl invocation per MAC, no ``select``, no default-vs- selected ambiguity.
- **``hciN`` labels track BlueZ list order, not the kernel** (#193) — ``api_bt_adapters`` previously labelled adapters as ``f"hci{enumerate-index}"`` against the order returned by ``bluetoothctl list``.  That order is BlueZ's registration order and disagrees with the kernel ``hciN`` numbering when adapters hot-plug (very visible after attaching a USB stick to a Pi that has built-in BT). New ``services.bluetooth.resolve_hci_for_mac`` reads ``/sys/class/bluetooth/hciN/address`` (the canonical kernel mapping BlueZ honours) and returns the real ``hciN`` per MAC.  Endpoint uses it; falls back to the synthetic index label only when sysfs isn't mounted (non-Linux dev box, container without ``/sys``).
- **HA addon: ``Disable PA rescue-streams`` toggle silently reset on every restart** (user report).  ``routes.api_config._sync_ha_options`` POSTs ``disable_pa_rescue_streams`` to Supervisor on every config save, but the option was missing from all three ``ha-addon*/config.yaml`` schemas.  Supervisor strips unknown options, so on the next addon restart ``scripts/translate_ha_config.py`` read the missing key as ``False`` and the bridge re-enabled ``module-rescue-streams``.  Added the option (default ``false``) and its schema type (``bool?``) to ``ha-addon/``, ``ha-addon-rc/``, and ``ha-addon-beta/`` ``config.yaml``.
- **MA shows bridge players as muted even though audio is playing** (user-report on the HA community thread).  The daemon mutes its PulseAudio sink during startup to hide format-probe and routing glitches (``services/daemon_process.py:685``).  MA's first ``volume_controller.get_state()`` poll happens during that ~15-second window, reads ``(100, True)``, and records ``player.volume_muted=True`` in its state.  When the startup-unmute watcher later releases the PA sink mute, the bridge's local ``status["muted"]`` flag is — and always was — ``False``, so the existing post-spawn unmute sync short-circuited at "already in sync" and never pushed the unmute back to MA.  Result: HA's MA UI kept the volume slider greyed out and the player labelled muted forever (until the user manually clicked Unmute), while audio continued playing normally. Fix: ``_sync_unmute_to_ma`` now accepts ``force=True``.  The post-spawn caller in ``_read_subprocess_output`` passes it because it knows the local ``status["muted"]`` doesn't reflect MA's view at that point (MA polled while we were startup-muted; we never intended to be muted ourselves).  The non-force code path keeps the original safety guard against double-unmuting after explicit user mute (#155).
- ``CHANGELOG.md`` rc.9 section dated ``2026-04-24`` while rc.8 was dated ``2026-04-25`` — corrected to ``2026-04-25``.

### Scope guard
- Online activation covers the **add-device** case only. Re-enabling a previously-disabled device, changing the adapter on an existing one, and all other edits that already had hot/warm paths keep the paths they had before.
- Further BlueZ-agent work (UI passkey modal, per-device capability override, full D-Bus pair pipeline replacing ``bluetoothctl``, LE Audio) is tracked in ``ROADMAP.bluez-agent.md`` for 2.63+.

### Tests
- ``tests/test_pairing_agent.py`` — capability validation, PIN plumbing, ``RequestConfirmation`` / ``Cancel`` state capture, full register → request_default_agent → unregister lifecycle against a mocked ``MessageBus``, and ``__enter__`` error propagation when SystemBus connect fails.
- ``tests/test_config_validation.py`` — additional case pinning the per-index ``BLUETOOTH_DEVICES[N].mac`` field path for 3+ duplicate MACs so the UI's conflict-row highlighter keeps parsing backend errors correctly as the validator evolves.
- ``tests/test_device_activation.py`` (10 cases) — factory covers BT-manager wiring, sink-monitor callback, missing-MAC/disabled- adapter degradation, volume restore, explicit vs fallback listen port, effective-bridge suffix, released-state restore, keepalive clamping, and context immutability.
- ``tests/test_reconfig_orchestrator_start_client.py`` (8 cases) — registry append + run-task schedule, fallback to ``restart_required`` when context or loop absent, factory-exception error surface, MAC idempotency guard for already-active clients, **live re-enable of a released client and error surfacing when the reclaim call fails**, and registry rollback when the scheduled ``run()`` exits with an exception.
- ``tests/test_reconfig_orchestrator_start_client.py`` — three-device ``apply()`` call appends all three (regression for multi-device data-loss) and ``device_index`` from payload overrides the live registry length.
- ``tests/test_config_diff.py`` — ``device_index`` is attached to START_CLIENT payload; reflects position in ``BLUETOOTH_DEVICES`` even when disabled devices precede the added one.
- ``tests/test_pairing_agent.py`` — ``RequestPasskey`` marks the attempt and still falls back cleanly on an invalid (non-numeric) PIN.
- ``tests/test_reconfig_orchestrator_start_client.py`` — ``_apply_start_client`` falls through to ``context.default_player_name`` (not a hardcoded ``"Sendspin"``) when the device payload has no ``player_name``.
- ``tests/test_reconfig_orchestrator_start_client.py`` — concurrent peer-request append wins; our duplicate is dropped inside the atomic mutate and ``client.run()`` is not scheduled.
- Existing tests refactored onto a shared ``_patch_registry`` helper so the live-list assertions exercise the new ``mutate_active_clients`` path.
- the endpoint labels adapters by their kernel ``hciN`` even when ``bluetoothctl list`` returns the USB stick first,
- each adapter's alias is the alias of its actual MAC (not the default controller's), and
- the bluetoothctl input is the explicit ``show <MAC>\n`` form — never ``select <MAC>; show``.
- every key ``_sync_ha_options`` POSTs is present in both ``options:`` defaults and the ``schema:`` block, so the same kind of silent-reset regression can't slip in again,
- intentionally-unmapped keys (``auth_enabled`` — HA mode hardcodes auth on, no round-trip) stay out of the schema, with the exemption list documented in-test for review.

### Refactor
- ``scripts/translate_ha_config.py:_mac_to_hci`` is now a thin wrapper around ``services.bluetooth.resolve_hci_for_mac`` so HA-addon config translation and the live adapter endpoint share the same sysfs walker (DRY).

### Removed
- ``Route volume through MA`` and ``Route mute through MA`` toggles in the General settings card.  Their underlying config keys ``VOLUME_VIA_MA`` and ``MUTE_VIA_MA`` are dropped from ``config.py`` defaults, removed from the Supervisor options sync (``ha-addon*/config.yaml`` no longer carry ``volume_via_ma``), and added to the diff-config IGNORED set so old ``config.json`` files carrying them don't trigger spurious reconfig actions on save.
- ``routes.api._set_volume_via_ma`` / ``_set_mute_via_ma`` proxy helpers and the ``force_local`` request flag (no longer needed — the local pactl path is always taken).
- ``routes.api_config.get_volume_via_ma`` / ``get_mute_via_ma`` and the cached module-level ``_volume_via_ma`` / ``_mute_via_ma`` globals.
- ``services.config_diff._GLOBAL_BROADCAST_FIELDS`` no longer lists the two keys.
- ``static/app.js`` ``_isMaConfigured`` / ``_refreshMaDependentToggles`` helpers and the ``data-ma-dependent`` row machinery added in rc.6 — the toggles they greyed out are gone.
- ``.config-setting-row--inactive`` CSS rule (sole user gone).
- ``tests/test_volume_routing.py`` (147 LoC dedicated to the removed proxy paths).
- **Sendspin artwork binary-frame relay**.  ``BridgeDaemon`` no longer monkey-patches the sendspin client's ``_handle_binary_message`` to intercept ``ArtworkFrame`` payloads (``_patch_artwork_handler``, ``_on_artwork_frame``, ``Roles.ARTWORK`` advertisement, ``ArtworkChannel`` / ``ClientHelloArtworkSupport`` imports, ``base64`` import).  The web UI already uses MA's ``image_url`` via the HMAC-signed ``/api/ma/artwork`` proxy, so this ~80 LoC of fragile monkey-patched code never reached the user.
- **Legacy sendspin <5.5.0 fallback** in ``BridgeDaemon``.  Removed ``_has_upstream_volume_controller`` / ``_sync_bt_sink_volume`` manual ``aset_sink_volume`` path, the ``on_volume_save`` callback parameter, and the ``_background_tasks`` book-keeping set.  The pinned sendspin always provides ``PulseVolumeController.set_state``, so ``_handle_server_command`` only mirrors the value into ``bridge_status`` and notifies SSE listeners.
- **Legacy ``use_hardware_volume`` filter** in ``daemon_process``. ``DaemonArgs`` always accepts ``volume_controller`` on sendspin 7.0.0; the kwarg-based fallback the bridge used to keep when ``volume_controller`` wasn't supported is gone.  The generic ``_filter_supported_daemon_args_kwargs`` helper still drops any unknown keys (kept tested by ``test_daemon_process.py``), so forward-compat with future sendspin signatures is unchanged.
- ``daemon._sync_bt_sink_volume(vol)`` call from the IPC ``set_volume`` handler in ``services/daemon_process.py:_read_commands`` (the method no longer exists).  PulseVolumeController already drives the actual sink volume from inside sendspin.
- Removed test classes ``TestArtworkCallback``, ``TestArtworkMonkeyPatch`` and ``TestUpstreamVolumeController`` from ``tests/test_bridge_daemon_features.py`` (covered code is gone). ``TestClientHelloRoles`` renamed to ``test_create_client_advertises_only_supported_roles`` and now asserts that neither ``visualizer_support`` nor ``artwork_support`` kwargs are passed.

### Removed (Dockerfile runtime stage)
- ``/usr/local/lib/python3.12/site-packages/pip`` and ``/usr/local/bin/pip*`` (6.6 MB).  The builder stage strips pip from ``/install``, but the runtime ``python:3.12-slim`` base ships its own pip in ``/usr/local`` which the ``COPY --from=builder`` merges over without removing — leftover pip then survived into the final image.
- ``/usr/lib/udev/hwdb.bin`` and ``/usr/lib/udev/hwdb.d`` (22 MB). No ``udevd`` runs inside the container — BlueZ and PulseAudio consume udev events from the host via D-Bus, so the in-container hardware database is never queried.
- ``/usr/lib/systemd`` (5.6 MB).  s6-overlay handles PID 1 / signal forwarding; systemd unit files and helpers are unreachable.
- ``/usr/share/doc/*``, ``/usr/share/man/*``, ``/usr/share/info/*`` (~4.4 MB).  Standard slim-image practice — package documentation pulled in by apt-installed runtime deps has no consumer.
- ``pulsectl/tests``, ``qrcode/tests``, ``numpy/doc`` inside ``site-packages`` (~80 KB).  Test suites and module docs from installed wheels.

## [2.61.0] - 2026-04-22
Promotes the 2.61.0-rc line to stable. No code changes beyond the
version string — this release is `2.61.0-rc.7` made official. The line
as a whole covers BlueZ 5.86 pair/connect hardening, opt-in adapter
recovery, scan/pair UX improvements, and a new experimental-toggle
visual treatment in the web UI.

### Highlights
- **BlueZ 5.86 A2DP dual-role hardening** — explicit `ConnectProfile(A2DP_SINK_UUID)` right after pair succeeds (bluez/bluez#1922 workaround).
- **Opt-in adapter auto-recovery ladder** — new `EXPERIMENTAL_ADAPTER_AUTO_RECOVERY` flag runs mgmt reset → rfkill → USB rebind via [`bluetooth-auto-recovery`](https://github.com/bluetooth-devices/bluetooth-auto-recovery) when reconnects hit `BT_MAX_RECONNECT_FAILS`. Per-adapter 60 s cooldown. Settings UI toggle included.
- **Popular-PIN retry for legacy BT pairing** — `POST /api/bt/pair_new` now re-runs with `0000, 1234, 1111, 8888, 1212, 9999` on `AuthenticationFailed`.
- **Clearer pair-failure logs** — rejected PIN annotated in error messages via a new `describe_pair_failure()` helper.
- **BR/EDR-only scan during pairing** — `scan bredr` replaces `scan on` at all five pair/scan sites (bluez/bluez#826).
- **Stale BlueZ device cache cleared on remove** — `bt_remove_device` now deletes `/var/lib/bluetooth/<adapter>/cache/<device>` to prevent `Protocol not available` on re-pair.
- **Experimental sink-recovery flags + UI wiring** — `EXPERIMENTAL_A2DP_SINK_RECOVERY_DANCE`, `EXPERIMENTAL_PA_MODULE_RELOAD`, `EXPERIMENTAL_PAIR_JUST_WORKS`, plus scan-modal toggle for the NoInputNoOutput pair agent (`no_input_no_output_agent` per-request override on `/api/bt/pair_new`).
- **Event-driven standalone pair** — `pair <mac>` fires on `[NEW] Device` instead of a fixed 12 s sleep (issue #168). Full stdout in debug log on FAIL.
- **Tri-state `_dbus_wait_services_resolved`** — `True` / `False` / `None` (can't check), with corrected `wait_with_cancel` contract handling.
- **Post-pair audio-profile sanity check** — surfaces `last_error = "no_audio_profiles_advertised"` when a freshly paired device advertises no audio UUIDs.
- **Scan-filter drop reasons** — machine-readable `reason` labels on dropped scan results; telemetry aggregated for support triage.
- **`cycle_card_profile` helper** — forces PA to re-publish a missing sink without kicking other active BT streams (milder than the PA module reload).
- **Red visual treatment for experimental UI toggles** — `data-experimental` rows now render with red tint + "EXPERIMENTAL" text badge so unsupported/volatile toggles are distinguishable from merely unsaved settings.
- **Docker build hygiene** — `.dockerignore` trims the UI dev tree, `__pycache__`, and dev screenshots from the build context; `Dockerfile` narrows the scripts copy to the three runtime helpers. See the `2.61.0-rc.1` through `2.61.0-rc.7` entries below for per-change detail.

### Added
- **`EXPERIMENTAL_A2DP_SINK_RECOVERY_DANCE`** — opt-in flag gating the disconnect→2 s wait→reconnect dance in `BluetoothManager` when no sink appears after a successful connect. Previously unconditional; the dance helps on some headless PipeWire/BlueZ 5.86 setups but hurts others (see forum #78, related to #174), so it's now opt-in.
- **`EXPERIMENTAL_PA_MODULE_RELOAD`** — opt-in flag gating the last-resort `pactl unload-module / load-module module-bluez5-discover` escalation when `bluez_card.*` fails to register. Disruptive (drops every other active BT sink), globally throttled to once per 60 s across the bridge, and now serialized so two concurrent callers can never run the reload back-to-back.
- **`EXPERIMENTAL_PAIR_JUST_WORKS`** — opt-in flag (issue #168) that registers bluetoothctl's agent as `NoInputNoOutput` so Secure Simple Pairing runs Just-Works (no passkey exchange). Workaround for audio sinks that cancel authentication under the default `KeyboardDisplay` agent. Read via `load_config()` on every pair attempt — no restart.
- **Post-pair audio-profile sanity check** — if a freshly paired device advertises no audio UUIDs (`A2DP`, `HFP`, `Headset`), the bridge now surfaces `last_error = "no_audio_profiles_advertised"` on device status so the UI can show a targeted banner instead of a generic sink-not-found error. Backed by new `bt_dbus._dbus_get_device_uuids` and `AUDIO_SINK_UUIDS` constant.
- **Scan-filter drop reasons** — `_classify_audio_capability` in `routes/api_bt.py` now returns a machine-readable `reason` label (`audio_class_of_device` / `non_audio_class_of_device` / `audio_uuid` / `no_audio_class_no_uuid` / `no_class_info_defaults_audio`). Scan telemetry aggregates the drop reasons so support can answer "why doesn't my speaker show up" without guessing.
- **`services.pulse.cycle_card_profile` / `acycle_card_profile`** — helper that cycles `bluez_card.*` `off → a2dp_sink` to force PA to re-publish a missing sink without kicking other active BT streams. Milder than the module reload, no flag needed.
- **Scan-modal toggle for the NoInputNoOutput pair agent** — the `EXPERIMENTAL_PAIR_JUST_WORKS` config flag shipped in rc.1 with full config/schema/diff support, but the UI had no control for it, so users had to hand-edit `config.json` or `options.json` to try Just-Works SSP pairing. A new "NoInputNoOutput pair agent (experimental)" switch now appears in the scan-modal toolbar next to "Pause other speakers on same adapter", guarded by "Show experimental features". Because registering the BlueZ agent is a per-pair runtime decision (not a persisted setting), it lives with scan/pair context rather than under Settings and takes effect on the next pair attempt only. The toggle is only included in the `pair_new` POST body when the user explicitly ticks it — an unchecked toggle falls through to the persisted `EXPERIMENTAL_PAIR_JUST_WORKS` config key, which remains a usable fallback for hand-edited `config.json` / `options.json`.
- **`no_input_no_output_agent` per-request override in `POST /api/bt/pair_new`** — the scan-modal toggle sends this field on the pair request; when present, it wins over the persisted `EXPERIMENTAL_PAIR_JUST_WORKS` config key. The server accepts only JSON booleans here — non-bool payloads (e.g. the string `"false"`) are ignored rather than being coerced via `bool()`, so they fall through to the config key instead of silently forcing NoInputNoOutput.
- **Popular-PIN retry for legacy BT pairing** — when a BT 2.x device asks for a numeric PIN and rejects the bridge's default `0000` with `AuthenticationFailed`, the standalone pair flow (`POST /api/bt/pair_new`) now re-runs with the next popular PIN (`0000, 1234, 1111, 8888, 1212, 9999`) before giving up. Non-PIN failures (connection errors, timeouts) still stop the loop immediately — retrying against an unreachable device wasted ~20s per attempt. The list is intentionally short: each extra attempt adds a BlueZ auth-fail timeout to total pair time.
- **Experimental adapter auto-recovery ladder (opt-in)** — new `EXPERIMENTAL_ADAPTER_AUTO_RECOVERY` flag (default off). When the reconnect loop hits `BT_MAX_RECONNECT_FAILS` consecutive failures and the flag is on, the bridge now runs the [`bluetooth-auto-recovery`](https://github.com/bluetooth-devices/bluetooth-auto-recovery) ladder (mgmt reset → rfkill unblock → USB unbind/rebind) on the adapter as a last-ditch before auto-releasing BT management. If recovery succeeds, management stays enabled and the reconnect loop continues. A per-adapter 60 s cooldown prevents thrashing when multiple devices on the same controller hit the threshold together. Requires `CAP_NET_ADMIN`, `/dev/rfkill`, and `/sys/bus/usb` access (Docker privileged or matching capabilities) — the USB step briefly disconnects every device on that controller, hence opt-in.
- **UI toggle for `EXPERIMENTAL_ADAPTER_AUTO_RECOVERY`** — the flag added in rc.5 was only settable by hand-editing `config.json`. The Settings tab now exposes it as a standard experimental row (gated behind the "Show experimental features" master switch) with the full recovery-ladder description in its tooltip.

### Fixed
- **#168 — standalone pair unreliable on slow SSP speakers** — three improvements to `_run_standalone_pair_inner`:
- **Event-driven pair trigger**: `pair <mac>` fires as soon as `[NEW] Device <mac>` shows up on scan (typical 1–3 s), replacing the fixed 12 s sleep so the peer is still accepting when `pair` lands. Falls back to the hard cap if the device never advertises.
- **Full stdout on FAIL** in debug log (was `out[-800:]`, which routinely cut off the passkey/agent prompt needed to diagnose).
- Optional Just-Works SSP agent (see Added).
- **`_dbus_wait_services_resolved` pre-audio gate** — polls BlueZ `Device1.ServicesResolved` (≤10 s) after `Connect()` returns, so downstream profile/sink work doesn't race an uninitialized Device1. Tri-state return (`True` / `False` / `None`): `None` means "could not check" (dbus-python missing or no device path) and the caller skips the misleading "did not reach True within 10s" warning.
- **`areload_bluez5_discover_module` — asyncio.CancelledError** propagation: the helper now catches `OSError` only, so task cancellation unwinds cleanly on shutdown/restart (previously suppressed alongside OSError).
- **`areload_bluez5_discover_module` — cooldown burn on failure**: `_LAST_BLUEZ5_RELOAD_TS` is now written only after a full successful `unload-module` + `load-module`. Trivial failures (pactl unavailable, non-zero rc, module not loaded) no longer block a later healthy attempt.
- **`areload_bluez5_discover_module` — concurrent caller race**: added `_BLUEZ5_RELOAD_IN_PROGRESS` flag under the existing `threading.Lock` + `try/finally` so two concurrent callers can't both pass the cooldown check and run the reload back-to-back.
- **`_dbus_wait_services_resolved` wait_with_cancel contract** (03c4d8a0): the helper now treats `wait_with_cancel` returning `True` as "waited uninterrupted" and keeps polling, matching `BluetoothManager._wait_with_cancel`'s convention. Previously the contract was inverted and the helper exited after the first non-True property read.
- **`__pycache__` no longer leaks into the image** — `/app/routes/`, `/app/services/`, and `/app/scripts/` previously shipped stale bytecode from the developer's local interpreter runs. Addressed via the `.dockerignore` additions above.
- **Stale BlueZ device cache cleared on remove** — after `bluetoothctl remove`, `bt_remove_device` now also deletes `/var/lib/bluetooth/<adapter>/cache/<device>` when an adapter MAC is known. BlueZ leaves stale `ServiceRecords` / `Endpoints` entries in that file, which on re-pair surface as `org.bluez.Error.Failed — Protocol not available` on A2DP sinks (bluez/bluez#191, #348, #698). Silent if the file is absent; cleanup only runs when the adapter is known to avoid walking the BlueZ tree blindly.

### Changed
- `_cycle_card_profile_for_mac` docstring now states True only when the full off → `a2dp_sink` cycle (including the final switch) completes successfully.
- **Docker build context trimmed** — `.dockerignore` now excludes the `ui/` dev UI source (215 MB of `node_modules`), `sendspin-cli/`, `rnd/`, every `__pycache__/`, `*.pyc`/`*.pyo`, the usual linter/test caches, and the dev-screenshot PNG families that weren't already covered (`stats-*`, `ru-*`, `ghpages-*`, `social-*`, `landing-*`, `config-*`, `mobile-nav-*`). Fresh CI runners no longer pay to ship the UI dev tree into the builder.
- **Image payload narrowed** — `Dockerfile` replaces the blanket `COPY scripts/ scripts/` with an explicit list of the three scripts that actually run inside the container: `translate_ha_config.py` (called by `entrypoint.sh` in HA addon mode) and `check_sendspin_compat.py` / `check_container_runtime.py` (invoked by `release.yml` post-build smoke tests). Eight dev-only scripts (`rpi-*.sh`, `proxmox-vm-*.sh`, `generate_ha_addon_variants.py`, `release_notes.py`, `translate_landing.py`) are no longer packaged.
- **Clearer pairing-failure logs** — both the scan-modal pair flow and the long-running reconnect pair flow now annotate the failure log with the rejected PIN when the device auto-prompted for one and `AuthenticationFailed` was seen (`… — device rejected PIN 0000`). A new `describe_pair_failure()` helper centralises the rule so operators see the root cause without grepping for `AuthenticationFailed`. Non-auth failures are logged verbatim as before.
- **Scan narrowed to BR/EDR during pairing** — `bluetoothctl scan on` replaced with `scan bredr` at all five pair/scan sites (reset & reconnect, standalone pair, background BT scan, runtime pair-device loop). Excluding LE-only advertisers keeps the scan window responsive on adapters shared with BLE traffic and avoids interleaved BR/EDR discovery delays seen on BlueZ 5.85 (bluez/bluez#826). Safe on bluetoothctl ≥ 5.65.
- **Explicit A2DP Sink profile request right after pair succeeds** — `pair_device` now issues an explicit `org.bluez.Device1.ConnectProfile(A2DP_SINK_UUID)` via D-Bus immediately after bluetoothctl reports `Pairing successful`, before returning to the connect loop. On BlueZ 5.86 the generic `Connect()` that follows can auto-negotiate the wrong profile under the dual-role regression (bluez/bluez#1922), leaving the device bonded but with no A2DP sink published. Calling ConnectProfile while the device is still fresh from pair narrows that window — on a healthy stack an `org.bluez.Error.AlreadyConnected` response from the underlying D-Bus call is treated as benign, so the helper is effectively a cheap no-op. Best-effort: if the D-Bus call fails, the pair result is still reported as success and `_connect_device_inner` will retry the same hint after its own `Connect()`.
- **Red visual treatment for experimental toggles** — rows marked `data-experimental` (both `.config-setting-row` in Settings and `.bt-scan-toggle` in the scan modal) now render with a red tinted background, red inset border, and an "EXPERIMENTAL" badge in the top-right corner. Mirrors the amber dirty-row pattern but uses red so unsupported/volatile toggles are distinguishable from merely unsaved settings; the text badge keeps the signal legible for colour-blind and high-contrast users.

### Tests
- `tests/test_ui_experimental_toggles.py` — regression coverage for the Settings-page experimental toggles (A2DP sink-recovery dance, PA module reload) **and** the scan-modal NoInputNoOutput pair-agent toggle: asserts template checkboxes exist under the right `data-experimental` container, asserts the Settings toggles are wired into `buildConfig` and populate-on-load, and asserts the scan-modal toggle is passed as `no_input_no_output_agent` in the `pair_new` request body only when the checkbox is ticked (i.e. not baked into the body literal unconditionally) and is never persisted via `buildConfig`. Would have caught the rc.1 omission immediately.
- `tests/test_api_endpoints.py` — five new tests covering the per-request override precedence (override beats config both ways), endpoint forwarding of the new body field, `None`-fallback when the field is omitted, and strict bool validation (non-bool payloads do not get coerced).

## [2.60.5-rc.1] - 2026-04-21

Small UX follow-up to v2.60.3: the opt-in pair-time adapter quiesce checkbox is
now hidden by default behind the experimental-features toggle, since the feature
only helps a narrow corner case (single-adapter + BlueZ 5.78–5.86 regression).

### Changed
- **Pair-time adapter quiesce is now gated behind "Show experimental features"** —
  the "Pause other speakers on same adapter" checkbox in the Bluetooth scan modal
  is hidden by default and only appears when the experimental-features toggle in
  General settings is enabled. No change to the underlying pair flow or API — the
  `quiesce_adapter` flag on `POST /api/bt/pair_new` and `/api/bt/pair` continues
  to work unchanged.

## [2.60.4] - 2026-04-21

Dependency bump — pulls in `aiosendspin` 5.1.1 upstream bugfixes. No bridge
behaviour changes.

### Changed
- **`aiosendspin[server]` 5.1.0 → 5.1.1** — upstream patch release. Relevant
  fixes for this bridge:
  - Audio stutter when the player format requires resampling
    ([aiosendspin#219](https://github.com/Sendspin/aiosendspin/pull/219)) —
    matters whenever a BT sink's native rate doesn't match the source.
  - Timestamp drift after extended playback
    ([aiosendspin#217](https://github.com/Sendspin/aiosendspin/pull/217)) —
    matters for multi-hour streaming sessions; helps keep DAC-anchored sync stable.
  - Avoid spurious reconnect when mDNS re-advertises the same endpoint
    ([aiosendspin#216](https://github.com/Sendspin/aiosendspin/pull/216)) —
    reduces churn under `SENDSPIN_SERVER=auto`.

## [2.60.3] - 2026-04-21

Opt-in pair-time adapter quiesce for single-adapter multi-speaker setups.
Follow-up to v2.60.2: addresses the failure mode where the second speaker
on the same adapter never makes it into BlueZ at all (issue #168), which
the v2.60.2 post-`Connect()` workarounds cannot rescue because they only
fire after a successful connect.

### Added
- **#168 — optional pair-time adapter quiesce** — new opt-in "Pause other
  speakers on same adapter" checkbox in the Bluetooth scan modal. When ticked,
  the bridge temporarily pauses reconnect and disconnects every active peer
  sharing the target BT adapter for the duration of the pair operation, then
  restores them automatically (bonds preserved — no unpair). Helps on
  single-adapter setups where a second speaker refuses to pair while the first
  is holding an active A2DP ACL (BlueZ 5.78–5.86 multi-A2DP/legacy-pair
  regression band, Realtek adapter exclusivity quirks). Checkbox is always
  unticked by default — strict opt-in, default pair flow unchanged.

## [2.60.2] - 2026-04-20

Targeted fix for the BlueZ 5.86 dual-role A2DP Sink regression surfaced in #166
(HMDX Jam, IKEA Kallsup and similar smart/TWS/speakerphone devices pair on
HAOS hosts running the regressed BlueZ but never expose a `bluez_card` /
`bluez_sink`, and the link drops ~30 s later). Root cause is tracked upstream
as [bluez/bluez#1922](https://github.com/bluez/bluez/issues/1922) and fixed by
commit `066a164` shipped in BlueZ 5.87 / back-ported to 5.86-4.1.

### Fixed
- **#166 — dual-role speakers pair but no audio sink appears (BlueZ 5.86
  regression)** — `BluetoothManager._connect_device_inner` now issues two
  bridge-side workarounds on every successful connect:
  1. After the generic `Connect()` returns, it explicitly calls
     `Device1.ConnectProfile(A2DP_SINK_UUID)` via the new
     `bt_dbus._dbus_connect_profile` helper so BlueZ is forced to offer the
     sink profile. Cheap no-op on a healthy stack (returns
     `org.bluez.Error.AlreadyConnected`).
  2. If no sink appears after the normal sink-discovery retry loop,
     `_a2dp_recovery_dance` performs one `disconnect → 2 s wait → reconnect`
     cycle; users report the second `Connect()` often registers the profile
     correctly. A per-connect-cycle credit (`_a2dp_dance_remaining = 1`)
     prevents loops.

### Added
- **Startup diagnostics versions** — `entrypoint.sh` now captures and prints
  `Kernel`, `Python`, `BlueZ`, and `Audio Srv` versions in the pre-launch
  diagnostics banner so future bug reports carry these in the first screenshot.
- **Troubleshooting docs (EN + RU)** — new "Speaker pairs but no audio sink
  appears (BlueZ 5.86 regression)" section documents the regression, the
  auto-applied workarounds, and two host-level fallbacks when the bridge-side
  fallbacks are not enough: `DisablePlugins=hfp,hsp` in
  `/etc/bluetooth/main.conf`, and swapping an affected Intel AX200/AX210
  controller for a CSR8510 / Realtek USB dongle.

## [2.60.1] - 2026-04-19

Stable release rolling up the 2.60.0-rc.1 line (on-line config apply, PR #164,
fixes #161) together with a targeted fix for the standalone pair flow surfaced
in #162. Headline themes:

- **On-line config apply** — saving device and global settings from the web UI
  no longer forces a full bridge restart for most fields, so a single delay
  tweak or idle-mode change costs ~0 s of audio interruption instead of the
  8–15 s a cold start used to take.
- **Standalone pair reliability** — the UI's Add+Pair flow now handles legacy
  BT 2.x devices (`LegacyPairing: yes`, e.g. HMDX JAM) and tears down stale
  agent objects before re-pairing so the next attempt actually has an
  authentication agent.
- **Auto-pair reconnect reliability** — the per-device monitor now applies the
  same stale-agent + legacy-PIN handling, and breaks out of the
  `BlueZ has no current device object` reconnect loop (KALLSUP-class) by
  purging the stale BlueZ entry after several consecutive unknown-state
  attempts so the next cycle can escalate to a full re-pair.

### Fixed
- **#162 — `Failed to register agent object` on consecutive pair attempts** —
  `routes/api_bt.py:_run_standalone_pair` now runs `agent off` as part of the
  cleanup phase before the next pair attempt. Without this, an agent object
  lingering on the system bus from a previous bluetoothctl session (or from
  HA Core's own Bluetooth integration) caused `agent on` to fail and produced
  `org.bluez.Error.ConnectionAttemptFailed` on the subsequent `pair` call.
- **#162 — Legacy PIN prompt hangs to timeout** — `_run_standalone_pair` now
  auto-answers `0000` to `Enter PIN code:` / `Enter passkey:` prompts in
  addition to the existing SSP `Confirm passkey` handling. Recovers BT 2.x
  audio sinks (HMDX JAM, IKEA KALLSUP-class) which would otherwise block the
  flow until the 15 s wait deadline.
- **#162 — Auto-pair reconnect path mirrors the standalone fixes** —
  `BluetoothManager.pair_device` now performs the same `agent off` +
  `remove {mac}` cleanup before its bluetoothctl session and auto-answers
  legacy `Enter PIN code:` / `Enter passkey:` prompts with `0000`. Brings the
  per-device monitor's auto-pair flow to parity with the UI Add+Pair flow.
- **#162 — `BlueZ has no current device object` reconnect loop** —
  `BluetoothManager.connect_device` now tracks consecutive failures where
  `is_device_paired()` returns `None` (BlueZ cache is missing the device).
  After three such attempts it forces `bluetoothctl remove {mac}` to clear
  the stale entry and surfaces an actionable `last_error` so the next
  reconnect cycle can escalate to `pair_device` instead of looping
  `Failed to connect (not connected after 5 status checks)` indefinitely.

### Changed
- **`static_delay_ms` default for new devices is now 300 ms** —
  `static/app.js:addBtDeviceRow` pre-fills the delay field with `300` when a
  device is added via the manual "Add device" button, the scan modal, or the
  paired-device list. Existing saved configs are not touched: only rows that
  arrive without an explicit `static_delay_ms` get the new default. Reflects
  field reports that 300 ms gives noticeably better A/V sync on Ubuntu +
  PipeWire two-speaker setups than the previous `0` baseline. The dirty-tracking
  baseline in `_defaultBtDeviceDirtyFields` is updated to match so freshly
  added rows aren't flagged dirty before the user touches them.

### Added
- **On-line config apply for `POST /api/config`** — saving changes in the web UI
  no longer requires a bridge restart for most fields. A new pure diff layer
  (`services/config_diff.py`) compares the previous and new config and emits an
  ordered list of `ReconfigAction`s classified as:
  - `HOT_APPLY` — applied in-place via IPC or parent-level field update for
    per-device fields `static_delay_ms`, `idle_mode`, `idle_disconnect_minutes`,
    `power_save_delay_minutes`, `keepalive_enabled`, `keepalive_interval`,
    `room_id`, `room_name`.
  - `WARM_RESTART` — single subprocess `stop_sendspin()` + `_start_sendspin_inner()`
    (~3–5 s silence on that speaker only) for `player_name`, `listen_port`,
    `listen_host`, `preferred_format`, `adapter`, `volume_controller`.
  - `GLOBAL_BROADCAST` — fan-out IPC for `LOG_LEVEL`, `VOLUME_VIA_MA`,
    `MUTE_VIA_MA`, `MA_API_URL`, `MA_API_TOKEN`, `HA_AREA_NAME_ASSIST_ENABLED`,
    `HA_ADAPTER_AREA_MAP`, `MA_AUTO_SILENT_AUTH`, `MA_WEBSOCKET_MONITOR`,
    `DUPLICATE_DEVICE_CHECK`.
  - `GLOBAL_RESTART` — warm-restart every running client for
    `SENDSPIN_SERVER`, `SENDSPIN_PORT`, `BRIDGE_NAME`, `PULSE_LATENCY_MSEC`,
    `PREFER_SBC_CODEC`, `BT_CHECK_INTERVAL`, `BT_MAX_RECONNECT_FAILS`,
    `BT_CHURN_THRESHOLD`, `BT_CHURN_WINDOW`, `DISABLE_PA_RESCUE_STREAMS`,
    `BASE_LISTEN_PORT`.
  - `RESTART_REQUIRED` — Flask-bound fields (`WEB_PORT`, `AUTH_*`,
    `SECRET_KEY`, `SESSION_TIMEOUT_HOURS`, brute-force limits, `TRUSTED_PROXIES`,
    `TZ`) still need a full bridge restart and are surfaced in the response
    so the UI can prompt.
- **`services/reconfig_orchestrator.py`** — dispatches the action list from the
  Flask request thread onto the asyncio loop via `run_coroutine_threadsafe`.
  Hot-apply waits synchronously (500 ms cap) so the HTTP response returns
  quickly; warm restarts are fire-and-forget.
- **`SendspinClient.apply_hot_config()` / `warm_restart()`** — parent-side
  orchestration methods. `warm_restart` flips `status.reloading=True` (exposed
  over SSE/`/api/status`) and preserves the bridge suffix (`" @ {bridge}"`) when
  `player_name` changes.
- **New daemon IPC command `set_static_delay_ms`** in
  `services/daemon_process.py` — delegates to the already-available
  `aiosendspin.client.set_static_delay_ms()` so the delay updates mid-stream
  without a subprocess restart. Fixes #161.
- **`reconfig` summary in save response** — `POST /api/config` now returns a
  `reconfig` object (`hot`, `warm_restarting`, `global_broadcast`,
  `global_restart`, `restart_required`, `bt_removed`, `errors`). The web UI
  renders a detailed toast (✓ applied, ↻ restarting, ⚠ restart required)
  instead of the blanket "Configuration saved — restart to apply" banner.
- **Tests** — `tests/test_config_diff.py` (29 cases covering per-field
  classification, ordering, and normalization) and
  `tests/test_reconfigure_client.py` (10 cases covering IPC envelopes, warm
  restart stop/start order, reloading flag cleanup on failure, and bridge
  suffix preservation on rename).

## [2.59.1] - 2026-04-18

Targeted fix for the AKG Y500 / BlueZ 5.82 A2DP profile regression (#159) where
a headset connects successfully but no `bluez_*` PulseAudio sink is ever
exposed — root cause is the card landing in `headset_head_unit` profile with
`a2dp_sink` never activating.

### Added
- **`pactl list cards` in diagnostics** — `services/pulse.py` gains
  `list_cards()` / `set_card_profile()` (pulsectl_asyncio fast-path +
  `pactl` subprocess fallback). `routes/api_status.py:/api/diagnostics`
  includes a new `cards` array (name, driver, active_profile, profiles)
  and the bugreport text gains a `--- PA CARDS ---` section so operators
  can see at a glance whether a BT card is stuck in the wrong profile.

### Fixed
- **Auto-switch BlueZ card to `a2dp_sink` on sink-discovery failure** —
  `bt_audio.configure_bluetooth_audio()` now, after the normal retry loop
  fails, checks `list_cards()` for a `bluez_card.{MAC}` entry with a
  non-a2dp active profile and `a2dp_sink` available, calls
  `set_card_profile(card, "a2dp_sink")`, waits one more cycle, and retries
  sink lookup. Recovers audio automatically for devices affected by the
  BlueZ 5.82/5.83 A2DP negotiation regression without requiring manual
  `pactl set-card-profile` intervention.

## [2.59.0] - 2026-04-17
Stable rollup of the rc.1 → rc.2 series. Headline themes: **operational
resilience** for PulseAudio and port-collision failure modes surfaced on
Raspberry Pi 4 / pipewire-pulse deployments, and a **CSP nonce-only
migration** completing the hardening tracked as a known issue in 2.58.0.

### Security
- **CSP `script-src` is nonce-only** — `'unsafe-inline'` dropped. Every inline `on*=` handler in Jinja templates and HTML strings produced by `static/app.js` migrated to a delegated dispatcher keyed on `data-action` / `data-arg`. Non-bubbling `<details>` toggle events handled via capture-phase listener to cover dynamically inserted DOM. Regression test scans shipped templates and `app.js` so future PRs can't reintroduce inline handlers.

### Added
- **`services/port_bind_probe.py`** — `is_port_available()` + `find_available_bind_port()` host-side TCP bind probe (SO_REUSEADDR only). `DEFAULT_MAX_ATTEMPTS=10`.
- **Port auto-shift on EADDRINUSE** — `SendspinClient._start_sendspin_inner` preflights the listen port before spawning the daemon subprocess; on collision auto-shifts within `DEFAULT_MAX_ATTEMPTS` and records `port_collision: True` + `active_listen_port` on device status. After 5 consecutive bind failures the restart loop halts (with an `lsof -i :<port>` hint); halt state auto-clears once the daemon is observed alive.
- **Preflight port-collision warning** at orchestrator startup (`bridge_orchestrator.py`).
- **EADDRINUSE stderr classifier** — `services/subprocess_stderr.py` detects `errno 98` / `address already in use` / `eaddrinuse` and extracts the port (1–65535) so the surfaced hint names the actual port.

### Fixed
- **#156 — SinkMonitor log flood**: `services/sink_monitor.py` now diagnoses the PA connection failure (`socket-missing` / `permission-denied` / `server-not-listening` / `protocol-error` / `unknown`) with an actionable hint on the first WARNING, demotes subsequent attempts to DEBUG, and self-disables after 3 consecutive initial failures so callers fall back to daemon-flag idle detection. Post-success transients use exponential backoff 5→10→20→40→60s. `start()` resets state so the monitor can be revived after the operator fixes PA.
- **#157 — daemon crash on port collision**: see "Port auto-shift" above.
- **`services/subprocess_stderr.py`** — `_PORT_NUMBER_RE` widened to `\d{1,5}` with an explicit `1..65535` range check so low-range ports (80, 443, …) appear in the `lsof -i :<port>` hint and out-of-range numbers fall back to the generic hint.
- **`sendspin_client.py`** — `DEFAULT_MAX_ATTEMPTS` imported from `services.port_bind_probe` and used for both the probe call and the error hint range so tuning the constant in one place keeps them in sync.

### Notes
- `find_available_bind_port()` is called with `host="0.0.0.0"` (wildcard) to match the daemon's actual bind behaviour — the subprocess receives only `listen_port` (no `listen_host`), so probing a specific interface would miss collisions on other interfaces.

## [2.58.0] - 2026-04-17
Stable rollup of the rc.1 → rc.5 series. Headline theme: **multi-adapter correctness** across every Bluetooth flow the UI exposes, plus a security-hardening pass on the MA auth surface.

### Security
- SSRF guard on all MA auth routes (`/api/ma/login`, `/api/ma/ha-auth-page`, `/api/ma/ha-silent-auth`, `/api/ma/ha-login`) via `services.url_safety.is_safe_external_url`; `SENDSPIN_STRICT_SSRF=1` opts into stricter loopback/RFC1918 rejection
- DNS-rebinding defence on outbound HTTP (`safe_urlopen` / `safe_build_opener` re-check `socket.getpeername()` after connect)
- XSS hardening on `/api/ma/ha-auth-page` — `ma_url` is `</` → `<\\/` escaped before inline-script injection
- MA-reported `ha_url` is re-validated through `is_safe_external_url` before the server-side OAuth exchange
- Session-bound MFA state — `/api/ma/ha-login` step 2 no longer trusts `ha_url`/`client_id`/`flow_id`/`state` from the request body; only `session["_ha_oauth"]` is authoritative
- Supervisor fallback is opt-in (`ALLOW_SUPERVISOR_FALLBACK=1`) and logs a `WARNING` with "does NOT verify MFA" on each use
- Logout hardened — `POST /logout` requires CSRF and does a full `session.clear()`; `GET /logout` returns 405 with a small HTML page
- X-Forwarded-For hardening — rate-limit client ID now uses the rightmost hop that is *not* a trusted proxy
- X-Frame-Options: SAMEORIGIN in standalone mode; HA-addon mode keeps it off for Ingress framing
- **SSRF guard on MA auth routes** — `/api/ma/login`, `/api/ma/ha-auth-page`, `/api/ma/ha-silent-auth`, and `/api/ma/ha-login` now validate every user-supplied `ma_url`/`ha_url` through the new `services.url_safety.is_safe_external_url`, which resolves the host via DNS and rejects link-local (cloud metadata / APIPA), reserved, multicast, unspecified addresses, and non-`http(s)` schemes. Loopback and RFC1918 are allowed by default because the bridge is intended to run on home LANs and HAOS — set `SENDSPIN_STRICT_SSRF=1` to also block them (recommended when the bridge is exposed on an untrusted network). In HA addon mode the Supervisor proxy network (`172.30.32.0/23`) and the internal `supervisor`/`hassio`/`homeassistant` hostnames remain allowlisted even in strict mode
- **X-Frame-Options: SAMEORIGIN** in standalone (non-HA-addon) mode; HA addon mode still omits it because Ingress needs to frame the UI (CSP `frame-ancestors 'self'` covers that case)

### Added
- **Multi-adapter paired-device management** — `/api/bt/paired` enumerates every adapter via `list_bt_adapters()` and merges results so each device carries `adapters: [<mac>, ...]`. Bonds on a non-default controller are now visible in the UI for the first time
- **Per-adapter unpair** — `/api/bt/remove` accepts optional `adapter_mac`; the "Already paired" list renders an `hciN`/MAC badge per device
- **Targeted "enable-linger" hint for headless PipeWire** — preflight audio probe distinguishes "socket path not mounted" from "socket mounted but server refused the connection", and the latter surfaces a dedicated operator-guidance issue with the exact fix (`sudo loginctl enable-linger <user>` + reboot) and a docs link. Gated by `is_ha_addon_runtime()` so HA add-on users (where Supervisor owns audio) still see the generic guidance (fixes #151)
- **Multi-adapter paired-device management** — `/api/bt/paired` now enumerates every known adapter via `list_bt_adapters()` and queries each with `select <mac>\ndevices Paired`, merging results so each device carries `adapters: [<mac>, ...]`. Previously bonds on a non-default controller were invisible in the UI

### Fixed
- **Reset & Reconnect now honours the adapter the device is bonded with** — `/api/bt/reset_reconnect` always threaded `select <adapter>` through remove/power-cycle/pair/trust/connect, but both UI call sites invoked `resetAndReconnect` without an adapter, so bonds on a non-default radio could never be rebuilt through the UI. Fleet row now reads `.bt-adapter`; the "Already paired" list passes `d.adapters[0]`. The backend resolves `hciN` → controller MAC before any `bluetoothctl select` (HAOS/LXC reject raw `select hciN` with `Controller hciN not available`)
- **"Add & Pair" now remembers the adapter the scan used** — two layered bugs: frontend `btAdapterOptions` never matched the scan-supplied controller MAC against `a.id` (always `hciN`), so the new fleet row's `<select>` defaulted to "default"; backend `_run_standalone_pair` passed the raw adapter straight to `bluetoothctl select` and silently ran the pair on the BlueZ default controller. Dropdown now matches on both `a.id` and `a.mac`; pair backend resolves `hciN` → MAC via `_resolve_adapter_to_mac`
- **BT Info modal shows only the MAC for devices on the non-default controller** — `_get_bt_device_info` ran `bluetoothctl info` with no `select`, so Yandex mini 2 on `hci1` returned `Device … not available` and the modal fell back to the MAC-only field. The helper now accepts an adapter (resolving `hciN`), and both UI call sites forward it. When no adapter is supplied, every known controller is probed and the first response with real device fields wins — legacy call sites still work
- **"Already paired" list no longer lists ghost devices** — interactive `bluetoothctl` interleaves async discovery notifications (`[CHG]`/`[NEW]`/`[DEL] Device <mac> RSSI: …`) into the same stdout we pipe `devices Paired` through, so every nearby BLE beacon appeared as "paired" even when `bluetoothctl info` reported `Paired: no`. `_parse_paired_stdout` now strips the prompt echo and accepts only bare `Device <mac> <name>` lines
- **Preflight audio reachability is now measured by a real probe** — the previous implementation relied on `services.pulse.get_server_name()` raising on connect failure, but that helper swallows connect errors and returns `"not available"`. The preflight now performs an explicit `AF_UNIX` connect to the `PULSE_SERVER` socket: `ConnectionRefusedError` → `unreachable` (linger-specific guidance), `PermissionError`/other `OSError` → generic audio failure with the real error text
- **500 handler no longer redirects** — `_handle_500` returns plain text instead of `redirect("/")`, eliminating a potential redirect loop when `/` itself is failing
- **Subprocess stdout stall protection** — `SendspinClient._read_subprocess_output` now wraps `stdout.readline()` in `asyncio.wait_for(timeout=120)`, so a silent-but-alive daemon no longer leaves the reader task blocked forever

### Known issues
- CSP still ships with `'unsafe-inline'` because several templates use inline `onclick` handlers. The nonce plumbing is in place; full migration is tracked for a follow-up minor release

## [2.57.1] - 2026-04-16

### Fixed
- **HA addon fails to start after upgrade from 2.56.x** — Supervisor rejects existing negative `static_delay_ms` values (e.g. −300) against the new `int(0,5000)` schema. Relaxed HA schema to `int?` so the addon can start; `translate_ha_config.py` clamps to [0, 5000] at container startup
- **Crash on shutdown (`Event loop stopped before Future completed`)** — signal handler called `loop.stop()` which broke `asyncio.run()`. Replaced with task cancellation for clean exit
- **Daemon artwork_url not proxied** — raw cross-origin MA artwork URLs from the daemon subprocess are now wrapped via `build_artwork_proxy_url()` at the parent IPC boundary, making them same-origin safe under HA Ingress without relying on the MA fallback
- **`static_delay_ms` validation hardened** — config migration now handles >5000 (clamp) and non-numeric (remove) values; env var `SENDSPIN_STATIC_DELAY_MS` validated with try/except and [0, 5000] clamp; HA options translator clamps full range
- **Removed unused `delay_ms` from config schema** — only `static_delay_ms` is used by the codebase; the stale `delay_ms` field could silently pass validation but was ignored at runtime

## [2.57.0] - 2026-04-16
### Changed
- **Upgrade sendspin 5.9.0 → 7.0.0 and aiosendspin 4.4.0 → 5.1.0** — DAC-anchored sync (#226) auto-compensates for audio hardware latency, remote per-player delay (#185), multi-server daemon support, and several playback bugfixes
- **`static_delay_ms` now accepts only 0–5000 ms** — negative values are no longer valid. DAC-anchored sync removes the need for the old large negative offsets (−300…−600 ms). Existing negative values are auto-migrated to `0` on first load; re-tune with small positive values (e.g. 50 ms) only if needed
- Default `SENDSPIN_STATIC_DELAY_MS` environment variable changed from `-300` to `0`
- Config schema version bumped to 2 (auto-migrated from v1)
- **numpy upgraded to 2.x** — amd64 CPU baseline now requires X86_V2 (SSE3 / SSSE3 / SSE4.1 / SSE4.2). Hosts running on QEMU `cpu: qemu64` or `kvm64` fail at startup with `RuntimeError: NumPy was built with baseline optimizations: (X86_V2)`. Switch the VM CPU type to `host` (Proxmox: `qm set <vmid> --cpu host`) or a modern named model (`Haswell`, `Skylake-Client`, …)
- armv7 image may compile numpy from source on first build (piwheels has no cp312 wheels for numpy 2.x); subsequent releases reuse the cached layer
- **numpy upgraded to 2.x (no upper pin)** — dropped the previous `numpy<2.0` compatibility cap. sendspin 7 only requires `numpy>=1.26`, but pip now resolves numpy 2.x and a hard compatibility pin would have required a constraint file with `[extras]`, which pip rejects

### Fixed
- **Album artwork not rendering under HA Ingress** — daemon-reported `artwork_url` points directly at the MA server and fails the same-origin check under Ingress; UI now falls back to the signed same-origin MA proxy URL when a device has MA context
- **Migration warning log spam every 15 s** — HA Supervisor rewrites `config.json` from `options.json` on each poll, so pre-existing negative `static_delay_ms` triggered the clamp warning repeatedly. Warnings are now deduplicated per MAC per process, and the options.json → config.json translator clamps negatives at source
- **Dependency conflict blocking sendspin 7.0.0** — `aiosendspin` updated from 4.4.0 to 5.1.0 (`[server]` extra) to satisfy sendspin 7's `aiosendspin~=5.1` requirement

## [2.56.3] - 2026-04-14

### Fixed
- **Docker build failing on amd64/arm64** — `aiosendspin-mpris` (transitive dep of sendspin) was missing because `--no-deps` blocked pip from resolving it. Now `--no-deps` is only used for armv7 where all deps are listed explicitly

## [2.56.2] - 2026-04-14

### Fixed
- **armv7 Docker build timing out in CI** — split Dockerfile pip install into two layers so heavy native deps (numpy, PyAV, dbus-python) are cached across releases and not recompiled on every version bump. Added piwheels.org as extra index for pre-built ARM wheels. Increased armv7 build timeout from 45 to 90 min for cold builds

## [2.56.1] - 2026-04-13
### Fixed
- **Sourceplugin metadata mixing MA data from wrong track** — when daemon provides track title but not artist/album/artwork (typical for sourceplugin/ynison), the UI was falling back to MA now-playing for those fields, showing metadata from a completely different song. Now suppresses MA fallback for artist, album, and artwork when daemon already has a track title, preventing cross-track metadata mixing

## [2.56.0] - 2026-04-13
### Fixed
- **HA addon ingress port conflict with Matter/Thread** (#138) — switched all addon channels from hardcoded `ingress_port` (8080/8081/8082) to dynamic `ingress_port: 0`. HA Supervisor now auto-assigns a free port via its REST API, eliminating conflicts with other host-network addons. Channel defaults retained as fallback for older Supervisor versions
- **Incorrect track metadata with sourceplugin providers** — when playing via sourceplugin (e.g. Yandex ynison), MA now-playing returned metadata from its own queue item instead of the actual playing track. Changed metadata priority to daemon-first with MA fallback, matching the existing correct behavior in list view. Affects track title, artist, album, and artwork in all views
- **HA addon 502 on ingress** — `INGRESS_PORT` is not an env var; Supervisor communicates the dynamic port via its REST API. Replaced env var lookup with Supervisor API query (`/addons/self/info`) to read the assigned `ingress_port`

## [2.55.3] - 2026-04-09

### Added
- **Sink mute detection and recovery** (#123) — four-layer defense against system-level PA sink mute going unnoticed:
  - **UI warning**: device card shows orange "Sink muted" status with blocked hint and one-click "Unmute speaker" action when PA sink is muted but app-level mute is off
  - **Health degradation**: `compute_device_health_state()` reports `degraded` state with `sink_muted_at_system_level` reason; new `SINK_MUTED`/`SINK_UNMUTED` device events
  - **Recovery guidance**: new `sink_system_muted` issue in operator recovery assistant with "Unmute speaker" primary action; new `/api/unmute_sink` endpoint for direct PA sink unmute bypassing MA routing
  - **Auto-unmute safety net**: parent-side watchdog auto-unmutes after 30 s grace period if desync persists; daemon startup unmute retries up to 3× on failure

### Fixed
- **Mute immediately overridden by reconnect unmute sync** — `_sync_unmute_to_ma()` fired on every `sink_muted=False` status update, not just after subprocess (re)start. When mute was routed through MA, the PA sink stayed unmuted, triggering the sync which instantly reversed the user's mute. Added `_pending_reconnect_unmute_sync` flag that is set on subprocess start and consumed after the first sync
- **Auto-released devices show "Reconnect" instead of "Reclaim"** — when a device was auto-released after repeated BT connection failures, the `play_pause` and `queue_control` capability blocked reasons incorrectly recommended `reconnect` instead of `toggle_bt_management`. The device card action buttons also showed a disabled "Reconnect" instead of a "Reclaim" button
- **Grid view action button not switching to Reclaim** — the SSE update logic for grid-view cards now dynamically swaps between Reconnect/Reclaim based on `bt_management_enabled` state

## [2.55.2-rc.1] - 2026-04-07

### Fixed
- **Connection errors not surfaced in UI** (#134) — `ClientConnectorError` from daemon subprocess was logged as WARNING but never shown in device status. Added `_connection_watchdog()` in BridgeDaemon (sets `last_error` after 30 s) and consecutive error counter in `SubprocessStderrService` (surfaces after 3+ repeated failures)
- **Generic "lost bridge transport" guidance for port mismatch** (#134) — when transport is down due to connection errors, recovery assistant now shows specific `sendspin_port_unreachable` issue with guidance to check `SENDSPIN_PORT`, instead of generic "restart" advice
- **Stale metadata reconnect timeout too short** (#134) — increased `_STALE_RECONNECT_READY_TIMEOUT` from 30 s to 120 s; added retrigger task that fires reconnect once daemon eventually connects, preventing permanent volume control loss

### Added
- **Sendspin port auto-probe** (#134) — when `SENDSPIN_PORT` is default (9000) and the configured host is explicit, the bridge now TCP-probes candidate ports (9000, 8927, 8095) before connecting. If an alternative port responds, it is used automatically with a WARNING log

## [2.55.1] - 2026-04-06

### Fixed
- **WirePlumber `with-logind` endpoint churn** (#133) — on headless PipeWire systems, WirePlumber's logind integration continuously re-registers and unregisters A2DP media endpoints (~every 10 s), preventing any Bluetooth connection from stabilizing. The bridge now detects this condition and logs the fix: create `~/.config/wireplumber/bluetooth.lua.d/51-disable-logind.lua` with `bluez_monitor.properties["with-logind"] = false`
- **Sink discovery timeout too short** (#133) — increased default from 9 s to 15 s (5 retries × 3 s); configurable via `SINK_RETRY_COUNT` env var for systems where WirePlumber starts slowly after reboot
- **Event loop blocked during sink discovery** (#133) — `configure_bluetooth_audio()` was called synchronously inside the async event loop, blocking it for up to 9 s and causing `Cannot run the event loop while another loop is running` on BT reconnect; now offloaded to `run_in_executor()`
- **Silent sink failure on headless PipeWire** (#133) — when sink discovery fails and PipeWire is detected with no Bluetooth sinks visible, the bridge now logs a targeted warning identifying WirePlumber as the likely missing component and suggesting `loginctl enable-linger`

### Improved
- **WirePlumber diagnostics** — `_is_wireplumber_logind_active()` reads WirePlumber config files to detect when `with-logind` is enabled without a user override, and `_warn_wireplumber_logind()` emits actionable remediation
- **Docker troubleshooting docs** — added "WirePlumber `with-logind` endpoint churn" and "Headless PipeWire: Bluetooth sinks not appearing after reboot" troubleshooting sections with diagnostic steps and fix instructions

## [2.55.0] - 2026-04-06
### Added
- **Per-device idle mode** — new `idle_mode` enum replaces the old dual `keepalive_interval` + `idle_disconnect_minutes` settings. Four mutually-exclusive modes per device:
- **`default`** — no action; speaker's hardware timer decides when to sleep
- **`power_save`** — suspend PulseAudio sink after configurable delay → releases A2DP transport → speaker enters hardware sleep while Bluetooth stays connected → instant resume on next play (no reconnect latency)
- **`auto_disconnect`** — full Bluetooth disconnect + daemon→null-sink after timeout (original standby behavior)
- **`keep_alive`** — stream periodic infrasound bursts (2 Hz sine at −50 dB) to keep A2DP transport active; below human hearing but prevents speakers that ignore digital silence from disconnecting
- **PulseAudio sink suspend/resume** — new `asuspend_sink()` / `suspend_sink()` helpers in `services/pulse.py` for power save mode; native pulsectl API with automatic `pactl` fallback
- **SinkMonitor idle detection** — PulseAudio/PipeWire sink state events (`running` → `idle` → `suspended`) are now the primary idle detection authority; daemon playback flags serve as dual-authority fallback for PipeWire environments that don't emit sink events for BT sinks
- **WebSocket heartbeat keepalive** — 30-second ping/pong on Sendspin server-initiated connections prevents silent proxy/firewall drops
- `power_save` — suspend PA sink after configurable delay (`power_save_delay_minutes`, 0-60, default 1); releases A2DP transport so speaker can sleep while BT stays connected; auto-resumes on next play
- `auto_disconnect` — full BT disconnect + daemon→null-sink after `idle_disconnect_minutes` (existing standby behavior)
- `keep_alive` — stream periodic infrasound bursts at configurable interval (existing keepalive)
- **Infrasound keepalive** — keepalive bursts now use a 2 Hz sine wave at -50 dB instead of pure digital silence. Below human hearing threshold but non-zero PCM data keeps A2DP transport active on speakers that ignore digital silence.
- **Status API** — `idle_mode` and `bt_power_save` fields are now exposed in `/api/status` per-device responses.

### Changed
- **Idle parameter UI redesigned** — single "Idle mode" dropdown replaces two independent numeric inputs; selecting a mode reveals only the relevant sub-field (suspend delay / disconnect timeout / keepalive interval)
- **Power save delay in minutes** — `power_save_delay_seconds` renamed to `power_save_delay_minutes` (1–60 min range, default: 1 min); existing configs auto-migrated on startup
- **Docker image −51%** (916 → ~450 MB) — removed redundant system FFmpeg on amd64/arm64 (PyAV bundles its own); force-remove transitive codec/GStreamer deps; strip .so debug symbols; clean unused Python stdlib
- **Unified branding** — all logos, favicons, and HA addon icons replaced with the landing page wave-bridge design (two pillars + three wave curves); channel color differentiation preserved (stable=teal-purple, rc=gold, beta=red); total asset size reduced from ~310 KB to ~55 KB
- **Dependency updates** — `dbus-fast` 4.0.0→4.0.4, `ruff` 0.11.13→0.15.8
- **CI updates** — `docker/build-push-action` v6→v7, `actions/download-artifact` v4→v8, `actions/upload-pages-artifact` v3→v4
- **Legacy UI** — device detail row now shows a single "Idle mode" dropdown instead of two separate numeric inputs; mode-specific fields (delay, standby minutes, keepalive interval) are shown/hidden based on selected mode.
- **HA addon schemas** — `idle_mode` and `power_save_delay_minutes` options added to all three addon configs (stable, beta, rc).
- **Config migration** — old configs with `keepalive_interval > 0` auto-migrate to `idle_mode: keep_alive`; `idle_disconnect_minutes > 0` to `auto_disconnect`; both zero to `default`. Explicit `idle_mode` values are never overwritten.
- **Docker image size −37%** (916 → ~580 MB) — removed redundant system FFmpeg libraries on amd64/arm64; PyAV wheels bundle their own FFmpeg in `av.libs/`. System FFmpeg retained for armv7 only (compiled from source)
- **pip package cleanup** — strip `__pycache__`, numpy test suite, pygments, pip from runtime image
- **Docker image −51%** (916 → ~450 MB) — force-remove transitive FFmpeg/GStreamer/codec deps pulled by PulseAudio on amd64/arm64 (pactl works without them); strip debug symbols from native .so files; remove unused Python stdlib modules (ensurepip, idlelib, lib2to3, pydoc_data, turtledemo, test)

### Fixed
- **Idle standby during active playback** (#120) — dual-authority model (SinkMonitor + daemon flags) prevents false standby on PipeWire where PA sink events may not be delivered for BT sinks; firing-time safety net checks all sources before entering standby
- **NumPy crash on older CPUs** — pin `numpy<2.0`; numpy 2.x requires X86_V2 baseline (POPCNT/SSE4.2) unavailable on QEMU `qemu64` and older CPUs
- **Subprocess crash on PipeWire** — keep `libasound2-plugins` (ALSA→PulseAudio bridge) required by sounddevice/PortAudio
- **Config download 404 in HA addon ingress mode** — use `API_BASE` prefix for download URLs
- **Idle mode dropdown unstyled** — added CSS rules matching existing input styling
- **Config download 404 in HA addon ingress mode** — hardcoded `/api/config/download` path in the download button bypassed the ingress `SCRIPT_NAME` prefix; now uses `API_BASE` like all other download endpoints

### Improved
- **Auto-expand device detail row on CTA navigation** — clicking "Configure" from onboarding auto-expands the target device row

## [2.54.2] - 2026-04-06

### Fixed
- **Idle standby on PipeWire despite active playback** — PipeWire's PulseAudio compatibility layer does not emit sink state change events for Bluetooth sinks, so the SinkMonitor never fired `on_active` to cancel the idle timer. Daemon playback flags (`playing`/`audio_streaming`) now unconditionally participate in idle timer management alongside SinkMonitor callbacks, acting as a dual authority. This also fixes the reverse: when playback stops on PipeWire, the idle timer now correctly starts even though the SinkMonitor never saw the `running→idle` transition (#120)
- **Mute desync after BT reconnect** — after Bluetooth reconnect, the daemon unmuted the PulseAudio sink but never notified Music Assistant, leaving MA stuck on `muted=true` while audio was playing normally. The parent process now detects `sink_muted→false` transitions and forwards the unmute to MA via `players/cmd/volume_mute` when `MUTE_VIA_MA` is enabled (#132)
- **False idle standby during active playback** — two fixes to prevent the bridge entering standby while music is playing (#120):
  - `_sink_monitor_active()` no longer requires the BT sink name to be discovered — the fallback daemon-flag timer is suppressed as soon as the PA monitor loop is running, closing a race window where `server_connected=True` could start the timer before sink registration
  - `_idle_timeout()` safety guard now checks daemon `playing`/`audio_streaming` flags as a secondary safety net after the PA sink state check; enhanced diagnostic logging on standby entry

## [2.54.1] - 2026-04-04

### Fixed
- **Process hangs after restart** — signal handler ran `graceful_shutdown()` but never stopped the asyncio event loop; the process stayed alive in a "shutdown complete" state with no devices while S6/Docker thought it was still healthy. Now calls `loop.stop()` after shutdown so the process actually exits and gets restarted.
- **MUTE_VIA_MA default changed to `true`** — mute commands from the bridge web UI now route through the MA API by default so Music Assistant UI stays in sync (#132)
- **Bluetooth soft-blocked on Raspberry Pi** — entrypoint now runs `rfkill unblock bluetooth` automatically at startup so the on-board adapter works without manual intervention
- **Mobile action buttons overflow** — expanded device card kept the desktop 2-column grid on mobile when dark mode was applied via class instead of OS preference; action buttons were squeezed into a narrow column and text was truncated. Moved missing layout overrides to the top-level ≤640 px breakpoint and added `text-overflow: ellipsis` safety net on button labels.

### Improved
- **Update modal: copyable Docker image** — the Docker image name is now displayed as a separate copyable code block below the instruction text instead of being buried inline; **docker-compose.yml** is bold for visibility.

### Added
- **Built-in adapter docs** — new "Built-in adapters (Raspberry Pi)" section in Bluetooth Adapters guide documenting the single-stream A2DP limitation of Pi 4/5 on-board Bluetooth and recommending USB dongles for multi-speaker setups

## [2.54.0] - 2026-04-04
### Added
- **PA sink state monitoring** — PulseAudio/PipeWire sink state (`running`/`idle`/`suspended`) is now the sole authority for idle disconnect, replacing the fragile 3-tier daemon-flag + MA-monitor + event-history system (#120)
- `SinkMonitor` module: subscribes to PA sink events via `pulsectl_asyncio`, tracks state for all Bluetooth sinks, fires callbacks on `running ↔ idle` transitions; initial sink scan on PA connect/reconnect to populate state cache
- **WebSocket heartbeat for server-initiated connections** — daemon now sends 30 s ping/pong on the WebSocket server side, matching MA's client-side heartbeat; prevents idle connection drops through proxies, firewalls, and Docker bridge networks (#120, music-assistant/support#4598)

### Fixed
- **Onboarding regresses during standby** — devices in idle-standby are now treated as "logically connected" so onboarding checks and checkpoints don't show incomplete state when the bridge intentionally disconnected BT to save power
- **Idle timer not re-armed after wake** — SinkMonitor fires `on_idle` while `bt_standby` is still True during wake flow; now re-checks sink state after clearing standby and re-arms the idle timer
- **Idle standby broken** — pulsectl's `EnumValue` supports `== 'suspended'` but not `int()` or `== 2`; sink state always classified as "unknown", preventing idle timer from starting; now uses string equality with int fallback
- **Recurring speaker disconnection** during active playback — the old idle guard relied on daemon flags (`audio_streaming`, `playing`) which reset on MA-forced daemon reconnects every ~55 min (#120)
- Solo player (not in a sync group) standby/wake: `_ma_monitor_says_playing()` and `_check_group_auto_wake()` now fall back to `player_id` when `group_id` is None
- Thread safety: `_idle_timer_task` now protected by `_idle_timer_lock` — prevents leaked timers from concurrent access by asyncio event loop and Flask/Waitress threads
- Firing-time safety guard: idle timer re-checks `bt_standby`, `bt_waking`, `keepalive_enabled`, and cached PA sink state before entering standby
- SinkMonitor lifecycle: properly stopped on shutdown, startup failure, and signal handling
- **Restart banner stuck** — `sawRuntimeRestart` now set on successful `/api/restart` response; poll delayed past 500 ms kill window; 60 s safety timeout auto-clears banner
- **Restart fails under S6 overlay** — `PermissionError` when UID 1000 can't signal root PID 1; falls back to `os.kill(os.getpid())` so S6 supervise restarts the child
- **Update check fails on OpenSSL 3.5** — post-quantum ML-KEM key exchange produces oversized TLS Client Hello (1569 B) that middleboxes drop; GitHub API calls now pin `prime256v1` ECDH curve
- **Logs endpoint empty in Docker** — `from sendspin_client import _ring_log_handler` created a second module instance with empty buffer (main runs as `__main__`); now reads via `sys.modules['__main__']`
- **Docker update command** — modal now shows `docker compose pull && docker compose up -d` instead of just `docker pull` which didn't recreate the running container

### Removed
- **`handoff_mode` device option** — unused since v2.53; removed from config schema, migration, orchestrator, status snapshot, and all tests
- Dead fallback methods `_ma_monitor_says_playing()` and `_event_history_says_playing()` — `SinkMonitor` is the sole authority for idle detection

## [2.53.0-rc.2] - 2026-04-03

### Added
- **WebSocket heartbeat for server-initiated connections** — daemon now sends 30 s ping/pong on the WebSocket server side, matching MA's client-side heartbeat; prevents idle connection drops through proxies, firewalls, and Docker bridge networks (#120, music-assistant/support#4598)

### Removed
- Dead fallback methods `_ma_monitor_says_playing()` and `_event_history_says_playing()` — defined and tested but never called from production code; `SinkMonitor` is the sole authority for idle detection since 2.53.0

## [2.53.0-rc.1] - 2026-04-02

### Added
- **PA sink state monitoring** — PulseAudio/PipeWire sink state (`running`/`idle`/`suspended`) is now the sole authority for idle disconnect, replacing the fragile 3-tier daemon-flag + MA-monitor + event-history system (#120)
- `SinkMonitor` module: subscribes to PA sink events via `pulsectl_asyncio`, tracks state for all Bluetooth sinks, fires callbacks on `running ↔ idle` transitions
- Initial sink scan on PA connect/reconnect to populate state cache — prevents stale data after PA connection loss

### Fixed
- **Recurring speaker disconnection** during active playback — the old idle guard relied on daemon flags (`audio_streaming`, `playing`) which reset on MA-forced daemon reconnects every ~55 min (#120)
- Solo player (not in a sync group) standby/wake: `_ma_monitor_says_playing()` and `_check_group_auto_wake()` now fall back to `player_id` when `group_id` is None
- Thread safety: `_idle_timer_task` now protected by `_idle_timer_lock` — prevents leaked timers from concurrent access by asyncio event loop and Flask/Waitress threads
- Firing-time safety guard: idle timer re-checks `bt_standby`, `bt_waking`, `keepalive_enabled`, and cached PA sink state before entering standby
- SinkMonitor lifecycle: properly stopped on shutdown, startup failure, and signal handling

## [2.52.5-rc.1] - 2026-04-02

### Fixed
- Solo player (not in a sync group) standby/wake: `_ma_monitor_says_playing()` and `_check_group_auto_wake()` now fall back to `player_id` when `group_id` is None, fixing idle-standby during active playback and auto-wake for ungrouped devices

## [2.52.4] - 2026-04-02

### Fixed
- Idle standby still triggered during MA server reconnections despite v2.52.3 fix — daemon's `playing` and `audio_streaming` flags both reset on reconnect, bypassing all guards (GH-120)
- Added two-tier fallback guard in `_idle_timeout()`: MA WebSocket monitor group state (primary) and event history ring buffer (fallback) now prevent standby when playback is active but daemon flags were lost

## [2.52.3] - 2026-04-01

### Fixed
- Idle standby timer now reacts to Music Assistant `playing` transport state — cancels timer when playback starts, starts timer when playback stops (in addition to existing `audio_streaming` logic)
- Idle timer firing-time guard re-checks both `audio_streaming` and `playing` before entering standby; restarts timer if device is active
- Daemon connect no longer starts idle timer when `playing=True`

## [2.52.2] - 2026-04-01

### Fixed
- MA Ingress sign-in crash with non-ASCII usernames (e.g. CJK characters) — `'latin-1' codec can't encode` error when creating MA token via Ingress JSONRPC (GH-119)

## [2.52.1] - 2026-03-30

### Fixed
- LXC upgrade: removed `demo/` from sync list and added directory existence guard — fixes upgrade failure when dirs are excluded from release tarball via `.gitattributes`

### Changed
- Release tarball optimized from ~21 MB to ~800 KB via `.gitattributes` export-ignore (excludes docs-site, tests, img, marketing assets)
- Docker build context slimmed with expanded `.dockerignore` (tests, landing, img, addon variants, dev files)

### Added
- Google Translate auto-translation widget for documentation site (14 languages + 100+ via "More")
- Journey log entries for March 26–30 (NumPy crisis, mobile UI, diagnostics, bug report proxy, landing page)

## [2.52.0] - 2026-03-30

### Added
- Bug report modal: GitHub App proxy for users without GitHub accounts — submit issues directly from the bridge UI
- Backend proxy `/api/bugreport/submit` with JWT auth, per-IP (3/hr) and global (20/day) rate limiting
- New dependencies: `PyJWT>=2.8.0` + `cryptography>=3.4.0` for GitHub App RS256 JWT signing
- Stable releases now attach a source tarball as a release asset with tracked download counts
- LXC `upgrade.sh` prefers release asset download (tracked) over archive URL, with automatic fallback
- LXC upgrade: self-update mechanism — `upgrade.sh` fetches its latest version from the target ref before running
- Traffic dashboard: Total Downloads metric card, release downloads chart, per-release download column
- TDD rules for AI agents in CLAUDE.md and CONTRIBUTING.md — red/green/refactor, 5 agent constraints
- CRITICAL risk markers on 7 high-risk code zones (audio routing, thread safety, path traversal, auth, config persistence)
- CI test protection: PR warning when test files change without source changes or bulk modifications
- `config.schema.json` — machine-readable JSON Schema for config.json (all 40+ fields, device/adapter sub-schemas)
- SMM-optimized landing page with infographics, share bars, and custom language picker (14 languages + Google Translate)
- Google Translate auto-translation widget for documentation site
- Landing page deployed to Cloudflare Pages (sendspin-bt-bridge.pages.dev)

### Changed
- Bug report modal: compact dropdown + single Submit button instead of three cards
- Email required for proxy submissions; hidden for "Copy to clipboard" method

### Fixed
- Docker Compose: add `security_opt: apparmor:unconfined, seccomp:unconfined` for Bluetooth on Ubuntu/Debian (#114)
- HA Addon AppArmor profile: add `dbus,` and `network raw,` rules for HA Supervised on Ubuntu 24.04+ (#114)
- Docker build: replace `PyJWT[crypto]` with separate `PyJWT` + `cryptography` deps to fix pip constraints
- LXC upgrade: download release archive to temp file with retry instead of fragile pipe
- LXC upgrade: `warn()` output to stderr to prevent path variable pollution
- Wake button: distinct sunrise icon instead of sharing the reconnect icon
- Test audit: fixed tautological tests and added missing assertions across 6 test files

## [2.51.0] - 2026-03-29

### Added
- Diagnostics: sticky section nav strip with auto-highlighting via IntersectionObserver
- Diagnostics: Simple/Advanced toggle with localStorage persistence (76% content reduction in Simple mode)
- Diagnostics: health status pills strip (speakers, sinks, MA, adapters)
- Diagnostics: speaker filter input for quick search across devices
- Diagnostics: copy-to-clipboard for diagnostics summary and per-device support info
- Diagnostics: contextual bug report pre-fill from recovery issue cards
- Diagnostics: humanized summary cards (issue count, latency comparison, warning breakdown)
- Diagnostics: `_timeAgo()` relative timestamps in timeline and traces
- Diagnostics: Recovery center broken into 5 collapsible sub-sections with count badges
- Diagnostics: action buttons consolidated into sticky footer (Refresh, Download, Copy, Report)
- Hamburger menu, bottom navigation, and config tab scrolling for small screens
- Progressive disclosure for collapsed list items
- Safe-area inset support for notched devices

### Changed
- Grid view is now the default in mobile portrait orientation; list view is landscape-only
- Compact action bar layout: checkbox, volume slider, mute, and pause share one row; bulk actions on second row (104px vs 321px)
- Card controls reordered: volume + mute row first, transport buttons second
- Action buttons (Reconnect / Standby / Disable) fit a single row on Pixel 8 (412px)
- Diagnostics: default timeline limit reduced from 12 to 5 entries
- Diagnostics: PA sinks table mobile layout with truncation and tooltips
- Fallback player ID (no MAC) now uses UUID5 from player name — always 36 chars, no mDNS length issues (#115)

### Fixed
- Long player names no longer cause `zeroconf.BadTypeInNameException` (#115)
- Log viewer now shows actual logs inside Docker containers using an in-memory ring buffer (2000 lines) (#111)
- Artwork proxy now constructs proper MA `/imageproxy` URLs from raw metadata image paths (#112)
- Artwork proxy URL-encodes path components so unicode characters no longer trigger `InvalidURL` errors (#112)
- Eliminated horizontal scroll on mobile by fixing grid track minimums (`minmax(0, 1fr)`)
- Touch targets enlarged to 44px minimum across all interactive elements
- Dark theme contrast and readability improvements across all breakpoints
- Login page: added password visibility toggle, loading states, active tab contrast
- Removed circular "Open diagnostics" button from within diagnostics panel

## [2.50.4] - 2026-03-27

### Fixed
- Idle standby timer now starts when a device connects with no audio playing. Previously, the timer only triggered on a streaming→idle transition, so a speaker that connected but never played would never enter standby.

## [2.50.3] - 2026-03-27

### Fixed
- Fix `numpy<2.0` pin being overridden during Docker build: `pip install sendspin` (without `--no-deps`) was pulling numpy>=2.0 as a transitive dependency, ignoring the pin from requirements.txt. Now uses `-c` (constraint file) to enforce `numpy<2.0` when installing sendspin (#109).

## [2.50.2] - 2026-03-27

### Fixed
- Verify `numpy<2.0` pin is effective in published Docker images, resolving X86_V2 crash on older x86_64 CPUs (#109).

## [2.50.1] - 2026-03-27

### Fixed
- Actually pin `numpy<2.0` in requirements.txt and Dockerfile to fix X86_V2 crash on older CPUs (#109). The v2.50.0 changelog documented the fix but the pin was missing from the build.

## [2.50.0] - 2026-03-27
### Changed
- Bump websockets 13.1 → 16.0 (async API migrated to `websockets.asyncio.client`)
- Bump waitress 2.1.2 → 3.0.2
- Bump pytest-asyncio to <2.0.0
- Bump CI actions: github-script 8, setup-node 6, upload-artifact 7, deploy-pages 5, setup-buildx-action 4

### Fixed
- Fix daemon subprocess crash on older x86_64 CPUs without SSE4.2/POPCNT (X86_V2 instruction set). NumPy ≥2.0 wheels require X86_V2 baseline; pinned `numpy<2.0` to restore compatibility with legacy hardware. Fixes #109.

## [2.49.1] - 2026-03-27

### Fixed
- Fix daemon subprocess crash on older x86_64 CPUs without SSE4.2/POPCNT (X86_V2 instruction set). NumPy ≥2.0 wheels require X86_V2 baseline; pinned `numpy<2.0` to restore compatibility with legacy hardware (Celeron, Pentium, early Core). Fixes #109.

## [2.49.0] - 2026-03-26

### Added
- **Phase 2: Null-sink standby with auto-wake** — daemon stays alive on a PulseAudio null sink after idle disconnect; MA player remains visible so playback auto-resumes when triggered (~5s BT reconnect latency)
- **Auto-wake on play / sync-group wake** — when MA sends play while speaker is in standby, BT reconnects automatically; sync-group members wake each other
- **Standby/Wake UI** — device card shows 💤 Standby badge, moon/sun toggle button, "Waking" transition state; standby status filter in toolbar
- **Idle disconnect standby** — per-device `idle_disconnect_minutes`: disconnect BT after silence timeout to save speaker battery
- **Mutual exclusion: keep-alive vs idle standby** — UI disables one when the other is set >0; backend skips idle timer when keep-alive is active
- **Release/Reclaim in BT tools menus** — moved to Device Fleet dropdown and Already Paired list
- **Experimental features toggle** — browser-local toggle to show/hide experimental features (room name, room ID, handoff mode)
- **Configuration UX overhaul** — reorganized General tab into focused sections; dedicated Audio tab for PulseAudio settings
- **PulseAudio sink-drift hardening** — null-sink fallback (`sendspin_fallback`) prevents orphaned streams landing on random BT speakers
- **Disable PA rescue-streams option** (`DISABLE_PA_RESCUE_STREAMS`) — unloads `module-rescue-streams` at startup to eliminate sink drift
- **Custom exception hierarchy** — `BridgeError` → `BluetoothError`, `PulseAudioError`, `MusicAssistantError`, `ConfigError`, `IPCError`
- **125+ new tests** — covering sendspin_client, web_interface, bt_monitor, bt_manager; suite now at 959 tests
- **POST `/api/bt/standby`** and **POST `/api/bt/wake`** endpoints

### Fixed
- **Standby wake audio** — multiple fixes for audio routing after BT reconnect: ALSA error recovery, bt_monitor race conditions, reroute fallback to daemon restart
- **Recovery/guidance banner ignored standby** — standby devices no longer trigger disconnect warnings
- **upgrade.sh: armv7l pip not upgrading** — added `-U` flag for range-based pip installs
- **CSP fix** — removed nonce (broke `unsafe-inline`), restored onclick handler compatibility
- **Race conditions** — TOCTOU in `update_config()`, pair cancel race, lock ordering, status lock, future cleanup
- **DISABLE_PA_RESCUE_STREAMS checkbox** — convert to boolean in config payload
- **Idle disconnect not saving** — `collectBtDevices()` now persists `idle_disconnect_minutes`
- **Null-sink leak** — reuse existing fallback sink instead of creating duplicates
- **`_handle_disconnect` compat** — fallback for `aiosendspin < 5.x` in standalone LXC deployments

### Changed
- **Fast standby wake** (~5s) — `asyncio.Event` unblocks bt_monitor instantly, IPC redirects daemon to null sink, direct `connect_device()` starts BT reconnect immediately
- **Wake fallback** — MA reconnect instead of full daemon restart when PA streams survive
- **CI/CD: unified release pipeline** — single `VERSION` file triggers lint → test → tag → Docker build → HA addon sync
- **deps**: sendspin 5.8.0→5.9.0, aiosendspin 4.3.2→4.4.0, dbus-fast 2.46.4→4.0.0

### Security
- **PBKDF2 upgrade** — 600K iterations with versioned hash format
- **Config whitelist** — POST `/api/config` filters through allowed keys
- **Artwork proxy** — Content-Type validation (image/* only)
- **XSS prevention** — `escHtmlAttr()` for dynamic onclick values
- Removed `SYS_ADMIN` capability from HA addon configs
- **Unique PA application name per subprocess**: each daemon subprocess now sets `PULSE_PROP_application.name=sendspin-<player_name>` so PulseAudio's `module-stream-restore` no longer confuses streams across different Bluetooth speakers.

## [2.48.2] - 2026-03-25

### Fixed
- Restore compatibility with current Music Assistant releases when newer `aiosendspin` builds expose the draft `visualizer@_draft_r1` role. The bridge no longer advertises the visualizer role in `ClientHello`, so Music Assistant no longer rejects the player connection during startup.
- Pin `aiosendspin==4.3.2` directly in `requirements.txt` so runtime dependency resolution stays consistent across architectures and rebuilds instead of drifting via `sendspin` transitive dependencies.

## [2.48.1] - 2026-03-25
### Fixed
- Avoid `sendspin.audio` callback crashes after ALSA underrun / re-anchor recovery. The bridge now guards against stale cached output-frame state inside the subprocess runtime so a reused frame from an older format or correction cycle is reset instead of exploding with `ValueError: memoryview assignment: lvalue and rvalue have different structures`.
- Avoid false `lost bridge transport` guidance while audio is already playing. Recovery and operator guidance now treat active audio streaming as authoritative during brief Sendspin control reconnects, so transient `server_connected=false` windows no longer raise a transport-loss warning when the speaker is still streaming.
- Avoid false recovery/disconnected UI states during planned Music Assistant metadata reconnects. Idle speakers without an active audio stream now enter a dedicated `ma_reconnecting` transition instead of surfacing `lost bridge transport` or `Music Assistant unavailable` during this expected refresh window.
- Avoid false `lost bridge transport` states after a successful replacement reconnect. The bridge now publishes `server_connected` only after the new Sendspin websocket handshake succeeds, so the old session's disconnect callback cannot overwrite the fresh connection state back to disconnected.

## [2.48.0] - 2026-03-25
### Added
- Native Sendspin transport commands via Controller role (`POST /api/transport/cmd`) for play, pause, stop, next, previous, shuffle, repeat, mute, and volume, with transport UI fallback to Music Assistant queue commands when native transport is unavailable.
- Extended metadata forwarding from the Sendspin protocol, including album, album artist, artwork URL, year, track number, shuffle state, repeat mode, and controller state updates such as `supported_commands`, `group_volume`, and `group_muted`.
- Cross-bridge duplicate Bluetooth device detection, startup/recovery warnings for conflicts, and BT scan confirmation prompts when another bridge instance already owns the device.
- Separate `RECOVERY_BANNER_GRACE_SECONDS` setting so recovery banners can remain hidden for a configurable delay after the startup/finalizing lockout ends.
- Native Sendspin transport commands via Controller role (`POST /api/transport/cmd`). Play, pause, stop, next, previous, shuffle, repeat, and volume commands are sent directly over the Sendspin WebSocket — bypassing the Music Assistant REST API for lower latency.
- Extended metadata forwarding from Sendspin protocol: album, album artist, artwork URL, year, track number, shuffle state, and repeat mode are now included in device status.
- Controller state listener: `supported_commands`, `group_volume`, and `group_muted` are forwarded from the MA server's controller role updates.
- Web UI uses native shuffle/repeat/album/artwork as fallback when Music Assistant API is unavailable.
- Web UI transport buttons prefer native Sendspin commands when supported, falling back to MA queue commands for seek and when native transport is unavailable.
- Cross-bridge duplicate device detection. When multiple bridge instances (e.g. stable + RC addons) share the same host, the bridge now detects devices already registered under another instance at startup and during BT scans.
- Startup warning + recovery banner when a configured device conflicts with another bridge (via existing RecoveryIssue / operator guidance system).
- BT scan results annotated with ⚠ warning chip when a discovered device is already registered on another bridge. Add/Pair buttons show a confirmation prompt.
- `DUPLICATE_DEVICE_CHECK` config option (default: enabled) to control cross-bridge detection.

### Changed
- Startup and audio defaults are now tuned for more reliable first-run behavior: startup grace defaults to `5` seconds, recovery-banner grace defaults to `15` seconds, `PULSE_LATENCY_MSEC` defaults to `600`, and newly added Bluetooth devices default to `static_delay_ms = -300`.
- Pin direct runtime dependencies, including `sendspin==5.8.0`, to the CI-validated versions so rebuilds do not silently pick up incompatible upstream changes.
- Startup finalizing grace now defaults to `5` seconds, and the new recovery-banner grace defaults to `15` seconds.
- Pin direct runtime dependencies in `requirements.txt` to the CI-validated versions so future upstream releases do not silently change the runtime API surface on new installs or image rebuilds.

### Fixed
- Restore compatibility with the current Sendspin audio API layout (`sendspin.audio_devices`) while preserving fallback support for legacy `sendspin.audio` installs.
- Avoid false `repair required` states when BlueZ temporarily reports a Bluetooth speaker as unavailable during restart; the bridge now distinguishes unknown pairing state from explicit `Paired: no`.
- Persist live Bluetooth sink volume during graceful shutdown so `Save & Restart` restores the previous user volume instead of falling back to the sink default.
- Avoid false Bluetooth device removal during `Save & Restart` when the default adapter is represented differently in saved config vs. web UI payload.
- Harden stale `device_info` recovery around startup by deferring automatic reconnects until the player is up, and then holding them back behind an additional startup grace window.
- Make native Sendspin `shuffle`/`repeat` buttons update immediately in the web UI after a successful command, matching the snappier Music Assistant queue-command UX.
- Restore daemon startup with sendspin builds that no longer export `parse_audio_format` from `sendspin.audio`. Preferred format resolution now falls back to `detect_supported_audio_formats()` instead of crashing the subprocess on import.
- Complete sendspin 5.8.0 audio API compatibility. The bridge now resolves `query_devices`, `parse_audio_format`, and `detect_supported_audio_formats` from either `sendspin.audio_devices` (new layout) or legacy `sendspin.audio`, and adapts to the new `detect_supported_audio_formats(audio_device)` signature.
- Restore diagnostics and demo-mode PortAudio device reporting with the new sendspin audio module layout.
- Make sendspin compatibility tests order-independent by cleaning up mocked audio modules consistently.
- Avoid false `repair required` states after bridge restarts when BlueZ temporarily reports the speaker device as unavailable. The bridge now treats the pairing state as unknown in that window, retries a normal reconnect first, and only falls back to re-pair when BlueZ explicitly reports `Paired: no`.
- Avoid intermittent post-restart idle/stuck players when Music Assistant reports stale `device_info` before the Sendspin subprocess is fully ready. Stale-metadata reconnects are now deferred until the player subprocess is running and connected, instead of being sent too early and getting lost during startup.
- Avoid the remaining startup race in stale `device_info` recovery. Automatic metadata reconnects are now held back for an additional startup grace window after the player first becomes ready, so they do not interrupt the initial post-restart handshake and leave the speaker idling.
- Make native Sendspin `shuffle`/`repeat` buttons feel immediate again. The web UI now applies the same kind of optimistic local state update it already used for Music Assistant queue commands, instead of waiting several seconds for the backend status round-trip before changing the button state.

## [2.47.3] - 2026-03-24

### Fixed
- Auto-correct PulseAudio sink routing when a new BT device connects. PulseAudio's `module-rescue-streams` can silently move an existing stream to a newly-appeared sink; the bridge now detects this and moves streams back to their correct sinks within 3 seconds.

### Added
- `get_subprocess_pid()` method on `BluetoothManagerHost` protocol and `SendspinClient` for safe PID access.

## [2.47.2] - 2026-03-24

### Fixed
- Fix constant SSE re-renders closing modals/popups during playback. Visualizer frames no longer trigger status notifications (arrive many times per second). Artwork frames only notify when the image actually changes.

## [2.47.1] - 2026-03-24

### Fixed
- Fix `Separator is found, but chunk is longer than limit` crash when artwork binary frames exceed asyncio's default 64 KB readline buffer. Subprocess stdout buffer raised to 1 MB; artwork frames capped at 48 KB raw to stay within IPC line budget.

## [2.47.0] - 2026-03-24

### Security
- Validate `action` parameter in pause/play endpoints before IPC dispatch (whitelist `pause`/`play`).
- Prevent session fixation by clearing session before setting authenticated state.
- Validate MAC address format in `BluetoothManager.__init__` to block bluetoothctl injection.
- Add 10 MB size cap to artwork proxy reads to prevent OOM from malicious upstream.
- Reject artwork proxy requests for non-MA-origin URLs (SSRF protection).
- Add character whitelist validation on update tag refs.
- Guard `ha_url` parameter in HA Core API against SSRF.
- Add `auth_enabled` flag and warning to diagnostics endpoints when auth is disabled.

### Changed
- **Upgrade sendspin 5.3.2 → 5.7.1**: Updated `requirements.txt` to `sendspin>=5.7.0,<6.0.0`. Includes upstream bugfixes for volume reset on reconnect, pitch shift on format change, and server/hello ordering.
- **Adapt to new volume controller protocol**: `DaemonArgs` now uses `volume_controller` kwarg (sendspin 5.5.0+) with runtime compat filter that falls back to `use_hardware_volume` on older versions.
- **BridgeDaemon skips manual sink sync when upstream handles volume**: `_has_upstream_volume_controller()` check prevents double volume commands.
- **Split `bluetooth_manager.py`** (1 226 → 669 lines): extracted `bt_audio.py` (audio sink discovery), `bt_monitor.py` (polling & D-Bus monitor loops), `bt_dbus.py` (D-Bus helpers).
- **Split `routes/api_ma.py`** (2 343 → 150 lines): extracted `routes/ma_auth.py` (OAuth / HA auth), `routes/ma_playback.py` (queue & now-playing), `routes/ma_groups.py` (discovery & groups).
- **Split `config.py`** (999 → 449 lines): extracted `config_auth.py` (password hashing), `config_migration.py` (schema migration & normalization), `config_network.py` (port resolution & HA detection).
- **Decoupled `BluetoothManager` from `SendspinClient`**: introduced `bt_types.BluetoothManagerHost` Protocol; `BluetoothManager` now depends on the protocol, not the concrete class.
- All public APIs and re-exports preserved for backward compatibility.

### Added
- **PulseVolumeController** (`services/pa_volume_controller.py`): Implements the sendspin `VolumeController` protocol for PulseAudio/PipeWire sinks — atomic volume/mute control via `pulsectl`.
- **Artwork role support**: `BridgeDaemon._create_client()` requests `ARTWORK` role with graceful fallback; monkey-patches `_handle_binary_message` to forward artwork frames as base64 in status dict.
- **Visualizer role support**: `BridgeDaemon._create_client()` requests `VISUALIZER` role with graceful fallback; `_on_visualizer_frames()` callback logs frame counts at debug level.

### Fixed
- Docker/standalone cold starts with configured speakers now wait briefly for late D-Bus, Bluetooth controller, and audio-server readiness before launching the bridge process, reducing the common “works after one manual container restart” startup race on host boots.
- Fix dropped WebSocket messages when `recv_task` and `wake_task` complete simultaneously in MA monitor.
- Validate auth response in `send_player_cmd` fallback WebSocket path.
- Defer interleaved MA events in `_poll_queues`, `_refresh_groups_via_ws`, and `_refresh_stale_player_metadata` (matching `_drain_cmd_queue` pattern).
- Log warning when `_request_command` exhausts retries without finding a matching response.
- Fix task leak on `CancelledError` in MA monitor event loop — pending tasks now cancelled in `finally` block.
- Track consecutive MA auth failures; log ERROR after 5 failures suggesting token reconfiguration.
- Fix race in `reload_credentials` — close WebSocket before clearing reference.
- Fix race condition in volume tracking — atomic read-compare-update under single lock.
- Fix TOCTOU race in `build_device_snapshot` — new atomic `snapshot()` method on `SendspinClient`.
- Fix `status["playing"] = False` bypassing `_update_status`, skipping SSE notification.
- Fix non-atomic list swap in `state.py` — use slice assignment instead of `clear()` + `extend()`.
- Wrap event publisher subscriber callbacks in `try/except` to prevent cascading failures.
- Track fire-and-forget async tasks in daemon process; cancel all on shutdown.
- Fix reader task cancellation order — send stop command before cancelling readers.
- Handle `ProcessLookupError` in subprocess stop when process exits between timeout and kill.
- Fix `parse_status_envelope` dropping all keys when `allowed_keys` is `None`.
- Replace `asyncio.run()` in WSGI threads with `ThreadPoolExecutor` + timeout.
- Add exception handling for blocking BT operations in HTTP check handler.
- Prevent `finish_async_job` from overwriting internal bookkeeping keys.
- Catch `ValueError` for non-numeric `ingress_port` in HA addon.
- Guard `int()` on HTTP rate-limit headers against `ValueError`/`TypeError`.
- Fix recovery assistant always reporting 0 custom delays (missing `static_delay_ms`).

### Improved
- Upgrade `config_lock` from `Lock` to `RLock` to prevent potential self-deadlock.
- Reduce `config_lock` scope during file I/O — parse JSON outside the lock.
- Fix migration persist to write only deltas instead of full replace (preserves concurrent writes).
- Add `shutdown()` method to `EventHookRegistry` for proper executor cleanup.
- Add `clear_subscribers()` to event publisher for shutdown cleanup.
- Add IPC message size limit (1 MB) to prevent truncated JSON from oversized metadata.
- Add threading lock for shared status dict in daemon subprocess.
- Pre-compute operator guidance checks once per snapshot instead of 3×.
- Replace `deepcopy(checklist)` with shallow copy on guidance hot path.
- Replace dynamic `type()` class creation with `@dataclass` in recovery assistant.
- Deduplicate `_device_extra()` and `_parse_timestamp()` helpers into shared `services/_helpers.py`.
- Extract `_auto_release_device()` method in Bluetooth manager to remove duplication.
- Cache config during snapshot build — single read instead of per-device.
- Use `deque(maxlen=...)` in log analysis instead of eager list materialization.
- Narrow 20 bare `except Exception:` catches to specific exception types across 10 files.

### Tests
- Add thread-safety tests for concurrent status, config, and notification operations (7 tests).
- Add auth enforcement regression tests for protected endpoints (12 tests).
- Replace timing-dependent `time.sleep()` in tests with `threading.Event` synchronization.
- Add error-path tests for malformed IPC, invalid MAC, invalid action, ProcessLookupError (12 tests).
- Add IPC protocol integration tests — roundtrip envelope correctness (13 tests).
- Strengthen weak assertions in API endpoint tests (9 tests improved).
- New test files: `test_pa_volume_controller.py` (5 tests), `test_bridge_daemon_features.py` (10 tests).

## [2.46.1-rc.7] - 2026-03-24

### Fixed
- Demo-mode restart emulation now marks startup progress as `stopping` before resetting runtime config, and the restart regression test now waits for the explicit `Demo restart complete` state, removing the CI race that could leave the test observing `stopping` instead of `ready`.
- The lint workflow now pins Ruff to the same formatter line used by the repository hooks, avoiding spurious CI-only `ruff format --check` drift.

## [2.46.1-rc.6] - 2026-03-24

### Changed
- The restart finalizing grace period now defaults to `10` seconds and is configurable from the bridge settings (and Home Assistant add-on options), so the UI can unlock sooner after the backend reports ready.

### Fixed
- Disconnected-device recovery banners now promote `Release Bluetooth` to the primary action while auto-reconnect is already in progress, keeping the top banner aligned with the inline recommendation.

## [2.46.1-rc.5] - 2026-03-24

### Changed
- Docker update dialogs now show the manual pull/redeploy guidance directly inside the modal, including a one-click copy action for the exact `docker pull` command.
- Restart banners and zero-device startup placeholders now turn the long `Startup 90%` tail into a live device-restore summary, showing how many speakers are ready and how many are still reconnecting or waiting for Bluetooth, a sink, or Sendspin.

### Fixed
- Demo mode now keeps temporary config writes inside a writable demo-only config path and uses an explicit fake restart hook, so `Save and Restart` really resets temporary fleet additions instead of trying to touch `/config`.
- Demo Bluetooth scans now hide MAC addresses that are already present in the configured fleet or already paired inventory, so scan results only show genuinely new demo devices.

## [2.46.1-rc.4] - 2026-03-24

### Changed
- Bluetooth scan empty states now suggest a practical recovery path when the target device does not appear: retry the scan, reboot the Bluetooth adapter, and finally reboot the host if needed.

## [2.46.1-rc.3] - 2026-03-24

### Changed
- Music Assistant syncgroup cache refreshes now log at `INFO` only when the cached group mapping actually changes, while unchanged periodic refreshes stay in `DEBUG`.
- Latency tuning guidance now sends multi-device setups without per-device static delays straight to the device fleet delay settings instead of the global PulseAudio latency control.
- List-view secondary actions (`Reconnect`, `Release`, `Disable`) now reuse the shared action-button styling, stay vertically centered against the player card, and remain visually muted until hover.

### Fixed
- Bluetooth standalone pairing/reconnect flows now clear stale device state, wait to `trust` a device until pairing really succeeds, and serialize scan/pair/reset operations so BlueZ agent registration conflicts no longer break pairing.
- List-view cards now hide row-level transport controls when sendspin transport is unavailable, suppress empty playback rails, and keep the remaining playback rail centered when Music Assistant data is unavailable.

## [2.46.1-rc.2] - 2026-03-24

### Changed
- Bluetooth pairing failure logs now surface the most useful `bluetoothctl` / BlueZ reason (for example `Failed to pair: org.bluez.Error.ConnectionAttemptFailed`) instead of only a truncated output tail, while keeping the longer raw output in `DEBUG`.

## [2.46.1-rc.1] - 2026-03-24

### Changed
- Header runtime/version badges are now visually distinct again: runtime uses a standard passive badge, while the current version keeps a standard interactive badge without reading like a full button.
- Routine config reloads are now quieter in logs. Successful `load_config()` calls only log at `INFO` on first startup load, while later reloads and runtime-state-only config writes stay in `DEBUG`.

## [2.46.0] - 2026-03-23
### Added
- Bridge-backed Bluetooth devices can now carry stable room metadata (`room_name`, `room_id`, source/confidence) and expose it through status snapshots, making Music Assistant / Home Assistant / MassDroid room mapping much easier to reason about.
- Device snapshots now include a compact `transfer_readiness` contract so operators and automations can see whether a speaker is truly ready for a fast room handoff.

### Changed
- Docker and Raspberry Pi images now keep container init/root setup for Bluetooth and D-Bus, but automatically re-exec the bridge process as `AUDIO_UID` for user-scoped host audio sockets. This removes the common Raspberry Pi root-vs-user PulseAudio/PipeWire mismatch without requiring a global Compose `user:` override.
- ARMv7 release images now install the FFmpeg runtime libraries needed by PyAV/sendspin and the publish workflow now smoke-tests the actual daemon import path, fixing the `libavformat.so.61` runtime crash seen on older Raspberry Pi hardware.
- Per-device settings now support an explicit `handoff_mode`, with `fast_handoff` reusing the existing keepalive path to keep selected speakers warmer for transfer-heavy room workflows.
- Runtime device events are now enriched with room and readiness context, and the web UI surfaces new room / transfer badges plus manual room assignment controls in device settings.
- Home Assistant add-on config sync/translation now preserves the new room and handoff fields across supervisor round-trips and restarts.
- Startup diagnostics, the Raspberry Pi pre-flight checker, and Docker docs now distinguish init UID vs app UID, explain the split-privileges model, and make user-scoped PipeWire/PulseAudio failures much easier to diagnose.
- Docker/Raspberry Pi startup diagnostics now report the runtime UID/GID, selected host audio socket path, socket ownership/mode, and a live `pactl info` probe result so PipeWire/PulseAudio access problems are much easier to diagnose from container logs.
- The Raspberry Pi pre-flight checker and Docker docs now explain `AUDIO_UID` more clearly, include copy-paste audio troubleshooting commands, and document a temporary `user:` override test for confirming user-scoped PipeWire/PulseAudio UID mismatches.
- Startup diagnostics, the Raspberry Pi pre-flight checker, and Docker docs now distinguish init UID vs app UID, explain the new split-privileges model, and treat a global Compose `user:` override as an older-image diagnostic fallback instead of the preferred deployment path.

## [2.45.0] - 2026-03-23
### Added
- Home Assistant ingress sessions can now fetch the HA area registry into the config UI, so `Bridge name` offers one-click room suggestions and Bluetooth adapters can surface exact area matches from the HA device registry.
- Diagnostics recovery tooling now includes a deeper retained recovery timeline with advanced severity, scope, source, and window filters for power-user trace review.
- Bluetooth adapter settings now support optional HA area mapping by adapter MAC, including exact device-registry matches and a `Use area name` shortcut for adapter custom names without touching existing names automatically.

### Changed
- Music Assistant runtime can now reload after URL or token changes without forcing a full bridge restart, so MA auth refreshes and rediscovery can be applied in place.
- Operator guidance is calmer and more actionable: onboarding stays out of the notice stack on non-empty installs by default, grouped actions preview affected devices before execution, and dense recovery issue pills collapse into `+N more`.
- Home Assistant area-based naming suggestions for `Bridge name` and Bluetooth adapter names are now configurable and stay enabled by default in HA add-on mode.
- The onboarding checklist now stays out of the main notice stack on non-empty installs until the operator expands it, so recovery guidance owns the top-level next-action surface during day-to-day runtime issues.
- Grouped guidance actions now show an affected-device preview before bulk reconnect, Bluetooth-management, or safe-check reruns are queued.
- Recovery issue pills now collapse dense attention states into a calmer `+N more` summary, and row-level blocked hints suppress duplicate remediation copy when the same action is already explained by top-level guidance.

## [2.44.0-rc.2] - 2026-03-23

### Added
- Music Assistant runtime can now be reloaded without restarting the whole bridge: saving a new MA URL/token reuses the running process, reloads monitor credentials, and re-runs MA group discovery through the new `POST /api/ma/reload` path.

## [2.44.0-rc.1] - 2026-03-23

### Changed
- Diagnostics downloads and bugreport text now include a plain-text recovery timeline summary, so support bundles capture the recent reconnect/sink history without requiring the separate CSV export.
- Music Assistant discovery now prioritizes Home Assistant add-on candidates, preserves the discovery source/summary in the API payload, and steers missing-URL onboarding toward retrying discovery before manual MA setup.
- Device capability metadata now exposes dependency chains and recommended actions, letting onboarding, recovery guidance, and blocked controls reuse the same remediation contract.

### Fixed
- Blocked device controls no longer rely on hover-only titles: cards and expanded list rows now render visible compact hints with dependency copy and inline remediation actions for touch/mobile operators.
- Latency guidance can now offer the recommended PulseAudio setting directly from onboarding/operator guidance instead of forcing a detour into full diagnostics first.

## [2.43.0-rc.5] - 2026-03-23

### Fixed
- Onboarding step indicators now stay circular in the responsive/mobile layout too, instead of reverting to rounded-square markers under the compact CSS override.

## [2.43.0-rc.4] - 2026-03-23

### Fixed
- The expanded onboarding banner now renders the full checklist instead of truncating it to five visible items, so the step list matches the seven-step progress indicator shown to operators.

## [2.43.0-rc.3] - 2026-03-23

### Changed
- Onboarding now exposes a staged `foundation → first speaker → Music Assistant → tuning` journey in addition to the dependency-ordered checklist, so first-room setup reads as a clearer guided flow instead of only a flat status list.
- Recovery diagnostics now include rerunnable safe checks, richer latency guidance with current/recommended values and presets, and a chronological recovery timeline with CSV export.
- Roadmap and TODO docs were synced with the real v2 state, retiring the stale standalone/LXC auto-update backlog item and narrowing the remaining pre-v3 gaps to the true UX/productization work.

## [2.43.0-rc.2] - 2026-03-23

### Changed
- Refined the onboarding checklist flow connector so the line cleanly links step indicators, feels closer to the rest of the UI chrome, and no longer shows through the step indicator itself.

## [2.43.0-rc.1] - 2026-03-23

### Changed
- Added a normalized bridge/device state model across `/api/status`, device snapshots, onboarding, recovery, and operator guidance so runtime substrate, configuration intent, transport/sink health, and recovery hints are derived once and exposed consistently.
- Extracted shared device health and capability derivation into reusable services, including machine-readable blocked-reason metadata and guidance issue context (`layer`, `priority`, `reason_codes`) for future UI/status extensions.

## [2.42.4-rc.5] - 2026-03-23

### Fixed
- Mixed onboarding states are now explained more clearly when a saved speaker is disabled and no paired Bluetooth speaker is available: the UI now prioritizes pairing/rediscovery first, surfaces a visible `Scan for speakers` action, and avoids the misleading `All devices disabled` summary for that case.

## [2.42.4-rc.4] - 2026-03-23

### Changed
- Onboarding now follows the real bridge dependency hierarchy: runtime host access, Bluetooth control, audio backend health, bridge-managed device availability, sink readiness, Music Assistant integration, and only then latency tuning.

### Fixed
- Neutral operator states like `all devices disabled` or `all devices released` no longer demote higher-priority infra failures; if runtime, Bluetooth, or audio access is broken, guidance keeps that layer as the current recovery step instead of pushing operators to lower-level device actions first.

## [2.42.4-rc.3] - 2026-03-23

### Fixed
- Standalone/LXC installs now persist the exact installed release ref and expose it as the runtime version, so RC-channel deployments continue to see newer RC builds instead of collapsing to the stable release line after an update.

## [2.42.4-rc.2] - 2026-03-23

### Changed
- Operator guidance now treats Bluetooth adapter access as a top-level dependency: when preflight cannot see a controller, the header, banner, and onboarding card all push operators to restore adapter access before trying to re-enable speakers.

### Fixed
- Standalone RC updates now finish cleanly in the UI when the backend reports the upgraded release line (`2.42.4`) instead of the full prerelease ref (`2.42.4-rc.2`), preventing `Update in progress` from getting stuck after a successful upgrade.
- The Bluetooth scan flow no longer crashes while rendering scan outcomes, and the guidance/tests around disabled devices are now deterministic across hosts with different local Bluetooth preflight state.

## [2.42.4-rc.1] - 2026-03-23

### Changed
- The Bluetooth scan modal now keeps active scans explicit even after dismissal: closing the dialog leaves the scan running in the background, the main launcher switches into an `Open active scan` state, and reopening the modal rehydrates the current progress/results instead of silently starting over.

### Fixed
- The Bluetooth scan modal now behaves like a real dialog for keyboard users by trapping Tab navigation inside the overlay, moving focus into the modal on open, and restoring focus to the opener on close.
- Scan and pair job polling now share the same hardened async path, so non-OK responses surface cleanly in the UI and pair failures use in-app toast/status feedback instead of blocking browser alerts.
- Scan result rows no longer advertise false whole-row click affordances; interaction stays button-driven and passive rows read as informational rather than broken.

## [2.42.3] - 2026-03-22
### Added
- The bug report dialog now pre-fills an editable description generated from attached diagnostics, summarizing recent errors, Bluetooth/device health, daemon status, and Music Assistant connectivity so issue reports start with more useful context.

### Changed
- Onboarding guidance now separates status from disclosure more clearly: the header keeps a passive setup-status badge, while checklist visibility uses an explicit `Show checklist` / `Hide checklist` control and a collapsed summary state in the notice stack instead of disappearing completely.
- The Music Assistant configuration flow is now easier to re-enter after initial setup: the connection-status card owns the `Reconfigure` action, and the sign-in/token section stays hidden until reconfiguration is explicitly requested.

### Fixed
- The Bluetooth scan modal now keeps discovered-device badges inline after the device name, making dense result lists more compact without losing badge context.
- The `Bluetooth → Paired devices` inventory layout is corrected again: the subtitle stays on one line, the inner `Already paired devices` header/count no longer collapses, and the `Info`, `Reset & Reconnect`, and remove actions stay aligned on the right side of each row.
- The onboarding checklist toggle now updates its `Show` / `Hide` state immediately when clicked instead of waiting for the next background status refresh.
- Guidance and banner CTAs that send operators back to Music Assistant token setup now open the section directly in reconfigure mode so the auth controls are visible right away.
- The `Auto-get token on UI open` Music Assistant setting is now hidden outside Home Assistant add-on mode, matching the runtime behavior where silent token bootstrap only works through HA ingress.

## [2.42.2] - 2026-03-22
### Added
- The Bluetooth scan modal now exposes adapter selection, an explicit audio-only filter, and a dedicated rescan action so multi-adapter discovery is easier to control.
- Onboarding now recognizes when every configured speaker has been manually released and offers direct reclaim actions so playback can be resumed without hunting through the configuration screens first.

### Changed
- The compact UI system is now much more consistent across the live app, including the login screen: primary/secondary/icon actions, media transport controls, table-like rows, empty states, badges, chips, and guidance surfaces now follow a clearer shared design language instead of mixing several older styles.
- Shared design-system foundations are now more explicit across notices, configuration, toolbars, and guidance surfaces: spacing, typography, focus-ring, layout, count-badge, action-menu, configuration-header, and notice-copy shells are reused instead of being defined as scattered local overrides.
- Bluetooth discovery and management surfaces now present richer scan metadata and a more coherent workflow, with the scan dialog and paired-device actions aligned to the shared compact modal/action system used elsewhere in the interface.
- Configuration, diagnostics, discovery, and device list surfaces now use denser data-row and placeholder treatments, keeping the current information architecture while making the interface feel more coherent and Home Assistant-aligned.
- The login screen now follows the same refreshed compact styling as the main application, reducing the visual jump between authentication and the dashboard.
- Bluetooth discovery now reports richer scan metadata to the frontend, letting the modal show timed progress, countdown state, and clearer result context without turning the workflow into a permanent page block.
- Badge and chip styling now follows a much more unified system across the live dashboard, device fleet, scan progress, onboarding, and recovery surfaces, reducing visual drift between list, grid, and configuration views.
- The compact UI now exposes a clearer shared design-system layer: spacing, typography, focus-ring, layout, count-badge, and action-menu primitives are reused across notice, configuration, toolbar, and guidance surfaces instead of being defined as scattered local overrides.
- Configuration headers, notice copy blocks, and unsaved-count indicators now share the same structural shells, improving hierarchy and reducing visual drift across dashboard and settings flows.
- The Bluetooth scan dialog now follows the shared compact modal system instead of the older bug-report shell, with a more consistent accent header, modal layout, scan controls, progress section, and results framing.
- Bluetooth scan and paired-device actions now speak the same design language as the rest of the interface, including the bluetooth-icon `Tools` trigger in device rows and a simpler static paired-devices header without leftover disclosure styling.

### Fixed
- Scan results now stay aligned with the selected discovery scope, non-audio Bluetooth candidates are surfaced more honestly when the audio-only filter is disabled, and the modal copy now explains the real operator workflow more clearly.
- Guidance cards that opt into `show_by_default` now auto-open consistently from the header entry point, and interactive/passive badges now use more consistent borders, hover feedback, cursor behavior, and compact control typography.
- Demo mode regains compatibility with the refreshed UI preview workflow, so local demo validation continues to work against the current Bluetooth manager behavior.
- Home Assistant login failures against Music Assistant now return the actual MA-side bootstrap reason when HA OAuth is unavailable, and the UI guidance now tells operators to switch to direct Music Assistant authentication when HA login is not configured there.
- Standalone Home Assistant login against Music Assistant add-ons now completes again after TOTP by falling back to direct HA login flow, resolving MA ingress through HA Supervisor APIs, and creating the final MA token with an `ingress_session` cookie instead of a plain HA bearer token.
- Interactive and passive badges now use more consistent borders, hover feedback, and cursor behavior throughout the interface, and the `BT tools` menu now matches the compact control typography used elsewhere.
- Guidance cards that opt into `show_by_default` now auto-open consistently from the header entry point instead of only doing so for the empty-state scenario.
- The scan modal copy now explains the actual operator workflow — choose an adapter, scan nearby devices, then add or pair speakers — instead of describing the internal implementation of the page.

## [2.42.1] - 2026-03-20

### Added
- The bridge now ships a fuller operator-assistance layer: onboarding checklist guidance, a recovery assistant, and richer diagnostics tools including per-section copy helpers and expandable raw payload details for expert troubleshooting.

### Changed
- The dashboard guidance flow is now much clearer across setup, recovery, and diagnostics: onboarding stays available from the header, diagnostics is split into a simpler `Overview` plus `Advanced diagnostics`, and key sections jump directly into the relevant configuration panels.
- Grid view playback cards now use larger album-art thumbnails so artwork fills the media block more effectively.

### Fixed
- Restart, startup, and update flows now stay locked to live backend progress more reliably, including the full finalizing phase and LXC update/restart cycles, with a cache-busting refresh after updates so the browser loads the new UI immediately.
- Disabled-device handling is now consistent across the dashboard and configuration flows: disabling a live device persists instantly, keeps the disabled visuals intact, and survives `Save and restart` without requiring a page refresh first.
- Guidance edge cases are corrected for `All devices disabled` installs and latency review actions, so operators are sent to the correct settings and shown copy that matches the real system state.

## [2.42.0-rc.23] - 2026-03-20

### Added
- Diagnostics cards can now copy their section content to the clipboard for support workflows and reveal raw payload details on demand for expert troubleshooting.

### Changed
- Grid view playback cards now use larger now-playing artwork thumbnails so album art fills more of the media block instead of leaving extra empty space above and below.
- Diagnostics now opens with a clearer `Overview` layer and a separate collapsible `Advanced diagnostics` layer, promoting `Recovery center` as the primary entry point for action.
- Diagnostics copy, card hierarchy, and section density are now tuned for mixed-skill operators: summary cards jump to the relevant section, key cards lead with playback impact before raw telemetry, and direct shortcuts open the relevant configuration surfaces for devices, Bluetooth, Music Assistant, and latency.

## [2.42.0-rc.22] - 2026-03-20

### Fixed
- LXC one-click updates now keep the backend lockout active for the full apply/restart/startup cycle instead of briefly returning to the normal dashboard before the restart begins.
- After the updated bridge comes back on the new version, the web UI now performs a cache-busting page refresh so the browser reloads the latest HTML, JavaScript, and CSS immediately.

## [2.42.0-rc.21] - 2026-03-20

### Fixed
- Disabling a device from the dashboard now also updates the `Configuration → Devices` enabled toggle immediately, so `Save and restart` keeps the device disabled without requiring a page refresh first.
- The `All devices disabled` state now opens onboarding by default again and replaces the generic “Attach your first speaker” copy with guidance for re-enabling a configured device from `Configuration → Devices`.
- The onboarding `Review latency tuning` step now jumps to `Configuration → General`, highlights `PULSE_LATENCY_MSEC`, and focuses the correct field instead of sending operators to device settings.

## [2.42.0-rc.20] - 2026-03-20

### Changed
- Startup lockout copy is now clearer during the final startup grace period: `Finalizing startup` is shown as `Startup 90%`, and the follow-up message uses `Finalizing Startup` instead of `Startup complete`.

### Fixed
- Runtime status snapshots now include each device's global `enabled` flag, so disabling a live device no longer collapses into a plain `Released` state on the next status refresh.
- Disabled cards now keep their disabled status/sink labels and grayscale treatment instead of reverting after the runtime client is torn down.

## [2.42.0-rc.19] - 2026-03-20

### Changed
- The onboarding checklist is now toggleable from the header status badge in every guidance mode, while still opening by default only when no bridge devices are configured.
- Even healthy bridges keep the onboarding checklist available as an on-demand reference instead of dropping it entirely from the guidance payload.

### Fixed
- Completed onboarding steps once again render a visible checkmark inside their success indicator instead of showing only a green circle.

## [2.42.0-rc.18] - 2026-03-20

### Changed
- The onboarding checklist now uses clearer step circles with visible checkmarks for completed steps and ordinal numbers for the remaining steps.
- The header setup/status pill now opens the onboarding checklist directly, so operators can jump into pending setup work from the compact header state.

### Fixed
- Disabled device cards no longer lose their grayscale/inert state on the next live status refresh when `/api/status` omits `enabled` for active runtime devices.
- When configured devices exist but all of them are globally disabled, the dashboard now shows an explicit `All devices disabled` guidance state with a direct path to `Configuration → Devices`.

## [2.42.0-rc.17] - 2026-03-20

### Changed
- Disabled device cards and list rows now render in full grayscale, making the disabled state much more obvious across album art, icons, badges, and controls.
- Backend lockout artwork is now animated, with subtle motion during startup/restart and a gentler pulse for warning/unavailable states.

### Fixed
- HA add-on ingress refreshes no longer get stuck behind a frontend-only `Restoring bridge state` lockout after backend startup has already settled.

## [2.42.0-rc.16] - 2026-03-20

### Fixed
- Restart/startup lockout now stays active for the full live startup path, including single-device status payloads, so the dashboard no longer drops back to the normal UI while startup is still running or during `Finalizing startup`.

## [2.42.0-rc.15] - 2026-03-20

### Fixed
- Backend restart lockout now clears based on the live `Finalizing startup` phase instead of a generic frontend delay, so a normal page refresh no longer looks artificially locked while restart flows still stay protected until startup really settles.
- Devices become immediately inactive after `Disable`: their cards/rows stop reacting to clicks, sliders, transport controls, and settings actions as soon as the operator disables them.
- The Devices Bluetooth scan cooldown is now 10 seconds instead of 30, so operators can retry discovery much sooner.

## [2.42.0-rc.14] - 2026-03-20

### Fixed
- Backend restart/unavailable lockout now stays active for five extra seconds after status would normally clear it, giving the dashboard a short settle time before the full UI becomes interactive again.

## [2.42.0-rc.13] - 2026-03-20

### Fixed
- Restart/runtime lockout now also overrides the onboarding empty-state path, so the main UI is hidden correctly during restart even when the bridge is still in first-run onboarding mode.

## [2.42.0-rc.12] - 2026-03-20

### Fixed
- `More actions` dropdowns used by onboarding guidance, top-level banners, and diagnostics recovery actions now close when the operator clicks elsewhere on the page or presses `Escape`, matching normal menu behavior.

## [2.42.0-rc.11] - 2026-03-20

### Fixed
- Restart progress in the header now follows live backend startup/runtime state instead of a frontend-only scripted sequence, so `Restart complete` is shown only after the bridge is actually usable again.
- While restart/backend lockout is active, the page now keeps a centered runtime-status card in the main content area instead of leaving the body visually empty.

## [2.42.0-rc.10] - 2026-03-20

### Fixed
- Restart and backend-unavailable states now use a true top-level runtime lockout: the dashboard short-circuits normal rendering, clears stale device state, and hides everything except the header while the bridge is still starting or restoring.
- Runtime restore states no longer reuse misleading empty/setup copy such as `Waiting for setup`; the header now reports bridge startup/restoring state explicitly instead.

## [2.42.0-rc.9] - 2026-03-20

### Fixed
- During backend restart or temporary unavailability, the dashboard now hides stale onboarding/recovery content and locks the main UI so only the header plus the backend status banner remain visible until a usable status payload returns.
- Recovery/problem banners are now delayed briefly after startup completes, preventing noisy false alarms while adapters, Bluetooth links, and per-device startup tasks are still settling.

## [2.42.0-rc.8] - 2026-03-20

### Fixed
- HA ingress setups with zero configured bridge devices no longer show a false `Bridge backend is unavailable` banner just because the status payload still carries the legacy `No clients` marker; onboarding/setup guidance stays visible instead of being replaced by a backend-outage warning.
- Onboarding no longer duplicates its primary CTA in the top-right banner actions, keeping step-specific actions inside the expanded checklist cards where the operator is already working.

### Changed
- The Bluetooth `Adapters` configuration card now explicitly explains that it expects local controllers visible inside the bridge runtime, not MAC addresses of remote ESPHome Bluetooth Proxy nodes.
- When onboarding sends the operator into Bluetooth discovery, the `Already paired` section is now loaded and forced open as well, so existing paired speakers are visible immediately alongside the active scan flow.

## [2.42.0-rc.7] - 2026-03-20

### Added
- Empty-state onboarding is now action-oriented instead of read-only: unfinished checklist steps expand into concrete runtime details, targeted guidance, and per-step recommended actions that take operators directly to the relevant setup flow.

### Changed
- Adapter-present but no-device installs now stay in the onboarding empty/setup state, so the dashboard shows `Add first speaker` guidance instead of falling back to the generic waiting screen while setup is still incomplete.
- Recovery Center issue actions, top-level guidance banners, and backend-unavailable placeholders now share a more explicit operator UX model, reducing false empty-state messaging during backend restarts and keeping the same action language across the dashboard.

## [2.42.0-rc.6] - 2026-03-20

### Fixed
- Bluetooth release is now available even while a reconnect is in progress: releasing a speaker safely cancels the in-flight reconnect attempt before stopping the daemon and disconnecting Bluetooth, so operators can intentionally stop recovery without racing the background reconnect loop.
- User-released speakers are now treated as an intentional neutral state instead of a recovery problem, while auto-released speakers remain actionable attention items; the top-level guidance banner also keeps secondary recovery actions behind a compact `More actions` menu.

## [2.42.0-rc.5] - 2026-03-20

### Fixed
- Bluetooth recovery guidance now distinguishes “disconnected but still pairable” from “no longer paired”: reconnecting/unpaired devices recommend re-pair instead of reconnect, and the top-level recovery banner now includes reconnect attempt counts plus remaining attempts before auto-release when a threshold is configured.
- Auto-released devices are now labeled consistently as `Auto-released` in the UI, and release persistence is kept separate from global `enabled=false`, so BT-released devices no longer come back after restart as globally disabled devices.

## [2.42.0-rc.4] - 2026-03-20

### Added
- Added a unified operator-guidance contract and `/api/operator/guidance` endpoint, and embedded the same guidance payload into `/api/status`, SSE status updates, `/api/diagnostics`, and bugreport exports so the dashboard, diagnostics, and support flows all speak the same top-level guidance language.

### Changed
- Phase 2.1 is now live in the web UI: the large onboarding checklist only stays visible in the true empty state, non-empty installs surface setup/recovery progress through header status plus one primary attention banner, repeated issue groups now offer bulk reconnect/reclaim actions, and both onboarding/recovery guidance can be dismissed and restored from General settings without touching `config.json`.

## [2.42.0-rc.3] - 2026-03-20

### Added
- Added a recovery assistant contract and a new `/api/recovery/assistant` surface that group active issues by severity, recommended action, recovery traces, latency guidance, and a known-good test path derived from live bridge state.
- The web UI now shows a live recovery banner and a dedicated diagnostics recovery center with safe rerun actions, per-device recovery traces, latency-assistant hints, and guided “known-good” checks for isolating routing versus Music Assistant problems.

### Changed
- `/api/diagnostics` and bugreport full-text exports now embed recovery-assistant data alongside onboarding and device health, so downloaded reports start with actionable issue summaries instead of only raw status tables.
- Phase 2’s recovery UX is now additive and snapshot-driven: the frontend consumes explicit backend recovery data rather than inferring recovery guidance from scattered flags and event fragments.

## [2.42.0-rc.2] - 2026-03-20

### Added
- Device status payloads now include an explicit capability model grouped by operator-facing domains, with `supported`, `currently_available`, `blocked_reason`, and `safe_actions` for key bridge controls.

### Changed
- Core playback and recovery controls in the web UI now prefer backend-derived capabilities over ad-hoc frontend guesses, so reconnect, release/reclaim, play/pause, volume, mute, and queue gating explain themselves more consistently.
- Diagnostics device entries now include capability data alongside health summaries and recent events, so support flows can reason about “what is possible right now” instead of only current raw state.

## [2.42.0-rc.1] - 2026-03-20

### Added
- The web UI now shows a persistent onboarding checklist card with ordered setup steps, live progress, success checkpoints, and direct links into the relevant Bluetooth, device, Music Assistant, and diagnostics surfaces.

### Changed
- `/api/onboarding/assistant` now exposes a richer checklist-oriented payload, so onboarding and diagnostics can explain the current blocker, the next best action, and which first-playback milestones have already been reached.
- Operator setup guidance now follows the first Phase 2 UX model: setup is framed as an explicit “finish these steps” flow instead of leaving operators to infer readiness from scattered status widgets alone.

## [2.41.0-rc.2] - 2026-03-20

### Changed
- ROADMAP Phase 1 integration cleanup is now complete on `main`: route modules read runtime state through dedicated bridge/MA/job/adapter services, while `state.py` remains as a compatibility facade instead of the practical ownership center.
- Bridge lifecycle contracts are now locked down more explicitly with startup/shutdown integration coverage and README-level operator documentation for lifecycle events, diagnostics/telemetry surfaces, IPC protocol guarantees, and runtime hook behavior.

### Fixed
- Adapter-name caching now follows the active `config.CONFIG_FILE` path at load time and avoids repeated disk reads when the configured adapter-name set is legitimately empty.

## [2.41.0-rc.1] - 2026-03-20

### Added
- New runtime telemetry and event hook surfaces: `/api/bridge/telemetry` exposes bridge/subprocess resource data, and `/api/hooks` lets operators register runtime-scoped webhooks with delivery history for internal bridge/device events.
- Device event normalization now captures recent Bluetooth/runtime/MA transitions more consistently, so diagnostics and health summaries can explain degraded and recovering devices from recent event history instead of only current flags.

### Changed
- ROADMAP Phase 1 and Phase 2 runtime foundation work is now live on `main`: route read paths are snapshot-first, device inventory is owned by the canonical `DeviceRegistry`, startup/shutdown publication is tightened around `BridgeOrchestrator`, and parent/daemon communication now uses explicit IPC envelopes.
- Config lifecycle handling is now schema-aware end-to-end across load/save/import/export/Home Assistant translation paths, with shared migration/write helpers and safer preservation of persisted MA credentials plus runtime state.
- Diagnostics, onboarding, and status-adjacent APIs now reuse normalized snapshot/telemetry surfaces more consistently instead of mixing direct raw-state reads with duplicated enrichment logic.

### Fixed
- `/api/diagnostics` no longer re-runs expensive environment/subprocess collection when embedding telemetry, reducing duplicate `ps`/subprocess probing on lower-power systems.
- Bug reports now redact persisted OAuth tokens and runtime-state fields using the shared sensitive-key policy, preventing newly added config secrets from leaking into generated reports.
- Runtime hook registration now rejects loopback/private/link-local targets and invalid non-numeric timeout payloads, closing SSRF-prone and 500-shaped failure paths.
- Persisted `LAST_SINKS` entries now normalize MAC keys consistently during write/load pruning, so cached Bluetooth sink mappings no longer disappear because of lowercase or whitespace-padded MAC keys.
- Device-event helper annotations now accept canonical `DeviceEventType` values directly, aligning typing with the runtime call sites used by Bluetooth and Music Assistant event publishers.

## [2.40.6] - 2026-03-19
### Changed
- GitHub Releases are now a stable-only surface: RC/Beta update discovery uses Git tags plus the tagged `CHANGELOG.md`, while Home Assistant add-on directory sync runs directly on every stable/RC/beta tag push without depending on a prerelease GitHub release object.
- High-frequency bridge control routes and long-running Music Assistant/update actions now avoid blocking Flask request threads: MA discovery/rediscovery, update checks, and queue commands use async job polling or optimistic completion flows instead of waiting synchronously in the request path.
- Home Assistant add-on mode now treats the web UI ingress port and installed delivery track as fixed channel properties, so the configuration UI presents them as read-only channel information instead of editable update-track settings.
- The theme switcher now has an explicit three-mode cycle (`Auto`, `Light`, `Dark`) instead of only manual light/dark toggling, and both the login page and the main dashboard now bootstrap the same saved theme mode consistently.
- Top-of-page warnings now use a shared stacked notice-card layout with consistent icon/title/body/CTA structure, so security and Music Assistant notices match the rest of the dashboard card system and stack cleanly on mobile.
- The local demo now defaults to a more realistic signed-in header state, showing a user/logout block plus a Music Assistant token notice so preview screenshots better reflect the intended top-bar layout and onboarding guidance.
- Home Assistant add-on update track selection is now tied to the installed add-on slug, so the add-on options no longer expose `update_channel` switching and the bridge UI treats track/update guidance as read-only information.
- Home Assistant add-on mode now treats the web UI port as a fixed ingress property of the installed track and shows that port as read-only in Configuration, while leaving `base_listen_port` configurable for Sendspin player listeners.

### Fixed
- Existing LXC installs can update onto the prerelease tag-based channel flow again: runtime update checking no longer imports `scripts.release_notes`, and the LXC install/upgrade snapshot sync now copies the `scripts/` directory so staged validations keep matching the real application tree.
- Music Assistant beta transport compatibility is restored across solo players and groups: `next` / `previous` prefer player-level commands where supported, and solo `shuffle` / `repeat` now fall back to legacy `up...` queue ids while treating MA `error_code` responses as real command rejections.
- Home Assistant and standalone UI polish: add-on profile/group-settings links use ingress-safe URLs, the signed-in user link opens in a normal new tab, and the standalone `Web UI port` helper text is short enough to stay on one line.
- The Music Assistant warning notice no longer appears when the runtime bridge integration is already connected, even if the saved-token validation probe disagrees.
- Header action links in the top-right corner once again keep visible spacing between their icons and labels.
- The theme switcher's `Auto` icon now renders as a visible circled `A` instead of collapsing into a filled circle in the header button.
- Hidden notice cards now stay truly hidden even when the shared notice layout applies `display: grid`, preventing duplicate Music Assistant notices from appearing in demo.
- The header utility area now includes a visible divider between the theme toggle and the user/logout controls, so the top-right actions read as distinct groups again.
- The update-available badge no longer reuses RC/beta channel tinting; prerelease text coloring remains on the current-version badge only.
- Password and backend log-level settings no longer report success when config persistence fails; runtime log-level propagation is only attempted after the config write succeeds.
- Login rate-limiting behind trusted Home Assistant ingress proxies now uses validated forwarded client identity instead of collapsing all users into the proxy IP bucket.
- Home Assistant add-on sessions now hide the logout button and route Music Assistant profile/group-settings links through add-on ingress instead of direct host/IP URLs.
- Music Assistant beta transport skip controls now prefer player-level `next` / `previous` commands for normal player IDs while keeping the legacy queue fallback, so solo-player skip actions work again against newer MA beta builds.
- Home Assistant add-on polish: the ingress port field is now clearly read-only/shaded, its helper copy is shorter, and clicking the signed-in username opens the profile in a normal new browser tab instead of a popup-style window.
- Music Assistant beta queue mode controls now work again for solo bridge players: `shuffle` / `repeat` treat MA `error_code` replies as real rejections and fall back from modern solo player ids to legacy `up...` queue ids when that is the actual queue target.
- Standalone Configuration now uses a shorter `Web UI port` helper so the port description fits on one line without wrapping.

### Added
- Home Assistant add-on ingress sessions can now try to obtain a long-lived Music Assistant token automatically when the UI opens, with a default-enabled opt-out toggle in Configuration → Music Assistant.
- The web UI now shows a warning banner when Music Assistant is discoverable but the bridge integration is still missing or using an invalid token, with a shortcut into the Music Assistant configuration section.

## [2.40.5] - 2026-03-18
### Added
- Bridge config, web UI, and Home Assistant add-on options now support manual top-level `WEB_PORT` and `BASE_LISTEN_PORT` overrides. In Home Assistant add-on mode, `WEB_PORT` opens an additional direct host-network listener while the fixed ingress endpoint keeps using the channel default port.

### Changed
- Home Assistant release engineering now supports safer multi-track distribution: prerelease add-on variants use distinct default ingress/player port ranges, manual startup defaults, channel-specific branding, and HA-safe prerelease notices so parallel stable/RC/beta installs are easier to distinguish and safer to run on one HAOS host.
- The GitHub release workflow now builds the release body from the matching `CHANGELOG.md` section and uses GitHub-generated notes only as an optional supplement, preventing empty autogenerated releases.
- Header version badges and discovered-update badges now highlight prerelease channels directly in the UI: RC builds use yellow styling and beta builds use red styling
- Home Assistant add-on channel variants can now run side by side on the same HAOS host because stable, RC, and beta installs use distinct default ingress ports and Sendspin listener port ranges while still honoring explicit port overrides
- RC and beta Home Assistant add-on variants now default to manual startup and use channel-specific branding in the store/sidebar so prerelease tracks are easier to distinguish from the stable add-on

### Fixed
- Music Assistant album artwork now loads correctly through Home Assistant ingress because artwork proxy URLs stay relative to the active add-on origin instead of escaping to the Home Assistant root.
- Solo-player Music Assistant transport controls now keep working when Music Assistant syncgroup discovery is empty because queue commands respect an explicit solo queue ID instead of requiring `ma_groups` to be populated first.
- Header version/update indicators now tint only the RC/Beta version text instead of coloring the entire badge, and Home Assistant add-on info/docs now render prerelease notices correctly through HA-safe badge markdown.
- Home Assistant add-on config validation no longer treats optional manual `web_port` / `base_listen_port` overrides as required fields, because unset values are now omitted from add-on defaults and Supervisor option sync payloads instead of being sent as `null`.

## [2.40.4] - 2026-03-18

### Added
- A packaged-runtime smoke checker plus CI/build workflow smoke steps now validate that released Docker and Home Assistant add-on images still contain the required runtime modules and can execute the HA options translation path before publication completes

### Changed
- Home Assistant prerelease channel publishing is now aligned around the current repository itself: the stable addon stays in `ha-addon/`, prerelease variants sync into `ha-addon-rc/` and `ha-addon-beta/` when those channel tags exist, and the stable slug remains unchanged for analytics continuity
- Home Assistant update surfaces and documentation now distinguish the installed addon track from the in-app `update_channel` preference so saving `rc` or `beta` no longer implies that the installed addon already switched tracks

### Fixed
- Music Assistant queue controls against MA `2.7.11` stable no longer fail with `no queue available` for solo Sendspin players because queue resolution now prefers the modern `player_id == queue_id` path for `sendspin-*` players while keeping the legacy `up<uuid-without-hyphens>` fallback for older queue IDs

## [2.40.3] - 2026-03-18

### Fixed
- Docker and Home Assistant add-on images now copy all top-level Python modules from the repository root instead of a hand-maintained file list, fixing the `ModuleNotFoundError: No module named 'bridge_orchestrator'` startup regression exposed by the `2.40.2` image
- HA add-on startup diagnostics now point at `/data/config.json` before the main process starts, so addon logs no longer report a misleading `/config/config.json not found` message during Home Assistant boot

## [2.40.2] - 2026-03-18

### Fixed
- Home Assistant add-on startup now works again after the `2.40.1` update because `scripts/translate_ha_config.py` restores access to the repository root before importing shared config helpers, so the addon no longer crashes with `ModuleNotFoundError: No module named 'config'` during HA options translation

## [2.40.1] - 2026-03-18

### Added
- Config, API, and update surfaces now support an explicit `UPDATE_CHANNEL` setting with `stable`, `rc`, and `beta` options so standalone installs and Home Assistant add-on configs can choose their preferred release lane without changing the main runtime contract
- The standalone web UI now exposes an update-channel selector with confirmation/warning copy for `rc` and `beta`, making prerelease opt-in explicit before operators leave the stable lane
- Home Assistant add-on options, translations, docs, and config translation now carry the same `update_channel` setting through to the runtime config

### Changed
- `services/update_checker.py` now resolves releases from the GitHub releases list by channel-aware semver matching (`stable`, `rc`, `beta`) instead of relying on the stable-only `releases/latest` endpoint
- `/api/update/check`, `/api/update/info`, and `/api/update/apply` now return channel-specific release metadata, warnings, and runtime-specific upgrade instructions for Docker, systemd/LXC, and Home Assistant environments
- Docker publish and GitHub release workflows now split stable, rc, and beta distribution lanes: stable continues from `vX.Y.Z`, rc comes from `vX.Y.Z-rc.N` tags on `main`, and beta comes from the `beta` branch or `vX.Y.Z-beta.N` prerelease tags

### Fixed
- Home Assistant sign-in for external Music Assistant servers now works again against current Music Assistant stable and beta builds because the bridge accepts the newer redirect-based `/auth/authorize` flow and the newer JSON-RPC `auth/authorization_url` response shape instead of assuming the legacy auth bootstrap payload only

## [2.40.0] - 2026-03-18

### Added
- Repository-level `ROADMAP.md` and execution backlog documentation so the multi-release architecture plan from `2.33.x` through `2.40.x` is captured alongside the shipped implementation waves
- Shared status/read-model snapshots for bridge status surfaces, including per-device `health_summary`, `recent_events`, and a centralized snapshot service used by status, groups, SSE, and later diagnostics surfaces
- Bridge-wide startup progress snapshots plus additive `/api/startup-progress`, `/api/status`, `/api/diagnostics`, and SSE exposure so operators can see startup phase transitions instead of waiting for an opaque ready/not-ready flip
- Explicit runtime-info and mock/demo runtime snapshots, including metadata about simulated layers registered by `demo.install()`, so diagnostics can explain when Bluetooth/runtime behavior is mocked
- Explicit `CONFIG_SCHEMA_VERSION` handling in `config.py`, including legacy-config backfill so loaded configs are transparently persisted with the current schema version for future migration work
- Shared `services.ipc_protocol` helpers with `IPC_PROTOCOL_VERSION` so parent↔subprocess JSON-line messages and daemon bootstrap params now carry an explicit protocol contract
- Internal contract versions are now exposed through shared bridge system info, `/api/version`, and diagnostics payloads so operators can see the active config schema and IPC protocol surfaces at runtime
- New `services.lifecycle_state` helpers so bridge-wide startup progress, MA integration publication, main-loop publication, and startup completion now have an explicit service seam instead of being scattered across `BridgeOrchestrator`
- New `services.ma_integration_service` helpers so Music Assistant URL/token resolution, syncgroup discovery, and optional monitor startup can evolve independently from orchestrator lifecycle wiring
- New `services.playback_health` helpers so zombie-playback watchdog state and restart thresholds are owned by a focused monitor instead of living directly on `SendspinClient`
- New `services.subprocess_stderr` helpers so daemon `stderr` classification and crash-like status publication can evolve independently from `SendspinClient`
- New `services.subprocess_ipc` helpers so daemon stdout parsing, protocol-version warning policy, and log/status message dispatch can evolve independently from `SendspinClient`
- New `services.subprocess_command` helpers so daemon stdin command serialization and protocol-version envelopes can evolve independently from `SendspinClient`
- New `services.subprocess_stop` helpers so daemon reader-task cancellation and graceful stop/kill flow can evolve independently from `SendspinClient`
- New `services.status_event_builder` helpers so structured device-event derivation can evolve independently from `SendspinClient`
- New `services.internal_events` publisher so bridge-internal runtime events can be routed through a lightweight in-process event bus before persistence or diagnostics consumers observe them
- New `services.config_validation` helpers so uploaded config payloads can be validated through an explicit service that reports structured errors, warnings, and additive normalization before persistence
- New `services.onboarding_assistant` helpers so operator-facing setup guidance can be derived from preflight checks, configured devices, sink state, MA auth status, and latency settings

### Changed
- Routine Bluetooth reconnect warnings are now ignored by log analysis so diagnostics and issue-reporting surfaces stay focused on actionable failures during normal reconnect churn
- `services.bluetooth` now persists `device enabled/released` state through the bound config path consistently, removing a path-mismatch edge case between runtime persistence and tests
- Parent↔subprocess IPC is now versioned end-to-end: daemon status/log envelopes, parent command envelopes, and daemon startup params all include `protocol_version` while remaining backward-compatible with legacy messages that omit it
- Bridge bootstrapping now runs through the dedicated `BridgeOrchestrator`, which incrementally took ownership of runtime initialization, web startup, shutdown, Music Assistant bootstrap, task assembly, runtime execution, device initialization, option normalization, and final lifecycle sequencing without changing external behavior
- Added a new `services.device_registry` read-side snapshot service and moved low-risk status/helper routes onto it so the UI surfaces depend less on direct global client-list access
- `routes/api_config.py` now uses the shared device-registry snapshot service for config enrichment, adapter-removal lookups, and log-level propagation instead of reading the global client list directly
- `routes/api_ma.py` now builds MA host inference, rediscovery player payloads, queue-target inference, and debug client dumps from shared device-registry snapshots, also fixing one rediscovery path that previously passed only player names instead of MA discovery payload objects
- `routes/api.py` now resolves volume, mute, group pause, and per-player pause/play targets from shared device-registry snapshots instead of reading the global client list directly
- `services/ma_monitor.py` now reads active bridge clients through the shared device-registry snapshot service for syncgroup queue discovery, solo queue discovery, stale identity reconciliation, and WS group refresh payload assembly
- `BridgeOrchestrator` now delegates startup-state publication to `BridgeLifecycleState` for config startup, executor readiness, web client publication, runtime/device inventory, MA integration publication, and final startup completion without changing external behavior
- Added focused lifecycle-state and orchestrator delegation coverage so the new service seam is locked down before larger `2.37.x` lifecycle extractions
- `BridgeOrchestrator` now delegates MA bootstrap work to `BridgeMaIntegrationService`, keeping lifecycle publication in the orchestrator while moving MA-specific URL autodetect, syncgroup discovery, and monitor startup into a dedicated service
- Added focused `ma_integration_service` coverage and orchestration delegation tests so the new MA service seam is validated before deeper `2.37.x` runtime extractions
- `SendspinClient` now delegates zombie-playback session tracking and restart-threshold logic to `PlaybackHealthMonitor`, while keeping compatibility through temporary proxy properties so existing diagnostics and callers keep working unchanged
- Added focused playback-health tests plus runtime regression coverage to lock down the new watchdog seam before larger daemon/process extractions
- `SendspinClient` now delegates subprocess `stderr` reading and line classification to `SubprocessStderrService`, while keeping a thin compatibility proxy for existing tests and internal call sites
- Added focused subprocess-stderr tests and client delegation coverage to lock down the new daemon logging seam before deeper process-lifecycle extractions
- `SendspinClient` now delegates daemon stdout/IPC parsing, protocol warning policy, and log/status message dispatch to `SubprocessIpcService`, while retaining local volume-persist handling around status updates
- Added focused subprocess-IPC tests and client delegation coverage to lock down the new daemon stdout seam before deeper process-lifecycle extractions
- `SendspinClient` now delegates daemon stdin command writing to `SubprocessCommandService`, while keeping `_send_subprocess_command()` as a thin compatibility proxy for routes, Bluetooth hooks, and tests
- Added focused subprocess-command tests and client delegation coverage to lock down the new daemon stdin seam before larger lifecycle extractions
- `SendspinClient` now delegates reader-task cancellation and graceful subprocess stop/kill logic to `SubprocessStopService`, while keeping `stop_sendspin()` as a thin coordinator that still owns the final status reset
- Added focused subprocess-stop tests and client delegation coverage to lock down the new stop/shutdown seam before extracting higher-level restart lifecycle flows
- `SendspinClient` now delegates pure status-transition event derivation to `StatusEventBuilder`, keeping `_update_status()` responsible only for state mutation and event persistence
- Added focused status-event builder tests while preserving existing runtime/API regression coverage for recent events and health summaries
- Device operational events can now be published through a shared internal event bus via `state.publish_device_event()`, with the default subscriber persisting them into the existing per-device diagnostics ring buffer
- `SendspinClient` now publishes its structured device events through the internal event bus instead of writing directly to the ring buffer, laying the groundwork for broader 2.38.x event consumers without changing diagnostics output
- Daemon subprocesses can now emit explicit `type: "error"` IPC envelopes for fatal startup/parameter failures, in addition to the legacy log output path
- Parent-side IPC handling now consumes structured daemon error envelopes by updating `last_error` / `last_error_at` directly from stdout messages, while preserving compatibility with the older stderr/log-based behavior
- `/api/config/upload` now delegates validation to the shared config-validation service, returns structured `errors`/`warnings` payloads for invalid imports, and applies additive normalization such as schema-version backfill and uppercase MAC canonicalization before saving
- `POST /api/config` now also delegates baseline schema validation to the shared config-validation service, persists `CONFIG_SCHEMA_VERSION`, and returns structured validation warnings/errors consistently with the upload path before continuing route-specific coercion and save logic
- New dry-run `POST /api/config/validate` surface now exposes explicit config validation results, warnings, and normalized preview payloads without persisting changes, giving the upcoming 2.39.x operator/UI work a stable reporting contract
- New `GET /api/onboarding/assistant` endpoint now exposes actionable operator guidance for Bluetooth availability, audio availability, sink verification, Music Assistant auth state, and latency calibration using a dedicated service layer, while `/api/preflight` now reuses a shared collector instead of duplicating the same runtime checks inline
- `/api/diagnostics`, `/api/bugreport`, and diagnostics text exports now include the onboarding assistant payload so setup guidance travels with the richer support/bugreport surfaces instead of being isolated to a standalone endpoint

### Fixed
- Added focused demo-runtime helper coverage so mock/demo support paths are regression-tested alongside the production runtime contracts introduced in `2.34.x`

## [2.32.12] - 2026-03-17

### Fixed
- GitHub Actions lint runs no longer fail on a stale `noqa` mismatch between local `pre-commit` Ruff settings and the repository CI `ruff check` configuration
- Release Docker images built with an explicit `SENDSPIN_VERSION` now install `sendspin` with its runtime dependencies, so built-image smoke tests no longer fail on missing `aiosendspin` or `av`

### Changed
- Local `pre-commit` Ruff now ignores `UP038` in the hook itself instead of relying on source-level suppression, keeping local Python 3.9 development compatible with the repository CI lint path

## [2.32.11] - 2026-03-17

### Changed
- The dashboard now defaults to `list view` for new sessions, while still honoring any previously saved user layout preference from `localStorage`

### Fixed
- GitHub Actions release preparation now installs the required D-Bus development packages before resolving the packaged `sendspin` version, avoiding `dbus-python` metadata failures
- The CI smoke-test job now installs the PortAudio runtime library before checking `sendspin` compatibility, preventing false failures on runners without audio libraries preinstalled
- The Docker build dependency branch now uses a hadolint-friendly `elif` flow for release-specific `sendspin` installs without changing the resulting package set

## [2.32.10] - 2026-03-17

### Changed
- GitHub releases are now created by a dedicated manual workflow that defaults to the latest tag, can target any tag explicitly, syncs `ha-addon/config.yaml` only during release, and generates cumulative release notes from the previous published release
- The dashboard filter toolbar now stays visible even when only a single player is present, while bulk selection/actions remain hidden until multiple players are available
- Card-view `repeat one` now uses an inline icon variant with the numeral inside the repeat symbol instead of a separate visual badge overlay

### Fixed
- Crash-like subprocess `stderr` is no longer silently downgraded to plain warnings; bugreports, diagnostics, and the `Report an Issue` indicator now share the same issue-severity model
- Card-view `shuffle` / `repeat` controls now visibly reflect their active state, and the repeat icon updates in place when switching between `off` / `all` / `one`

### Added
- Runtime dependency fingerprints for `sendspin`, `aiosendspin`, `av`, and related packages in startup logs, diagnostics, bugreports, and `/api/version`
- Real `sendspin` compatibility smoke checks and prerelease Docker/CI gates so release images are validated against the installed runtime dependency set before publication

## [2.32.9] - 2026-03-17

### Fixed
- Home Assistant add-on startup no longer crashes on environments where the installed `sendspin` package removed the `use_hardware_volume` argument from `DaemonArgs`
- The daemon subprocess now filters its startup kwargs against the installed `DaemonArgs` signature, so the bridge remains compatible across `sendspin` builds instead of failing before any player comes up

### Added
- Regression coverage for daemon-argument compatibility filtering so unsupported kwargs are dropped while still preserving supported ones

## [2.32.8] - 2026-03-17

### Changed
- Music Assistant queue routing now separates the dashboard/cache state key from the real MA target queue ID, so grouped players keep using syncgroup queues while solo universal-player bridges target their own `up...` queue correctly
- Queue-control apply state now disables transport buttons temporarily without the extra pending highlight, keeping both card and list views calmer while a command is in flight

### Fixed
- Solo-player transport controls on live deployments now work again even when the page still holds stale MA syncgroup metadata; the backend can fall back to the active local player queue instead of sending commands into the wrong MA target
- Proxmox hotfix rollouts no longer leave MA queue commands broken because the `routes/api_ma.py` and `state.py` pending-state contract is aligned again for `accepted_at` / `ack_latency_ms`
- Repeat no longer trips the queue-command path by eagerly evaluating seek-specific integer conversion while building the MA action payload

### Added
- Regression coverage for solo-player queue resolution, stale syncgroup fallback, non-seek repeat routing, and the updated backend queue-command response flow

## [2.32.7] - 2026-03-16

### Changed
- Music Assistant queue commands now return structured backend-driven responses with `op_id`, `syncgroup_id`, pending-state metadata, and predicted `ma_now_playing` snapshots instead of relying on frontend-only optimistic mutations
- MA queue commands now use the persistent monitor connection as the authoritative hot path; interleaved `player_queue_updated` / `player_updated` events are deferred and flushed after command acknowledgements instead of being silently dropped
- armv7 Docker publishing now treats GitHub Actions cache-export failures as non-fatal so a successfully pushed image does not turn the release workflow red during the post-build cache step

### Fixed
- MA now-playing state is no longer cleared on short monitor disconnects; the backend keeps the last confirmed snapshot, marks it stale/disconnected, and preserves pending/error metadata for the UI
- Queue-control responsiveness and reconciliation are more deterministic because the UI now consumes backend-predicted MA state instead of mutating `dev.ma_now_playing` locally and waiting for a later poll to catch up

### Added
- Regression coverage for MA pending-state transitions, structured `/api/ma/queue/cmd` responses, monitor-unavailable fast-fail behavior, and deferred processing of interleaved MA queue events

## [2.32.6] - 2026-03-16

### Changed
- Card view now places playback progress below the current-track metadata instead of beside it, giving track details more room and aligning the information stack more closely with Music Assistant
- Expanded list rows now add a text-only `Now playing` badge, larger artwork, and a slower Music Assistant-style equalizer for clearer live playback context
- Dashboard bulk `Reconnect all` / `Release all` actions now use the same action-button styling as the per-device reconnect/release controls

## [2.32.5] - 2026-03-16

### Changed
- Expanded list playback now uses a tighter two-block layout: artwork + current-track metadata stay compact on the left, while queue neighbors, transport controls, and progress align in a dedicated playback rail
- Previous/next queue previews in expanded list rows now render track, artist, and album on separate lines for easier scanning

### Fixed
- Shuffle/repeat controls now update immediately in the UI, and repeat exposes distinct `off` / `all` / `one` visual states instead of collapsing active modes together
- Transport, queue, mute, and volume controls are now disabled consistently when Sendspin, Music Assistant, or the audio sink state does not support the action, with matching frontend guards against stale clicks

## [2.32.2] - 2026-03-16

### Changed
- LXC install and upgrade scripts now pull a GitHub archive snapshot and sync the runtime tree recursively instead of relying on hard-coded file download lists that can drift from the repo layout
- One-click update and background auto-update on native LXC/systemd installs now launch `upgrade.sh` through `systemd-run --no-block` and pass the detected release ref, so upgrades are pinned to the intended tag instead of defaulting silently to `main`
- GitHub traffic archival now captures richer repository/release statistics, and the docs site now exposes that archived data on a simple public stats dashboard in English and Russian

### Fixed
- LXC upgrades now stage the new application tree, validate imports before swap, restart the service, run local smoke checks, and automatically roll back if the upgraded service fails to come back cleanly
- Existing native LXC update scripts now include the runtime modules that previously caused post-update crashes such as missing `services.ma_artwork` / `services.ma_discovery`
- The enlarged album-art preview now consistently renders above filter/group-action chrome in both card and list views, including the previously clipped list layout
- The armv7 Docker build path now installs an `av` version compatible with the current `aiosendspin` dependency set, fixing the GitHub Actions armv7 image build

### Added
- Regression coverage for detached upgrade launch, release-tag forwarding, and guardrails that ensure the LXC scripts keep using archive-based recursive sync logic
- A lightweight GitHub Pages stats dashboard for archived traffic, release downloads, referrers, popular paths, and current repository snapshot metrics

## [2.32.0] - 2026-03-16

### Changed
- Dashboard playback UI now aligns card and list views around shared Music Assistant-style helpers, including tighter equalizer/metadata layout, hover-reveal card actions, slimmer volume sliders, left-aligned card selection, and cleaner numeric volume labels
- Expanded list rows now mirror Music Assistant more closely with artwork-adjacent current-track metadata plus queue-neighbor previews and transport/shuffle/repeat controls arranged around the active track context

### Fixed
- MA queue neighbor metadata is now backfilled via `player_queues/items` when `player_queues/all` omits previous/next items, so the UI no longer falls back to false `Queue start` / `Queue end` placeholders while real neighbors exist
- Card and list playback progress now initialize deterministically and reject stale elapsed snapshots for the same track, eliminating the full-width flash and backward jumps in progress/time displays
- Diagnostics now expose playing state together with parsed PulseAudio sink-input `application_*` / `media_*` metadata, making live audio-routing issues easier to inspect

### Added
- Regression coverage for queue-neighbor hydration, artwork proxy signing/origin validation, and diagnostics sink-input parsing

## [2.31.11] - 2026-03-16

### Fixed
- Music Assistant album art now loads through a bridge-hosted same-origin proxy route, so covers render again in the dashboard without weakening the frontend URL safety checks
- Artwork proxying resolves relative MA image paths against the configured MA base URL, forwards the MA bearer token when needed, and rejects foreign origins instead of turning the bridge into an open fetch proxy

### Added
- Regression tests for now-playing artwork URL wrapping and the `/api/ma/artwork` proxy happy-path / origin-rejection behavior

## [2.31.10] - 2026-03-16

### Changed
- Config loading now normalizes key integer and boolean settings on read, canonicalizes configured device MACs, and prunes orphaned `LAST_VOLUMES` entries so runtime state stays consistent with the current device list
- The web UI and README now document degraded-state behavior for duplicate MACs, unresolved Bluetooth adapters, and corrupt `config.json` recovery

### Fixed
- Bluetooth adapter resolution no longer silently falls back to `hci0`; when adapter lookup fails, the bridge keeps D-Bus disabled for that device and falls back to bluetoothctl polling instead of targeting the wrong controller
- Duplicate Bluetooth MAC entries in `BLUETOOTH_DEVICES` are now filtered before runtime startup so one physical speaker cannot spawn two competing clients
- Zombie playback detection now resets per playback session, so “playing without audio” can still be recovered even after a previous successful stream in the same subprocess lifetime
- Corrupt `config.json` files now produce a best-effort `config.json.corrupt-*` backup before defaults are used, and delayed volume persistence no longer writes state for removed devices

### Added
- Regression tests for unresolved adapter fallback, duplicate MAC filtering, zombie watchdog session resets, corrupt config backup handling, and volume/config normalization edge cases

## [2.31.9] - 2026-03-16

### Changed
- **Config API hardening** — normalized known numeric config fields on save, added reusable config-response helpers, and split the `/api/config` GET response assembly into a dedicated helper to keep the route logic smaller and safer
- **Configuration UX** — clarified in the web UI and README which settings apply immediately and which still require `Save & Restart`

### Fixed
- **Diagnostics parsing** — made `pactl`, `bluetoothctl`, and `/proc/meminfo` parsing defensive so malformed or truncated external command output no longer risks `IndexError` during diagnostics/preflight collection
- **Config export secrecy** — `/api/config/download` now produces a share-safe export with password hashes, app secrets, and MA tokens removed instead of returning the raw secret-bearing file
- **Subprocess shutdown race** — `SendspinClient` now snapshots the daemon process/stdin handle before sending commands and uses a thread-safe client snapshot during graceful shutdown
- **Bluetooth churn tracking** — reconnect timestamps are now guarded by a lock so churn-window pruning and threshold checks cannot observe partially updated state

### Added
- **Regression coverage** — added focused tests for defensive diagnostics parsing, config export redaction, numeric config normalization, subprocess command TOCTOU handling, and Bluetooth churn isolation

## [2.31.8] - 2026-03-14

### Fixed
- **Empty-state adapter shortcut** — fixed the redesigned dashboard CTA so `No Bluetooth adapter detected` now jumps to `Configuration → Bluetooth`, opens the adapters card, and prepares a manual adapter row instead of relying on the pre-redesign layout
- **Empty-state scan shortcut** — fixed the `No Bluetooth devices configured` CTA so it now opens `Configuration → Devices → Discovery & import` and starts Bluetooth scanning from the correct redesigned section

## [2.31.7] - 2026-03-14

### Fixed
- **HA login with MFA/TOTP** — fixed the direct Home Assistant login flow so the second-step authenticator form now preserves a valid CSRF token; entering the TOTP code no longer fails with `Invalid session. Please try again.`
- **Regression coverage** — added an auth test that exercises the full `credentials -> MFA -> success` flow to prevent the TOTP step from regressing again

## [2.31.6] - 2026-03-14

### Added
- **Configuration controls** — added `Cancel` to discard unsaved changes, plus new security/runtime settings for session timeout, brute-force protection, and the Music Assistant WebSocket monitor
- **Device management shortcuts** — adapter badges now jump straight to `Configuration → Bluetooth`, custom adapter names are editable, and Music Assistant sync-group badges open the matching MA settings page in a new tab
- **Runtime visibility** — surfaced per-device delay in both card and list views and expanded the list view to expose the same key runtime badge family as the card view

### Changed
- **Configuration UI** — refactored the settings area into a consistent card-based layout with unified headers, helper text, section actions, and a cleaner devices / Bluetooth / MA hierarchy
- **Dashboard polish** — aligned header, cards, list rows, badges, icons, hover actions, and transport/media blocks with the redesign mockup and a shared badge system
- **List view behavior** — default to list view when more than 6 devices are present, remember the user's view choice, add sorting by adapter, and reuse the same adapter/status badge styling as card view

### Fixed
- **Badge consistency** — resolved list/card group badge drift, row-level badge misalignment, duplicated status indicators, and empty placeholder dash badges when sync/runtime data is unavailable
- **Interaction regressions** — fixed card hover squeeze, muted-state color feedback, MA links opening in the same tab, settings gear placement/visibility, and list-row media/action separation
- **List layout** — reduced duplicate routing text, removed redundant `sink ready` noise, narrowed the list volume slider, and kept delay/status/adapter/group badges visually aligned without overlap

## [2.31.0] - 2026-03-14

### Changed
- **UI redesign** — complete visual overhaul of device cards, header, and toolbar aligned with Home Assistant / Music Assistant design guidelines
- **Device cards** — new card layout with speaker icon, SVG chip indicators (BT rune, MA house logo, chain-link sync), single-row transport controls + volume slider, now-playing section with album art
- **Header** — user icon + username before sign-out (exit-door SVG icon), BT/MA SVG icons in health indicator pills
- **Toolbar** — split into Filter Bar (group/adapter/status filters + grid/list view toggle) and Action Bar (select-all, group volume, mute/pause/reconnect/release)
- **Icons** — replaced all Unicode/emoji icons with consistent MDI-style SVG icons throughout the interface
- **Volume slider** — MA-style colored track fill via CSS custom property `--slider-fill`

### Added
- **View toggle** — switch between grid and list layout for device cards
- **Adapter filter** — filter devices by BT adapter (hci0, hci1, etc.)
- **Status filter** — filter devices by status (playing, idle, reconnecting, released, error)
- **Group actions** — bulk Reconnect / Release buttons in action bar

## [2.30.8] - 2026-03-13

### Fixed
- **CI: pytest dependency** — added `libdbus-1-dev` to the pytest CI job so `dbus-python` builds successfully in the GitHub Actions runner

## [2.30.7] - 2026-03-13

### Added
- **CSRF protection** — login form now includes a per-session CSRF token validated on every POST; timing-safe comparison via `hmac.compare_digest`
- **CSP headers** — `Content-Security-Policy` and `X-Content-Type-Options: nosniff` added to all responses; restricts script/style/image/connect sources to `'self'`
- **Adapter input validation** — `validate_adapter()` helper rejects command-injection payloads (newlines, shell metacharacters) before any `bluetoothctl` interaction
- **Config upload size limit** — uploaded config files are capped at 1 MB (returns 413 if exceeded)
- **pytest in CI** — test suite now runs automatically in GitHub Actions alongside lint checks

### Fixed
- **XSS in HA auth page** — `ma_url` query parameter is now escaped via `json.dumps()` and validated for safe URL schemes before injection into the inline JavaScript template
- **MA monitor event loss** — `_drain_cmd_queue`, `_send_queue_cmd`, and `_refresh_stale_player_metadata` no longer silently discard interleaved WebSocket events; non-matching messages are logged at DEBUG level
- **mDNS discovery thread safety** — replaced `asyncio.ensure_future()` with `run_coroutine_threadsafe()` in zeroconf callback (was called from wrong thread)
- **Volume race condition** — `prev_volume` and `new_volume` reads are now atomic within the same `_status_lock` scope in `_read_subprocess_output`
- **Scan job reference leak** — `get_scan_job()` now returns a shallow copy instead of a mutable reference to internal state
- **MA monitor stop delay** — `MaMonitor.stop()` now closes the WebSocket connection to unblock pending `ws.recv()` calls
- **Deprecated asyncio API** — replaced `asyncio.get_event_loop()` with `get_running_loop()` in MA monitor
- **Error message leakage** — 18 API endpoints no longer expose internal exception details (`str(e)`) in error responses; errors are logged server-side via `logger.exception()`
- **DEFAULT_CONFIG shared references** — `load_config()` now uses `copy.deepcopy()` to prevent mutation of default `BLUETOOTH_DEVICES` list across config instances
- **Dead code cleanup** — removed 8 unused regex patterns from `routes/api.py` (duplicated from `api_bt.py`)

### Changed
- **Dependency pinning** — added upper bounds: `zeroconf<1.0`, `ruff<1.0`, `mypy<2.0`

## [2.30.6] - 2026-03-13

### Added
- **Version badge → release notes** — clicking the version badge in the header opens the corresponding GitHub release page
- **Username → profile link** — clickable username in the header links to the user's MA profile (when MA is connected) or HA profile (based on auth method); in standalone mode the username is displayed in the status bar row

### Fixed
- **Empty state full-width** — "No Bluetooth devices configured" block now spans the full grid width instead of occupying a single column
- **Card hover isolation** — hovering a device card no longer causes all cards in the same row to expand; each card has independent hover behavior
- **Album art popup clipped** — album art popup on track name hover was hidden by `overflow: hidden` on parent containers; removed the clipping so the popup renders correctly

## [2.30.5] - 2026-03-13

### Added
- **BT Info modal** — device info now opens in a styled modal dialog with Copy button instead of a plain `alert()`
- **BT adapter reboot** — ↻ Reboot button on each adapter row (power off → 3s delay → power on)
- **Scan cooldown countdown** — Scan button shows remaining seconds during cooldown period; server returns `retry_after` in 429 response
- **Config download/upload** — ⬇ Download and ⬆ Upload buttons in the config section; download filename includes bridge name and timestamp (`{bridge}_SBB_Config_{datetime}.json`); upload validates JSON and preserves sensitive keys (passwords, tokens)
- **BT device info in bugreport** — bug report now includes paired/trusted/connected status from `bluetoothctl info` for each configured device

### Fixed
- **Mute indicator stuck after startup** — `_startup_unmute_watcher` now emits a status update after unmuting the PA sink, so the UI correctly reflects the unmuted state
- **Startup unmute timeout** — reduced from 60s to 15s for faster mute indicator update when no audio is playing
- **Adapter power ANSI stripping** — `bluetoothctl` output is now cleaned of ANSI escape codes before checking for success indicators

### Changed
- **Paired devices button layout** — Add button first, then MAC/Name, then grouped action buttons (BT Info, Reset & Reconnect, ✕) with hover isolation
- **Scan results button order** — Add before Add & Pair (renamed from Pair & Add)
- **Toolbar button order** — Adapters: + Add Adapter before ↺ Refresh; Devices: + Add Device before 🔍 Scan
- **Config save bar layout** — left group (Save, Save & Restart), right group (⬇ Download, ⬆ Upload)

## [2.30.0] - 2026-03-13

### Added
- **Smooth restart** — optional mute-before-restart flow with a 6-step progress bar; enabled by default (`SMOOTH_RESTART` config key). Non-smooth mode still shows a 5-step progress bar (skips mute step)
- **Buffering state indicator** — when MA reports the group is playing but the bridge isn't receiving audio yet, the card shows `▶ Buffering` with a pulsing orange dot instead of misleading `⏸ Stopped`
- **3-column card layout** — device cards now arrange in up to 3 columns on wide screens

### Fixed
- **Mute button console error** — removed orphaned `onclick="toggleMute(i)"` attribute that threw `ReferenceError` (actual handler was already attached via `addEventListener`)
- **Eq-bars always visible** — broken CSS comment caused equalizer bars to display permanently; now correctly hidden when not playing
- **Eq-bars min-width** — equalizer animation no longer overflows narrow card layouts
- **Log level detection** — error/critical highlighting in the report link now uses structured log format instead of fragile substring matching

## [2.29.0] - 2026-03-13

### Added
- **Disable button on device card** — `⛔ Disable` button in the card actions row for quick device disable/enable directly from the dashboard
- **Report error highlighting** — Report link in the header turns yellow when the last 20 log entries contain ERROR or CRITICAL messages

### Fixed
- **Released → disabled persistence bug** — devices in "BT Released" state were incorrectly persisted as `enabled: false` on restart, causing them to be fully skipped on next boot; startup sync now only writes `enabled: true` for non-released devices
- **Player-id group matching** — MA group badge now uses stable `player_id` (UUID) for matching instead of fuzzy player name comparison, fixing group display on hosts where the bridge suffix differs

### Changed
- **Device card redesign** — cards restructured from 5-column grid to a row-based layout: status dots with color classes (green/red/orange/grey), chip-style sync display, `±Nms` delay format, `⏸` pause symbol, shuffle/repeat always visible
- **Bug report modal yellow accent** — bug report modal header and primary button changed from blue to amber (`#f59e0b`) for visual distinction from the green update modal

## [2.28.2] - 2026-03-13

### Fixed
- **Released state persistence** — device "Release" state now persists across service restarts via `released` flag in config.json; previously was runtime-only
- **Player name matching with bridge suffix** — `persist_device_enabled` and `persist_device_released` now correctly match runtime names like `"ENEBY Portable @ LXC"` against config entries `"ENEBY Portable"` using prefix matching

### Changed
- **Playback progress inline** — track duration (`1:23 / 4:56`) moved inline with the progress bar (same flex row, to the right)
- **Volume slider aligned** — volume column reordered (audio format info first, slider below) so the slider visually aligns with the playback progress bar; slider height matched at 3px
- **Sink name removed** — sink name display removed from the volume column
- **Delay always visible** — `static_delay_ms` value in the Sync column is now always shown (was hover-only)
- **Shuffle/repeat always visible** — shuffle and repeat buttons in the Playback column are now always visible when MA is active (were hover-only)

## [2.28.1] - 2026-03-13

### Changed
- **Update modal redesign** — green (`--success-color`) accent header with SVG arrow icon and ✕ close, version comparison row (`v2.28.0 → v2.28.1`), SVG icons on all buttons replacing emoji, Escape key support, fade-in/slide-up animation, theme CSS variables throughout
- **Adapter badge** — BT adapter name (`hci0`) in connection column now styled as a neutral badge matching the `api` badge pattern
- **Equalizer placement** — eq-bars now sit immediately after the player name instead of being pushed to the right edge
- **Column labels removed** — Playback, Volume, and Sync column headers removed (content is self-evident)

## [2.28.0] - 2026-03-13

### Fixed
- **BT remove endpoint crash** — `POST /api/bt/remove` returned a bare `bool` from `validate_mac()` instead of a Flask response, causing 500 on Proxmox/LXC deployments
- **HA addon username display** — read `X-Remote-User-Display-Name` / `X-Remote-User-Name` headers from the HA Supervisor Ingress proxy instead of showing generic "HA User"

### Changed
- **Bug report modal redesign** — accent header bar with `--primary-color`, SVG icons (bug, GitHub, copy, info) replacing emoji, CSS spinner for loading, inline validation, Escape key support, fade-in/slide-up animation, dark-themed diagnostic preview
- **Compact connection column** — status text hidden by default (colored dots with native tooltips are sufficient); MAC and server URI hover details removed; column shrunk from ~176px to 85px fixed width, giving ~100px more to the identity column
- **Identity column optimization** — restructured into clean two rows: player name (with ellipsis truncation) + eq-bars on top, badges (released, battery, group) in a compact meta row below; MAC address and WebSocket URL removed from dashboard display

## [2.27.1] - 2026-03-12

### Added
- **Remove from BT stack** — "Already paired" devices in Configuration now have a ✕ button to unpair from BlueZ without needing `bluetoothctl` manually

### Changed
- **Restart indicator redesign** — moved from a standalone full-width banner into the header card; emoji icons replaced with CSS spinner/checkmark/warning SVGs; uses theme-native white-on-primary colors (no more hardcoded pastel backgrounds that break dark mode); eliminates layout shift

## [2.27.0] - 2026-03-12

### Added
- **Two-tier device enabled/disabled** — global `enabled` flag fully removes a device from the BT stack, PulseAudio, and Music Assistant (player unregistered); separate BT Release/Reclaim remains for Bluetooth-only control
- **Config checkbox** — enable/disable toggle moved to a checkbox in Configuration → Devices for immediate effect without a separate UI section
- **Smart health indicators** — manually released devices (grey) are excluded from health totals; auto-disabled devices (churn/reconnect threshold) show as amber "needs attention" with warning badge

### Fixed
- **MA player cleanup on disable** — disabling a device now stops its daemon subprocess, which disconnects from MA WebSocket and removes the player registration

## [2.26.5] - 2026-03-12

### Fixed
- **PA sink routing correction** — after audio starts, each subprocess now verifies and corrects its sink-input routing via `move-sink-input`; fixes silent speakers when PulseAudio ignores `PULSE_SINK` and routes to the default sink instead (especially with multiple BT speakers)
- **Equalizer indicator accuracy** — `audio_streaming` flag is now set on stream `start` event (not only on format change), so re-anchors and track changes with the same codec no longer leave the equalizer stuck red while audio is playing

## [2.26.4] - 2026-03-12

### Fixed
- **Server-side graceful shutdown** — on SIGTERM the bridge now mutes PA sinks directly instead of pausing MA players; works correctly for all restart triggers (systemd, Docker, HA auto-update, CLI) not just the web UI
- **False zombie-playback restarts** — zombie detection (red equalizer → subprocess restart) now only triggers when audio has never arrived in the current subprocess session; brief streaming gaps during re-anchor, group sync, or track changes no longer cause unnecessary restarts

## [2.26.3] - 2026-03-12

### Fixed
- **Daemon crash after 60 s idle** — the startup unmute watcher task was included in `asyncio.wait(FIRST_COMPLETED)`, so its completion after the 60 s timeout killed the entire daemon subprocess; now runs as fire-and-forget
- **Spurious unmute on timeout** — unmute on timeout is now skipped if audio never started streaming, preventing unnecessary PA operations on idle players

## [2.26.2] - 2026-03-12

### Fixed
- **Ingress username display** — HA Ingress sessions now show the actual username (from `MA_USERNAME` in config) instead of generic "HA User"; the previous approach used `SUPERVISOR_TOKEN` against `core/api/auth/current_user` which returns 401 for addon tokens

## [2.26.1] - 2026-03-12

### Improved
- **Smooth restart** — all local PA sinks are muted before restart and auto-unmuted after audio streaming stabilises (1.5 s settling window, 60 s safety timeout); eliminates audible glitches during service restarts
- **Sink name cache** — `LAST_SINKS[mac]` persisted to config.json; on restart the cached sink is tried first, skipping the 3 s A2DP profile delay and retry loop when the sink is still valid

### Removed
- **Legacy move-sink-input routing** — `_ensure_sink_routing()` and `_sink_routed` flag removed from `BridgeDaemon`; the `PULSE_SINK` subprocess architecture makes reactive sink-input moves unnecessary (and they caused PA glitches triggering re-anchoring)

## [2.26.0] - 2026-03-12

### Added
- **HA username in header** — Ingress sessions now resolve and display the HA owner's display name via the Core API, cached per session
- **Re-check button in update dialog** — clicking the version badge opens the update dialog with a 🔄 Re-check button to re-query GitHub for the latest version

### Fixed
- **SSP passkey auto-confirm** — `pair_device()` now reads `bluetoothctl` stdout in real-time and auto-sends `yes` on "Confirm passkey" / "Request confirmation" prompts, enabling pairing for TWS earbuds (e.g. HUAWEI FreeClip) that require SSP confirmation
- **TWS earbuds D-Bus resilience** — widened exception handling in D-Bus property/method calls to catch `DBusException` from stale BlueZ objects (TWS in charging case); added auto-reconnect when earbuds reconnect externally but player isn't running

## [2.25.1] - 2026-03-12

### Fixed
- **LXC install/upgrade scripts synced** — `install.sh` was missing 5 route modules (`api_bt`, `api_config`, `api_ma`, `api_status`, `_helpers`), `update_checker.py`, the `demo/` module, and 3 logo files; `upgrade.sh` was missing the same logo files — fresh LXC installs and upgrades now deploy all files correctly

## [2.25.0] - 2026-03-12

### Security
- **Session variable leak fixed** — `_ha_login_user` MFA session key is now cleared after every successful auth path and on GET /login, preventing cross-user session leakage
- **MAC address validation** — all Bluetooth MAC inputs validated against strict regex before passing to `bluetoothctl`, preventing command injection
- **Fallback patterns removed** — 3 API endpoints no longer silently fall back to the first device when `player_name` is missing; return proper 400 errors instead

### Improved
- **Login handler split** — monolithic 260-line `login()` refactored into 4 per-flow handlers (`_handle_ma_login`, `_handle_ha_via_ma_login`, `_handle_ha_direct_login`, `_handle_local_password_login`) for maintainability
- **Client lookup helper** — shared `get_client_or_error()` and `validate_mac()` in `routes/_helpers.py` eliminate duplicated device lookup logic across BT endpoints
- **Exception handling narrowed** — top-20 broad `except Exception` clauses replaced with specific types (`OSError`, `subprocess.SubprocessError`, `json.JSONDecodeError`, `ValueError`) across 6 modules; silent `debug` upgraded to `warning` for user-visible failures
- **Atomic config writes** — `update_config()` uses `tempfile.NamedTemporaryFile` + rename for crash-safe persistence
- **BT scan cooldown** — 30-second cooldown between scans prevents adapter churn (HTTP 429)
- **Named constants** — 7 magic numbers in `bluetooth_manager.py` replaced with descriptive constants
- **IP detection deduplicated** — single `get_local_ip()` in `config.py` replaces 3 inline implementations
- **Module-level imports** — `ThreadPoolExecutor` and `run_update_checker` moved from inside functions to module scope
- **Type annotations** — added generic type parameters to client lists in `state.py` and `sendspin_client.py`
- **Config scoping fix** — `_needs_migration` initialized before try block in `load_config()` to prevent `UnboundLocalError`

### Tests
- Added `tests/test_client_lookup.py` — 17 tests for `get_client_or_error()` and `validate_mac()` (multi-device lookup, injection attempts)
- Added `tests/test_mfa_session.py` — 9 tests for MFA session lifecycle (variable cleanup, cross-user leak prevention)
- Added `tests/test_scan_cooldown.py` — 4 tests for BT scan cooldown (429 during cooldown, 409 concurrent, timestamp update)

## [2.24.4] - 2026-03-12

### Fixed
- **AUTO_UPDATE setting now persisted** — was silently stripped on save due to missing whitelist entry
- **Auth requires password** — enabling authentication without setting a password first is now blocked with a clear error (server-side validation + client-side prompt); skipped in HA addon mode where HA login is used

## [2.24.3] - 2026-03-12

### Added
- **Dual issue templates** — separate templates for manual filing (`bug_report.yml` with dropdowns) and auto-fill from Report button (`bug_report_auto.yml` with pre-filled fields)
- **Enriched auto-fill diagnostics** — Report button now pre-fills runtime status (uptime, RAM, device states, MA integration), environment details (Python, BlueZ, kernel, audio server), and last 3 log errors/warnings
- **Bluetooth SVG icon** in header — replaced music note emoji with monochrome BT icon

### Changed
- **Unified System Info field** — merged Environment, Runtime Status, and Device Count into a single `System Info` code block with clean key: value format
- **Issue template field mapping** — fixed prefill parameter names to match GitHub template field IDs; added GitHub auth hint in modal
- Additional Context field changed from textarea to single-line input in auto-fill template

## [2.24.0] - 2026-03-12

### Added
- **Bug report button** — one-click diagnostics: auto-collects system info, masks sensitive data, opens a pre-filled GitHub issue with a short summary, and downloads a detailed diagnostics file for attachment
- **Auth warning banner** — yellow banner when web UI authentication is disabled, with a direct link to enable it in Configuration
- **Enriched diagnostics** — version, runtime, uptime, Python, platform, BlueZ, audio server, memory (RSS), MA version, and subprocess status now shown in the Diagnostics section
- **Diagnostics download** — "Download report" button in Diagnostics exports a full plain-text report (environment, devices, subprocesses, MA integration, config, and recent logs)
- **Log file download** — "Download" button in the Logs section exports last 500 lines as a text file
- **MA server version** — displayed in both short and full bug reports, sourced from WS handshake

### Changed
- **Restart banner redesigned** — replaced compact status counters (BT/PA/SS/MA) and expandable details with sequential action steps and a progress bar; device status is already visible in device cards
- **Header icons** — Report, Docs, and GitHub links now use monochrome inline SVG icons
- **Bug report format** — full downloadable report switched from Markdown to plain text; short report includes last 3 warnings/errors
- **Bug report validation** — submit button disabled until title and description are filled; empty fields highlighted on click

### Internal
- Extracted `_build_full_text_report()` for reuse between bug report and diagnostics download
- Extracted `_read_log_lines()` for reuse between logs API and download endpoint

## [2.23.12] - 2026-03-12

### Added
- **Auto-update for LXC** — new `AUTO_UPDATE` toggle in Configuration → Updates; when enabled, the hourly update checker automatically applies new versions via `upgrade.sh` (LXC/systemd only, off by default)

## [2.23.11] - 2026-03-12

### Added
- **Update modal dialog** — clicking the update badge opens a modal with release notes preview and platform-aware action buttons instead of a plain browser confirm()
- **"📋 Release Notes"** button links to the GitHub release page
- **"⬆ Update Now"** for LXC/systemd one-click apply; **"🏠 Update in HA"** for addon mode; **"📋 Show Instructions"** for Docker
- **One-click update** — `/api/update/apply` endpoint triggers `upgrade.sh` on LXC/systemd, service restarts automatically

### Changed
- Release notes in modal are cleaned from markdown (headers, bold) and displayed with bullet-point formatting

## [2.23.10] - 2026-03-12

### Added
- **Runtime type badge** — header shows LXC, Docker, or HA Addon pill with contrasting style
- **Update check button** — "⟳ up to date" pill acts as manual check trigger with spinner animation; morphs to green "⬆ vX.Y.Z" link when update found
- **Health indicators** — BT x/n · MA x/n with color-coded dots (green/yellow/red) and ▶ playback count

### Changed
- Header redesigned to compact 2-row layout; Docs/GitHub links moved to header actions area
- Version and system info text brightened for better contrast on blue header

## [2.23.9] - 2026-03-12

### Changed
- **HA addon auth refactoring** — authentication is always enforced in addon mode (no `auth_enabled` toggle); only HA Core login_flow offered (with 2FA/MFA support); Ingress auto-auth unchanged
- **HA username in session** — logged-in HA username stored in session and displayed next to the "Sign out" link
- **Addon config** — added `tmpfs`, `backup_exclude`, `auth_api`, `panel_admin` capabilities; removed `auth_enabled` option

### Fixed
- **AppArmor enforce mode** — rewrote profile with blanket `file,` + `signal,` rules (matching Music Assistant addon pattern); granular path rules broke on Docker overlayfs

## [2.23.6] - 2026-03-12

### Fixed
- **AppArmor enforce mode** — switched from complain to enforce; fixed `ix` → `rix` for shell script execution (kernel needs `read` for shebang parsing), added `signal (send)` rule for S6 process management, broadened `/run/` and `/tmp/` rules to match official HA addon profile
- **`/s6-init` wrapper** — removed runtime `chmod +x /init` (already set at build time); avoids AppArmor write-deny on `/init`

## [2.23.1] - 2026-03-11

### Added
- **S6 overlay process supervision** — proper PID 1 (zombie reaping, signal forwarding) via S6 overlay v3.2.0.2; replaces Docker `--init` flag
- **AppArmor profile re-enabled** — security profile enabled in complain mode for safe initial testing; was disabled since v2.15.5

### Changed
- **Dockerfile** — ENTRYPOINT changed from `/app/entrypoint.sh` to `/init` (S6 manages lifecycle); added `curl`/`xz-utils` to runtime deps
- **HA addon Dockerfile** — simplified to thin wrapper (removed redundant `run.sh`)
- **HA addon config** — `init: false` (S6 is in the image), `apparmor: true`

### Removed
- **`ha-addon/run.sh`** — redundant; `entrypoint.sh` already handles HA addon detection and config translation

## [2.23.0] - 2026-03-11

### Added
- **Demo Mode** — full UI demo with emulated BT devices and MA playback; no hardware needed. Enable with `DEMO_MODE=true` or try at [sendspin-bt-bridge.onrender.com](https://sendspin-bt-bridge.onrender.com)
- **Render.com deployment** — one-click deploy button for live demo hosting (`render.yaml` Blueprint)
- **Universal version update checker** — background task polls GitHub releases API hourly; shows green update badge in UI header linking to release notes
- **Update API endpoints** — `POST /api/update/check` (force check), `GET /api/update/info` (cached info + platform instructions), `POST /api/update/apply` (one-click LXC upgrade via `upgrade.sh`)
- **Platform-aware update instructions** — LXC: one-click "Update Now" button; Docker: `docker compose pull` command; HA addon: directs to Supervisor

### Fixed
- **Demo playback controls** — stateful pulse mocks, `is_running()` sentinel, MA command patches for realistic demo behavior
- **LXC upgrade.sh** — added missing route modules (`api_bt.py`, `api_config.py`, `api_ma.py`, `api_status.py`), `update_checker.py`, and `demo/` module

## [2.22.3] - 2026-03-11

### Fixed
- **Auto-detect MA auth provider** — standalone bridges now auto-set `MA_AUTH_PROVIDER=ha` when MA reports `homeassistant_addon=true`, showing the correct HA login flow instead of failing MA username/password form
- **mDNS discovery enrichment** — `homeassistant_addon` flag now included in mDNS-discovered servers (consistency with `validate_ma_url`)

### Changed
- **Config section dividers** — softened from bright blue 3px to subtle 2px semi-transparent lines to avoid confusion with interactive elements
- **Config section heading size** — reduced from 20px to 16px for clearer visual hierarchy between module headers and field labels
- **Paired devices auto-collapse** — list auto-collapses when more than 5 devices, with click-to-expand toggle

## [2.22.2] - 2026-03-11

### Added
- **Music Assistant as web UI auth provider** — authenticate the bridge web UI using MA credentials (direct MA login or HA-via-MA flow)
- **HA-via-MA authentication** — new auth provider lets users authenticate against Home Assistant through the MA API endpoint; password auth always remains available as fallback
- **Separate MUTE_VIA_MA setting** — independent toggle for routing mute/unmute through Music Assistant API, separate from volume routing (`VOLUME_VIA_MA`)
- **Phased restart progress** — Save & Restart shows real-time initialization status per subsystem (BT · PA · SS · MA) with expandable per-device details on click

### Fixed
- **HA login flow_id format** — accept both dashed UUID and plain 32-char hex formats from HA Core
- **Mute via MA now syncs PulseAudio sink** — previously only sent command to MA, leaving PA sink in the old mute state
- **SSE mute state race condition** — optimistic mute UI no longer reverted by SSE updates (2 s debounce window)
- **Config footer padding** — removed excessive spacing between last config group and footer

### Changed
- **Log Level selector** moved from Configuration section to Logs toolbar for quicker access
- **Mute performance** — optimistic UI update (instant icon toggle) with reduced API timeouts (5 → 2 s, 10 → 3 s)

## [2.22.0] - 2026-03-11

### Added
- **MA beta 2.8+ authentication** — direct HTTP login fallback supports both stable (`{"username", "password"}`) and beta (`{"credentials": {...}, "provider_id": "builtin"}`) API formats; always falls through to direct HTTP when the library login fails
- **Context-aware empty state** — when no devices are configured, the CTA detects whether a Bluetooth adapter is present: if not, links to the Adapters section with auto-refresh; if present, links to Devices and launches a scan
- **Static Save button** in the configuration section footer (in addition to the sticky bar)
- **Empty-state call-to-action** when no Bluetooth devices are configured

### Fixed
- **Token persistence after MA login** — `loadConfig()` is now called after successful login before marking the form dirty, preventing "Save & Restart" from overwriting the new token with the old form value
- **"Unsaved changes" after MA login** — the dirty indicator now appears after all 5 login success paths (builtin, HA OAuth, HA credentials, silent auth, addon)
- **Phantom player card** when bridge has zero configured clients
- **System info API** now returns data even with zero configured devices
- **Config dirty state** now triggers when adding or removing BT devices via scan/manual add
- **JWT details toggle arrow** stuck in rotated state (CSS fix)

### Changed
- **MA auth panel redesigned** — API URL and token fields moved under the Reconfigure link; URL field removed (hidden input, no longer duplicated); "Sign in with Home Assistant" renamed to "🔑 Get token automatically"
- **Config section headings** restyled with bolder text and accent dividers

## [2.21.0] - 2026-03-11

### Changed
- **`BLUETOOTH_MAC` fully deprecated** — legacy single-device `BLUETOOTH_MAC` config key auto-migrates to `BLUETOOTH_DEVICES` array on startup; removed from config schema, API whitelist, web UI, entrypoint, Docker Compose, install scripts, and all documentation (23 files updated)
- **Legacy config keys removed** — `BRIDGE_NAME_SUFFIX` (unused since v2.13.0), `LAST_VOLUME` (singular, superseded by per-MAC `LAST_VOLUMES`), `keepalive_silence` (boolean, replaced by `keepalive_interval` integer), and `port` (renamed to `listen_port`) all cleaned up with auto-migration where needed
- **Dead code removed** — `get_client_status()` backward-compat function, unused re-exports from the v2.20.3 API modularization, `_save_device_volume` internal alias
- **Config schema completed** — `TRUSTED_PROXIES` and `MA_USERNAME` added to `allowed_keys` and `DEFAULT_CONFIG` so they survive config round-trips

## [2.20.5] - 2026-03-11

### Fixed
- **"Show all" checkbox overflow** — moved label text before the checkbox and added right margin to align the checkbox above the "Add" buttons in the paired-devices list

### Changed
- **Documentation update** — refreshed all docs to v2.20.4: 6 screenshots recaptured, version refs updated across 14 files, API split and test count reflected, web-ui.md rewritten (dissolved Advanced Settings, added battery badge docs)

## [2.20.4] - 2026-03-11

### Fixed
- **JWT token section folding** — hide native disclosure marker on `<details>` summary; add CSS `::before` ▶ with rotation on open (consistent with other collapsible sections)
- **MA API token hint** — corrected path from "Settings → API Tokens" to "Settings → Profile → Long-lived access tokens"

## [2.20.3] - 2026-03-11

### Changed
- **api.py monolith split** — extracted 3 178-line `routes/api.py` into 5 focused modules: `api.py` (581, core volume/mute/pause), `api_bt.py` (396, BT scan/pair/reconnect), `api_ma.py` (1 216, MA integration & OAuth), `api_config.py` (502, config & settings), `api_status.py` (647, status/SSE/diagnostics)
- **Thread-safe `_clients` access** — added `state.get_clients_snapshot()` helper; fixed 6 unprotected iterations in `api_config.py`, `api_ma.py`, and `ma_monitor.py`
- **Thread-safe `MaMonitor._msg_id`** — replaced bare `int` counter with `itertools.count(1)` (atomic under CPython)
- **Shared MAC validation** — extracted `is_valid_mac()` and canonical `_MAC_RE` into `services/bluetooth.py`; removed duplicate regex in config routes
- **Class docstrings** — added design-rationale docstrings to `DeviceStatus`, `SendspinClient`, and `BluetoothManager`
- **Return type hints** — added missing `-> None` annotations on `SendspinClient.run()` and `.stop()`

### Fixed
- **Dead reconnect endpoint** — `api_bt_reconnect()` was missing its `@api_bp.route("/api/bt/reconnect")` decorator; endpoint was unreachable
- **`postMessage('*')` security** — HA OAuth popup callback now uses `window.location.origin` instead of wildcard origin

## [2.20.2] - 2026-03-10

### Fixed
- **MA addon mode auto-detection** — detect `homeassistant_addon` from MA server info, not just the bridge's own addon flag; fixes "Sign in with Home Assistant" button not appearing when bridge runs standalone but MA is an HA addon
- **HA OAuth fallback on builtin login failure** — when builtin username/password login returns 401, automatically attempt HA OAuth flow with the same credentials; prompts for TOTP if MFA is required
- **Reconfigure addon detection** — opening the Reconfigure form now probes the MA `/info` endpoint to detect addon mode dynamically

## [2.20.1] - 2026-03-10

### Changed
- **Delay replaces Format in device row** — Delay (ms) shown in the main device row; Format moved to the expandable detail sub-row
- **Adapters panel restyled** — bordered card with hover highlight, consistent with paired/scan device lists
- **Adapters toolbar** — Refresh and +Add buttons moved below the table (consistent with Devices section)
- **Static Save & Restart button** — always-visible button at the bottom of the Configuration form as a safety net

## [2.20.0] - 2026-03-10

### Changed
- **Advanced settings dissolved** — moved Listen Address, Port, Delay, and Keep-alive fields out of the separate Advanced panel into their proper sections (General, Bluetooth, Music Assistant); Advanced section removed entirely
- **MA form auto-collapse** — when Music Assistant is connected, the configuration form collapses to a summary with a "Reconfigure" link; reduces visual noise for the common case
- **Auth fields auto-hide** — password/secret fields hidden when authentication is disabled; shown only when toggled on
- **BT device rows collapsed by default** — advanced detail sub-row starts hidden regardless of field values; expand chevron moved to the left side of each row for conventional tree-style interaction
- **Scan/paired device list UX** — entire row is clickable (not just the Add button); hover highlight on rows; Add buttons aligned in a vertical column independent of device name length
- **Toolbar button order** — Scan button moved before +Add Device for discovery-first workflow
- **Adapter tooltip** — BT adapter select shows "Powered on/off" status on hover

### Fixed
- **False dirty state on page load** — config form no longer shows unsaved-changes indicator immediately after loading; `_configLoading` guard prevents programmatic field population from triggering dirty tracking
- **Duplicate save buttons removed** — kept only the sticky bottom bar; added `padding-bottom: 80px` to prevent overlap with the last form field

## [2.19.0] - 2026-03-10

### Changed
- **Configuration UI overhaul** — restructured into clearly labeled sections (General, Bluetooth, Music Assistant, Advanced, Authentication) with icon headings and visual separation
- **Music Assistant Integration promoted** — moved out of Advanced settings into its own top-level section for immediate discoverability
- **Save buttons moved to bottom** of the form (standard UX pattern)
- **Sticky save bar** — fixed bottom bar appears when config has unsaved changes, visible regardless of scroll position
- **BT Devices table simplified** — main row shows Name, MAC, Adapter, Format; advanced fields (Listen Address, Port, Delay, Keep-alive) in expandable detail sub-row that auto-opens when non-default values exist
- **Shortened labels** — concise primary text with secondary hint descriptions instead of verbose inline paragraphs

## [2.18.3] - 2026-03-10

### Fixed
- **MA Ingress JSONRPC response parsing** — handle both raw string and `{"result": "..."}` response formats from MA's `auth/token/create` endpoint; added debug logging for raw response

## [2.18.2] - 2026-03-10

### Fixed
- **MA Ingress connectivity** — in HAOS, the bridge addon can't reach MA's Ingress port via `localhost:8094` because each addon runs in its own Docker container; now discovers the MA addon's Docker hostname via the Supervisor API and connects via Docker DNS (e.g. `http://d5369777-music-assistant:8094`)
- Added `hassio_api` and `homeassistant_api` permissions to addon config

## [2.18.1] - 2026-03-10

### Fixed
- **websockets compatibility** — fixed `proxy` kwarg error on older websockets versions (<14) in HAOS addon container; all WebSocket connections now use a compatibility wrapper

## [2.18.0] - 2026-03-10

### Added
- **Passwordless MA auth in addon mode** — when running as an HA addon, clicking "Sign in with Home Assistant" now creates an MA API token silently via Ingress JSONRPC — no credentials popup needed; the bridge reads the HA access token from the browser, verifies the user via HA WebSocket, and calls MA's Ingress endpoint to create a long-lived token

### Removed
- Removed broken `_ha_authorize_with_token()` — HA's `/auth/authorize` is GET-only and returns 405 for POST requests

## [2.17.12] - 2026-03-10

### Fixed
- **MA auth in Ingress** — silent auth falls back to popup when HA rejects programmatic authorize (405); popup flow works reliably in both Ingress and direct access modes

## [2.17.11] - 2026-03-10

### Fixed
- **Addon MA discovery** — try `localhost:8095` before `homeassistant.local:8095`; host-network HAOS addons can reach MA via localhost since both run on the host network

## [2.17.10] - 2026-03-10

### Changed
- **Simplified MA discovery in addon mode** — in HA addon mode, the bridge now tries `homeassistant.local:8095` first (Supervisor internal DNS) instead of mDNS scan; non-addon discovery chain unchanged
- **Addon mode detection from bridge** — the `/api/ma/discover` response now includes `is_addon` flag based on the bridge's own runtime detection, instead of relying on MA server's `homeassistant_addon` field which was missing via mDNS path
- **Semi-automatic MA auth** — removed automatic silent auth on page load; user now clicks "Sign in with Home Assistant" button explicitly; in Ingress mode this performs one-click silent auth, outside Ingress opens OAuth popup

## [2.17.9] - 2026-03-10

### Fixed
- **MA server discovery in auto mode** — when `SENDSPIN_SERVER=auto`, the discover endpoint now extracts the MA server host from the resolved sendspin WebSocket connection (`connected_server_url`) instead of relying solely on mDNS; this makes silent auth work reliably in HA addon mode
- **zeroconf compatibility** — fixed `TypeError` crash in mDNS discovery callback caused by newer zeroconf versions (0.131+) passing parameters as keyword arguments

## [2.17.8] - 2026-03-10

### Fixed
- **Token reset via web UI** — clearing MA API token and URL fields in the config form now correctly persists empty values; previously the save logic silently restored the old token

## [2.17.7] - 2026-03-10

### Fixed
- **Long-lived MA API token** — the OAuth flow now exchanges the short-lived session JWT (30-day, sliding) for a proper long-lived MA API token (10-year) via WebSocket `auth/token/create` command; previously the bridge stored the session token which expired and could not be used for MA API calls
- **Token regex corruption** — fixed regex in `_ma_callback_exchange` that captured Vue Router hash fragment (`#/`) as part of the JWT token, corrupting it
- **Idempotent token acquisition** — silent auth checks if an existing valid token already matches the target MA URL before initiating OAuth, preventing duplicate long-lived tokens on page reload or addon restart

## [2.17.6] - 2026-03-10

### Fixed
- **MA monitor token refresh** — `MaMonitor` now re-reads credentials from shared state before each reconnect attempt; previously it used the token from init time, so silent auth or manual HA login could not fix a stale/missing token at runtime
- **Backoff reset on new token** — reconnect backoff resets immediately when a new MA token is detected, instead of waiting up to 60 s

## [2.17.5] - 2026-03-10

### Fixed
- **MA addon mode UI** — `maDiscover()` now runs on every page load so the addon-mode UI (HA login button) is shown even when MA token is already saved

## [2.17.4] - 2026-03-10

### Added
- **Silent MA authentication in Ingress mode** — when accessed via HA Ingress, the bridge automatically reads the HA session token from `localStorage` and exchanges it for an MA token without any user interaction
- **`/api/ma/ha-silent-auth`** — new endpoint that accepts an HA access token and performs the full OAuth exchange server-side
- **Auto-discover on page load** — MA server discovery runs automatically when the page loads (no need to click "Discover" first)

### Changed
- **Refactored MA↔HA OAuth helpers** — extracted shared helpers (`_get_ma_oauth_params`, `_ha_login_flow_start`, `_ha_login_flow_step`, `_ma_callback_exchange`, `_save_ma_token_and_rediscover`) to module level for reuse across endpoints

## [2.17.3] - 2026-03-10

### Added
- **Sign in with Home Assistant** — when MA runs as HA addon, a popup-based OAuth flow lets users authenticate with HA credentials (including 2FA/TOTP) to get an MA token; no manual JWT copy needed
- **`/api/ma/ha-login`** — multi-step API endpoint for programmatic HA → MA OAuth token exchange
- **`/api/ma/ha-auth-page`** — self-contained dark-themed popup page for the HA login flow with postMessage communication back to the opener

### Changed
- **MA addon mode UX** — replaced static "use manual JWT" hint with a prominent "Sign in with Home Assistant" button that opens the auth popup

## [2.17.2] - 2026-03-10

### Fixed
- **MA discover reuses known URL** — discover endpoint now checks existing MA_API_URL, SENDSPIN_SERVER config, and connected client hosts before falling back to mDNS scan; instant response instead of 5 s timeout

## [2.17.1] - 2026-03-10

### Fixed
- **MA mDNS discovery** — changed service type from `_music-assistant._tcp` to `_mass._tcp` (matches what Music Assistant actually advertises); discovery now works on HAOS and other installations
- **MA login hint** — clarified that Music Assistant credentials are required (not Home Assistant login); added hint pointing to MA → Settings → Users

## [2.17.0] - 2026-03-10

### Added
- **MA auto-discovery** — `GET /api/ma/discover` finds Music Assistant servers on local network via mDNS (`_mass._tcp`)
- **MA auto-login** — `POST /api/ma/login` with username/password creates long-lived token automatically (no manual JWT copy needed)
- **MA connect UI** — new "Music Assistant Integration" panel in web UI with Discover button, username/password login, connection status; manual JWT token entry preserved as collapsible fallback
- **`services/ma_discovery.py`** — mDNS discovery module using zeroconf; `discover_ma_servers()` and `validate_ma_url()` helpers
- **`MA_USERNAME`** config field — stores connected username for display (password is never stored)
- **6 new tests** — `tests/test_ma_discovery.py` covering discovery, validation, URL normalization, config defaults

### Changed
- **MA auth failure message** — improved guidance in `ma_monitor.py`: points user to web UI for reconfiguration
- **Config POST** — preserves `MA_USERNAME` on form save (same pattern as `MA_API_TOKEN`)

## [2.16.3] - 2026-03-10

### Added
- **`ha-addon/logo.png`** — wide-format logo for HA addon store listing
- **`scripts/rpi-install.sh`** — one-liner Raspberry Pi installer: installs Docker, downloads docker-compose.yml, generates `.env`, interactive BT pairing, starts container
- **Hadolint Dockerfile linting** — `.hadolint.yaml` config + CI job linting both Dockerfiles

### Changed
- **TODO.md restructured** — expanded Done section (v2.15.0–v2.16.3), reorganized remaining items into Next / Future priorities

## [2.16.2] - 2026-03-10

### Added
- **`scripts/rpi-check.sh`** — pre-flight diagnostic script for Docker hosts: checks Docker, Bluetooth, audio system, UID, RAM, architecture; outputs recommended `.env` values
- **`/api/preflight` endpoint** — auth-free JSON endpoint returning platform, audio, Bluetooth, D-Bus, and memory status for setup verification
- **Raspberry Pi installation guide** — dedicated docs page (en/ru) with model-specific instructions, prerequisites, and troubleshooting
- **Startup diagnostics table** — `entrypoint.sh` now prints a structured status summary (platform, audio, BT, D-Bus, config) visible in `docker logs`

### Fixed
- **Docker docs: stale `SYS_ADMIN`** — removed from capabilities table and docker-compose example (was removed from repo in v2.16.0 but docs still listed it)
- **Docker docs: missing env vars** — added `PULSE_SERVER`, `XDG_RUNTIME_DIR`, and `AUDIO_UID` documentation
- **Docker docs: no pre-pairing step** — added explicit "pair speaker on host first" instruction before `docker compose up`

## [2.16.1] - 2026-03-09

### Fixed
- **PyAV armv7l compatibility** — monkey-patch `FlacDecoder._append_frame_to_pcm` to use `len(frame.layout.channels)` instead of `frame.layout.nb_channels` (missing in PyAV <13); fixes silent playback on ARM 32-bit systems with `av==12.3.0`
- **LXC scripts updated** — `install.sh` and `upgrade.sh` document the monkey-patch; `openwrt/README.md` Known Issues section expanded
- **Troubleshooting docs** — added "No sound on armv7l" section (en/ru) with symptom, cause, and fix

## [2.16.0] - 2026-03-09

### Security
- **SSRF prevention in HA auth flow** — `flow_id` is now validated as UUID format before interpolation into HA Core URLs, preventing path traversal to arbitrary endpoints
- **SSE connection limit** — Server-Sent Events endpoint now caps at 4 concurrent connections (was unlimited) with 30-minute max lifetime; prevents Waitress thread pool exhaustion
- **Volume clamping** — all volume entry points (server command, IPC, PulseAudio fallback) now clamp to 0–100 range, preventing speaker damage from malformed payloads
- **MAC address validation** — `bt_remove_device()` and `is_audio_device()` now validate MAC format via regex before passing to `bluetoothctl`, preventing command injection via crafted MAC strings
- **`/api/status` removed from public paths** — endpoint now requires authentication when `AUTH_ENABLED=True`; replaced with minimal `/api/health` for Docker healthcheck

### Fixed
- **SSE not notified on stop** — `stop_sendspin()` now calls `_update_status()` instead of direct dict mutation, so the web UI reflects player stop immediately
- **`_clients` race condition** — all ~15 endpoints iterating the client list now take a snapshot under `_clients_lock`, preventing inconsistent reads during device add/remove
- **Zombie counter race** — `_zombie_restart_count` increment moved inside `_status_lock` to prevent TOCTOU race between concurrent checks
- **Config read without lock** — config file reads in `main()` now use `config_lock` to prevent reading partially-written files
- **`request.get_json()` crash** — `set_volume` endpoint now uses `or {}` fallback (matching other endpoints), preventing `AttributeError` on non-JSON requests
- **Error response info leak** — 15 endpoints replaced `str(e)` in error responses with generic `"Internal error"` message; full details logged server-side
- **`int(cmd["value"])` crash** — invalid volume values in IPC no longer crash the command reader task; wrapped in `try/except` with warning
- **`set_log_level` injection** — now validated against an allowlist of valid Python log level names
- **`client_id` path traversal** — subprocess settings directory path is sanitized and verified to stay under `/tmp/`
- **`player_names` type validation** — `set_volume` and `set_mute` now reject non-list `player_names` with 400 error
- **`force=True` removed from `set_password`** — Content-Type bypass removed, strengthening CSRF defense
- **`0`-as-falsy in HA config translation** — `pulse_latency_msec=0` and `bt_check_interval=0` no longer silently replaced with defaults
- **`datetime.UTC` compatibility** — replaced with `timezone.utc` across 4 files for Python 3.9+ compatibility

### Changed
- **`_bt_executor` pool size** — increased from 2 to 4 threads to handle concurrent multi-device reconnections
- **Config write durability** — added `fsync()` before atomic rename for power-failure safety on Raspberry Pi
- **D-Bus monitor loop** — now checks `_running` flag for clean shutdown instead of running indefinitely
- **Fire-and-forget tasks** — `BridgeDaemon` now retains references in a `_background_tasks` set to prevent GC collection before completion
- **Callback error logging** — `on_status_change` failures raised from `debug` to `warning` level
- **`postMessage` origin check** — theme injection listener now validates message origin
- **`escHtml()` hardened** — added `"` and `'` encoding for attribute context safety
- **Thread-local event loop cleanup** — `atexit` handler closes leaked asyncio loops in PulseAudio helper threads
- **Brute-force dict capped** — `_failed` rate-limit dictionary limited to 1000 entries with oldest eviction
- **`AUDIO_UID` env var** — PulseAudio socket detection in `entrypoint.sh` now uses `${AUDIO_UID:-1000}` instead of hardcoded UID
- **`SYS_ADMIN` capability removed** — `docker-compose.yml` no longer requests unnecessary capability
- **Dependency bounds tightened** — `waitress<3.0.0` (was `<4`), `websockets<14.0` (was `<16`)
- **mypy checks enabled** — `check_untyped_defs` and `warn_return_any` now active
- **MA API credentials lock** — `set_ma_api_credentials()` now protected by dedicated mutex

### Added
- **`/api/health` endpoint** — lightweight, auth-free healthcheck returning `{"ok": true}`
- **`dev-requirements.txt`** — declares test/lint dependencies (pytest, pytest-asyncio, ruff, mypy)
- **65 new tests** (42 → 107 total) — new test files for `services/bluetooth.py`, `services/pulse.py`, `bluetooth_manager.py`, `services/daemon_process.py`, `scripts/translate_ha_config.py`, `routes/api.py`; shared `conftest.py` with `tmp_config` fixture

## [2.15.8] - 2026-03-09

### Fixed
- **websockets proxy compatibility** — `proxy=None` parameter is now version-gated (websockets ≥15 only); fixes `unexpected keyword argument 'proxy'` error on systems with websockets 14.x

## [2.15.7] - 2026-03-09

### Changed
- **Updated websockets to v15** — raised upper bound from `<15` to `<16`; added explicit `proxy=None` to all `websockets.connect()` calls to prevent unexpected proxy usage (websockets 15 auto-detects system proxies)
- **LXC: added `gcc` and `python3-dev`** to system packages in `install.sh` — enables compilation of sendspin's C volume-scaling extension (`_volume.c`) on platforms without pre-built wheels
- **LXC: bumped sendspin version** in `install.sh` and `upgrade.sh` from `>=5.1.3` to `>=5.3.0` to match `requirements.txt`

## [2.15.6] - 2026-03-09

### Fixed
- **Auto-unmute BT sink on connect** — PulseAudio may silently mute Bluetooth sinks on reconnect; the bridge now ensures the sink is unmuted in `configure_bluetooth_audio()` before restoring volume

### Changed
- **Switched to official PyPI sendspin package** (`>=5.3.0,<6`) — replaced the temporary git fork (`sendspin-cli@5.1.4`); upstream 5.3.2 includes the re-anchor fix and other improvements
- **Removed `git` from Docker builder stage** — no longer needed after switching from git-based pip dependency to PyPI

## [2.15.5] - 2026-03-09

### Fixed
- **Disable custom AppArmor profile** — the restrictive profile still blocked Python module imports on HAOS; temporarily disabled (`apparmor: false`) until a properly tested profile is ready

## [2.15.4] - 2026-03-09

### Fixed
- **AppArmor profile blocking Python startup on HAOS** — the custom AppArmor profile only allowed `/usr/local/lib/python3*/**` which covers site-packages but not `libpython3.12.so.1.0`. Broadened to `/usr/local/lib/** mr` and `/usr/local/bin/** ix`

## [2.15.3] - 2026-03-09

### Fixed
- **Re-anchor loop on stream start** — upgraded to sendspin-cli 5.1.4 which preserves the re-anchor cooldown timer across `clear()` calls, preventing rapid back-to-back re-anchors that caused audio dropouts on Bluetooth speakers

### Changed
- **Split armv7 CI into separate parallel workflow** — amd64/arm64 images publish immediately; armv7 builds via QEMU independently and appends to the manifest
- **Added git to Docker builder stage** — required for git-based pip dependencies

## [2.15.2] - 2026-03-09

### Fixed
- **ARM64 (aarch64) Docker build** — CI now builds multi-platform images for `linux/amd64`, `linux/arm64`, and `linux/arm/v7`, enabling installation on HA Green, Raspberry Pi 4/5, and other ARM/ARM64 devices
- **Parallel CI builds** — each architecture builds in its own runner (arm64 natively on `ubuntu-24.04-arm`), then manifests are merged — faster than sequential QEMU builds
- **Removed and re-added armv7** — `ha-addon/config.yaml` now correctly declares all three supported architectures

## [2.15.1] - 2026-03-09

### Fixed
- **mypy type error** — added `str | None` annotation to `bluetooth_sink_name` in `SendspinClient`, resolving the pre-existing mypy assignment error
- **ruff format** — wrapped long line in diagnostics endpoint

## [2.15.0] - 2026-03-09

### Added
- **Group player list in Diagnostics** — `/api/diagnostics` now returns full per-member details in `syncgroups[].members[]`: player state, volume, availability, and now-playing info per group
- **Bridge player enrichment in group diagnostics** — bridge members show BT connection, server connection, playing status, audio sink name, and BT MAC address
- **Enabled/Disabled status in Diagnostics** — `devices[]` and group members show `enabled` flag reflecting `bt_management_enabled` state; UI shows amber "Disabled" label for disabled devices
- **Diagnostics UI member list** — group members rendered with status icons (▶ playing, ✓ connected, ⚡ disconnected, 🌐 external, ⊘ disabled/unavailable) and now-playing track info
- **35 new unit tests** — `test_device_status.py` (11), `test_auth.py` (11), `test_state.py` (7), `test_ingress_middleware.py` (5). Total: 53 tests

### Fixed
- **TOCTOU race in zombie playback detection** — `_playing_since` and `_zombie_restart_count` were read outside `_status_lock`, risking `TypeError` on concurrent status updates
- **MA WebSocket command/response mismatch** — `_drain_cmd_queue` now matches responses by `message_id` instead of assuming the next message is the response (interleaved events could be consumed as responses)

### Changed
- **Timezone-aware timestamps** — all `datetime.now()` calls replaced with `datetime.now(tz=timezone.utc)` for consistent, unambiguous ISO timestamps
- **SSE state encapsulated** — `routes/api.py` no longer accesses private `state._status_version`/`_status_condition`; uses new public `get_status_version()` and `wait_for_status_change()` accessors
- **`_TRUSTED_PROXIES` configurable** — `TRUSTED_PROXIES` list in `config.json` extends the default set (127.0.0.1, ::1, 172.30.32.2)
- **`save_device_volume` readability** — replaced chained `__setitem__` lambda with named inner function
- **`DeviceStatus.copy()` return annotation** — now typed as `-> dict[str, object]`
- **Shared `list_bt_adapters()` helper** — extracted `bluetoothctl list` parsing into `services/bluetooth.py`, replacing inline duplicates

### Removed
- **Unused dependencies** — `flask-cors`, `psutil`, `python-dotenv` removed from `requirements.txt` (never imported)

## [2.14.1] - 2026-03-08

### Fixed
- **`DeviceStatus.copy()` included internal `_field_names` frozenset** — the `frozenset` added for fast `__contains__` lookups was included in `copy()` output, causing `TypeError: Object of type frozenset is not JSON serializable` on SSE status stream and API responses. Now excluded from serialization

### Added
- **Player status icons in group tooltip** — group badge tooltip now shows per-member status: ▶ playing, ✓ idle, ⚡ BT disconnected, ✕ offline. External members show ⊘ when unavailable (previously always 🌐)

## [2.14.0] - 2026-03-08

### Fixed
- **`VOLUME_VIA_MA` config silently lost on reload** — key was missing from `load_config()` allowed list, so the setting was dropped every time config was re-read from disk

### Added
- **`update_config()` helper** — atomic read-modify-write pattern extracted into a reusable function, replacing 6 duplicated implementations across `config.py`, `routes/api.py`, and `services/bluetooth.py`
- **MA WebSocket connection reuse** — player and queue commands now prefer the persistent MA monitor WebSocket instead of opening a fresh connection per command (halves latency), with automatic fallback to fresh connection on failure
- **Type hints on `BluetoothManager.__init__`** — `on_sink_found` and `client` parameters now have proper type annotations

### Changed
- **`VOLUME_VIA_MA` cached at module level** — eliminates per-request disk I/O on volume slider drags
- **`DeviceStatus.__contains__`** checks only declared dataclass fields via cached `frozenset` (was using `hasattr` which matched methods and dunders)
- **`asyncio.ensure_future` → `create_task`** — replaces deprecated API
- **`CancelledError` handling in `_keepalive_loop`** — clean shutdown without traceback
- **MA auth failure raises exception** — enables proper exponential backoff instead of rapid 2 s retries
- **`_run_bt_scan` split into 4 helpers** — `_run_bluetoothctl_scan`, `_parse_scan_output`, `_resolve_unnamed_devices`, `_enrich_audio_device` for testability
- **`_enrich_status_with_ma` extracted** from `get_client_status_for` — reduces function complexity
- **`_ma_syncgroup_id` temp key removed** — replaced with index-based `entry_syncgroup` mapping in `_build_groups_summary`
- **`pathlib` import moved to top level** in `bluetooth_manager.py` (was lazy-imported inside method)

## [2.13.3] - 2026-03-08

### Added
- **Battery level indicator** — displays battery percentage next to device name for Bluetooth devices that report battery via `org.bluez.Battery1` (e.g. headphones, portable speakers). SVG battery icon fills proportionally to charge level with color coding: green (>25%), yellow (≤25%), red (≤15%). Mains-powered devices show nothing. Polled every monitoring heartbeat (~10-30s). Requires `Experimental = true` in `/etc/bluetooth/main.conf` on the host for classic BT devices (HFP)

## [2.13.2] - 2026-03-08

### Fixed
- **Local devices shown as external in group tooltip** — on multi-device bridges (e.g. HAOS with 3 speakers), Sendspin assigns unique UUID `group_id` per session even when devices share the same MA sync group. Each local device appeared as 🌐 (external) to the others. Now merges group entries that resolve to the same MA syncgroup before computing external members
- **JS group lookup mismatch after merge** — group badge lookup now matches by `player_name` membership instead of `group_id` equality, since merged groups use one arbitrary Sendspin UUID

## [2.13.1] - 2026-03-08

### Fixed
- **Cross-bridge group badge not showing** — `_build_groups_summary()` compared Sendspin's `group_id` (UUID) against MA's `syncgroup_id` (`syncgroup_XXX`), which are different ID systems and never matched. Now resolves MA syncgroup via player-name mapping first
- **Group badge missing on single-device bridges** — `/api/status` didn't include `groups` in the response for single-device setups (only SSE did). The polling handler in `app.js` reads `status.groups`, so the badge never rendered
- **`group_name` always null in groups API** — Sendspin sends `group_name=None`; now enriched from MA API syncgroup name in `_build_groups_summary()`
- **Waitress 3.x SSE crash** — removed `Connection: keep-alive` hop-by-hop header from SSE response that caused `AssertionError` in Waitress 3.x (strict PEP 3333 enforcement)
- **Devices not rendering in Web UI** — fixed `ReferenceError: data is not defined` in `app.js` where both polling and SSE handlers referenced `data.groups` instead of `status.groups`

### Changed
- **LXC: mask bluetooth.service** — container's `bluetooth.service` is now masked (not just disabled) to prevent accidental restarts that crash `bluetoothd` and break PulseAudio A2DP state
- **LXC: service stop timeout** — `sendspin-client.service` now has `TimeoutStopSec=15` and `KillMode=mixed` to prevent indefinite hang during service stop

## [2.13.0] - 2026-03-08

### Added
- **Auto-populate BRIDGE_NAME** — on first startup, `BRIDGE_NAME` is automatically set to the machine hostname and persisted to `config.json`. Users can see and modify it in the Web UI before adding any Bluetooth devices, eliminating duplicate player names in multi-bridge setups
- **Cross-bridge sync group visibility** — group badge now shows `🔗 GroupName +N` where N is the count of players from other bridges in the same MA sync group. Hovering reveals the full member list with ✓ (local) and 🌐 (external) markers
- **GitHub Issues infrastructure** — 3 structured issue templates (Bug Report, Bluetooth/Audio, Feature Request), 16 project labels, and Discussions Welcome post for community support routing

### Changed
- Bridge name config label updated to indicate auto-fill behavior
- Group badge stays permanently visible (not hover-only) when cross-bridge members exist in the sync group
- `_build_groups_summary()` now enriches group data with external member info from MA API cache

### Removed
- **`BRIDGE_NAME_SUFFIX`** option — no longer needed since `BRIDGE_NAME` is auto-populated with hostname. Existing configs with this option are silently ignored

## [2.12.6] - 2026-03-08

### Fixed
- **SSE through HA Ingress** — Added 2 KB initial padding to flush proxy buffers (Nginx, HA Ingress, Cloudflare) so SSE events stream in real-time instead of arriving in buffered batches
- **SSE reconnect** — Instead of permanently falling back to polling after the first SSE error, the client now retries with exponential backoff (1 s → 16 s, up to 5 attempts) and polls only while reconnecting

## [2.12.5] - 2026-03-08

### Fixed
- **HA Ingress cache bypass** — Static assets (JS/CSS) now use path-based versioning (`/static/v2.12.5/app.js`) instead of query-string (`?v=`). HA Ingress proxy strips query parameters, causing stale cached assets to be served; embedding the version in the URL path guarantees a fresh fetch on every upgrade

## [2.12.4] - 2026-03-08

### Fixed
- **HA Ingress HTML caching** — Added `Cache-Control: no-cache, no-store, must-revalidate` headers to HTML responses. Prevents HA Ingress proxy and browsers from serving stale HTML pages with old static asset references

## [2.12.3] - 2026-03-07

### Fixed
- **Static asset cache-busting** — CSS/JS files now include `?v=<VERSION>` query string to force browser reload on upgrade. Fixes stale UI rendering through HA Ingress proxy

### Changed
- `VERSION` is now injected into all templates via Flask context processor (previously only passed to `index.html`)

## [2.12.2] - 2026-03-07

### Changed
- **Lazy player registration** — sendspin daemon now starts only after Bluetooth actually connects, eliminating phantom players in Music Assistant and unnecessary double-restart at container startup
- Devices without Bluetooth (no MAC configured) still start immediately on default audio

## [2.12.1] - 2026-03-07

### Removed
- **MPRIS module** (`mpris.py`): deleted `MprisIdentityService`, `pause_all_via_mpris()`, `play_via_mpris()` — all were dead code with zero call sites. MA discovers players via sendspin WebSocket, not D-Bus MPRIS
- D-Bus session bus startup from `entrypoint.sh` (was only needed for MPRIS)
- `aiosendspin-mpris` dependency from LXC install scripts

### Changed
- Documentation fully synchronized with v2.12.0 codebase: rewrote `.github/copilot-instructions.md`, updated `CLAUDE.md`, `CONTRIBUTING.md`, README features (categorized into 6 groups), docs-site API/architecture/configuration/contributing pages
- Auto-reconnect description clarified: instant disconnect detection via D-Bus, 10s polling only as fallback

## [2.12.0] - 2026-03-07

### Added
- **Zombie playback watchdog**: auto-restarts subprocess after 15s of `playing=True` with no audio data (`streaming=False`), up to 3 retries
- **BT churn isolation** (opt-in): auto-disables BT management for devices that reconnect too often within a sliding window; configurable via `BT_CHURN_THRESHOLD` (0=disabled, default) and `BT_CHURN_WINDOW` (default 300s)
- **Stale equalizer indicator**: frozen red equalizer bars when MA reports playing but no audio is streaming; playback text shows "▶ No Audio"

### Fixed
- **Playback state cleanup**: clear playing/streaming status when subprocess is stopped, preventing stale indicators after manual stop

## [2.11.0] - 2026-03-07

### Added
- **OpenWrt LXC deployment**: new `lxc/install-openwrt.sh` installer for OpenWrt-based routers (Turris Omnia, etc.) with procd service management
- **Documentation**: English and Russian infographics added to README and docs-site

### Fixed
- **SSE (HA ingress)**: send current status immediately on SSE connect and reduce heartbeat from 30s to 15s — fixes delayed updates when opening the web UI through Home Assistant menu

## [2.10.16] - 2026-03-06

### Fixed
- **LXC installer**: download all app modules (config, state, routes, services, templates, static) instead of only 2 files
- **LXC PulseAudio**: replace deprecated `enable-lfe-remixing` with `remixing-produce-lfe`/`remixing-consume-lfe` for PA 17+ (Ubuntu 24.04)
- **LXC PulseAudio**: remove `User=pulse`/`Group=pulse` from systemd unit — PA `--system` mode requires root
- **LXC PulseAudio**: add tmpfiles.d entry for `/var/run/pulse` persistence across reboots
- **Config save**: empty string values for numeric fields (`SENDSPIN_PORT`, `PULSE_LATENCY_MSEC`, `BT_CHECK_INTERVAL`, `BT_MAX_RECONNECT_FAILS`) no longer crash with `ValueError`
- **Config save**: `VOLUME_VIA_MA` added to POST whitelist — setting was silently dropped on save

## [2.10.15] - 2026-03-06

### Fixed
- **Group volume with multiple sync groups**: `group_volume` is now sent once per unique MA sync group among the selected targets, instead of only the first. Devices not in any sync group still get local pactl fallback.

## [2.10.14] - 2026-03-06

### Fixed
- **Group volume ignoring devices not in MA sync group**: devices like OpenMove that are selected in the UI but not part of a Music Assistant sync group now receive volume changes via local pactl fallback when group volume is set through the MA path.

## [2.10.13] - 2026-03-06

### Fixed
- **Volume/mute status not updating on MA path**: bridge_daemon now emits status to parent process after receiving VolumeChanged/Mute echo from MA via sendspin protocol. Previously only pactl was updated but the parent process status remained stale.

## [2.10.12] - 2026-03-06

### Changed
- **Single-writer volume architecture**: bridge_daemon (subprocess) is now the sole writer to PulseAudio sink volume. API no longer optimistically updates local status on MA path — waits for the actual echo from MA via sendspin protocol. Eliminates all feedback loops, bouncing, and group volume desync.
- **Removed `_handle_player_updated` volume sync** from MA monitor — was a redundant third path causing stale volume overwrites.

### Added
- **`VOLUME_VIA_MA` config option** (default: `true`): toggle to disable MA API volume proxy entirely, forcing all volume/mute changes through direct pactl. Available in web UI Settings and HA addon config.

### Fixed
- **Group volume bounce**: setting group volume to 40 no longer jumps to 47 then 55 — MA's proportional recalculation now flows cleanly through a single path.
- **Volume jump on track change**: eliminated competing volume writers that caused speakers to briefly change volume when a new track starts.

## [2.10.11] - 2026-03-06

### Fixed
- **Volume bounce/jump on track change and individual adjustment**: eliminated triple feedback loop where API, sendspin protocol echo, and MA monitor event all set PA sink volume simultaneously. Now bridge_daemon is the single writer to pactl.

## [2.10.10] - 2026-03-06

### Fixed
- **MA volume/mute path missing local update**: hybrid volume/mute via MA API now updates local status, syncs subprocess, and persists to config — UI no longer shows stale values after MA-proxied changes.
- **Progress timer runaway**: elapsed time kept incrementing after playback stopped (e.g. 95:53 / 2:57) because the MA progress snapshot lacked a `state === 'playing'` guard. Added state check and capped elapsed at duration.

## [2.10.9] - 2026-03-06

### Added
- **Hybrid volume control**: volume and mute commands are now routed through the MA WebSocket API when connected, keeping MA's UI in sync. Falls back to direct pactl when MA is unavailable.
- **Delta-based group volume**: group volume slider uses MA's `players/cmd/group_volume` (preserves relative speaker proportions) instead of flat value.
- **`force_local` API parameter**: bypass MA proxy and use direct pactl for volume/mute when needed.
- 6 new unit tests for hybrid volume routing logic (15 total).

### Fixed
- **Volume subprocess desync**: web UI volume changes now sync into the daemon subprocess, preventing reverts on next status emit.
- **Group slider lock**: `_userTouched` flag on group volume slider now resets after 3 seconds, restoring auto-sync with average device volume.
- **MA metadata stale on restart**: added 3-second delay between disconnect and reconnect to allow MA to process `ClientRemovedEvent` before re-registration (ref: music-assistant/support#5049).

### Improved
- Adaptive ThreadPool for volume: ≤3 devices use simple loop, 4+ use ThreadPoolExecutor.
- Unified debounce to 300ms for both individual and group volume sliders.

## [2.10.8] - 2026-03-06

### Improved
- **Observability**: all 27 silent `except: pass` blocks now log exception details at DEBUG level — issues are visible with `LOG_LEVEL=DEBUG` without changing runtime behavior.
- **Thread safety**: `run_coroutine_threadsafe` calls now have a 5-second timeout to prevent deadlocks; all fire-and-forget asyncio tasks have `done_callback` for exception logging.
- **Test infrastructure**: added pytest with 9 unit tests covering config loading, volume persistence, MAC-to-player-ID mapping, and password hashing.

## [2.10.7] - 2026-03-06

### Fixed
- **MA→BT volume sync broken**: `_sync_bt_volume()` accessed non-existent attribute `_bt_sink_name` on `BluetoothManager` instead of `bluetooth_sink_name` on the client — volume sync from Music Assistant to Bluetooth speakers was completely non-functional.
- **Volume restore at 0% ignored**: falsy check `if not restored_volume` treated volume=0 as "no saved volume"; now uses `if restored_volume is None`.
- **`/api/pause` endpoint returning 404**: `pause_player()` function was defined but missing the `@api_bp.route` decorator, causing per-device pause to fail for solo players and filtered Pause All.
- **Thread safety**: `set_bt_management_enabled()` now stops the daemon subprocess via `asyncio.run_coroutine_threadsafe()` instead of calling `kill()` directly from a Flask WSGI thread.
- **Config read consistency**: GET `/api/config` now acquires `config_lock` to prevent torn reads during concurrent writes.

### Removed
- Dead code: `_bridge_daemon` attribute (always None), `volume_restore_done` (never read), backward-compat aliases (`_save_device_volume`, `_config_lock`, `_clients_lock`).
- Legacy shell-based volume restore in `entrypoint.sh` (Python handles this).
- Dead anti-feedback attributes `_volume_sync_pending` and `_last_bt_volume` in MA volume sync (never set anywhere).

### Changed
- Normalized `CONFIG_FILE` imports across all modules (removed inconsistent aliases `_CONFIG_PATH`, `_CONFIG_FILE`).
- Misleading log "Failed to connect after 5 attempts" → "Failed to connect (not connected after 5 status checks)".
- `ThreadPoolExecutor` import moved from module level to `main()` where it's used.
- Added design note to `services/pulse.py` explaining per-call PA connection trade-off.

## [2.10.6] - 2026-03-06

### Fixed
- Device sorting: group members now always appear adjacent. Sort order: group score → group_id → individual score (previously score-first could split same-group devices apart).

## [2.10.5] - 2026-03-05

### Fixed
- Code style: simplified equality check in `_find_solo_player_queues` per ruff SIM109.

## [2.10.4] - 2026-03-05

### Fixed
- **MA integration for WH-1000XM4 (solo player)**: `_find_solo_player_queues` now matches MA's internal queue ID format `"up<uuid_no_hyphens>"` in addition to the raw UUID. MA uses this format for individual (non-syncgroup) player queues, so solo players now correctly receive now-playing, track, and transport control data from MA API.
- Fixed `websockets.connect` call in `/api/debug/ma` to use `additional_headers` instead of deprecated `extra_headers`.

## [2.10.3] - 2026-03-05

### Added
- `/api/debug/ma` endpoint: dumps MA now-playing cache keys, discovered groups, per-client player IDs, and live queue IDs fetched from MA WebSocket. Useful for diagnosing MA integration issues.

## [2.10.2] - 2026-03-05

### Fixed
- **MA integration for WH-1000XM4**: name matching in `discover_ma_groups` now normalizes both names to alphanumeric-only before substring comparison. `"wh1000"` now correctly matches `"WH-1000XM4"` (previously the hyphen broke the match).

## [2.10.1] - 2026-03-05

### Added
- **MA API badge**: small "api" badge appears next to the MA connection indicator when MA API integration is active and delivering track data for a device.

### Fixed
- **Mute state reset on muteall/unmute**: daemon subprocess now receives `set_mute` command after each mute/unmute operation so its internal state stays in sync; prevents subsequent status emits from reverting muted state to `false`.
- **MA data for WH-1000XM4 and similar devices**: MA now-playing lookup now uses the Sendspin-reported `group_id` (which is the MA syncgroup ID) as a fallback when name-matching in `discover_ma_groups` didn't produce a match. The MA monitor also now picks up syncgroup queues reported live by bridge devices, not only those discovered at startup.
- **Group badge hover-only for solo players**: fixed condition — now based on whether any other device shares the same `group_id`, rather than the absence of `group_id` (every Sendspin player has a `group_id`).
- **Transport button sizes**: all 5 buttons (◀◀ ▮▮ ▶▶ ⇄ ↻) now render at uniform size via `inline-flex` with fixed `min-width`/`height`.


### Added
- **MA data for solo (ungrouped) players**: devices not in any Sendspin syncgroup now receive track info, progress bar, and transport controls (prev/next/shuffle/repeat) from their own MA queue. Previously only grouped devices had access to MA metadata.

### Changed
- **Shuffle ⇄ / Repeat ↻ in transport row**: buttons moved from secondary hover row into the main control row alongside ◀◀ ▮▮ ▶▶, hover-only, matching the same button style. Replaced emoji with Unicode text symbols.
- **Group badge hover-only for solo players**: devices without a syncgroup show the group/player label only on card hover.
- **Delay badge hover-only**: static delay indicator in the Sync column is now hidden by default and appears only on card hover.

### Fixed
- **Mute state reset on BT reconnect**: daemon subprocess now receives the current muted state on start instead of always emitting `muted: false`, preventing the mute icon from resetting after a Bluetooth reconnect or re-anchor.

## [2.9.9] - 2026-03-05

### Changed
- **Multi-syncgroup MA now-playing**: MA track/progress/controls are now scoped per syncgroup — each device only shows data from its own MA group; devices not in any group show no MA data.
- **Shuffle/repeat in transport row**: ⇄ and ↻ buttons moved into the main controls row alongside ◀◀ ▮▮ ▶▶, hover-only, same visual style.
- **Volume column wider**: volume column widened (1.25fr) at the expense of sync column (0.5fr) so long sink names don't wrap.

### Fixed
- **Per-device MA scoping**: disconnected/Released devices no longer show progress bar or track info from another device's MA group.

## [2.9.8] - 2026-03-05

### Changed
- **Connection column layout**: BT MAC and MA host:port now appear below their respective rows on hover instead of inline to the right; connection column narrowed (0.75fr), playback column widened (1.5fr).
- **Transport controls**: ◀◀ ▮▮ ▶▶ stay in the status row — now fit comfortably in the wider playback column.

### Fixed
- **Album art tooltip**: removed inline `style="display:none"` blocking CSS hover rule; `overflow:visible` on playback column prevents clipping of the absolute-positioned popup.
- **Released devices**: prev/next/shuffle/repeat MA controls no longer shown on Released (no-sink) devices — visibility now gated on `has_sink` per device.

## [2.9.7] - 2026-03-06

### Added
- **Album art tooltip**: hovering over the track name row shows a 120×120 album cover popup (from MA now-playing `image_url`).
- **MA group name in UI**: device cards and group filter dropdown now show the human-readable MA syncgroup name (e.g. "Sendspin BT") instead of the raw Sendspin session UUID tail.

### Changed
- **Unified progress bar**: single bar per card — MA data takes priority when connected, Sendspin native data used as fallback. Separate MA progress bar removed.
- **Transport controls redesign**: ◀◀ ▮▮/▶ ▶▶ now appear in a single row with consistent style; prev/next hidden when MA not connected. Shuffle/repeat moved to hover-only secondary row (appear on card hover).

### Fixed
- `HISTORY.md` added — non-technical project evolution overview.



### Fixed
- **Web UI broken** (`app.js`): duplicate closing brace in `renderDiagnostics()` caused a JavaScript syntax error that prevented the entire UI from loading.
- **MA monitor disabled**: `websockets` package was missing from `requirements.txt`, causing the MA WebSocket monitor to be permanently disabled on startup (`websockets not installed — MA monitor disabled`).



### Added
- **MA Monitor** (`services/ma_monitor.py`): persistent WebSocket connection to Music Assistant that subscribes to `player_queue_updated` / `player_updated` events in real time. Falls back to polling every 15 s if event subscription is unavailable. Auto-reconnects with exponential backoff.
- **MA now-playing API**: `GET /api/ma/nowplaying` — returns current track, artist, album, image URL, elapsed time, shuffle/repeat state and queue position.
- **MA queue commands API**: `POST /api/ma/queue/cmd` — accepts `next`, `previous`, `shuffle`, `repeat`, `seek` actions forwarded to the active MA syncgroup.
- **SSE now-playing**: each SSE status event now includes a `nowplaying` field with the full MA metadata (only when MA is connected).
- **UI playback controls**: when MA is connected, the Playback column shows ⏮ ⏭ 🔀 🔁 control buttons, MA track/artist metadata (overriding Sendspin MPRIS data), and a live progress bar.
- **Automatic player metadata refresh**: on each MA monitor connect, fetches all MA players, compares `device_info.product_name` / `manufacturer` against current version and hostname; if stale and not playing, triggers a reconnect so MA receives updated device info.
- **Diagnostics — MA status**: `GET /api/diagnostics` now includes an `ma_integration` field (`configured`, `connected`, `url`, syncgroups list). The Diagnostics page shows an MA API row with green/red indicator and each syncgroup as a sub-row.
- `state.py`: `is_ma_connected()`, `set_ma_connected()`, `get_ma_now_playing()`, `set_ma_now_playing()`.
- `sendspin_client.py`: `send_reconnect()` public method to trigger subprocess reconnect.
- `services/daemon_process.py`: new `reconnect` stdin command handler.

### Fixed
- **Critical**: `MA_API_URL` and `MA_API_TOKEN` were not in the `allowed_keys` whitelist in `load_config()`, so they were silently filtered out and never passed to the MA API discovery code. MA group discovery was always skipped even when credentials were correctly saved in `config.json`.
- **`POST /api/pause_all` (play/unpause)**: grouped players now resume via `ma_group_play()` (MA REST API) instead of individual Sendspin session-group commands. Using session-group `play` commands caused MA to break group sync. Solo players continue to use direct subprocess commands.

## [2.9.3] - 2026-03-05

### Fixed
- HA addon mode: `MA_API_URL` and `MA_API_TOKEN` set via the web UI are now preserved across addon restarts. Previously `translate_ha_config.py` overwrote them with empty values from `options.json` on every restart.

## [2.9.2] - 2026-03-05

### Fixed
- MA API URL: auto-prepend `http://` scheme if user enters `localhost:8095` without scheme — `music-assistant-client` requires a full URL.
- Saving config via web UI now normalizes `MA_API_URL` (adds `http://` if missing) before writing `config.json`.
- **`POST /api/ma/rediscover`** — new endpoint to re-run MA syncgroup discovery without restarting the addon. Useful after changing MA API credentials via the web UI.


### Fixed
- MA API URL auto-detection in HA addon mode now uses `localhost:8095` instead of `homeassistant.local:8095` (both addons share host networking, mDNS may not resolve inside the container).
- `SUPERVISOR_TOKEN` (HA auth token) is no longer incorrectly used as MA API token — a clear warning is now logged instructing the user to create a long-lived token in MA → Settings → API Tokens.
- `MA_API_TOKEN` form field: empty submit no longer overwrites an existing saved token.

### Added
- `MA_API_URL` and `MA_API_TOKEN` fields are now visible in the web UI Configuration → Advanced settings section, so users can configure MA API integration without editing `config.json` manually.

## [2.9.0] - 2026-03-05

### Added
- **Music Assistant API integration** (`MA_API_URL` + `MA_API_TOKEN` config options): when configured, the bridge connects to the MA WebSocket API at startup to discover persistent MA syncgroup players.
- **`GET /api/ma/groups`** — returns all MA syncgroup players with full member info (id, name, playback state, volume, availability) from the MA API.
- **Correct group resume**: `POST /api/group/pause` with `action=play` now sends play to the **persistent MA syncgroup player** (`syncgroup_*`) via MA API instead of the transient Sendspin session group. This correctly restores all group members in sync, matching the behaviour of the MA UI resume button. Falls back to Sendspin session group command if MA API is not configured.
- `music-assistant-client` dependency added.

### Changed
- MA group names in bridge UI now reflect the persistent MA group name (e.g. "Sendspin BT") when MA API is configured.

## [2.8.2] - 2026-03-05

### Fixed
- **Per-device pause incorrectly fell back to `/api/pause` for grouped players**: `onDevicePause()` checked local `groupSize > 1` to decide between `/api/group/pause` and `/api/pause`. After MA restructures groups (e.g. post-pause), `groupSize` could drop to 1 causing the wrong endpoint. Now checks `group_id != null` directly — if a player has a `group_id` it is always in an MA group and `/api/group/pause` is always used.

## [2.8.1] - 2026-03-05

### Fixed
- **`/api/pause` endpoint returning 404**: `pause_player()` function was defined but missing the `@api_bp.route` decorator, causing per-device pause to fail for solo players and filtered Pause All.

## [2.8.0] - 2026-03-05

### Added
- **`GET /api/groups`** — new endpoint returning a consolidated list of MA player groups. Players sharing the same `group_id` are merged into one entry with `members`, `avg_volume`, and `playing` state. Solo players appear as single-member entries with `group_id: null`.
- **`POST /api/group/pause`** — pause or resume a specific MA sync group by `group_id`. Sends the command to one member only; MA propagates it to the whole group (sending to each member individually would break sync).
- **`group_id` filter for `POST /api/volume`** — set volume for all members of a specific MA sync group in one call (alongside existing `player_name`/`player_names` filters).
- **`groups` field in SSE stream** — every status push now includes an aggregated group summary alongside per-device status, so clients can render group structure without computing it from individual devices.

### Fixed
- **Group filter dropdown broken**: `onGroupFilterChange()` referenced `inGroup` before it was declared — selecting a group in the filter had no effect.
- **Per-device pause button sent to wrong group**: `onDevicePause()` called `/api/pause_all` for grouped devices (affected all groups), now correctly calls `/api/group/pause` with the specific `group_id`.

### Removed
- Unused `play_via_mpris` import in `routes/api.py` and its `__all__` export in `mpris.py` — play/resume now goes through `send_group_command` (same path as pause).

## [2.7.17] - 2026-03-05

### Fixed
- **Group resume via MPRIS**: pressing ▶ on a grouped player now sends MPRIS Play (MA is the initiator) instead of a direct IPC command — this preserves group sync after pause. Previously MA would create a separate session for the individual player instead of restoring the group.

## [2.7.16] - 2026-03-05

### Fixed
- **Individual pause button in sync groups**: clicking ▮▮/▶ on a grouped device now pauses/unpauses the whole group via `/api/pause_all` — previously PLAY from a single group member caused MA to break the group into separate sessions

## [2.7.15] - 2026-03-05

### Fixed
- **Intermittent volume lag**: `/api/volume` now sets sink volume for all target devices concurrently via `ThreadPoolExecutor` instead of serially — with 3 devices the worst case dropped from ~15 s to ~5 s

### Improved
- Default `WEB_THREADS` bumped from 4 → 8 to reduce Waitress thread starvation when multiple browser tabs hold SSE connections

## [2.7.14] - 2026-03-05

### Fixed
- **KA s column header misaligned** — header grid had 8 columns vs 9 in device rows; "KA s" appeared over the delete button column
- **"Show all" label overflow** in paired devices section — title span now shrinks with ellipsis, label stays visible
- **Paired devices sort order** — bridge-configured devices (active and inactive) listed first, then others alphabetically

### Improved
- **PulseAudio performance**: restored thread-local event loop reuse in sync PA wrappers (reverted in 2.7.12 was misdiagnosis; actual root cause was the deadlock fixed in 2.7.13)

## [2.7.13] - 2026-03-05

### Fixed
- **Deadlock** in `load_adapter_name_cache()` — `get_adapter_name()` acquired `_adapter_cache_lock` then called `load_adapter_name_cache()` which tried the same non-reentrant lock; every `/api/status` request deadlocked, starving Waitress threads (root cause of web UI hanging since v2.7.10)

## [2.7.12] - 2026-03-05

### Fixed
- **Web UI unresponsive**: reverted thread-local event loop in PulseAudio sync wrappers — `pulsectl_asyncio` leaves resources on the loop causing `run_until_complete()` to block, starving all Waitress worker threads

## [2.7.11] - 2026-03-05

### Improved
- **PulseAudio performance**: reuse thread-local event loop in sync PA wrappers instead of creating/destroying per call
- **BT thread isolation**: dedicated `ThreadPoolExecutor(2)` for long-running Bluetooth operations (pair, connect, configure) — prevents default pool starvation on low-core systems
- **Shallow copy**: `DeviceStatus.copy()` uses dict comprehension over `fields()` instead of deep `asdict()` (all fields are immutable)
- **Scan guard**: concurrent BT scans rejected with HTTP 409 — prevents overlapping `bluetoothctl scan on` interference

### Refactored
- **D-Bus monitor**: extracted inner monitoring loop into `_inner_dbus_monitor()` method, replaced `restart_outer` flag with clean `return` flow

## [2.7.10] - 2026-03-05

### Fixed
- **Socket leak**: fixed file descriptor leak in `get_ip_address()` — socket now uses context manager
- **Thread safety**: `options.json` writes in `persist_device_enabled()` now held under `config_lock`; added missing locks to `load_config()` and `load_adapter_name_cache()`; protected all unprotected config reads with `_config_lock`
- **Config validation**: `api_config` POST now rejects non-string values for `SENDSPIN_SERVER`, `BRIDGE_NAME`, `TZ`, and `LOG_LEVEL`
- **Keepalive buffer**: clarified silence buffer calculation for readability (result unchanged: 88200 bytes = 500 ms)
- **Adapter resolution**: use sysfs for `hciN`↔MAC resolution, fall back to `bluetoothctl` ordering
- **Volume control**: `set_volume` default now targets all clients, not just the first
- **Daemon logging**: removed debug comment and raw payload repr from group update log
- **Status serialization**: moved `_last_status_json` before `_emit_status`; replaced O(N) serialize loop

### Improved
- **Runtime detection**: replaced mutable global cache with `functools.lru_cache` for thread-safe caching
- **Pulse helpers**: deduplicated `get_sink_input_ids()` by delegating to the existing async implementation
- **Code cleanup**: removed redundant `import re` inside `pair_device()` (already imported at module level)

### Refactored
- **Architecture**: decoupled `BluetoothManager` from `SendspinClient` via `on_sink_found` callback
- **Adapter cache**: replaced `_adapter_cache_loaded` bool with `threading.Event`
- **Logging**: replaced f-string log calls with lazy `%s` format throughout
- **Naming**: renamed `_config_lock`/`_clients_lock` to public names
- **Modules**: added `__all__` to public modules for explicit API surface
- **Imports**: moved `import time` and `import asyncio` from function bodies to module top
- **BT availability**: cached `check_bluetooth_available()`; log unknown `DeviceStatus` keys

## [2.7.9] - 2026-03-05

### Fixed
- **HA auth**: removed `mfa_module_id` from MFA step payload — HA schema only accepts `code`, causing HTTP 400 "User input malformed"

## [2.7.8] - 2026-03-05

### Fixed
- **HA auth**: `client_id` now included in every login_flow step submission — without it HA Core returned HTTP 400 and authentication always failed

## [2.7.7] - 2026-03-05

### Fixed
- **HA auth**: improved error logging in HA login_flow steps to diagnose authentication failures

## [2.7.6] - 2026-03-05

### Added
- **HA addon — 2FA authentication**: login now uses the HA Core `/auth/login_flow` API instead of the Supervisor shortcut, enabling full two-factor authentication (TOTP). A second form step appears when 2FA is configured. Falls back to Supervisor auth only when HA Core is unreachable (network failure), never on HTTP errors, preventing MFA bypass.

### Improved
- **Configuration — Keepalive**: replaced the checkbox + hidden interval sub-row with an inline number field in the main device row. Set to `0` to disable (default); minimum non-zero value is 30 s; maximum 3600 s.

## [2.7.5] - 2026-03-05

### Fixed
- **Web UI**: fixed JS syntax error (`missing ) after argument list`) in `_updateGroupFilter()` that prevented device cards from rendering

## [2.7.4] - 2026-03-05

### Added
- **Log level control**: debug logging can now be enabled via HA addon option `log_level` (info/debug) or toggled at runtime from the **Advanced settings** panel in the web UI without a container restart. The selected level is applied immediately to the main process and all running device subprocesses, and is persisted to `config.json`.

## [2.7.3] - 2026-03-05

### Fixed
- **Web UI — Group badge**: group filter and badge now show the last segment of the UUID when `group_name` is not provided by MA (e.g. `332984a9c660`); full UUID available in tooltip on hover

### Improved
- **Diagnostics — Group name**: added detailed logging of raw `GroupUpdateServerPayload` to diagnose whether MA sends a human-readable group name — will drive future implementation of MA REST API group name resolution

## [2.7.2] - 2026-03-05

### Improved
- **Web UI — Header**: Docs and GitHub links moved out of `<h1>` into a proper nav row below the title; keyboard shortcuts hint relocated to the header right column (always visible)
- **Web UI — Device cards**: "Released" badge displayed in device card header when BT management is disabled, so state is immediately obvious without reading the BT status row
- **Web UI — Group badge**: raw hex UUID hashes (e.g. `332984a9c660`) no longer shown as group name — badge hidden when MA hasn't assigned a human-readable name
- **Web UI — Group volume**: slider initialises from the average volume of active/connected devices instead of a fixed 50%
- **Web UI — Sync column**: "Re-anchors" count now has a tooltip explaining the term; colour coding for high counts (>10 yellow, >100 red)
- **Web UI — Diagnostics**: BT audio sink names rendered as individual `<code>` blocks with word-break, replacing the unreadable comma-joined string
- **Web UI — Mute button**: state tracked via CSS class `.card-icon-btn.muted` instead of inline `style.background`, fixing the broken appearance in dark theme
- **Web UI — Auto-refresh button**: active state uses CSS class `.auto-on` instead of hardcoded `#10b981` colour
- **Web UI — Config dirty state**: unsaved changes show a dot indicator on the Configuration summary and trigger a browser `beforeunload` warning
- **Web UI — Advanced settings**: button label shows count of non-default fields (e.g. "Advanced settings (2)") after config loads and on any change
- **Web UI — BT scan**: animated CSS spinner shown while scan is in progress instead of static "Scanning…" text
- **Web UI — Paired devices**: RSSI-only device names (e.g. `RSSI: 0xff…`) replaced with "Unknown device" in the add-device list
- **Web UI — Re-pair confirm**: confirmation dialog before executing Re-pair to prevent accidental 25-second interruption
- **Web UI — Tooltips**: descriptive `title` attributes on Release and Reclaim buttons explaining what each action does
- **Web UI — Error toasts**: display for 6 s instead of 3 s to give time to read error messages
- **Web UI — Progress time**: font-size increased from 10 px to 12 px for readability
- **Web UI — BT config table**: horizontal scroll shadow on `.bt-table-wrap` indicates overflow content on narrow viewports
- **Web UI — Keepalive layout**: keepalive controls extracted from the 8-column grid into a sub-row, fixing the "orphaned 30 ×" row artifact visible in previous releases
- **Web UI — Mobile actions**: action buttons on device cards now wrap in a `flex-row` layout instead of stacking vertically, fitting more actions per row on small screens

## [2.7.1] - 2026-03-05

### Fixed
- **Release/Reclaim button**: button text and class now update immediately on API success without waiting for SSE — previously showed stale label until the next server-sent event
- **Released device BT status**: devices with `bt_management_enabled=false` now correctly display "Released" in the web UI instead of "BT Reconnecting…"
- **Exponential backoff for BT reconnect**: consecutive failed reconnect attempts now use increasing delays (10 s × 2^(attempt-3), capped at 300 s), reducing radio interference with other A2DP devices on the same adapter during prolonged disconnection

## [2.7.0] - 2026-03-05

### Added
- **Keepalive silence stream**: per-device opt-in feature that periodically sends a short PCM silence burst to the Bluetooth sink to prevent speakers from auto-disconnecting during silence. Configurable interval (10–300 s, default 30 s). Available in web UI config and HA addon.
- **`WEB_THREADS` env var**: configurable Waitress HTTP thread count (default 4, recommend 16 for deployments with 20+ devices)

### Improved
- **Graceful shutdown**: players are now paused via subprocess stdin IPC (`{"cmd":"pause"}`) in parallel before stopping, replacing the fragile MPRIS D-Bus approach. Works reliably even when `dbus-python` is not available
- **Group-aware BT disconnect pause**: when a BT disconnect is detected, solo players receive a pause signal before the daemon stops; grouped players skip it so other group members continue uninterrupted
- **Scalability — SSE batching**: `notify_status_changed()` now batches notifications within a 100 ms window, preventing SSE storms when many devices update status simultaneously (reduces events ~10× under mass-reconnect)
- **Scalability — ThreadPoolExecutor**: explicit pool sized to `min(64, N_devices×2+4)` workers, preventing BT reconnect queue starvation at 100+ devices
- **Scalability — D-Bus bus reuse**: `MessageBus` connection is reused across BT reconnect iterations per device (was re-created each loop); reconnects only when the bus is unresponsive
- **Scalability — keepalive jitter**: random startup delay (0..interval) staggers initial silence bursts across devices
- **Scalability — status monitor**: `_status_monitor_loop` sleep increased from 2 s to 5 s, reducing asyncio wakeups from 50/s to 20/s at 100 devices

### Fixed
- **Race condition — group_id read**: `group_id` status field is now read under `_status_lock` before the BT-disconnect pause decision, preventing stale reads from concurrent daemon reader threads



### Improved
- **Web UI — Player name color**: device names now use `--primary-text-color` (black/white depending on theme) instead of `--primary-color` (blue), improving readability in both light and dark themes
- **Docs**: comprehensive web-ui.md rewrite documenting all v2.6.x features with new screenshots; usage examples and HA automation scenarios added to the home page

## [2.6.9] - 2026-03-04

### Fixed
- **Concurrent reconnect race**: `BluetoothManager.connect_device()` now uses a `threading.Lock` — a second concurrent call waits for the first and returns its result, eliminating duplicate `configure_bluetooth_audio()` runs and double subprocess spawns on reconnect
- **Duplicate `start_sendspin()` guard**: `asyncio.Lock` on `SendspinClient.start_sendspin()` drops concurrent calls that arrive while a daemon is already starting

### Improved
- **Web UI — EQ bars**: animated EQ bars moved from the Volume column to beside the player name (like Music Assistant); triggered by `playing` state instead of `audio_streaming`
- **Web UI — Device sort**: within the same activity level (playing / connected / inactive), devices are grouped by MA sync group; ungrouped devices appear last
- **Web UI — Long track/artist names**: slash-separated compilation names (e.g. `"A/B/C"`) truncated to `"A +2"` with full text in tooltip; column ellipsis fixed via `min-width: 0` on flex children

## [2.6.8] - 2026-03-04

### Fixed
- **Pause All — group playback**: `pause_all` now sends one command per MA group instead of one per client, preventing duplicate pause/play signals to grouped players

### Improved
- **Web UI — Mobile**: Hover-only details (BT MAC, server URI, sink name, WS URL) are always visible on touch devices; icon buttons enlarged to ≥36px touch targets; toast notifications span full screen width on narrow viewports

## [2.6.7] - 2026-03-04

### Fixed
- **Pause button**: Replaced broken MPRIS D-Bus approach (daemon runs with `use_mpris=False`, so no interface existed) with stdin IPC — sends `MediaCommand.PAUSE/PLAY` to MA via the aiosendspin websocket client; works for both solo and group playback
- **Track progress bar**: Progress now interpolates client-side every second between server updates (MA sends `Progress` only on state changes, not continuously)

### Improved
- **Web UI — Volume column**: Sink name moved to bottom of column, now revealed on card hover instead of column hover — consistent with other hover-revealed details

## [2.6.6] - 2026-03-04

### Improved
- **Web UI — Track progress bar**: Playback column now shows a thin progress bar with `m:ss / m:ss` time display during playback; hidden when stopped
- **Web UI — MAC on hover**: BT MAC address hidden by default in the Connection column, revealed on card hover
- **Web UI — Server URI on hover**: MA server address hidden by default, revealed on card hover — reduces visual noise
- **Web UI — Re-anchor count coloring**: Sync column re-anchor count turns amber when >10 and red when >100
- **Backend**: `track_progress_ms` / `track_duration_ms` extracted from `metadata.progress` in `BridgeDaemon` and propagated through the subprocess status pipeline

## [2.6.5] - 2026-03-04

### Improved
- **Web UI — Action buttons on hover**: Reconnect / Re-pair / Release buttons are hidden by default and revealed on card hover (always visible on mobile), reducing visual clutter
- **Web UI — MAC and URL on hover**: device MAC address and WebSocket URL in the identity column are hidden by default and revealed on hover
- **Web UI — Sort disconnected to bottom**: device cards sorted by activity — Playing first, then BT connected, then disconnected
- **Web UI — EQ bars inline**: animated EQ bars moved inside the volume row (before the slider), visible only during active audio streaming
- **Web UI — Audio format in Volume column**: stream format moved from Playback column to Volume column, shown in secondary text color
- **Web UI — Adapter tooltip**: BT adapter shown as `hciN` only; full controller MAC visible in tooltip on hover
- **Web UI — Delay color**: `delay: Xms` badge uses secondary text color; amber only when `|delay| > 1000 ms`
- **Web UI — Secondary text colors**: audio format, ws:// URL, and delay badge use `--secondary-text-color` instead of the accent blue
- **Web UI — Pause button hidden on No Sink**: pause/play button hidden when BT is connected but audio sink is not yet configured
- **Web UI — Inactive devices deselected**: group-control checkbox auto-unchecked for disconnected/inactive devices
- **Configuration form order**: Bridge Name and Timezone promoted to top; MA server/port moved into Advanced settings (alongside latency, BT intervals, codec)

## [2.6.3] - 2026-03-04

### Fixed
- **Sync column stuck in Re-anchoring**: backend periodic watcher auto-clears `reanchoring` 5 s after the last re-anchor log line; `last_reanchor_at` timestamp used as co-trigger alongside `reanchor_count` delta — warning fires reliably even when `reanchor_count` resets to 0 on stream restart and the UI misses the intermediate zero value
- **Re-anchor state leaks across device list changes**: per-index maps `lastReanchorCount`, `reanchorShownAt`, and `lastReanchorAt` are now cleared in the same block as `_groupSelected` whenever device list length or order changes, preventing stale state being applied to the wrong device after a config edit

### Improved
- **Web UI — Connection column**: Bluetooth + Server merged into a single column; frees a column for a wider Playback cell
- **Web UI — Track display**: current track moved into the Playback column; persists on pause/stop (cleared only when server sends empty artist + track)
- **Web UI — Card visual states**: inactive devices (not connected and not playing) dimmed to 60 % opacity with a weaker shadow; actively playing device cards show a 3 px green left-border accent; smooth CSS transitions on state changes
- **Web UI — Relative timestamps**: all "Since:" fields now show `HH:MM` (today) / `yesterday HH:MM` / `Nd ago HH:MM` instead of the full locale datetime string
- **Web UI — Toast notifications**: `showToast()` replaces browser `alert()` for save-config and reconnect results; toasts slide in from the bottom-right and auto-dismiss after 3 s
- **Web UI — Button hierarchy**: Re-pair → warning-color outline (less visually dominant); Release → ghost border (turns red on hover); Reconnect retains filled primary style
- **Web UI — Sink name**: hidden by default below the volume slider; revealed on hover/focus of the Volume column — reduces visual noise
- **Web UI — Global health indicator**: header now shows `● N/M playing · ● N disconnected` summary dots updated on every status push
- **Web UI — Advanced settings toggle**: Latency, BT check interval, Auto-disable on N fails, and SBC codec preference collapsed behind a `▶ Advanced settings` toggle; basic form shows Server, Port, Bridge Name, and Timezone only
- **Web UI — Delay badge**: only rendered when the device is actively playing (was shown in grey for disconnected/idle devices — misleading)
- **Web UI — Keyboard shortcuts**: `R` refresh status · `P` pause all · `S` save config; shortcut hint shown in page footer

## [2.6.2] - 2026-03-04

### Fixed
- **Sync delay badge color**: `delay: Xms` badge is now gray for non-playing/offline devices and orange only when actively playing — previously showed misleading orange on disconnected devices
- **Re-anchor warning duration**: `Math.max(abs(delay), 3000)` instead of `abs(delay) || 3000` — for `-600ms` delay the 600ms window was shorter than a typical SSE update interval, so the post-re-anchor "Re-anchoring" banner was invisible in practice; now minimum 3 s

## [2.6.1] - 2026-03-04

### Fixed
- **Per-device pause button**: Used `os.getpid()` (Flask process) instead of daemon subprocess PID for D-Bus lookup — button now correctly matches the sendspin subprocess and sends pause/play (m2)
- **asyncio deprecation**: Replaced 5 uses of `asyncio.get_event_loop()` with `asyncio.get_running_loop()` — eliminates DeprecationWarning in Python 3.12, prevents RuntimeError in Python 3.14 (C2)
- **Daemon stderr silenced**: Changed `stderr=DEVNULL` to `stderr=PIPE` with `_read_subprocess_stderr()` task — crashes and library errors written to stderr are now logged as warnings (M4)
- **assert in production**: Replaced `assert` statements in `bluetooth_manager.py` and `services/bridge_daemon.py` with explicit `RuntimeError` raises — survives Python `-O` optimization flag (M3)

### Security / Stability
- **Thread-safe device status**: Added `threading.Lock` (`_status_lock`) to `SendspinClient` and `_update_status()` helper — eliminates data races between asyncio loop, D-Bus callback thread, and Flask WSGI threads (C1)
- **Adapter cache TOCTOU**: Added `_adapter_cache_lock` with double-checked locking in `state.py` — prevents concurrent WSGI threads from double-loading the adapter name cache (M5)

### Performance
- **Async BT scan**: `POST /api/bt/scan` now returns `{"job_id": "..."}` immediately; poll `GET /api/bt/scan/result/<id>` for result. Scan runs in a background thread — no longer blocks WSGI workers for 11–17 s (M1)
- **Parallel bluetoothctl info**: Device enrichment during scan uses `ThreadPoolExecutor(max_workers=8)` — 50 devices enriched in parallel instead of sequentially (M1)
- **BT poll logs to DEBUG**: Reduced log verbosity from INFO to DEBUG for polling loop entries — eliminates ~720 log lines/hour/device at steady state (M6)

### Code Quality
- **Duplicate volume persistence**: Removed duplicated `open/json.load/dump/os.replace` in `routes/api.py`; now delegates to `config.save_device_volume()` (m7)
- **Config path consolidation**: Removed `_CONFIG_PATH` string variable; all code uses `CONFIG_FILE: Path` from `config.py` (TD2)
- **Reconnect retry deduplication**: Extracted `_handle_reconnect_failure()` method in `BluetoothManager` — eliminates duplicated auto-disable logic between `_monitor_polling` and `_monitor_dbus` (TD1)
- **HA config translation script**: Moved 85-line Python heredoc from `entrypoint.sh` to `scripts/translate_ha_config.py` — now lintable, typed, and `sendspin_port` saved as `int` instead of `str` (TD3)
- **DeviceStatus dataclass**: `SendspinClient.status` is now a typed `@dataclass` instead of a plain dict — prevents unbounded key growth, enables static type checking (TD4)
- **Late import removed**: `routes/views.py` no longer imports from `web_interface`; reads `current_app.config["AUTH_ENABLED"]` instead (m1)
- **Healthcheck fix**: Dockerfile healthcheck now checks web UI reachability only — no longer marks container unhealthy when BT speaker is disconnected (normal state on startup) (minor)
- **XSS prevention**: System info display uses `textContent` instead of `innerHTML` in app.js (m5)

## [2.6.0] - 2026-03-05

### Performance
- **Real-time status via SSE**: Added `GET /api/status/stream` Server-Sent Events endpoint.
  Browser now receives status pushes instantly on change instead of polling every 2 s (~300 req/min → ~0).
  Falls back to 2 s polling automatically if SSE is not supported.
- **Daemon crash recovery time**: Reduced `_status_monitor_loop` sleep from 10 s → 2 s.
  Crash detection and restart now takes ≤4 s (was up to 20 s).
- **Exponential backoff on daemon restart**: Crash-loop delay grows 1→2→4→8→30 s (max).
  Resets to 1 s after a successful run. Prevents CPU spin on persistent errors.
- **Status emission deduplication**: `daemon_process.py` now skips stdout writes when
  status hasn't changed, reducing IPC noise by ~10× during steady-state playback.
- **Volume config write debounce**: `/api/volume` now applies `pactl` change instantly and
  schedules the `config.json` write 1 s after the last call. Prevents disk I/O storm when
  dragging the volume slider.

### Improved
- **Sink name in UI**: Audio sink name (e.g. `bluez_output.FC_...`) now shown under the
  volume slider. Shows ⚠ warning when BT is connected but no sink is detected.
- **Volume slider pending state**: Slider fades to 55% opacity while a volume request is in
  flight, giving clear visual feedback that the action was received.
- **BT reconnecting animation**: Status indicator pulses orange during reconnection attempts
  instead of showing a static red/inactive dot.
- **Status keys whitelist**: `_read_subprocess_output()` now only merges known status keys
  from the daemon subprocess, preventing unbounded dict growth from future subprocess bugs.



### Security
- **Session cookie hardening**: Set `SESSION_COOKIE_SAMESITE=Lax` and `SESSION_COOKIE_HTTPONLY=True`
  as CSRF defence-in-depth (all POST endpoints already reject form-encoded bodies via `get_json()`).
- **Brute-force protection on /login**: In-memory IP-based lockout after 5 failed attempts within
  60 seconds; locked out for 5 minutes. No external dependencies.
- **Adapter MAC validation**: `/api/config` POST now validates MAC addresses in `BLUETOOTH_ADAPTERS`
  entries (previously only `BLUETOOTH_DEVICES` were validated), preventing injection into
  `bluetoothctl select` command.

### Fixed
- **Thread-safety in client list**: `state.py::set_clients()` now holds a lock during
  `clear()+extend()` and `/api/status` snapshots the list before iteration, eliminating
  potential `IndexError` under concurrent Waitress threads.
- **Volume endpoint input validation**: `int()` conversion on `/api/volume` now wrapped in
  `try/except`, returns HTTP 400 on invalid input instead of unhandled 500.
- **Bluetooth scan DoS**: `/api/bt/scan` now caps discovered devices at 50 before running
  individual `bluetoothctl info` subprocesses (prevents multi-minute hangs in dense BT environments).
- **Event loop resource leak**: `services/pulse.py::_run()` now initialises the event loop
  inside the `try` block, preventing fd/memory leak if loop creation raises.
- **Remove `bash -c` in adapter resolution**: `bluetooth_manager.py::_resolve_adapter_select()`
  now calls `["bluetoothctl", "list"]` directly (no shell invocation).
- **BRIDGE_NAME_SUFFIX implemented**: Config field was stored/synced but never applied.
  Now: when `BRIDGE_NAME_SUFFIX=True` and no explicit `BRIDGE_NAME` is set, the hostname
  is appended to player names as `@ <hostname>`.

### Maintenance
- Store `setInterval` references in `app.js` and clear them on `beforeunload`.

## [2.5.6] - 2026-03-04

### Added
- **Group filter for volume/pause controls**: New dropdown in the Group Controls panel
  to filter operations by MA sync group. Selecting a group auto-checks only devices
  in that group; volume, mute, and pause/unpause apply only to the selection.
  Pause with a filtered selection uses per-player `/api/pause` calls for reliability
  in subprocess mode.
- **Timed re-anchor warning in Sync column**: Re-anchoring alert (with error ms) now
  stays visible for `abs(static_delay_ms)` ms after the event, then reverts to
  "✓ In sync — Re-anchors: N". Fallback is 3 s when no delay is configured.

### Fixed
- **Format column missing from device config table**: `preferred_format` input was added
  in v2.5.5 but the `bt-header` grid had 7 columns instead of 8; added "Format" header
  and updated `grid-template-columns` in both `.bt-header` and `.bt-device-row`.

## [2.5.5] - 2026-03-04

### Added
- **`preferred_format` per-device config**: New field to control the audio format
  advertised to Music Assistant. Default `flac:44100:16:2` matches the native SBC A2DP
  Bluetooth sink rate (44100 Hz / 16-bit), eliminating unnecessary PulseAudio resampling
  from 48000 Hz / 24-bit. Set to `flac:48000:24:2` to restore the previous behavior.
  Configurable via the web UI device form and HA addon config schema.

## [2.5.4] - 2026-03-04

### Fixed
- **Sync status empty in device card (re-anchor count, reanchoring flag)**: The subprocess
  status dict was missing `reanchor_count`, `reanchoring`, and `last_sync_error_ms` fields.
  Added tracking via `_JsonLineHandler` — re-anchor log messages from `sendspin/audio.py`
  (`"Sync error … re-anchoring"`) are intercepted and update the status dict in real time.
  `reanchoring` flag is cleared when the stream restarts successfully. Counter resets on
  new stream (`_handle_format_change`).

## [2.5.3] - 2026-03-03

### Fixed
- **Track title and artist not displayed in device cards**: The bridge was only
  registering the `PLAYER` role with the MA server (not `METADATA` or `CONTROLLER`).
  The server only sends metadata (title/artist) to clients with the `METADATA` role.
  Fixed by always including `METADATA` and `CONTROLLER` roles regardless of MPRIS
  availability — MPRIS is a D-Bus feature irrelevant to metadata role assignment.

## [2.5.2] - 2026-03-03

### Fixed
- **Re-anchoring loop caused by move-sink-input**: `_ensure_sink_routing()` was called
  on every `Stream STARTED` event, including re-anchor events triggered by PA stream
  glitches. Moving a sink-input causes a brief PA interruption → sendspin detects sync
  error → re-anchor → `Stream STARTED` → move again → infinite loop of re-anchors at
  playback start.
  Fixed with `_sink_routed` flag: routing correction runs **once per stream** (reset in
  `_handle_format_change` on new codec/format, set after first move). Re-anchor events
  no longer trigger redundant `move-sink-input` calls.

## [2.5.1] - 2026-03-03

### Fixed
- **PulseAudio module-rescue-streams override**: when a BT sink disappears (speaker
  disconnects), PulseAudio's `module-rescue-streams` moves any active stream on that
  sink to the default sink. If another subprocess's stream is on the default sink at
  that moment, all audio can end up on the same speaker. On reconnect, the stream isn't
  automatically moved back to its correct sink.
  Fix: on every `Stream STARTED` event in `BridgeDaemon`, `_ensure_sink_routing()` runs
  `amove_pid_sink_inputs(os.getpid(), sink_name)` — moves all sink-inputs belonging to
  this subprocess's PID back to the correct BT sink. With one subprocess per speaker
  (v2.5.0), there is exactly one sink-input per process — no race conditions, no
  claimed-ID tracking.
- Added `amove_pid_sink_inputs(pid, sink_name)` to `services/pulse.py`: finds
  sink-inputs by `application.process.id` property via pulsectl (pactl fallback).

## [2.5.0] - 2026-03-03

### Changed
- **Subprocess isolation for sink routing**: each `SendspinClient` now spawns a
  dedicated subprocess (`services/daemon_process.py`) with `PULSE_SINK` set to the
  target Bluetooth sink in the subprocess environment.  Because PortAudio creates one
  PA context per Python process, subprocess isolation is the only reliable way to
  guarantee that every audio stream goes to the correct speaker from the first sample —
  no `move-sink-input`, no polling, no delay.
- Removed all reactive routing code that was introduced in v2.2.x–v2.3.x:
  `_routing_lock`, `_claimed_sink_inputs`, `_route_stream_to_sink()`,
  `_routing_task`, `_pre_start_sink_input_ids`, inline PULSE_SINK attempts (~200 lines total removed).
- New `services/daemon_process.py`: subprocess entry point with JSON IPC over
  stdin/stdout.  Parent sends `{"cmd":"set_volume","value":N}` / `{"cmd":"stop"}`;
  subprocess emits `{"type":"status",...}` and `{"type":"log",...}` lines.
- `SendspinClient` updated: `_daemon_proc` (asyncio.subprocess.Process), `_read_subprocess_output()`,
  `_send_subprocess_command()` replace the former in-process daemon task.
- Volume changes from Music Assistant server (inside subprocess) are now detected in
  `_read_subprocess_output` and persisted via `_save_device_volume`.

## [2.4.0] - 2026-03-03

### Changed
- **Proactive sink routing via `PULSE_SINK`**: replaced reactive `pactl move-sink-input`
  with a proactive approach that sets `PULSE_SINK` immediately before `_handle_format_change`
  opens the PortAudio/PA stream. The stream now connects directly to the target BT sink
  from the very first sample — no polling, no claiming, no delay.
- Removed all reactive routing code: `_routing_lock`, `_claimed_sink_inputs`,
  `_route_stream_to_sink()`, `_routing_task`, `_pre_start_sink_input_ids` (~150 lines removed).
- asyncio's single-threaded execution guarantees that no other daemon can interleave
  between the env-var set and the stream open, making this race-condition-free.

## [2.3.6] - 2026-03-03

### Fixed
- **Stale routing tasks on rapid stop/play**: each `Stream STARTED` event created
  a new `_route_stream_to_sink()` task. With rapid stop/play clicks, tasks piled up
  (~20 for 4 devices) and competed for sink-input IDs that had already been replaced
  by PipeWire, causing `sink-input N not found` failures and retries.
  Fixed by tracking the current routing task per daemon and cancelling it on new
  stream start. The `CancelledError` handler releases any already-claimed ID.

## [2.3.5] - 2026-03-03

### Improved
- **Sink routing latency**: split routing into two phases — claim (under lock)
  and route (outside lock, parallel). Previously the asyncio lock was held during
  `pactl move-sink-input`, causing 4 devices to route sequentially (~1 s each = ~4 s
  total). All daemons now route concurrently.
- **Fast path for repeated play**: if the previous sink-input ID is still live
  (same PortAudio stream across stop/play cycles), it is re-claimed immediately
  with zero sleep. Audio reaches the correct speaker almost instantly on repeat play.
- **Adaptive polling for new streams**: replaced fixed `sleep(0.3)` with a
  50 ms poll loop (max 300 ms) that breaks as soon as the sink-input appears.

## [2.3.4] - 2026-03-03

### Fixed
- **Sink routing on repeated group play (root cause)**: routing was only triggered from
  `_handle_format_change`, which fires only when codec/sample-rate changes. On subsequent
  play cycles with the same format (e.g. FLAC 48kHz), it never fired — all streams piled
  up on the default PipeWire sink. Fixed by triggering re-routing from
  `_on_stream_event("start")`, which fires on every stream activation.
- **Stream stealing between daemons**: when all daemons re-routed simultaneously, `max(unclaimed)`
  could pick up another daemon's sink-input. Fixed by preferring to re-claim the daemon's own
  previous sink-input ID if it is still live.

## [2.3.3] - 2026-03-03

### Fixed
- **Sink routing on repeated group play**: `_routed = True` was never reset between
  playback sessions. When a group stopped and restarted, sounddevice recreated the
  PortAudio stream with a new PulseAudio sink-input ID, but routing was skipped because
  `_routed` was already `True` — all streams fell back to the default PA sink (whichever
  BT device was default at the time, typically the last active one).
  Fixed by resetting `_routed = False` on every format change and releasing the previously
  claimed sink-input ID before re-claiming in `_route_stream_to_sink`.

## [2.3.2] - 2026-03-03

### Fixed
- **D-Bus monitor callback signature**: `dbus-fast` requires exactly 3 positional
  parameters for `on_properties_changed` callback, but the handler had 4 (with default).
  This caused `reply_notify must be a function with 3 positional parameters` error
  every 10 seconds for all devices. Fixed via closure factory pattern.

### Added
- GitHub repository link (🛠 GitHub) in web UI header
- Sidebar navigation on documentation homepage (removed splash template)
- Configuration link in docs hero actions (RU/EN)

## [2.3.1] - 2026-03-03

### Security
- **Open redirect fixed**: login redirect target (`?next=`) now validated to be a local
  path — rejects absolute URLs, `//host` and scheme-relative redirects

### Fixed
- **asyncio.shield() misuse**: `stop_sendspin()` used `shield()` inside `wait_for()`,
  preventing cancellation from propagating — timeout always expired; shield removed
- **`_GLib` never imported**: MPRIS identity registration silently failed because
  `GLib` was never assigned from `gi.repository`; now properly imported in `mpris.py`
- **`_routed_sink_input_id` uninitialized**: attribute was dynamically created on first
  routing success; now initialized to `None` in `BridgeDaemon.__init__`
- **Missing HTTP status codes**: error responses in `/api/status` (503) and
  `/api/logs` (500) now return proper status codes instead of implicit 200
- **Stale comment**: removed outdated "monkey-patch" comment in `bridge_daemon.py`
- **ha-addon version**: reverted `config.yaml` version to let CI auto-sync on tag push

### Removed
- Dead code: `_detect_server_url_from_proc()`, `self.process`, `read_mpris_metadata_for()`
- Redundant `or None` in `state.py` (`.get()` already returns `None`)

### Changed
- 10 regex `re.compile()` calls moved from per-request to module-level constants
  in `routes/api.py` for better performance
- Added Flask `@errorhandler(404)` and `@errorhandler(500)` with JSON responses
  for `/api/` routes and redirect-to-home for page routes
- Added documentation link (📖 Docs) to web UI header
- Added `_GLib is not None` guard before starting GLib main loop thread

## [2.3.0] - 2026-03-03

### Security
- **Auth bypass fixed**: `X-Ingress-Path` header now trusted only from localhost IPs
  (`127.0.0.1`, `::1`, `172.30.32.2`) — prevents LAN clients from spoofing the header
  to bypass authentication on port 8080
- **Wildcard CORS removed**: `CORS(app)` with `Access-Control-Allow-Origin: *` removed
  entirely — UI and API are same-origin, cross-origin access is no longer permitted
- **Timing-safe password comparison**: `check_password()` now uses `hmac.compare_digest()`
  instead of `==` to prevent timing side-channel attacks
- **Config POST validation**: MAC addresses validated with regex, port numbers checked for
  valid range (1024–65535), top-level keys whitelisted — prevents arbitrary JSON injection

### Fixed
- **PID 1 signal handling**: HA addon now sets `init: true` so container signals (SIGTERM)
  are properly forwarded to the Python process instead of falling through to SIGKILL after 10s
- **Sink-input routing retry**: `_route_stream_to_sink()` now retries up to 3 times with
  0.5s/1.0s/1.5s backoff on `amove_sink_input` failure
- **Stale claimed IDs**: `_claimed_sink_inputs` is pruned against live sink-inputs before
  each routing attempt — prevents stale entries from blocking re-routing after daemon crash
- **dbus.mainloop.glib NameError**: MPRIS Identity service registration now correctly imports
  `dbus.mainloop.glib` instead of referencing undefined `dbus` variable
- **BT scan process leak**: `bluetoothctl` Popen in `/api/bt/scan` now wrapped in
  try/except with `proc.kill()` on timeout — prevents orphaned processes
- **Config write .tmp cleanup**: if `json.dump()` fails mid-write, the temporary file is
  removed instead of being left on disk
- **Shell variable quoting**: `$BLUETOOTH_MAC` in `entrypoint.sh` properly quoted to prevent
  word splitting
- **D-Bus warning improved**: entrypoint now logs "MPRIS will not be available" when
  `dbus-daemon` fails to start

### Changed
- **Dead code removed**: unused `update_status()`/`get_status()` methods with `threading.Lock`
  removed from `SendspinClient` — all status mutations use direct dict access (safe under GIL)
- **Silent exceptions logged**: bare `except: pass` blocks in MPRIS D-Bus calls, adapter cache
  loading, and config merge now log at `DEBUG` level for diagnostics
- **Healthcheck port**: Dockerfile `HEALTHCHECK` now uses `WEB_PORT` env var instead of
  hardcoded 8080

## [2.2.3] - 2026-03-03

### Fixed
- **Sink-input dedup**: added `_claimed_sink_inputs` class-level set to `BridgeDaemon` so
  each daemon claims a unique sink-input ID. Previously both daemons could route the same
  sink-input (worked by luck, not design). An `asyncio.Lock` serializes routing to prevent
  two daemons from claiming the same ID simultaneously.

## [2.2.2] - 2026-03-03

### Changed
- **Audio routing overhaul**: replaced null-sink + loopback approach with `pactl move-sink-input`.
  After `sounddevice.RawOutputStream` creates a PA sink-input (triggered by `_handle_format_change`),
  the daemon diffs current vs pre-start sink-input IDs and moves the new one to the correct BT sink.
  This works on PipeWire's PA-compat layer where `pactl load-module` always fails.

### Removed
- Removed `load_null_sink()`, `load_loopback()`, `unload_module()` and their async wrappers
  from `services/pulse.py` (~80 lines) — all incompatible with PipeWire on HAOS

## [2.2.0] - 2026-03-03

### Added
- **Multi-speaker null-sink routing** (attempt): each daemon creates a `module-null-sink` +
  `module-loopback` pair to route audio through a per-device bridge sink to the BT sink.
  This approach failed on HAOS because PipeWire's PA-compat layer does not support
  `pactl load-module`. Superseded by v2.2.2's `move-sink-input` approach.

## [2.1.8] - 2026-03-03

### Fixed
- **Group audio routing (v2)**: replaced fixed 6 s PULSE_SINK hold with event-driven
  `_claim_sink_input()` — polls for new PA sink-input to appear, then explicitly moves
  it to the correct BT sink via `pactl move-sink-input`. Lock is released as soon as
  the stream appears (~4 s average) instead of after a fixed sleep.
  Scales to any number of devices; routing is guaranteed correct regardless of PULSE_SINK
  timing. Added `alist_sink_input_ids()` and `amove_sink_input()` to `services/pulse.py`
  with pulsectl_asyncio native API and `pactl` subprocess fallback.

## [2.1.7] - 2026-03-03

### Fixed
- **Group audio routing**: increased PULSE_SINK hold from 3 s to 6 s — Music Assistant connects
  ~4 s after daemon start, so the PA stream now opens while the correct BT sink is still set

### Changed
- **Diagnostics**: `/api/diagnostics` now includes `sink_inputs` (PA stream properties incl.
  `application.name`) and `portaudio_devices` list for audio routing debugging

## [2.1.5] - 2026-03-03

### Fixed
- **Enabled toggle sync**: bridge UI `enabled` toggle and HA addon config page now stay in sync
  - `persist_device_enabled()` now writes to both `config.json` and `/data/options.json`, so toggling
    in the bridge UI is immediately reflected on the HA config page
  - On startup, each device's actual `enabled` state is synced to `options.json` (fixes devices showing
    as disabled in HA config page when they are enabled in the bridge)
  - `entrypoint.sh` no longer overrides `enabled` from old `config.json` on restart — `options.json`
    is now the authoritative source; devices without explicit `enabled` in `options.json` default to `true`

## [2.1.4] - 2026-03-03

### Added
- **DeviceInfo in MA**: players now register with `product_name = "Sendspin BT Bridge v2.1.4"` and
  `manufacturer = <hostname>` — visible in MA player details; updates automatically on reconnect
- **Server column**: always shows server address (`host:port` or `auto:9000`) regardless of connection state;
  populates real host from WebSocket URL after connect
- **Group badge**: shows last UUID segment of `group_id` (e.g. `🔗 855be80925d3`) when `group_name` is null,
  allowing different groups to be distinguished
- Group badge moved above MAC address in device card

## [2.1.3] - 2026-03-03

### Fixed
- **Group audio routing**: each daemon now routes to its own BT speaker via `PULSE_SINK` env var.
  sounddevice/PortAudio in the container only exposes a single `default` device regardless of
  BT sink names. The real routing mechanism is PortAudio's PulseAudio backend reading
  `PULSE_SINK` at `pa_stream_connect_playback()` time (~1–2 s after daemon start).
  A class-level `asyncio.Lock` serialises daemon startup so only one daemon at a time
  holds its `PULSE_SINK` value, preventing race conditions between concurrent instances.

## [2.1.2] - 2026-03-03

### Fixed
- `Cannot run the event loop while another loop is running` crash on daemon restart after BT connect:
  `resolve_audio_device_for_sink` is now `async` and uses `await aget_sink_description()` directly
  instead of calling the sync wrapper `get_sink_description()` (which creates a new event loop —
  illegal inside an already-running asyncio loop)
- `coroutine 'aget_sink_description' was never awaited` warning eliminated

## [2.1.1] - 2026-03-03

### Fixed
- Corrected `pulsectl-asyncio` version constraint from `>=0.8.0,<1.0.0` to `>=1.0.0,<2.0.0` (versions 0.8.x do not exist; latest stable is 1.2.2)

## [2.1.0] - 2026-03-03

### Added
- `pulsectl-asyncio>=1.0.0,<2.0.0` to `requirements.txt`.
- New module `services/pulse.py` — sync + async wrappers for all PulseAudio operations
  with graceful fallback to `pactl` subprocess if `pulsectl_asyncio`/`libpulse0` unavailable.

### Changed
- **PulseAudio: migrate from subprocess `pactl` to `pulsectl_asyncio` library.**
  All PA operations (sink discovery, volume, mute, diagnostics) now use the native
  `pulsectl_asyncio` API instead of spawning `pactl` subprocesses.
  Benefits: no fork+exec overhead, typed objects, direct `sink.description` access
  (fixes audio device resolution for group playback).

## [2.0.6] - 2026-03-03

### Fixed
- **Group audio still routes to single device** — `resolve_audio_device_for_sink` was
  matching PA sink names (e.g. `bluez_sink.FC_58_FA_EB_08_6C.a2dp_sink`) against
  sounddevice device names, but PortAudio/PulseAudio exposes sinks by their *description*
  (human-readable name like "ENEBY20"), not by their PA identifier.
  Added `_get_sink_description()` which queries `pactl list sinks` for the friendly name,
  then matches it against sounddevice devices. Falls back to MAC segment and prefix
  heuristics as before.

## [2.0.5] - 2026-03-03

### Fixed
- **Group badge never shown** — MA's `group/update` message sends `group_id` but
  leaves `group_name` null (`omit_none = True`). UI now shows "🔗 In group" when
  `group_id` is set but `group_name` is absent.

## [2.0.4] - 2026-03-03

### Fixed
- **Group playback: audio routes to only one device** — daemon was started before
  Bluetooth connected, so it bound to the default audio device (no BT sink known yet).
  After initial BT connect, daemon now restarts with the correct per-device BT sink,
  ensuring each player in a group outputs to its own Bluetooth speaker.
- **`update_status` name collision** — async status-monitor loop had the same name as
  the sync thread-safe helper, silently shadowing it. Renamed to `_status_monitor_loop`.

## [2.0.3] - 2026-03-03

### Fixed
- **Track metadata never populated** — `_on_metadata_update` callback receives
  `ServerStatePayload` (with nested `metadata: SessionUpdateMetadata`), not
  `SessionUpdateMetadata` directly. Fixed to access `payload.metadata.title`/`.artist`
  instead of `payload.title`/`.artist`. Track and artist now display correctly during playback.

## [2.0.2] - 2026-03-02

### Fixed
- `_on_metadata_update` raised `AttributeError` when metadata listener received
  a `ServerStatePayload` (no `title` attribute); guard with `hasattr` check.
- `_monitor_dbus` looped forever on D-Bus policy errors (`add match request failed`)
  in restricted container environments; now raises `RuntimeError` after 3 consecutive
  failures so `monitor_and_reconnect` falls back to bluetoothctl polling.

## [2.0.1] - 2026-03-02

### Fixed
- Restore missing `class BluetoothManager:` declaration lost during D-Bus refactor edit
  (`ImportError: cannot import name 'BluetoothManager'` on container startup).

## [2.0.0] - 2026-03-02

### Changed
- **D-Bus Bluetooth monitor** — replaced `bluetoothctl` polling in `monitor_and_reconnect()`
  with a `dbus-fast` (asyncio-native) `PropertiesChanged` signal subscription. Disconnects
  are detected **instantly** instead of waiting for the next check interval (default 10 s).
  Falls back to `bluetoothctl` polling if `dbus-fast` is unavailable.
- **`is_device_connected()`** — now queries BlueZ `Device1.Connected` property via
  `dbus-python` synchronously (~10× faster than spawning a `bluetoothctl` subprocess).
  Retains bluetoothctl fallback for environments without D-Bus access.
- **`is_device_paired()`** — same D-Bus-first approach as `is_device_connected()`.
- **`disconnect_device()`** — calls `org.bluez.Device1.Disconnect` via D-Bus directly;
  falls back to `bluetoothctl disconnect`.
- **In-process sendspin daemon** — replaced `subprocess + stdout-parsing` architecture
  with direct in-process `BridgeDaemon(SendspinDaemon)` subclass. Status updates
  (play/stop, audio format, volume, group, metadata) are now delivered via typed
  callbacks instead of fragile log-line parsing. Removed ~230 lines of parsing code.
- **Track metadata** now delivered by `add_metadata_listener` callback instead of
  periodic MPRIS polling; eliminates the 10-second metadata lag.
- **BT reconnect** now calls `client.stop_sendspin()` / `client.start_sendspin()` instead
  of `process.terminate()` / `start_sendspin_process()`.

### Added
- `dbus-fast>=2.22.0,<3.0.0` to `requirements.txt`.
- Explicit `import asyncio` to `bluetooth_manager.py`.
- `_dbus_device_path` cached in `BluetoothManager.__init__`.
- Module-level `_dbus_get_device_property()` and `_dbus_call_device_method()` helpers.
- **MA player grouping** — `group_name` and `group_id` tracked in player status and shown
  as a badge in the device card when the player is part of a Music Assistant group.

## [1.6.5] - 2026-03-02

### Fixed
- **Bluetooth "Since:" not shown in device card** — initial `connect_device()` on
  startup bypassed the change-detection logic and set `bluetooth_connected` directly,
  so `bluetooth_connected_at` was never populated; fixed to go through the same
  conditional assignment used by the monitor loop

## [1.6.4] - 2026-03-02

### Fixed
- **BT check interval and auto-disable settings not persisted after restart** —
  `BT_CHECK_INTERVAL` and `BT_MAX_RECONNECT_FAILS` are now included in the HA
  addon schema, read from Supervisor options in `entrypoint.sh`, and synced back
  to Supervisor options on config save; values survived addon restarts

## [1.6.3] - 2026-03-02

### Fixed
- **HA Configuration page: device enabled state not synchronized** — toggling
  Release/Reclaim on the dashboard now immediately syncs the `enabled` flag to
  HA Supervisor options, so the Configuration page reflects the correct state
- **Configuration page: device enabled state lost on save** — `enabled: false`
  is now preserved in the device row dataset when loading config, preventing it
  from being reset when live status hasn't polled yet

## [1.6.2] - 2026-03-02

### Fixed
- **Configuration page: device enabled state not preserved** — `enabled: false` for
  a device is now stored in the row's dataset when loading config, so saving the
  configuration no longer resets disabled devices to enabled when live status has
  not yet polled

## [1.6.1] - 2026-03-02

### Fixed
- **Performance: config reads on every request** — `AUTH_ENABLED` is now cached at
  startup instead of re-reading `config.json` on every HTTP request (including the
  2-second status poll)

### Changed
- **Mobile UI optimization** — responsive layout at ≤640px: device cards switch to
  2-column grid, BT device table and adapters panel scroll horizontally, header stacks
  vertically, touch targets enlarged; pause/mute buttons now respect dark mode theme

## [1.6.0] - 2026-03-02

### Added
- **Web UI authentication** — optional password protection for standalone deployments
  (`AUTH_ENABLED` setting, default off); configure via the Configuration panel
- **Set password** — new "Set / change password" form in the Configuration panel;
  stores a PBKDF2-SHA256 hash in `config.json`, never plaintext
- **HA Ingress bypass** — when accessed via Home Assistant Ingress (`X-Ingress-Path`
  header), local auth is automatically skipped (HA already authenticated the user)
- **HA Supervisor auth** — when running as HA addon with `AUTH_ENABLED=true`, login
  validates against the Home Assistant user database via the Supervisor auth API
- **Sign out button** — shown in the page header when authentication is enabled
- **`SECRET_KEY` persistence** — Flask session key generated once and persisted to
  `config.json`, so sessions survive container restarts

### Fixed
- **`BT_CHECK_INTERVAL` / `BT_MAX_RECONNECT_FAILS` not loaded** — both settings were
  missing from `allowed_keys` in `load_config()` and were never read from `config.json`;
  fixed so saved values are correctly restored on startup
- **Password hash / secret key not preserved on config save** — `AUTH_PASSWORD_HASH`
  and `SECRET_KEY` are now preserved across `/api/config` POST saves (like `LAST_VOLUMES`)
- **Sensitive fields in config GET** — `AUTH_PASSWORD_HASH` and `SECRET_KEY` are now
  filtered out of the `/api/config` GET response

## [1.5.1] - 2026-03-02

### Added
- **BT_CHECK_INTERVAL** — configurable Bluetooth connection check interval in seconds
  (default 10); exposed in Configuration UI
- **BT_MAX_RECONNECT_FAILS** — auto-set device `Enabled=False` after N consecutive failed
  reconnects (default 0 = never); exposed in Configuration UI

### Fixed
- **Configuration section** — now collapsed by default on page load
- **Removed Sendspin provider tip** — dismissed the "change audio quality in MA" disclaimer
  under the PREFER_SBC_CODEC checkbox

## [1.5.0] - 2026-03-02

### Changed
- **Major code-quality sprint** — six targeted fixes + full modular refactor:

#### Quick fixes
- **VERSION consolidation** — single source of truth in `config.py`; removed duplicate
  declarations from `sendspin_client.py` and `web_interface.py`
- **DEFAULT_CONFIG consolidation** — moved to `config.py`; web UI now imports it
- **Removed `netifaces`** — deprecated dependency dropped; `get_ip_address()` uses
  `socket.connect()` exclusively (more reliable, works on all platforms)
- **Halved `bluetoothctl` subprocess spawning** — `update_status()` now reads the cached
  `bt_manager.connected` flag instead of calling `is_device_connected()` on every poll
- **Improved Docker HEALTHCHECK** — parses `/api/status` JSON; reports unhealthy if no
  device has `connected: true`; `start-period` extended to 60 s
- **Multi-stage Dockerfile** — builder stage compiles native extensions (dbus-python);
  runtime image contains only runtime libraries, reducing final image size
- **Adapter name cache** — `/api/status` no longer opens `config.json` on every 2-second
  poll; cache is invalidated on every `/api/config` POST save

#### Modular architecture (Phase 3)
- **`state.py`** (new) — shared `clients` list with in-place mutation + adapter name cache
- **`services/bluetooth.py`** (new) — `bt_remove_device`, `persist_device_enabled`,
  `is_audio_device`, `_AUDIO_UUIDS`
- **`routes/api.py`** (new) — all `/api/*` route handlers as Flask Blueprint (~590 lines)
- **`routes/views.py`** (new) — `index()` route as Flask Blueprint
- **`web_interface.py`** slimmed from ~1 045 lines to **57 lines** — app init, WSGI
  middleware, blueprint registration, `main()`



### Fixed
- **Home Assistant ingress CSS/JS** — `before_request` SCRIPT_NAME approach replaced with
  `_IngressMiddleware` WSGI wrapper that modifies environ before Flask creates the URL adapter;
  now `url_for()` correctly prefixes static file paths with the ingress base path
- **Missing ▶ on Diagnostics collapsible** — CSS `::before` rule was missing closing `}`,
  preventing the triangle indicator from rendering
- **No rotate animation on config/diag open** — added `transform: rotate(90deg)` to
  `.config-section[open]` and `.diag-section[open]` `summary::before` rules
- **CSS `::before` transition** — added `display: inline-block; transition: transform 0.2s`
  to all three collapsible section `::before` rules

## [1.4.1] - 2026-03-02

### Fixed
- **Home Assistant ingress** — static files (CSS/JS) failed to load when accessed
  via HA addon panel; added `X-Ingress-Path` header handling to set Flask `SCRIPT_NAME`
  so `url_for()` generates correctly-prefixed URLs
- **Broken emoji on Release/Reclaim buttons** — Python unicode escapes (`\U0001F513`)
  replaced with literal `🔓`/`🔒` characters in `app.js`
- **Broken triangle in collapsible sections** — CSS `content: '\\25B6'` (double backslash,
  rendered as literal text) corrected to `'\25B6'`



### Changed
- **Major modular refactoring** — monolithic files split into focused modules:
  - `config.py` — configuration path, shared `_config_lock`, `load_config()`,
    `_player_id_from_mac()`, `_save_device_volume()`
  - `mpris.py` — `MprisIdentityService`, `pause_all_via_mpris()`,
    `read_mpris_metadata_for()`, optional D-Bus import guard
  - `bluetooth_manager.py` — `BluetoothManager` class and `_force_sbc_codec()`
    (492 lines, with `TYPE_CHECKING` guard to avoid circular imports)
  - `sendspin_client.py` reduced from 1373 to 753 lines (core client + main only)
- **HTML/CSS/JS extracted from Python** — `web_interface.py` reduced from 2891 to
  1107 lines; markup moved to `templates/index.html`, styles to `static/style.css`,
  scripts to `static/app.js`; Flask now serves static files natively
- **Unified config lock** — `web_interface.py` now imports `_config_lock` from
  `config.py` instead of maintaining its own separate lock, eliminating cross-process
  config race conditions



### Fixed
- **Shell injection in `pair_device()`** — replaced `bash -c` f-string construction with
  a direct `bluetoothctl` `Popen` + stdin pipe; added MAC address regex validation before
  use; eliminates command injection via the `/api/bt/pair` web endpoint
- **Silent task crash** — `add_done_callback` lambdas in `monitor_and_reconnect` and
  `monitor_output` were ternary expressions evaluated at registration time (always `None`),
  so crashes were silently swallowed; replaced with proper named callback functions
- **NameError in `main()`** — `config_file` (local to `load_config()`) was referenced in
  `main()`, silently caught by `except Exception: pass`; replaced with `_CONFIG_PATH`;
  per-device volume pre-fill now works correctly on startup
- **Dropped config keys on reload** — `LAST_VOLUMES`, `BLUETOOTH_ADAPTERS`, and
  `BRIDGE_NAME_SUFFIX` were missing from `load_config()` `allowed_keys` and stripped on
  every config reload; all three keys are now preserved
- **Premature `server_connected=True`** — flag was set immediately after `Popen()` before
  the sendspin process connected to Music Assistant; removed; state is now set by log
  parsing and the `update_status()` polling loop as before
- **100% volume blast on BT connect** — `configure_bluetooth_audio()` no longer forces
  the sink to 100% before restoring the saved volume, preventing an audible blast
- **Blocking `process.wait()` in async context** — both termination paths in
  `start_sendspin_process()` and the shutdown cleanup now wrap `process.wait()` in
  `run_in_executor()` to avoid stalling the asyncio event loop
- **`_pause_all_via_mpris` blocking event loop** — converted from `async def` to a
  regular function; called via `run_in_executor()` during graceful shutdown

### Security
- **`pair_device()` shell injection** — see Fixed above
- **Docker: removed `privileged: true`** — `cap_add` (NET_ADMIN, NET_RAW, SYS_ADMIN) is
  sufficient; `privileged: true` granted unrestricted host access unnecessarily
- **Docker: removed hardcoded developer MAC** — `BLUETOOTH_MAC` placeholder now uses
  `${BLUETOOTH_MAC:-}` env var substitution

### Changed
- **Config file writes are now atomic** — all `config.json` read-modify-write operations
  in both `sendspin_client.py` and `web_interface.py` are serialised with a
  `threading.Lock` and written via a temporary file + `os.replace()` to prevent data
  corruption from concurrent Flask/asyncio writes
- **Thread-safe status dict** — `SendspinClient` now exposes `update_status(**kwargs)`
  and `get_status()` methods backed by a `threading.Lock`
- **Docker: configurable audio UID** — hardcoded `/run/user/1000/pulse` paths replaced
  with `${AUDIO_UID:-1000}` to support systems where the primary user is not UID 1000
- **Replaced all `bash -c` subprocess wrappers** in `web_interface.py` BT API endpoints
  with direct `bluetoothctl` invocations using stdin pipe (no shell, no injection risk)
- **`dbus-python` version pinned** to `>=1.3.2,<2.0.0` in `requirements.txt`

## [1.3.32] - 2026-03-02

### Fixed
- **Server column shows `host:port`** — URI in device card Server column now taken from
  config settings (`server_host:server_port`) instead of the full `ws://…/sendspin`
  string detected from `/proc/net/tcp`; for `auto`-discovery mode the host is extracted
  from the resolved URL

## [1.3.31] - 2026-03-02

### Fixed
- **`--audio-device` crash on PipeWire** — `start_sendspin_process()` now uses the sink
  name confirmed by `configure_bluetooth_audio()` instead of always hardcoding
  `bluez_sink.{MAC}.a2dp_sink`; on PipeWire systems the actual sink is `bluez_output.*`
  so the hardcoded name caused an immediate "Specified audio device not found" crash and
  immediate process restart loop; when no sink has been confirmed yet `--audio-device` is
  omitted entirely and `PULSE_SINK` alone is used (pre-v1.3.29 fallback behaviour)

## [1.3.30] - 2026-03-02

### Fixed
- **Stale playback state** — `update_status()` now polls MPRIS `PlaybackStatus`
  unconditionally (not only when `playing=True`); `PlaybackStatus` overrides log-based
  state detection when D-Bus responds, so pausing in MA is reflected in the bridge UI
  within ≤10 s without relying on fragile log parsing
- **Stale track metadata** — track/artist are kept on pause instead of cleared; last
  known values remain visible while paused; `_read_mpris_metadata_for()` extended to
  return `(artist, track, playback_status)` instead of `(artist, track)`

## [1.3.29] - 2026-03-02

### Fixed
- **sendspin 5.x compatibility** — `requirements.txt` now pins `sendspin>=5.1.3,<6`;
  `--audio-device bluez_sink.{MAC}.a2dp_sink` passed explicitly alongside `PULSE_SINK`
  for reliable sink routing under sendspin 5.x; `--hardware-volume false` prevents
  sendspin's native volume control from conflicting with bridge volume sync
- **Per-instance config isolation** — deprecated `--settings-dir` replaced with
  per-instance `HOME=/tmp/sendspin-{id}` to isolate `~/.config/sendspin/` across
  daemon instances

## [1.3.28] - 2026-03-02

### Fixed
- **PULSE_LATENCY_MSEC and PREFER_SBC_CODEC reset on restart** — `entrypoint.sh` was
  regenerating `/data/config.json` from `options.json` without mapping
  `pulse_latency_msec` and `prefer_sbc_codec`, causing both settings to always revert
  to defaults (200 ms / false) on every container restart

## [1.3.27] - 2026-03-02

### Added
- **Prefer SBC codec** — new `PREFER_SBC_CODEC` config option; when enabled, forces the
  A2DP codec to SBC immediately after each Bluetooth connect via
  `pactl send-message … bluez5/set_codec a2dp_sink SBC` (requires PulseAudio 15+);
  SBC is the simplest mandatory A2DP codec and reduces PA encoder CPU load; exposed in
  the web UI config form and HA addon native Config tab
- **LXC CPU-optimal PulseAudio config** — `lxc/pulse-daemon.conf` installed to
  `/etc/pulse/daemon.conf` by `install.sh`; sets `resample-method=trivial`,
  `default-sample-rate=48000`, `default-sample-format=s16le`

## [1.3.26] - 2026-03-02

### Added
- **PULSE_LATENCY_MSEC setting** — configurable PulseAudio buffer latency (default
  200 ms); increase to 400–600 ms to reduce audio dropouts on slow or overloaded
  hardware; exposed in the web UI config form and HA addon native Config tab
- **Sendspin process nice priority** — sendspin daemons launched with `nice -5` so audio
  threads are scheduled ahead of lower-priority background tasks under load

### Fixed
- **MPRIS track per player** — `_read_mpris_metadata_for()` now queries
  `org.mpris.MediaPlayer2.Sendspin.instance{PID}` directly instead of returning
  metadata from the first MPRIS service found; each player now shows its own current
  track

## [1.3.25] - 2026-03-02

### Fixed
- **BT scan covers all adapters** — scan now sends `select + scan on` for every adapter
  so devices visible only on a secondary adapter (e.g. hci0 while hci1 is busy) are found
- **Adapter auto-selected on Add** — after scan, per-adapter device lists are queried
  within the same bluetoothctl session (before cache is evicted) so the correct adapter
  is pre-filled when clicking Add in scan results
- **Device name from `bluetoothctl info`** — Classic BT devices in pairing mode often
  resolve their name after scan ends; name is now extracted from the post-scan
  `bluetoothctl info` call and used in scan results
- **Audio filter relaxed for pairing-mode devices** — devices with Name but no UUID
  (not yet paired, no profile cache) are now included; only excluded when UUID list
  is present but contains no audio profiles
- **Already Paired filter** — simplified to name-only filter (hides MAC-only entries
  by default); removed HA device registry and audio-class checks

## [1.3.24] - 2026-03-01

### Changed
- **Bridge name field** — removed misleading `auto` hint; placeholder is now `e.g. Living Room`
  (`auto` resolves to the addon slug hostname which is not useful)

### Removed
- **BRIDGE_NAME_SUFFIX** — dead field removed from config form, JS, and backend; the `@ Name`
  suffix has been implicit since v1.3.21 whenever Bridge name is non-empty

### Fixed
- **Server URI display** — rewritten to use `/proc/{pid}/fd` socket inodes + `/proc/net/tcp`
  since `ss` is not available in the container; detects MA's IP from the inbound connection to
  sendspin's listen port
- **Sub-text style** — unified adapter MAC, server URI, and audio format lines via `.ts-sub`
  class (`11px, var(--primary-color)`); removed all hardcoded inline colors

## [1.3.23] - 2026-03-01

### Added
- **BT adapter shown as hciN MAC** — adapter column now displays `hci0 C0:FB:F9:62:D6:9D` format
  instead of user-defined name; hci index resolved by matching effective adapter MAC against
  `bluetoothctl list` output
- **Playback color indicator** — green dot (Playing), yellow dot (Stopped), red dot (No Sink);
  mirrors the BT/Server indicator pattern
- **Playback "Since:" moved above audio format** — more logical reading order
- **Per-device Pause/Unpause button** — ⏸⏸ button in each device's Playback row toggles
  pause/play for that specific player via MPRIS D-Bus; synced with status poll every 2 seconds
- **Pause All ↔ Unpause All toggle** — Pause All button is now stateful; turns blue and shows
  "▶ Unpause All" after pausing; click again to resume all players

### Fixed
- **Unmute All reliability** — `onGroupMute()` now uses the button's own `.muted` class to
  determine current state instead of potentially stale `lastDevices` data, eliminating the race
  condition where clicking quickly would mute again instead of unmuting

## [1.3.22] - 2026-03-01

### Added
- **Pause All button** — new button in the control bar pauses all active Sendspin players via
  MPRIS D-Bus (companion to "Mute All")
- **Actual Bluetooth adapter shown** — device cards now display the real controller MAC even
  when the device uses the default adapter (auto-detected via `bluetoothctl show`)
- **Real server URL** — Server column shows the actual resolved `ws://ip:port/sendspin` instead
  of blank when server is set to `auto`; captured from sendspin output or via `ss` socket lookup
- **Playback "Since:" timestamp** — a "Since: date/time" line appears below Stopped/Playing
  state showing when the current state began

### Changed
- **Audio format display** — removed "Transport: " label prefix; format shows stream details
  only (e.g. `48000Hz/24-bit/2ch` instead of `Transport: flac 48000Hz/24-bit/2ch`)

## [1.3.21] - 2026-03-01

### Fixed
- **Bridge name now works** — setting `bridge_name` appends `@ {name}` to every player name
  visible in MA without needing `bridge_name_suffix`; removed non-functional
  `SENDSPIN_BRIDGE_*` env vars that the sendspin binary silently ignored
- **Volume persists across addon updates** — config now stored in `/data` (HA Supervisor
  persistent volume) instead of ephemeral container filesystem; `LAST_VOLUMES` and device
  `enabled` flags survive container image recreations (addon updates)

## [1.3.20] - 2026-03-01

### Added
- **Graceful pause on shutdown** — on SIGTERM/SIGINT, the bridge now sends an MPRIS `Pause`
  command to every active sendspin player before terminating, so Music Assistant pauses
  the queue cleanly instead of losing the player unexpectedly; waits 500 ms after pausing
  to allow the command to propagate before disconnecting

## [1.3.19] - 2026-03-01

### Added
- **Bridge name identification** — new `BRIDGE_NAME` global config field identifies this bridge
  instance; always updates the MA device info Model field to `BT Bridge @ {name}` when set;
  set to `auto` to use the system hostname automatically
- **Optional player name suffix** — `BRIDGE_NAME_SUFFIX` bool (default off) appends `@ {name}`
  to every player's display name in the MA player list
- **MPRIS Identity service** — when `dbus`/`gi` are available, registers
  `org.mpris.MediaPlayer2.SendspinBridge.*` on the session bus with Identity = effective name

## [1.3.18] - 2026-03-01

### Changed
- **Device card converted to CSS Grid** — identity + 5 status columns share a single grid, so the action row (buttons + track) uses subgrid for pixel-perfect column alignment
- **Delay badge moved to Sync column** — shown in amber below sync detail instead of in the identity section
- **Bluetooth column shows adapter name/MAC** — reads adapter `name` from config and displays `name / MAC` below the "Since:" timestamp
- **Server column shows WebSocket URI** — `ws://host:port/sendspin` in purple below "Since:" timestamp; status text simplified to "Connected"
- **Track/artist moved to action row** — same line as Reconnect/Re-pair/Release buttons, aligned under Playback column via CSS subgrid; single line, full text, 13 px italic

## [1.3.17] - 2026-03-01

### Fixed
- **MPRIS service identity** — D-Bus service name is now always `'Sendspin'` (not the dynamic player name) so MPRIS clients find the correct interface after player restarts

## [1.3.16] - 2026-03-01

### Added
- **MPRIS track/artist metadata via D-Bus** — `sendspin_client.py` exposes `org.mpris.MediaPlayer2.Player` on the session bus; current track title and artist are reflected in MPRIS `Metadata` so media-key applets and home automation can read them

## [1.3.15] - 2026-03-01

### Added
- **Full bidirectional sync** — `listen_host`, `listen_port`, `enabled` fields added to `bluetooth_devices` schema and preserved across Supervisor options sync; adapter `name` preserved similarly
- **Ingress form shows SENDSPIN_PORT** — port input added to the config form and populated from saved config
- **Device card shows artist — track during playback** — `dtrack` element now rendered; delay badge shows when `static_delay_ms ≠ 0`; server status includes connected host:port

## [1.3.14] - 2026-03-01

### Fixed
- **HA addon: release/reclaim state lost on restart** — `entrypoint.sh` now preserves `enabled` flags from the previous `config.json` when regenerating it from `options.json`; device that was released stays released after restart
- **Volume slider shows 100% after restart** — `sendspin_client.py` now pre-fills `status['volume']` from `LAST_VOLUMES` at startup so the UI displays the saved volume immediately, before Bluetooth reconnects

## [1.3.13] - 2026-03-01

### Added
- **HA addon: auto-detect Bluetooth adapters on startup** — `entrypoint.sh` now runs `bluetoothctl list` at startup and populates `BLUETOOTH_ADAPTERS` in `config.json` with discovered adapters (`hci0`, `hci1`, …), merged with any manual entries from `options.bluetooth_adapters`
- **Ingress UI: save auto-detected adapters to native Config tab** — on Save & Restart, all adapters (auto-detected + manual) are included in the Supervisor options POST, so the native HA Config tab «Bluetooth adapters» field is populated automatically after the first save

## [1.3.12] - 2026-03-01

### Fixed
- **HA addon: timezone auto-detect used forbidden Supervisor API** — `/host/info` returns 403 from inside the addon container; HA Supervisor already injects the correct `TZ` env var, so the fallback now uses `os.environ['TZ']` instead of an API call (simpler and always works)

## [1.3.11] - 2026-03-01

### Fixed
- **HA addon: TZ and BLUETOOTH_ADAPTERS not applied** — the `image:` field in `config.yaml` causes HA Supervisor to pull the GHCR image directly, so `ha-addon/run.sh` is never executed; the actual entry point is `entrypoint.sh` which had the old (incomplete) config generation; updated `entrypoint.sh` with TZ auto-detection from Supervisor `/host/info` and `BLUETOOTH_ADAPTERS` support

## [1.3.10] - 2026-03-01

### Fixed
- **HA addon: entrypoint.sh overwrote run.sh config** — `entrypoint.sh` was re-generating `/config/config.json` from `options.json` after `run.sh` had already done so (correctly), stripping `BLUETOOTH_ADAPTERS` and using the raw (empty) `tz` value instead of the auto-detected timezone; fixed by skipping the duplicate config generation in `entrypoint.sh` when `run.sh` already ran it (`HA_ADDON_CONFIG_DONE` env flag)

## [1.3.9] - 2026-03-01

### Added
- **HA addon: Timezone in native Config tab** — new `tz` option in addon schema; leave empty to auto-detect from Home Assistant system timezone via Supervisor `/host/info` API
- **HA addon: Bluetooth adapters in native Config tab** — new `bluetooth_adapters` option (`[{id, mac?}]`) in addon schema; populates adapter dropdowns in the Ingress web UI without opening it first
- **run.sh: timezone auto-detection** — if `tz` is empty, fetches timezone from `http://supervisor/host/info` at startup; falls back to `UTC`
- **web_interface.py: sync tz and bluetooth_adapters** — Ingress UI save now includes `tz` and `bluetooth_adapters` in the Supervisor options POST so settings persist across restarts

## [1.3.8] - 2026-03-01

### Fixed
- **HA addon: config persistence** — saving via the web UI now syncs settings to Supervisor options (`POST /addons/self/options`) so that `run.sh` does not overwrite them on the next container start
- **HA addon: Save & Restart** — restart is now performed via Supervisor API (`POST /addons/self/restart`) instead of `SIGTERM` to PID 1, which was stopping the addon without restarting it
- **HA addon: logs endpoint** — added `Accept: text/plain` header required by Supervisor 2.7+ `advanced_logs_handler` (previously caused HTTP 500)

## [1.3.7] - 2026-03-01

### Changed
- **Web UI redesigned** to match Home Assistant / Music Assistant visual language
  - CSS custom properties (`:root` design tokens) replace all hardcoded colors
  - `@media (prefers-color-scheme: dark)` dark theme with HA dark palette
  - Header styled as HA app-toolbar (`--app-header-background-color`)
  - Primary color changed from purple (`#667eea`) to HA blue (`#03a9f4`)
  - Status/action colors mapped to `--success-color`, `--error-color`, `--warning-color`
  - Cards use `--ha-card-border-radius` (12px) and `--ha-card-box-shadow`
  - Buttons: `border-radius: 4px`, uppercase, HA letter-spacing and font-weight
  - Font changed to Roboto (Google Fonts) with `-apple-system` fallback
  - HA Ingress `setTheme` postMessage listener — live theme injection when opened in HA sidebar

## [1.3.6] - 2026-02-28

### Fixed
- HA addon runtime detection: `_detect_runtime()` now checks `/data/options.json` before falling through to `docker`, preventing `api_logs()` from trying to run `docker logs` inside the addon container
- Logs endpoint in HA addon mode now fetches from Supervisor API (`GET /addons/self/logs`) using `SUPERVISOR_TOKEN`

## [1.3.5] - 2026-02-28

### Fixed
- All `fetch()` calls in the web UI now use `API_BASE` prefix — fixes JSON parse errors when accessed via HA Ingress (where the page URL contains a token path segment and bare `/api/...` resolved against HA Core instead of the addon)

## [1.3.4] - 2026-02-28

### Fixed
- `pipefail` crash in `entrypoint.sh`: `bluetoothctl show | head -10` caused `bluetoothctl` to receive SIGPIPE and exit non-zero under `set -euo pipefail`; suppressed with `|| true`

## [1.3.3] - 2026-02-28

### Fixed
- `entrypoint.sh` now detects HA addon mode via `/data/options.json` and translates it to `/config/config.json` before startup, matching the Docker Compose flow

## [1.2.3] - 2026-02-28

### Changed
- New device default `static_delay_ms` changed from `-500` to `0`
- New devices added via the web UI now have their initial volume set to the current group volume slider value, restored on first service start

## [1.2.2] - 2026-02-28

### Fixed
- Adapter change in config no longer causes "device not paired" reconnect loop on restart — `POST /api/config` now runs `bluetoothctl remove` for devices whose `adapter` field changed or that were deleted, cleaning up stale pairings from the old adapter before the service restarts

## [1.2.1] - 2026-02-28

### Fixed
- Shell injection risk in `_run_bluetoothctl` — replaced string-formatted bash command with stdin pipe
- XSS vulnerability in web UI — HTML attribute positions now use `escHtmlAttr()` instead of `escHtml()`
- `monitor_output` task not cancelled when sendspin process restarts, causing duplicate log readers
- Signal handler used `asyncio.create_task` which could leave orphaned tasks on shutdown
- Per-player audio format cache was a module-level global, causing wrong format shown for second device in multi-device setups
- Removed dead code: `ClientHolder` class and `get_client_instance()` function
- LXC: `module-bluetooth-policy auto_switch=never` added to `pulse-system.pa` — fixes A2DP connection failure for devices that advertise HFP/HSP profiles (e.g. ENEBY Portable); SCO sockets required by HFP are unavailable in LXC kernel namespaces, causing `br-connection-unknown` disconnect before PulseAudio could create the A2DP sink

## [1.2.0] - 2026-02-28

### Added
- **Multi-device support** — bridge multiple Bluetooth speakers simultaneously, each appearing as a separate player in Music Assistant; configure via `BLUETOOTH_DEVICES` array in `config.json`
- **Home Assistant addon** (`ha-addon/`) — native HA addon with Ingress support; web UI appears directly in the HA sidebar
- **Proxmox LXC deployment** (`lxc/`) — fully headless deployment without Docker:
  - `lxc/proxmox-create.sh` — one-command LXC container creation on Proxmox host with Bluetooth D-Bus passthrough and system-mode PulseAudio
  - `lxc/install.sh` — in-container installer for dependencies and systemd units
  - `btctl` wrapper for Bluetooth control via host D-Bus socket
- **Multi-adapter support** — `adapter` field in device config pins a speaker to a specific Bluetooth controller (`hci0`, `hci1`, …)
- **Per-device latency compensation** — `static_delay_ms` field compensates for A2DP + PulseAudio buffer latency (default `-500ms`)
- **Per-device listen port/host** — `listen_port` and `listen_host` fields control per-player Sendspin daemon binding
- **Volume persistence per device** — volume saved per MAC address under `LAST_VOLUMES` in `config.json`, restored on reconnect
- **Group volume/mute controls** — control all players simultaneously from the web UI
- **Reconnect and Re-pair buttons** — per-device controls in the status dashboard
- **Bluetooth scan filtering** — scan results filtered to audio-capable devices only (by BT device class / A2DP UUID)
- **BT adapter management panel** — auto-detect adapters with manual override support
- **`/api/diagnostics` endpoint** — structured health info: adapters, sinks, D-Bus availability, per-device status
- **Audio format display** — codec, sample rate, and bit depth shown in device status cards (e.g. `flac 48000Hz/24-bit/2ch`)
- **Sync status tracking** — re-anchor count and last sync error shown in device cards
- **Timezone autocomplete** — IANA timezone list in configuration UI
- **Per-player WebSocket URL** — displayed in device cards for debugging

### Changed
- `BLUETOOTH_MAC` env var superseded by `BLUETOOTH_DEVICES` array (backward compatible — single MAC still supported)
- `SENDSPIN_NAME` used as player name prefix
- Device info reported to Music Assistant set to `Sendspin / Bluetooth Bridge`
- `PULSE_SINK` set per-process for isolated audio routing per device
- Audio route configured without changing system default sink (per-process via `PULSE_SINK`)
- Removed Player Name Prefix field from configuration UI

### Fixed
- Bluetooth disconnect detection reliability improvements
- `bluetooth_sink_name` not set when sendspin process restarts after unexpected death
- Volume/mute controls disabled when audio sink not yet configured
- Bluetooth `AF_BLUETOOTH` kernel namespace limitation in LXC resolved via host D-Bus bridge
- Playing status detection updated for actual sendspin log output format
- BT scan: stdin kept open so bluetoothctl has time to discover devices
- Volume sync: parse `Server set player volume` log format from Music Assistant
- `LAST_VOLUMES` preserved when saving configuration via web UI

## [1.1.0] - 2026-01-27 (origin: loryanstrant/Sendspin-client)

### Fixed
- Bluetooth connection status monitoring reliability
- Bluetooth disconnect detection with real-time status polling

## [1.0.0] - 2026-01-01 (origin: loryanstrant/Sendspin-client)

### Added
- Initial release: Dockerized Sendspin client with Bluetooth speaker management
- Flask web UI served by Waitress on port 8080
- Auto-reconnect to Bluetooth device every 10 seconds
- PipeWire and PulseAudio sink detection and routing
- Volume sync from Music Assistant to Bluetooth speaker via `pactl`
- mDNS auto-discovery for Music Assistant server (`SENDSPIN_SERVER=auto`)
- Config persistence via `/config/config.json`

[Unreleased]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.27...HEAD
[3.2.0-beta.27]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.26...v3.2.0-beta.27
[3.2.0-beta.26]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.25...v3.2.0-beta.26
[3.2.0-beta.25]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.24...v3.2.0-beta.25
[3.2.0-beta.24]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.23...v3.2.0-beta.24
[3.2.0-beta.23]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.22...v3.2.0-beta.23
[3.2.0-beta.22]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.21...v3.2.0-beta.22
[3.2.0-beta.21]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.20...v3.2.0-beta.21
[3.2.0-beta.20]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.19...v3.2.0-beta.20
[3.2.0-beta.19]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.18...v3.2.0-beta.19
[3.2.0-beta.18]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.17...v3.2.0-beta.18
[3.2.0-beta.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.16...v3.2.0-beta.17
[3.2.0-beta.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.15...v3.2.0-beta.16
[3.2.0-beta.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.14...v3.2.0-beta.15
[3.2.0-beta.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.13...v3.2.0-beta.14
[3.2.0-beta.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.12...v3.2.0-beta.13
[3.2.0-beta.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.11...v3.2.0-beta.12
[3.2.0-beta.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.10...v3.2.0-beta.11
[3.2.0-beta.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.9...v3.2.0-beta.10
[3.2.0-beta.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.8...v3.2.0-beta.9
[3.2.0-beta.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.7...v3.2.0-beta.8
[3.2.0-beta.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.6...v3.2.0-beta.7
[3.2.0-beta.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.5...v3.2.0-beta.6
[3.2.0-beta.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.4...v3.2.0-beta.5
[3.2.0-beta.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.3...v3.2.0-beta.4
[3.2.0-beta.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.2...v3.2.0-beta.3
[3.2.0-beta.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.2.0-beta.1...v3.2.0-beta.2
[3.2.0-beta.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.26...v3.2.0-beta.1
[3.1.0-beta.26]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.25...v3.1.0-beta.26
[3.1.0-beta.25]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.24...v3.1.0-beta.25
[3.1.0-beta.24]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.23...v3.1.0-beta.24
[3.1.0-beta.23]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.21...v3.1.0-beta.23
[3.1.0-beta.21]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.19...v3.1.0-beta.21
[3.1.0-beta.19]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.18...v3.1.0-beta.19
[3.1.0-beta.18]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.17...v3.1.0-beta.18
[3.1.0-beta.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.16...v3.1.0-beta.17
[3.1.0-beta.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.15...v3.1.0-beta.16
[3.1.0-beta.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.14...v3.1.0-beta.15
[3.1.0-beta.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.13...v3.1.0-beta.14
[3.1.0-beta.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.12...v3.1.0-beta.13
[3.1.0-beta.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.11...v3.1.0-beta.12
[3.1.0-beta.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.10...v3.1.0-beta.11
[3.1.0-beta.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.9...v3.1.0-beta.10
[3.1.0-beta.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.8...v3.1.0-beta.9
[3.1.0-beta.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.7...v3.1.0-beta.8
[3.1.0-beta.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.6...v3.1.0-beta.7
[3.1.0-beta.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.5...v3.1.0-beta.6
[3.1.0-beta.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.4...v3.1.0-beta.5
[3.1.0-beta.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.3...v3.1.0-beta.4
[3.1.0-beta.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.2...v3.1.0-beta.3
[3.1.0-beta.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.1.0-beta.1...v3.1.0-beta.2
[3.1.0-beta.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.21...v3.1.0-beta.1
[3.0.0-beta.21]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.20...v3.0.0-beta.21
[3.0.0-beta.20]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.19...v3.0.0-beta.20
[3.0.0-beta.19]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.18...v3.0.0-beta.19
[3.0.0-beta.18]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.17...v3.0.0-beta.18
[3.0.0-beta.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.16...v3.0.0-beta.17
[3.0.0-beta.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v3.0.0-beta.15...v3.0.0-beta.16
[3.0.0-beta.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.77.0-rc.2...v3.0.0-beta.15
[2.77.0-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.77.0-rc.1...v2.77.0-rc.2
[2.77.0-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.76.2...v2.77.0-rc.1
[2.76.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.76.1...v2.76.2
[2.76.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.76.0...v2.76.1
[2.76.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.75.2...v2.76.0
[2.75.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.75.1...v2.75.2
[2.75.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.75.0...v2.75.1
[2.75.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.74.0...v2.75.0
[2.74.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.73.4...v2.74.0
[2.73.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.73.3...v2.73.4
[2.73.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.73.2...v2.73.3
[2.73.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.73.1...v2.73.2
[2.73.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.73.0...v2.73.1
[2.73.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.72.1...v2.73.0
[2.72.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.72.0...v2.72.1
[2.72.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.71.2...v2.72.0
[2.71.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.71.1...v2.71.2
[2.71.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.71.0...v2.71.1
[2.71.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.70.1...v2.71.0
[2.70.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.70.0...v2.70.1
[2.70.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.69.0...v2.70.0
[2.69.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.68.0...v2.69.0
[2.68.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.67.2...v2.68.0
[2.67.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.67.1...v2.67.2
[2.67.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.67.0...v2.67.1
[2.67.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.20...v2.67.0
[2.66.20]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.19...v2.66.20
[2.66.19]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.18...v2.66.19
[2.66.18]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.17...v2.66.18
[2.66.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.16...v2.66.17
[2.66.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.15...v2.66.16
[2.66.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.14...v2.66.15
[2.66.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.13...v2.66.14
[2.66.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.12...v2.66.13
[2.66.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.11...v2.66.12
[2.66.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.10...v2.66.11
[2.66.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.9...v2.66.10
[2.66.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.8...v2.66.9
[2.66.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.7...v2.66.8
[2.66.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.6...v2.66.7
[2.66.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.5...v2.66.6
[2.66.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.4...v2.66.5
[2.66.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.3...v2.66.4
[2.66.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.2...v2.66.3
[2.66.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.1...v2.66.2
[2.66.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.66.0...v2.66.1
[2.66.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.65.1-rc.1...v2.66.0
[2.65.1-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.65.0...v2.65.1-rc.1
[2.65.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.64.3...v2.65.0
[2.64.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.64.2...v2.64.3
[2.64.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.64.1...v2.64.2
[2.64.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.64.0...v2.64.1
[2.64.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.63.2-rc.1...v2.64.0
[2.63.2-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.63.1...v2.63.2-rc.1
[2.63.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.63.0...v2.63.1
[2.63.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.62.0...v2.63.0
[2.62.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.61.0...v2.62.0
[2.61.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.60.5-rc.1...v2.61.0
[2.60.5-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.60.4...v2.60.5-rc.1
[2.60.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.60.3...v2.60.4
[2.60.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.60.2...v2.60.3
[2.60.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.60.1...v2.60.2
[2.60.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.59.1...v2.60.1
[2.59.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.59.0...v2.59.1
[2.59.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.58.0...v2.59.0
[2.58.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.57.1...v2.58.0
[2.57.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.57.0...v2.57.1
[2.57.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.56.3...v2.57.0
[2.56.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.56.2...v2.56.3
[2.56.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.56.1...v2.56.2
[2.56.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.56.0...v2.56.1
[2.56.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.55.3...v2.56.0
[2.55.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.55.2-rc.1...v2.55.3
[2.55.2-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.55.1...v2.55.2-rc.1
[2.55.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.55.0...v2.55.1
[2.55.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.54.2...v2.55.0
[2.54.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.54.1...v2.54.2
[2.54.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.54.0...v2.54.1
[2.54.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.53.0-rc.2...v2.54.0
[2.53.0-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.53.0-rc.1...v2.53.0-rc.2
[2.53.0-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.52.5-rc.1...v2.53.0-rc.1
[2.52.5-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.52.4...v2.52.5-rc.1
[2.52.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.52.3...v2.52.4
[2.52.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.52.2...v2.52.3
[2.52.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.52.1...v2.52.2
[2.52.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.52.0...v2.52.1
[2.52.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.51.0...v2.52.0
[2.51.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.50.4...v2.51.0
[2.50.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.50.3...v2.50.4
[2.50.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.50.2...v2.50.3
[2.50.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.50.1...v2.50.2
[2.50.1]: https://github.com/trudenboy/sendspin-bt-bridge/releases/tag/v2.50.1
[2.49.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.48.2...v2.49.0
[2.48.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.48.1...v2.48.2
[2.48.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.48.0...v2.48.1
[2.48.0]: https://github.com/trudenboy/sendspin-bt-bridge/releases/tag/v2.48.0
[2.47.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.47.1...v2.47.2
[2.47.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.47.0...v2.47.1
[2.47.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.7...v2.47.0
[2.46.1-rc.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.6...v2.46.1-rc.7
[2.46.1-rc.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.5...v2.46.1-rc.6
[2.46.1-rc.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.4...v2.46.1-rc.5
[2.46.1-rc.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.3...v2.46.1-rc.4
[2.46.1-rc.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.2...v2.46.1-rc.3
[2.46.1-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.1-rc.1...v2.46.1-rc.2
[2.46.1-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.46.0...v2.46.1-rc.1
[2.46.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.45.0...v2.46.0
[2.45.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.44.0-rc.2...v2.45.0
[2.44.0-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.44.0-rc.1...v2.44.0-rc.2
[2.44.0-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.43.0-rc.5...v2.44.0-rc.1
[2.43.0-rc.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.43.0-rc.4...v2.43.0-rc.5
[2.43.0-rc.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.43.0-rc.3...v2.43.0-rc.4
[2.43.0-rc.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.43.0-rc.2...v2.43.0-rc.3
[2.43.0-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.43.0-rc.1...v2.43.0-rc.2
[2.43.0-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.4-rc.5...v2.43.0-rc.1
[2.42.4-rc.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.4-rc.4...v2.42.4-rc.5
[2.42.4-rc.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.4-rc.3...v2.42.4-rc.4
[2.42.4-rc.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.4-rc.2...v2.42.4-rc.3
[2.42.4-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.4-rc.1...v2.42.4-rc.2
[2.42.4-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.3...v2.42.4-rc.1
[2.42.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.2...v2.42.3
[2.42.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.1...v2.42.2
[2.42.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.23...v2.42.1
[2.42.0-rc.23]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.22...v2.42.0-rc.23
[2.42.0-rc.22]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.21...v2.42.0-rc.22
[2.42.0-rc.21]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.20...v2.42.0-rc.21
[2.42.0-rc.20]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.19...v2.42.0-rc.20
[2.42.0-rc.19]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.18...v2.42.0-rc.19
[2.42.0-rc.18]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.17...v2.42.0-rc.18
[2.42.0-rc.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.16...v2.42.0-rc.17
[2.42.0-rc.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.15...v2.42.0-rc.16
[2.42.0-rc.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.14...v2.42.0-rc.15
[2.42.0-rc.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.13...v2.42.0-rc.14
[2.42.0-rc.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.12...v2.42.0-rc.13
[2.42.0-rc.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.11...v2.42.0-rc.12
[2.42.0-rc.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.10...v2.42.0-rc.11
[2.42.0-rc.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.9...v2.42.0-rc.10
[2.42.0-rc.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.8...v2.42.0-rc.9
[2.42.0-rc.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.7...v2.42.0-rc.8
[2.42.0-rc.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.6...v2.42.0-rc.7
[2.42.0-rc.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.5...v2.42.0-rc.6
[2.42.0-rc.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.4...v2.42.0-rc.5
[2.42.0-rc.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.3...v2.42.0-rc.4
[2.42.0-rc.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.2...v2.42.0-rc.3
[2.42.0-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.42.0-rc.1...v2.42.0-rc.2
[2.42.0-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.41.0-rc.2...v2.42.0-rc.1
[2.41.0-rc.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.41.0-rc.1...v2.41.0-rc.2
[2.41.0-rc.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.6...v2.41.0-rc.1
[2.40.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.5...v2.40.6
[2.40.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.4...v2.40.5
[2.40.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.3...v2.40.4
[2.40.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.2...v2.40.3
[2.40.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.1...v2.40.2
[2.40.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.40.0...v2.40.1
[2.40.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.12...v2.40.0
[2.32.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.11...v2.32.12
[2.32.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.10...v2.32.11
[2.32.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.9...v2.32.10
[2.32.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.8...v2.32.9
[2.32.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.7...v2.32.8
[2.32.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.6...v2.32.7
[2.32.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.5...v2.32.6
[2.32.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.2...v2.32.5
[2.32.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.32.0...v2.32.2
[2.32.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.11...v2.32.0
[2.31.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.10...v2.31.11
[2.31.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.9...v2.31.10
[2.31.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.8...v2.31.9
[2.31.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.7...v2.31.8
[2.31.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.6...v2.31.7
[2.31.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.31.0...v2.31.6
[2.31.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.30.8...v2.31.0
[2.30.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.30.7...v2.30.8
[2.30.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.30.6...v2.30.7
[2.30.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.30.5...v2.30.6
[2.30.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.30.0...v2.30.5
[2.30.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.29.0...v2.30.0
[2.29.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.28.2...v2.29.0
[2.28.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.28.1...v2.28.2
[2.28.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.28.0...v2.28.1
[2.28.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.27.1...v2.28.0
[2.27.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.27.0...v2.27.1
[2.27.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.26.5...v2.27.0
[2.26.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.26.4...v2.26.5
[2.26.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.26.3...v2.26.4
[2.26.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.26.2...v2.26.3
[2.26.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.26.1...v2.26.2
[2.26.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.26.0...v2.26.1
[2.26.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.25.1...v2.26.0
[2.25.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.25.0...v2.25.1
[2.25.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.24.4...v2.25.0
[2.24.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.24.3...v2.24.4
[2.24.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.24.0...v2.24.3
[2.24.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.12...v2.24.0
[2.23.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.11...v2.23.12
[2.23.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.10...v2.23.11
[2.23.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.9...v2.23.10
[2.23.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.6...v2.23.9
[2.23.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.1...v2.23.6
[2.23.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.23.0...v2.23.1
[2.23.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.22.3...v2.23.0
[2.22.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.22.2...v2.22.3
[2.22.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.22.0...v2.22.2
[2.22.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.21.0...v2.22.0
[2.21.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.20.5...v2.21.0
[2.20.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.20.4...v2.20.5
[2.20.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.20.3...v2.20.4
[2.20.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.20.2...v2.20.3
[2.20.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.20.1...v2.20.2
[2.20.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.20.0...v2.20.1
[2.20.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.19.0...v2.20.0
[2.19.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.18.3...v2.19.0
[2.18.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.18.2...v2.18.3
[2.18.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.18.1...v2.18.2
[2.18.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.18.0...v2.18.1
[2.18.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.12...v2.18.0
[2.17.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.11...v2.17.12
[2.17.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.10...v2.17.11
[2.17.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.9...v2.17.10
[2.17.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.8...v2.17.9
[2.17.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.7...v2.17.8
[2.17.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.6...v2.17.7
[2.17.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.5...v2.17.6
[2.17.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.4...v2.17.5
[2.17.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.3...v2.17.4
[2.17.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.2...v2.17.3
[2.17.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.1...v2.17.2
[2.17.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.17.0...v2.17.1
[2.17.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.16.3...v2.17.0
[2.16.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.16.2...v2.16.3
[2.16.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.16.1...v2.16.2
[2.16.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.16.0...v2.16.1
[2.16.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.8...v2.16.0
[2.15.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.7...v2.15.8
[2.15.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.6...v2.15.7
[2.15.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.5...v2.15.6
[2.15.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.4...v2.15.5
[2.15.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.3...v2.15.4
[2.15.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.2...v2.15.3
[2.15.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.1...v2.15.2
[2.15.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.15.0...v2.15.1
[2.15.0]: https://github.com/trudenboy/sendspin-bt-bridge/releases/tag/v2.15.0
[2.13.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.13.2...v2.13.3
[2.13.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.13.1...v2.13.2
[2.13.1]: https://github.com/trudenboy/sendspin-bt-bridge/releases/tag/v2.13.1
[2.12.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.12.5...v2.12.6
[2.12.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.12.4...v2.12.5
[2.12.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.12.3...v2.12.4
[2.12.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.12.2...v2.12.3
[2.12.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.12.1...v2.12.2
[2.12.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.12.0...v2.12.1
[2.12.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.11.0...v2.12.0
[2.11.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.16...v2.11.0
[2.10.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.15...v2.10.16
[2.10.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.14...v2.10.15
[2.10.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.13...v2.10.14
[2.10.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.12...v2.10.13
[2.10.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.11...v2.10.12
[2.10.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.10...v2.10.11
[2.10.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.9...v2.10.10
[2.10.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.8...v2.10.9
[2.10.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.7...v2.10.8
[2.10.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.6...v2.10.7
[2.10.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.5...v2.10.6
[2.10.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.4...v2.10.5
[2.10.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.3...v2.10.4
[2.10.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.2...v2.10.3
[2.10.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.10.1...v2.10.2
[2.10.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.9.9...v2.10.1
[2.9.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.9.8...v2.9.9
[2.9.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.9.7...v2.9.8
[2.9.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.9.3...v2.9.7
[2.9.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.9.2...v2.9.3
[2.9.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.9.0...v2.9.2
[2.9.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.8.2...v2.9.0
[2.8.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.8.1...v2.8.2
[2.8.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.8.0...v2.8.1
[2.8.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.17...v2.8.0
[2.7.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.16...v2.7.17
[2.7.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.15...v2.7.16
[2.7.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.14...v2.7.15
[2.7.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.13...v2.7.14
[2.7.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.12...v2.7.13
[2.7.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.11...v2.7.12
[2.7.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.10...v2.7.11
[2.7.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.9...v2.7.10
[2.7.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.8...v2.7.9
[2.7.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.7...v2.7.8
[2.7.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.6...v2.7.7
[2.7.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.5...v2.7.6
[2.7.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.4...v2.7.5
[2.7.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.3...v2.7.4
[2.7.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.2...v2.7.3
[2.7.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.1...v2.7.2
[2.7.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.9...v2.7.0
[2.6.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.8...v2.6.9
[2.6.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.7...v2.6.8
[2.6.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.6...v2.6.7
[2.6.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.5...v2.6.6
[2.6.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.3...v2.6.5
[2.6.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.2...v2.6.3
[2.6.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.1...v2.6.2
[2.6.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.6.0...v2.6.1
[2.6.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.6...v2.6.0
[2.5.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.5...v2.5.6
[2.5.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.4...v2.5.5
[2.5.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.3...v2.5.4
[2.5.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.2...v2.5.3
[2.5.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.1...v2.5.2
[2.5.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.3.6...v2.4.0
[2.3.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.3.5...v2.3.6
[2.3.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.3.4...v2.3.5
[2.3.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.3.3...v2.3.4
[2.3.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.3.2...v2.3.3
[2.3.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.3.1...v2.3.2
[2.3.1]: https://github.com/trudenboy/sendspin-bt-bridge/releases/tag/v2.3.1
[2.2.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.2.2...v2.2.3
[2.2.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.2.0...v2.2.2
[2.2.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.8...v2.2.0
[2.1.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.7...v2.1.8
[2.1.7]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.5...v2.1.7
[2.1.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.4...v2.1.5
[2.1.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.3...v2.1.4
[2.1.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.2...v2.1.3
[2.1.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.1...v2.1.2
[2.1.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.6...v2.1.0
[2.0.6]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.5...v2.0.6
[2.0.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.4...v2.0.5
[2.0.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.3...v2.0.4
[2.0.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.2...v2.0.3
[2.0.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.1...v2.0.2
[2.0.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.6.5...v2.0.0
[1.6.5]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.6.4...v1.6.5
[1.6.4]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.6.3...v1.6.4
[1.6.3]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.6.2...v1.6.3
[1.6.2]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.6.1...v1.6.2
[1.6.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.5.1...v1.6.0
[1.5.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.4.1...v1.5.0
[1.4.1]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.32...v1.4.1
[1.3.32]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.31...v1.3.32
[1.3.31]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.30...v1.3.31
[1.3.30]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.29...v1.3.30
[1.3.29]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.28...v1.3.29
[1.3.28]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.27...v1.3.28
[1.3.27]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.26...v1.3.27
[1.3.26]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.25...v1.3.26
[1.3.25]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.24...v1.3.25
[1.3.24]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.23...v1.3.24
[1.3.23]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.22...v1.3.23
[1.3.22]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.21...v1.3.22
[1.3.21]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.20...v1.3.21
[1.3.20]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.19...v1.3.20
[1.3.19]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.18...v1.3.19
[1.3.18]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.17...v1.3.18
[1.3.17]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.16...v1.3.17
[1.3.16]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.15...v1.3.16
[1.3.15]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.14...v1.3.15
[1.3.14]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.13...v1.3.14
[1.3.13]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.12...v1.3.13
[1.3.12]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.11...v1.3.12
[1.3.11]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.10...v1.3.11
[1.3.10]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.9...v1.3.10
[1.3.9]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.8...v1.3.9
[1.3.8]: https://github.com/trudenboy/sendspin-bt-bridge/compare/v1.3.7...v1.3.8
[1.3.7]: https://github.com/trudenboy/sendspin-bt-bridge/releases/tag/v1.3.7
