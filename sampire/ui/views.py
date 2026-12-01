"""Every workspace, drawn with boxes like DanEQ: header, tabs, resizable panels, footer. Part 1: frame and Perform."""

from __future__ import annotations

import curses
import sys
import time
from typing import List

import numpy as np

from .. import __version__
from ..config import PAD_COLS, PAD_ROWS, PADS_PER_BANK
from ..sequencer import ticks_to_bar_beat
from . import braille
from .widgets import BLOCKS, Ctx, db_to_pos, lin_to_db, short

VIEWS = ["perf", "edit", "seq", "mix", "create", "browse", "diag"]
TITLES = {"perf": "Perform", "edit": "Edit", "seq": "Sequence", "mix": "Mixer", "create": "Create", "browse": "Library", "diag": "Diagnostics"}
PAD_KEYS = "123456qwertyasdfghzxcvbn"
DEFAULT_LAYOUT = {"perf_h": 0.56, "perf_v": 0.56, "seq_v": 0.74, "edit_h": 0.60, "mix_h": 0.72, "create_v": 0.5, "browse_v": 0.64}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def lay(app, key):
    return app.lay.get(key, DEFAULT_LAYOUT[key])


def draw(scr, app, colors) -> Ctx:
    scr.erase()
    if colors.bg != colors.default_bg:
        scr.bkgd(" ", colors.screen)
    c = Ctx(scr, app, colors)
    if c.H < 24 or c.W < 80:
        c.put(0, 0, "terminal too small: SAMPire needs 80x24 (this one is %dx%d)" % (c.W, c.H), colors.warn)
        scr.refresh()
        return c
    header(c)
    tabs(c)
    {"perf": perf, "edit": edit, "seq": sequence, "mix": mixer, "create": create, "browse": browse, "diag": diag}[app.view](c)
    footer(c)
    if app.show_help:
        help_box(c)
    if app.menu.open:
        app.menu.draw(c)
    scr.refresh()
    return c


# ------------------------------------------------------------------------------- frame
def chip(c: Ctx, x: int, y: int, label: str, attr: int) -> int:
    c.put(y, x, "[", c.c.border)
    c.put(y, x + 1, label, attr)
    c.put(y, x + 1 + len(label), "]", c.c.border)
    return x + len(label) + 3


def header(c: Ctx) -> None:
    app, e, pr, k = c.app, c.app.eng, c.app.pr, c.c
    c.put(0, 1, " SAMPIRE ", k.fill(k.accent_idx, 16) | curses.A_BOLD)
    c.put(0, 11, "v%s" % __version__, k.dim)
    lt = e.sched.local_tick(e.frame) if e.playing else None
    pos = "%d.%d.%d" % ticks_to_bar_beat(lt[1]) if lt else "-.-.-"
    x = 18
    x = chip(c, x, 0, "> PLAY" if e.playing else "■ STOP", k.ok if e.playing else k.dim)
    if e.rec_arm:
        x = chip(c, x, 0, "● REC", k.warn)
    x = chip(c, x, 0, "%.1f BPM" % pr.bpm, k.text)
    x = chip(c, x, 0, "swing %d%%" % round(pr.swing * 100), k.dim)
    x = chip(c, x, 0, "%s %s" % (pr.current_pattern, pos), k.accent)
    x = chip(c, x, 0, "bank %s" % pr.banks[app.bank].name, k.accent)
    if e.external_sync:
        x = chip(c, x, 0, "EXT CLOCK", k.warn)
    if app.master_recording:
        x = chip(c, x, 0, "● OUT-REC", k.warn)
    info = app.backend.info() if app.backend else {"name": "none", "cpu": 0}
    cpu = max(e.cpu, info.get("cpu", 0))
    right = []
    right.append(("%s" % short(info["name"], 18), k.dim))
    right.append(("dsp %2.0f%%" % (cpu * 100), k.warn if cpu > 0.7 else k.ok))
    right.append(("vox %d" % e.voice_count, k.dim))
    if e.underruns:
        right.append(("xr %d" % e.underruns, k.warn))
    total = sum(len(t) + 3 for t, _ in right)
    rx = max(c.W - total - 1, x + 1)
    for t, a in right:
        rx = chip(c, rx, 0, t, a)


def tabs(c: Ctx) -> None:
    k, app = c.c, c.app
    x = 1
    for i, v in enumerate(VIEWS):
        label = " F%d %s " % (i + 1, TITLES[v])
        cur = v == app.view
        c.put(1, x, label, (k.fill(k.accent_idx, 16) | curses.A_BOLD) if cur else k.dim)
        c.hit("tab", 1, x, 1, len(label), v)
        x += len(label) + 1
    # master meter on the right of the tab row, only when there is room for it
    e = app.eng
    lw = 10
    need = 2 * (lw + 5)
    if c.W - x >= need + 2:
        for i, pk in enumerate(e.peak):
            bx = c.W - need + i * (lw + 5)
            n = int(round(min(max((lin_to_db(pk) + 48) / 48, 0), 1) * lw))
            c.put(1, bx, "LR"[i], k.dim)
            for j in range(n):
                c.put(1, bx + 2 + j, "█", k.at(0.2 + 0.8 * j / lw))
            c.put(1, bx + 2 + n, "░" * (lw - n), k.dim)


