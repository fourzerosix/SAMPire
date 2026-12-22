"""Drum machine kits and presets.

Two kinds of machine live here:
  * real sample sets from public domain / CC0 sources (TR-808, CR-78, LM-2, TR-505, Casio RZ-1, ...) bundled as packs;
  * *synthesized homages* made by code in this file (TR-909, TR-606, LinnDrum, DMX, MPC60, SP-1200, SP-404, Simmons SDS-V, DR-110):
    original CC0 sounds that aim at each machine's character. They are not recordings of the hardware.
A machine preset puts a 16-sound kit on the current bank and applies the machine's feel: swing, voice limit, converter grit
(bit depth / sample rate crunch on the master) and a theme suggestion. Trademarks belong to their owners; no affiliation."""

from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

import numpy as np
from scipy.signal import lfilter

from . import dsp
from .config import SAMPLE_RATE

SR = SAMPLE_RATE
F32 = np.float32
LAYOUT = ["kick", "kick", "snare", "snare", "clap", "rim", "hat", "open_hat", "hat", "cymbal", "tom", "tom", "tom", "cowbell", "perc", "conga"]
SYNTH = ["tr909", "tr606", "linndrum", "dmx", "mpc60", "sp1200", "sp404", "simmons", "dr110"]

# swing is the delay of every second sixteenth as a fraction of a step: MPC "54 percent" = 0.08, 58 = 0.16, 62 = 0.24, 66 (triplet) = 0.32
PROFILES: Dict[str, dict] = {
    "TR-808": dict(swing=0.0, bpm=120, voices=16, theme="sp404", note="16 steps, no swing: the 808 grid", master=[]),
    "TR-909 (synth)": dict(swing=0.08, bpm=126, voices=16, theme="synthwave", note="tight, punchy, a touch of shuffle", master=[{"type": "drive", "amount": 0.15, "mix": 0.5}]),
    "TR-606 (synth)": dict(swing=0.0, bpm=118, voices=8, theme="mono", note="small and tinny", master=[{"type": "filter", "kind": "hp", "cutoff": 60.0, "q": 0.707, "mix": 1.0}]),
    "LinnDrum (synth)": dict(swing=0.16, bpm=104, voices=12, theme="classic", note="8-bit grit, 80s snare", master=[{"type": "crush", "bits": 8, "downsample": 1, "mix": 0.5}]),
    "DMX (synth)": dict(swing=0.12, bpm=96, voices=8, theme="ice", note="hip-hop and electro punch", master=[{"type": "crush", "bits": 12, "downsample": 1, "mix": 0.4}]),
    "MPC60 (synth)": dict(swing=0.16, bpm=92, voices=16, theme="mpc", note="12-bit warmth and 58 percent swing", master=[{"type": "crush", "bits": 12, "downsample": 1, "mix": 0.6}, {"type": "filter", "kind": "lp", "cutoff": 15000.0, "q": 0.707, "mix": 1.0}]),
    "SP-1200 (synth)": dict(swing=0.12, bpm=90, voices=8, theme="gruvbox", note="12-bit at 26 kHz: crunchy, eight voices", master=[{"type": "crush", "bits": 12, "downsample": 2, "mix": 0.8}, {"type": "filter", "kind": "lp", "cutoff": 11000.0, "q": 0.9, "mix": 1.0}]),
    "SP-404 (synth)": dict(swing=0.0, bpm=88, voices=16, theme="sp404", note="lo-fi sampler with compression and grit", master=[{"type": "compressor", "threshold_db": -18.0, "ratio": 4.0, "mix": 1.0}, {"type": "drive", "amount": 0.2, "mix": 0.6}]),
    "Simmons SDS-V (synth)": dict(swing=0.0, bpm=110, voices=8, theme="vaporwave", note="electronic toms that go pew", master=[]),
    "DR-110 (synth)": dict(swing=0.0, bpm=112, voices=8, theme="bone", note="cheap and cheerful", master=[{"type": "crush", "bits": 10, "downsample": 2, "mix": 0.6}]),
    "Roland CR-78": dict(swing=0.0, bpm=100, voices=8, theme="sunset", note="the first programmable rhythm box", master=[]),
    "Linn LM-2 (LinnDrum predecessor)": dict(swing=0.16, bpm=100, voices=8, theme="classic", note="the sound of 1982", master=[]),
    "Roland TR-505": dict(swing=0.0, bpm=118, voices=8, theme="candy", note="small, bright, cheap and loved", master=[]),
}
DEFAULT_PROFILE = dict(swing=0.0, bpm=0, voices=16, theme="", note="", master=[])


