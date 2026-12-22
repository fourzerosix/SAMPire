# Architecture

## Threads

| Thread | Does | Never does |
|---|---|---|
| Audio callback (PortAudio) or silent pacing thread | `Engine.render_block(n)` | file I/O, analysis, locks, waiting on the UI |
| UI thread (curses) | drawing, key handling, creative engine, analysis, rendering pad samples, exports | touching voices directly |
| MIDI thread (mido callback) | translating messages into engine commands | rendering or editing the project |

The UI talks to the engine through `Engine.cmds` (a `queue.SimpleQueue`): trigger, release, play, stop, bpm, pattern,
panic, swap project. Commands are applied at the top of the next block, so the audio path never waits on the interface.
Pad parameters are plain attributes read once per voice start. Rendered samples are swapped by reference, which is atomic
in CPython.

## Time

The sequencer keeps an integer frame counter and a tick anchor: `tick(frame) = anchor_tick + (frame - anchor_frame) * ticks_per_frame`.
An event fires in the block that contains `round(frame_of(event_tick))`, which is the same frame for any block size.
Tempo changes re-anchor at the current frame, so tick time stays continuous. The engine splits each block at event
boundaries and mixes the segments in between, so triggers are sample accurate.

## Voices

`Voice.render_into(out)` has three paths: unity-rate copy (two NumPy ops per block), linear-interpolated varispeed, and
looping. The ADSR envelope is a scalar in sustain and a short vector only during attack, decay and release. Starts and
ends are click-free: sample heads and tails get fades baked in when the pad is rendered; choke and steal use a 4 ms release.

## Signal flow and taps

```
voice (filter, LFO, envelope) -> bus[pad.bus] raw -> bus fx chain (sidechain key = another bus's raw signal) -> bus gain / mute --+
voice -> send A -> delay  -> * return A -------------------------------------------------------------------------------------+-> * master gain
voice -> send B -> reverb -> * return B -------------------------------------------------------------------------------------+      |
audition, input monitor ---------------------------------------------------------------------------------------------------+      v
                                                                                         master fx chain -> soft limiter -> OUT
taps: skip-back ring, master recorder, resample recorder all read OUT (post limiter). Stem export bypasses master fx and limiter.
```

Everything stateful in the rack is exact for any block size: feedback structures run in chunks no longer than their shortest delay, modulation uses an
absolute sample counter, noise is generated on a fixed grid, and per-voice filter/LFO updates run on a grid aligned to the voice's own age. The selftest
renders the same project with block sizes 64 to 4096 and compares.

## MIDI and sync

`MidiManager` (threads) -> `MidiRouter.handle(msg)` -> engine commands or `params.apply`. Clock in: `ClockFollower` estimates tempo from the median pulse
interval and nudges the sequencer anchor every beat (snap above 20 ms, otherwise a 10 percent slew). Clock out: the engine counts 24-per-quarter pulses
from the sequencer tick position and a thread sends them. Both are best effort: timing comes from Python threads, not a hardware clock.

## Data model

- `AudioAsset`: id, name, float32 (n, 2) at 48 kHz, file path, content hash, analysis cache, lineage metadata.
- `Pad`: asset id + frame region + `Recipe` + playback settings, drive and bit-crush, and up to four insert specs. The rendered sample is derived and never saved.
- `Recipe`: ordered ops + seed. `apply(region)` is deterministic.
- `Pattern`: bars, step grid, swing, humanize, pad offsets, list of `Event` (tick, pad, velocity, length, probability, ratchet, condition, parameter locks).
- `Project`: assets, 4 banks, patterns, song, tempo, seed, effect settings, undo/redo snapshots.

## Extension points

- `analysis.Backend`: replace hit classification (or any analysis step) with a library or model.
- `creative.parse_instruction` returns a plan dict; any provider that returns the same schema can drive `run_plan`.
- `recipe.OPS`: add a function `(x, sr, rng, params) -> array` and it is available to recipes, the creative engine and the UI.
- `fx.REGISTRY`: add an effect class with `wet(x)` and it can be used as a master insert.
- `backend.py`: any object with `start()`, `stop()`, `info()` can drive `Engine.render_block`.


## The interface layer (0.3)

```
tui.py     owns the terminal: curses setup, mouse mode, bracketed paste, stderr capture, the frame loop
app.py     all behavior and state, no curses drawing: commands, keys, mixer model, mouse handling, layout fractions
views.py   draws every room into boxes; registers click targets (hits) and draggable borders each frame
menu.py    the Esc menu: a stack of builders producing Items (label, action, submenu)
colors.py  theme pairs plus on-demand solid fills; themes.py is the data (35 themes) and the 256-color math
widgets.py boxes, fader taper, meters, run-length text, hit regions
_quiet.py  keeps ALSA/PortAudio/RtMidi writes to file descriptor 2 off the screen
```

Layout is a dictionary of fractions (`perf_h`, `perf_v`, `seq_v`, `edit_h`, `create_v`, `browse_v`) clamped to 15-88 percent; each frame the active view registers its borders so the mouse handler can turn a drag into a new fraction. The test suite drives the real interface in a pseudo-terminal and the logic through `App` directly.


## Inserts, the click and live knobs (0.4)

```
voice -> pad insert chain (peq, delay, ...; idle tail 4 s) -> bus[pad.bus] ...
out = soft_limit(mix)   -> skip-back, master recorder, resample recorder read this
out + metronome click   -> the audio device only (never a recorder)
```

- **Per-pad inserts.** `Pad.inserts` is a list of effect specs (`type`, `on`, `mix` plus the effect's parameters). `Engine.refresh_inserts(pad)` makes the engine's chains match: if the types and order are unchanged the parameters are updated in place (`FX.set`), so a knob turn never resets a delay or reverb tail; otherwise the chain is rebuilt. A pad's chain only runs while it has audio or a tail, so idle inserts cost nothing.
- **`ParamEQFX`** is four biquads (low shelf, two peaks, high shelf). Coefficients are computed on the UI thread and swapped in as one tuple, which is atomic in CPython, so dragging an EQ node cannot tear a block. `response(freqs)` returns the dB curve the interface draws; it is the same math as the audio.
- **Live knobs.** Each block the engine copies the pad's gain, pan, pitch, filter, LFO, drive and bit-crush settings onto the voices still sounding for that pad (`Voice.apply_live`). That is what makes a looping pad sweep while you turn a knob.
- **Metronome and count-in.** `_metro_block` produces the click for a block (count-in beats, beats from the sequencer while playing, or a free-running click while stopped). It is added to the returned output *after* the recorders have written the mix, so no recording can contain it. A count-in sets the sequencer start frame one beat after the last click and arms the master recorder for that same frame (`_rec_at`), splitting the block if the music starts in the middle of one.

## The interface layer, 0.4

`ui/features.py` is a mixin on `App` holding the 0.4 behavior (transport helpers, file browser glue, knob model, inserts, EQ, machine presets), `ui/knobs.py` the `Knob` model and braille dial, `ui/filebrowser.py` the browser logic (pure Python, no curses, covered by tests) and `ui/braille.py` gained `line`, `circle` and `arc`. Rooms are F1 to F8; `handle_key` gives the overlay (browser, menu, command line) the key first, then room keys, and finally the pad keys, which is why pads play in every room.

