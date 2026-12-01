import curses

import pytest

from sampire import cli
from sampire.ui.app import PAD_KEYS, VIEWS
from sampire.ui.tui import build_app


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SAMPIRE_LIBRARY", str(tmp_path / "lib.db"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))


@pytest.fixture
def app():
    a = build_app(cli.build_parser().parse_args(["--no-output"]), {})
    a.command("demo")
    return a


def test_onboard_demo_comes_up_playable(app):
    assert app.source.name == "funk-break-102" and app.pr.bpm == 102.0
    filled = [p for p in app.pr.banks[0].pads if not p.empty]
    assert len(filled) >= 16 and len(app.pr.banks[0].pads) == 24
    assert app.pr.pattern.events, "a pattern is generated so there is something to hear"
    app.command("demo lofi-keys-78")
    assert app.source.name == "lofi-keys-78" and app.source.analysis["key"] == "D minor"


def test_all_24_pad_keys_trigger_only_in_perform_and_sequence(app):
    assert len(PAD_KEYS) == 24 and len(set(PAD_KEYS)) == 24
    for i, k in enumerate(PAD_KEYS):
        app.handle_key(ord(k))
        assert app.sel == i
    app.set_view("edit")
    before = app.sel
    app.eng.cmds.queue.clear() if hasattr(app.eng.cmds, "queue") else None
    app.handle_key(ord("q"))
    assert app.sel == before, "pad keys must not fire inside the Edit view"


def test_menu_navigation_theme_and_samples(app):
    app.handle_key(27)
    assert app.menu.open
    labels = [i.label for i in app.menu.root()]
    for want in ("Samples", "Theme", "Layout", "Export", "Quit"):
        assert want in labels
    app.menu.stack[-1][2] = labels.index("Theme")
    app.handle_key(10)
    names = [i.label for i in app.menu.themes()]
    assert len(names) >= 35 and names[0] == "sampire"
    app.menu.stack[-1][2] = names.index("nord")
    app.handle_key(10)
    assert app.theme == "nord" and app.colors_dirty and app.menu.open
    app.handle_key(27)
    app.handle_key(27)
    assert not app.menu.open
    loops = [i for i in app.menu.samples_menu() if i.label == "Loops"][0].sub()
    next(i for i in loops if i.label == "boombap-90").fn()
    assert app.source.name == "boombap-90" and app.pr.bpm == 90.0
    app.handle_key(3)
    assert app.quit


def test_layout_keys_and_mouse_border_drag(app):
    app.set_view("perf")
    app.primary = ("perf_h", "perf_v")
    app.handle_key(ord(")"))
    assert app.lay["perf_h"] > 0.56
    app.handle_key(ord("{"))
    assert app.lay["perf_v"] < 0.56

    class Ctx:
        borders = [("h", 20, 0, 100, "perf_h", 2, 50)]
        hits = []

    app.ctx = Ctx()
    app.on_mouse(10, 20, curses.BUTTON1_PRESSED)
    assert app.drag is not None
    app.on_mouse(10, 32, curses.REPORT_MOUSE_POSITION)
    assert abs(app.lay["perf_h"] - (32 - 2) / 50.0) < 1e-6
    app.on_mouse(10, 32, curses.BUTTON1_RELEASED)
    assert app.drag is None
    app.reset_layout()
    assert app.lay == {}


def test_mixer_console_model_and_keys(app):
    strips = app.mix_strips()
    assert [s["group"] for s in strips].count("pads") == 24 and len(strips) == 24 + 4 + 2 + 1
    pad, bus, send, master = strips[0], strips[24], strips[28], strips[30]
    for s in (pad, bus, send, master):
        app.set_strip_db(s, -12.0)
        assert abs(app.strip_db(s) + 12.0) < 0.05, s["kind"]
    app.set_strip_db(pad, 0.0)
    app.toggle_mute(pad)
    assert app.strip_mute(pad) and app.pr.pad(pad["id"]).mute
    app.toggle_mute(master)
    assert app.strip_mute(master) and app.eng.master_gain == 0.0
    app.toggle_mute(master)
    assert abs(app.strip_db(master) + 12.0) < 0.05
    app.toggle_solo(pad)
    assert app.strip_solo(pad) and pad["id"] in app.eng.solo_pads
    app.set_view("mix")
    app.mix_sel = 1
    app.handle_key(curses.KEY_UP)
    assert app.strip_db(strips[1]) == pytest.approx(1.0, abs=0.01)
    app.handle_key(ord("0"))
    assert app.strip_db(strips[1]) == 0.0
    app.handle_key(curses.KEY_RIGHT)
    assert app.mix_sel == 2 and app.sel == strips[2]["id"]


def test_views_cover_every_workspace():
    assert VIEWS == ["perf", "edit", "seq", "mix", "create", "browse", "diag"]


def test_session_log_flash_and_clips(app):
    app.say("hello")
    assert app.flash_msg == "hello" and app.flash_until > 0
    app.command("clip")
    assert any("moon" in m for m in app.log)
    app.command("theme nope")
    assert any("themes:" in m for m in app.log)