# ----------------------------------------------------------------------------- building blocks (mono float32)
def _t(d: float) -> np.ndarray:
    return np.arange(int(d * SR)) / float(SR)


def _bp(x, fc, q=1.0):
    return lfilter(*dsp.biquad_coeffs("bp", fc, q, SR), x)


def _hp(x, fc, q=0.707):
    return lfilter(*dsp.biquad_coeffs("hp", fc, q, SR), x)


def _lp(x, fc, q=0.707):
    return lfilter(*dsp.biquad_coeffs("lp", fc, q, SR), x)


def _noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).normal(0, 1, n)


def sweep(f0: float, f1: float, tau_f: float, dur: float, tau_a: float, seed: int = 0, click: float = 0.0, drive: float = 0.0) -> np.ndarray:
    t = _t(dur)
    f = f1 + (f0 - f1) * np.exp(-t / tau_f)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / tau_a)
    if click:
        y = y + click * _noise(len(t), seed) * np.exp(-t / 0.002)
    if drive:
        y = np.tanh(y * (1 + 5 * drive)) / np.tanh(1 + 5 * drive)
    return y


def snare(tones=(180.0, 330.0), tone_tau=0.07, noise_fc=3000.0, noise_tau=0.12, snappy=1.0, dur=0.35, seed=2) -> np.ndarray:
    t = _t(dur)
    y = sum(np.sin(2 * np.pi * f * t) * np.exp(-t / tone_tau) for f in tones) * 0.6
    y = y + snappy * _hp(_bp(_noise(len(t), seed), noise_fc, 0.7), 1200.0) * np.exp(-t / noise_tau) * 0.9
    return y


def clap(seed=5, bursts=4, gap=0.011, tail=0.16, fc=1300.0) -> np.ndarray:
    t = _t(tail + gap * bursts + 0.02)
    n = _bp(_noise(len(t), seed), fc, 0.8)
    env = np.zeros(len(t))
    for i in range(bursts):
        d = i * gap
        env += np.exp(-np.clip(t - d, 0, None) / 0.004) * (t >= d) * 0.9
    env += np.exp(-np.clip(t - bursts * gap, 0, None) / (tail / 4)) * (t >= bursts * gap)
    return n * env


def metal(freqs, dur, tau, hp=7000.0, bp_fc=None, level=0.5) -> np.ndarray:
    t = _t(dur)
    y = sum(np.sign(np.sin(2 * np.pi * f * t + i)) for i, f in enumerate(freqs)) / len(freqs)
    y = _hp(y, hp)
    if bp_fc:
        y = _bp(y, bp_fc, 0.6)
    return y * np.exp(-t / tau) * level


def tom(f0: float, f1: float, tau_a: float, seed=9, noise=0.1) -> np.ndarray:
    return sweep(f0, f1, 0.04, 0.6, tau_a, seed, click=noise)


def rim(f1=1700.0, f2=480.0) -> np.ndarray:
    t = _t(0.08)
    return (np.sin(2 * np.pi * f1 * t) * np.exp(-t / 0.012) + 0.6 * np.sin(2 * np.pi * f2 * t) * np.exp(-t / 0.02))


def cowbell(f1=540.0, f2=800.0, tau=0.09) -> np.ndarray:
    t = _t(0.4)
    return _bp((np.sign(np.sin(2 * np.pi * f1 * t)) + np.sign(np.sin(2 * np.pi * f2 * t))) * 0.5, 700.0, 2.0) * np.exp(-t / tau)


def shaker(seed=11, tau=0.03) -> np.ndarray:
    t = _t(0.15)
    return _hp(_noise(len(t), seed), 5500.0) * np.minimum(t / 0.015, 1.0) * np.exp(-t / tau)


def conga(f=330.0, tau=0.1) -> np.ndarray:
    t = _t(0.4)
    return np.sin(2 * np.pi * np.cumsum(f * (1 + 0.15 * np.exp(-t / 0.02))) / SR) * np.exp(-t / tau) + 0.1 * _noise(len(t), 13) * np.exp(-t / 0.005)


def degrade(x: np.ndarray, bits: int = 12, rate: float = 26040.0, lp: float = 0.0) -> np.ndarray:
    """Converter character: zero-order-hold sample-rate reduction (aliasing and all) plus bit-depth quantisation."""
    if rate < SR:
        idx = (np.floor(np.arange(len(x)) * rate / SR) * SR / rate).astype(int)
        x = x[np.clip(idx, 0, len(x) - 1)]
    if bits < 16:
        lv = 2.0 ** (bits - 1)
        x = np.round(x * lv) / lv
    if lp:
        x = _lp(x, lp)
    return x


