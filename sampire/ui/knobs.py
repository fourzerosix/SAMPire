"""Knobs: the model (what a knob edits, its range, how it reads) and the braille dial drawing, in the style of DanEQ's effect rack."""

from __future__ import annotations

import curses
from typing import Callable, List, Optional

import numpy as np

from . import braille
from .widgets import Ctx

START_DEG, SWEEP_DEG = 135.0, 270.0


class Knob:
    def __init__(self, label: str, get: Callable, set_: Callable, lo: float = 0.0, hi: float = 1.0, log: bool = False, fmt: str = "%.2f",
                 options: Optional[List[str]] = None, default=None, scale: float = 1.0, unit: str = "", integer: bool = False):
        self.label, self.get, self.set_ = label, get, set_
        self.lo, self.hi, self.log, self.fmt = lo, hi, log, fmt
        self.options, self.default, self.scale, self.unit, self.integer = options, default, scale, unit, integer

    # value <-> 0..1
    def norm(self) -> float:
        v = self.get()
        if self.options:
            try:
                return self.options.index(v) / max(len(self.options) - 1, 1)
            except ValueError:
                return 0.0
        v = float(v)
        if self.log:
            return float(np.clip(np.log(max(v, self.lo) / self.lo) / np.log(self.hi / self.lo), 0, 1))
        return float(np.clip((v - self.lo) / (self.hi - self.lo), 0, 1))

    def set_norm(self, x: float) -> None:
        x = float(np.clip(x, 0.0, 1.0))
        if self.options:
            self.set_(self.options[int(round(x * (len(self.options) - 1)))])
            return
        v = self.lo * (self.hi / self.lo) ** x if self.log else self.lo + (self.hi - self.lo) * x
        self.set_(int(round(v)) if self.integer else v)

    def nudge(self, steps: float, fine: bool = False) -> None:
        if self.options:
            i = self.options.index(self.get()) if self.get() in self.options else 0
            self.set_(self.options[int(np.clip(i + (1 if steps > 0 else -1), 0, len(self.options) - 1))])
            return
        if self.integer:
            span = self.hi - self.lo
            v = float(self.get()) + (1 if steps > 0 else -1) * max(span / 40.0, 1.0)
            self.set_(int(np.clip(round(v), self.lo, self.hi)))
            return
        self.set_norm(self.norm() + steps * (0.004 if fine else 0.02))

    def reset(self) -> None:
        if self.default is not None:
            self.set_(self.default)

    def text(self) -> str:
        v = self.get()
        if self.options:
            return str(v) if v != "" else "off"
        return (self.fmt % (float(v) * self.scale)) + self.unit


def draw_knob(c: Ctx, y: int, x: int, w: int, knob: Knob, selected: bool, hit_data=None) -> None:
    """A braille dial (4 x 2 cells) with its label above and value below. w >= 8."""
    k = c.c
    v = knob.norm()
    cv = braille.Canvas(4, 2)
    cx = cy = 3.5
    cv.arc(cx, cy, 3.4, START_DEG, START_DEG + SWEEP_DEG)                 # the track
    ring = cv.rows()
    cv2 = braille.Canvas(4, 2)
    if v > 0.005:
        cv2.arc(cx, cy, 3.4, START_DEG, START_DEG + SWEEP_DEG * v)         # the part you have turned
    a = np.radians(START_DEG + SWEEP_DEG * v)
    cv2.line(cx, cy, cx + 2.6 * np.cos(a), cy + 2.6 * np.sin(a))           # the pointer
    arc = cv2.rows()
    dx = x + (w - 4) // 2
    label = knob.label[: w - 1]
    c.put(y, x + (w - len(label)) // 2, label, k.accent if selected else k.dim)
    for r in range(2):
        c.put(y + 1 + r, dx, ring[r], k.dim)
        for i, ch in enumerate(arc[r]):
            if ch != chr(0x2800):
                c.put(y + 1 + r, dx + i, ch, (k.accent if selected else k.curve))
    t = knob.text()[: w - 1]
    c.put(y + 3, x + (w - len(t)) // 2, t, (k.accent | curses.A_BOLD) if selected else k.text)
    c.hit("knob", y, x, 4, w, hit_data)
