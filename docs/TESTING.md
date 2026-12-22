# First test checklist

SAMPire 0.2 is verified headless (no audio device, no MIDI hardware). These steps cover what only your machines can tell us.
Paste the output of `sampire --report` into any issue you open.

## 1. Install and prove the basics

```bash
git clone https://github.com/fourzerosix/SAMPire && cd SAMPire
scripts/install.sh              # Linux / macOS
sampire --report                # versions, audio devices, MIDI ports, optional backends
sampire --selftest              # expect 34 checks (a few SKIP if optional backends are missing)
sampire --diagnostics
```

## 2. Sound

- `sampire --list-devices`, then `sampire --demo` (add `--device N` if the default is wrong). Press a pad key: you should hear a hit.
- Press `Space`: the pattern plays. Watch the header: `xr` is the underrun counter and should stay 0.
- If you hear dropouts, try `--block 512`, close other heavy programs, and note the CPU figure on the Diagnostics view (F8).
- Over ThinLinc / remote desktop: audio depends on the session's PulseAudio forwarding. Run headless (`--render`) if there is no audio path.

## 3. Your own audio

- `sampire your_loop.wav` or drop a file onto the terminal. Check tempo and key in the Create view (F6).
- F2 (Edit): `g` for automatic markers, move with the arrows, `m` / `k` to add or delete, `p` to audition, `o` to put them on pads.
- `:loop find`, `:stems`, `:like 3`.
- `^T` records the output; `^B` captures the last 30 seconds to a free pad; `^Y` starts/stops resampling.

## 4. MIDI (if you have a controller)

- `sampire --midi-ports`, then `sampire --demo`. Hit a pad: notes 36-51 are bank A. `:midi learn bus1.gain` and move a knob.
- Unplug and replug the controller while it runs: the Diagnostics view should show it disconnect and reconnect, and nothing should crash.
- Clock: `:midi follow on` with an external clock source, or `:midi out on` and watch your DAW follow SAMPire.

## 5. Library

- `:lib scan ~/Samples` (runs in the background), then F7. `/` searches, Enter previews, `:similar` finds sounds like the selected one.
- `:pack some_pack.zip` imports a sample pack.

## 6. Stability

- `sampire --soak 120` for a two-minute stress test. Leave `sampire --demo` playing for an hour and check Diagnostics for memory growth.

## What to report

Version, `--report` output, what you did, what you expected, what happened, and the last lines of the message log. If a render sounds wrong,
`sampire --render your.wav --seed N --out bad.wav` reproduces it exactly, so the seed and the input are all that is needed.


## 7. 0.3 additions to check

- **Look and feel:** `sampire --demo`, then `Esc`, `Theme`: try three themes. Drag a border. Click pads and sequencer cells. Drag a mixer fader. At 160x45 or larger everything should look stretched and clean; at 80x24 it should still be usable.
- **Onboard audio:** `sampire --samples`, `sampire --demo bach-prelude-c`, `sampire --demo voice-phrases`. Put the WydeEyed Records files in `sampire/samples/wydeeyed-records/` (or `sampire --pack the.zip`) and look for them under `Esc`, `Samples`.
- **Public-domain clips (needs network):** `sampire --list-clips`, `sampire --clip moon`. The film clips (`barbra`, `farmhouse`, `fire`) also need `ffmpeg`.
- **Rocky 9 / ThinLinc:** start `sampire --demo`. You should *not* see `ALSA lib ... /dev/snd/seq ... Permission denied` on the screen any more; if MIDI cannot open, Diagnostics (`F8`) shows `MIDI off:` with the reason, and `~/.cache/sampire/stderr.log` holds the raw messages. Please report if either is untrue. To get MIDI there: `sudo usermod -aG audio $USER` and log in again, or `sudo modprobe snd-seq`.


## 8. 0.4 additions to check

- **File browser:** `^O`. Click the places, type to filter, `Tab` previews a sound, `Enter` loads it, `Esc` closes. Try a zip pack.
- **Pads everywhere:** go through F1-F8 pressing `q w e r`; the pad selection should follow and you should hear the hit in every room.
- **Tweak (F5):** pick a pad, turn the filter cutoff; a moment after you stop, the pad should replay. `l` loops; sweeping while it loops should change the sound without restarting it. Drag a knob with the mouse.
- **Inserts and EQ:** `:insert add delay`, `:insert mix 1 40`, `:eq 2 1200 6`. In Perform, `Tab` to the EQ and drag a node. The pad should change and other pads should not.
- **Metronome and count-in:** `^K` (click on), `^A` until it says 1 bar, `^T`: four clicks, then the music, and the recorder starts with the music. Stop and listen to `recordings/take-*.wav`: **no click in it**.
- **Tempo from every room:** click the BPM in the header, scroll over it, `+`/`-`, `^D` four times in time.
- **Drum machines:** `:machine tr909`, `:machine sp1200`, `:machine 808`. Each should fill 16 pads, change swing, tempo and theme. `Esc` > Samples > Drum machine sounds, `Tab` to audition.
- **Packs:** `sampire --samples sfx | head`, then `Esc` > Samples > Sound packs and licenses.
- **Mixer:** `F4` at a large size: the faders should be wide and fill the room.