# ----------------------------------------------------------------------------- the nine synthesized kits
def _norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    y = x / m * peak if m > 1e-9 else x
    y = dsp.fade(dsp.ensure_2d(y), 0.3, 2.0, SR)
    return y.astype(F32)


def kit_tr909() -> Dict[str, np.ndarray]:
    return {"kick": sweep(165, 50, 0.025, 0.5, 0.16, 1, 0.5, 0.5), "kick2": sweep(210, 55, 0.012, 0.35, 0.09, 2, 0.8, 0.3),
            "snare": snare((185, 330), 0.07, 3200, 0.13, 1.0), "snare2": snare((220, 360), 0.05, 4000, 0.2, 1.3), "clap": clap(5, 4, 0.01, 0.2, 1200),
            "rim": rim(), "hat": metal([300, 440, 590, 800, 1080, 1400], 0.12, 0.025, 7500, level=0.7), "open_hat": metal([300, 440, 590, 800, 1080, 1400], 0.5, 0.18, 7000),
            "hat2": metal([270, 410, 550, 760, 1000, 1330], 0.09, 0.015, 8000), "crash": metal([310, 450, 600, 810, 1100, 1450, 1700], 1.6, 0.6, 5000),
            "tom": tom(190, 100, 0.2), "tom2": tom(140, 80, 0.24), "tom3": tom(110, 60, 0.3), "cowbell": cowbell(), "shaker": shaker(), "conga": conga(300)}


def kit_tr606() -> Dict[str, np.ndarray]:
    return {"kick": sweep(110, 48, 0.02, 0.3, 0.09, 1, 0.2), "kick2": sweep(130, 60, 0.015, 0.22, 0.06, 2, 0.3), "snare": snare((250, 400), 0.04, 5000, 0.09, 1.2, 0.25),
            "snare2": snare((300, 500), 0.03, 6000, 0.14, 1.4, 0.25), "clap": clap(6, 3, 0.012, 0.1, 1800), "rim": rim(2000, 600),
            "hat": metal([420, 560, 700, 900, 1250, 1600], 0.07, 0.018, 9000, level=0.6), "open_hat": metal([420, 560, 700, 900, 1250, 1600], 0.3, 0.1, 8500),
            "hat2": metal([450, 600, 760, 960, 1300, 1700], 0.05, 0.01, 9500), "crash": metal([430, 580, 730, 920, 1300, 1700], 1.0, 0.35, 6500),
            "tom": tom(240, 140, 0.12), "tom2": tom(180, 100, 0.14), "tom3": tom(130, 75, 0.16), "cowbell": cowbell(600, 880, 0.06), "shaker": shaker(12, 0.02), "conga": conga(380, 0.07)}


def kit_linndrum() -> Dict[str, np.ndarray]:
    k = {"kick": sweep(130, 55, 0.02, 0.45, 0.13, 1, 0.4, 0.2), "kick2": sweep(150, 62, 0.015, 0.35, 0.09, 2, 0.5, 0.3), "snare": snare((200, 360), 0.06, 2600, 0.15, 1.1, 0.4),
         "snare2": snare((230, 420), 0.05, 3400, 0.2, 1.2, 0.4), "clap": clap(7, 4, 0.012, 0.18, 1100), "rim": rim(1500, 420),
         "hat": metal([350, 480, 640, 830, 1100, 1450], 0.09, 0.02, 7000), "open_hat": metal([350, 480, 640, 830, 1100, 1450], 0.4, 0.14, 6500),
         "hat2": metal([380, 500, 660, 870, 1150, 1500], 0.06, 0.012, 7500), "crash": metal([330, 470, 620, 840, 1130, 1480], 1.4, 0.5, 5200),
         "tom": tom(210, 115, 0.22), "tom2": tom(160, 90, 0.26), "tom3": tom(120, 68, 0.3), "cowbell": cowbell(520, 790, 0.1), "shaker": shaker(14, 0.035), "conga": conga(320, 0.12)}
    return {n: degrade(v, 8, 28000.0, 11000.0) for n, v in k.items()}


