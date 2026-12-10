# Domain language

Names this codebase uses for the things it manages. One entry per term, in
the words the code and the operator share. Architecture vocabulary (module,
interface, seam, adapter, depth) lives in the `codebase-design` skill, not
here.

## Bluetooth

**Device address** — a speaker's Bluetooth address, canonical and comparable,
written three ways depending on who is asking: colons for BlueZ and the config
(`AA:BB:CC:DD:EE:FF`), underscores for audio sink names and D-Bus paths, bare
for the sysfs adapter map. `DeviceAddress` parses any of them and renders
whichever a consumer needs. Never compare address strings directly.

**Controller** — one physical Bluetooth adapter, identified by its own device
address and by the kernel's `hciN` name. The two are mapped through the
adapter map, which is keyed by the bare address form. An operator sees a
controller by its friendly name; the code decides by address.

**Adapter handle** — the object through which a speaker reaches its
controller. It resolves `hciN`, owns the process-wide operation lease, and is
the single place that decides which controller an operation runs against.

**Lease** — permission to run one blocking Bluetooth operation at a time
(pair, scan, reconnect, RSSI refresh). Taken from the adapter handle and
released by token, so a stale release cannot free somebody else's operation.

**Bluetooth device module** — one speaker's life on the BlueZ D-Bus: it
resolves the speaker's object through `ObjectManager` on a named controller,
owns the bus connection and the `PropertiesChanged` subscription, answers
named questions about the speaker (`is_connected`, `is_paired`, `uuids`,
`battery_level`, `transport_state`, `services_resolved`), returns a whole
consistent `state()` when a caller needs several at once, connects a profile
and drops the link. It does not pair, connect, trust or remove — those are
the controller verbs.

**Controller verbs** — power a controller up or down, and connect, trust or
forget a speaker through it. Each answers with a verdict — it worked, BlueZ
refused and here is why, nothing answered — never with the transcript of the
command that ran. Two transports satisfy them: BlueZ's own bus, which names
the controller by object path so an operation cannot land on the wrong one,
and `bluetoothctl`, which runs when the bus could not answer at all. A
refusal is an answer, and is never retried through the other transport.

**Pairing agent** — the `org.bluez.Agent1` this bridge registers for the
duration of one pair attempt, bound to the target address. Auto-confirms
secure simple pairing and authorises A2DP and AVRCP; HFP and
`NoInputNoOutput` are explicit one-shot choices, never defaults.

## Audio

**Sink name** — what the audio server calls a speaker's output. PipeWire,
WirePlumber and PulseAudio each spell it differently, so the bridge tries
several candidates when connecting and must be able to read any of them back.
Written and parsed by one grammar.

**Card** — the audio server's object for one sound device: the profiles it can
take and the ports it exposes. Every sink and source belongs to a card, and the
card is where "this output is silent" is answered — the profile is `off`, or the
active port is not available. A Bluetooth speaker has a card too; it is not the
speaker's D-Bus object and must not be confused with it.

**Audio endpoint** — a sink (output) or a source (input) as the audio server
names it. It carries a direction, a state, volume and mute for outputs, and the
identifiers (serial, bus path, vendor and product ids, ALSA long card name) that
let it be recognised after a rename. The name is how it is addressed; the
identifiers are how it is matched.

**Link role** — what a Bluetooth link is doing: `output` when the bridge plays
to the device, `input` when the device sends audio to the bridge. One device can
hold both at once. The role is derived from evidence — an active transport, a
capture node, a source — never from the spelling of a sink name.

**Source feed** — one selected audio input, its capture, and the Sendspin
source-client link to Music Assistant. The input can be a phone sending
Bluetooth audio, a saved local Audio endpoint, or a headset microphone. The
bridge captures and forwards; Music Assistant owns playback and routing. It
is not a Player and not a Device; it has no playback of its own.

**Source mode** — one device used as an input instead of an output. A Device
whose link can carry input wears a switch on its own card: in source mode its
card stands in the Sources section and the Player is stopped, in playback mode
it stands among the players. One link cannot be both at once, and only one
input is active at a time: switching steals it and the previous device returns
to playback. The mode belongs to the device, so a restart or a lost link keeps
it; a lost link only means the capture is waiting.

**Listening device** — the input a group-sync measurement hears the room with:
the bridge records it itself — a local line-in, a headset microphone, a phone —
instead of a phone's browser page. It is borrowed for the measurement and never
becomes the Source feed's active input. Its own latency does not need
calibrating: a constant shift moves every speaker's measurement equally, and
the proposal is the difference between them.

**Input level** — how loud the selected input is right now, as a peak of the
frames already captured, reported continuously while a capture is open. Zero is
silence and is information: five seconds of it means "check the mute on the
device", which is a different story from "the capture never opened".

**Input gain** — how much the bridge turns the selected input up before Music
Assistant sees it. It belongs to the input, not to the feed, and is remembered
per input so a restart does not move a level the operator set.

**Microphone hand-off** — temporarily using a headset's HFP microphone instead
of its A2DP output. Its Player rests while the microphone is in use and can
resume only when the A2DP output is confirmed ready. A failed return leaves
the Player stopped until the operator requests recovery. Its phases are
`none` (the device plays as an output), `acquiring`, `microphone`,
`restoring` and `restore_failed`; anything but `none` means the Source feed
owns the link and automatic output work — reconnects, sink recovery, Player
starts — stays out. One owner switches the card and is the only writer of the
profile facts the rest of the bridge reads. Not the same thing as the Link
role, which is read from evidence rather than held.

