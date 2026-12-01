<p align="center">
  <img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/sampire-header.jpg" alt="SAMPire" width="100%">
</p>

<h1 align="center">SAMPire</h1>
<p align="center"><b>The sampler that bites back.</b><br>
A terminal sampler, chopper and drum machine with a 24-pad MPC-style grid, a real mixing console, and a creative engine that does the digging for you.</p>

<p align="center">
  <a href="LICENSE"><img alt="GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-red"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.9%2B-black">
  <img alt="platforms" src="https://img.shields.io/badge/linux%20%7C%20macOS-white">
  <img alt="tests" src="https://img.shields.io/badge/selftest-31%20checks-red">
</p>

---

Remember the first time you stood in front of an MPC60 and a four-second drum break turned into sixteen pads under your fingers? Remember the SP-1200's crunchy 12-bit grit, the SP-303 you hid in a gig bag, the SP-404 that made every bedroom a record label? SAMPire puts that whole workflow in a terminal window: **load a sound, chop it, drop the chops on pads, play them, sequence them, mix them on a console, and record what comes out.**

It looks like [DanEQ](https://github.com/fourzerosix/DanEQ)'s louder cousin: boxed panels, a btop-style `Esc` menu, 35 color themes, solid pads, real faders. It runs over SSH and ThinLinc. It has no GUI toolkit, no GPU and no cloud. And it ships with 35 sounds of its own, so the first thing you do is make a beat, not hunt for a sample.

> **Quick taste.** `pip install sampire[all]`, then `sampire --demo`, then press `Space`. A funk break is already chopped, assigned to 24 pads and playing. Now hit `q w e r t y`.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-perform.png" alt="Perform view: 24 solid pads, waveform, pad inspector and the step sequencer" width="100%"></p>

## Contents

- [What it does](#what-it-does)
- [Install](#install)
- [Your first five minutes](#your-first-five-minutes)
- [The seven rooms](#the-seven-rooms)
- [The Esc menu, the mouse and resizable panels](#the-esc-menu-the-mouse-and-resizable-panels)
- [Themes](#themes)
- [Onboard sounds](#onboard-sounds)
- [Recipes](#recipes)
- [Keys](#keys)
- [Command line](#command-line)
- [The creative engine, in plain English](#the-creative-engine-in-plain-english)
- [MIDI](#midi)
- [ThinLinc, SSH and Rocky Linux](#thinlinc-ssh-and-rocky-linux)
- [Troubleshooting](#troubleshooting)
- [How it is built](#how-it-is-built)
- [FAQ](#faq)
- [Status, roadmap, license](#status-roadmap-license)

## What it does

| You want to | SAMPire does it with |
|---|---|
| Start making noise in ten seconds | `sampire --demo`: 35 built-in sounds, an instant kit and a playing pattern |
| Chop a record or a loop | transient, grid, equal, silence and **hybrid** slicing with zero-crossing snap, or place markers by hand in the Edit room |
| Know what you loaded | tempo, key, loudness, onsets, percussive ratio, and a label for every chop (kick, snare, hat, tom, bass, tone) |
| Play it like a drum machine | **24 solid pads per bank, 4 banks**, one-shot / gate / loop / toggle, velocity, choke groups, 32 voices, per-pad filter and LFO |
| Make a beat | a 960-PPQ sequencer with swing, humanize, probability, ratchets, parameter locks, euclid, song chains, live recording |
| Mix like it is 1992 | a **console with real faders**, meters, pan, mute, solo, 4 group buses, sidechain compression, delay and reverb sends |
| Let the machine dig | the **creative engine** builds kits and patterns, flips chops, takes plain-English prompts, and learns what you keep |
| Find a sound again | a library with tags, ratings, BPM/key search, "sounds like this" similarity, duplicate finder, sample-pack import |
| Layer in real voices | public-domain speeches and film dialogue, fetched on demand |
| Keep it all | record the output, a 60-second skip-back, resample your own jam into a pad, export stems, bus stems, MIDI, loudness-targeted bounces |
| Run it anywhere | Linux and macOS, over SSH, in ThinLinc, in Docker, headless for batch jobs |

## Install

```bash
git clone https://github.com/fourzerosix/SAMPire && cd SAMPire
scripts/install.sh              # Linux or macOS: private virtualenv, `sampire` lands on your PATH
sampire --selftest              # 31 headless checks: DSP, timing, library, MIDI, effects...
sampire --demo                  # go
```

Or with pip: `pip install "sampire[all]"` (or straight from GitHub: `pip install "sampire[all] @ git+https://github.com/fourzerosix/SAMPire"`).

| Extra | Adds | Needs |
|---|---|---|
| `audio` | sound output and input (PortAudio) | `libportaudio2` (Debian/Ubuntu), `portaudio` (Fedora/EPEL/Homebrew) |
| `midi` | pad controllers, MIDI clock | `libasound2-dev` on Linux to build `python-rtmidi` |
| `fx` | Pedalboard effects and plugin hosting | nothing |
| `analysis` | aubio onset detection | nothing |
| `hq` | `soxr` high quality resampling | nothing |
| `stems` | Demucs neural stem separation | a lot of CPU and RAM |
| `all` | audio, midi, hq, fx, analysis | |

**No sound card? No problem.** SAMPire falls back to a silent engine: the interface, sequencer, analysis, recording and every export still work. Perfect for servers and CI.

**Docker:** `docker build -t sampire . && docker run -it --rm sampire` runs the silent demo. See the Dockerfile header for audio passthrough.

**Platforms:** developed on Linux, confirmed by the author on macOS (Tahoe) and Kubuntu. Rocky Linux 9 in ThinLinc: see [that section](#thinlinc-ssh-and-rocky-linux) (there is a known, harmless-looking ALSA message and a fix).

## Your first five minutes

```bash
sampire --demo lofi-keys-78
```

1. **`Space`** starts the pattern. SAMPire already analysed the loop (78 BPM, D minor), chopped it into up to 24 pieces, labelled them, and wrote a groove.
2. **Play the pads.** The keyboard is the grid, row by row:

   ```
   1 2 3 4 5 6        pads 01-06
   q w e r t y        pads 07-12
   a s d f g h        pads 13-18
   z x c v b n        pads 19-24
   ```
   Hold `Shift` for a softer hit. The arrow keys move the selection; the waveform and inspector follow.
3. **`F4`** opens the mixer. Left/right picks a channel, up/down moves the fader, `m` mutes, `s` solos.
4. **`^G`** builds a brand new kit from the same sound. **`^P`** writes a new pattern. If you do not like it, **`^U`** undoes it.
5. **`^T`** records what you hear to `recordings/take-....wav`. **`Esc`** opens the menu for everything else. **`Ctrl-C`** quits.

Want another sound? `Esc`, `Samples`, pick a loop, a song or a voice. Want your own? Drag a file onto the terminal window, or `:open ~/Music/loop.wav`.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-menu.png" alt="The Esc menu with the Samples submenu" width="100%"></p>

## The seven rooms

Switch with `F1` to `F7`, `Ctrl-N`, the tabs (click them), or `:view NAME`.

### F1 Perform

The front of the machine. **Pads** on the left, **waveform and pad inspector** on the right, **sequencer** underneath. Every pad is a solid colored square: the color tells you what is on it (kicks in deep red, snares bright red, hats going to white), pads flash when hit, a bar crawls along a playing pad, and an empty pad is dim grey. The little flags in a pad's corner say what is special about it: `M` muted, `S` solo, `C` chromatic, `~` LFO, `f` filter, a digit for its mixer bus.

### F2 Edit

A big zoomable waveform with a time ruler, beat markers, and a cursor. Drop markers where you want cuts (`m`), delete them (`k`), jump between them (`h` `l`), zoom (`i` `u`), audition a region (`p`), and press **`o`** to put every region on the pads in time order, the classic MPC chop layout. Below: a colored preview of what each chop is, and the analysis. `:loop find` proposes seamless loop points, `:stems` splits the sound into drums, bass and the rest, `:like 3` fills free pads with the chops most similar to the selected pad.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-edit.png" alt="Edit view: waveform with markers, chop preview, analysis" width="100%"></p>

### F3 Sequence

The step grid, stretched. Every pad has a row; every hit is a solid cell colored by velocity; the playhead is a column of light. Under it, a **velocity lane** for the selected pad. On the right: your patterns, the song chain, and the details of the step under the cursor. `Enter` toggles a step (or **click** a cell), `u`/`i` change velocity, `p` cycles probability, `k` ratchets, `l` sets the length for gate and loop pads, `\` flips to a velocity-glyph roll.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-sequence.png" alt="Sequence view with velocity lane, patterns, song and step inspector" width="100%"></p>

### F4 Mixer

An honest-to-goodness **console**. One channel strip per pad in the bank (24), four group buses, two effect returns and the master, each with a name, pan, **M**ute and **S**olo, a meter on each side of a solid-knob **fader** with a console taper (0 dB sits three-quarters up, like the real thing), and a dB readout. **Click and drag the faders, scroll the wheel over them, double-click to snap to unity.** Buses take effect chains and sidechain keys:

```
:padbus 2                        # send the selected pad to bus 2
:fx bus1 add compressor threshold_db=-24 ratio=6
:fx bus2 sidechain 1             # duck bus 2 whenever bus 1 hits (the classic pump)
:fx master add eq high_db=-2
```

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-mixer.png" alt="The mixer console with faders, meters, buses, sends and master" width="100%"></p>

### F5 Create

The creative engine's control room. Tune the generator (how many pads, which slicing mode, how experimental, how much of the original to keep, percussive or melodic, short or long, which pattern style) and press `g` for a kit or `p` for a pattern. A live **kit preview** shows the result. Then be honest: **`y` keeps it, `n` rejects it** (and undoes it), and SAMPire learns your taste.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-create.png" alt="Create view with generator, kit preview and taste" width="100%"></p>

### F6 Library

Your whole sound collection, searchable. `/` to search with plain words plus filters: `kick bpm:85-95 key:C tag:drums rating:3 fav`. `Enter` previews, `o` opens a sample as the new source, `a` drops it on the selected pad. `:similar` finds sounds that sound like the one you are on. The onboard sounds are already in there, tagged.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-library.png" alt="Library view" width="100%"></p>

### F7 Diagnostics

Audio backend, latency, CPU, voices, underruns, memory, MIDI status, backends and the message log. If something is off, look here first.

## The Esc menu, the mouse and resizable panels

Press **`Esc`** for the menu. It works the way btop's does: arrows and `Enter`, `Esc` goes back a level, and it is fully clickable. It holds everything you would otherwise need a command for: **Samples**, **Public domain clips**, **Bank**, **Theme** (35 of them, applied live), **Theme background** on or off, **Layout**, **Generate**, **Transport**, **Capture**, **Project**, **Export**, **Audio and MIDI**, **Keys** and **About**.

**Panels are DanEQ-style: logically separated and resizable.** Grab any border with the mouse and drag it, or use `(` `)` to change the main horizontal split and `{` `}` for the vertical one. `Esc`, `Layout`, `Reset panels` puts everything back. Your layout and theme are remembered between runs.

**The mouse does real work:** click a pad to play it, click a sequencer cell to toggle it, click and drag mixer faders, scroll the wheel on a fader, click the tabs, click in the waveform to place the cursor, double-click a library row to preview it. Terminals that report mouse motion give you smooth drags.

## Themes

The default is **sampire**: red, black and white, straight off the logo. The rest of [DanEQ](https://github.com/fourzerosix/DanEQ)'s theme collection came along (`classic`, `ice`, `fire`, `synthwave`, `matrix`, `nord`, `gruvbox`, `tokyonight`, `dracula`, `catppuccin`, `solarized`, `monokai`, `rosepine`, `kanagawa`, `vaporwave`, `toxic`, and 15 more), plus `blood-moon`, `sp404`, `mpc` and `bone`. Pick one in `Esc`, `Theme`, press `^L` to cycle, or `:theme nord`. `:theme bg false` lets your terminal's own background show through.

<p align="center"><img src="https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/screenshot-themes.png" alt="Six of the themes" width="100%"></p>

## Onboard sounds

SAMPire arrives with **35 sounds** so there is always something to chop. Everything is **CC0** (free to use, chop, flip and release), made by code you can read and rebuild (`python -m sampire.content`):

- **Original loops and textures** composed for SAMPire: boom-bap, funk break, lo-fi keys, dub bass, house stabs, ambient strings, plucked arp, trap, vinyl crackle and rain.
- **Public-domain compositions** played by SAMPire's built-in synths (the music is public domain; the arrangements are original): Bach's Prelude in C, Satie's Gymnopedie No. 1, Beethoven's Fur Elise, Greensleeves, Amazing Grace.
- **Voices**: ten spoken phrases for vocal chops ("check one two", "sample this", "break it down"...) and a formant choir.
- **18 one-shots**: kicks, snares, claps, hats, toms, a cowbell, bass notes, a stab.

| Sound | Kind | BPM | Key | What it is |
|---|---|---|---|---|
| `boombap-90` | loop | 90 | D minor | swung boom-bap drums and a sub bass line |
| `funk-break-102` | loop | 102 | | busy funk break with open hats, tom and clap (the default) |
| `lofi-keys-78` | loop | 78 | D minor | Rhodes-style chords on tape and vinyl over a lazy beat |
| `dub-bass-70` | loop | 70 | G minor | heavy sub, rim shots, echo |
| `house-stabs-124` | loop | 124 | A minor | four on the floor with minor stabs |
| `ambient-strings-60` | loop | 60 | C major | slow string pad chords for stretching and layering |
| `pluck-arp-110` | loop | 110 | A minor | plucked arpeggio over a long bass note |
| `trap-140` | loop | 140 | | 808 trap drums with hi-hat rolls |
| `satie-gymnopedie-1` | song | 73 | D major | after Satie, 1888 (public domain) |
| `bach-prelude-c` | song | 66 | C major | Bach, BWV 846, first eight bars (public domain) |
| `fur-elise-theme` | song | 120 | A minor | Beethoven's theme (public domain) |
| `greensleeves` | song | 96 | A minor | plucked melody over strings (traditional) |
| `amazing-grace-choir` | song | 80 | G major | formant choir over strings (traditional) |
| `voice-phrases` | voice | | | ten spoken phrases with gaps, made for chopping |
| `voice-choir-aah` | voice | | C minor | synthetic choir chord |
| `texture-vinyl`, `texture-rain` | texture | | | beds for layering |

`sampire --samples` lists them all; `sampire --demo NAME` starts with one; `Esc`, `Samples` loads one live. Tempo and key for these are exact, not guessed.

These are synthesized, not recordings of live musicians. For **real public-domain recordings** (speeches, film dialogue) SAMPire borrows DanEQ's clip library: `sampire --list-clips`, then `sampire --clip moon` (Apollo 11), `infamy`, `jfk`, `jazzsinger`, `barbra`... They download on first use into `~/.cache/sampire/clips`. Add your own sources in `~/.config/sampire/clips.json`.

### Adding the Wydeeye Records album

The free single *What I Got* from [Wydeeye Records on Bandcamp](https://wydeeyedrecords.bandcamp.com/album/what-i-got-single) is a perfect crate to dig. Bandcamp asks for an email address before a free download, so SAMPire cannot fetch it for you, but it takes a minute:

```bash
# download the zip from Bandcamp (FLAC or WAV is best), then either
sampire --pack ~/Downloads/what-i-got-single.zip        # import it into your library, or
unzip ~/Downloads/what-i-got-single.zip -d sampire/samples/wydeeye-records/    # make it part of the install
```

Either way it then appears under `Esc`, `Samples`, `Wydeeye Records` and in the Library. Credit and rights belong to the artist.

## Recipes

**Make a beat from a record.**
`sampire loop.wav`. SAMPire analyses it, builds a kit and writes a pattern. `Space`. Hit `^G` until the kit grabs you, `^P` for a new groove, `^V` for a variation, `^F` for a chop-flip (the chops played in a new order).

**Chop by hand, the MPC way.**
`F2`. Press `g` for automatic markers, then walk the waveform with the arrows, add markers with `m`, delete the bad ones with `k`, audition with `p`. Press `o`: chop 1 on pad 1, chop 2 on pad 2. Now play.

**Flip Bach into a lo-fi track.**
`sampire --demo bach-prelude-c`. `:stretch 0.8` on the selected pad for tape-slow notes, `:crush 10` for dust, `:fx master add tape`, `:fx send_b reverb room=0.9`, `:swing 14`. Record with `^T`.

**Vocal chops.**
`sampire --demo voice-phrases`. In Edit, `g` finds each phrase. `o` puts them on pads. `:pitch -3` on "yeah", `:rev` on "break it down", `:mode gate` and `:att 0.01` for smooth entries. Want a beat under them? Press `>` for bank B and load `boombap-90` from `Esc`, `Samples`: it lands on bank B.

**Hats that choke.**
Closed and open hats on different pads, both with `:choke 1`. The open hat now cuts when the closed hat plays, exactly like a real kit. (The kit generator does this for you.)

**The sidechain pump.**
Kicks on bus 1, everything else on bus 2: `:padbus 2` on the other pads. Then `:fx bus2 add compressor threshold_db=-30 ratio=8 release_ms=140` and `:fx bus2 sidechain 1`. Watch the gain reduction on the Mixer.

**Resample yourself.**
Play a pattern and tweak knobs. `^Y` starts resampling the master bus, `^Y` again drops the take onto a free pad as a brand new sound. Chop *that*. Resampled audio carries a generation counter so you always know how deep the rabbit hole goes. `^B` grabs the last 30 seconds you already played.

**Sample live.**
`sampire --input 1 --demo` then `:sample 4`: SAMPire waits for the signal to cross a threshold, keeps a little pre-roll, records four seconds and puts it on the selected pad.

**Chromatic keys.**
`:chromatic on` turns the selected pad into a keyboard: the pad keys play it from four semitones below to eleven above, and a MIDI keyboard plays it across the range (C4 is the original pitch).

**Roll and live-record.**
`:roll 16 8` plays eight hits at sixteenth notes, fading out. To play a pattern in live, `Esc`, `Transport`, `Record pad hits into the pattern`, then hit the pads while it plays: they are quantized to sixteenths.

**Teach it your taste.**
In `F5`, press `g` a few times. `y` for the kits you like, `n` for the ones you do not (and it undoes them). Turn `taste` on and watch the generator drift toward your ears. `:taste` shows what it learned; `:taste reset` starts over.

**Talk to it.**
`:prompt chop it into 12 pieces, pitch some down, reverse a few, make two 4-bar patterns at 95 bpm with swing`. It parses that offline and does it. Want a language model instead? `:provider command:PROGRAM`: your program gets the prompt as JSON and returns a plan; SAMPire validates and clamps every field, so a plan can only ask for things SAMPire already does (see [the creative engine](#the-creative-engine-in-plain-english)).

**Find the right sound.**
`F6`, `/`, `snare bpm:80-100 tag:drums`. Or select a pad you like and `:similar`. `:lib scan ~/Samples` indexes a folder in the background. `:pack drums.zip` imports a sample pack, safely.

**Batch it, headless.**

```bash
sampire --render loop.wav --seed 7 --bars 4 --style break --out beat.wav --stems --bus-stems --lufs -14
for f in crate/*.wav; do sampire --render "$f" --seed 3 --out "out/$(basename "$f")"; done
sampire --split loop.wav                       # drums / bass / other stems
sampire --find-loops loop.wav --out loop_seamless.wav
sampire --analyze loop.wav                     # tempo, key, loudness, onsets
```

Same seed and same input give the **same audio, bit for bit**.

## Keys

| Key | Action |
|---|---|
| `Esc` | menu (back one level inside it) |
| `F1`-`F7`, `Ctrl-N` | Perform, Edit, Sequence, Mixer, Create, Library, Diagnostics |
| `1 2 3 4 5 6` / `q w e r t y` / `a s d f g h` / `z x c v b n` | play pads 1-24 (Perform and Sequence rooms; `Shift` = softer) |
| arrows | move selection or cursor |
| `Tab` | focus pads or step grid (Perform) |
| `Enter` | trigger the pad, or toggle the step under the cursor |
| `Space` | play / stop |
| `+` `-` / `[` `]` | tempo / swing |
| `<` `>` / `,` `.` | bank / pattern |
| `( )` `{ }` | resize the main horizontal / vertical split (or drag a border) |
| `^G` `^P` `^V` `^F` | new kit / new pattern / variation / chop-flip |
| `^X` | clear the pattern |
| `^T` `^B` `^Y` | record output / skip-back to a pad / resample |
| `^U` `^R` | undo / redo |
| `^W` `^O` | save / open |
| `^L` | next theme |
| `:` | command line (`:help`) |
| `?` | key help |
| `Ctrl-C` | quit, from anywhere |

Room keys use only letters that are *not* pad keys: **Edit** `m k h l i u p o g`, **Sequence** `u i p k l \`, **Mixer** `m s a d c 0` plus `Tab` and `PgUp`/`PgDn`, **Create** `g p y n t`, **Library** `o a /`. Full list: [docs/KEYS_AND_COMMANDS.md](docs/KEYS_AND_COMMANDS.md).

## Command line

| Command | Does |
|---|---|
| `sampire [FILE...]` | open the interface, loading the first file as the source |
| `sampire --demo [NAME]` | start with an onboard sound (default `funk-break-102`) |
| `sampire --samples` / `--list-clips` | list onboard sounds / public-domain clips |
| `sampire --clip NAME\|PATH\|URL` | start with a clip (downloads on first use) |
| `sampire --project DIR` | open or create a project folder |
| `sampire --no-output` / `--no-midi` | run silent / skip MIDI |
| `sampire --device N` / `--input N` / `--block N` | pick audio devices and block size (`--list-devices`) |
| `sampire --analyze FILE` | tempo, key, loudness, onsets |
| `sampire --chop FILE --mode hybrid` | write the slices to a folder |
| `sampire --render FILE ...` | the whole pipeline to a wav (`--prompt`, `--seed`, `--bars`, `--style`, `--lufs`, `--stems`, `--bus-stems`, `--save-project`) |
| `sampire --split FILE` | stems (`--method demucs` for the neural one) |
| `sampire --find-loops FILE` | loop points, optionally written as a seamless loop |
| `sampire --lib-scan DIR` / `--find QUERY` / `--similar FILE` / `--pack ZIP` | the library |
| `sampire --selftest` | 31 headless checks |
| `sampire --soak 60` | stress test |
| `sampire --diagnostics` / `--report` | engine health / paste-into-a-bug-report summary |
| `sampire --midi-ports` | list MIDI inputs and outputs |

## The creative engine, in plain English

It never touches the audio thread; it only edits your project, so everything it does is undoable and fixable by hand.

1. **Listen.** Tempo, key, onsets, loudness, how percussive it is.
2. **Cut.** Slice (hybrid by default: transients nudged to the beat grid, with extra cuts where a long stretch has no attack).
3. **Judge.** Describe each chop (brightness, low end, decay, noisiness, pitch) and label it.
4. **Choose.** Pick the 24 most *different* good chops, not just the loudest.
5. **Lay out.** Kicks, snares and hats first (the pads under your thumbs), then the rest.
6. **Set up.** Hats share a choke group. The open hat gets a short release.
7. **Twist.** Keep a share of the pads untouched, then give some of the rest a random edit from the library of 20 (reverse, pitch, stretch, stutter, crush, drive, filter, gate, tape stop, granular, vinyl, shuffle, seamless loop...). A seed makes every choice repeatable.
8. **Play.** Write a pattern (`break`, `four_floor`, `sparse`, `euclid`, `chops`, or `auto`) with a backbone, ghost notes, accents, and variation from bar to bar.

**Prompts and providers.** `:prompt` and `--prompt` go through a *provider*: `rules` (default, offline), `command:PROGRAM` (your program reads `{"prompt", "context"}` on stdin and prints a plan as JSON) or `python:module:function` (needs `--allow-python-provider` because it runs your code). Whatever comes back is validated: unknown keys dropped, numbers clamped, names whitelisted. A plan cannot contain a file path, a command or code, so even a chatty language model can only ask for things SAMPire already knows how to do. Nothing leaves your machine unless *you* configure a provider that sends it.

**Taste.** Keep (`y`) and reject (`n`) are training examples for a tiny local model over readable features (`label:kick`, `op:reverse`, `style:euclid`...). Weights live in `~/.config/sampire/taste.json`. With no examples it changes nothing, so seeds stay reproducible.

## MIDI

Plug in any class-compliant pad controller. Pad notes are `36 + pad number`, so bank A answers on notes 36-59, bank B 60-83, and so on. CC 7 is master level, CC 10 pans the selected pad, CC 1 is its LFO depth, CC 16-31 drive the selected pad's gain, pan, pitch, fine tune, ADSR, sends, filter and LFO. Pitch bend bends every playing voice, aftertouch can be mapped, and program change picks a bank.

```
:midi ports                    # what is connected
:midi learn bus1.gain          # then move a knob: bound (add 'project' to keep it with this project only)
:midi follow on                # follow an external MIDI clock (tempo, start/stop, song position)
:midi out on                   # send MIDI clock to your gear or DAW
```

Unplug and replug at will: SAMPire notices, and carries on. With **chromatic mode** on, a keyboard plays the selected pad across the range.

## ThinLinc, SSH and Rocky Linux

SAMPire is a plain terminal program, so it runs fine in a ThinLinc session, over SSH, in tmux, or in a bare console. Things that matter on remote desktops:

- **Sound** depends on the session's audio forwarding (PulseAudio or PipeWire). No audio path? Run `sampire --no-output` (everything works except hearing it), or render headless with `--render` and listen elsewhere.
- **Mouse and 256 colors**: use a terminal that reports mouse events (most do), and `TERM=xterm-256color`. For mouse drags to feel smooth, enable "any-event" mouse tracking (the default in kitty, WezTerm, iTerm2, Konsole, Alacritty).
- **Drag and drop** works in terminals that paste a dropped file's path (Konsole, GNOME Terminal, iTerm2, kitty, WezTerm).

**Rocky Linux 9 / RHEL 9:** `scripts/install.sh` installs `portaudio` from EPEL. If you see this when you start MIDI,

```
ALSA lib seq_hw.c:540:(snd_seq_hw_open) open /dev/snd/seq failed: Permission denied
```

that is the ALSA *sequencer* (the MIDI plumbing) refusing a non-root user. It is not a problem with audio. **As of 0.3.0 SAMPire handles it:** the message is kept off the screen (it goes to `~/.cache/sampire/stderr.log`), MIDI turns itself off instead of retrying every two seconds, and Diagnostics tells you exactly why. To actually use MIDI in a remote session:

```bash
sudo usermod -aG audio $USER        # then log out and back in
sudo modprobe snd-seq               # if /dev/snd/seq does not exist
```

or start with `--no-midi` to skip it. Audio *output* is a separate path (PulseAudio/PipeWire through PortAudio) and is unaffected.

## Troubleshooting

| Symptom | Try |
|---|---|
| Screen shows `ALSA lib ...` or `jack server is not running` | 0.3.0 redirects these to `~/.cache/sampire/stderr.log`. If you still see them, update, and run `sampire --report` |
| No sound | `sampire --list-devices`, then `--device N`. Check Diagnostics (`F7`). In a remote session, see above |
| Crackles, `xr` counter climbing | `--block 512`, close heavy programs, lower the number of voices with fewer long loops playing |
| Terminal too small | SAMPire needs 80x24. It is happiest at 160x45 and up |
| Keys do nothing | Pad keys only play in Perform and Sequence. In other rooms the letters are that room's commands |
| Colors look wrong | `export TERM=xterm-256color`, or `:theme bg false` |
| `.mp3` will not load | needs libsndfile 1.1 or newer; use FLAC or WAV |
| A bug | `sampire --report` and what you did; `--render ... --seed N` reproduces audio exactly |

## How it is built

- **Engine.** `Engine.render_block(n)` is the single audio entry point: voices (with per-pad filter, LFO and envelope), four group buses with effect chains and sidechain, two send effects, the master chain and a soft limiter. The sequencer schedules from an integer frame counter, so timing is sample-accurate and identical for any audio block size. Every effect is exact for any block size too (verified by `--selftest`).
- **UI.** `app.py` is all behavior (no curses), `views.py` draws every room with boxes, `menu.py` is the Esc menu, `colors.py` and `themes.py` are the theme engine. The whole thing is tested through a real pseudo-terminal.
- **Honest about Python.** 32 voices with sends use roughly a fifth of real time at block 256; a 20-second stress test with effects on every bus runs three times faster than real time. If your machine says otherwise, `--block 512` is the first knob.
- **Tests.** 31 `--selftest` checks (timing, accuracy, library, MIDI, effects, onboard audio, stderr handling, themes...), 50 pytest tests, a soak test, CI on Python 3.9 to 3.13.

More: [docs/DESIGN.md](docs/DESIGN.md) (everything, with honest status), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/CREATIVE_ENGINE.md](docs/CREATIVE_ENGINE.md), [docs/PROJECT_FORMAT.md](docs/PROJECT_FORMAT.md), [docs/TESTING.md](docs/TESTING.md), [docs/ROADMAP.md](docs/ROADMAP.md).

## FAQ

**Is this a DAW?** No. It is an instrument: sample, chop, play, sequence, mix, record. Bring the output to your DAW as a bounce, as stems, or as a MIDI file.

**Does it have MPC-style swing and 16 levels?** Swing, yes. Chromatic mode is the 16-levels idea for pitch.

**Why 24 pads?** A 6x4 grid fills a wide terminal nicely and maps to the keyboard rows. Four banks give you 96.

**Will it eat my samples?** Never. Sources are not modified. Edits are *recipes* applied to a region; the audio you hear is derived and rebuilt on load. Undo goes 100 steps deep, autosave keeps the last five, and `:recover` brings back the newest.

**Can I use what it makes?** Anything built from the onboard sounds is CC0. Sampling other people's records for release has legal consequences that are yours to sort out.

**Are the onboard songs real recordings?** No. They are public-domain *compositions* played by SAMPire's synths. Real public-domain recordings are on demand through the clip library.

**Old projects?** A project saved with 16 pads per bank loads and is migrated to 24 automatically.

## Status, roadmap, license

**0.3.0.** Everything above is implemented and covered by tests in a headless environment. Real audio and MIDI hardware paths are verified by the author on macOS and Kubuntu; Rocky 9 in ThinLinc is the next confirmation (the ALSA fix above is in, please try it). Not included, on purpose: Ableton Link, a graphical frontend, an out-of-process engine. See [docs/ROADMAP.md](docs/ROADMAP.md).

Made by Jeremy Bell ([fourzerosix](https://github.com/fourzerosix)), alongside [DanEQ](https://github.com/fourzerosix/DanEQ). Header art lives in `assets/images`. Licensed **GPL-3.0-only**. Onboard sounds: **CC0-1.0**.

*Dig. Chop. Flip. Repeat.*