HINTS = {
    "perf": "pads 123456 qwerty asdfgh zxcvbn │ Space play │ Tab steps │ ^G kit ^P pattern │ ^T rec │ : cmd │ ? keys │ Esc menu",
    "edit": "m marker  k delete  h/l jump  i/u zoom  arrows move  p audition  o chops→pads  g auto  │ ( ) resize  │ Esc menu",
    "seq": "Enter step  u/i velocity  p prob  k ratchet  l length  \\ roll view  pads play  │ ( ) { } resize  │ Esc menu",
    "mix": "←→ strip  ↑↓ fader  PgUp/PgDn 6dB  0 unity  m mute  s solo  a/d pan  Tab group  │ wheel/drag faders  │ Esc menu",
    "create": "↑↓ param  ←→ change  g kit  p pattern  y keep  n reject  t taste  │ :prompt TEXT │ Esc menu",
    "browse": "↑↓ select  Enter preview  o open as source  a assign to pad  / search  │ :similar :tag :rate :fav │ Esc menu",
    "diag": ":midi ports  :lib info  :backend  :steal quietest  :view perf  │ Esc menu",
}


def footer(c: Ctx) -> None:
    app, k = c.app, c.c
    y = c.H - 1
    c.fill(y, 0, 1, c.W, k.text)
    if app.cmd_mode:
        c.put(y, 0, ":" + app.cmd + "█", k.accent)
        return
    if app.flash_msg and time.time() < app.flash_until:
        c.put(y, 1, short(app.flash_msg, c.W - 3), k.accent)
        return
    c.put(y, 1, short(HINTS[app.view], c.W - 3), k.dim)


def help_box(c: Ctx) -> None:
    from .app import HELP

    k = c.c
    w = min(c.W - 6, 112)
    h = min(len(HELP) + 4, c.H - 4)
    y, x = (c.H - h) // 2, (c.W - w) // 2
    c.fill(y, x, h, w, k.text)
    c.box(y, x, h, w, "Keys", "Esc closes")
    for i, line in enumerate(HELP[: h - 3]):
        c.put(y + 1 + i, x + 2, short(line, w - 4), k.text)


# ------------------------------------------------------------------------------- shared widgets
def pad_flash(app, gi: int) -> float:
    e = app.eng
    age = (e.frame - e.flash.get(gi, -10 ** 9)) / float(e.sr)
    return max(0.0, 1.0 - age / 0.35) if age < 0.35 else 0.0


