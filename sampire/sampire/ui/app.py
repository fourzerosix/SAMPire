"""All interface state and behaviour (no curses calls here, so it is fully testable without a terminal).
Drawing lives in views.py and the curses loop in tui.py."""

from __future__ import annotations

import curses
import os
import shlex
import threading
import time
from typing import Dict, List, Optional

import numpy as np

from .. import analysis, creative, dsp, export, loops, providers, slicer, stems
from .. import asset as assetmod
from .. import clips, demo, fx as fxmod, library as libmod, samples
from ..config import PAD_COLS, PAD_ROWS, PADS_PER_BANK, PPQ, save_config
from ..engine import Engine
from ..project import Project, ProjectError
from ..recorder import ThresholdRecorder
from ..taste import Taste
from .features import FeaturesMixin
from .menu import Menu
from .themes import THEME_ORDER, THEMES
from .widgets import db_to_lin, lin_to_db, pos_to_db

PAD_KEYS = "1234qwerasdfzxcv"
CTRL = lambda c: ord(c) - 96
VIEWS = ["perf", "edit", "seq", "mix", "tweak", "create", "browse", "diag"]
VIEW_TITLES = {"perf": "Perform", "edit": "Edit", "seq": "Sequence", "mix": "Mixer", "tweak": "Tweak", "create": "Create", "browse": "Library", "diag": "Diagnostics"}
VIEW_ALIASES = {"1": "perf", "2": "edit", "3": "seq", "4": "mix", "5": "tweak", "6": "create", "7": "browse", "8": "diag", "perform": "perf",
                "editor": "edit", "sequencer": "seq", "mixer": "mix", "fx": "tweak", "knobs": "tweak", "creative": "create", "library": "browse", "lib": "browse",
                "diagnostics": "diag"}
KIT_FIELDS = ["pads", "mode", "sensitivity", "experimental", "keep_original", "prefer", "length", "style", "taste"]
MODES = ["hybrid", "transient", "grid", "equal", "silence"]
PREFERS = ["any", "percussive", "melodic"]
LENGTHS = ["any", "short", "long"]
STYLES = ["auto", "break", "four_floor", "sparse", "euclid", "chops"]

HELP = [
    "MENU      Esc opens the menu (themes, samples, machines, layout, export...). Esc again goes back.",
    "ROOMS     F1-F8 or ^N or :view NAME     Perform / Edit / Sequence / Mixer / Tweak / Create / Library / Diagnostics",
    "PADS      1234 qwer asdf zxcv play the 16 pads in EVERY room (Shift = softer)    arrows move    Tab pads > steps > EQ",
    "TRANSPORT Space play/stop    + -  tempo    ^D tap tempo    [ ]  swing    < >  bank    , .  pattern    ^U / ^R  undo / redo",
    "METRONOME ^K click on/off    ^A count-in (off, 1 bar, 2 bars) before recording    the click is never recorded",
    "PANELS    drag any border with the mouse,  or  ( )  and  { }  resize the main splits.  Esc > Layout resets them",
    "CREATE    ^G kit   ^P pattern   ^V vary   ^F chop-flip   y keep / n reject in the Create room (teaches your taste)",
    "CAPTURE   ^T record the output (with count-in)   ^B skip-back to a pad   ^Y resample   ^W save   ^O file browser   drop a file to load it",
    "EDIT      m add marker  k delete  h/l jump  i/u zoom  p audition  o chops to pads  g auto markers",
    "SEQUENCE  Enter toggle  u/i velocity  p probability  k ratchet  l length  \\ roll view     click a cell to toggle it",
    "MIXER     left/right strip  up/down fader  PgUp/PgDn 6 dB  0 unity  m mute  o solo  h/l pan  k clear fx   wheel, click, drag faders",
    "TWEAK     left/right knob  up/down turn  0 reset  Enter play  l loop it  t auto-replay  i add insert  k remove  m bypass  n/b slot",
    "LIBRARY   / search   Enter preview   o open as source   p put on the selected pad   :tag :rate :fav :similar :pack",
    "COMMANDS  :  opens the command line (:help).  :machine tr909   :eq   :insert add delay   :metro   :count 1   :tap   :prompt ...",
]
COMMAND_HELP = (
    "open demo samples clip layout theme chop kit pattern vary flip prompt provider keep reject taste | bpm swing seed | rev pitch stretch rate crush drive lp hp trunc "
    "gain norm stutter mode choke send pan att rel name clear pfilter lfo padbus protect chromatic roll variant variation | "
    "mk (add|del|clear|auto|snap|apply) loop (find|use) stems like | song (add|del|move|clear|on|off|list) | fx (list|master|busN|send_a|send_b|return) | "
    "lib find tag rate fav similar dups pack | midi (ports|learn|follow|out|map) | save load recover wav lufs stems pads busstems midi-file | "
    "view diag steal backend sample monitor theme quit | machine machines insert (add|rm|clear|mix|set|on|off) eq metro count tap")


def _kv(args: List[str]) -> dict:
    out = {}
    for a in args:
        if "=" in a:
            k, v = a.split("=", 1)
            try:
                out[k] = float(v) if ("." in v or "e" in v.lower()) else int(v)
            except ValueError:
                out[k] = v
    return out


