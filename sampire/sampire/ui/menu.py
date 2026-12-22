"""The Esc menu, btop style (same behaviour as DanEQ's): a centred box, nested submenus, arrows/Enter/Esc, mouse."""

from __future__ import annotations

import curses
from typing import Callable, List, Optional

from .. import clips, samples
from .themes import THEME_ORDER
from .widgets import Ctx, short

VIEW_ITEMS = [("perf", "Perform"), ("edit", "Edit"), ("seq", "Sequence"), ("mix", "Mixer"), ("create", "Create"), ("browse", "Library"), ("diag", "Diagnostics")]


class Item:
    def __init__(self, label: str, fn: Optional[Callable] = None, sub: Optional[Callable] = None, value: str = "", keep: bool = False, dim: bool = False,
                 preview: Optional[Callable] = None):
        self.label, self.fn, self.sub, self.value, self.keep, self.dim, self.preview = label, fn, sub, value, keep, dim, preview


class Menu:
    def __init__(self, app):
        self.app = app
        self.stack: List[list] = []          # [title, builder, selected index]
        self.rect = (0, 0, 0, 0)

    @property
    def open(self) -> bool:
        return bool(self.stack)

    def show(self) -> None:
        self.stack = [["SAMPire", self.root, 0]]

    def close(self) -> None:
        self.stack = []

    def push(self, title: str, builder: Callable) -> None:
        self.stack.append([title, builder, 0])

    def pop(self) -> None:
        if self.stack:
            self.stack.pop()

    # ------------------------------------------------------------------ keys
    def key(self, ch: int) -> None:
        if not self.stack:
            return
        title, builder, idx = self.stack[-1]
        items = builder()
        if ch in (27, curses.KEY_BACKSPACE, 127, ord("q")) or ch == curses.KEY_LEFT:
            self.pop()
        elif ch in (curses.KEY_UP, ord("k")):
            self.stack[-1][2] = (idx - 1) % len(items)
        elif ch in (curses.KEY_DOWN, ord("j")):
            self.stack[-1][2] = (idx + 1) % len(items)
        elif ch == curses.KEY_HOME:
            self.stack[-1][2] = 0
        elif ch == curses.KEY_END:
            self.stack[-1][2] = len(items) - 1
        elif ch == 9:                                   # Tab: hear the highlighted sound without loading it
            it = items[idx]
            if it.preview is not None:
                try:
                    it.preview()
                except Exception as exc:  # noqa: BLE001
                    self.app.say("cannot preview: %s" % exc)
        elif ch in (10, 13, curses.KEY_ENTER, curses.KEY_RIGHT, ord(" ")):
            self.activate(items[idx])

    def activate(self, it: Item) -> None:
        if it.dim and not it.fn and not it.sub:
            return
        if it.sub is not None:
            self.push(it.label, it.sub)
            return
        if it.fn is not None:
            try:
                it.fn()
            except Exception as exc:  # noqa: BLE001 - a menu action must never crash the UI
                self.app.say("error: %s" % exc)
        if not it.keep:
            self.close()

    def mouse(self, mx: int, my: int, bstate: int) -> bool:
        if not self.stack:
            return False
        y, x, h, w = self.rect
        if bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
            if not (y <= my < y + h and x <= mx < x + w):
                self.close()
                return True
            title, builder, idx = self.stack[-1]
            items = builder()
            first = getattr(self, "_first", 0)
            row = my - (y + 2) + first
            if 0 <= row < len(items) and y + 2 <= my < y + h - 1:
                self.stack[-1][2] = row
                self.activate(items[row])
        elif bstate & getattr(curses, "BUTTON4_PRESSED", 0):
            self.key(curses.KEY_UP)
        elif bstate & getattr(curses, "BUTTON5_PRESSED", 0):
            self.key(curses.KEY_DOWN)
        return True

    # ------------------------------------------------------------------ drawing
    def draw(self, c: Ctx) -> None:
        title, builder, idx = self.stack[-1]
        items = builder()
        k = c.c
        path = " > ".join(s[0] for s in self.stack)
        inner = max([len(i.label) + len(i.value) + 6 for i in items] + [len(path) + 4, 34])
        w = min(inner + 4, c.W - 4)
        h = min(len(items) + 4, c.H - 2)
        y, x = max((c.H - h) // 2, 0), max((c.W - w) // 2, 0)
        self.rect = (y, x, h, w)
        c.fill(y, x, h, w, k.text)
        c.box(y, x, h, w, short(path, w - 10), "Esc back", active=True)
        rows = h - 4
        first = max(min(idx - rows // 2, len(items) - rows), 0)
        self._first = first
        for r in range(min(rows, len(items))):
            it = items[first + r]
            sel = first + r == idx
            arrow = " >" if it.sub is not None else "  "
            label = it.label
            line = (" " + label).ljust(w - 4 - len(it.value) - 3) + it.value + arrow
            attr = (k.fill(k.accent_idx, 16) | curses.A_BOLD) if sel else (k.dim if it.dim else k.text)
            c.put(y + 2 + r, x + 2, short(line, w - 4).ljust(w - 4), attr)
        c.put(y + h - 1, x + 3, "↑↓ move   Enter select   Tab hear it   Esc back", k.dim) if w > 48 else None

    # ------------------------------------------------------------------ menu contents
    def root(self) -> List[Item]:
        a = self.app
        return [
            Item("Resume"),
            Item("View", sub=self.views, value=a.view),
            Item("Samples", sub=self.samples_menu),
            Item("Drum machines", sub=self.machines_menu),
            Item("Public domain clips", sub=self.clips_menu),
            Item("Open file...", fn=a.open_browser),
            Item("Bank", sub=self.banks, value=a.pr.banks[a.bank].name),
            Item("Theme", sub=self.themes, value=a.theme),
            Item("Theme background", fn=lambda: a.set_bg(not a.use_bg), value="true" if a.use_bg else "false", keep=True),
            Item("Layout", sub=self.layout),
            Item("Insert FX on this pad", sub=self.inserts),
            Item("Generate", sub=self.generate),
            Item("Transport", sub=self.transport),
            Item("Capture", sub=self.capture),
            Item("Project", sub=self.project),
            Item("Export", sub=self.export),
            Item("Audio and MIDI", sub=self.audio),
            Item("Keys", fn=lambda: setattr(a, "show_help", True)),
            Item("About", sub=self.about),
            Item("Quit", fn=lambda: setattr(a, "quit", True)),
        ]

    def views(self) -> List[Item]:
        return [Item("%s  (F%d)" % (n, i + 1), fn=lambda v=v: self.app.set_view(v), value="●" if self.app.view == v else "") for i, (v, n) in enumerate(VIEW_ITEMS)]

    def banks(self) -> List[Item]:
        a = self.app
        return [Item("Bank %s" % b.name, fn=lambda i=i: a.set_bank(i), value="●" if a.bank == i else "") for i, b in enumerate(a.pr.banks)]

    def themes(self) -> List[Item]:
        a = self.app
        return [Item(t, fn=lambda t=t: a.set_theme(t), value="●" if a.theme == t else "", keep=True) for t in THEME_ORDER]

    def layout(self) -> List[Item]:
        a = self.app
        return [Item("Reset panels", fn=a.reset_layout, keep=True), Item("Taller pads", fn=lambda: a.nudge_layout("perf_h", 0.06), keep=True),
                Item("Taller sequencer", fn=lambda: a.nudge_layout("perf_h", -0.06), keep=True),
                Item("Wider pads", fn=lambda: a.nudge_layout("perf_v", 0.05), keep=True), Item("Narrower pads", fn=lambda: a.nudge_layout("perf_v", -0.05), keep=True),
                Item("Tip", dim=True, value="drag any border with the mouse, or use ( ) { }")]

    def generate(self) -> List[Item]:
        a = self.app
        return [Item("New kit from the source", fn=a.make_kit), Item("New pattern", fn=a.make_pattern), Item("Vary the pattern", fn=lambda: a.command("vary")),
                Item("Chop-flip", fn=lambda: a.command("flip")), Item("Keep what was made (teach taste)", fn=a.keep), Item("Reject and undo", fn=a.reject)]

    def transport(self) -> List[Item]:
        a = self.app
        return [Item("Play / Stop", fn=lambda: a.eng.stop() if a.eng.playing else a.eng.play()),
                Item("Tempo +1", fn=lambda: a.command("bpm %.1f" % (a.pr.bpm + 1)), value="%.1f" % a.pr.bpm, keep=True),
                Item("Tempo -1", fn=lambda: a.command("bpm %.1f" % (a.pr.bpm - 1)), keep=True),
                Item("Swing +2%", fn=lambda: a.command("swing %d" % min(a.pr.swing * 100 + 2, 50)), value="%d%%" % round(a.pr.swing * 100), keep=True),
                Item("Swing -2%", fn=lambda: a.command("swing %d" % max(a.pr.swing * 100 - 2, 0)), keep=True),
                Item("Record pad hits into the pattern", fn=lambda: setattr(a.eng, "rec_arm", not a.eng.rec_arm), value="on" if a.eng.rec_arm else "off", keep=True),
                Item("Metronome (^K)", fn=a.toggle_metronome, value="on" if a.eng.metronome else "off", keep=True),
                Item("Count-in before recording (^A)", fn=a.cycle_count_in, value="off" if not a.count_in_bars else "%d bar" % a.count_in_bars, keep=True),
                Item("Tap tempo (^D)", fn=a.tap_tempo, keep=True)]

    def capture(self) -> List[Item]:
        a = self.app
        return [Item("Record the output", fn=a.toggle_master_rec, value="recording" if a.master_recording else ""),
                Item("Skip-back (last 30 s) to a pad", fn=a.skipback), Item("Resample to a pad (start/stop)", fn=a.toggle_resample, value="running" if a.resampling else "")]

    def project(self) -> List[Item]:
        a = self.app
        return [Item("Save", fn=lambda: a.command("save")), Item("Recover from autosave", fn=lambda: a.command("recover")), Item("Undo", fn=a.undo, keep=True), Item("Redo", fn=a.redo, keep=True)]

    def export(self) -> List[Item]:
        a = self.app
        return [Item("Bounce to sampire_out.wav", fn=lambda: a.command("wav")), Item("Bounce at -14 LUFS", fn=lambda: a.command("lufs -14")),
                Item("Stems per pad", fn=lambda: a.command("stemfiles")), Item("Stems per bus", fn=lambda: a.command("busstems")),
                Item("Pad wavs", fn=lambda: a.command("pads")), Item("MIDI file of the pattern", fn=lambda: a.command("midi-file"))]

    def audio(self) -> List[Item]:
        a = self.app
        info = a.backend.info() if a.backend else {}
        return [Item("Audio", dim=True, value=short(str(info.get("name", "none")), 30)),
                Item("MIDI", dim=True, value=short(a.midi.status_text() if a.midi else "off", 46)),
                Item("Voice stealing", fn=lambda: a.command("steal %s" % ("quietest" if a.eng.steal_policy == "oldest" else "oldest")), value=a.eng.steal_policy, keep=True),
                Item("Input monitoring", fn=lambda: a.command("monitor %s" % ("off" if a.eng.monitor_input else "on")), value="on" if a.eng.monitor_input else "off", keep=True),
                Item("Diagnostics view", fn=lambda: a.set_view("diag"))]

    def inserts(self) -> List[Item]:
        a = self.app
        return a.insert_menu_items() + [Item("Remove the selected insert", fn=a.remove_insert, keep=True)]

    def _sample_items(self, es: List[dict]) -> List[Item]:
        a = self.app
        return [Item(e["name"], fn=lambda e=e: a.load_onboard(e["name"]), preview=lambda e=e: a.preview_onboard(e["name"]),
                     value=("%d bpm" % e["bpm"]) if e.get("bpm") else ("%.1fs" % e["seconds"] if e.get("seconds") else "")) for e in es]

    def samples_menu(self) -> List[Item]:
        a = self.app
        out = []
        for kind, title in (("loop", "Loops"), ("song", "Songs (public domain tunes)"), ("voice", "Voices and spoken words"), ("texture", "Textures"), ("oneshot", "One-shots")):
            es = samples.entries(kind)
            if es:
                out.append(Item(title, sub=lambda es=es: self._sample_items(es), value=str(len(es))))
        ms = samples.machines()
        if ms:
            out.append(Item("Drum machine sounds", sub=lambda: [Item(m, sub=lambda es=es: self._sample_items(es), value=str(len(es))) for m, es in samples.machines().items()], value=str(len(ms))))
        cats = samples.sfx_categories()
        if cats:
            out.append(Item("Sound effects", sub=lambda: [Item(cat, sub=lambda es=es: self._sample_items(es), value=str(len(es))) for cat, es in samples.sfx_categories().items()], value=str(sum(len(v) for v in cats.values()))))
        for title, es in samples.groups().items():
            out.append(Item(title, sub=lambda es=es: self._sample_items(es), value=str(len(es))))
        out.append(Item("Sound packs and licenses", sub=self.packs_menu))
        return out

    def packs_menu(self) -> List[Item]:
        out = [Item("%s (%d)" % (p["title"], p["count"]), dim=True, value=p["license"]) for p in samples.packs()]
        out.append(Item("Details: docs/SOUND_PACKS.md", dim=True))
        out.append(Item("Your own sounds: add a folder to sampire/samples/", dim=True))
        return out

    def machines_menu(self) -> List[Item]:
        a = self.app
        from .. import machines

        out = []
        for name, es in samples.machines().items():
            prof = machines.profile(name)
            out.append(Item(name, fn=lambda n=name: a.apply_machine(n), value="%d sounds, swing %d%%" % (len(es), round(prof["swing"] * 100))))
        out.append(Item("Puts 16 sounds on this bank and sets swing, voices and grit", dim=True))
        return out

    def clips_menu(self) -> List[Item]:
        a = self.app
        lib = clips.library()
        return [Item(n, fn=lambda n=n: a.load_clip(n), value="") for n in sorted(lib)] + [Item("Needs network; cached after the first download", dim=True)]

    def about(self) -> List[Item]:
        from .. import __version__

        return [Item("SAMPire %s" % __version__, dim=True), Item("a terminal sampler, chopper and drum machine", dim=True),
                Item("github.com/fourzerosix/SAMPire", dim=True), Item("GPL-3.0-only    made by Jeremy Bell (fourzerosix)", dim=True),
                Item("onboard samples: CC0 (made by code)", dim=True)]
