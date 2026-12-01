"""Generator for the onboard sample set (python -m sampire.content --out DIR).

Everything here is made from code, so it is free to use, chop and release:
  * original loops and one-shots composed for SAMPire (CC0)
  * public domain compositions (Bach, Satie, Beethoven, Greensleeves, Amazing Grace) played by the built-in synths
  * synthetic voice (eSpeak NG output when the `espeak-ng` program is available, otherwise a formant choir only)
Rendering is deterministic, so the files in the repo can always be rebuilt exactly."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import lfilter

from . import demo, dsp
from . import asset as assetmod
from .config import SAMPLE_RATE
from .fx import DelayFX, ReverbFX, TapeFX, VinylFX

SR = SAMPLE_RATE
F32 = np.float32
RNG = np.random.default_rng


def mtof(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69.0) / 12.0)


def _env(n: int, a: float, d: float, s: float, r: float, hold: Optional[float] = None) -> np.ndarray:
    """ADSR over n samples (a, d, r in seconds, s level)."""
    t = np.arange(n) / SR
    e = np.minimum(t / max(a, 1e-4), 1.0)
    e = np.where(t > a, 1.0 + (s - 1.0) * np.minimum((t - a) / max(d, 1e-4), 1.0), e)
    end = (n / SR) if hold is None else hold
    rel = np.clip((t - (end - r)) / max(r, 1e-4), 0.0, 1.0)
    return (e * (1.0 - rel)).astype(F32)


# ----------------------------------------------------------------------------- instruments (mono)
def piano(freq: float, dur: float = 1.5, vel: float = 0.8) -> np.ndarray:
    n = int(dur * SR) + int(0.4 * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for k in range(1, 9):
        f = freq * k * (1.0 + 0.0003 * k * k)
        if f > 9000:
            break
        y += (1.0 / k ** 1.25) * np.sin(2 * np.pi * f * t + 0.3 * k) * np.exp(-t * (1.2 + 0.9 * k) / max(dur, 0.4) * 1.6)
    hammer = RNG(int(freq * 7) & 0xFFFF).normal(0, 1, n) * np.exp(-t * 90.0)
    hammer = lfilter(*dsp.biquad_coeffs("bp", min(freq * 4, 5000.0), 1.0, SR), hammer)
    y = y + 0.05 * hammer
    y *= np.minimum(t / 0.004, 1.0) * np.exp(-t * 0.25)
    cut = int(dur * SR)
    y[cut:] *= np.exp(-(np.arange(n - cut)) / SR * 14.0)
    return (y * vel * 0.5).astype(F32)


def epiano(freq: float, dur: float = 1.5, vel: float = 0.8) -> np.ndarray:
    n = int(dur * SR) + int(0.3 * SR)
    t = np.arange(n) / SR
    idx = 2.4 * vel * np.exp(-t * 5.0)
    y = np.sin(2 * np.pi * freq * t + idx * np.sin(2 * np.pi * freq * t))
    y += 0.12 * np.sin(2 * np.pi * freq * 14 * t) * np.exp(-t * 18.0)
    y *= np.minimum(t / 0.003, 1.0) * np.exp(-t * 1.4)
    cut = int(dur * SR)
    y[cut:] *= np.exp(-(np.arange(n - cut)) / SR * 12.0)
    return (y * 0.45 * vel).astype(F32)


def pluck(freq: float, dur: float = 0.8, vel: float = 0.8) -> np.ndarray:
    n = int(dur * SR)
    period = max(int(round(SR / freq)), 4)
    x = np.zeros(n)
    x[:period] = RNG(int(freq) & 0xFFFF).uniform(-1, 1, period)
    a = np.zeros(period + 2)
    a[0], a[period], a[period + 1] = 1.0, -0.5 * 0.997, -0.5 * 0.997
    y = lfilter([1.0], a, x)
    return (y * vel * 0.6).astype(F32)


def _saw(freq: float, n: int, detune: float = 0.0, phase: float = 0.0) -> np.ndarray:
    t = np.arange(n) / SR
    k_max = int(min(40, 12000.0 / max(freq, 20.0)))
    y = np.zeros(n)
    for k in range(1, k_max + 1):
        y += np.sin(2 * np.pi * freq * (1 + detune) * k * t + phase * k) / k
    return y * (2 / np.pi)


def strings(freq: float, dur: float = 3.0, vel: float = 0.7) -> np.ndarray:
    n = int(dur * SR) + int(0.8 * SR)
    y = sum(_saw(freq, n, d, p) for d, p in ((-0.004, 0.0), (0.0, 1.3), (0.005, 2.1))) / 3.0
    y = lfilter(*dsp.biquad_coeffs("lp", min(freq * 6, 5200.0), 0.7, SR), y)
    return (y * _env(n, 0.5, 0.4, 0.8, 0.7, dur) * vel * 0.5).astype(F32)


def bass(freq: float, dur: float = 0.5, vel: float = 0.9, sub: float = 0.6) -> np.ndarray:
    n = int(dur * SR) + int(0.1 * SR)
    t = np.arange(n) / SR
    y = _saw(freq, n) * 0.5
    cut = 300.0 + 1800.0 * np.exp(-t * 14.0)
    y = lfilter(*dsp.biquad_coeffs("lp", 900.0, 0.9, SR), y)
    y = y * (0.4 + 0.6 * np.exp(-t * 10.0)) + sub * np.sin(2 * np.pi * freq * t)
    return (y * _env(n, 0.004, 0.2, 0.7, 0.06, dur) * vel * 0.6).astype(F32)


def stab(freqs, dur: float = 0.25, vel: float = 0.8) -> np.ndarray:
    n = int(dur * SR) + int(0.2 * SR)
    y = sum(_saw(f, n, 0.003) for f in freqs) / len(freqs)
    t = np.arange(n) / SR
    y = lfilter(*dsp.biquad_coeffs("lp", 2800.0, 1.2, SR), y)
    return (y * _env(n, 0.005, 0.12, 0.35, 0.08, dur) * vel * 0.55).astype(F32)


def choir(freq: float, dur: float = 4.0, vowel: str = "ah", vel: float = 0.7) -> np.ndarray:
    n = int(dur * SR) + int(0.8 * SR)
    t = np.arange(n) / SR
    vib = 1.0 + 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(t / 0.8, 1.0)
    phase = 2 * np.pi * np.cumsum(freq * vib) / SR
    k_max = int(min(60, 9000.0 / freq))
    glottal = sum(np.sin(k * phase) / (k ** 1.1) for k in range(1, k_max + 1))
    F = {"ah": (800, 1150, 2900), "oh": (450, 800, 2830), "oo": (325, 700, 2530), "eh": (530, 1840, 2480)}[vowel]
    y = np.zeros(n)
    for f, g in zip(F, (1.0, 0.55, 0.25)):
        y += g * lfilter(*dsp.biquad_coeffs("bp", f, 6.0, SR), glottal)
    y += 0.03 * RNG(5).normal(0, 1, n)
    return (y * _env(n, 0.6, 0.5, 0.85, 0.9, dur) * vel * 0.9).astype(F32)


def kick808(dur: float = 0.8, f0: float = 52.0, drive: float = 0.2) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 + 90.0 * np.exp(-t * 35.0)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    y = np.tanh(y * (1 + 4 * drive)) / np.tanh(1 + 4 * drive)
    return (y * 0.95).astype(F32)


def tom(freq: float = 110.0) -> np.ndarray:
    t = np.arange(int(0.5 * SR)) / SR
    f = freq * (1 + 0.8 * np.exp(-t * 30.0))
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9.0)
    y += 0.2 * RNG(9).normal(0, 1, len(t)) * np.exp(-t * 80.0)
    return (y * 0.8).astype(F32)


def rim() -> np.ndarray:
    t = np.arange(int(0.08 * SR)) / SR
    y = np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 90.0) + 0.5 * np.sin(2 * np.pi * 480 * t) * np.exp(-t * 60.0)
    return (y * 0.6).astype(F32)


def cowbell() -> np.ndarray:
    t = np.arange(int(0.4 * SR)) / SR
    sq = lambda f: np.sign(np.sin(2 * np.pi * f * t))
    y = (sq(540) + sq(800)) * 0.25
    y = lfilter(*dsp.biquad_coeffs("bp", 700, 2.0, SR), y) * np.exp(-t * 11.0)
    return (y * 0.8).astype(F32)


def shaker() -> np.ndarray:
    t = np.arange(int(0.12 * SR)) / SR
    y = lfilter(*dsp.biquad_coeffs("hp", 5500, 0.7, SR), RNG(11).normal(0, 1, len(t)))
    return (y * np.minimum(t / 0.02, 1.0) * np.exp(-t * 28.0) * 0.4).astype(F32)


def snare_v(body: float = 190.0, noise_hz: float = 2200.0, decay: float = 17.0) -> np.ndarray:
    t = np.arange(int(0.3 * SR)) / SR
    n = lfilter(*dsp.biquad_coeffs("bp", noise_hz, 0.6, SR), RNG(2).normal(0, 1, len(t)))
    y = n * np.exp(-t * decay) * 0.9 + np.sin(2 * np.pi * body * t) * np.exp(-t * 28.0) * 0.5
    return (y * 0.8).astype(F32)


# ----------------------------------------------------------------------------- tiny sequencer
class Canvas:
    def __init__(self, seconds: float):
        self.n = int(seconds * SR)
        self.buf = np.zeros((self.n, 2), dtype=F32)

    def put(self, sample: np.ndarray, t: float, gain: float = 1.0, pan: float = 0.0) -> None:
        i = int(t * SR)
        if i >= self.n or i < 0:
            return
        m = min(len(sample), self.n - i)
        ang = (pan + 1) * np.pi / 4
        self.buf[i:i + m, 0] += sample[:m] * gain * np.cos(ang) * 1.414
        self.buf[i:i + m, 1] += sample[:m] * gain * np.sin(ang) * 1.414


def swing_time(step: int, step_len: float, swing: float) -> float:
    return step * step_len + (swing * step_len * 0.5 if step % 2 else 0.0)


def finish(c: Canvas, loop_len: Optional[float] = None, rev: float = 0.0, peak_db: float = -1.5, fade: float = 0.02) -> np.ndarray:
    y = c.buf
    if rev > 0:
        y = ReverbFX(SR, room=0.7, mix=rev).process(y.copy())
    if loop_len is not None:                        # fold the tail back to the start so the loop is seamless
        n = int(loop_len * SR)
        out = y[:n].copy()
        tail = y[n:]
        out[: len(tail)] += tail[: n]
        y = out
    y = dsp.fade(y, 0.0 if loop_len else 2.0, fade * 1000 if not loop_len else 0.0, SR) if False else y
    y = dsp.normalize(y, peak_db)
    if loop_len is None:
        y = dsp.fade(y, 3.0, 30.0, SR)
    return y.astype(F32)


# ----------------------------------------------------------------------------- compositions
def song_boombap() -> np.ndarray:
    bpm, bars = 90, 4
    beat = 60.0 / bpm
    step = beat / 4
    L = bars * 4 * beat
    c = Canvas(L + 2.0)
    k, s, hc, ho = kick808(0.5, 55), snare_v(185, 2000, 15), demo.hat(False), demo.hat(True)
    for b in range(bars):
        o = b * 16
        for st, g in ((0, 1.0), (7, 0.8), (10, 0.9), (13 if b % 2 else 15, 0.6)):
            c.put(k, swing_time(o + st, step, 0.25), g)
        for st in (4, 12):
            c.put(s, swing_time(o + st, step, 0.25), 0.9)
        for st in range(0, 16, 2):
            c.put(hc, swing_time(o + st, step, 0.25), 0.55 if st % 4 else 0.75, pan=0.2)
        if b % 2:
            c.put(ho, swing_time(o + 14, step, 0.25), 0.6, pan=0.2)
    line = [(0, 38, 2), (3, 38, 1), (6, 41, 2), (8, 36, 3), (13, 43, 2)]
    for b in range(bars):
        for st, m, ln in line:
            c.put(bass(mtof(m), ln * step * 0.9, 0.8), swing_time(b * 16 + st, step, 0.25), 0.8)
    return finish(c, L, rev=0.08)


def song_funk_break() -> np.ndarray:
    bpm, bars = 102, 2
    beat = 60.0 / bpm
    step = beat / 4
    L = bars * 4 * beat
    c = Canvas(L + 1.5)
    k, s, hc, ho, cl, tm = demo.kick(), snare_v(200, 2600, 20), demo.hat(False), demo.hat(True), demo.clap(), tom(120)
    pat_k = [0, 3, 6, 10, 11] + [16, 19, 22, 26]
    pat_s = [4, 12, 15, 20, 28]
    for st in pat_k:
        c.put(k, st * step, 0.95)
    for st in pat_s:
        c.put(s, st * step, 0.9 if st not in (15,) else 0.4)
    for st in range(0, 32, 1):
        if st % 2 == 0 or st in (3, 11, 19, 27):
            c.put(hc, st * step, 0.6 if st % 4 else 0.85, pan=-0.2)
    c.put(ho, 14 * step, 0.7)
    c.put(ho, 30 * step, 0.7)
    c.put(tm, 29 * step, 0.7, pan=-0.3)
    c.put(cl, 31 * step, 0.6)
    return finish(c, L, rev=0.06)


def song_lofi_keys() -> np.ndarray:
    bpm, bars = 78, 4
    beat = 60.0 / bpm
    L = bars * 4 * beat
    c = Canvas(L + 3.0)
    chords = [(50, 53, 57, 60, 64), (43, 53, 59, 62, 65), (48, 52, 55, 59, 62), (45, 55, 61, 64, 67)]   # Dm9 G13 Cmaj9 A7alt
    for b, ch in enumerate(chords):
        t0 = b * 4 * beat
        for j, m in enumerate(ch):
            c.put(epiano(mtof(m), 3.0, 0.7), t0 + j * 0.018, 0.5, pan=-0.3 + 0.15 * j)
        for hit in (1.5, 3.0):
            for j, m in enumerate(ch[1:4]):
                c.put(epiano(mtof(m + 12), 0.6, 0.5), t0 + hit * beat + j * 0.015, 0.25, pan=0.2)
    k, s, hc = demo.kick(), snare_v(180, 1800, 22), demo.hat()
    step = beat / 4
    for b in range(bars):
        o = b * 16
        c.put(k, swing_time(o, step, 0.3), 0.7)
        c.put(k, swing_time(o + 10, step, 0.3), 0.55)
        c.put(s, swing_time(o + 4, step, 0.3), 0.55)
        c.put(s, swing_time(o + 12, step, 0.3), 0.55)
        for st in range(0, 16, 2):
            c.put(hc, swing_time(o + st, step, 0.3), 0.35)
    y = finish(c, L, rev=0.12)
    y = TapeFX(SR, wow=0.35, flutter=0.2, drive=0.15, tone_hz=7000.0).process(y)
    y = VinylFX(SR, crackle=0.5, hiss=0.25, seed=3).process(y)
    return dsp.normalize(y, -1.5)


def song_dub_bass() -> np.ndarray:
    bpm, bars = 70, 4
    beat = 60.0 / bpm
    L = bars * 4 * beat
    c = Canvas(L + 3.0)
    for b in range(bars):
        o = b * 4 * beat
        for t, m, ln in ((0, 31, 1.0), (1.5, 31, 0.5), (2.0, 34, 1.0), (3.25, 29, 0.75)):
            c.put(bass(mtof(m), ln * beat, 0.9, 0.9), o + t * beat, 0.9)
    r = rim()
    for b in range(bars):
        c.put(r, b * 4 * beat + 2.5 * beat, 0.9, pan=0.4)
        c.put(r, b * 4 * beat + 3.5 * beat, 0.6, pan=0.4)
        c.put(demo.kick(), b * 4 * beat, 0.8)
        c.put(snare_v(), b * 4 * beat + 2 * beat, 0.7)
    y = c.buf
    y = DelayFX(SR, time_s=beat * 0.75, feedback=0.5, mix=0.35).process(y.copy())
    c.buf = y
    return finish(c, L, rev=0.1)


def song_house_stabs() -> np.ndarray:
    bpm, bars = 124, 4
    beat = 60.0 / bpm
    L = bars * 4 * beat
    c = Canvas(L + 1.5)
    k, hc, ho, cl = kick808(0.35, 50, 0.1), demo.hat(False), demo.hat(True), demo.clap()
    for b in range(bars):
        for q in range(4):
            t = (b * 4 + q) * beat
            c.put(k, t, 0.95)
            c.put(ho, t + beat / 2, 0.55, pan=0.2)
            c.put(hc, t + beat / 4, 0.3)
            c.put(hc, t + 3 * beat / 4, 0.3)
        c.put(cl, (b * 4 + 1) * beat, 0.7)
        c.put(cl, (b * 4 + 3) * beat, 0.7)
    chord = [mtof(m) for m in (57, 60, 64, 67)]
    chord2 = [mtof(m) for m in (55, 59, 62, 65)]
    for b in range(bars):
        for pos, ch in ((0.5, chord), (1.75, chord), (2.5, chord2), (3.5, chord)):
            c.put(stab(ch, 0.18), (b * 4 + pos) * beat, 0.7, pan=-0.1)
        c.put(bass(mtof(33 if b % 2 == 0 else 31), beat * 0.4), (b * 4 + 0.5) * beat, 0.8)
        c.put(bass(mtof(33 if b % 2 == 0 else 31), beat * 0.4), (b * 4 + 2.5) * beat, 0.8)
    return finish(c, L, rev=0.1)


def song_ambient_strings() -> np.ndarray:
    bpm, bars = 60, 4
    beat = 1.0
    L = bars * 4 * beat
    c = Canvas(L + 4.0)
    chords = [(48, 55, 60, 64, 71), (45, 52, 60, 64, 67), (41, 53, 60, 64, 69), (43, 50, 59, 62, 67)]
    for b, ch in enumerate(chords):
        for j, m in enumerate(ch):
            c.put(strings(mtof(m), 4.2, 0.6), b * 4.0 + j * 0.05, 0.5, pan=-0.6 + 0.3 * j)
    return finish(c, L, rev=0.35)


def song_pluck_arp() -> np.ndarray:
    bpm, bars = 110, 4
    beat = 60.0 / bpm
    step = beat / 4
    L = bars * 4 * beat
    c = Canvas(L + 2.0)
    prog = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 52, 55, 59), (55, 59, 62, 65)]
    order = [0, 2, 1, 3, 2, 1, 3, 2, 0, 2, 1, 3, 2, 3, 1, 2]
    for b, ch in enumerate(prog):
        for st in range(16):
            m = ch[order[st]] + (12 if st % 8 == 7 else 0)
            c.put(pluck(mtof(m + 12), 0.6, 0.8 if st % 4 == 0 else 0.55), (b * 16 + st) * step, 0.7, pan=-0.4 + 0.8 * (st % 4) / 3)
        c.put(bass(mtof(ch[0] - 12), 4 * beat * 0.95, 0.8, 0.8), b * 4 * beat, 0.6)
    return finish(c, L, rev=0.15)


def song_trap() -> np.ndarray:
    bpm, bars = 140, 4
    beat = 60.0 / bpm
    step = beat / 4
    L = bars * 4 * beat
    c = Canvas(L + 1.5)
    k, cl, hc = kick808(1.2, 45, 0.5), demo.clap(), demo.hat()
    for b in range(bars):
        o = b * 16
        for st in (0, 7, 10) if b % 2 == 0 else (0, 3, 10, 14):
            c.put(k, (o + st) * step, 0.95)
        c.put(cl, (o + 8) * step, 0.85)
        for st in range(16):
            c.put(hc, (o + st) * step, 0.35 + 0.15 * (st % 2 == 0), pan=0.15)
        if b % 2:
            for j in range(6):
                c.put(hc, (o + 12) * step + j * step / 3, 0.3 + 0.08 * j)
    return finish(c, L, rev=0.05)


# --- public domain compositions (arrangements are original; the music is public domain)
def _play(events, inst, bpm: float, tail: float = 3.0, gain: float = 0.8, pan: float = 0.0, canvas: Optional[Canvas] = None):
    beat = 60.0 / bpm
    end = max(t + d for t, _, d, _ in events) * beat
    c = canvas or Canvas(end + tail)
    for t, m, d, v in events:
        c.put(inst(mtof(m), d * beat * 1.05, v), t * beat, gain, pan)
    return c


def song_satie() -> np.ndarray:
    """After Satie, Gymnopedie No. 1 (1888): the opening, alternating Gmaj7 and Dmaj7 under the melody."""
    ev = []
    for bar in range(8):
        o = bar * 3.0
        bass_m, ch = ((43, (59, 62, 66)) if bar % 2 == 0 else (38, (57, 61, 66)))
        ev.append((o, bass_m - 0, 1.0, 0.7))
        for m in ch:
            ev.append((o + 1.0, m, 2.0, 0.5))
    mel = [(12.0, 78, 1.5), (13.5, 81, 1.5), (15.0, 79, 1.0), (16.0, 78, 1.0), (17.0, 74, 1.0), (18.0, 73, 1.5), (19.5, 74, 1.5),
           (21.0, 78, 3.0)]
    c = _play(ev, piano, 73, tail=4.0, gain=0.7)
    _play([(t, m, d, 0.85) for t, m, d in mel], piano, 73, canvas=c, gain=0.85, pan=0.1)
    return finish(c, None, rev=0.3)


def song_bach_prelude() -> np.ndarray:
    """Bach, Prelude in C major (BWV 846, 1722): the first eight bars."""
    bars = [(36, (60, 64, 67, 72, 76)), (36, (60, 62, 69, 74, 77)), (35, (59, 62, 67, 74, 77)), (36, (60, 64, 67, 72, 76)),
            (36, (60, 64, 69, 76, 81)), (36, (60, 62, 66, 69, 74)), (35, (59, 62, 67, 74, 79)), (35, (59, 60, 64, 67, 72))]
    ev = []
    for i, (bmid, ch) in enumerate(bars):
        o = i * 4.0
        n1, n2, n3, n4, n5 = ch
        ev.append((o, bmid, 4.0, 0.6))
        for half in range(2):
            seq = [n1, n2, n3, n4, n5, n3, n4, n5]
            for j, m in enumerate(seq):
                ev.append((o + half * 2.0 + j * 0.25, m, 0.9, 0.62))
    c = _play(ev, piano, 66, tail=4.0, gain=0.7)
    return finish(c, None, rev=0.25)


def song_fur_elise() -> np.ndarray:
    """Beethoven, Fur Elise (1810): the A-minor theme."""
    e = 0.5
    mel = [(0, 76), (1, 75), (2, 76), (3, 75), (4, 76), (5, 71), (6, 74), (7, 72), (8, 69)]
    ev = [(t * e, m, e * 0.9 if t < 8 else 1.5 * e, 0.85) for t, m in mel]
    ev += [(10 * e, 60, e, 0.8), (11 * e, 64, e, 0.8), (12 * e, 69, e, 0.8), (13 * e, 71, 1.5 * e, 0.85)]
    ev += [(16 * e, 64, e, 0.8), (17 * e, 68, e, 0.8), (18 * e, 71, e, 0.8), (19 * e, 72, 1.5 * e, 0.85)]
    ev += [(22 * e, 64, e, 0.8)]
    ev += [(22.0 * e + k * e, m, e * 0.9, 0.85) for k, m in enumerate([76, 75, 76, 75, 76, 71, 74, 72, 69])]
    ev += [(31 * e, 60, e, 0.8), (32 * e, 64, e, 0.8), (33 * e, 69, e, 0.8), (34 * e, 71, 1.5 * e, 0.85)]
    ev += [(37 * e, 64, e, 0.8), (38 * e, 72, e, 0.8), (39 * e, 71, e, 0.8), (40 * e, 69, 3 * e, 0.9)]
    lh = []
    for t, notes in ((9.0, (45, 52, 57)), (15.0, (40, 52, 56)), (18.0, (45, 52, 57)), (30.0, (45, 52, 57)), (36.0, (40, 52, 56))):
        for j, m in enumerate(notes):
            lh.append(((t + j) * e, m, e, 0.6))
    c = _play(ev, piano, 120, tail=3.0, gain=0.75)
    _play(lh, piano, 120, canvas=c, gain=0.6, pan=-0.1)
    return finish(c, None, rev=0.22)


def song_greensleeves() -> np.ndarray:
    """Greensleeves (traditional, 16th century): the first strain in A minor."""
    q = 1.0
    mel = [(0.5, 69, 0.5), (1.0, 72, 1.0), (2.0, 74, 0.5), (2.5, 76, 0.75), (3.25, 77, 0.25), (3.5, 76, 0.5), (4.0, 74, 1.0), (5.0, 71, 0.5),
           (5.5, 67, 0.75), (6.25, 69, 0.25), (6.5, 71, 0.5), (7.0, 72, 1.0), (8.0, 69, 0.5), (8.5, 69, 0.75), (9.25, 68, 0.25),
           (9.5, 69, 0.5), (10.0, 71, 1.0), (11.0, 68, 1.0), (12.0, 64, 1.5)]
    c = _play([(t * q, m, d * q, 0.8) for t, m, d in mel], pluck, 96, tail=3.0, gain=0.9)
    pads = [(0.0, (45, 52, 57)), (2.0, (50, 57, 62)), (4.0, (43, 50, 55)), (6.0, (47, 54, 59)), (8.0, (45, 52, 57)), (10.0, (40, 52, 56)), (12.0, (45, 52, 57))]
    for t, ch in pads:
        for j, m in enumerate(ch):
            c.put(strings(mtof(m), 2.2, 0.4), t * 60.0 / 96, 0.35, pan=-0.3 + 0.3 * j)
    return finish(c, None, rev=0.25)


def song_amazing_grace() -> np.ndarray:
    """Amazing Grace (traditional hymn tune, 1835): first verse melody in G."""
    mel = [(0, 62, 1), (1, 67, 2), (3, 71, 0.5), (3.5, 67, 0.5), (4, 71, 2), (6, 69, 1), (7, 67, 2), (9, 64, 1), (10, 62, 3),
           (13, 62, 1), (14, 67, 2), (16, 71, 0.5), (16.5, 67, 0.5), (17, 71, 2), (19, 69, 1), (20, 74, 3)]
    c = _play([(t, m, d, 0.8) for t, m, d in mel], lambda f, d, v: choir(f, d, "oh", v), 80, tail=3.0, gain=0.9)
    for t, ch in ((0, (43, 50, 55)), (6, (36, 52, 55)), (12, (43, 50, 55)), (18, (38, 50, 54))):
        for j, m in enumerate(ch):
            c.put(strings(mtof(m), 5.0, 0.35), t * 60.0 / 80, 0.3, pan=-0.2 + 0.2 * j)
    return finish(c, None, rev=0.3)


# --- voice and textures
def espeak(text: str, speed: int = 140, pitch: int = 40, voice: str = "en-us") -> Optional[np.ndarray]:
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "t.wav")
        subprocess.run([exe, "-v", voice, "-s", str(speed), "-p", str(pitch), "-w", f, text], check=True, capture_output=True, timeout=30)
        a = assetmod.load_audio(f)
    return a.data[:, 0]


def voice_phrases() -> Optional[np.ndarray]:
    phrases = [("check one two", 135, 45), ("sample this", 150, 30), ("break it down", 120, 20), ("yeah", 110, 50),
               ("one more time", 130, 35), ("ninety nine, ninety nine", 145, 55), ("drop the beat", 125, 25),
               ("this is the sound of the machine", 140, 40), ("hey", 100, 60), ("ow", 90, 20)]
    parts = []
    gap = np.zeros(int(0.45 * SR), dtype=F32)
    for text, sp, pt in phrases:
        v = espeak(text, sp, pt)
        if v is None:
            return None
        v = v / (np.abs(v).max() + 1e-9) * 0.85
        parts += [v.astype(F32), gap]
    y = dsp.ensure_2d(np.concatenate(parts))
    return dsp.normalize(y, -1.5)


def voice_choir() -> np.ndarray:
    c = Canvas(14.0)
    for j, (m, v) in enumerate(((48, "ah"), (55, "ah"), (60, "oh"), (63, "ah"), (67, "oo"), (70, "ah"), (74, "eh"))):
        c.put(choir(mtof(m), 9.0, v, 0.6), 0.3 * j, 0.5, pan=-0.6 + 0.2 * j)
    return finish(c, None, rev=0.3)


def texture_vinyl() -> np.ndarray:
    n = 12 * SR
    y = dsp.ensure_2d(np.zeros(n, dtype=F32))
    y = VinylFX(SR, crackle=0.8, hiss=0.6, tone_hz=9000.0, seed=11).process(y)
    return dsp.normalize(y, -6.0)


def texture_rain() -> np.ndarray:
    n = 12 * SR
    rng = RNG(21)
    x = rng.normal(0, 1, (n, 2)).astype(F32)
    x = lfilter(*dsp.biquad_coeffs("bp", 3500, 0.4, SR), x, axis=0)
    drops = (rng.random((n, 2)) < 0.0004) * rng.uniform(0.3, 1.0, (n, 2))
    drops = lfilter(*dsp.biquad_coeffs("hp", 1500, 0.7, SR), drops, axis=0)
    return dsp.normalize((x * 0.25 + drops * 1.5).astype(F32), -8.0)


def oneshots() -> Dict[str, np.ndarray]:
    sh = {
        "kick-808": kick808(0.9, 50, 0.3), "kick-punch": demo.kick(), "kick-tight": kick808(0.3, 60, 0.1),
        "snare-crack": snare_v(210, 2800, 22), "snare-fat": snare_v(170, 1800, 12), "clap": demo.clap(), "rim": rim(),
        "hat-closed": demo.hat(False), "hat-open": demo.hat(True), "shaker": shaker(), "tom-low": tom(85), "tom-high": tom(150),
        "cowbell": cowbell(), "bass-c2": bass(mtof(36), 0.9), "bass-g1": bass(mtof(31), 0.9, sub=0.9),
        "stab-min9": stab([mtof(m) for m in (57, 60, 64, 67, 71)], 0.4), "ep-c4": epiano(mtof(60), 1.2), "pluck-a3": pluck(mtof(57), 0.9),
    }
    return {k: dsp.ensure_2d(dsp.normalize(dsp.ensure_2d(v), -2.0)) for k, v in sh.items()}


# ----------------------------------------------------------------------------- catalogue and writer
CATALOG: List[Tuple[str, str, object, dict]] = [
    ("boombap-90", "loop", song_boombap, dict(bpm=90, key="D minor", bars=4, about="Swung boom-bap drums with a sub bass line. Original, CC0.")),
    ("funk-break-102", "loop", song_funk_break, dict(bpm=102, key="", bars=2, about="Busy funk drum break with open hats, tom and clap. Original, CC0.")),
    ("lofi-keys-78", "loop", song_lofi_keys, dict(bpm=78, key="D minor", bars=4, about="Rhodes-style chords on tape and vinyl over a lazy beat. Original, CC0.")),
    ("dub-bass-70", "loop", song_dub_bass, dict(bpm=70, key="G minor", bars=4, about="Heavy sub bass, rim shots and echo. Original, CC0.")),
    ("house-stabs-124", "loop", song_house_stabs, dict(bpm=124, key="A minor", bars=4, about="Four on the floor with minor stabs. Original, CC0.")),
    ("ambient-strings-60", "loop", song_ambient_strings, dict(bpm=60, key="C major", bars=4, about="Slow string pad chords for layering and stretching. Original, CC0.")),
    ("pluck-arp-110", "loop", song_pluck_arp, dict(bpm=110, key="A minor", bars=4, about="Plucked arpeggio over a long bass note. Original, CC0.")),
    ("trap-140", "loop", song_trap, dict(bpm=140, key="", bars=4, about="808 trap drums with hi-hat rolls. Original, CC0.")),
    ("satie-gymnopedie-1", "song", song_satie, dict(bpm=73, key="D major", about="After Satie, Gymnopedie No. 1 (1888, public domain). Synth piano arrangement, CC0.")),
    ("bach-prelude-c", "song", song_bach_prelude, dict(bpm=66, key="C major", about="Bach, Prelude in C major BWV 846 (1722, public domain), first 8 bars. Synth piano, CC0.")),
    ("fur-elise-theme", "song", song_fur_elise, dict(bpm=120, key="A minor", about="Beethoven, Fur Elise (1810, public domain), the theme. Synth piano, CC0.")),
    ("greensleeves", "song", song_greensleeves, dict(bpm=96, key="A minor", about="Greensleeves (traditional, public domain), plucked melody over strings. CC0.")),
    ("amazing-grace-choir", "song", song_amazing_grace, dict(bpm=80, key="G major", about="Amazing Grace (traditional hymn, public domain), formant choir over strings. CC0.")),
    ("voice-choir-aah", "voice", voice_choir, dict(bpm=0, key="C minor", about="Synthetic choir chord (formant synthesis). CC0.")),
    ("texture-vinyl", "texture", texture_vinyl, dict(bpm=0, key="", about="Vinyl crackle and hiss bed. CC0.")),
    ("texture-rain", "texture", texture_rain, dict(bpm=0, key="", about="Rain and drips (filtered noise). CC0.")),
]


def build(out: str, only: Optional[List[str]] = None, verbose: bool = True) -> List[dict]:
    """Render the sample set into `out` (FLAC, 48 kHz) and write manifest.json."""
    os.makedirs(os.path.join(out, "oneshots"), exist_ok=True)
    manifest = []

    def save(rel: str, y: np.ndarray, kind: str, meta: dict) -> None:
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        assetmod.save_audio(path, y, SR, "PCM_16")
        e = dict(name=os.path.splitext(os.path.basename(rel))[0], file=rel, kind=kind, seconds=round(len(y) / SR, 2),
                 license="CC0-1.0", **meta)
        manifest.append(e)
        if verbose:
            print("  %-34s %6.1fs %7.0f KB" % (rel, len(y) / SR, os.path.getsize(path) / 1024))

    for name, kind, fn, meta in CATALOG:
        if only and name not in only:
            continue
        save("%ss/%s.flac" % (kind, name), dsp.ensure_2d(fn()), kind, meta)
    ph = voice_phrases()
    if ph is not None and (not only or "voice-phrases" in only):
        save("voices/voice-phrases.flac", ph, "voice", dict(bpm=0, key="", about="Ten short spoken phrases with gaps, made for chopping. Synthetic voice (eSpeak NG output), CC0."))
    if not only or "oneshots" in only:
        for k, v in oneshots().items():
            save("oneshots/%s.flac" % k, v, "oneshot", dict(bpm=0, key="", about="Synthesized one-shot. CC0."))
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def add_embeddings(out: str) -> int:
    """Compute the similarity embedding of every file in the manifest and store it there (so the Library needs no analysis)."""
    from . import analysis

    path = os.path.join(out, "manifest.json")
    with open(path, "r", encoding="utf-8") as fh:
        m = json.load(fh)
    for e in m:
        a = assetmod.load_audio(os.path.join(out, e["file"]))
        e["embedding"] = [round(float(v), 4) for v in analysis.embedding(a.data[: 30 * SR], a.sr)]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(m, fh, indent=0)
    return len(m)


def main(argv=None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="Render the SAMPire onboard sample set")
    p.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "samples"))
    p.add_argument("only", nargs="*")
    a = p.parse_args(argv)
    m = build(a.out, a.only or None)
    add_embeddings(a.out)
    print("%d files written to %s" % (len(m), a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
