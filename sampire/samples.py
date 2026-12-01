"""The onboard sample set: listing, lookup, and loading helpers. Files live in sampire/samples (package data)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional

from .library import AUDIO_EXT

DEFAULT = "funk-break-102"
KINDS = ["loop", "song", "voice", "texture", "oneshot"]


def samples_dir() -> Path:
    return Path(__file__).resolve().parent / "samples"


def manifest() -> List[dict]:
    try:
        with open(samples_dir() / "manifest.json", "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []


def extra_files() -> List[Path]:
    """Audio files dropped into samples/ that are not in the manifest (for example the Wydeeye Records album)."""
    known = {e["file"] for e in manifest()}
    out = []
    root = samples_dir()
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() in AUDIO_EXT and str(p.relative_to(root)) not in known:
            out.append(p)
    return out


def entries(kind: Optional[str] = None) -> List[dict]:
    es = list(manifest())
    for p in extra_files():
        rel = str(p.relative_to(samples_dir()))
        es.append(dict(name=p.stem, file=rel, kind="album" if "wydeeye" in rel.lower() else "extra", seconds=0.0, bpm=0, key="",
                       about="Added by you (%s)." % p.parent.name, license="see the artist"))
    return [e for e in es if kind is None or e["kind"] == kind]


def find(name: str) -> Optional[dict]:
    for e in entries():
        if e["name"] == name or e["file"] == name:
            return e
    low = name.lower()
    hits = [e for e in entries() if low in e["name"].lower()]
    return hits[0] if len(hits) == 1 else None


def path(name: str) -> Optional[str]:
    e = find(name)
    return str(samples_dir() / e["file"]) if e else None


def describe() -> str:
    rows = []
    for kind in KINDS + ["album", "extra"]:
        es = entries(kind)
        if not es:
            continue
        rows.append("%s" % kind.upper())
        for e in es:
            rows.append("  %-24s %5.1fs %4s bpm  %-9s %s" % (e["name"], e.get("seconds", 0), e["bpm"] or "-", e.get("key", ""), e.get("about", "")[:70]))
    return "\n".join(rows) if rows else "no onboard samples found"


def register_in_library(lib) -> int:
    """Index the onboard set into the user's library (tagged 'onboard'). The manifest carries exact tempo, key and a
    precomputed similarity embedding, so this takes milliseconds and needs no analysis."""
    import numpy as np

    from .library import parse_filename_meta

    n = 0
    for e in manifest():
        full = os.path.abspath(str(samples_dir() / e["file"]))
        tags = set(parse_filename_meta(e["name"])["tags"]) | {"onboard", e["kind"]}
        if e["kind"] == "song":
            tags.add("public-domain")
        label = e["name"].split("-")[0] if e["kind"] == "oneshot" else ""
        emb = np.array(e.get("embedding") or [0.0] * 60, dtype=np.float32)
        lib.add_known(full, e["name"], float(e.get("seconds", 0)), float(e.get("bpm") or 0), e.get("key", ""), label, tags, emb)
        n += 1
    extra = extra_files()
    if extra:                                   # files you added (an album, your own loops) get the normal analysis
        lib.scan([str(samples_dir() / "wydeeye-records")], extra_tags=["onboard", "album"]) if (samples_dir() / "wydeeye-records").exists() else None
    return n
