"""Color pairs for the interface (same model as DanEQ: theme gradient, optional painted background) plus solid fills
for pads, sequencer steps and faders."""

from __future__ import annotations

import curses
from typing import Dict, Tuple

from .themes import STEPS, THEMES, blend, gradient, idx_to_rgb, rgb_to_256

GRAD_8 = [2, 2, 3, 3, 1, 1, 5, 5]
LABEL_POS = {"kick": 0.12, "bass": 0.06, "tom": 0.28, "snare": 0.5, "perc": 0.62, "loop": 0.38, "tone": 0.72, "hat": 0.86,
             "open_hat": 0.94, "vocal": 0.8, "voice": 0.8}


class Colors:
    def __init__(self, theme: str = "sampire", use_bg: bool = True):
        curses.start_color()
        try:
            curses.use_default_colors()
            self.default_bg = -1
        except curses.error:
            self.default_bg = curses.COLOR_BLACK
        self.rich = curses.COLORS >= 256
        self.theme = "sampire"
        self.use_bg = bool(use_bg)
        self._fills: Dict[Tuple[int, int], int] = {}
        self._next = 100
        self.set_theme(theme)

    # ------------------------------------------------------------------ theme
    def _bg_index(self, th) -> int:
        if not (self.use_bg and "bg" in th):
            return self.default_bg
        if not self.rich:
            return curses.COLOR_BLACK if curses.COLORS > 0 else self.default_bg
        r, g, b = th["bg"]
        try:
            if curses.can_change_color():
                curses.init_color(233, int(r * 1000 / 255), int(g * 1000 / 255), int(b * 1000 / 255))
                return 233
        except curses.error:
            pass
        return rgb_to_256(r, g, b)

    def _pair(self, n: int, fg_rich: int, fg_basic: int, extra: int = 0) -> int:
        curses.init_pair(n, fg_rich if self.rich else fg_basic, self.bg)
        return curses.color_pair(n) | (0 if self.rich else extra)

    def set_use_bg(self, flag: bool) -> None:
        self.use_bg = bool(flag)
        self.set_theme(self.theme)

    def set_theme(self, name: str) -> None:
        self.theme = name if name in THEMES else "sampire"
        th = THEMES[self.theme]
        self.th = th
        self.bg = self._bg_index(th)
        c = lambda key, dflt: rgb_to_256(*th.get(key, dflt))
        border, text, title = c("border", (120, 120, 120)), c("text", (230, 230, 230)), c("title", th["accent"])
        self.border = self._pair(60, border, 7, curses.A_DIM)
        self.title = self._pair(61, title, 6) | curses.A_BOLD
        self.dim = self._pair(63, 241, 7, curses.A_DIM)
        self.ok = self._pair(64, 46, 2)
        self.warn = self._pair(65, 196, 1) | curses.A_BOLD
        self.text = self._pair(67, text, 7)
        self.screen = self._pair(68, text, 7) if self.bg != self.default_bg else curses.color_pair(0)
        idx = gradient(th["a"], STEPS) if self.rich else GRAD_8
        self.grad_idx = idx
        self.grad = []
        for i, col in enumerate(idx):
            curses.init_pair(i + 1, col, self.bg)
            self.grad.append(curses.color_pair(i + 1))
        curses.init_pair(62, rgb_to_256(*th["accent"]) if self.rich else 5, self.bg)
        curses.init_pair(66, rgb_to_256(*th["curve"]) if self.rich else 6, self.bg)
        self.accent = curses.color_pair(62) | curses.A_BOLD
        self.curve = curses.color_pair(66) | curses.A_BOLD
        self.accent_idx = rgb_to_256(*th["accent"]) if self.rich else 5
        self._fills.clear()
        self._next = 100

    def at(self, frac: float) -> int:
        frac = min(max(frac, 0.0), 1.0)
        return self.grad[int(frac * (len(self.grad) - 1) + 0.5)]

    def idx_at(self, frac: float) -> int:
        frac = min(max(frac, 0.0), 1.0)
        return self.grad_idx[int(frac * (len(self.grad_idx) - 1) + 0.5)]

    # ------------------------------------------------------------------ solid fills (background colored cells)
    def fill(self, bg_idx: int, fg_idx: int = -2) -> int:
        """Attribute that paints a cell with `bg_idx`; text on it gets a readable foreground."""
        if not self.rich:
            return curses.A_REVERSE
        if fg_idx == -2:
            r, g, b = idx_to_rgb(bg_idx)
            fg_idx = 16 if (0.299 * r + 0.587 * g + 0.114 * b) > 135 else 231
        key = (bg_idx, fg_idx)
        n = self._fills.get(key)
        if n is None:
            if self._next >= min(curses.COLOR_PAIRS - 1, 4000):
                self._next = 100
                self._fills.clear()
            n = self._next
            self._next += 1
            try:
                curses.init_pair(n, fg_idx, bg_idx)
            except curses.error:
                return curses.A_REVERSE
            self._fills[key] = n
        return curses.color_pair(n)

    def label_idx(self, label: str) -> int:
        return self.idx_at(LABEL_POS.get(label, 0.5))

    def lit(self, idx: int, f: float) -> int:
        """Palette index blended toward white by f (0..1): pad flash and step highlights."""
        if f <= 0.01:
            return idx
        return rgb_to_256(*blend(idx_to_rgb(idx), (255, 255, 255), min(f, 1.0)))

    def shade(self, idx: int, f: float) -> int:
        """Palette index darkened by f (0..1)."""
        if f <= 0.01:
            return idx
        return rgb_to_256(*blend(idx_to_rgb(idx), (0, 0, 0), min(f, 1.0)))
