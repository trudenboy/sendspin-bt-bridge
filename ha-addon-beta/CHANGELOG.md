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
