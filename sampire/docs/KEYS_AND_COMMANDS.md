# Keys and commands

Everything below is also available inside SAMPire: `?` shows the key help for the room you are in, `:help` lists the commands, and
`Esc` opens the menu.

## Everywhere

| Key | Action |
|---|---|
| `1 2 3 4 / q w e r / a s d f / z x c v` | play pads 1 to 16 of the current bank, **in every room** (Shift = softer) |
| `F1` to `F8`, `^N`, `:view NAME` | Perform, Edit, Sequence, Mixer, Tweak, Create, Library, Diagnostics |
| `Space` | play / stop |
| `+` `-` | tempo up / down (also: click the BPM in the header, wheel over it, `:bpm N`) |
| `^D` | tap tempo |
| `^K` | metronome on / off (heard in the output, never recorded) |
| `^A` | count-in: off, 1 bar, 2 bars (played before recording starts) |
| `[` `]` | swing |
| `<` `>` | previous / next bank |
| `,` `.` | previous / next pattern |
| `^O` | file browser (or `:open`, or drop a file on the window) |
| `^G` `^P` `^V` `^F` | generate kit / generate pattern / vary pattern / chop-flip |
| `^X` | clear the pattern |
| `^T` | record the master output (with the count-in, if set); again to stop. Saved in `recordings/` |
| `^B` | skip-back: the last 30 s of output to a free pad |
| `^Y` | start / stop resampling the master bus into a free pad |
| `^U` `^R` | undo / redo |
| `^W` | save |
| `^L` | next theme |
| `:` | command line |
| `?` | help overlay |
| `Esc` | the menu (back one level inside it) |
| `( )` `{ }` | resize the main splits (or drag a border with the mouse) |
| `^C` | quit, from anywhere |

## Rooms

Pad keys work everywhere, so each room's own letters avoid `q w e r a s d f z x c v` and the digits.