def kit_dmx() -> Dict[str, np.ndarray]:
    k = {"kick": sweep(140, 48, 0.03, 0.55, 0.2, 1, 0.5, 0.45), "kick2": sweep(170, 52, 0.02, 0.4, 0.12, 2, 0.7, 0.35), "snare": snare((190, 340), 0.08, 2800, 0.16, 1.1, 0.42),
         "snare2": snare((210, 400), 0.05, 3600, 0.22, 1.25, 0.4), "clap": clap(8, 5, 0.009, 0.2, 1250), "rim": rim(1650, 500),
         "hat": metal([320, 450, 600, 790, 1050, 1370], 0.1, 0.022, 7200), "open_hat": metal([320, 450, 600, 790, 1050, 1370], 0.45, 0.16, 6800),
         "hat2": metal([340, 470, 630, 820, 1080, 1400], 0.07, 0.014, 7800), "crash": metal([320, 460, 610, 830, 1120, 1470], 1.5, 0.55, 5000),
         "tom": tom(200, 108, 0.24), "tom2": tom(150, 84, 0.28), "tom3": tom(115, 64, 0.32), "cowbell": cowbell(), "shaker": shaker(15), "conga": conga(310, 0.13)}
    return {n: degrade(v, 12, 32000.0, 13000.0) for n, v in k.items()}


def kit_mpc60() -> Dict[str, np.ndarray]:
    base = kit_tr909()
    mix = {"kick": sweep(120, 48, 0.03, 0.6, 0.24, 21, 0.4, 0.5), "kick2": sweep(150, 52, 0.02, 0.45, 0.15, 22, 0.6, 0.4),
           "snare": snare((175, 300), 0.09, 2400, 0.2, 1.0, 0.45, 23), "snare2": snare((205, 380), 0.06, 3000, 0.28, 1.2, 0.45, 24)}
    base.update(mix)
    return {n: degrade(v, 12, 40000.0, 16000.0) for n, v in base.items()}


def kit_sp1200() -> Dict[str, np.ndarray]:
    base = kit_dmx()
    base["kick"] = sweep(125, 46, 0.03, 0.6, 0.24, 31, 0.5, 0.7)
    base["snare"] = snare((170, 290), 0.1, 2200, 0.22, 1.1, 0.45, 32)
    return {n: np.tanh(degrade(v, 12, 26040.0, 10500.0) * 1.4) for n, v in base.items()}


def kit_sp404() -> Dict[str, np.ndarray]:
    base = kit_mpc60()
    out = {}
    for i, (n, v) in enumerate(base.items()):
        y = np.tanh(_lp(v, 9000.0) * 1.8)
        y = y + 0.01 * _hp(_noise(len(y), 40 + i), 3000.0) * np.exp(-_t(len(y) / SR) / 0.3)[: len(y)]
        out[n] = y
    return out


def kit_simmons() -> Dict[str, np.ndarray]:
    def pew(f0, f1, tau, tau_f=0.05, noise=0.4):
        return sweep(f0, f1, tau_f, 0.8, tau, 51, click=noise, drive=0.3)

    return {"kick": sweep(110, 40, 0.04, 0.7, 0.3, 52, 0.5, 0.4), "kick2": sweep(150, 50, 0.03, 0.5, 0.2, 53, 0.6, 0.3), "snare": snare((230, 400), 0.1, 3500, 0.18, 1.0, 0.5, 54),
            "snare2": snare((260, 450), 0.12, 4200, 0.25, 1.2, 0.5, 55), "clap": clap(9, 4, 0.01, 0.25, 1400), "rim": rim(1900, 520),
            "hat": metal([500, 680, 880, 1120, 1500, 1950], 0.07, 0.015, 9000), "open_hat": metal([500, 680, 880, 1120, 1500, 1950], 0.35, 0.12, 8500),
            "hat2": metal([520, 700, 900, 1150, 1550, 2000], 0.05, 0.01, 9500), "crash": metal([480, 660, 860, 1100, 1480, 1900], 1.2, 0.4, 6000),
            "tom": pew(520, 160, 0.4), "tom2": pew(420, 120, 0.45), "tom3": pew(320, 90, 0.5), "cowbell": cowbell(600, 910, 0.08), "shaker": shaker(56), "conga": conga(350)}


def kit_dr110() -> Dict[str, np.ndarray]:
    t = _t(0.25)
    k = {"kick": sweep(100, 55, 0.03, 0.3, 0.1, 61, 0.3), "kick2": sweep(120, 60, 0.02, 0.2, 0.06, 62, 0.4), "snare": snare((260, 420), 0.04, 4500, 0.1, 1.3, 0.25, 63),
         "snare2": snare((300, 480), 0.03, 5500, 0.15, 1.4, 0.25, 64), "clap": clap(10, 3, 0.012, 0.1, 1500), "rim": rim(2100, 700),
         "hat": metal([450, 620, 800, 1000, 1400, 1800], 0.06, 0.014, 9000), "open_hat": metal([450, 620, 800, 1000, 1400, 1800], 0.3, 0.1, 8500),
         "hat2": metal([470, 640, 820, 1040, 1450, 1850], 0.04, 0.01, 9500), "crash": metal([460, 630, 810, 1020, 1420, 1830], 0.9, 0.3, 6500),
         "tom": tom(230, 130, 0.12), "tom2": tom(170, 95, 0.14), "tom3": tom(125, 70, 0.16), "cowbell": cowbell(620, 900, 0.05), "shaker": shaker(65, 0.02), "conga": conga(360, 0.08)}
    return {n: degrade(v, 10, 22050.0, 9000.0) for n, v in k.items()}


