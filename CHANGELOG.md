# Changelog

## 0.4.1

Cleanup and release plumbing. No change to how SAMPire plays or sounds.

- **Repository hygiene:** removed a nested duplicate of the whole project that had been committed inside the `sampire/` package folder (including a second copy of every sound), stray flat copies of 93 Kenney files, tracked `__pycache__` files, `SAMPire.zip`, a demo WAV, upload placeholder files and the unused `mkdocs.yml`. The package is now one copy of the code and one copy of each sound.
- **Packaging:** the wheel carries every pack (FLAC and Ogg at any depth) and each `pack.json`; the CI package job asserts it.
- **Tests:** the optional-backends self-test skips under pytest instead of failing on runners without rubberband, aubio or pedalboard.
- **Docker:** Docker Hub description now comes from `docker/HUB_README.md` (the full README is over Docker Hub's 25,000 byte limit) and a failed description update no longer fails the image push; image tags no longer list `latest` twice; `.dockerignore` keeps the build context small.
- **Pages:** the site build installs Pillow so gallery thumbnails are generated in CI.
- `.gitignore` now ignores `*.zip`, `.DS_Store` and `*.swp`.

## 0.4.0

A file browser, a sound library worth digging through, knobs you can hear, and the plumbing for a one-push release.

**Interface**
- **File browser** (`^O`, `:open`, Esc > Open file): places, filter-as-you-type, folders first, `Tab` previews, zip packs import. Remembers where you were.
- **16 pads again**, stretched to fill the box and **beveled** (lit top-left edge, shaded bottom-right edge). Pads play in **every room**, not just Perform and Sequence. Older 24-pad projects migrate with a note about anything that no longer fits.
- **Tweak room (F5):** braille rotary knobs for the selected pad (gain, pan, pitch, fine, ADSR, filter, LFO, drive, bit crush, sample-rate divide, sends, velocity sensitivity, mode). Turn a knob and the pad replays after a short pause so you hear it; sounding voices follow the knobs live; `l` loops the pad while you tweak. Mouse drag works.
- **Insert FX per pad** (up to four, each with a wet percentage) and a **four-band parametric EQ** with a live response curve, in Perform (small) and Tweak (with knobs). Drag the EQ nodes with the mouse. Inserts are saved with the project.
- **Mixer faders widened** to fill the space; 16 pad strips, 4 buses, 2 sends, master.
- **Tempo from every room:** click or wheel the BPM in the header, `+`/`-`, `^D` tap tempo, `:bpm`.
- Room keys rearranged because letters are now pad keys: Mixer solo `o`, pan `h`/`l`, clear fx `k`; Library put-on-pad `p`. Rooms are F1-F8 (Tweak is F5; Create F6, Library F7, Diagnostics F8).

**Click and recording**
- **Metronome** (`^K`) with accented downbeats, **count-in** before recording (`^A`: off, 1, 2 bars) and **tap tempo**. The click is added to the speaker output after the recorders read the mix, so it is **never recorded** (a selftest proves it bit for bit).

**Sounds**
- **1,362 free sounds** bundled (was 35), each with source and license in the library: real TR-808 (Fischer set, CC0), vintage drum machines (public domain per their sources), 606 Kenney and OpenGameArt effects (CC0), a 306-sound SFX kit (CC0) and 144 sounds from nine synthesized drum machine kits.
- **Drum machine presets** (`Esc` > Drum machines, `:machine NAME`): 16 sounds in classic pad order plus swing, tempo, voice count, theme and master chain that echo the machine: TR-909, TR-808, TR-606, LinnDrum, DMX, MPC60, SP-1200, SP-404, Simmons SDS-V, DR-110 and more.
- Esc > Samples rebuilt: by kind, by machine, by effect category, your own folders, and **Tab to audition**. `sampire --samples WHAT`.
- **WydeEyed Records** (was Wydeeye Records): `sampire/samples/wydeeyed-records/` shows up as WydeEyed Records in menus, the library and `--samples`. Your README there is kept.
- `scripts/build_packs.py` rebuilds the packs from their sources; see `docs/SOUND_PACKS.md` for credits and licensing notes.

**GitHub**
- Workflows modeled on DanEQ's: `ci.yml` (Python 3.9, 3.10, 3.12, 3.13 on Linux and 3.12 on macOS, plus package build check), `python-publish.yml` (tests, tag == version check, build, PyPI trusted publishing, attach to the release), `docker-deploy.yml` (multi-arch image to Docker Hub and GHCR), `static.yml` (GitHub Pages), `dependabot.yml`, issue and PR templates, `RELEASING.md`, `make bump` and `make release-check`. Publishing a GitHub Release does the rest.
- **GitHub Pages site** (`site/`): hero with your art, a playable browser drum machine, live theme switcher using SAMPire's real themes, room tour, drum machine and pack lists, gallery of your design images with a lightbox, docs pages generated from the repository.

**README and docs** (changes to your edited README, see below)
- Your README edits are kept: the moonlit city banner and "The sampler that bites back" header, the reworded MPC2000XL sentence, the WydeEyed Records wording. The images did not show because `github.com/.../blob/main/...` links point at a web page, not at the image file; they now use `raw.githubusercontent.com` URLs (which also work on PyPI and Docker Hub). Image alt text and the `screenshot-menu` / `screenshot-edit` mix-up (the Edit screenshot was labeled as the menu) were fixed.
- New: `docs/SOUND_PACKS.md`, `RELEASING.md`. Updated: keys and commands, design, architecture, testing, roadmap, notes digest, contributing.

**Tests:** 34 selftest checks and 64 pytest tests, including the new features: metronome never in recordings, count-in timing, inserts and the EQ response, live knob following, machine presets, file browser logic, pads in every room.

**Fixed:** metronome state read back stale after toggling; `:insert remove`; stray 24-pad assumptions in the CLI and creative engine.

**Breaking:** 24-pad projects drop pads 17-24 of each bank on load (with a note); mixer, library and room keys moved as listed above.

## 0.3.0

A new look, a bigger instrument, and sounds in the box.

- **Interface rebuilt in DanEQ's style:** boxed panels with titles, resizable by mouse drag or `( ) { }`, remembered between runs; a btop-style `Esc` menu; 35 themes (default `sampire`: red, black and white) with optional painted background.
- **24 solid pads per bank** (6 x 4), colored by content, flashing, with a play-position bar and flags; keys `123456 qwerty asdfgh zxcvbn`. Older 16-pad projects migrate automatically.
- **Mixer is now a console:** channel strips for every pad plus buses, sends and master; pan, mute, solo, meters, console-taper faders with click, drag, wheel and double-click; per-pad mute/solo in the engine.
- **Sequencer stretched to fill the space,** solid velocity-colored cells, click to toggle, bigger velocity lane; Edit, Create, Library and Diagnostics redrawn.
- **Onboard audio:** 35 CC0 sounds (8 loops, 5 public-domain compositions, voice, textures, 18 one-shots) with exact tempo/key and shipped similarity embeddings; `--demo NAME`, `--samples`, Esc > Samples; a folder for the Wydeeye Records album; DanEQ's public-domain clip library on demand (`--clip`, `--list-clips`).
- **Rocky 9 / ThinLinc fix:** C-library chatter (`ALSA lib ... /dev/snd/seq ... Permission denied`) no longer reaches the screen (stderr goes to `~/.cache/sampire/stderr.log`); MIDI that cannot open turns itself off with a plain-language reason instead of retrying every two seconds; `JACK_NO_START_SERVER` is set.
- Auto-generated first pattern when you load an onboard sample; `Ctrl-C` quits from anywhere; roll toggle in Sequence is now `\`.
- Tests: 31 selftest checks, 50 pytest tests including the real interface (menu, themes, drag and drop) in a pseudo-terminal.

## 0.2.0

Everything the 0.1 design document listed as planned, except Ableton Link, a GUI and an out-of-process engine.

- Seven workspaces: Perform, Edit, Sequence, Mixer, Create, Library, Diagnostics (F1-F7).
- Library: folder scan, auto tags, ratings, favourites, BPM/key/tag search, similarity search, duplicate detection, safe sample-pack import, terminal drag and drop.
- Stems (built-in DSP split, optional Demucs), loop-point finder with seamless crossfade, manual marker editor, chops-like-this.
- Pads: realtime filter and LFO, chromatic mode, round robin variants, note repeat, voice stealing policies, protected pads, pitch bend.
- Effects: compressor (sidechain), EQ, chorus, flanger, phaser, tape wobble, vinyl, ring mod; four mixer buses with effect chains; effects saved in projects; optional Pedalboard backend.
- Sequencer: velocity lane and roll view, per-step edits, song chain editing, MIDI clock in and out.
- MIDI: default maps, learn (global and project), aftertouch, pitch bend, program change, hot-plug.
- Creative: pluggable and validated plan providers, learned taste with keep/reject.
- Export: per-bus stems with effects, loudness-targeted bounce with true-peak ceiling.
- Reliability: timestamped autosaves, `:recover`, friendly project errors, `--soak`, `--diagnostics`, 27 selftest checks, 39 pytest tests.
- Optional backends verified: Rubber Band, aubio, Pedalboard.
- Fixed: `:mode` command collided with an internal flag (caught by the new UI test).
- Breaking: `:stems` now separates stems (per-pad export is `:stemfiles`); `:midi PATH` is now `:midi-file PATH`.

## 0.1.0

First release.

- Real-time engine: 32 voices, ADSR, choke groups, velocity, pan, varispeed, delay and reverb sends, master chain, soft limiter.
- Sample-accurate sequencer at 960 PPQ with swing, humanize, probability, ratchets, parameter locks, euclid, song chains.
- Analysis: onsets, tempo, beats, key, pitch, loudness, percussive ratio, hit classification.
- Slicing: transient, grid, equal, silence, hybrid with zero-crossing snap.
- Nineteen nondestructive edit ops (recipes).
- Creative engine: kit generation, pattern generation and variation, chop-flip, offline plain-English instructions.
- Capture: master recorder, 60 s skip-back, resample, threshold input recorder.
- Exports: bounce, stems, pad wavs, slices, MIDI.
- Project folders with SQLite index, undo/redo, autosave, relink by hash.
- btop-style curses interface, 5 themes, mouse pads, MIDI input with learn.
- Headless CLI (`--analyze`, `--chop`, `--render`), `--selftest` (16 checks), pytest suite, CI, installer, Dockerfile.
