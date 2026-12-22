#!/usr/bin/env python3
"""Build the bundled sound packs under sampire/samples/packs from their public GitHub sources.

Maintainer tool (the packs are already in the repo): downloads each source repository from codeload.github.com, picks the files
we ship, converts WAV to 16-bit FLAC (OGG is copied untouched), writes a pack.json per pack with license, provenance, tags,
duration and a precomputed similarity embedding.

    python scripts/build_packs.py [--cache DIR] [--only PACK ...] [--no-embeddings]

Every source below was checked for a license that allows redistribution (CC0 / public domain). See docs/SOUND_PACKS.md."""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import sys
import urllib.request
import zipfile
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import soundfile as sf  # noqa: E402

from sampire import analysis, asset  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sampire", "samples", "packs")

SOURCES = {
    "tidalcycles/sounds-tr808-fischer": "main",
    "oramics/sampled": "master",
    "smpldsnds/drum-machines": "main",
    "Mcamento8/open-game-sfx-index": "main",
    "wyzowl/sfx-kit": "main",
}
LABELS = {"bd": "kick", "sd": "snare", "ch": "hat", "oh": "open_hat", "cp": "clap", "cy": "cymbal", "rs": "rim", "cb": "cowbell", "cl": "clave",
          "ma": "maracas", "hc": "conga", "mc": "conga", "lc": "conga", "ht": "tom", "mt": "tom", "lt": "tom"}


