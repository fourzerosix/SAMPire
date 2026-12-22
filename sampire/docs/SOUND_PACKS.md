# Sound packs and licenses

SAMPire ships with 1,362 sounds (about 50 MB), all listed in the library with their source and license, and all playable
from `Esc` then Samples (press `Tab` on any item to hear it first). Nothing is downloaded at run time.

| Pack | Sounds | License | Source and credit |
|---|---:|---|---|
| SAMPire originals (loops, songs, voices, textures, one-shots) | 35 | CC0-1.0 | Made by code in `sampire/content.py`. The "songs" are public-domain compositions (Bach, Satie, Beethoven, Greensleeves, Amazing Grace) played by SAMPire's synths. Voice phrases are eSpeak NG synthetic speech |
| Synthesized drum machine homages (`machines/`) | 144 | CC0-1.0 | Made by code in `sampire/machines.py`: TR-909, TR-606, LinnDrum, DMX, MPC60, SP-1200, SP-404, Simmons SDS-V and DR-110 flavored kits, 16 sounds each. Not recordings of the hardware; the names are trademarks of their owners and are used only to say what each kit is modeled on |
| Roland TR-808 (`packs/tr808`) | 116 | CC0-1.0 | Michael Fischer / Technopolis TR-808 sample set 1.0.0 (1994), CC0 per https://github.com/tidalcycles/sounds-tr808-fischer |
| Vintage drum machines (`packs/drum-machines`) | 155 | Public domain (as stated by the sources) | https://github.com/oramics/sampled (CR-78, LM-2, MRK-2, TR-505) and https://github.com/smpldsnds/drum-machines (Casio RZ-1 and SK-1, MFB-512, Yamaha MR-10, Roland CR-8000, Micro Rhythmer 12, Drumtraks, Mini 808) |
| Kenney and OpenGameArt effects (`packs/kenney`) | 606 | CC0-1.0 | Kenney (https://kenney.nl), qubodup and TinyWorlds on OpenGameArt, mirrored in https://github.com/Mcamento8/open-game-sfx-index. Impacts, interface sounds, sci-fi, digital blips, RPG sounds, jingles, spoken words, footsteps, punches. Credit appreciated, not required |
| SFX kit (`packs/sfx-kit`) | 306 | CC0-1.0 | https://github.com/wyzowl/sfx-kit: whooshes, swishes, impacts, cinematic hits, booms, risers, shimmers, foley, mechanical sounds, interface and tones |
| **Your own** (`sampire/samples/<any folder>`) | any | yours | Any folder you add that is not one of the above shows up under its own name, for example `wydeeyed-records` appears as WydeEyed Records |

## A note on the vintage machine samples

The oramics and smpldsnds collections state that their drum machine samples are in the public domain, and SAMPire repeats what the
sources say. Sampled hardware has a murkier history than synthesized sound, and SAMPire cannot verify the upstream claims. If you plan to
**redistribute** SAMPire in a setting where that matters, or if a rights holder objects, delete `sampire/samples/packs/drum-machines/`
and rebuild; SAMPire runs fine without any pack. The synthesized kits (`machines/`) and the Fischer TR-808 set are the cleanly licensed alternatives
for the same job.

## Where things live

```
sampire/samples/
  manifest.json                the SAMPire originals (loops/ songs/ voices/ textures/ oneshots/)
  machines/pack.json           synthesized machine kits, one folder per machine
  packs/<id>/pack.json         downloaded packs: title, license, source, credit, items with tags and embeddings
  wydeeyed-records/            your Bandcamp downloads (README inside)
  <your-folder>/               anything else you drop in
```

Every `pack.json` item has a name, file, kind (`machine`, `sfx`, ...), label (kick, snare, hat, impact, whoosh...), tags and a 60-value
embedding so "sounds like this" search works across the whole collection.

## Using the sounds

- `Esc` then **Samples**: browse by category, `Tab` to hear, `Enter` to load. Short sounds go straight to the selected pad and play; loops and songs become the chop source.
- `Esc` then **Drum machines**, or `:machine NAME`: fills all 16 pads in the classic order and sets swing, tempo, theme and master chain to match the machine.
- `sampire --samples [WHAT]` lists them from the shell. WHAT can be a kind (`sfx`, `machine`), a machine name, or a pack id.
- The Library (F7) has them all, tagged `onboard`, plus the pack id, machine and category, so `:find tag:snare tag:tr-808` works.

## Adding your own

Drop audio (FLAC, WAV, MP3, Ogg, AIFF) into a new folder under `sampire/samples/`, or run `sampire --pack some-pack.zip` to import a zip into your library
(the import is zip-slip safe and tags everything with the pack name).

## Rebuilding or extending the bundled packs

`scripts/build_packs.py` downloads the source repositories, converts everything to 16-bit FLAC (or keeps Ogg), computes embeddings and writes each `pack.json`:

```bash
pip install soundfile numpy scipy
python scripts/build_packs.py            # everything
python scripts/build_packs.py --no-embeddings   # faster, for a quick look
```

To add a pack: add a function to `scripts/build_packs.py` that writes files under `sampire/samples/packs/<id>/` and returns the `pack.json` dict (`id`, `title`, `license`, `source`, `credit`, `about`, `items`).
Only add sounds that are CC0, public domain or explicitly redistributable, and put the license and credit in `pack.json`. The wheel is limited to 100 MB on PyPI, so look at the size first.

## More places to find free sounds

Not bundled, but good hunting grounds (check each license): freesound.org (filter by CC0), the Internet Archive's Prelinger and Old Time Radio collections, NASA audio, the Library of Congress National Jukebox, BBC Sound Effects (research use), OpenGameArt, kenney.nl, sampleswap.org, and the Bandcamp free downloads of your favorite labels.
