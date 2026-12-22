"""Drawing primitives shared by every workspace: boxes, solid fills, faders, meters, run-length text."""

from __future__ import annotations

import curses
from typing import List, Optional, Tuple

import numpy as np

BLOCKS = " ▁▂▃▄▅▆▇█"

# mixer fader taper: (position 0..1, dB). 0 dB sits about three quarters of the way up, like a console.
TAPER = [(0.0, -60.0), (0.16, -40.0), (0.36, -20.0), (0.54, -10.0), (0.76, 0.0), (1.0, 6.0)]


def db_to_pos(db: float) -> float:
    db = max(min(db, TAPER[-1][1]), TAPER[0][1])
    for (p0, d0), (p1, d1) in zip(TAPER[:-1], TAPER[1:]):
        if db <= d1:
            return p0 + (p1 - p0) * (db - d0) / (d1 - d0)
    return 1.0


def pos_to_db(pos: float) -> float:
    pos = min(max(pos, 0.0), 1.0)
    for (p0, d0), (p1, d1) in zip(TAPER[:-1], TAPER[1:]):
        if pos <= p1:
            return d0 + (d1 - d0) * (pos - p0) / (p1 - p0)
    return TAPER[-1][1]


def lin_to_db(v: float) -> float:
    return -60.0 if v <= 0.001 else max(20.0 * float(np.log10(v)), -60.0)


def db_to_lin(db: float) -> float:
    return 0.0 if db <= -59.5 else 10.0 ** (db / 20.0)


class Ctx:
    """One frame's drawing context. Also collects click targets and draggable borders for the mouse."""

    def __init__(self, scr, app, colors):
        self.s, self.app, self.c = scr, app, colors
        self.H, self.W = scr.getmaxyx()
        self.hits: List[tuple] = []          # (kind, y, x, h, w, data)
        self.borders: List[tuple] = []       # (orientation, pos, a0, a1, key, origin, extent)

    # ------------------------------------------------------------------ text
    def put(self, y: int, x: int, s: str, attr: int = 0) -> None:
        if y < 0 or y >= self.H or x >= self.W or not s:
            return
        if x < 0:
            s, x = s[-x:], 0
        s = s[: self.W - x]
        if y == self.H - 1 and x + len(s) >= self.W:
            s = s[: self.W - x - 1]
        if not s:
            return
        try:
            self.s.addstr(y, x, s, attr)
        except curses.error:
            pass

    def runs(self, y: int, x: int, parts: List[Tuple[str, int]]) -> None:
        """Draw consecutive (text, attr) parts, merging neighbours with the same attribute into one write."""
        cur_t, cur_a, cx = "", None, x
        for t, a in parts:
            if a == cur_a:
                cur_t += t
                continue
            if cur_t:
                self.put(y, cx, cur_t, cur_a or 0)
            cx += len(cur_t)
            cur_t, cur_a = t, a
        if cur_t:
            self.put(y, cx, cur_t, cur_a or 0)

    def fill(self, y: int, x: int, h: int, w: int, attr: int, ch: str = " ") -> None:
        if w <= 0:
            return
        line = ch * w
        for r in range(h):
            self.put(y + r, x, line, attr)

    def center(self, y: int, x: int, w: int, text: str, attr: int = 0) -> None:
        text = text[:w]
        self.put(y, x + (w - len(text)) // 2, text, attr)

    # ------------------------------------------------------------------ frames
    def box(self, y: int, x: int, h: int, w: int, title: str = "", right: str = "", active: bool = False) -> None:
        if h < 3 or w < 6:
            return
        b = self.c.border
        t = self.c.title
        self.put(y, x, "╭" + "─" * (w - 2) + "╮", b)
        for r in range(1, h - 1):
            self.put(y + r, x, "│", b)
            self.put(y + r, x + w - 1, "│", b)
        self.put(y + h - 1, x, "╰" + "─" * (w - 2) + "╯", b)
        if title:
            title = title[: max(w - 8, 1)]
            self.put(y, x + 2, "┤", b)
            self.put(y, x + 3, title, (self.c.accent if active else t))
            self.put(y, x + 3 + len(title), "├", b)
        if right and w > len(title) + len(right) + 10:
            rx = x + w - 3 - len(right)
            self.put(y, rx - 1, "┤", b)
            self.put(y, rx, right, self.c.text)
            self.put(y, rx + len(right), "├", b)

    def hit(self, kind: str, y: int, x: int, h: int, w: int, data=None) -> None:
        self.hits.append((kind, y, x, h, w, data))

    def border(self, orient: str, pos: int, a0: int, a1: int, key: str, origin: int, extent: int) -> None:
        self.borders.append((orient, pos, a0, a1, key, origin, extent))

    # ------------------------------------------------------------------ meters and faders
    def vmeter(self, y: int, x: int, h: int, level: float, width: int = 1) -> None:
        """Vertical level bar. level 0..1 (linear amplitude); drawn in dB so it reads like a console meter."""
        db = lin_to_db(level)
        frac = max(min((db + 54.0) / 54.0, 1.0), 0.0)
        eighths = int(round(frac * h * 8))
        for r in range(h):
            row_from_bottom = h - 1 - r
            fill = min(max(eighths - row_from_bottom * 8, 0), 8)
            pos = (row_from_bottom + 0.5) / h
            attr = self.c.at(0.15 + 0.85 * pos) if fill else self.c.dim
            if fill:
                self.put(y + r, x, BLOCKS[fill] * width, attr)

    def fader(self, y: int, x: int, h: int, pos: float, selected: bool = False, active: bool = True, width: int = 3) -> int:
        """Vertical fader `width` columns wide with a solid two-row knob. Returns the knob's top row."""
        width = max(int(width), 3)
        pos = min(max(pos, 0.0), 1.0)
        knob = int(round((1.0 - pos) * (h - 2)))
        mid = x + width // 2
        for r in range(h):
            below = r > knob + 1
            self.put(y + r, mid, "┃" if below else "│", self.c.at(0.25 + 0.7 * pos) if (below and active) else self.c.dim)
        for p, _ in TAPER:
            r = int(round((1.0 - p) * (h - 1)))
            self.put(y + r, x, "┈", self.c.dim)
            self.put(y + r, x + width - 1, "┈", self.c.dim)
        zr = int(round((1.0 - db_to_pos(0.0)) * (h - 1)))
        self.put(y + zr, x, "▬", self.c.accent)
        self.put(y + zr, x + width - 1, "▬", self.c.accent)
        attr = (self.c.accent if selected else self.c.at(0.4 + 0.6 * pos)) if active else self.c.dim
        cap = "▐" + "█" * (width - 2) + "▌"
        self.put(y + knob, x, cap, attr)
        self.put(y + knob + 1, x, cap, attr)
        return y + knob

    def pan_bar(self, y: int, x: int, w: int, pan: float, attr: int) -> None:
        """A horizontal pan indicator: |--●--| scaled to w."""
        w = max(w, 5)
        pos = int(round((min(max(pan, -1.0), 1.0) + 1.0) / 2.0 * (w - 1)))
        s = "".join("●" if i == pos else ("┼" if i == (w - 1) // 2 else "─") for i in range(w))
        self.put(y, x, s, attr)


def short(s: str, n: int) -> str:
    return s if len(s) <= n else s[: max(n - 1, 1)] + "…"