def draw_pads(c: Ctx, y: int, x: int, h: int, w: int) -> None:
    """24 solid pads (6 x 4). They fill the space they are given; each is colored by what is on it."""
    app, e, pr, k = c.app, c.app.eng, c.app.pr, c.c
    cw, ch = max(w // PAD_COLS, 4), max(h // PAD_ROWS, 1)
    ox = x + max((w - cw * PAD_COLS) // 2, 0)
    oy = y + max((h - ch * PAD_ROWS) // 2, 0)
    gap_x = 1
    gap_y = 1 if ch >= 4 else 0
    pw, ph = cw - gap_x, max(ch - gap_y, 1)
    app.pad_geom = (ox, oy, cw, ch)
    for slot in range(PADS_PER_BANK):
        r, col = divmod(slot, PAD_COLS)
        gi = app.bank * PADS_PER_BANK + slot
        pad = pr.pad(gi)
        px, py = ox + col * cw, oy + r * ch
        base = 236 if pad.empty else k.label_idx(pad.label or "perc")
        if not pad.empty and pad.mode == "loop":
            base = k.label_idx("loop")
        lvl = float(e.pad_level[gi]) if gi < len(e.pad_level) else 0.0
        f = max(pad_flash(app, gi), min(lvl * 1.2, 0.8))
        idx = k.lit(base, 0.6 * f) if not pad.empty else base
        if gi == app.sel and not pad.empty:
            idx = k.lit(idx, 0.28)
        if pad.mute:
            idx = k.shade(idx, 0.7)
        attr = k.fill(idx) | (curses.A_BOLD if (gi == app.sel) else 0)
        for rr in range(ph):
            c.put(py + rr, px, " " * pw, attr)
        sel = gi == app.sel
        if sel:
            for rr in range(ph):
                c.put(py + rr, px, "▌", k.accent)
                c.put(py + rr, px + pw - 1, "▐", k.accent)
        keyc = PAD_KEYS[slot].upper()
        num = "%02d" % (slot + 1)
        flags = ("M" if pad.mute else "") + ("S" if gi in e.solo_pads else "") + ("C" if pad.chromatic else "") + ("~" if pad.lfo_target else "") + ("f" if pad.filter_kind else "") + (str(pad.bus + 1) if pad.bus else "")
        if ph == 1:
            c.put(py, px + 1, short("%s %s" % (num, pad.name or ""), pw - 2), attr)
        else:
            c.put(py, px + 1, ("▶" if sel else " ") + "%s %s" % (num, keyc), attr)
            if flags:
                c.put(py, px + pw - 1 - len(flags), flags, attr)
            c.center(py + (ph - 1) // 2, px, pw, short(pad.name or ("·" if pad.empty else "?"), pw - 2), attr | curses.A_BOLD)
            if ph >= 3:
                lab = pad.label or ("empty" if pad.empty else "")
                c.center(py + ph - 1, px, pw, short(lab, pw - 2), attr)
        c.hit("pad", py, px, ph, pw, gi)
        # play position as a bright line along the bottom edge of a playing pad
        for v in e.voices:
            if v.pad == gi and len(v.data) and ph >= 2:
                n = int(min(v.pos / len(v.data), 1.0) * pw)
                c.put(py + ph - 1, px, "▀" * n, k.text | curses.A_BOLD)
                break


def seq_rows_window(app, nrows: int):
    slot = app.sel % PADS_PER_BANK
    r0 = clamp(slot - nrows // 2, 0, max(PADS_PER_BANK - nrows, 0))
    return r0, min(nrows, PADS_PER_BANK)


def draw_steps(c: Ctx, y: int, x: int, h: int, w: int, roll: bool = False, show_vel_lane: bool = False) -> None:
    """The step grid: label column, beat ruler, one row per pad, solid cells colored by velocity."""
    app, e, pr, k = c.app, c.app.eng, c.app.pr, c.c
    pat = pr.pattern
    steps = pat.steps
    lt = e.sched.local_tick(e.frame) if e.playing else None
    play_step = int(lt[1] // pat.step_ticks) if (lt and lt[0] == pat.name) else -1
    lw = 10 if w > 110 else 8
    vis = steps
    for cand in (steps, 32, 16):
        if cand <= steps and (w - lw - 1) // cand >= 3:
            vis = cand
            break
    else:
        vis = 16
    vis = min(vis, steps)
    cw = clamp((w - lw - 1) // max(vis, 1), 2, 16)
    ref = app.cur_step if (app.focus == "seq" or app.view == "seq") else (play_step if play_step >= 0 else 0)
    start = (ref // vis) * vis
    avail = h - 1
    rh = 2 if avail >= 2 * PADS_PER_BANK + 1 else 1
    nrows = min(PADS_PER_BANK, avail // rh)
    r0, nrows = seq_rows_window(app, nrows)
    base = app.bank * PADS_PER_BANK
    # ruler
    for kk in range(vis):
        st = start + kk
        if st >= steps:
            break
        sx = x + lw + kk * cw
        if st % 4 == 0:
            c.put(y, sx, "%d" % (st // 4 + 1), k.accent if st % 16 == 0 else k.text)
        elif cw >= 4:
            c.put(y, sx, "·", k.dim)
    c.put(y, x, short("%s  %d bars" % (pat.name, pat.bars), lw - 1), k.dim)
    # events per pad
    evmap = {}
    for ev in pat.events:
        evmap.setdefault(ev.pad, {})[int(round(ev.tick / pat.step_ticks)) % steps] = ev
    for rr in range(nrows):
        slot = r0 + rr
        gi = base + slot
        pad = pr.pad(gi)
        ry = y + 1 + rr * rh
        sel = gi == app.sel
        lab_attr = k.fill(k.accent_idx, 16) | curses.A_BOLD if sel else (k.text if not pad.empty else k.dim)
        c.put(ry, x, ("%02d %s" % (slot + 1, pad.name or ""))[: lw - 1].ljust(lw - 1), lab_attr)
        c.hit("steprow", ry, x, rh, lw - 1, gi)
        evs = evmap.get(gi, {})
        parts = []
        lens = {}
        for st, ev in evs.items():
            if ev.length:
                for j in range(1, max(ev.length // pat.step_ticks, 1)):
                    lens[(st + j) % steps] = ev
        hue = k.label_idx(pad.label or "perc") if not pad.empty else 238
        for kk in range(vis):
            st = start + kk
            if st >= steps:
                break
            ev = evs.get(st)
            col = (app.focus == "seq" or app.view == "seq") and sel and st == app.cur_step
            playing = st == play_step
            if ev is not None:
                frac = 0.35 + 0.65 * min(max(ev.vel, 0.0), 1.0)
                idx = k.lit(k.idx_at(frac), 0.7 if playing else 0.0)
                txt = " " * cw
                mark = ""
                if ev.ratchet > 1:
                    mark = str(min(ev.ratchet, 9))
                elif ev.prob < 1.0:
                    mark = "?"
                if mark:
                    txt = (" " * ((cw - 1) // 2) + mark).ljust(cw)
                attr = k.fill(idx)
                if roll:
                    ch = BLOCKS[int(min(max(ev.vel, 0), 1) * 7) + 1]
                    txt = ch * cw
                    attr = k.at(0.35 + 0.65 * ev.vel)
                if col:
                    attr = k.fill(k.accent_idx, 16)
                # one-column gap on the right so neighbouring hits read as separate squares
                if cw >= 3 and not roll:
                    parts.append((txt[:-1], attr))
                    parts.append((" ", k.dim))
                else:
                    parts.append((txt, attr))
            elif st in lens:
                parts.append((" " * cw, k.fill(k.shade(hue, 0.5))))
            else:
                if col:
                    parts.append((" " * (cw - 1) + " ", k.fill(k.accent_idx, 16)))
                elif playing:
                    parts.append((" " * cw, k.fill(237)))
                else:
                    dot = "·" if st % 4 else "┊"
                    parts.append((dot.center(cw), k.dim if st % 4 else k.border))
        c.runs(ry, x + lw, parts)
        if rh == 2:
            c.put(ry + 1, x + lw, " " * (min(vis, steps - start) * cw), 0)
    if steps > vis:
        c.put(y, x + w - 14, "page %d/%d" % (start // vis + 1, (steps + vis - 1) // vis), k.dim)
    # click-to-toggle region for the whole grid
    app.grid_geom = (y + 1, x + lw, rh, cw, start, vis, r0, nrows)
    c.hit("grid", y + 1, x + lw, nrows * rh, vis * cw, None)


def draw_wave(c: Ctx, y: int, x: int, h: int, w: int) -> None:
    app, e = c.app, c.app.eng
    pad = app.pad
    key = (pad.render_key(), w, h, id(pad.sample), app.source_id, c.c.theme)
    if key != getattr(app, "_wave_key", None):
        app._wave_key = key
        if pad.sample is not None:
            cv = braille.waveform(pad.sample, w, h)
        elif app.source is not None:
            cv = braille.waveform(app.source.data, w, h)
            braille.markers(cv, app.source.analysis.get("onsets", [])[:240], app.source.frames)
        else:
            cv = braille.waveform(np.zeros((0, 2)), w, h)
        app._wave_rows = cv.rows()
    for i, row in enumerate(app._wave_rows):
        c.put(y + i, x, row, c.c.curve if pad.sample is not None else c.c.dim)
    for v in e.voices:
        if v.pad == app.sel and len(v.data):
            px = x + int(min(v.pos / len(v.data), 1.0) * (w - 1))
            for i in range(h):
                c.put(y + i, px, "│", c.c.accent)


def inspector_lines(app) -> List[tuple]:
    p = app.pad
    e = app.eng
    rows = [("name", p.name or "-"), ("label", p.label or "-"), ("mode", p.mode), ("bus", str(p.bus + 1)),
            ("gain", "%+.1f dB" % p.gain_db), ("pan", "%+.2f" % p.pan), ("pitch", "%+.1f st" % (p.pitch + p.fine / 100.0)),
            ("env", "A%.0f D%.0f S%.0f%% R%.0f ms" % (p.attack * 1000, p.decay * 1000, p.sustain * 100, p.release * 1000)),
            ("filter", ("%s %.0f Hz" % (p.filter_kind, p.filter_cut)) if p.filter_kind else "off"),
            ("lfo", ("%s %.1f Hz x%.2f" % (p.lfo_target, p.lfo_rate, p.lfo_depth)) if p.lfo_target else "off"),
            ("choke", str(p.choke_group or "-")), ("sends", "A %.2f  B %.2f" % (p.send_a, p.send_b)),
            ("edits", p.recipe.describe() if not p.empty else "-")]
    return rows


def perf(c: Ctx) -> None:
    app, k = c.app, c.c
    y0, bh, W = 2, c.H - 3, c.W
    top_h = clamp(int(bh * lay(app, "perf_h")), 12, bh - 8)
    left_w = clamp(int(W * lay(app, "perf_v")), 36, W - 30)
    c.border("h", y0 + top_h, 0, W, "perf_h", y0, bh)
    c.border("v", left_w, y0, y0 + top_h, "perf_v", 0, W)
    app.primary = ("perf_h", "perf_v")
    c.box(y0, 0, top_h, left_w, "Pads", "bank %s  < >" % app.pr.banks[app.bank].name, active=app.focus == "pads")
    draw_pads(c, y0 + 1, 1, top_h - 2, left_w - 2)
    rw = W - left_w
    wave_h = clamp((top_h * 3) // 5, 6, top_h - 6)
    pad = app.pad
    c.box(y0, left_w, wave_h, rw, "Waveform", short(("pad %d %s" % (pad.index % PADS_PER_BANK + 1, pad.name)) if not pad.empty else (app.source.name if app.source else "no sample"), 30))
    draw_wave(c, y0 + 1, left_w + 1, wave_h - 2, rw - 2)
    ih = top_h - wave_h
    c.box(y0 + wave_h, left_w, ih, rw, "Pad", short(pad.recipe.describe() if not pad.empty else "empty", rw - 16))
    rows = inspector_lines(app)
    colw = max((rw - 4) // 2, 20)
    for i, (kk, vv) in enumerate(rows[:-1]):
        cy, cx = y0 + wave_h + 1 + i % max(ih - 2, 1), left_w + 2 + (i // max(ih - 2, 1)) * colw
        if cy < y0 + top_h - 1 and cx + 12 < W:
            c.put(cy, cx, "%-7s" % kk, k.dim)
            c.put(cy, cx + 8, short(vv, colw - 9), k.text)
    sy = y0 + top_h
    sh = bh - top_h
    c.box(sy, 0, sh, W, "Sequencer", "%s  %d bars  swing %d%%" % (app.pr.pattern.name, app.pr.pattern.bars, round((app.pr.pattern.swing or app.pr.swing) * 100)), active=app.focus == "seq")
    draw_steps(c, sy + 1, 1, sh - 2, W - 2)


# ------------------------------------------------------------------------------- sequence
def sequence(c: Ctx) -> None:
    app, k, pr = c.app, c.c, c.app.pr
    y0, bh, W = 2, c.H - 3, c.W
    right_w = clamp(int(W * (1.0 - lay(app, "seq_v"))), 30, W // 2)
    left_w = W - right_w
    rows_needed = PADS_PER_BANK * (2 if bh >= 2 * PADS_PER_BANK + 3 + 9 else 1) + 3
    lane_h = max(bh - rows_needed, 8) if bh >= 30 else 0
    grid_h = bh - lane_h
    c.border("v", left_w, y0, y0 + bh, "seq_v", 0, W)
    app.primary = ("seq_v", "seq_v")
    pat = pr.pattern
    c.box(y0, 0, grid_h, left_w, "Step grid", "%s  %s" % (pat.name, "velocity roll" if app.seq_roll else "steps"), active=True)
    draw_steps(c, y0 + 1, 1, grid_h - 2, left_w - 2, roll=app.seq_roll)
    if lane_h:
        ly = y0 + grid_h
        c.box(ly, 0, lane_h, left_w, "Velocity", "pad %d %s" % (app.sel % PADS_PER_BANK + 1, app.pad.name or ""))
        ge = getattr(app, "grid_geom", None)
        if ge:
            gy, gx, rh, cw, start, vis, r0, nrows = ge
            inner = lane_h - 2
            evs = {int(round(e.tick / pat.step_ticks)) % pat.steps: e for e in pat.events if e.pad == app.sel}
            for kk in range(vis):
                st = start + kk
                if st >= pat.steps:
                    break
                ev = evs.get(st)
                v = ev.vel if ev else 0.0
                eighths = int(round(v * inner * 8))
                for r in range(inner):
                    fill = min(max(eighths - (inner - 1 - r) * 8, 0), 8)
                    sx = gx + kk * cw
                    if fill:
                        c.put(ly + 1 + r, sx, BLOCKS[fill] * max(cw - 1, 1), k.at(0.3 + 0.7 * v))
                    elif r == inner - 1:
                        c.put(ly + 1 + r, sx, "▁" * max(cw - 1, 1), k.dim)
    # right column: patterns, song, step
    ph = max((bh * 2) // 5, 8)
    c.box(y0, left_w, ph, right_w, "Patterns", "%d" % len(pr.patterns))
    names = list(pr.patterns)
    cur = names.index(pr.current_pattern) if pr.current_pattern in names else 0
    first = clamp(cur - (ph - 3) // 2, 0, max(len(names) - (ph - 2), 0))
    for i, n in enumerate(names[first:first + ph - 2]):
        p = pr.patterns[n]
        mark = "▶" if n == pr.current_pattern else " "
        c.put(y0 + 1 + i, left_w + 2, short("%s %-8s %d bars  %3d hits  %s" % (mark, n, p.bars, len(p.events), p.style or ""), right_w - 4),
              k.accent if n == pr.current_pattern else k.text)
    sh = max(bh // 4, 6)
    c.box(y0 + ph, left_w, sh, right_w, "Song", "on" if pr.mode == "song" else "off")
    if not pr.song:
        c.put(y0 + ph + 1, left_w + 2, "empty:  :song add NAME [reps]", k.dim)
    for i, (n, r) in enumerate(pr.song[: sh - 2]):
        c.put(y0 + ph + 1 + i, left_w + 2, "%2d  %-8s x%d" % (i + 1, n, r), k.text)
    ey = y0 + ph + sh
    eh = bh - ph - sh
    c.box(ey, left_w, eh, right_w, "Step", "pad %d  step %d" % (app.sel % PADS_PER_BANK + 1, app.cur_step + 1))
    ev = app.seq_event()
    if ev is None:
        c.put(ey + 1, left_w + 2, "no hit here: Enter adds one", k.dim)
    else:
        rows = [("velocity", "%.2f" % ev.vel), ("probability", "%d%%" % round(ev.prob * 100)), ("ratchet", "x%d" % ev.ratchet),
                ("length", "%d step(s)" % max(ev.length // pat.step_ticks, 0)), ("condition", ev.cond or "-"), ("locks", str(ev.plock) if ev.plock else "-")]
        for i, (a, b) in enumerate(rows[: eh - 2]):
            c.put(ey + 1 + i, left_w + 2, "%-12s" % a, k.dim)
            c.put(ey + 1 + i, left_w + 15, short(b, right_w - 17), k.text)


# ------------------------------------------------------------------------------- mixer (a console)
def mixer(c: Ctx) -> None:
    app, e, k, pr = c.app, c.app.eng, c.c, c.app.pr
    y0, bh, W = 2, c.H - 3, c.W
    detail_h = 7 if bh >= 30 else 0
    ch = bh - detail_h
    c.box(y0, 0, ch, W, "Console", "bank %s   wheel / drag / click the faders" % pr.banks[app.bank].name, active=True)
    strips = app.mix_strips()
    app.primary = ("mix_h", "mix_h")
    n_fixed = sum(1 for s_ in strips if s_["group"] != "pads")
    sw = 7 if W >= (len(strips) * 7 + 8) else 6
    inner_w = W - 2
    fixed_w = n_fixed * sw + 4
    pad_slots = max((inner_w - fixed_w) // sw, 3)
    pads = [s_ for s_ in strips if s_["group"] == "pads"]
    sel = app.mix_sel
    sel_pad = next((i for i, s_ in enumerate(pads) if strips.index(s_) == sel), None)
    if sel_pad is not None:
        app.mix_scroll = clamp(app.mix_scroll, sel_pad - pad_slots + 1, sel_pad)
    app.mix_scroll = clamp(app.mix_scroll, 0, max(len(pads) - pad_slots, 0))
    shown = pads[app.mix_scroll:app.mix_scroll + pad_slots] + [s_ for s_ in strips if s_["group"] != "pads"]
    iy, ix = y0 + 1, 1
    fh = max(ch - 8, 4)
    x = ix
    last_group = None
    for s_ in shown:
        if last_group is not None and s_["group"] != last_group:
            for r in range(ch - 2):
                c.put(iy + r, x, "║", k.border)
            x += 2
        if s_["group"] != last_group:
            title = {"pads": "PADS  %s" % pr.banks[app.bank].name, "bus": "BUSES", "send": "SENDS", "master": "MASTER"}[s_["group"]]
            c.put(iy, x, title, k.title)
            last_group = s_["group"]
        i = strips.index(s_)
        sel_now = i == sel
        cw = sw - 1
        db = app.strip_db(s_)
        # name
        nm = short(s_["name"], cw)
        c.put(iy + 1, x, nm.center(cw), (k.fill(k.accent_idx, 16) | curses.A_BOLD) if sel_now else k.text)
        c.hit("strip", iy + 1, x, 1, cw, i)
        # pan
        if s_["kind"] == "pad":
            c.pan_bar(iy + 2, x, cw, app.strip_pan(s_), k.accent if sel_now else k.dim)
            c.hit("pan", iy + 2, x, 1, cw, i)
        else:
            c.put(iy + 2, x, (("L+R" if s_["kind"] != "send" else "ret") if cw < 7 else ("stereo" if s_["kind"] != "send" else "return")).center(cw), k.dim)
        # mute / solo
        muted, soloed = app.strip_mute(s_), app.strip_solo(s_)
        c.put(iy + 3, x, " M ", k.fill(196, 231) | curses.A_BOLD if muted else k.dim)
        c.hit("mute", iy + 3, x, 1, 3, i)
        if s_["kind"] == "pad":
            c.put(iy + 3, x + 3, "S", k.fill(220, 16) | curses.A_BOLD if soloed else k.dim)
            c.hit("solo", iy + 3, x + 3, 1, 1, i)
        # meter + fader
        my = iy + 4
        lvl = app.strip_level(s_)
        lv2 = lvl[1] if isinstance(lvl, tuple) else lvl
        l1 = lvl[0] if isinstance(lvl, tuple) else lvl
        c.vmeter(my, x, fh, l1)
        c.fader(my, x + 1, fh, db_to_pos(db), selected=sel_now, active=not muted)
        c.vmeter(my, x + 4 if cw >= 5 else x + 3, fh, lv2)
        c.hit("fader", my, x + 1, fh, 3, i)
        c.put(my + fh, x, ("%+.1f" % db if db > -59 else "-inf").center(cw), k.accent if sel_now else k.text)
        c.put(my + fh + 1, x, short(s_.get("sub", ""), cw).center(cw), k.dim)
        x += sw
    # scale on the far left of the fader area
    for db_mark in (6, 0, -10, -20, -40):
        r = int(round((1.0 - db_to_pos(db_mark)) * (fh - 1)))
    if detail_h:
        dy = y0 + ch
        s_ = strips[sel]
        c.box(dy, 0, detail_h, W, "Channel", "%s" % s_["name"])
        for i, line in enumerate(app.strip_detail(s_)[: detail_h - 2]):
            c.put(dy + 1 + i, 2, short(line, W - 4), k.text if i else k.accent)


# ------------------------------------------------------------------------------- edit
def edit(c: Ctx) -> None:
    app, k = c.app, c.c
    a = app.source
    y0, bh, W = 2, c.H - 3, c.W
    top_h = clamp(int(bh * lay(app, "edit_h")), 10, bh - 8)
    c.border("h", y0 + top_h, 0, W, "edit_h", y0, bh)
    app.primary = ("edit_h", "edit_h")
    if a is None:
        c.box(y0, 0, bh, W, "Sample editor")
        c.put(y0 + 2, 3, "No source loaded.  Esc > Samples loads one of the onboard loops or songs, or drop a file on the terminal, or :demo", k.dim)
        return
    span = app.ed_span()
    app.ed_clamp()
    s0 = app.ed_start
    c.box(y0, 0, top_h, W, "Waveform  %s" % short(a.name, 30), "%.2f-%.2fs of %.2fs   zoom x%d   cursor %.3fs" % (s0 / a.sr, (s0 + span) / a.sr, a.duration, app.ed_zoom, app.ed_cursor / a.sr), active=True)
    ww, wh = W - 4, top_h - 4
    key = (app.source_id, s0, span, ww, wh, tuple(app.markers[:96]), app.ed_cursor, k.theme)
    if key != getattr(app, "_ed_key", None):
        app._ed_key = key
        cv = braille.waveform(a.data[s0:s0 + span], ww, wh)
        braille.markers(cv, [m - s0 for m in app.markers if s0 <= m < s0 + span], span)
        cx = int((app.ed_cursor - s0) / max(span, 1) * (cv.w - 1))
        cv.vline(cx, 0, cv.h - 1)
        app._ed_rows = cv.rows()
    # time ruler
    secs = span / a.sr
    tick = 1.0
    for cand in (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60):
        if secs / cand <= max(ww // 12, 3):
            tick = cand
            break
    t = (int(s0 / a.sr / tick)) * tick
    while t <= (s0 + span) / a.sr:
        px = int((t * a.sr - s0) / max(span, 1) * (ww - 1))
        if 0 <= px < ww:
            c.put(y0 + 1, 2 + px, "%g" % t if tick >= 1 else "%.2f" % t, k.dim)
        t += tick
    for i, row in enumerate(app._ed_rows):
        c.put(y0 + 2 + i, 2, row, k.curve)
    c.hit("wave", y0 + 2, 2, wh, ww, (s0, span))
    # bottom panels
    by, bhh = y0 + top_h, bh - top_h
    w1 = W // 2
    c.box(by, 0, bhh, w1, "Chops", "%d markers -> pads" % len(app.markers))
    edges = sorted(set([0] + app.markers + [a.frames]))
    regs = [(x_, y_) for x_, y_ in zip(edges[:-1], edges[1:]) if y_ - x_ > 64][:PADS_PER_BANK]
    labels = app.chop_labels(regs)
    cellw = clamp((w1 - 4) // 12, 4, 12)
    for i, (x_, y_) in enumerate(regs):
        r_, c_ = divmod(i, 12)
        px, py = 2 + c_ * cellw, by + 1 + r_ * 2
        if py + 1 >= by + bhh - 1:
            break
        idx = k.label_idx(labels[i]) if labels else 238
        s_, e_ = app.ed_region()
        hot = (x_ == s_)
        c.put(py, px, ("%02d %s" % (i + 1, labels[i][:3] if labels else "")).ljust(cellw - 1), k.fill(k.lit(idx, 0.5 if hot else 0.0)) | (curses.A_BOLD if hot else 0))
        c.put(py + 1, px, ("%.2fs" % ((y_ - x_) / a.sr)).ljust(cellw - 1), k.dim)
    c.box(by, w1, bhh, W - w1, "Region and analysis")
    s_, e_ = app.ed_region()
    an = a.analysis
    lines = ["region   %.3f - %.3f s   (%.0f ms)" % (s_ / a.sr, e_ / a.sr, (e_ - s_) * 1000.0 / a.sr),
             "source   %.1fs   %.1f BPM   %s   %d onsets" % (a.duration, an.get("bpm", 0), an.get("key", "?"), len(an.get("onsets", []))),
             "loudness %.1f LUFS   peak %.1f dB   %d%% percussive" % (an.get("lufs", 0), an.get("peak_db", 0), round(100 * an.get("percussive_ratio", 0)))]
    if app.loop_cands:
        lines.append("loops    " + "  ".join("%d) %.2fs %gbar %.2f" % (i + 1, l.start / a.sr, l.bars, l.score) for i, l in enumerate(app.loop_cands[:3])) + "   :loop use N")
    else:
        lines.append(":loop find   :stems   :like 3   :mk auto")
    for i, ln in enumerate(lines[: bhh - 2]):
        c.put(by + 1 + i, w1 + 2, short(ln, W - w1 - 4), k.text if i else k.accent)


# ------------------------------------------------------------------------------- create
def create(c: Ctx) -> None:
    from .app import KIT_FIELDS

    app, k = c.app, c.c
    y0, bh, W = 2, c.H - 3, c.W
    left_w = clamp(int(W * lay(app, "create_v")), 40, W - 36)
    c.border("v", left_w, y0, y0 + bh, "create_v", 0, W)
    app.primary = ("create_v", "create_v")
    a = app.source
    src_h = 8
    c.box(y0, 0, src_h, left_w, "Source", a.name if a else "none")
    if a is not None:
        an = a.analysis
        rows = [("length", "%.1f s" % a.duration), ("tempo", "%.1f BPM  (confidence %.2f)" % (an.get("bpm", 0), an.get("bpm_confidence", 0))),
                ("key", "%s  (%.2f)" % (an.get("key", "?"), an.get("key_confidence", 0))), ("loudness", "%.1f LUFS   peak %.1f dB" % (an.get("lufs", 0), an.get("peak_db", 0))),
                ("character", "%d%% percussive   %d onsets" % (round(100 * an.get("percussive_ratio", 0)), len(an.get("onsets", []))))]
        for i, (kk, vv) in enumerate(rows):
            c.put(y0 + 1 + i, 2, "%-10s" % kk, k.dim)
            c.put(y0 + 1 + i, 13, short(vv, left_w - 16), k.text)
    else:
        c.put(y0 + 2, 2, "no source: Esc > Samples, :demo, :open FILE, or drop a file here", k.dim)
    cp = app.cp
    vals = {"pads": cp.pads, "mode": cp.mode, "sensitivity": "%.1f" % cp.sensitivity, "experimental": "%.1f" % cp.experimental,
            "keep_original": "%.1f" % cp.keep_original, "prefer": cp.prefer, "length": cp.length, "style": app.pat_style, "taste": "on" if cp.taste else "off"}
    ph = bh - src_h
    c.box(y0 + src_h, 0, ph, left_w, "Generator", "up/down select, left/right change")
    for i, f in enumerate(KIT_FIELDS):
        sel = i == app.cp_sel
        row = y0 + src_h + 1 + i
        if row >= y0 + bh - 1:
            break
        c.put(row, 2, ("▶ " if sel else "  ") + "%-14s" % f, k.accent if sel else k.text)
        v = vals[f]
        if isinstance(v, str) and v.replace(".", "").isdigit() and f in ("sensitivity", "experimental", "keep_original"):
            n = int(float(v) * 10)
            c.put(row, 20, "█" * n + "░" * (10 - n), k.at(float(v)))
            c.put(row, 32, v, k.text)
        else:
            c.put(row, 20, str(v), k.accent if sel else k.text)
        c.hit("param", row, 2, 1, left_w - 4, i)
    rw = W - left_w
    out_h = 7
    c.box(y0, left_w, out_h, rw, "Result", "g kit  p pattern  y keep  n reject")
    c.put(y0 + 1, left_w + 2, short(app.last_report or "nothing generated yet", rw - 4), k.ok)
    c.put(y0 + 2, left_w + 2, "provider: %s" % app.provider, k.dim)
    c.put(y0 + 4, left_w + 2, short(":prompt chop it into 12 pieces, reverse a few, two 4-bar patterns", rw - 4), k.dim)
    c.put(y0 + 5, left_w + 2, short("at 95 bpm with swing", rw - 4), k.dim)
    rest = bh - out_h
    kit_h = clamp(int(rest * 0.62), 8, max(rest - 6, 8)) if rest >= 14 else 0
    if kit_h:
        c.box(y0 + out_h, left_w, kit_h, rw, "Kit preview", "bank %s   click a pad to select it" % app.pr.banks[app.bank].name)
        draw_pads(c, y0 + out_h + 1, left_w + 1, kit_h - 2, rw - 2)
    ty = y0 + out_h + kit_h
    c.box(ty, left_w, bh - out_h - kit_h, rw, "Taste", "%d examples" % app.taste.n)
    if not app.taste.top(1):
        c.put(ty + 1, left_w + 2, "Keep (y) or reject (n) what it makes and it learns what you like.", k.dim)
    for i, (kk, w_) in enumerate(app.taste.top(max(bh - out_h - kit_h - 3, 1))):
        row = ty + 1 + i
        c.put(row, left_w + 2, "%-24s %+5.2f" % (short(kk, 24), w_), k.text)
        n = int(min(abs(w_) * 4, 12))
        c.put(row, left_w + 34, ("█" * n), k.ok if w_ > 0 else k.warn)


# ------------------------------------------------------------------------------- library
def stars(n: int) -> str:
    return "★" * n + "☆" * (5 - n)


def browse(c: Ctx) -> None:
    app, k = c.app, c.c
    y0, bh, W = 2, c.H - 3, c.W
    left_w = clamp(int(W * lay(app, "browse_v")), 50, W - 34)
    c.border("v", left_w, y0, y0 + bh, "browse_v", 0, W)
    app.primary = ("browse_v", "browse_v")
    c.box(y0, 0, bh, left_w, "Library", "%d results   search: %s" % (len(app.results), app.br_query or "(all)"), active=True)
    rows = bh - 4
    start = max(min(app.br_sel - rows // 2, len(app.results) - rows), 0)
    namew = clamp(left_w - 52, 16, 40)
    c.put(y0 + 1, 2, "%-*s %5s %5s %-9s %-5s %s" % (namew, "name", "sec", "bpm", "key", "rate", "tags"), k.dim)
    for i in range(rows):
        j = start + i
        if j >= len(app.results):
            break
        r = app.results[j]
        sel = j == app.br_sel
        sc = (" %.2f" % r.score) if r.score else ""
        line = "%-*s %5.1f %5.0f %-9s %-5s %s%s" % (namew, ("♥ " if r.fav else "  ") + short(r.name, namew - 2), r.dur, r.bpm, r.key[:9], "*" * r.rating, ",".join(r.tags)[: left_w - namew - 32], sc)
        c.put(y0 + 2 + i, 2, line.ljust(left_w - 4), (k.fill(k.accent_idx, 16) | curses.A_BOLD) if sel else k.text)
        c.hit("brow", y0 + 2 + i, 2, 1, left_w - 4, j)
    rw = W - left_w
    c.box(y0, left_w, bh, rw, "Details")
    r = app._cur_row()
    if r is None:
        c.put(y0 + 2, left_w + 2, "Nothing selected.", k.dim)
        c.put(y0 + 4, left_w + 2, "Type / to search, or :lib scan DIR", k.dim)
        c.put(y0 + 5, left_w + 2, "Esc > Samples has the onboard set.", k.dim)
        return
    lines = [("name", r.name), ("length", "%.2f s" % r.dur), ("tempo", "%.1f BPM" % r.bpm if r.bpm else "-"), ("key", r.key or "-"), ("class", r.label or "-"),
             ("rating", stars(r.rating)), ("favorite", "yes" if r.fav else "no"), ("tags", ", ".join(r.tags) or "-")]
    for i, (a, b) in enumerate(lines):
        c.put(y0 + 1 + i, left_w + 2, "%-9s" % a, k.dim)
        c.put(y0 + 1 + i, left_w + 12, short(b, rw - 14), k.text)
    info = app.onboard_info(r.path)
    if info:
        c.put(y0 + 10, left_w + 2, "onboard", k.accent)
        c.put(y0 + 11, left_w + 2, short(info.get("about", ""), rw - 4), k.text)
        c.put(y0 + 12, left_w + 2, "license: %s" % info.get("license", ""), k.dim)
    c.put(y0 + bh - 3, left_w + 2, short(r.path, rw - 4), k.dim)


# ------------------------------------------------------------------------------- diagnostics
def diag(c: Ctx) -> None:
    from .. import analysis, dsp

    app, e, k = c.app, c.app.eng, c.c
    y0, bh, W = 2, c.H - 3, c.W
    d = e.diagnostics()
    be = app.backend.info() if app.backend else {}
    half = W // 2
    th = 8
    c.box(y0, 0, th, half, "Audio")
    lines = [("backend", "%s   %d Hz   block %d (%.1f ms)" % (be.get("name", "?"), d["sample_rate"], d["block"], d["latency_ms"])),
             ("device", d["device_state"]), ("load", "dsp %.0f%%   voices %d/%d   underruns %d   input overruns %d" % (d["cpu"] * 100, d["voices"], d["max_voices"], d["underruns"], d["input_overruns"])),
             ("memory", "%.1f MB of samples held" % d["sample_memory_mb"]), ("stealing", e.steal_policy), ("capture", "out-rec %s  resample %s  input %s  monitor %s" % (d["master_recording"], d["resampling"], d["input_recording"], e.monitor_input))]
    for i, (a, b) in enumerate(lines):
        bad = a in ("device",) and b != "running"
        c.put(y0 + 1 + i, 2, "%-9s" % a, k.dim)
        c.put(y0 + 1 + i, 12, short(b, half - 14), k.warn if bad else k.text)
    c.box(y0, half, th, W - half, "Transport and MIDI")
    midi_txt = app.midi.status_text() if app.midi else "not started  (:midi ports)"
    lines = [("tempo", "%.1f BPM   %s   frames %d" % (d["bpm"], "playing" if d["playing"] else "stopped", d["frames"])), ("sync", "external %s   clock out %s" % (d["external_sync"], d["clock_out"])),
             ("midi", midi_txt), ("bank", "%s (program change moves it)" % app.pr.banks[app.bank].name)]
    for i, (a, b) in enumerate(lines):
        c.put(y0 + 1 + i, half + 2, "%-9s" % a, k.dim)
        c.put(y0 + 1 + i, half + 12, short(b, W - half - 14), k.warn if ("MIDI off" in b) else k.text)
    ly = y0 + th
    c.box(ly, 0, 7, half, "Library and samples")
    from .. import samples as sm

    lines = [("library", "%d samples indexed" % app.lib.count() if app._lib is not None else "not opened yet"), ("onboard", "%d files in the package" % len(sm.entries())),
             ("clips", "cache: ~/.cache/sampire/clips"), ("project", "%s%s" % (app.pr.name, "  *unsaved*" if app.pr.dirty else ""))]
    for i, (a, b) in enumerate(lines):
        c.put(ly + 1 + i, 2, "%-9s" % a, k.dim)
        c.put(ly + 1 + i, 12, short(b, half - 14), k.text)
    c.box(ly, half, 7, W - half, "Backends")
    lines = [("stretch", "%s   rubberband %s" % (dsp.STRETCH_BACKEND, "found" if dsp.rubberband_available() else "not found")), ("onsets", analysis.ONSET_BACKEND),
             ("python", "%s   numpy %s" % (sys.version.split()[0], np.__version__)), ("theme", "%s  (Esc > Theme)" % app.theme)]
    for i, (a, b) in enumerate(lines):
        c.put(ly + 1 + i, half + 2, "%-9s" % a, k.dim)
        c.put(ly + 1 + i, half + 12, short(b, W - half - 14), k.text)
    my = ly + 7
    c.box(my, 0, bh - th - 7, W, "Messages", "stderr log: ~/.cache/sampire/stderr.log")
    for i, m in enumerate(app.log[-(bh - th - 9):]):
        c.put(my + 1 + i, 2, short(m, W - 4), k.text)
