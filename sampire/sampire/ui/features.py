"""Features added in 0.4, as a mixin for App: transport helpers (metronome, count-in, tap tempo), the file browser, the Tweak room's knob
model, per-pad insert effects with a live parametric EQ, and drum machine presets. No curses drawing here (views.py draws)."""

from __future__ import annotations

import curses
import os
import time
from typing import List, Optional

import numpy as np

from .. import asset as assetmod
from .. import fx as fxmod
from .. import machines, samples
from ..config import PADS_PER_BANK, save_config
from .filebrowser import FileBrowser
from .knobs import Knob

INSERT_DEFAULT_MIX = {"delay": 0.3, "reverb": 0.25, "chorus": 0.5, "flanger": 0.5, "phaser": 0.5, "ringmod": 0.4, "tape": 1.0}
MAX_INSERTS = 4
EQ_RANGES = {1: (30.0, 400.0), 2: (100.0, 2000.0), 3: (500.0, 8000.0), 4: (2000.0, 18000.0)}


def fx_range(typ: str, key: str, dflt) -> dict:
    """Sensible knob range, format and scale for an effect parameter."""
    k = key.lower()
    if key == "kind":
        return dict(options=["lp", "hp", "bp", "notch"])
    if isinstance(dflt, str):
        return dict(options=[dflt])
    if k.endswith("_db") or k in ("makeup_db", "knee_db"):
        return dict(lo=-18.0 if "makeup" not in k and "knee" not in k else 0.0, hi=18.0 if "makeup" not in k and "knee" not in k else 24.0, fmt="%+.1f", unit=" dB")
    if k == "threshold_db":
        return dict(lo=-60.0, hi=0.0, fmt="%.0f", unit=" dB")
    if k.endswith("_hz") or k in ("cutoff", "freq", "tone_hz", "damp_hz", "center_hz"):
        return dict(lo=20.0, hi=20000.0, log=True, fmt="%.0f", unit=" Hz")
    if k.endswith("_q") or k == "q":
        return dict(lo=0.3, hi=8.0, log=True, fmt="%.2f")
    if k in ("time_s",):
        return dict(lo=0.02, hi=1.5, fmt="%.0f", scale=1000.0, unit=" ms")
    if k in ("attack_ms", "release_ms"):
        return dict(lo=1.0, hi=500.0, log=True, fmt="%.0f", unit=" ms")
    if k in ("depth_ms", "base_ms"):
        return dict(lo=0.5, hi=30.0, fmt="%.1f", unit=" ms")
    if k == "ratio":
        return dict(lo=1.0, hi=20.0, log=True, fmt="%.1f", unit=":1")
    if k == "rate":
        return dict(lo=0.05, hi=8.0, log=True, fmt="%.2f", unit=" Hz")
    if k == "bits":
        return dict(lo=3, hi=16, fmt="%d", integer=True)
    if k == "downsample":
        return dict(lo=1, hi=16, fmt="%d", integer=True)
    if k == "stages":
        return dict(lo=1, hi=8, fmt="%d", integer=True)
    if k == "seed":
        return dict(lo=0, hi=99, fmt="%d", integer=True)
    return dict(lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%")


class FeaturesMixin:
    # ------------------------------------------------------------------ setup
    def init_features(self) -> None:
        self.fb: Optional[FileBrowser] = None
        self.kn_sel = 0
        self.ins_sel = 0
        self.auto_audition = True
        self.loop_preview = False
        self._edit_t = 0.0
        self._edit_pending = False
        self._chk_t = 0.0
        self._taps: List[float] = []
        self.eq_band = 0
        self.count_in_bars = int(self.cfg.get("count_in_bars", 0))
        self.eng.metronome = bool(self.cfg.get("metronome", False))
        if self.pr.migration_note:
            self.say(self.pr.migration_note)

    # ------------------------------------------------------------------ transport: play, metronome, count-in, tap tempo
    @property
    def count_beats(self) -> int:
        return self.count_in_bars * max(int(self.pr.pattern.beats_per_bar), 1)

    def toggle_play(self) -> None:
        e = self.eng
        if e.playing or e._counting > 0:
            e.stop()
        elif self.count_in_bars and (e.rec_arm or self.master_recording):
            e.count_in(self.count_beats, play=True, record=False)
        else:
            e.play()

    def toggle_metronome(self) -> None:
        self.eng.set_metronome(not self.eng.metronome)
        self.cfg["metronome"] = bool(self.eng.metronome)
        self.say("metronome %s (heard in the output only, never recorded)" % ("on" if self.eng.metronome else "off"))

    def cycle_count_in(self) -> None:
        self.count_in_bars = (self.count_in_bars + 1) % 3
        self.cfg["count_in_bars"] = self.count_in_bars
        self.say("count-in: %s" % ("off" if not self.count_in_bars else "%d bar%s (%d beats) before recording" % (self.count_in_bars, "" if self.count_in_bars == 1 else "s", self.count_beats)))

    def set_tempo(self, bpm: float) -> None:
        self.pr.bpm = float(np.clip(bpm, 20, 400))
        self.eng.set_bpm(self.pr.bpm)

    def tap_tempo(self) -> None:
        now = time.time()
        if self._taps and now - self._taps[-1] > 2.0:
            self._taps = []
        self._taps = (self._taps + [now])[-6:]
        if len(self._taps) >= 2:
            iv = np.diff(self._taps)
            self.set_tempo(60.0 / float(np.mean(iv)))
            self.say("tap tempo: %.1f BPM (%d taps)" % (self.pr.bpm, len(self._taps)))
        else:
            self.say("tap tempo: tap again")

    def do_metro(self, rest, a):
        if a and a[0] in ("on", "off"):
            self.eng.set_metronome(a[0] == "on")
            self.cfg["metronome"] = a[0] == "on"
        elif a and a[0] == "vol" and len(a) > 1:
            self.eng.metro_vol = float(np.clip(float(a[1]), 0.0, 1.0))
        else:
            self.toggle_metronome()
            return
        self.say("metronome %s, volume %.2f" % ("on" if self.eng.metronome or (a and a[0] == "on") else "off", self.eng.metro_vol))

    def do_count(self, rest, a):
        if a:
            self.count_in_bars = 0 if a[0] in ("off", "0") else int(np.clip(int(a[0]), 1, 4))
            self.cfg["count_in_bars"] = self.count_in_bars
            self.say("count-in: %s" % ("off" if not self.count_in_bars else "%d bar(s)" % self.count_in_bars))
        else:
            self.cycle_count_in()

    def do_tap(self, rest, a):
        self.tap_tempo()

    # ------------------------------------------------------------------ the file browser
    def open_browser(self, mode: str = "source", start: str = "") -> None:
        start = start or self.cfg.get("browse_dir") or (os.path.expanduser("~/Music") if os.path.isdir(os.path.expanduser("~/Music")) else os.getcwd())
        self.fb = FileBrowser(start, mode)
        self.menu.close()

    def close_browser(self) -> None:
        if self.fb is not None:
            self.cfg["browse_dir"] = self.fb.cwd
        self.fb = None

    def fb_key(self, ch: int) -> None:
        fb = self.fb
        if fb is None:
            return
        if ch == 27:
            if fb.filter:
                fb.set_filter("")
            else:
                self.close_browser()
        elif ch in (curses.KEY_UP,):
            fb.move(-1)
        elif ch in (curses.KEY_DOWN,):
            fb.move(1)
        elif ch == curses.KEY_PPAGE:
            fb.move(-12)
        elif ch == curses.KEY_NPAGE:
            fb.move(12)
        elif ch == curses.KEY_HOME:
            fb.sel = 0
        elif ch == curses.KEY_END:
            fb.sel = max(len(fb.entries) - 1, 0)
        elif ch in (curses.KEY_LEFT,):
            fb.up()
        elif ch == curses.KEY_RIGHT:
            e = fb.current()
            if e is not None and e.is_dir:
                fb.cd(e.path)
        elif ch in (curses.KEY_BACKSPACE, 127, 8):
            if fb.filter:
                fb.set_filter(fb.filter[:-1])
            else:
                fb.up()
        elif ch in (10, 13, curses.KEY_ENTER):
            path = fb.enter()
            if path:
                self.fb_load(path)
        elif ch == 9:
            self.fb_preview()
        elif ch == 1:                                          # ^A: switch between "load as source" and "put on the selected pad"
            fb.mode = "pad" if fb.mode == "source" else "source"
        elif ch == 4:                                          # ^D: hidden files
            fb.toggle_hidden()
        elif ch == ord("~") and not fb.filter:
            fb.cd(os.path.expanduser("~"))
        elif 32 <= ch < 127 or ch > 160:
            try:
                fb.set_filter(fb.filter + chr(ch))
            except ValueError:
                pass

    def fb_preview(self) -> None:
        fb = self.fb
        e = fb.current() if fb else None
        if e is None or e.is_dir or e.kind != "audio":
            return
        try:
            a = assetmod.load_audio(e.path)
            self.eng.audition(a.data[: 8 * a.sr])
            fb.preview_name = e.name
        except Exception as exc:  # noqa: BLE001
            self.say("cannot preview: %s" % exc)

    def fb_load(self, path: str) -> None:
        fb = self.fb
        mode = fb.mode if fb else "source"
        if path.lower().endswith(".zip"):
            self.close_browser()
            self.do_pack(path, [path])
            return
        try:
            if mode == "pad":
                a = assetmod.load_audio(path)
                self.assign_audio(a.data[: 10 * a.sr], a.name[:8], "import", self.sel)
                self.eng.trigger(self.sel, 1.0)
            else:
                self.close_browser()
                self.load_source(path)
                return
        except Exception as exc:  # noqa: BLE001
            self.say("could not load %s: %s" % (os.path.basename(path), exc))

    def fb_mouse(self, mx: int, my: int, b: int) -> None:
        fb = self.fb
        ctx = self.ctx
        if fb is None or ctx is None:
            return
        P = curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED | getattr(curses, "BUTTON1_DOUBLE_CLICKED", 0)
        UP, DOWN = getattr(curses, "BUTTON4_PRESSED", 0), getattr(curses, "BUTTON5_PRESSED", 0)
        if b & UP:
            fb.move(-3)
            return
        if b & DOWN:
            fb.move(3)
            return
        if not (b & P):
            return
        for kind, y, x, h, w, data in reversed(ctx.hits):
            if kind in ("fbrow", "fbplace", "fbclose", "fbmode") and y <= my < y + h and x <= mx < x + w:
                if kind == "fbrow":
                    fb.sel = data
                    if b & (getattr(curses, "BUTTON1_DOUBLE_CLICKED", 0) | curses.BUTTON1_CLICKED):
                        path = fb.enter()
                        if path:
                            self.fb_load(path)
                    else:
                        e = fb.current()
                        if e is not None and not e.is_dir:
                            pass
                elif kind == "fbplace":
                    fb.cd(data)
                elif kind == "fbmode":
                    fb.mode = "pad" if fb.mode == "source" else "source"
                else:
                    self.close_browser()
                return
        # a click outside the box closes it
        r = getattr(self, "fb_rect", None)
        if r and not (r[0] <= my < r[0] + r[2] and r[1] <= mx < r[1] + r[3]):
            self.close_browser()

    # ------------------------------------------------------------------ edits: remember them, audition them
    def _touch_edit(self) -> None:
        self.pr.dirty = True
        self._edit_t = time.time()
        if not self.loop_preview:
            self._edit_pending = True
        if time.time() - self._chk_t > 3.0:                    # one undo step per burst of knob turns
            self._chk_t = time.time()

    def checkpoint_edit(self) -> None:
        self.pr.checkpoint()
        self._chk_t = time.time()

    def toggle_loop_preview(self) -> None:
        if self.pad.empty:
            self.say("pad %d is empty" % (self.sel % PADS_PER_BANK + 1))
            return
        self.loop_preview = not self.loop_preview
        if self.loop_preview:
            self.eng.trigger(self.sel, 0.95, {"loop": True})
            self.say("looping pad %d: turn the knobs and listen (l stops it)" % (self.sel % PADS_PER_BANK + 1))
        else:
            self.eng.release(self.sel)
            self.say("loop preview off")

    # ------------------------------------------------------------------ the knobs of the selected pad
    def _setp(self, attr: str, v) -> None:
        p = self.pad
        setattr(p, attr, v)
        if attr == "filter_cut" and not p.filter_kind:
            p.filter_kind = "lp"
        if attr in ("lfo_rate", "lfo_depth", "lfo_shape") and not p.lfo_target:
            p.lfo_target = "pitch"
        self._touch_edit()

    def pad_knobs(self):
        p = self.pad
        K = lambda label, attr, **kw: Knob(label, (lambda: getattr(p, attr)), (lambda v, a=attr: self._setp(a, v)), **kw)
        ftype = Knob("filter", lambda: p.filter_kind or "off", lambda v: (setattr(p, "filter_kind", "" if v == "off" else v), self._touch_edit()), options=["off", "lp", "hp", "bp"], default="off")
        ltarget = Knob("lfo to", lambda: p.lfo_target or "off", lambda v: (setattr(p, "lfo_target", "" if v == "off" else v), self._touch_edit()),
                       options=["off", "pitch", "cutoff", "amp", "pan"], default="off")
        mode = Knob("mode", lambda: p.mode, lambda v: (setattr(p, "mode", v), self._touch_edit()), options=["one_shot", "gate", "loop", "toggle"], default="one_shot")
        voice = [K("gain", "gain_db", lo=-48.0, hi=6.0, fmt="%+.1f", unit=" dB", default=0.0), K("pan", "pan", lo=-1.0, hi=1.0, fmt="%+.2f", default=0.0),
                 K("pitch", "pitch", lo=-12.0, hi=12.0, fmt="%+.1f", unit=" st", default=0.0), K("fine", "fine", lo=-50.0, hi=50.0, fmt="%+.0f", unit=" ct", default=0.0),
                 K("attack", "attack", lo=0.0, hi=0.5, fmt="%.0f", scale=1000.0, unit=" ms", default=0.0), K("decay", "decay", lo=0.0, hi=1.0, fmt="%.0f", scale=1000.0, unit=" ms", default=0.0),
                 K("sustain", "sustain", lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%", default=1.0), K("release", "release", lo=0.002, hi=2.0, log=True, fmt="%.0f", scale=1000.0, unit=" ms", default=0.008)]
        filt = [ftype, K("cutoff", "filter_cut", lo=60.0, hi=16000.0, log=True, fmt="%.0f", unit=" Hz", default=2000.0), K("resonance", "filter_q", lo=0.3, hi=8.0, log=True, fmt="%.2f", default=0.9),
                ltarget, K("lfo rate", "lfo_rate", lo=0.1, hi=20.0, log=True, fmt="%.1f", unit=" Hz", default=5.0), K("lfo depth", "lfo_depth", lo=0.0, hi=2.0, fmt="%.2f", default=0.0),
                Knob("lfo shape", lambda: p.lfo_shape, lambda v: (setattr(p, "lfo_shape", v), self._touch_edit()), options=["sine", "tri", "square", "saw"], default="sine")]
        grit = [K("drive", "drive", lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%", default=0.0), K("bits", "crush_bits", lo=4, hi=16, fmt="%d", integer=True, default=16),
                K("rate div", "crush_down", lo=1, hi=16, fmt="%d", integer=True, default=1), K("send A", "send_a", lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%", default=0.0),
                K("send B", "send_b", lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%", default=0.0), K("vel sens", "vel_sens", lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%", default=0.6), mode]
        return [("Voice", voice), ("Filter and LFO", filt), ("Grit, sends, mode", grit)]

    # -- inserts
    def insert_slot(self) -> Optional[dict]:
        ins = self.pad.inserts
        if not ins:
            return None
        self.ins_sel = int(np.clip(self.ins_sel, 0, len(ins) - 1))
        return ins[self.ins_sel]

    def _setins(self, sp: dict, key: str, v) -> None:
        sp[key] = v
        self.eng.refresh_inserts(self.pad.index)
        self._touch_edit()

    def insert_knobs(self) -> List[Knob]:
        sp = self.insert_slot()
        if sp is None:
            return []
        dflt = fxmod.REGISTRY[sp["type"]].DEFAULTS
        out = [Knob("on", lambda: "on" if sp.get("on", True) else "off", lambda v: self._setins(sp, "on", v == "on"), options=["off", "on"], default="on"),
               Knob("wet", lambda: sp.get("mix", 1.0), lambda v: self._setins(sp, "mix", v), lo=0.0, hi=1.0, fmt="%.0f", scale=100.0, unit="%", default=INSERT_DEFAULT_MIX.get(sp["type"], 1.0))]
        for key, d in dflt.items():
            if key == "mix":
                continue
            r = fx_range(sp["type"], key, d)
            if "options" in r:
                out.append(Knob(key.replace("_", " "), (lambda key=key, d=d: sp.get(key, d)), (lambda v, key=key: self._setins(sp, key, v)), options=r["options"], default=d))
            else:
                out.append(Knob(key.replace("_", " ")[:9], (lambda key=key, d=d: sp.get(key, d)), (lambda v, key=key: self._setins(sp, key, v)), default=d, **r))
        return out

    def knob_list(self) -> List[Knob]:
        ks = [k for _, g in self.pad_knobs() for k in g]
        return ks + self.insert_knobs()

    def add_insert(self, typ: str) -> None:
        p = self.pad
        if len(p.inserts) >= MAX_INSERTS:
            self.say("a pad holds %d inserts: remove one first (k in the Tweak room)" % MAX_INSERTS)
            return
        if typ not in fxmod.REGISTRY:
            raise ValueError("unknown effect %r (%s)" % (typ, ", ".join(fxmod.list_effects())))
        self.checkpoint_edit()
        spec = {"type": typ, "on": True, "mix": INSERT_DEFAULT_MIX.get(typ, 1.0)}
        spec.update({k: v for k, v in fxmod.REGISTRY[typ].DEFAULTS.items() if k != "mix"})
        p.inserts.append(spec)
        self.ins_sel = len(p.inserts) - 1
        self.eng.refresh_inserts(p.index)
        self.say("pad %d insert %d: %s at %d%%" % (self.sel % PADS_PER_BANK + 1, len(p.inserts), typ, round(spec["mix"] * 100)))

    def remove_insert(self) -> None:
        p = self.pad
        if not p.inserts:
            return
        self.checkpoint_edit()
        p.inserts.pop(int(np.clip(self.ins_sel, 0, len(p.inserts) - 1)))
        self.ins_sel = max(self.ins_sel - 1, 0)
        self.eng.refresh_inserts(p.index)
        self.say("insert removed")

    def toggle_insert(self) -> None:
        sp = self.insert_slot()
        if sp is not None:
            self._setins(sp, "on", not sp.get("on", True))

    def insert_menu_items(self):
        from .menu import Item

        names = ["peq", "filter", "drive", "crush", "compressor", "delay", "reverb", "chorus", "flanger", "phaser", "tape", "vinyl", "ringmod", "eq"]
        return [Item(n, fn=lambda n=n: self.add_insert(n)) for n in names]

    def do_insert(self, rest, a):
        sub = a[0] if a else "list"
        p = self.pad
        if sub == "add":
            self.add_insert(a[1])
            sp = p.inserts[-1]
            for kv in a[2:]:
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    sp[k] = float(v) if v.replace(".", "", 1).replace("-", "", 1).isdigit() else v
            self.eng.refresh_inserts(p.index)
        elif sub in ("rm", "del", "remove"):
            self.ins_sel = int(a[1]) - 1 if len(a) > 1 else self.ins_sel
            self.remove_insert()
        elif sub == "clear":
            self.checkpoint_edit()
            p.inserts = []
            self.eng.refresh_inserts(p.index)
        elif sub == "mix":
            sp = p.inserts[int(a[1]) - 1]
            self._setins(sp, "mix", float(np.clip(float(a[2]) / 100.0, 0, 1)))
        elif sub == "set":
            sp = p.inserts[int(a[1]) - 1]
            for kv in a[2:]:
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    sp[k] = float(v) if v.replace(".", "", 1).replace("-", "", 1).isdigit() else v
            self.eng.refresh_inserts(p.index)
        elif sub in ("on", "off"):
            sp = p.inserts[int(a[1]) - 1]
            self._setins(sp, "on", sub == "on")
        self.say("pad %d inserts: %s" % (self.sel % PADS_PER_BANK + 1, "  ".join("%d) %s %d%%%s" % (i + 1, s["type"], round(s.get("mix", 1) * 100), "" if s.get("on", True) else " (off)") for i, s in enumerate(p.inserts)) or "none"))

    # ------------------------------------------------------------------ the parametric EQ of the selected pad
    def peq_spec(self, create: bool = False) -> Optional[dict]:
        p = self.pad
        for s in p.inserts:
            if s["type"] == "peq":
                return s
        if create and not p.empty:
            self.checkpoint_edit()
            spec = {"type": "peq", "on": True, "mix": 1.0}
            spec.update({k: v for k, v in fxmod.REGISTRY["peq"].DEFAULTS.items() if k != "mix"})
            p.inserts.insert(0, spec)
            self.ins_sel = 0
            self.eng.refresh_inserts(p.index)
            return spec
        return None

    def eq_set(self, band: int, freq: Optional[float] = None, gain: Optional[float] = None, dfreq: float = 1.0, dgain: float = 0.0) -> None:
        sp = self.peq_spec(create=True)
        if sp is None:
            return
        n = band + 1
        lo, hi = EQ_RANGES[n]
        f = float(np.clip((freq if freq is not None else sp["b%d_hz" % n] * dfreq), lo, hi))
        g = float(np.clip((gain if gain is not None else sp["b%d_db" % n] + dgain), -18.0, 18.0))
        sp["b%d_hz" % n], sp["b%d_db" % n] = f, g
        self.eq_band = band
        self.eng.refresh_inserts(self.pad.index)
        self._touch_edit()

    def eq_key(self, ch: int) -> bool:
        if ch == curses.KEY_LEFT:
            self.eq_band = max(self.eq_band - 1, 0)
        elif ch == curses.KEY_RIGHT:
            self.eq_band = min(self.eq_band + 1, 3)
        elif ch == curses.KEY_UP:
            self.eq_set(self.eq_band, dgain=0.5)
        elif ch == curses.KEY_DOWN:
            self.eq_set(self.eq_band, dgain=-0.5)
        elif ch == curses.KEY_PPAGE:
            self.eq_set(self.eq_band, dfreq=1.06)
        elif ch == curses.KEY_NPAGE:
            self.eq_set(self.eq_band, dfreq=1 / 1.06)
        elif ch in (10, 13, curses.KEY_ENTER):
            if self.peq_spec(create=True) is not None:
                self.eng.trigger(self.sel, 1.0)
        elif ch == ord("0"):
            sp = self.peq_spec()
            if sp is not None:
                sp["b%d_db" % (self.eq_band + 1)] = 0.0
                self.eng.refresh_inserts(self.pad.index)
        else:
            return False
        return True

    def do_eq(self, rest, a):
        if not a:
            self.peq_spec(create=True)
            self.focus = "fx"
            self.say("parametric EQ on pad %d: Tab to the EQ, arrows move bands, up/down gain, PgUp/PgDn frequency (or drag the nodes)" % (self.sel % PADS_PER_BANK + 1))
            return
        if a[0] == "off":
            sp = self.peq_spec()
            if sp is not None:
                for n in range(1, 5):
                    sp["b%d_db" % n] = 0.0
                self.eng.refresh_inserts(self.pad.index)
            return
        band = int(a[0]) - 1
        self.eq_set(band, freq=float(a[1]) if len(a) > 1 else None, gain=float(a[2]) if len(a) > 2 else None)
        if len(a) > 3:
            sp = self.peq_spec()
            if "b%d_q" % (band + 1) in sp:
                sp["b%d_q" % (band + 1)] = float(a[3])
                self.eng.refresh_inserts(self.pad.index)

    # ------------------------------------------------------------------ the Tweak room keys
    def tweak_key(self, ch: int, c: str) -> bool:
        ks = self.knob_list()
        if not ks:
            return False
        self.kn_sel = int(np.clip(self.kn_sel, 0, len(ks) - 1))
        k = ks[self.kn_sel]
        if ch == curses.KEY_LEFT:
            self.kn_sel = max(self.kn_sel - 1, 0)
        elif ch == curses.KEY_RIGHT:
            self.kn_sel = min(self.kn_sel + 1, len(ks) - 1)
        elif ch == curses.KEY_UP:
            k.nudge(1)
        elif ch == curses.KEY_DOWN:
            k.nudge(-1)
        elif ch == curses.KEY_PPAGE:
            k.nudge(5)
        elif ch == curses.KEY_NPAGE:
            k.nudge(-5)
        elif ch == curses.KEY_HOME:
            self.kn_sel = 0
        elif ch == curses.KEY_END:
            self.kn_sel = len(ks) - 1
        elif c == "0":
            k.reset()
        elif ch in (10, 13, curses.KEY_ENTER):
            self.eng.trigger(self.sel, 1.0)
        elif c == "l":
            self.toggle_loop_preview()
        elif c == "t":
            self.auto_audition = not self.auto_audition
            self.say("auto-audition %s" % ("on: pad replays after you stop turning" if self.auto_audition else "off"))
        elif c == "i":
            self.menu.show()
            self.menu.push("Add insert", self.insert_menu_items)
        elif c == "k":
            self.remove_insert()
        elif c == "m":
            self.toggle_insert()
        elif c == "n":
            self.ins_sel = min(self.ins_sel + 1, max(len(self.pad.inserts) - 1, 0))
        elif c == "b":
            self.ins_sel = max(self.ins_sel - 1, 0)
        elif ch == 9:
            groups = [0]
            for _, g in self.pad_knobs():
                groups.append(groups[-1] + len(g))
            nxt = [g for g in groups if g > self.kn_sel]
            self.kn_sel = nxt[0] if nxt and nxt[0] < len(ks) else 0
        else:
            return False
        return True

    # ------------------------------------------------------------------ drum machine presets
    def apply_machine(self, name: str, with_theme: bool = True) -> None:
        kit = machines.pick_kit(name)
        if not kit:
            raise ValueError("no sounds found for %r" % name)
        self.pr.checkpoint()
        bank = self.pr.banks[self.bank]
        for p in bank.pads:
            p.clear()
        count: dict = {}
        for i, e in enumerate(kit[:PADS_PER_BANK]):
            a = assetmod.load_audio(str(samples.samples_dir() / e["file"]))
            a.name = e["name"]
            a.meta["onboard"] = True
            self.pr.add_asset(a)
            p = bank.pads[i]
            lab = e.get("label", "perc")
            count[lab] = count.get(lab, 0) + 1
            p.asset_id, p.start, p.end = a.id, 0, a.frames
            p.name = ("%s%d" % (lab.replace("open_hat", "open")[:5], count[lab]))[:8]
            p.label = lab
            p.mode = "one_shot"
            if lab in ("hat", "open_hat"):
                p.choke_group = 1
                if lab == "open_hat":
                    p.release = 0.06
        prof = machines.profile(name)
        self.pr.swing = float(prof["swing"])
        self.eng.sched.global_swing = self.pr.swing
        self.eng.max_voices = int(prof["voices"])
        self.eng.master_fx = []
        for sp in prof["master"]:
            try:
                self.eng.master_fx.append(fxmod.from_spec(dict(sp), self.eng.sr))
            except Exception:
                pass
        self.eng.commit_settings()
        if prof["bpm"]:
            self.set_tempo(prof["bpm"])
        if with_theme and prof["theme"]:
            self.set_theme(prof["theme"])
        self.reload_engine()
        if not self.pr.pattern.events:
            from .. import creative

            style = "four_floor" if ("909" in name or "606" in name) else "break"
            pt = creative.generate_pattern(self.pr, self.bank, 2, style, 0.5, 0.7, self.pr.swing, self.seed)
            self.pr.patterns[pt.name] = pt
            self.pr.current_pattern = pt.name
            self.reload_engine()
        self.say("%s: 16 sounds on bank %s, swing %d%%, %d voices%s. %s" % (name, self.pr.banks[self.bank].name, round(prof["swing"] * 100), prof["voices"],
                                                                      (", theme %s" % prof["theme"]) if (with_theme and prof["theme"]) else "", prof["note"]))

    def match_machine(self, text: str) -> Optional[str]:
        names = list(samples.machines())
        norm = lambda s: "".join(ch for ch in s.lower() if ch.isalnum())
        t = norm(text)
        exact = [n for n in names if norm(n) == t]
        if exact:
            return exact[0]
        part = [n for n in names if t and t in norm(n)]
        part.sort(key=lambda n: (not norm(n).startswith(t), len(n)))
        return part[0] if part else None

    def do_machine(self, rest, a):
        if not a:
            self.say("machines: " + ", ".join(samples.machines()))
            return
        text = " ".join(x for x in a if x != "notheme")
        name = self.match_machine(text)
        if name is None:
            raise ValueError("no machine like %r. :machine lists them" % text)
        self.apply_machine(name, with_theme="notheme" not in a)

    def do_machines(self, rest, a):
        self.say("machines: " + ", ".join(samples.machines()))