KITS = {"tr909": ("TR-909 (synth)", kit_tr909), "tr606": ("TR-606 (synth)", kit_tr606), "linndrum": ("LinnDrum (synth)", kit_linndrum), "dmx": ("DMX (synth)", kit_dmx),
        "mpc60": ("MPC60 (synth)", kit_mpc60), "sp1200": ("SP-1200 (synth)", kit_sp1200), "sp404": ("SP-404 (synth)", kit_sp404), "simmons": ("Simmons SDS-V (synth)", kit_simmons),
        "dr110": ("DR-110 (synth)", kit_dr110)}
LABEL_OF = {"kick": "kick", "kick2": "kick", "snare": "snare", "snare2": "snare", "clap": "clap", "rim": "rim", "hat": "hat", "hat2": "hat", "open_hat": "open_hat",
            "crash": "cymbal", "tom": "tom", "tom2": "tom", "tom3": "tom", "cowbell": "cowbell", "shaker": "perc", "conga": "conga"}


def build(out_dir: str, verbose: bool = False) -> dict:
    """Render the synthesized kits into out_dir/machines and write pack.json (used by `python -m sampire.machines`)."""
    from . import asset as assetmod

    items = []
    for kid, (title, fn) in KITS.items():
        for name, y in fn().items():
            rel = os.path.join("machines", kid, "%s-%s.flac" % (kid, name))
            path = os.path.join(out_dir, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            assetmod.save_audio(path, _norm(y), SR, "PCM_16")
            items.append(dict(name="%s-%s" % (kid, name), file=rel, kind="machine", machine=title, label=LABEL_OF[name], license="CC0-1.0", bpm=0, key="", pack="machines",
                              tags=[kid, "drum-machine", "synth", LABEL_OF[name], "one-shot"], about="Synthesized homage to the %s" % title.replace(" (synth)", "")))
    pack = dict(id="machines", title="Synthesized drum machine homages (CC0)", license="CC0-1.0", source="sampire.machines (this repository)",
                credit="Made by code in sampire/machines.py. Not recordings of the hardware; trademarks belong to their owners.",
                about="TR-909, TR-606, LinnDrum, DMX, MPC60, SP-1200, SP-404, Simmons SDS-V and DR-110 flavored kits.", items=items)
    os.makedirs(os.path.join(out_dir, "machines"), exist_ok=True)
    return pack


# ----------------------------------------------------------------------------- presets
def machine_names() -> List[str]:
    from . import samples

    return list(samples.machines())


def profile(name: str) -> dict:
    return {**DEFAULT_PROFILE, **PROFILES.get(name, {})}


FALLBACK = {"perc": ["perc", "maracas", "clave", "cowbell", "rim"], "conga": ["conga", "clave", "tom"], "cymbal": ["cymbal", "open_hat"], "rim": ["rim", "clave", "snare"],
            "cowbell": ["cowbell", "clave", "perc"], "clap": ["clap", "rim", "snare"], "hat": ["hat", "open_hat"], "open_hat": ["open_hat", "cymbal", "hat"], "tom": ["tom", "conga"]}


def pick_kit(name: str) -> List[dict]:
    """Sixteen entries for a machine in the standard pad order (kicks, snares, clap, rim, hats, cymbal, toms, cowbell, perc, conga).
    Never repeats a sample; falls back to a related sound when the machine has none of a kind."""
    from . import samples

    items = samples.machines().get(name, [])
    by: Dict[str, List[dict]] = {}
    for it in items:
        by.setdefault(it.get("label", "perc"), []).append(it)
    taken = set()
    out = []
    for lab in LAYOUT:
        chosen = None
        for cand in FALLBACK.get(lab, [lab]) if lab not in ("kick", "snare") else [lab]:
            pool = [it for it in by.get(cand, []) if it["name"] not in taken]
            if pool:
                chosen = pool[0]
                break
        if chosen is None:
            pool = [it for it in items if it["name"] not in taken]
            chosen = pool[0] if pool else None
        if chosen is not None:
            taken.add(chosen["name"])
            out.append(chosen)
    return out