| Room | Keys |
|---|---|
| Perform (F1) | arrows move the pad selection or the step cursor; `Tab` cycles pads, steps and the EQ; `Enter` triggers a pad or toggles a step; `Backspace` removes a step. In the EQ: left/right band, up/down gain, `PgUp`/`PgDn` frequency, `0` flatten the band, `Enter` plays the pad |
| Edit (F2) | arrows move the cursor (up/down are coarse), `m` add marker, `k` delete nearest, `h`/`l` previous/next marker, `i`/`u` zoom in/out, `p` audition the region, `o` put regions on pads in time order, `g` automatic markers |
| Sequence (F3) | arrows move, `Enter` toggle step, `Backspace` delete, `u`/`i` velocity down/up, `p` probability (100/75/50/25), `k` ratchet (x1-x4), `l` length, `\` toggle step view and velocity-glyph roll; click a cell to toggle it |
| Mixer (F4) | left/right strip, up/down fader (1 dB), `PgUp`/`PgDn` (6 dB), `0` unity, `m` mute, `o` solo, `h`/`l` pan, `k` clear bus effects, `Tab` next group; mouse click, drag and wheel on faders, double-click for unity |
| Tweak (F5) | left/right pick a knob, up/down turn it (hold for fine control), `0` reset, `Enter` play the pad, `l` loop it, `t` auto-replay after you stop turning, `i` add an insert, `k` remove it, `m` bypass it, `n`/`b` next/previous insert slot; drag knobs and EQ nodes with the mouse |
| Create (F6) | up/down parameter, left/right change, `g` kit, `p` pattern, `y` keep, `n` reject (undoes and teaches), `t` taste on/off |
| Library (F7) | up/down, `/` search, `Enter` preview, `o` open as source, `p` put on the selected pad |
| Diagnostics (F8) | read only |

### File browser (`^O`)

Up/down move, `Enter` opens a folder or loads a file (a zip is imported as a pack), `Tab` previews the highlighted sound, typing filters the
list, `Backspace` goes up when the filter is empty, `~` home, `^D` shows or hides hidden files, `Esc` closes. Click a place in the left column to jump there.

### Esc menu

Up/down and Enter as in btop; `Esc` goes back one level. `Tab` on a sample, in any Samples submenu, plays it without loading it.
Submenus: Samples (Loops, Songs, Voices, Textures, One-shots, Drum machine sounds, Sound effects, your own folders such as WydeEyed Records, Sound packs and licenses), Drum machines, Insert FX on this pad, Transport (metronome, count-in, tap tempo), Theme, Layout, Export.

## Commands (`:`)

Load and make: `open [PATH]` (no argument or a folder opens the browser), `demo [NAME]`, `samples [NAME]`, `clip [NAME]`, `chop MODE [N]`, `kit [N]`, `pattern [STYLE]`, `vary [AMOUNT]`, `flip [STRATEGY]`, `prompt TEXT`, `sample [SECONDS]`.

Transport and click: `bpm N`, `swing PERCENT`, `seed N`, `metro [on|off|vol V]`, `count [off|1|2|3|4]` (bars), `tap`.

Drum machines: `machine NAME [notheme]` (for example `machine tr909`, `machine sp1200`, `machine 808`), `machines` lists them.

Insert FX and EQ on the selected pad: `insert add TYPE [k=v ...]`, `insert rm [N]`, `insert clear`, `insert mix N PERCENT`, `insert set N k=v ...`, `insert on|off N`,
`eq` (add the EQ and focus it), `eq BAND [HZ [DB [Q]]]`, `eq off`. Types: peq, filter, drive, crush, compressor, delay, reverb, chorus, flanger, phaser, tape, vinyl, ringmod, eq.

Edit the selected pad: `rev`, `pitch ST`, `stretch RATIO`, `rate RATIO`, `crush [BITS [DOWNSAMPLE]]`, `drive [AMOUNT]`, `lp HZ`, `hp HZ`,
`trunc MS`, `gain DB`, `norm`, `stutter [MS [REPEATS]]`, `mode one_shot|gate|loop|toggle`, `choke N`, `send a|b LEVEL`,
`pan -1..1`, `att SECONDS`, `rel SECONDS`, `name TEXT`, `clear`, `undo`, `redo`.

More pad commands: `pfilter lp|hp|bp HZ [Q]` / `pfilter off`, `lfo pitch|cutoff|amp|pan RATE DEPTH [shape]` / `lfo off`, `padbus 1-4`, `protect on|off`, `chromatic on|off`, `roll [DIV] [COUNT]`, `variant add|clear`, `variation none|round_robin|random`, `steal oldest|quietest`.

Editing: `mk add [SEC] | del | clear | auto | snap | apply`, `loop find | use N`, `stems [dsp|demucs]`, `like [N]`.

Song: `song add NAME [REPS] | del N | move A B | clear | on | off | list`.

Effects: `fx list`; `fx master add TYPE k=v ...`; `fx bus1 add compressor threshold_db=-20`; `fx bus2 sidechain 1`; `fx bus1 gain 0.8 | mute | name TEXT | set N k=v | rm N | clear`; `fx send_a delay time_s=0.25`; `fx send_b reverb room=0.9`; `fx return a 0.5`.

Creative: `prompt TEXT`, `provider rules|command:PROGRAM|python:mod:fn`, `keep`, `reject`, `taste [reset|on|off]`.

Library: `lib scan DIR... | info | clean | dups [near]`, `find QUERY`, `tag NAME` / `tag rm NAME`, `rate N`, `fav`, `similar [K]`, `pack PATH`.

MIDI: `midi ports | learn TARGET [project] | follow on|off | out on|off [NAME] | map`.

Files: `save [DIR]`, `load DIR`, `recover [DIR]`, `wav PATH`, `lufs TARGET PATH`, `stemfiles DIR`, `busstems DIR`, `pads DIR`, `midi-file PATH`.

Other: `view NAME`, `diag`, `backend stretch rubberband|wsola`, `backend onsets aubio|builtin`, `monitor on|off`, `layout [reset]`, `theme NAME` / `theme bg true|false`, `menu`, `quit`.

Note: `:stems` separates the source into stems; per-pad export is `:stemfiles DIR`; MIDI file export is `:midi-file PATH`; `:midi` controls MIDI devices.

## Command line

`sampire` starts the interface. Useful flags: `--demo [NAME]` start with an onboard sound, `--samples [WHAT]` list the onboard collection (`--samples drum-machines`, `--samples sfx`, a machine name, or a pack id),
`--clip NAME` / `--list-clips` public-domain clips, `--pack PATH` import a sample pack zip into the library, `--render SRC --out FILE [--stems] [--seed N] [--slices N]` headless pipeline,
`--analyze FILE`, `--chop FILE`, `--selftest`, `--soak`, `--diagnostics`, `--no-output`, `--no-midi`, `--list-devices`, `--version`.

## MIDI defaults

Pad notes are `36 + pad index` (bank A 36-51, B 52-67, C 68-83, D 84-99). CC7 master, CC10 pan of the selected pad, CC1 LFO depth of the selected pad,
CC16-31 the selected pad's gain, pan, pitch, fine, attack, decay, sustain, release, send A, send B, filter cutoff, filter Q, LFO rate, LFO depth, velocity sensitivity.
Pitch bend bends all playing voices (+/- 2 semitones). Program change selects a bank. `:midi learn bus1.gain` then move a control to bind it; targets are listed by `sampire.params.targets()`.
With `:chromatic on`, all MIDI notes play the chromatic pad (C4 = original pitch).

## Changed in 0.4

- Pads are back to **16** and play in every room. Because letters are now pad keys, the Mixer uses `o` for solo and `h`/`l` for pan (was `s`, `a`, `d`), `k` clears bus effects (was `c`), and Library uses `p` to put a sound on a pad (was `a`).
- Rooms are now eight: Tweak is F5, so Create is F6, Library F7 and Diagnostics F8.
- `^O` opens the file browser instead of the command line with `open `.
