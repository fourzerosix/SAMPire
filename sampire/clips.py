"""Public domain recordings fetched on demand (adapted from DanEQ's clip library, same sources).

Nothing is bundled. Clips download into ~/.cache/sampire/clips the first time you ask for them. Add your own entries to
~/.config/sampire/clips.json:   {"name": {"url": "https://...", "about": "what it is and why it is free to use"}}"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from ._quiet import cache_dir as _cache
from .config import config_dir

_C = "https://commons.wikimedia.org/wiki/Special:FilePath/"
BUILTIN = {
    "moon": {"url": _C + "Neil_Armstrong_small_step.wav", "about": "Apollo 11, one small step (24 s). NASA, public domain"},
    "infamy": {"url": _C + "Roosevelt_Infamy.ogg", "about": "FDR, 'a date which will live in infamy' (27 s). US government, public domain"},
    "fdr": {"url": _C + "Roosevelt_Pearl_Harbor.ogg", "about": "FDR, full 8 Dec 1941 address (8.7 min). US government, public domain"},
    "jfk": {"url": _C + "JFK_inaugural_address.ogg", "about": "JFK inaugural address, 1961 (14 min). US government, public domain"},
    "cuba": {"url": _C + "John_F_Kennedy_Address_on_the_Buildup_of_Arms_in_Cuba.ogg", "about": "JFK, Cuban Missile Crisis address, 1962 (17.6 min). US government, public domain"},
    "jazzsinger": {"url": _C + "Jolson-WaitAMinute.ogg", "about": "The Jazz Singer (1927), Al Jolson: 'you ain't heard nothin' yet'. Public domain (US)"},
    "barbra": {"url": _C + "Night_of_the_Living_Dead_(1968).webm", "start": 358, "length": 34,
               "about": "Night of the Living Dead (1968): 'They're coming to get you, Barbra!' (34 s). Public domain (no copyright notice). Needs ffmpeg"},
    "farmhouse": {"url": _C + "Night_of_the_Living_Dead_(1968).webm", "start": 1130, "length": 100,
                  "about": "Night of the Living Dead (1968): boarding up the farmhouse (100 s). Public domain. Needs ffmpeg"},
    "fire": {"url": _C + "Night_of_the_Living_Dead_(1968).webm", "start": 1485, "length": 30,
             "about": "Night of the Living Dead (1968): 'They're afraid of fire.' (30 s). Public domain. Needs ffmpeg"},
}


class ClipError(RuntimeError):
    pass


def cache_dir() -> Path:
    return Path(_cache()) / "clips"


def library() -> dict:
    lib = dict(BUILTIN)
    try:
        lib.update(json.loads((config_dir() / "clips.json").read_text()))
    except (OSError, ValueError):
        pass
    return lib


def describe() -> str:
    lib = library()
    return "\n".join("%-12s %s" % (n, v.get("about", "")) for n, v in sorted(lib.items()))


def slice_audio(url: str, dest: Path, start: float, length: float) -> Path:
    if not shutil.which("ffmpeg"):
        raise ClipError("this clip is cut out of a full film and needs ffmpeg (install it, or use another clip)")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part.wav")
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(length), "-i", url, "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(tmp)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ClipError("could not cut the clip: %s" % exc)
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 1000:
        raise ClipError("ffmpeg could not read the clip (no network, or the file moved): " + (r.stderr.strip()[-200:] or "unknown error"))
    tmp.replace(dest)
    return dest


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "SAMPire (+https://github.com/fourzerosix/SAMPire)"})
    part = dest.with_suffix(dest.suffix + ".part")
    try:
        with urllib.request.urlopen(req, timeout=30) as r, open(part, "wb") as f:
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                f.write(chunk)
        part.replace(dest)
    except (OSError, ValueError) as exc:
        raise ClipError("download failed for %s: %s" % (url, exc))
    return dest


def resolve(spec: str) -> str:
    """A local path for a clip name, URL or file path (downloads and caches when needed)."""
    if os.path.exists(spec):
        return spec
    lib = library()
    url = lib[spec]["url"] if spec in lib else (spec if spec.startswith(("http://", "https://")) else None)
    if url is None:
        raise ClipError("unknown clip %r. Try --list-clips, a file path or a URL." % spec)
    entry = lib.get(spec, {})
    if "start" in entry:
        dest = cache_dir() / ("%s.wav" % spec)
        return str(dest if dest.exists() else slice_audio(url, dest, float(entry["start"]), float(entry.get("length", 30))))
    name = os.path.basename(urllib.parse.urlparse(url).path) or "clip"
    dest = cache_dir() / (("%s-%s" % (spec, name)) if spec in lib else name)
    return str(dest if dest.exists() else download(url, dest))
