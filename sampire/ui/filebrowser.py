"""The file browser: a DanEQ-style modal for choosing audio files. Pure logic here; drawing is in views.py, keys and mouse in app.py.

Directories first, then audio files; type to filter; Backspace goes up a level; Enter opens a folder or loads a file; Tab previews the
highlighted sound through the engine; `a` style loading onto a pad is a mode (load as the source, or put on the selected pad)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from ..library import AUDIO_EXT

SUPPORTED = AUDIO_EXT + (".zip",)


class Entry:
    __slots__ = ("name", "path", "is_dir", "size", "kind")

    def __init__(self, name: str, path: str, is_dir: bool, size: int = 0, kind: str = "file"):
        self.name, self.path, self.is_dir, self.size, self.kind = name, path, is_dir, size, kind


class FileBrowser:
    def __init__(self, start: str = "", mode: str = "source"):
        self.mode = mode                      # "source": load as the working sound; "pad": put it on the selected pad
        self.show_hidden = False
        self.filter = ""
        self.sel = 0
        self.scroll = 0
        self.cwd = ""
        self.entries: List[Entry] = []
        self.error = ""
        self.preview_name = ""
        self.cd(start or os.getcwd())

    # ------------------------------------------------------------------ navigation
    def places(self) -> List[tuple]:
        home = str(Path.home())
        cand = [("Home", home), ("Music", os.path.join(home, "Music")), ("Downloads", os.path.join(home, "Downloads")), ("Desktop", os.path.join(home, "Desktop")),
                ("Documents", os.path.join(home, "Documents")), ("Current", os.getcwd()), ("Samples", str(Path(__file__).resolve().parents[1] / "samples")), ("Root", "/")]
        return [(n, p) for n, p in cand if os.path.isdir(p)]

    def cd(self, path: str) -> None:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(path):
            path = os.path.dirname(path) or "/"
        try:
            names = os.listdir(path)
        except OSError as exc:
            self.error = "cannot read %s: %s" % (path, exc.strerror or exc)
            return
        self.error = ""
        self.cwd = path
        self.filter = ""
        dirs, files = [], []
        for n in names:
            if n.startswith(".") and not self.show_hidden:
                continue
            full = os.path.join(path, n)
            try:
                if os.path.isdir(full):
                    dirs.append(Entry(n + "/", full, True))
                elif n.lower().endswith(SUPPORTED):
                    files.append(Entry(n, full, False, os.path.getsize(full), "zip" if n.lower().endswith(".zip") else "audio"))
            except OSError:
                continue
        dirs.sort(key=lambda e: e.name.lower())
        files.sort(key=lambda e: e.name.lower())
        self._all = ([Entry("../", os.path.dirname(path), True)] if path != "/" else []) + dirs + files
        self.entries = list(self._all)
        self.sel = self.scroll = 0

    def up(self) -> None:
        old = os.path.basename(self.cwd)
        self.cd(os.path.dirname(self.cwd))
        for i, e in enumerate(self.entries):
            if e.name.rstrip("/") == old:
                self.sel = i
                break

    def set_filter(self, text: str) -> None:
        self.filter = text
        low = text.lower()
        self.entries = [e for e in self._all if not low or low in e.name.lower() or e.name == "../"]
        self.sel = min(self.sel, max(len(self.entries) - 1, 0))

    def current(self) -> Optional[Entry]:
        return self.entries[self.sel] if 0 <= self.sel < len(self.entries) else None

    def move(self, d: int) -> None:
        if self.entries:
            self.sel = max(0, min(len(self.entries) - 1, self.sel + d))

    def toggle_hidden(self) -> None:
        self.show_hidden = not self.show_hidden
        self.cd(self.cwd)

    def enter(self):
        """Open a folder (returns None) or return the chosen file's path."""
        e = self.current()
        if e is None:
            return None
        if e.is_dir:
            self.cd(e.path)
            return None
        return e.path