def fetch(repo: str, cache: str) -> str:
    """Download (once) and unzip a GitHub repo; returns the extracted root."""
    safe = repo.replace("/", "_")
    dest = os.path.join(cache, safe)
    if not os.path.isdir(dest):
        os.makedirs(cache, exist_ok=True)
        z = os.path.join(cache, safe + ".zip")
        if not os.path.exists(z):
            url = "https://codeload.github.com/%s/zip/refs/heads/%s" % (repo, SOURCES[repo])
            print("downloading", url)
            urllib.request.urlretrieve(url, z)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(dest)
    return glob.glob(os.path.join(dest, "*"))[0]


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def put(src: str, pack: str, sub: str, name: str) -> str:
    """Copy or convert one audio file into the pack; returns the path relative to samples/."""
    ext = os.path.splitext(src)[1].lower()
    if ext in (".wav", ".aif", ".aiff", ".flac"):
        rel = os.path.join("packs", pack, sub, name + ".flac")
        dst = os.path.join(ROOT, "sampire", "samples", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        data, sr = sf.read(src, dtype="float32", always_2d=True)
        sf.write(dst, data, sr, subtype="PCM_16")
    else:
        rel = os.path.join("packs", pack, sub, name + ext)
        dst = os.path.join(ROOT, "sampire", "samples", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
    return rel


def build_tr808(cache):
    root = fetch("tidalcycles/sounds-tr808-fischer", cache)
    items = []
    for d in sorted(os.listdir(root)):
        p = os.path.join(root, d)
        if not os.path.isdir(p) or d.startswith("_"):
            continue
        code = d[:2]
        lab = LABELS.get(code, "perc")
        for fn_ in sorted(os.listdir(p)):
            if not fn_.lower().endswith(".wav"):
                continue
            name = "tr808-%s" % slug(os.path.splitext(fn_)[0])
            rel = put(os.path.join(p, fn_), "tr808", lab, name)
            items.append(dict(name=name, file=rel, kind="machine", machine="TR-808", label=lab, tags=["tr-808", "drum-machine", lab, "one-shot"]))
    return dict(id="tr808", title="Roland TR-808 (Fischer set)", license="CC0-1.0", source="https://github.com/tidalcycles/sounds-tr808-fischer",
                credit="Michael Fischer / Technopolis TR-808 sample set 1.0.0 (1994), CC0 per the tidalcycles repository",
                about="The classic TR-808 one-shots: kicks, snares, claps, hats, toms, congas, cowbell, clave, maracas, cymbal, rimshot.", items=items)


def label_of(name: str) -> str:
    n = name.lower()
    for key, lab in (("hhopen", "open_hat"), ("open", "open_hat"), ("hh", "hat"), ("hat", "hat"), ("kick", "kick"), ("bd", "kick"), ("bass", "kick"), ("snare", "snare"), ("sd", "snare"),
                     ("rim", "rim"), ("clap", "clap"), ("cp", "clap"), ("tom", "tom"), ("conga", "conga"), ("bongo", "conga"), ("cow", "cowbell"), ("clave", "clave"),
                     ("crash", "cymbal"), ("ride", "cymbal"), ("cym", "cymbal"), ("tamb", "perc"), ("cabasa", "perc"), ("shaker", "perc"), ("maraca", "perc"), ("guiro", "perc")):
        if key in n:
            return lab
    return "perc"


def build_machines(cache):
    items = []
    sampled = fetch("oramics/sampled", cache)
    for mach, title in (("CR-78", "Roland CR-78"), ("LM-2", "Linn LM-2 (LinnDrum predecessor)"), ("MRK-2", "Wurlitzer Sideman / MRK-2"), ("TR-505", "Roland TR-505")):
        seen = set()
        for f in sorted(glob.glob(os.path.join(sampled, "DM", mach, "samples", "*"))):
            low = f.lower()
            if not low.endswith((".wav", ".ogg")):
                continue
            stem = os.path.splitext(os.path.basename(f))[0]
            if stem in seen:
                continue
            seen.add(stem)
            base = slug(stem)
            name = "%s-%s" % (slug(mach), base)
            lab = label_of(base)
            rel = put(f, "drum-machines", slug(mach), name)
            items.append(dict(name=name, file=rel, kind="machine", machine=title, label=lab, tags=[slug(mach), "drum-machine", lab, "one-shot"]))
    smpl = fetch("smpldsnds/drum-machines", cache)
    for mach, title in (("Casio-RZ1", "Casio RZ-1"), ("Casio-SK1", "Casio SK-1"), ("MFB-512", "MFB-512"), ("Yamaha-MR10", "Yamaha MR-10"), ("Roland-CR-8000", "Roland CR-8000"),
                        ("Micro-Rhythmer-12", "Micro Rhythmer 12"), ("Sequential-Circuits-Drumtraks", "Sequential Circuits Drumtraks"), ("808-mini", "Mini 808")):
        for f in sorted(glob.glob(os.path.join(smpl, mach, "*.ogg"))):
            base = slug(os.path.splitext(os.path.basename(f))[0])
            name = "%s-%s" % (slug(mach), base)
            lab = label_of(base)
            rel = put(f, "drum-machines", slug(mach), name)
            items.append(dict(name=name, file=rel, kind="machine", machine=title, label=lab, tags=[slug(mach), "drum-machine", lab, "one-shot"]))
    return dict(id="drum-machines", title="Vintage drum machines (public domain)", license="Public domain",
                source="https://github.com/oramics/sampled and https://github.com/smpldsnds/drum-machines",
                credit="Samples collected by the oramics/sampled and smpldsnds projects, which state them to be public domain",
                about="CR-78, LM-2, MRK-2, TR-505, Casio RZ-1 and SK-1, MFB-512, Yamaha MR-10, Roland CR-8000, Micro Rhythmer 12, Drumtraks and more.", items=items)


KENNEY = {"impact-sounds": ("impact", "Impacts"), "sci-fi-sounds": ("scifi", "Sci-fi"), "digital-audio": ("digital", "Digital"), "interface-sounds": ("interface", "Interface"),
          "ui-audio": ("ui", "UI"), "rpg-audio": ("rpg", "RPG"), "music-jingles": ("jingle", "Jingles"), "voiceover-pack": ("voice", "Voiceover"),
          "voiceover-pack-fighter": ("voice", "Voiceover fighter")}


def build_kenney(cache):
    root = fetch("Mcamento8/open-game-sfx-index", cache)
    items = []
    for folder, (cat, title) in KENNEY.items():
        for f in sorted(glob.glob(os.path.join(root, "audio", folder, "*.ogg"))):
            base = slug(os.path.splitext(os.path.basename(f))[0])
            name = "%s-%s" % (slug(folder), base)
            rel = put(f, "kenney", folder, name)
            kind = "voice" if cat == "voice" else "sfx"
            items.append(dict(name=name, file=rel, kind=kind, label=cat, tags=["kenney", cat, "sfx" if kind == "sfx" else "voice"]))
    for f in sorted(glob.glob(os.path.join(root, "audio", "oga-footsteps", "*.ogg"))):
        name = "steps-" + slug(os.path.splitext(os.path.basename(f))[0])
        items.append(dict(name=name, file=put(f, "kenney", "footsteps", name), kind="sfx", label="foley", tags=["footsteps", "foley", "sfx"]))
    for f in sorted(glob.glob(os.path.join(root, "audio", "oga-hits-punches", "**", "*.*"), recursive=True)):
        if f.lower().endswith((".wav", ".ogg")):
            name = "hit-" + slug(os.path.splitext(os.path.basename(f))[0])
            items.append(dict(name=name, file=put(f, "kenney", "hits", name), kind="sfx", label="impact", tags=["hits", "punches", "impact", "sfx"]))
    return dict(id="kenney", title="Kenney and OpenGameArt sound effects (CC0)", license="CC0-1.0", source="https://kenney.nl/assets/category:Audio and https://opengameart.org",
                credit="Kenney (kenney.nl); qubodup, TinyWorlds on OpenGameArt. Mirrored via github.com/Mcamento8/open-game-sfx-index. Credit appreciated, not required.",
                about="Impacts, sci-fi, digital blips, UI, RPG sounds, music jingles, spoken voice-over words, footsteps and punches.", items=items)


def build_sfxkit(cache):
    root = fetch("wyzowl/sfx-kit", cache)
    meta = json.load(open(os.path.join(root, "sounds.json")))
    items = []
    for s in meta["sounds"]:
        if s["category"] in {"logo-stings"}:
            continue
        name = "sfx-" + slug(s["id"])
        rel = put(os.path.join(root, s["file"]), "sfx-kit", s["category"], name)
        items.append(dict(name=name, file=rel, kind="sfx", label=s["category"], tags=["sfx-kit", s["category"]] + [t for t in s.get("tags", [])[:5]]))
    return dict(id="sfx-kit", title="SFX kit: whooshes, impacts, risers, foley (CC0)", license="CC0-1.0", source="https://github.com/wyzowl/sfx-kit",
                credit="wyzowl/sfx-kit, original sound effects, CC0", about="Whooshes, swishes, impacts, cinematic hits, booms, risers, shimmers, foley, mechanical sounds, interface and tones.", items=items)


BUILDERS = {"tr808": build_tr808, "drum-machines": build_machines, "kenney": build_kenney, "sfx-kit": build_sfxkit}


def _emb(path_and_item):
    full, it = path_and_item
    try:
        a = asset.load_audio(full)
        x = a.data[: 30 * a.sr]
        it["seconds"] = round(a.duration, 3)
        it["embedding"] = [round(float(v), 3) for v in analysis.embedding(x, a.sr)]
    except Exception as exc:  # noqa: BLE001
        it["seconds"], it["embedding"] = 0.0, [0.0] * 60
        print("embedding failed for", full, exc)
    return it


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="/tmp/sampire-pack-cache")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-embeddings", action="store_true")
    args = ap.parse_args()
    for pid, fn in BUILDERS.items():
        if args.only and pid not in args.only:
            continue
        shutil.rmtree(os.path.join(OUT, pid), ignore_errors=True)
        pack = fn(args.cache)
        base = os.path.join(ROOT, "sampire", "samples")
        jobs = [(os.path.join(base, it["file"]), it) for it in pack["items"]]
        if args.no_embeddings:
            for full, it in jobs:
                try:
                    it["seconds"] = round(sf.info(full).duration, 3)
                except Exception:
                    it["seconds"] = 0.0
                it["embedding"] = [0.0] * 60
        else:
            with Pool(max(os.cpu_count() or 2, 1)) as pool:
                pack["items"] = pool.map(_emb, jobs, chunksize=8)
        for it in pack["items"]:
            it["license"] = pack["license"]
            it["bpm"] = 0
            it["key"] = ""
            it["pack"] = pid
        os.makedirs(os.path.join(OUT, pid), exist_ok=True)
        with open(os.path.join(OUT, pid, "pack.json"), "w", encoding="utf-8") as fh:
            json.dump(pack, fh, indent=0)
        size = sum(os.path.getsize(os.path.join(base, it["file"])) for it in pack["items"])
        print("%-14s %4d files %6.1f MB" % (pid, len(pack["items"]), size / 1e6), flush=True)


if __name__ == "__main__":
    main()