**Pairing window** — the limited time in which a phone can pair with the
bridge, or Music Assistant can pair with the Source feed using its code.
These are separate pairings. Each window belongs to the attempt and remains
open across page changes until pairing succeeds, the operator cancels, or
the window expires.

**Music Assistant pairing code** — the eight digits shown in Settings and typed
into Music Assistant to pair the bridge's source client. Separate from the
phone's Bluetooth pairing: the phone pairs with the bridge, the bridge pairs
with Music Assistant.

**Daemon** — the per-speaker subprocess that runs the Sendspin client.
One speaker, one daemon, one Player. The parent sends typed `Command` messages over `CommandTransport` (`SendspinClient.send_command`), and `BridgeDaemon.handle_command` executes them inside the subprocess.

**Player** — the daemon's audio output. It takes PCM chunks with a play
time and renders them through GStreamer to a named sink. The GStreamer
`pulsesink` receives that sink through its explicit `device` property; routing
does not depend on the process-wide `PULSE_SINK` environment variable.

**Decoder** — bridge-owned conversion from Sendspin audio chunks to PCM. For
FLAC, the daemon creates and drives the codec decoder before handing PCM to the
Player; aiosendspin does not decode chunks on the bridge's behalf.

**Identity** — the long-term X25519 keypair a daemon presents on the
aiosendspin 9 Noise wire. Persisted per speaker so Music Assistant sees the
same client after a restart.

**Pairing store** — the credentials a daemon keeps for servers it has
paired with, plus the last playback server. Persisted next to the identity.
PIN pairing is optional and off by default; unpaired access still uses Noise
transport encryption.

## Health

**Read model** — the bridge's health story, built once from one set of read
inputs: the config, the host probe and the runtime snapshot. The state
model, onboarding, recovery, guidance and the verdict are all derived from
those inputs, so the header pill, the guidance and recovery panels and the
diagnostics bundle cannot disagree. The only difference a surface may ask for
is a fresh host probe instead of the sampled one — a diagnostics bundle does,
because it is taken when something looks wrong.

**Verdict** — the worst severity among the guidance issues (`ok`, `warning`,
`error`) and how many stand behind it. The header pill's tone and the
Diagnostics status are the same verdict.

## Group sync

**Speaker timing** — a speaker's compensation, required lead and ongoing
buffer. Compensation shifts when the sound is heard; lead and buffer say
how much audio must be available ahead of it, not how much more latency to
compensate. A group measurement keeps these settings stable.

**Speaker latency compensation** — a speaker's `static_delay_ms` (0–5000): how
much earlier the bridge sends its audio so it is heard on time. A larger value
plays earlier. Group sync sets it relative to the group (the earliest member
gets 0); several other places can also write it, which is why a group being
tuned must not be written from elsewhere.

**Click track** — what the group plays while it is measured: a chirp pair
every 2 s whose gap encodes the click's place in a 10 s cycle. A member's
phase is where in that cycle its clicks are heard. Phases from two playbacks
of the track never compare; starting the track over starts the round over.

**Sequence** — every member of the group playing alone in turn, everyone muted
for a lead-in and between members, so one recording holds every member's
clicks. Each member's stretch is cut out at its place in the file, and the
file's clock is the one clock their phases share.

**Measurement round** — the phases a proposal is planned from. They come from
one clock — one sequence recording, or the browser's microphone — and from one
playback of the click track. A new measurement withdraws the proposal planned
before it; a recording on another clock starts a new round. Skips are not
phases and outlive a round.

**Proposal** — the delays a measurement round implies: each member's lag
behind the earliest one, added to the delay it had. Applying writes it
through Music Assistant; it is never older than the round.

**Verification** — a fresh Measurement round after applying a Proposal,
measuring the remaining audible spread instead of predicting it. It keeps
the applied compensation unchanged. Every member included when the check
starts must be heard for it to pass; newly skipping a silent member cannot
turn an incomplete check into success. Cancelling the check keeps the
applied compensation, and changing timing makes the previous result stale.

## Music Assistant

**Player id** — Music Assistant's own id for the player fronting one of our
speakers. It is published, not derivable: MA lists our client id among that
player's output protocols, and the bridge learns the mapping when it connects.
Queue commands carry the learned id.

**Sync group** — a Music Assistant group of players sharing one queue. A
speaker in no sync group still has a queue of its own, addressed by its
player id.

## Config

**Config store** — the single persistence boundary for bridge configuration,
responsible for reading, migrating legacy versions on load, and writing
normalized configuration under one lock.

**Reconfig scope** — the classification of each configuration field determining
how a change takes effect: applied live without interrupting playback (hot), by
restarting only the affected player (warm), broadcast across running players
(global broadcast), or requiring a full bridge restart (restart-required).

**Player entry** — the unified v6 configuration record for a playback target
(Bluetooth speaker or PulseAudio/PipeWire sink), identified by a stable id and
carrying its backend specification alongside per-player audio and playback
settings.
