"""The onboard sound collection: listing, lookup and library registration.

Everything lives in sampire/samples (package data):
  loops/ songs/ voices/ textures/ oneshots/   the SAMPire originals (CC0, made by code) listed in manifest.json
  machines/                                   synthesized drum machine kits (CC0, made by code)
  packs/<id>/pack.json                        public-domain and CC0 packs gathered from GitHub (see docs/SOUND_PACKS.md)
  <any other folder>/                         your own sounds, for example wydeeyed-records/ (shown under its own name)"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from .library import AUDIO_EXT

DEFAULT = "funk-break-102"
KINDS = ["loop", "song", "voice", "texture", "oneshot", "machine", "sfx"]
RESERVED = {"loops", "songs", "voices", "textures", "oneshots", "packs", "machines"}
PRETTY = {"wydeeyed-records": "WydeEyed Records"}


def samples_dir() -> Path:
    return Path(__file__).resolve().parent / "samples"


def _load(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def pretty(folder: str) -> str:
    return PRETTY.get(folder.lower()) or " ".join(w.capitalize() for w in re.split(r"[-_ ]+", folder) if w)


_cache: Dict[str, object] = {}


def packs() -> List[dict]:
    """Metadata of every bundled pack: id, title, license, source, credit, about, count."""
    if "packs" not in _cache:
        out = []
        for pj in sorted((samples_dir() / "packs").glob("*/pack.json")):
            d = _load(pj)
            if d:
                out.append({**{k: v for k, v in d.items() if k != "items"}, "count": len(d.get("items", []))})
        for pj in sorted((samples_dir() / "machines").glob("pack.json")):
            d = _load(pj)
            if d:
                out.append({**{k: v for k, v in d.items() if k != "items"}, "count": len(d.get("items", []))})
        _cache["packs"] = out
    return _cache["packs"]  # type: ignore[return-value]


def manifest() -> List[dict]:
    """The SAMPire originals plus every item of every pack."""
    if "manifest" not in _cache:
        es = list(_load(samples_dir() / "manifest.json") or [])
        for pj in list(sorted((samples_dir() / "packs").glob("*/pack.json"))) + list((samples_dir() / "machines").glob("pack.json")):
            d = _load(pj)
            if d:
                for it in d.get("items", []):
                    it.setdefault("about", d.get("title", ""))
                    es.append(it)
        _cache["manifest"] = es
    return _cache["manifest"]  # type: ignore[return-value]


def extra_files() -> List[Path]:
    """Audio you added under samples/ in folders SAMPire does not own (an album, your own loops)."""
    out = []
    root = samples_dir()
    for p in sorted(root.iterdir()) if root.exists() else []:
        if p.is_dir() and p.name.lower() not in RESERVED:
            out += [f for f in sorted(p.rglob("*")) if f.suffix.lower() in AUDIO_EXT]
    return out


def extras() -> List[dict]:
    es = []
    for p in extra_files():
        rel = str(p.relative_to(samples_dir()))
        folder = rel.split(os.sep)[0]
        es.append(dict(name=p.stem, file=rel, kind="album", group=pretty(folder), seconds=0.0, bpm=0, key="", label="",
                       about="From %s." % pretty(folder), license="see the artist", tags=[slug(folder), "album"]))
    return es


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def entries(kind: Optional[str] = None) -> List[dict]:
    es = manifest() + extras()
    return [e for e in es if kind is None or e["kind"] == kind]


def groups() -> Dict[str, List[dict]]:
    """Your own folders (for example 'WydeEyed Records') -> their files."""
    out: Dict[str, List[dict]] = {}
    for e in extras():
        out.setdefault(e["group"], []).append(e)
    return out


def machines() -> Dict[str, List[dict]]:
    """Drum machine name -> its one-shots."""
    out: Dict[str, List[dict]] = {}
    for e in entries("machine"):
        out.setdefault(e.get("machine", "?"), []).append(e)
    return dict(sorted(out.items()))


def sfx_categories() -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    for e in entries("sfx"):
        out.setdefault(e.get("label") or "misc", []).append(e)
    return dict(sorted(out.items()))


def find(name: str) -> Optional[dict]:
    es = entries()
    for e in es:
        if e["name"] == name or e["file"] == name:
            return e
    low = name.lower()
    hits = [e for e in es if low in e["name"].lower()]
    return hits[0] if len(hits) == 1 else None


def path(name: str) -> Optional[str]:
    e = find(name)
    return str(samples_dir() / e["file"]) if e else None


def describe(which: Optional[str] = None) -> str:
    """A listing for `sampire --samples`. With a name: the items of that pack, machine, kind or folder."""
    rows = []
    if which:
        low = which.lower()
        es = [e for e in entries() if low in (e["kind"], e.get("pack", ""), slug(e.get("machine", "")), slug(e.get("group", "")), (e.get("label") or "").lower())]
        for e in es:
            rows.append("  %-34s %5.1fs  %s" % (e["name"], e.get("seconds", 0), e.get("about", "")[:60]))
        return "\n".join(rows) if rows else "nothing matches %r (try: loop song voice texture oneshot machine sfx, a pack id or a machine name)" % which
    for kind in ("loop", "song", "voice", "texture", "oneshot"):
        base = [e for e in entries(kind) if not e.get("pack")]
        if base:
            rows.append(kind.upper())
            for e in base:
                rows.append("  %-24s %5.1fs %4s bpm  %-9s %s" % (e["name"], e.get("seconds", 0), e["bpm"] or "-", e.get("key", ""), e.get("about", "")[:60]))
    rows.append("")
    rows.append("PACKS  (sampire --samples PACKID lists the files)")
    for p in packs():
        rows.append("  %-16s %5d files  %-14s %s" % (p["id"], p["count"], p["license"], p["title"]))
    rows.append("")
    rows.append("DRUM MACHINES  (sampire --samples tr808, or a machine name)")
    for m, es in machines().items():
        rows.append("  %-34s %3d sounds" % (m, len(es)))
    for g, es in groups().items():
        rows.append("YOUR FOLDER  %s: %d files" % (g, len(es)))
    return "\n".join(rows)


def register_in_library(lib) -> int:
    """Index the whole collection into the user's library (tagged 'onboard'). Manifest items carry exact metadata and a
    precomputed similarity embedding, so this takes a moment and needs no analysis. Your own folders get the normal scan."""
    from .library import parse_filename_meta

    n = 0
    for e in manifest():
        full = os.path.abspath(str(samples_dir() / e["file"]))
        if not os.path.exists(full):
            continue
        tags = set(parse_filename_meta(e["name"])["tags"]) | set(e.get("tags", [])) | {"onboard", e["kind"]}
        if e["kind"] == "song":
            tags.add("public-domain")
        label = e.get("label", "") if e["kind"] in ("machine", "oneshot") else ""
        if e["kind"] == "oneshot" and not label:
            label = e["name"].split("-")[0]
        emb = np.array(e.get("embedding") or [0.0] * 60, dtype=np.float32)
        lib.add_known(full, e["name"], float(e.get("seconds", 0)), float(e.get("bpm") or 0), e.get("key", ""), label, tags, emb, commit=False)
        n += 1
    lib.db.commit()
    root = samples_dir()
    for p in sorted(root.iterdir()) if root.exists() else []:
        if p.is_dir() and p.name.lower() not in RESERVED and any(f.suffix.lower() in AUDIO_EXT for f in p.rglob("*")):
            lib.scan([str(p)], extra_tags=["onboard", "album", slug(p.name)])
    return n