class App(FeaturesMixin):
    def __init__(self, project: Project, engine: Engine, backend=None, status: str = "", cfg: Optional[dict] = None,
                 library: Optional[libmod.Library] = None, taste: Optional[Taste] = None):
        self.pr, self.eng, self.backend = project, engine, backend
        self.cfg = cfg or {}
        self._lib = library
        self.taste = taste or Taste()
        self.midi = None
        self.view = "perf"
        self.sel = 0
        self.bank = 0
        self.focus = "pads"
        self.cur_step = 0
        self.log: List[str] = [status or "ready"]
        self.cmd_mode = False
        self.cmd = ""
        self.history: List[str] = []
        self.hist_i = 0
        self.show_help = False
        self.quit = False
        self.theme = self.cfg.get("theme") if self.cfg.get("theme") in THEMES else "sampire"
        self.source_id: Optional[str] = next(iter(project.assets), None)
        self.master_recording = False
        self.resampling = False
        self.seed = int(self.cfg.get("seed", 1))
        self.pad_rect: dict = {}
        self.thresh_target: Optional[int] = None
        self.provider = "rules"
        self.allow_python = False
        # editor
        self.markers: List[int] = []
        self.ed_cursor = 0
        self.ed_zoom = 1
        self.ed_start = 0
        self.loop_cands: list = []
        # sequencer
        self.seq_roll = False
        # mixer
        self.mix_sel = 0
        # create
        self.cp = creative.KitParams()
        self.cp_sel = 0
        self.pat_style = "break"
        self.last_gen: Optional[dict] = None
        self.last_report = ""
        # browser
        self.results: list = []
        self.br_sel = 0
        self.br_query = ""
        # interface state (v0.3)
        self.lay: dict = dict(self.cfg.get("layout", {}))
        self.use_bg: bool = bool(self.cfg.get("bg", True))
        self.colors_dirty = False
        self.menu = Menu(self)
        self.flash_msg, self.flash_until = "", 0.0
        self.primary = ("perf_h", "perf_v")
        self.ctx = None
        self.drag = None
        self.pad_geom = None
        self.grid_geom = None
        self.mix_scroll = 0
        self._chop_cache: tuple = (None, [])
        self._saved_levels: dict = {}
        self.pending_source: Optional[str] = None
        self.init_features()
        self.engine_sel_sync()

    # ------------------------------------------------------------------ helpers
    @property
    def lib(self) -> libmod.Library:
        if self._lib is None:
            self._lib = libmod.Library()
        return self._lib

    def say(self, msg: str) -> None:
        self.log.append(msg)
        self.log = self.log[-80:]
        self.flash_msg, self.flash_until = msg, time.time() + 6.0

    @property
    def pad(self):
        return self.pr.pad(self.sel)

    @property
    def source(self):
        return self.pr.assets.get(self.source_id) if self.source_id else None

    def engine_sel_sync(self) -> None:
        self.eng.selected_pad = self.sel

    def reload_engine(self) -> None:
        self.pr.render_all()
        self.eng.sync_from_project()

    def free_pad(self) -> int:
        for p in self.pr.banks[self.bank].pads:
            if p.empty:
                return p.index
        return self.sel

    def free_pads(self, n: int) -> List[int]:
        out = [p.index for p in self.pr.banks[self.bank].pads if p.empty][:n]
        while len(out) < n:
            out.append(self.sel)
        return out

    def set_view(self, name: str) -> None:
        name = VIEW_ALIASES.get(name, name)
        if name in VIEWS:
            self.view = name
            self.drag = None
            if name == "edit" and not self.markers:
                self.ed_reset()
            if name == "browse" and not self.results:
                self._onboard_into_library()
                self.results = self.lib.search(limit=400)

    def _onboard_into_library(self) -> None:
        if not getattr(self, "_onboard_done", False):
            self._onboard_done = True
            try:
                samples.register_in_library(self.lib)
            except Exception as exc:  # noqa: BLE001
                self.say("could not index the onboard samples: %s" % exc)

    def assign_audio(self, data: np.ndarray, name: str, origin: str, pad_index: Optional[int] = None) -> None:
        if len(data) < 64:
            self.say("nothing captured")
            return
        a = assetmod.asset_from_array(dsp.normalize(data, -1.0) if origin not in ("resample",) else data, name, self.pr.sr, origin,
                                      generation=(self.source.meta.get("generation", 0) + 1) if self.source else 1)
        a.meta["dirty"] = True
        self.pr.checkpoint()
        self.pr.add_asset(a)
        i = self.sel if pad_index is None else pad_index
        p = self.pr.pad(i)
        p.clear()
        p.asset_id, p.start, p.end, p.name = a.id, 0, a.frames, name[:8]
        p.label = analysis.classify_sample(a.data[: self.pr.sr // 2], self.pr.sr) if a.duration < 2.0 else "loop"
        p.render(self.pr.assets, self.pr.sr)
        self.say("%s -> pad %d (%.2fs)" % (name, i + 1, a.duration))

    # ------------------------------------------------------------------ loading and generating
    def load_source(self, path: str) -> None:
        self.use_source(assetmod.load_audio(path))

    def use_source(self, a, make_kit: bool = True, hint: Optional[dict] = None) -> None:
        self.pr.checkpoint()
        self.pr.add_asset(a)
        self.source_id = a.id
        a.analysis = analysis.analyze(a.data, a.sr)
        if hint and hint.get("bpm"):                       # onboard samples carry exact tempo and key
            a.analysis["bpm"], a.analysis["bpm_confidence"] = float(hint["bpm"]), 1.0
            if hint.get("key"):
                a.analysis["key"], a.analysis["key_confidence"] = hint["key"], 1.0
        if a.analysis["bpm_confidence"] > 0.2:
            self.pr.bpm = a.analysis["bpm"]
            self.eng.set_bpm(self.pr.bpm)
        self.say("%s: %.1fs  %.1f BPM  %s" % (a.name, a.duration, a.analysis["bpm"], a.analysis["key"]))
        self.markers = []
        if make_kit:
            self.make_kit()

    def make_kit(self) -> None:
        a = self.source
        if a is None:
            self.say("no source loaded (:open FILE, :demo, or drag a file here)")
            return
        self.seed += 1
        self.cp.seed, self.cp.bank = self.seed, self.bank
        self.pr.checkpoint()
        rep = creative.generate_kit(self.pr, a, self.cp, taste_model=self.taste)
        self.last_report = "kit: %d pads from %d slices, %d transformed (seed %d)%s" % (
            rep.chosen, rep.slices, rep.transformed, self.seed, " [taste]" if self.cp.taste and self.taste.n else "")
        self.say(rep.notes[0] if rep.notes else self.last_report)
        self.last_gen = {"kind": "kit", "feats": creative.kit_features(self.pr, self.bank)}
        self.reload_engine()

    def make_pattern(self, style: Optional[str] = None) -> None:
        self.seed += 1
        style = style or self.pat_style
        self.pr.checkpoint()
        pt = creative.generate_pattern(self.pr, self.bank, max(self.pr.pattern.bars, 2), style, 0.5, 0.7, self.pr.swing, self.seed,
                                       taste_model=self.taste if self.cp.taste else None)
        self.pr.patterns[pt.name] = pt
        self.pr.current_pattern = pt.name
        self.last_gen = {"kind": "pattern", "feats": [creative.pattern_features(pt.style or style, 0.5)]}
        self.reload_engine()
        self.last_report = "pattern %s: %d events (%s, seed %d)" % (pt.name, len(pt.events), pt.style or style, self.seed)
        self.say(self.last_report)

    def keep(self) -> None:
        if not self.last_gen:
            self.say("nothing to keep yet (generate a kit or pattern first)")
            return
        self.taste.record(self.last_gen["feats"], True)
        self.say("kept: taste updated (%d examples)" % self.taste.n)

    def reject(self) -> None:
        if not self.last_gen:
            self.say("nothing to reject yet")
            return
        self.taste.record(self.last_gen["feats"], False)
        self.undo()
        self.last_gen = None
        self.say("rejected and undone: taste updated (%d examples)" % self.taste.n)

    # ------------------------------------------------------------------ sample editor
    def ed_reset(self) -> None:
        a = self.source
        if a is None:
            self.markers = []
            return
        bpm = a.analysis.get("bpm") if a.analysis.get("bpm_confidence", 0) > 0.25 else None
        sl = slicer.make_slices("hybrid", a.data, a.sr, bpm=bpm)
        self.markers = sorted(int(s.start) for s in sl if s.start > 256)     # sample 0 is always a region start
        self.ed_cursor, self.ed_zoom, self.ed_start = 0, 1, 0

    def ed_span(self) -> int:
        a = self.source
        return max((a.frames if a else 1) // max(self.ed_zoom, 1), 1)

    def ed_clamp(self) -> None:
        a = self.source
        if a is None:
            return
        self.ed_cursor = int(np.clip(self.ed_cursor, 0, a.frames - 1))
        span = self.ed_span()
        if self.ed_cursor < self.ed_start:
            self.ed_start = self.ed_cursor
        if self.ed_cursor >= self.ed_start + span:
            self.ed_start = self.ed_cursor - span + 1
        self.ed_start = int(np.clip(self.ed_start, 0, max(a.frames - span, 0)))

    def ed_move(self, direction: int, coarse: bool = False) -> None:
        span = self.ed_span()
        self.ed_cursor += direction * max(span // (20 if coarse else 200), 1)
        self.ed_clamp()

    def ed_add_marker(self) -> None:
        a = self.source
        if a is None:
            return
        pos = slicer.snap_zero_crossing(dsp.mono(a.data), self.ed_cursor)
        if pos not in self.markers:
            self.markers = sorted(self.markers + [pos])
        self.say("marker at %.3fs (%d markers)" % (pos / a.sr, len(self.markers)))

    def ed_delete_marker(self) -> None:
        if not self.markers or self.source is None:
            return
        i = int(np.argmin([abs(m - self.ed_cursor) for m in self.markers]))
        m = self.markers.pop(i)
        self.say("deleted marker at %.3fs" % (m / self.source.sr))

    def ed_jump(self, direction: int) -> None:
        if not self.markers:
            return
        if direction > 0:
            nxt = [m for m in self.markers if m > self.ed_cursor]
            self.ed_cursor = nxt[0] if nxt else self.markers[-1]
        else:
            prv = [m for m in self.markers if m < self.ed_cursor]
            self.ed_cursor = prv[-1] if prv else self.markers[0]
        self.ed_clamp()

    def ed_region(self):
        a = self.source
        if a is None:
            return 0, 0
        starts = [m for m in self.markers if m <= self.ed_cursor]
        s = starts[-1] if starts else 0
        nxt = [m for m in self.markers if m > s]
        return s, (nxt[0] if nxt else a.frames)

    def ed_audition(self) -> None:
        a = self.source
        if a is None:
            return
        s, e = self.ed_region()
        self.eng.audition(dsp.declick(a.data[s:e][: 4 * a.sr], a.sr))

    def ed_apply(self) -> None:
        a = self.source
        if a is None or not self.markers:
            self.say("no markers (press g for automatic ones)")
            return
        edges = sorted(set([0] + self.markers + [a.frames]))
        sl = [slicer.Slice(x, y) for x, y in zip(edges[:-1], edges[1:]) if y - x > 64][:PADS_PER_BANK]
        self.pr.checkpoint()
        rep = creative.assign_slices(self.pr, a, sl, self.bank)
        self.reload_engine()
        self.say("%d chops on bank %s in time order" % (rep.chosen, self.pr.banks[self.bank].name))

    # ------------------------------------------------------------------ sequencer edits
    def seq_event(self):
        return self.pr.pattern.step_event(self.sel, self.cur_step)

    def seq_edit(self, what: str) -> None:
        ev = self.seq_event()
        if ev is None:
            self.say("no step here (Enter adds one)")
            return
        self.pr.checkpoint()
        pat = self.pr.pattern
        if what == "vel_up":
            ev.vel = min(ev.vel + 0.1, 1.0)
        elif what == "vel_down":
            ev.vel = max(ev.vel - 0.1, 0.05)
        elif what == "prob":
            steps = [1.0, 0.75, 0.5, 0.25]
            ev.prob = steps[(steps.index(min(steps, key=lambda v: abs(v - ev.prob))) + 1) % 4]
        elif what == "ratchet":
            ev.ratchet = ev.ratchet % 4 + 1
        elif what == "length":
            st = pat.step_ticks
            cycle = [0, st, 2 * st, 4 * st]
            ev.length = cycle[(cycle.index(min(cycle, key=lambda v: abs(v - ev.length))) + 1) % 4]
        pat.touch()
        self.say("vel %.1f  prob %d%%  ratchet x%d  length %d steps" % (ev.vel, round(ev.prob * 100), ev.ratchet, ev.length // pat.step_ticks))

    # ------------------------------------------------------------------ commands
    def command(self, line: str) -> None:
        line = line.strip().lstrip(":")
        if not line:
            return
        self.history.append(line)
        w = line.split(None, 1)
        c, rest = w[0].lower(), (w[1] if len(w) > 1 else "")
        try:
            args = shlex.split(rest) if rest else []
        except ValueError:
            args = rest.split()
        try:
            self._command(c, rest, args)
        except ProjectError as exc:
            self.say("project: %s" % exc)
        except Exception as exc:  # noqa: BLE001 - the UI must survive any bad command
            self.say("error: %s" % exc)

    def _edit_pad(self, op: str, **params) -> None:
        p = self.pad
        if p.empty:
            self.say("pad %d is empty" % (p.index + 1))
            return
        self.pr.checkpoint()
        p.recipe.add(op, **params)
        p.render(self.pr.assets, self.pr.sr, force=True)
        self.say("pad %d: %s" % (p.index + 1, p.recipe.describe()))

    def _command(self, c: str, rest: str, a: List[str]) -> None:
        f = lambda i, d: float(a[i]) if len(a) > i else d
        p = self.pad
        ext = getattr(self, "do_" + c.replace("-", "_"), None)
        if ext is not None:
            return ext(rest, a)
        if c in ("q", "quit", "exit"):
            self.quit = True
        elif c == "help":
            self.say(COMMAND_HELP)
            self.show_help = True
        elif c == "demo":
            self.use_source(assetmod.asset_from_array(demo.drum_break(92.0, 2, with_melody=True), "demo-break", origin="demo"))
        elif c in ("open", "o"):
            target = os.path.expanduser(rest.strip().strip("'\""))
            if target and os.path.isdir(target):
                self.open_browser(start=target)             # a folder opens the browser there
            elif target:
                self.on_paste(rest)
            else:
                self.open_browser()
        elif c == "chop":
            self.cp.mode = a[0] if a else "hybrid"
            self.cp.pads = int(f(1, 16))
            self.make_kit()
        elif c == "kit":
            self.cp.pads = int(f(0, self.cp.pads))
            self.make_kit()
        elif c == "pattern":
            self.make_pattern(a[0] if a else None)
        elif c == "vary":
            self.seed += 1
            self.pr.checkpoint()
            v = creative.vary_pattern(self.pr.pattern, f(0, 0.3), self.seed)
            self.pr.patterns[v.name] = v
            self.pr.current_pattern = v.name
            self.reload_engine()
            self.say("variation %s (%d events)" % (v.name, len(v.events)))
        elif c == "flip":
            self.seed += 1
            self.pr.checkpoint()
            fl = creative.rearrange_chops(self.pr, self.bank, self.pr.pattern.bars, a[0] if a else "shuffle", self.seed)
            self.pr.patterns[fl.name] = fl
            self.pr.current_pattern = fl.name
            self.reload_engine()
            self.say("chop-flip %s" % fl.name)
        elif c == "prompt":
            self._prompt(rest)
        elif c == "bpm":
            self.pr.bpm = float(np.clip(f(0, self.pr.bpm), 20, 400))
            self.eng.set_bpm(self.pr.bpm)
        elif c == "swing":
            self.pr.swing = float(np.clip(f(0, 0) / 100.0, 0, 0.5))
            self.eng.sched.global_swing = self.pr.swing
            self.pr.pattern.swing = 0.0
        elif c == "rev":
            self._edit_pad("reverse")
        elif c == "pitch":
            self._edit_pad("pitch", semitones=f(0, 0))
        elif c == "stretch":
            self._edit_pad("stretch", ratio=f(0, 1.0))
        elif c == "rate":
            self._edit_pad("rate", ratio=f(0, 1.0))
        elif c == "crush":
            self._edit_pad("bitcrush", bits=int(f(0, 8)), downsample=int(f(1, 2)))
        elif c == "drive":
            self._edit_pad("drive", amount=f(0, 0.5))
        elif c in ("lp", "hp"):
            self._edit_pad("filter", kind=c, cutoff=f(0, 2000))
        elif c == "trunc":
            self._edit_pad("truncate", ms=f(0, 100))
        elif c == "gain":
            self._edit_pad("gain", db=f(0, 0))
        elif c == "norm":
            self._edit_pad("normalize")
        elif c == "stutter":
            self._edit_pad("stutter", ms=f(0, 60), repeats=int(f(1, 4)))
        elif c in ("undo-edit", "undo"):
            self.undo()
        elif c == "redo":
            self.redo()
        elif c == "mode":
            m = a[0] if a else "one_shot"
            if m not in ("one_shot", "gate", "loop", "toggle"):
                raise ValueError("mode: one_shot gate loop toggle")
            p.mode = m
        elif c == "choke":
            p.choke_group = int(f(0, 0))
        elif c == "send":
            if a and a[0] == "a":
                p.send_a = f(1, 0)
            else:
                p.send_b = f(1, 0)
        elif c == "pan":
            p.pan = float(np.clip(f(0, 0), -1, 1))
        elif c in ("att", "attack"):
            p.attack = f(0, 0)
        elif c in ("rel", "release"):
            p.release = f(0, 0.008)
        elif c == "name":
            p.name = rest.strip()[:8]
        elif c == "clear":
            self.pr.checkpoint()
            p.clear()
            self.eng.stop_all()
        elif c == "seed":
            self.seed = int(f(0, 1))
        elif c == "theme":
            if a and a[0] in THEMES:
                self.theme = a[0]
                self.cfg["theme"] = a[0]
        elif c == "sample":
            secs = f(0, 4.0)
            self.thresh_target = self.sel
            self.eng.thresh = ThresholdRecorder(self.eng.sr, -38.0, 40.0, fixed_frames=int(secs * self.eng.sr))
            self.say("armed: sampling %.1fs into pad %d when input crosses -38 dB" % (secs, self.sel + 1))
        else:
            self.say("unknown command %r  (:help)" % c)

    # -- creative extras
    def _prompt(self, text: str) -> None:
        if self.source is None:
            self.say("load a source first")
            return
        ctx = {"bpm": self.source.analysis.get("bpm"), "key": self.source.analysis.get("key"), "duration": self.source.duration,
               "pads_filled": sum(1 for q in self.pr.banks[self.bank].pads if not q.empty)}
        plan = providers.plan_from_prompt(text, self.provider, ctx, self.allow_python)
        self.say("plan: %s" % {k: v for k, v in plan.items() if v and k != "notes"})
        for n in plan["notes"]:
            self.say(n)
        self.seed += 1
        creative.run_plan(self.pr, self.source, plan, self.seed, self.bank, self.taste if self.cp.taste else None)
        self.eng.set_bpm(self.pr.bpm)
        self.reload_engine()
        self.last_gen = {"kind": "kit", "feats": creative.kit_features(self.pr, self.bank)}
        self.say("plan applied (^U undoes it; y/n in Create view teaches taste)")

    def do_provider(self, rest, a):
        if a:
            if a[0].startswith("python:") and not self.allow_python:
                raise PermissionError("python providers run your own code; start with --allow-python-provider")
            providers.get(a[0], self.allow_python)
            self.provider = a[0]
        self.say("plan provider: %s" % self.provider)

    def do_keep(self, rest, a):
        self.keep()

    def do_reject(self, rest, a):
        self.reject()

    def do_taste(self, rest, a):
        if a and a[0] == "reset":
            self.taste.reset()
            self.say("taste reset")
        elif a and a[0] in ("on", "off"):
            self.cp.taste = a[0] == "on"
            self.say("taste %s" % a[0])
        else:
            self.say("taste: %d examples; strongest: %s" % (self.taste.n, ", ".join("%s %+.2f" % kv for kv in self.taste.top(5)) or "none"))

    def do_like(self, rest, a):
        src, p = self.source, self.pad
        if src is None or p.sample is None:
            self.say("needs a source and a filled pad")
            return
        sl = slicer.make_slices("hybrid", src.data, src.sr, bpm=src.analysis.get("bpm") or None)
        target = analysis.embedding(p.sample, self.pr.sr)
        scored = sorted(((analysis.similarity(target, analysis.embedding(src.data[s.start:s.end], src.sr)), s) for s in sl
                         if (s.start, s.end) != (p.start, p.end)), key=lambda t: -t[0])
        n = int(a[0]) if a else 3
        self.pr.checkpoint()
        for (sc, s), gi in zip(scored[:n], self.free_pads(n)):
            q = self.pr.pad(gi)
            q.clear()
            q.asset_id, q.start, q.end, q.name = src.id, s.start, s.end, "like%d" % (gi % 16 + 1)
            q.label = analysis.classify_sample(src.data[s.start:s.end][: src.sr // 2], src.sr)
        self.reload_engine()
        self.say("%d chops most like pad %d (best %.2f)" % (min(n, len(scored)), p.index + 1, scored[0][0] if scored else 0))

    # -- markers and loops
    def do_mk(self, rest, a):
        sub = a[0] if a else "auto"
        if sub == "add":
            self.ed_cursor = int(float(a[1]) * self.source.sr) if len(a) > 1 else self.ed_cursor
            self.ed_add_marker()
        elif sub == "del":
            self.ed_delete_marker()
        elif sub == "clear":
            self.markers = []
        elif sub == "auto":
            self.ed_reset()
            self.say("%d automatic markers" % len(self.markers))
        elif sub == "snap" and self.source is not None:
            m = dsp.mono(self.source.data)
            self.markers = sorted({slicer.snap_zero_crossing(m, x) for x in self.markers})
        elif sub == "apply":
            self.ed_apply()

    def do_loop(self, rest, a):
        src = self.source
        if src is None:
            self.say("needs a source")
            return
        if not a or a[0] == "find":
            bpm = src.analysis.get("bpm") or None
            self.loop_cands = loops.find_loops(src.data, src.sr, bpm=bpm, beats=np.asarray(src.analysis.get("beats", [])) if bpm else None)
            self.say("loops: " + "  ".join("%d) %.2fs +%.1fs %g bar%s %.2f" % (i + 1, c.start / src.sr, c.length / src.sr, c.bars,
                                                                                "" if c.bars == 1 else "s", c.score)
                                           for i, c in enumerate(self.loop_cands[:3])) if self.loop_cands else "no loop found")
        elif a[0] == "use":
            i = int(a[1]) - 1 if len(a) > 1 else 0
            c = self.loop_cands[i]
            self.pr.checkpoint()
            p = self.pad
            p.clear()
            p.asset_id, p.start, p.end, p.name, p.mode, p.label = src.id, c.start, c.end, "loop%d" % (i + 1), "loop", "loop"
            p.recipe.add("seamless", ms=20)
            self.reload_engine()
            self.say("pad %d is a seamless %g bar loop" % (p.index + 1, c.bars))

    def do_stems(self, rest, a):
        src = self.source
        if src is None:
            self.say("needs a source")
            return
        method = a[0] if a else "dsp"
        self.say("separating (%s)..." % method)
        parts = stems.separate(src.data, src.sr, method, src.path if method == "demucs" else "")
        self.pr.checkpoint()
        for (name, data), gi in zip(parts.items(), self.free_pads(len(parts))):
            asset = assetmod.asset_from_array(data, "%s-%s" % (src.name, name), self.pr.sr, "stem", parent=src.id, stem=name)
            asset.meta["dirty"] = True
            self.pr.add_asset(asset)
            q = self.pr.pad(gi)
            q.clear()
            q.asset_id, q.start, q.end, q.name, q.label, q.mode = asset.id, 0, asset.frames, name[:8], name, "loop"
        self.reload_engine()
        self.say("stems on free pads: %s" % ", ".join(parts))

    # -- pad extras
    def do_pfilter(self, rest, a):
        p = self.pad
        if not a or a[0] == "off":
            p.filter_kind = ""
        else:
            p.filter_kind, p.filter_cut = a[0], float(a[1]) if len(a) > 1 else p.filter_cut
            p.filter_q = float(a[2]) if len(a) > 2 else p.filter_q
        self.say("pad %d filter: %s %s" % (p.index + 1, p.filter_kind or "off", "%.0f Hz" % p.filter_cut if p.filter_kind else ""))

    def do_lfo(self, rest, a):
        p = self.pad
        if not a or a[0] == "off":
            p.lfo_target = ""
        else:
            if a[0] not in ("pitch", "cutoff", "amp", "pan"):
                raise ValueError("lfo target: pitch cutoff amp pan")
            p.lfo_target = a[0]
            p.lfo_rate = float(a[1]) if len(a) > 1 else p.lfo_rate
            p.lfo_depth = float(a[2]) if len(a) > 2 else (p.lfo_depth or 0.5)
            p.lfo_shape = a[3] if len(a) > 3 else p.lfo_shape
        self.say("pad %d lfo: %s" % (p.index + 1, "off" if not p.lfo_target else "%s %.1f Hz depth %.2f %s" % (p.lfo_target, p.lfo_rate, p.lfo_depth, p.lfo_shape)))

    def do_padbus(self, rest, a):
        self.pad.bus = int(np.clip(int(a[0]) - 1, 0, 3)) if a else 0
        self.say("pad %d -> bus %d" % (self.sel + 1, self.pad.bus + 1))

    def do_protect(self, rest, a):
        self.pad.protect = (a[0] != "off") if a else True
        self.say("pad %d %s from voice stealing" % (self.sel + 1, "protected" if self.pad.protect else "not protected"))

    def do_chromatic(self, rest, a):
        on = (a[0] != "off") if a else not self.pad.chromatic
        for q in self.pr.all_pads():
            q.chromatic = False
        self.pad.chromatic = on and not self.pad.empty
        self.say("chromatic keys on pad %d (C4 = original pitch, keys 1..16 = semitones -4..+11)" % (self.sel + 1) if self.pad.chromatic else "chromatic off")

    def do_roll(self, rest, a):
        self.eng.roll(self.sel, int(a[0]) if a else 16, int(a[1]) if len(a) > 1 else 8)

    def do_variant(self, rest, a):
        p = self.pad
        if p.empty:
            return
        if a and a[0] == "clear":
            p.variants, p.variant_samples, p.variation = [], [], "none"
        else:
            rng = np.random.default_rng(self.seed + len(p.variants))
            self.pr.checkpoint()
            r = creative.Recipe(list(p.recipe.ops), p.recipe.seed + len(p.variants) + 1)
            r.add("pitch", semitones=float(rng.choice([-1.0, 1.0, -2.0, 2.0])))
            p.variants.append({"start": p.start, "end": p.end, "recipe": r.to_dict()})
            p.variation = "round_robin"
        p.render(self.pr.assets, self.pr.sr, force=True)
        self.say("pad %d: %d variant(s), %s" % (p.index + 1, len(p.variants), p.variation))

    def do_variation(self, rest, a):
        self.pad.variation = a[0] if a and a[0] in ("none", "round_robin", "random") else "none"

    def do_steal(self, rest, a):
        self.eng.steal_policy = a[0] if a and a[0] in ("oldest", "quietest") else "oldest"
        self.say("voice stealing: %s" % self.eng.steal_policy)

    def do_monitor(self, rest, a):
        self.eng.monitor_input = (a[0] != "off") if a else True
        self.say("input monitoring %s" % ("on" if self.eng.monitor_input else "off"))

    def do_backend(self, rest, a):
        from .. import dsp as d, analysis as an

        if len(a) >= 2 and a[0] == "stretch":
            d.set_stretch_backend(a[1])
        elif len(a) >= 2 and a[0] == "onsets":
            an.set_onset_backend(a[1])
        self.say("backends: stretch=%s onsets=%s (rubberband %s)" % (d.STRETCH_BACKEND, an.ONSET_BACKEND, "found" if d.rubberband_available() else "not found"))

    # -- song
    def do_song(self, rest, a):
        sub = a[0] if a else "list"
        self.pr.checkpoint()
        if sub == "add":
            self.pr.song_add(a[1] if len(a) > 1 else self.pr.current_pattern, int(a[2]) if len(a) > 2 else 1)
        elif sub == "del":
            self.pr.song_remove(int(a[1]) - 1)
        elif sub == "clear":
            self.pr.song_clear()
        elif sub == "move":
            self.pr.song_move(int(a[1]) - 1, int(a[2]) - 1)
        elif sub in ("on", "off"):
            self.pr.mode = "song" if sub == "on" else "pattern"
        self.eng.sync_from_project()
        self.say("song [%s]: %s (%.1fs)" % (self.pr.mode, "  ".join("%d) %s x%d" % (i + 1, n, r) for i, (n, r) in enumerate(self.pr.song)) or "empty", self.pr.song_seconds()))

    # -- effects and buses
    def do_fx(self, rest, a):
        e = self.eng
        if not a or a[0] == "list":
            self.say("effects: %s | targets: master bus1-4 send_a send_b | fx master add compressor threshold_db=-20 ratio=4" % ", ".join(fxmod.list_effects()))
            return
        e.commit_settings()
        self.pr.checkpoint()
        t = a[0]
        if t == "return":
            if a[1] == "a":
                e.return_a = float(a[2])
            else:
                e.return_b = float(a[2])
        elif t in ("send_a", "send_b"):
            new = fxmod.make_fx(a[1], e.sr, **_kv(a[2:]))
            if t == "send_a":
                e.fx_a = new
            else:
                e.fx_b = new
        elif t == "master" or (t.startswith("bus") and t[3:].isdigit()):
            chain = e.master_fx if t == "master" else e.buses[int(t[3:]) - 1].fx
            bus = None if t == "master" else e.buses[int(t[3:]) - 1]
            sub = a[1] if len(a) > 1 else ""
            if sub == "add":
                chain.append(fxmod.make_fx(a[2], e.sr, **_kv(a[3:])))
            elif sub == "set":
                chain[int(a[2]) - 1].set(**_kv(a[3:]))
            elif sub == "rm":
                chain.pop(int(a[2]) - 1)
            elif sub == "clear":
                chain.clear()
            elif bus is not None and sub == "gain":
                bus.gain = float(a[2])
            elif bus is not None and sub == "mute":
                bus.mute = (a[2] != "off") if len(a) > 2 else not bus.mute
            elif bus is not None and sub == "sidechain":
                bus.sidechain = None if a[2] == "off" else int(a[2]) - 1
            elif bus is not None and sub == "name":
                bus.name = a[2]
            elif sub in fxmod.REGISTRY:                   # shorthand: fx master reverb ...
                chain.append(fxmod.make_fx(sub, e.sr, **_kv(a[2:])))
            else:
                raise ValueError("fx %s: add TYPE k=v | set N k=v | rm N | clear%s" % (t, " | gain V | mute | sidechain N|off" if bus else ""))
        else:
            raise ValueError("fx target: master bus1-4 send_a send_b return")
        e.commit_settings()
        self.say("fx %s: %s" % (t, ", ".join(x.name for x in (e.master_fx if t == "master" else e.buses[int(t[3:]) - 1].fx)) if t == "master" or t.startswith("bus") else "ok"))

    # -- library
    def do_lib(self, rest, a):
        sub = a[0] if a else "info"
        if sub == "scan":
            dirs = [os.path.expanduser(x) for x in a[1:]] or [os.getcwd()]
            self.say("scanning %s in the background..." % ", ".join(dirs))
            threading.Thread(target=self._scan_thread, args=(dirs,), daemon=True).start()
        elif sub == "clean":
            self.say("removed %d missing entries" % self.lib.remove_missing())
        elif sub == "dups":
            groups = self.lib.duplicates(near="near" in a)
            self.say("%d duplicate groups: %s" % (len(groups), "; ".join("/".join(r.name for r in g[:3]) for g in groups[:4])))
        else:
            self.say("library: %d samples (%s)" % (self.lib.count(), self.lib.path))

    def _scan_thread(self, dirs):
        try:
            lib = libmod.Library(self.lib.path)
            added, skipped = lib.scan(dirs, self.say)
            lib.close()
            self.say("scan done: %d added, %d unchanged" % (added, skipped))
            self.results = self.lib.search(limit=300)
        except Exception as exc:  # noqa: BLE001
            self.say("scan failed: %s" % exc)

    def do_find(self, rest, a):
        self.br_query = rest
        self.results = self.lib.find(rest, 300)
        self.br_sel = 0
        self.view = "browse"
        self.say("%d matches for %r" % (len(self.results), rest))

    def do_dups(self, rest, a):
        self.do_lib("", ["dups"] + a)

    def _cur_row(self):
        return self.results[self.br_sel] if self.results and 0 <= self.br_sel < len(self.results) else None

    def do_tag(self, rest, a):
        r = self._cur_row()
        if r is None or not a:
            return
        (self.lib.remove_tag if a[0] == "rm" else self.lib.add_tag)(r.id, a[-1])
        self.results = self.lib.find(self.br_query, 300)

    def do_rate(self, rest, a):
        r = self._cur_row()
        if r is not None and a:
            self.lib.set_rating(r.id, int(a[0]))
            self.results = self.lib.find(self.br_query, 300)

    def do_fav(self, rest, a):
        r = self._cur_row()
        if r is not None:
            self.lib.set_favorite(r.id, not r.fav)
            self.results = self.lib.find(self.br_query, 300)

    def do_similar(self, rest, a):
        r = self._cur_row()
        if self.view != "browse" or r is None:
            p = self.pad
            if p.sample is None:
                self.say("select a filled pad or a library sample")
                return
            self.results = self.lib.similar((p.sample, self.pr.sr), int(a[0]) if a else 20)
        else:
            self.results = self.lib.similar(r.id, int(a[0]) if a else 20)
        self.br_sel = 0
        self.view = "browse"
        self.say("%d similar samples" % len(self.results))

    def do_pack(self, rest, a):
        dest, n = self.lib.import_pack(rest.strip())
        self.results = self.lib.search(limit=300)
        self.say("imported %d samples from pack into %s" % (n, dest))

    def browse_audition(self) -> None:
        r = self._cur_row()
        if r is None:
            return
        a = assetmod.load_audio(r.path)
        self.eng.audition(a.data[: 8 * a.sr])
        self.lib.touch(r.id)

    def browse_open(self) -> None:
        r = self._cur_row()
        if r is not None:
            self.use_source(assetmod.load_audio(r.path))
            self.lib.touch(r.id)

    def browse_assign(self) -> None:
        r = self._cur_row()
        if r is not None:
            a = assetmod.load_audio(r.path)
            self.assign_audio(a.data[: 8 * a.sr], r.name[:8], "import")
            self.lib.touch(r.id)

    # -- midi
    def _midi(self):
        if self.midi is None:
            from ..midi import MidiManager, available

            if not available():
                raise RuntimeError("MIDI needs: pip install sampire[midi]")
            self.midi = MidiManager(self.eng, on_event=self.say)
            self.say(self.midi.start())
        return self.midi

    def do_midi(self, rest, a):
        sub = a[0] if a else "status"
        if sub == "ports":
            from ..midi import list_ports

            pr = list_ports()
            self.say("MIDI in: %s | out: %s" % (", ".join(pr["inputs"]) or "none", ", ".join(pr["outputs"]) or "none"))
        elif sub == "learn":
            m = self._midi()
            m.router.learn(a[1], "project" if "project" in a else "global")
        elif sub == "follow":
            self._midi().set_follow_clock(a[1] != "off" if len(a) > 1 else True)
            self.say("following MIDI clock" if self.midi.follow_clock else "internal clock")
        elif sub == "out":
            m = self._midi()
            on = (a[1] != "off") if len(a) > 1 else True
            if on:
                self.say(m.open_output(a[2] if len(a) > 2 else None))
            self.eng.clock_out = on
        elif sub == "map":
            m = self._midi()
            self.say("map: " + "  ".join("%s>%s" % kv for kv in list(m.router.map.glob.items())[:8]) + "  (defaults: CC7 master, CC10 pan, CC16-31 pad params)")
        else:
            self.say(self._midi().status_text() if self.midi else "MIDI not started (:midi ports)")

    # -- files, export, recovery
    def do_save(self, rest, a):
        self.eng.commit_settings()
        self.say("saved " + self.pr.save(rest.strip() or self.pr.path or os.path.join(os.getcwd(), "sampire-project")))

    def do_load(self, rest, a):
        self.pr = Project.load(os.path.expanduser(rest.strip()))
        self.eng.set_project(self.pr)
        self.source_id = next(iter(self.pr.assets), None)
        self.markers = []
        self.say("loaded " + self.pr.name)

    def do_recover(self, rest, a):
        path = rest.strip() or self.pr.path
        self.pr = Project.recover(os.path.expanduser(path))
        self.eng.set_project(self.pr)
        self.source_id = next(iter(self.pr.assets), None)
        self.say("recovered %s from autosave" % self.pr.name)

    def do_wav(self, rest, a):
        y = export.render_pattern(self.pr, None, 1)
        self.say("wrote " + export.export_audio(os.path.expanduser(rest.strip() or "sampire_out.wav"), y, self.pr.sr))

    def do_lufs(self, rest, a):
        target = float(a[0]) if a else -14.0
        y = export.render_pattern(self.pr, None, 1, lufs=target)
        info = getattr(export.render_pattern, "last_info", {})
        path = os.path.expanduser(a[1] if len(a) > 1 else "sampire_out.wav")
        export.export_audio(path, y, self.pr.sr)
        self.say("wrote %s at %.1f LUFS%s (true peak %.1f dB)" % (path, info.get("after", 0), " (peak limited)" if info.get("limited") else "", info.get("true_peak_db", 0)))

    def do_stemfiles(self, rest, a):
        self.say("%d stems written" % len(export.export_stems(self.pr, os.path.expanduser(rest.strip() or "sampire_stems"))))

    def do_busstems(self, rest, a):
        self.eng.commit_settings()
        self.say("%d bus stems written" % len(export.export_bus_stems(self.pr, os.path.expanduser(rest.strip() or "sampire_busstems"))))

    def do_pads(self, rest, a):
        self.say("%d pad wavs written" % len(export.export_pads(self.pr, os.path.expanduser(rest.strip() or "sampire_pads"))))

    def do_midi_file(self, rest, a):
        self.say("wrote " + export.pattern_to_midi(self.pr, self.pr.pattern, os.path.expanduser(rest.strip() or "sampire.mid")))

    def do_view(self, rest, a):
        self.set_view(a[0] if a else "perf")

    def do_diag(self, rest, a):
        self.view = "diag"

    def undo(self) -> None:
        if self.pr.undo():
            self.reload_engine()
            self.say("undo")
        else:
            self.say("nothing to undo")

    def redo(self) -> None:
        if self.pr.redo():
            self.reload_engine()
            self.say("redo")

    # ------------------------------------------------------------------ drag and drop / paste
    def on_paste(self, text: str) -> None:
        """A terminal pastes the file path when you drop a file on it. Handles quotes, spaces and ~."""
        if self.cmd_mode:
            self.cmd += text.strip().replace("\n", " ")
            return
        try:
            tokens = shlex.split(text.strip())
        except ValueError:
            tokens = [text.strip()]
        loaded = 0
        for tok in tokens:
            path = os.path.expanduser(tok)
            if os.path.isdir(path):
                self.do_lib("", ["scan", path])
            elif os.path.isfile(path) and path.lower().endswith(libmod.AUDIO_EXT):
                if loaded == 0:
                    self.load_source(path)
                else:
                    a = assetmod.load_audio(path)
                    self.assign_audio(a.data[: 8 * a.sr], a.name[:8], "import", self.free_pad())
                loaded += 1
            elif os.path.isfile(path) and path.lower().endswith(".zip"):
                self.do_pack(path, [path])
            else:
                self.say("not an audio file or folder: %s" % tok[:60])
        if loaded:
            self.say("loaded %d file(s)" % loaded)

    # ------------------------------------------------------------------ keys
    def begin_command(self, prefill: str = "") -> None:
        self.cmd_mode, self.cmd = True, prefill

    def handle_key(self, ch: int) -> None:
        if ch == 3:                                          # Ctrl-C always quits, even inside the menu or command line
            self.quit = True
            return
        if self.fb is not None:
            self.fb_key(ch)
            return
        if self.menu.open:
            self.menu.key(ch)
            return
        if self.cmd_mode:
            return self._cmd_key(ch)
        if ch == -1:
            return
        if ch == curses.KEY_MOUSE:
            return self._mouse()
        if ch == ord(":") or ch == CTRL("e"):
            self.begin_command("")
            return
        if ch == ord("?") or (ch == ord("/") and self.view != "browse"):
            self.show_help = not self.show_help
            return
        if ch == 27:
            if self.show_help:
                self.show_help = False
            else:
                self.menu.show()
            return
        for i in range(8):                                   # F1..F8 switch room
            if ch == curses.KEY_F0 + 1 + i:
                self.set_view(VIEWS[i])
                return
        if ch == CTRL("n"):
            self.set_view(VIEWS[(VIEWS.index(self.view) + 1) % len(VIEWS)])
            return
        if ch in (ord("("), ord(")")):
            self.nudge_layout(self.primary[0], 0.04 if ch == ord(")") else -0.04)
            return
        if ch in (ord("{"), ord("}")):
            self.nudge_layout(self.primary[1], 0.04 if ch == ord("}") else -0.04)
            return
        if self._global_key(ch):
            return
        if self._view_key(ch):
            return
        self._pad_key(ch)                                    # pads play in every room

    def set_bank(self, i: int) -> None:
        self.bank = i % len(self.pr.banks)
        self.sel = self.bank * PADS_PER_BANK + (self.sel % PADS_PER_BANK)
        self.engine_sel_sync()

    def toggle_master_rec(self) -> None:
        if self.master_recording:
            y = self.eng.stop_master_recording()
            self.master_recording = False
            os.makedirs("recordings", exist_ok=True)
            path = os.path.join("recordings", time.strftime("take-%Y%m%d-%H%M%S.wav"))
            export.export_audio(path, y, self.pr.sr)
            self.say("saved %s (%.1fs)" % (path, len(y) / self.pr.sr))
        elif self.count_in_bars:
            self.eng.count_in(self.count_beats, play=True, record=True)       # clicks first, then the music and the recording start together
            self.master_recording = True
            self.say("count-in: %d beats, then recording (the metronome is never recorded)" % self.count_beats)
        else:
            self.eng.start_master_recording()
            self.master_recording = True
            self.say("recording the output...")

    def skipback(self) -> None:
        self.assign_audio(self.eng.skipback(30.0), "skipbk", "skipback", self.free_pad())

    def toggle_resample(self) -> None:
        if self.resampling:
            self.resampling = False
            self.assign_audio(self.eng.stop_resample(), "resamp", "resample", self.free_pad())
        else:
            self.eng.start_resample()
            self.resampling = True
            self.say("resampling the master bus; do it again to stop")

    def _global_key(self, ch: int) -> bool:
        if ch == ord(" "):
            self.toggle_play()
        elif ch == CTRL("k"):
            self.toggle_metronome()
        elif ch == CTRL("a"):
            self.cycle_count_in()
        elif ch == CTRL("d"):
            self.tap_tempo()
        elif ch in (ord("+"), ord("=")):
            self.command("bpm %.1f" % (self.pr.bpm + 1))
        elif ch in (ord("-"), ord("_")):
            self.command("bpm %.1f" % (self.pr.bpm - 1))
        elif ch == ord("["):
            self.command("swing %d" % max(self.pr.swing * 100 - 2, 0))
        elif ch == ord("]"):
            self.command("swing %d" % min(self.pr.swing * 100 + 2, 50))
        elif ch in (ord("<"), ord(">")):
            self.set_bank(self.bank + (1 if ch == ord(">") else -1))
        elif ch in (ord(","), ord(".")):
            names = list(self.pr.patterns)
            i = (names.index(self.pr.current_pattern) + (1 if ch == ord(".") else -1)) % len(names)
            self.pr.current_pattern = names[i]
            self.eng.set_pattern(names[i])
        elif ch == CTRL("g"):
            self.make_kit()
        elif ch == CTRL("p"):
            self.make_pattern()
        elif ch == CTRL("v"):
            self.command("vary")
        elif ch == CTRL("f"):
            self.command("flip")
        elif ch == CTRL("x"):
            self.pr.checkpoint()
            self.pr.pattern.clear()
        elif ch == CTRL("u"):
            self.undo()
        elif ch == CTRL("r"):
            self.redo()
        elif ch == CTRL("w"):
            self.command("save")
        elif ch == CTRL("o"):
            self.open_browser()
        elif ch == CTRL("l"):
            self.set_theme(THEME_ORDER[(THEME_ORDER.index(self.theme) + 1) % len(THEME_ORDER)])
        elif ch == CTRL("t"):
            self.toggle_master_rec()
        elif ch == CTRL("b"):
            self.skipback()
        elif ch == CTRL("y"):
            self.toggle_resample()
        else:
            return False
        return True

    def _view_key(self, ch: int) -> bool:
        v = self.view
        c = chr(ch) if 0 < ch < 256 else ""
        if v == "perf":
            if ch in (curses.KEY_UP, curses.KEY_DOWN, curses.KEY_LEFT, curses.KEY_RIGHT):
                self._arrow_perf(ch)
                return True
            if self.focus == "fx" and self.eq_key(ch):
                return True
            if ch == 9:
                self.focus = {"pads": "seq", "seq": "fx", "fx": "pads"}[self.focus]
                return True
            if ch in (10, 13, curses.KEY_ENTER):
                if self.focus == "seq":
                    if self.pr.pattern.toggle_step(self.sel, self.cur_step):
                        self.eng.trigger(self.sel, 0.9)
                else:
                    self.eng.trigger(self.sel, 1.0)
                return True
            if ch in (curses.KEY_BACKSPACE, 127, 8) and self.focus == "seq":
                e = self.seq_event()
                if e:
                    self.pr.pattern.events.remove(e)
                    self.pr.pattern.touch()
                return True
        elif v == "edit":
            if ch == curses.KEY_LEFT:
                self.ed_move(-1)
            elif ch == curses.KEY_RIGHT:
                self.ed_move(1)
            elif ch == curses.KEY_UP:
                self.ed_move(1, True)
            elif ch == curses.KEY_DOWN:
                self.ed_move(-1, True)
            elif c == "m":
                self.ed_add_marker()
            elif c == "k":
                self.ed_delete_marker()
            elif c == "h":
                self.ed_jump(-1)
            elif c == "l":
                self.ed_jump(1)
            elif c == "i":
                self.ed_zoom = min(self.ed_zoom * 2, 4096)
                self.ed_clamp()
            elif c == "u":
                self.ed_zoom = max(self.ed_zoom // 2, 1)
                self.ed_clamp()
            elif c == "p":
                self.ed_audition()
            elif c == "o":
                self.ed_apply()
            elif c == "g":
                self.ed_reset()
                self.say("%d automatic markers" % len(self.markers))
            else:
                return False
            return True
        elif v == "seq":
            steps = self.pr.pattern.steps
            if ch == curses.KEY_LEFT:
                self.cur_step = (self.cur_step - 1) % steps
            elif ch == curses.KEY_RIGHT:
                self.cur_step = (self.cur_step + 1) % steps
            elif ch in (curses.KEY_UP, curses.KEY_DOWN):
                slot = (self.sel % PADS_PER_BANK + (1 if ch == curses.KEY_DOWN else -1)) % PADS_PER_BANK
                self.sel = self.bank * PADS_PER_BANK + slot
                self.engine_sel_sync()
            elif ch in (10, 13, curses.KEY_ENTER):
                if self.pr.pattern.toggle_step(self.sel, self.cur_step):
                    self.eng.trigger(self.sel, 0.9)
            elif ch in (curses.KEY_BACKSPACE, 127, 8):
                e = self.seq_event()
                if e:
                    self.pr.pattern.events.remove(e)
                    self.pr.pattern.touch()
            elif c == "i":
                self.seq_edit("vel_up")
            elif c == "u":
                self.seq_edit("vel_down")
            elif c == "p":
                self.seq_edit("prob")
            elif c == "k":
                self.seq_edit("ratchet")
            elif c == "l":
                self.seq_edit("length")
            elif c == "\\":
                self.seq_roll = not self.seq_roll
            else:
                return False
            return True
        elif v == "mix":
            return self._mix_key(ch, c)
        elif v == "tweak":
            return self.tweak_key(ch, c)
        elif v == "create":
            if ch == curses.KEY_UP:
                self.cp_sel = (self.cp_sel - 1) % len(KIT_FIELDS)
            elif ch == curses.KEY_DOWN:
                self.cp_sel = (self.cp_sel + 1) % len(KIT_FIELDS)
            elif ch in (curses.KEY_LEFT, curses.KEY_RIGHT):
                self._cp_adjust(1 if ch == curses.KEY_RIGHT else -1)
            elif c == "g":
                self.make_kit()
            elif c == "p":
                self.make_pattern()
            elif c == "y":
                self.keep()
            elif c == "n":
                self.reject()
            elif c == "t":
                self.cp.taste = not self.cp.taste
            else:
                return False
            return True
        elif v == "browse":
            if ch == curses.KEY_UP:
                self.br_sel = max(self.br_sel - 1, 0)
            elif ch == curses.KEY_DOWN:
                self.br_sel = min(self.br_sel + 1, max(len(self.results) - 1, 0))
            elif ch == curses.KEY_PPAGE:
                self.br_sel = max(self.br_sel - 10, 0)
            elif ch == curses.KEY_NPAGE:
                self.br_sel = min(self.br_sel + 10, max(len(self.results) - 1, 0))
            elif ch in (10, 13, curses.KEY_ENTER):
                self.browse_audition()
            elif c == "o":
                self.browse_open()
            elif c == "p":
                self.browse_assign()
            elif c == "/":
                self.begin_command("find ")
            else:
                return False
            return True
        return False

    # ------------------------------------------------------------------ mixer model (a console of strips)
    def mix_strips(self) -> List[dict]:
        base = self.bank * PADS_PER_BANK
        out = []
        for slot in range(PADS_PER_BANK):
            p = self.pr.pad(base + slot)
            out.append(dict(kind="pad", id=base + slot, group="pads", name=p.name or "%02d" % (slot + 1), sub=p.label or ("" if not p.empty else "·")))
        for b in self.eng.buses:
            out.append(dict(kind="bus", id=b.index, group="bus", name=b.name, sub=("%d fx" % len(b.fx)) if b.fx else ""))
        out.append(dict(kind="send", id="a", group="send", name="Delay", sub=self.eng.fx_a.name))
        out.append(dict(kind="send", id="b", group="send", name="Reverb", sub=self.eng.fx_b.name))
        out.append(dict(kind="master", id=0, group="master", name="MASTER", sub=("%d fx" % len(self.eng.master_fx)) if self.eng.master_fx else ""))
        return out

    def strip_db(self, s: dict) -> float:
        e = self.eng
        if s["kind"] == "pad":
            return float(self.pr.pad(s["id"]).gain_db)
        if s["kind"] == "bus":
            return lin_to_db(e.buses[s["id"]].gain)
        if s["kind"] == "send":
            return lin_to_db(e.return_a if s["id"] == "a" else e.return_b)
        return lin_to_db(e.master_gain)

    def set_strip_db(self, s: dict, db: float) -> None:
        db = float(np.clip(db, -60.0, 6.0))
        e = self.eng
        if s["kind"] == "pad":
            self.pr.pad(s["id"]).gain_db = db
        elif s["kind"] == "bus":
            e.buses[s["id"]].gain = db_to_lin(db)
        elif s["kind"] == "send":
            if s["id"] == "a":
                e.return_a = db_to_lin(db)
            else:
                e.return_b = db_to_lin(db)
        else:
            e.master_gain = db_to_lin(db)
        if s["kind"] != "pad":
            e.commit_settings()

    def strip_pan(self, s: dict) -> float:
        return float(self.pr.pad(s["id"]).pan) if s["kind"] == "pad" else 0.0

    def strip_mute(self, s: dict) -> bool:
        if s["kind"] == "pad":
            return bool(self.pr.pad(s["id"]).mute)
        if s["kind"] == "bus":
            return bool(self.eng.buses[s["id"]].mute)
        return ("%s%s" % (s["kind"], s["id"])) in self._saved_levels

    def toggle_mute(self, s: dict) -> None:
        e = self.eng
        if s["kind"] == "pad":
            p = self.pr.pad(s["id"])
            p.mute = not p.mute
        elif s["kind"] == "bus":
            e.buses[s["id"]].mute = not e.buses[s["id"]].mute
            e.commit_settings()
        else:
            key = "%s%s" % (s["kind"], s["id"])
            if key in self._saved_levels:
                self.set_strip_db(s, self._saved_levels.pop(key))
            else:
                self._saved_levels[key] = self.strip_db(s)
                self.set_strip_db(s, -60.0)

    def strip_solo(self, s: dict) -> bool:
        return s["kind"] == "pad" and s["id"] in self.eng.solo_pads

    def toggle_solo(self, s: dict) -> None:
        if s["kind"] != "pad":
            return
        if s["id"] in self.eng.solo_pads:
            self.eng.solo_pads.discard(s["id"])
        else:
            self.eng.solo_pads.add(s["id"])

    def strip_level(self, s: dict):
        e = self.eng
        if s["kind"] == "pad":
            return float(e.pad_level[s["id"]]) if s["id"] < len(e.pad_level) else 0.0
        if s["kind"] == "bus":
            return float(e.bus_peak[s["id"]])
        if s["kind"] == "master":
            return (float(e.peak[0]), float(e.peak[1]))
        return 0.0

    def strip_detail(self, s: dict) -> List[str]:
        e = self.eng
        if s["kind"] == "pad":
            p = self.pr.pad(s["id"])
            return ["pad %d  %s  (%s)" % (s["id"] % PADS_PER_BANK + 1, p.name or "-", p.label or "empty"), "bus %d   gain %+.1f dB   pan %+.2f   mode %s%s" % (p.bus + 1, p.gain_db, p.pan, p.mode, "   MUTED" if p.mute else ""),
                    "sends  A %.2f   B %.2f      filter %s      lfo %s" % (p.send_a, p.send_b, p.filter_kind or "off", p.lfo_target or "off"),
                    "edits  %s" % (p.recipe.describe() if not p.empty else "-"), ":padbus N  :send a|b V  :pan V  :pfilter  :lfo"]
        if s["kind"] == "bus":
            b = e.buses[s["id"]]
            return ["bus %d  %s" % (b.index + 1, b.name), "gain %+.1f dB%s   sidechain from %s" % (lin_to_db(b.gain), "   MUTED" if b.mute else "", "-" if b.sidechain is None else "bus %d" % (b.sidechain + 1)),
                    "effects  %s" % (" > ".join(f.name for f in b.fx) or "none"), ":fx bus%d add compressor threshold_db=-20      :fx bus%d sidechain 1" % (b.index + 1, b.index + 1)]
        if s["kind"] == "send":
            f = e.fx_a if s["id"] == "a" else e.fx_b
            return ["send %s: %s" % (s["id"].upper(), f.name), "  ".join("%s=%s" % (k, ("%.2f" % v) if isinstance(v, float) else v) for k, v in f.params().items()), ":fx send_%s delay time_s=0.25" % s["id"]]
        return ["master", "effects  %s" % (" > ".join(f.name for f in e.master_fx) or "none"), "gain %+.1f dB   soft limiter always on" % lin_to_db(e.master_gain), ":fx master add eq low_db=2"]

    def _mix_key(self, ch: int, c: str) -> bool:
        strips = self.mix_strips()
        s = strips[self.mix_sel]
        if ch == curses.KEY_LEFT:
            self.mix_sel = max(self.mix_sel - 1, 0)
        elif ch == curses.KEY_RIGHT:
            self.mix_sel = min(self.mix_sel + 1, len(strips) - 1)
        elif ch == curses.KEY_HOME:
            self.mix_sel = 0
        elif ch == curses.KEY_END:
            self.mix_sel = len(strips) - 1
        elif ch == 9:
            groups = [i for i, x in enumerate(strips) if i == 0 or x["group"] != strips[i - 1]["group"]]
            nxt = [g for g in groups if g > self.mix_sel]
            self.mix_sel = nxt[0] if nxt else 0
        elif ch in (curses.KEY_UP, curses.KEY_DOWN):
            self.set_strip_db(s, self.strip_db(s) + (1.0 if ch == curses.KEY_UP else -1.0))
        elif ch in (curses.KEY_PPAGE, curses.KEY_NPAGE):
            self.set_strip_db(s, self.strip_db(s) + (6.0 if ch == curses.KEY_PPAGE else -6.0))
        elif c == "0":
            self.set_strip_db(s, 0.0)
        elif c == "m":
            self.toggle_mute(s)
        elif c == "o":
            self.toggle_solo(s)
        elif c in ("h", "l") and s["kind"] == "pad":
            p = self.pr.pad(s["id"])
            p.pan = float(np.clip(p.pan + (-0.1 if c == "h" else 0.1), -1, 1))
        elif c == "k" and s["kind"] == "bus":
            self.eng.buses[s["id"]].fx.clear()
            self.eng.commit_settings()
        else:
            return False
        s = strips[self.mix_sel]
        if s["kind"] == "pad":
            self.sel = s["id"]
            self.engine_sel_sync()
        return True

    def _cp_adjust(self, d: int) -> None:
        f, cp = KIT_FIELDS[self.cp_sel], self.cp
        if f == "pads":
            cp.pads = int(np.clip(cp.pads + d, 2, 16))
        elif f == "mode":
            cp.mode = MODES[(MODES.index(cp.mode) + d) % len(MODES)]
        elif f == "prefer":
            cp.prefer = PREFERS[(PREFERS.index(cp.prefer) + d) % len(PREFERS)]
        elif f == "length":
            cp.length = LENGTHS[(LENGTHS.index(cp.length) + d) % len(LENGTHS)]
        elif f == "style":
            self.pat_style = STYLES[(STYLES.index(self.pat_style) + d) % len(STYLES)]
        elif f == "taste":
            cp.taste = not cp.taste
        else:
            setattr(cp, f, float(np.clip(getattr(cp, f) + 0.1 * d, 0.0, 1.0)))

    def _arrow_perf(self, ch: int) -> None:
        if self.focus == "pads":
            slot = self.sel % PADS_PER_BANK
            r, c = divmod(slot, PAD_COLS)
            if ch == curses.KEY_UP:
                r = (r - 1) % PAD_ROWS
            elif ch == curses.KEY_DOWN:
                r = (r + 1) % PAD_ROWS
            elif ch == curses.KEY_LEFT:
                c = (c - 1) % PAD_COLS
            else:
                c = (c + 1) % PAD_COLS
            self.sel = self.bank * PADS_PER_BANK + r * PAD_COLS + c
            self.engine_sel_sync()
        else:
            steps = self.pr.pattern.steps
            if ch == curses.KEY_LEFT:
                self.cur_step = (self.cur_step - 1) % steps
            elif ch == curses.KEY_RIGHT:
                self.cur_step = (self.cur_step + 1) % steps
            else:
                slot = (self.sel % PADS_PER_BANK + (1 if ch == curses.KEY_DOWN else -1)) % PADS_PER_BANK
                self.sel = self.bank * PADS_PER_BANK + slot
                self.engine_sel_sync()

    def _pad_key(self, ch: int) -> None:
        if not (0 < ch < 256 and chr(ch).lower() in PAD_KEYS):
            return
        slot = PAD_KEYS.index(chr(ch).lower())
        vel = 1.0 if chr(ch).islower() else 0.55
        cp = next((p for p in self.pr.all_pads() if p.chromatic and not p.empty), None)
        if cp is not None:
            self.eng.trigger(cp.index, vel, {"pitch": float(slot - 4)})
            return
        gi = self.bank * PADS_PER_BANK + slot
        self.sel = gi
        self.engine_sel_sync()
        self.eng.trigger(gi, vel)

    def _cmd_key(self, ch: int) -> None:
        if ch == 27:
            self.cmd_mode = False
        elif ch in (10, 13, curses.KEY_ENTER):
            self.cmd_mode = False
            self.command(self.cmd)
        elif ch in (curses.KEY_BACKSPACE, 127, 8):
            self.cmd = self.cmd[:-1]
        elif ch == curses.KEY_UP and self.history:
            self.hist_i = (self.hist_i + 1) % len(self.history)
            self.cmd = self.history[-self.hist_i]
        elif 32 <= ch < 127 or ch > 160:
            try:
                self.cmd += chr(ch)
            except ValueError:
                pass

    # ------------------------------------------------------------------ layout, theme, samples
    def nudge_layout(self, key: str, delta: float) -> None:
        from .views import DEFAULT_LAYOUT

        cur = self.lay.get(key, DEFAULT_LAYOUT.get(key, 0.5))
        self.lay[key] = float(np.clip(cur + delta, 0.15, 0.88))
        self.cfg["layout"] = dict(self.lay)

    def reset_layout(self) -> None:
        self.lay = {}
        self.cfg["layout"] = {}
        self.say("panels reset")

    def set_theme(self, name: str) -> None:
        if name in THEMES:
            self.theme = name
            self.cfg["theme"] = name
            self.colors_dirty = True

    def set_bg(self, flag: bool) -> None:
        self.use_bg = bool(flag)
        self.cfg["bg"] = self.use_bg
        self.colors_dirty = True

    def load_onboard(self, name: str) -> None:
        e = samples.find(name)
        if e is None:
            raise ValueError("no onboard sample named %r (:samples lists them)" % name)
        a = assetmod.load_audio(str(samples.samples_dir() / e["file"]))
        a.name = e["name"]
        a.meta["onboard"] = True
        if e.get("kind") in ("oneshot", "machine", "sfx") or a.duration < 1.5:
            self.assign_audio(a.data, e["name"][:8], "import", self.sel)           # a short sound goes on the selected pad
            p = self.pad
            p.label = e.get("label", p.label) or p.label
            self.eng.trigger(self.sel, 1.0)
            return
        self.use_source(a, hint=e)
        if not self.pr.pattern.events and e.get("kind") != "oneshot":
            self.make_pattern("break" if {"kick", "snare"} <= {p.label for p in self.pr.banks[self.bank].pads} else "chops")
        self.say("%s: %s" % (e["name"], e.get("about", "")))

    def preview_onboard(self, name: str) -> None:
        e = samples.find(name)
        if e is None:
            return
        a = assetmod.load_audio(str(samples.samples_dir() / e["file"]))
        self.eng.audition(a.data[: 6 * a.sr])

    def onboard_info(self, path: str) -> Optional[dict]:
        try:
            rel = os.path.relpath(path, str(samples.samples_dir()))
        except ValueError:
            return None
        return next((e for e in samples.manifest() if e["file"] == rel), None)

    def load_clip(self, name: str) -> None:
        self.say("fetching clip %r (first use downloads it)..." % name)

        def work():
            try:
                self.pending_source = clips.resolve(name)
            except Exception as exc:  # noqa: BLE001
                self.say("clip failed: %s" % exc)

        threading.Thread(target=work, daemon=True).start()

    def chop_labels(self, regs) -> List[str]:
        a = self.source
        key = (self.source_id, tuple(regs))
        if self._chop_cache[0] != key:
            labs = [analysis.classify_sample(a.data[s:e][: a.sr // 2], a.sr) for s, e in regs] if a is not None else []
            self._chop_cache = (key, labs)
        return self._chop_cache[1]

    def do_demo(self, rest, a):
        name = a[0] if a else samples.DEFAULT
        try:
            self.load_onboard(name)
        except Exception as exc:  # noqa: BLE001
            self.say("onboard sample unavailable (%s): using the built-in synthetic break" % exc)
            self.use_source(assetmod.asset_from_array(demo.drum_break(92.0, 2, with_melody=True), "demo-break", origin="demo"))

    def do_samples(self, rest, a):
        if a:
            return self.load_onboard(a[0])
        self.menu.show()
        self.menu.push("Samples", self.menu.samples_menu)

    def do_clip(self, rest, a):
        if not a:
            self.say("clips: " + ", ".join(sorted(clips.library())))
            return
        self.load_clip(a[0])

    def do_layout(self, rest, a):
        if a and a[0] == "reset":
            self.reset_layout()
        else:
            self.say("layout: %s   (drag borders, ( ) { }, or :layout reset)" % ", ".join("%s=%.2f" % kv for kv in self.lay.items()) if self.lay else "layout is at its defaults (drag borders, ( ) { })")

    def do_theme(self, rest, a):
        if a and a[0] in THEMES:
            self.set_theme(a[0])
        elif a and a[0] in ("bg", "background"):
            self.set_bg((a[1] != "false") if len(a) > 1 else not self.use_bg)
        else:
            self.say("themes: " + ", ".join(THEME_ORDER))

    def do_menu(self, rest, a):
        self.menu.show()

    # ------------------------------------------------------------------ mouse
    def _mouse(self) -> None:
        try:
            _, mx, my, _, b = curses.getmouse()
        except curses.error:
            return
        self.on_mouse(mx, my, b)

    def _frac(self, kind: str, mx: int, my: int, key: str, origin: int, extent: int) -> None:
        pos = (my if kind == "h" else mx) - origin
        self.lay[key] = float(np.clip(pos / float(max(extent, 1)), 0.15, 0.88))
        self.cfg["layout"] = dict(self.lay)

    def on_mouse(self, mx: int, my: int, b: int) -> None:
        if self.fb is not None:
            self.fb_mouse(mx, my, b)
            return
        if self.menu.open:
            self.menu.mouse(mx, my, b)
            return
        ctx = self.ctx
        if ctx is None:
            return
        P = getattr(curses, "BUTTON1_PRESSED", 0)
        R = getattr(curses, "BUTTON1_RELEASED", 0)
        C = getattr(curses, "BUTTON1_CLICKED", 0)
        D = getattr(curses, "BUTTON1_DOUBLE_CLICKED", 0)
        UP, DOWN = getattr(curses, "BUTTON4_PRESSED", 0), getattr(curses, "BUTTON5_PRESSED", 0)
        moving = b & getattr(curses, "REPORT_MOUSE_POSITION", 0)
        # drags in progress
        if self.drag is not None:
            kind = self.drag[0]
            if kind in ("h", "v"):
                _, key, origin, extent = self.drag
                self._frac(kind, mx, my, key, origin, extent)
            elif kind == "fader":
                _, idx, y0, h = self.drag
                strips = self.mix_strips()
                self.set_strip_db(strips[idx], pos_to_db((y0 + h - 1 - my) / float(max(h - 1, 1))))
            elif kind == "knob":
                _, idx, y_start, n0 = self.drag
                ks = self.knob_list()
                if idx < len(ks):
                    ks[idx].set_norm(n0 + (y_start - my) * 0.03) if not ks[idx].options else ks[idx].set_norm(n0 + (y_start - my) * 0.12)
            elif kind == "eq":
                _, band, gy, gx, gh, gw = self.drag
                self._eq_from_mouse(band, mx, my, gy, gx, gh, gw)
            if (b & R) and not moving:
                self.drag = None
            return
        if b & (UP | DOWN):
            step = 1.0 if (b & UP) else -1.0
            for kind, y, x, h, w, data in reversed(ctx.hits):
                if y <= my < y + h and x <= mx < x + w:
                    if kind == "fader":
                        s = self.mix_strips()[data]
                        self.set_strip_db(s, self.strip_db(s) + step)
                        return
                    if kind == "bpm":
                        self.set_tempo(self.pr.bpm + step)
                        return
                    if kind == "knob":
                        ks = self.knob_list()
                        if data < len(ks):
                            self.kn_sel = data
                            ks[data].nudge(step)
                        return
                    if kind == "brow":
                        self.br_sel = int(np.clip(self.br_sel - step, 0, max(len(self.results) - 1, 0)))
                        return
            if self.view == "browse":
                self.br_sel = int(np.clip(self.br_sel - step, 0, max(len(self.results) - 1, 0)))
            return
        if not (b & (P | C | D)):
            return
        for orient, pos, a0, a1, key, origin, extent in ctx.borders:
            if orient == "h" and my in (pos - 1, pos) and a0 <= mx < a1:
                self.drag = ("h", key, origin, extent)
                return
            if orient == "v" and mx in (pos - 1, pos) and a0 <= my < a1:
                self.drag = ("v", key, origin, extent)
                return
        for kind, y, x, h, w, data in reversed(ctx.hits):
            if not (y <= my < y + h and x <= mx < x + w):
                continue
            if kind == "tab":
                self.set_view(data)
            elif kind == "pad":
                self.sel = data
                self.engine_sel_sync()
                if self.view == "perf":
                    self.eng.trigger(data, 1.0)
            elif kind == "steprow":
                self.sel = data
                self.engine_sel_sync()
            elif kind == "grid" and self.grid_geom:
                gy, gx, rh, cw, start, vis, r0, nrows = self.grid_geom
                col, row = (mx - gx) // max(cw, 1), (my - gy) // max(rh, 1)
                step = start + col
                if 0 <= col < vis and step < self.pr.pattern.steps and 0 <= row < nrows:
                    self.sel = self.bank * PADS_PER_BANK + r0 + row
                    self.cur_step = step
                    self.focus = "seq"
                    self.engine_sel_sync()
                    self.pr.checkpoint()
                    if self.pr.pattern.toggle_step(self.sel, step):
                        self.eng.trigger(self.sel, 0.9)
            elif kind == "fader":
                strips = self.mix_strips()
                self.mix_sel = data
                if strips[data]["kind"] == "pad":
                    self.sel = strips[data]["id"]
                    self.engine_sel_sync()
                if b & D:
                    self.set_strip_db(strips[data], 0.0)
                else:
                    self.set_strip_db(strips[data], pos_to_db((y + h - 1 - my) / float(max(h - 1, 1))))
                    self.drag = ("fader", data, y, h)
            elif kind in ("mute", "solo", "strip", "pan"):
                strips = self.mix_strips()
                s = strips[data]
                self.mix_sel = data
                if s["kind"] == "pad":
                    self.sel = s["id"]
                    self.engine_sel_sync()
                if kind == "mute":
                    self.toggle_mute(s)
                elif kind == "solo":
                    self.toggle_solo(s)
                elif kind == "pan" and s["kind"] == "pad":
                    self.pr.pad(s["id"]).pan = float(np.clip((mx - x) / max(w - 1, 1) * 2 - 1, -1, 1))
            elif kind == "bpm":
                if b & D:
                    self.tap_tempo()
                else:
                    self.begin_command("bpm ")
            elif kind == "metro":
                self.toggle_metronome()
            elif kind == "count":
                self.cycle_count_in()
            elif kind == "knob":
                ks = self.knob_list()
                if data < len(ks):
                    self.kn_sel = data
                    if b & D:
                        ks[data].reset()
                    else:
                        self.drag = ("knob", data, my, ks[data].norm())
            elif kind == "eq":
                band = self._nearest_band(mx, y, x, h, w)
                self.focus = "fx"
                self._eq_from_mouse(band, mx, my, y, x, h, w)
                self.drag = ("eq", band, y, x, h, w)
            elif kind == "insert":
                self.ins_sel = data
            elif kind == "param":
                self.cp_sel = data
                self._cp_adjust(1 if mx > x + w // 2 else -1)
            elif kind == "brow":
                self.br_sel = data
                if b & D:
                    self.browse_audition()
            elif kind == "wave" and self.source is not None:
                s0, span = data
                self.ed_cursor = int(s0 + (mx - x) / max(w - 1, 1) * span)
                self.ed_clamp()
            return

    # -- parametric EQ on the curve: x is frequency (log 20 Hz..20 kHz), y is gain (+-15 dB)
    EQ_F0, EQ_F1, EQ_DB = 20.0, 20000.0, 15.0

    def _eq_xy(self, f: float, g: float, gy: int, gx: int, gh: int, gw: int):
        x = gx + (np.log(f / self.EQ_F0) / np.log(self.EQ_F1 / self.EQ_F0)) * (gw - 1)
        y = gy + (1.0 - (g + self.EQ_DB) / (2 * self.EQ_DB)) * (gh - 1)
        return x, y

    def _nearest_band(self, mx: int, gy: int, gx: int, gh: int, gw: int) -> int:
        sp = self.peq_spec()
        if sp is None:
            return self.eq_band
        xs = [self._eq_xy(sp["b%d_hz" % n], 0.0, gy, gx, gh, gw)[0] for n in range(1, 5)]
        return int(np.argmin([abs(mx - x) for x in xs]))

    def _eq_from_mouse(self, band: int, mx: int, my: int, gy: int, gx: int, gh: int, gw: int) -> None:
        f = self.EQ_F0 * (self.EQ_F1 / self.EQ_F0) ** (float(np.clip((mx - gx) / max(gw - 1, 1), 0, 1)))
        g = (1.0 - float(np.clip((my - gy) / max(gh - 1, 1), 0, 1))) * 2 * self.EQ_DB - self.EQ_DB
        self.eq_set(band, freq=f, gain=g)

    # ------------------------------------------------------------------ periodic
    def tick(self) -> None:
        if self._edit_pending and self.auto_audition and self.view == "tweak" and time.time() - self._edit_t > 0.4 and not self.loop_preview:
            self._edit_pending = False
            if not self.pad.empty and not any(v.pad == self.sel for v in self.eng.voices):
                self.eng.trigger(self.sel, 0.9)
        elif self._edit_pending and time.time() - self._edit_t > 5:
            self._edit_pending = False
        if self.loop_preview and (self.view != "tweak" or self.pad.empty):
            self.loop_preview = False
            self.eng.release(self.sel)
        t = self.eng.thresh
        if t is not None and t.state == "done":
            self.eng.thresh = None
            self.assign_audio(t.result(), "sample", "record", self.thresh_target)
        if self.pending_source:
            path, self.pending_source = self.pending_source, None
            try:
                self.load_source(path)
            except Exception as exc:  # noqa: BLE001
                self.say("could not load the clip: %s" % exc)
        if self.eng.active_bank != self.bank and self.eng.active_bank < len(self.pr.banks):
            self.set_bank(self.eng.active_bank)
