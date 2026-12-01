"""Curses runner. App (app.py) holds the logic, views.py draws, menu.py is the Esc menu; this file owns the terminal."""

from __future__ import annotations

import curses
import locale
import os
import sys
import time

from .._quiet import cache_dir, capture_stderr
from ..backend import open_backend
from ..config import save_config
from ..engine import Engine
from ..project import Project, ProjectError
from . import views
from .app import App
from .colors import Colors

__all__ = ["App", "build_app", "run_tui"]


def build_app(args, cfg) -> App:
    pr = Project("untitled")
    if args.project and os.path.exists(os.path.join(args.project, "project.json")):
        try:
            pr = Project.load(args.project)
        except ProjectError as exc:
            print("could not open project: %s" % exc, file=sys.stderr)
            try:
                pr = Project.recover(args.project)
                print("recovered from autosave", file=sys.stderr)
            except ProjectError:
                pass
    if args.project and not pr.path:
        pr.path = os.path.abspath(args.project)
    if args.seed is not None:
        pr.seed = args.seed
    eng = Engine(pr, block=args.block or int(cfg.get("block", 256)), seed=pr.seed)
    status = "welcome. Esc opens the menu (themes, samples, layout...). F1-F7 switch views. ? shows the keys"
    app = App(pr, eng, None, status, cfg)
    if args.seed is not None:
        app.seed = args.seed
    app.allow_python = bool(getattr(args, "allow_python_provider", False))
    if getattr(args, "provider", None):
        app.provider = args.provider
    return app


def _read_escape(stdscr) -> str:
    """After an ESC: collect what follows within a few ms (bracketed paste markers, unknown sequences)."""
    stdscr.nodelay(True)
    buf = ""
    t0 = time.time()
    while time.time() - t0 < 0.02 and len(buf) < 8:
        ch = stdscr.getch()
        if ch == -1:
            time.sleep(0.002)
            continue
        buf += chr(ch) if ch < 256 else ""
    stdscr.nodelay(False)
    stdscr.timeout(40)
    return buf


def _read_paste(stdscr) -> str:
    stdscr.nodelay(True)
    text, t0 = "", time.time()
    while time.time() - t0 < 2.0 and len(text) < 8192:
        ch = stdscr.getch()
        if ch == -1:
            time.sleep(0.002)
            continue
        text += chr(ch) if ch < 0x110000 else ""
        if text.endswith("\x1b[201~"):
            text = text[:-6]
            break
    stdscr.nodelay(False)
    stdscr.timeout(40)
    return text


def run_tui(args, cfg) -> int:
    locale.setlocale(locale.LC_ALL, "")
    os.environ.setdefault("ESCDELAY", "25")
    os.environ.setdefault("JACK_NO_START_SERVER", "1")          # PortAudio's JACK backend must never start a server
    restore_stderr = capture_stderr(os.path.join(cache_dir(), "stderr.log"))   # ALSA/PortAudio/RtMidi chatter stays off the screen
    app = build_app(args, cfg)
    dev = args.device
    if dev is not None and str(dev).isdigit():
        dev = int(dev)
    be, msg = open_backend(app.eng, dev, args.input_device, args.no_output, want_input=args.input_device is not None)
    app.backend = be
    app.say(msg)
    if not getattr(args, "no_midi", False):
        try:
            from ..midi import available

            if available():
                app._midi()
        except Exception as exc:  # noqa: BLE001
            app.say("MIDI off: %s" % exc)

    def loop(stdscr):
        curses.raw()
        curses.curs_set(0)
        stdscr.keypad(True)
        stdscr.timeout(40)
        try:
            curses.mouseinterval(0)
            curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
        except curses.error:
            pass
        sys.stdout.write("\x1b[?2004h")                      # bracketed paste: dropped files arrive as one paste
        sys.stdout.flush()
        colors = Colors(app.theme, app.use_bg)
        if args.demo:
            app.command("demo" + ((" " + args.demo) if isinstance(args.demo, str) else ""))
        if getattr(args, "sample", None):
            app.command("demo " + args.sample)
        if getattr(args, "clip", None):
            app.load_clip(args.clip)
        for f in args.files:
            try:
                app.load_source(f)
            except Exception as exc:  # noqa: BLE001
                app.say("could not load %s: %s" % (f, exc))
        last_auto = time.time()
        while not app.quit:
            if app.colors_dirty:
                colors.use_bg = app.use_bg
                colors.set_theme(app.theme)
                app.colors_dirty = False
            app.ctx = views.draw(stdscr, app, colors)
            ch = stdscr.getch()
            if ch == 27 and not app.cmd_mode and not app.menu.open:
                seq = _read_escape(stdscr)
                if seq.startswith("[200~"):
                    app.on_paste(seq[5:] + _read_paste(stdscr))
                    ch = -1
                elif seq != "":
                    ch = -1
            elif ch == 27 and app.cmd_mode:
                seq = _read_escape(stdscr)
                if seq.startswith("[200~"):
                    app.on_paste(seq[5:] + _read_paste(stdscr))
                    ch = -1
            try:
                app.handle_key(ch)
                app.tick()
            except Exception as exc:  # noqa: BLE001 - never let a bug drop the user out of the instrument
                app.say("internal error: %s" % exc)
            if time.time() - last_auto > 60:
                app.pr.autosave()
                last_auto = time.time()

    try:
        curses.wrapper(loop)
    finally:
        sys.stdout.write("\x1b[?2004l")
        sys.stdout.flush()
        be.stop()
        if app.midi is not None:
            app.midi.stop()
        app.pr.autosave()
        app.cfg["seed"] = app.seed
        app.cfg["theme"] = app.theme
        app.cfg["bg"] = app.use_bg
        app.cfg["layout"] = dict(app.lay)
        save_config(app.cfg)
        restore_stderr()
    return 0
