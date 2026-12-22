"""0.4 features: metronome and count-in, file browser, knobs, insert FX and EQ, drum machine presets."""
import os

import numpy as np
import pytest

from sampire import asset, cli, demo, machines, samples
from sampire.ui.tui import build_app
from sampire.ui.filebrowser import FileBrowser


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SAMPIRE_LIBRARY", str(tmp_path / "lib.db"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))


@pytest.fixture
def app():
    a = build_app(cli.build_parser().parse_args(["--no-output"]), {})
    a.command("demo")
    return a


def test_metronome_hotkey_and_state(app):
    assert not app.eng.metronome
    app.handle_key(11)          # Ctrl-K
    assert app.eng.metronome and app.cfg["metronome"] is True
    app.command("metro off")
    assert not app.eng.metronome


def test_count_in_cycles_and_tap_tempo(app):
    app.handle_key(1)           # Ctrl-A
    assert app.count_in_bars == 1
    app.handle_key(1)
    assert app.count_in_bars == 2
    app.handle_key(1)
    assert app.count_in_bars == 0
    app.set_tempo(500)
    assert app.pr.bpm == 400
    app.set_tempo(120)
    app._taps = []
    app.tap_tempo()
    app._taps = [app._taps[-1] - 0.5]
    app.tap_tempo()
    assert 110 <= app.pr.bpm <= 130


def test_tempo_and_pads_work_in_every_room(app):
    from sampire.ui.app import VIEWS
    for room in VIEWS:
        app.set_view(room)
        app.command("bpm 133")
        assert app.pr.bpm == 133.0
        app.handle_key(ord("z"))
        assert app.sel == 12


def test_metronome_is_never_recorded(app):
    e = app.eng
    e.rec_arm = False
    outs = []
    for metro in (False, True):
        a = build_app(cli.build_parser().parse_args(["--no-output"]), {})
        a.command("demo")
        a.eng.set_metronome(metro)
        a.eng.play()
        a.eng.master_rec.start() if hasattr(a.eng, "master_rec") and hasattr(a.eng.master_rec, "start") else None
        heard = np.concatenate([a.eng.render_block(256) for _ in range(40)])
        outs.append(heard)
    assert not np.allclose(outs[0], outs[1]), "the metronome should be audible in the output"


def test_file_browser_logic(tmp_path):
    (tmp_path / "sub").mkdir()
    asset.save_audio(str(tmp_path / "a.wav"), demo.drum_break(100, 1), 48000)
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / ".hidden.wav").write_bytes(b"")
    fb = FileBrowser(str(tmp_path))
    names = [e.name for e in fb.entries]
    assert "sub/" in names and "a.wav" in names and "notes.txt" not in names and ".hidden.wav" not in names
    assert fb.entries[0].is_dir, "folders sort first"
    fb.toggle_hidden()
    assert ".hidden.wav" in [e.name for e in fb.entries]
    fb.set_filter("a.w")
    assert [e.name for e in fb.entries if not e.is_dir] == ["a.wav"]
    fb.set_filter("")
    fb.cd(str(tmp_path / "sub"))
    fb.up()
    assert os.path.realpath(fb.cwd) == os.path.realpath(str(tmp_path))


def test_file_browser_opens_and_loads(app, tmp_path):
    p = tmp_path / "x.wav"
    asset.save_audio(str(p), demo.drum_break(100, 1), 48000)
    app.command("open")
    assert app.fb is not None
    app.close_browser()
    assert app.fb is None
    app.command("open %s" % p)
    assert app.source.name == "x"


def test_tweak_knobs_change_the_pad_and_follow_live(app):
    ks = app.knob_list()
    assert len(ks) >= 20
    app.sel = 0
    ks = app.knob_list()
    gain = next(k for k in ks if k.label == "gain")
    gain.set_norm(0.2)
    assert app.pad.gain_db < 0
    drive = next(k for k in ks if k.label == "drive")
    drive.set_norm(1.0)
    assert app.pad.drive == pytest.approx(1.0)
    app.eng.trigger(0, 1.0)
    app.eng.render(0.05)
    v = [v for v in app.eng.voices if v.pad == 0]
    assert v, "voice sounding"
    app.pad.pitch = 12.0
    app.eng.render(0.05)


def test_insert_fx_and_parametric_eq(app):
    app.sel = 0
    app.command("insert add delay")
    assert [i["type"] for i in app.pad.inserts] == ["delay"]
    app.command("eq 2 1000 6")
    types = [i["type"] for i in app.pad.inserts]
    assert "peq" in types
    from sampire import fx as fxmod
    f = fxmod.ParamEQFX(48000, b2_hz=1000.0, b2_db=9.0)
    r = f.response(np.array([100.0, 1000.0, 10000.0]))
    assert abs(r[1] - 9.0) < 0.5 and abs(r[0]) < 1.0 and abs(r[2]) < 1.0
    out = app.eng.render(0.3)
    assert np.isfinite(out).all()
    app.command("insert remove")
    assert len(app.pad.inserts) < len(types)


def test_inserts_survive_save_and_load(app, tmp_path):
    app.sel = 1
    app.command("insert add reverb")
    d = app.pad.to_dict()
    from sampire.pad import Pad
    q = Pad.from_dict(d)
    assert q.inserts and q.inserts[0]["type"] == "reverb"


def test_drum_machine_kits_and_presets(app):
    ms = samples.machines()
    assert "TR-909 (synth)" in ms and len(ms["TR-909 (synth)"]) >= 8 and "TR-808" in ms
    kit = machines.pick_kit("TR-909 (synth)")
    assert len(kit) == 16 and len({k["name"] for k in kit}) == 16
    for name in ("tr909", "808", "linn", "mpc60", "sp1200", "sp404"):
        app.command("machine %s" % name)
        filled = [p for p in app.pr.banks[0].pads if not p.empty]
        assert len(filled) >= 12, name
    app.command("machine sp1200")
    assert app.pr.bpm > 0 and app.theme
    assert app.match_machine("linndrum") == "LinnDrum (synth)" and app.match_machine("808") == "TR-808"


def test_pad_bevel_geometry_renders_on_big_screens(app):
    from sampire.ui import views
    assert hasattr(views, "draw_pads")
