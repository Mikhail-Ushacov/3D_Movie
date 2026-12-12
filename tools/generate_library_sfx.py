#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate supplementary loops that are hard to source as recordings:
sled runners, ski carving, chairlift / gondola hum, cable clunks, onsen
bubbling, steam, wind gusts, fireplace crackle, taiko roll and gong swell.

All files are stereo 44.1 kHz 16-bit WAV, CC0, and get a __generated suffix so
they are never confused with the recorded Mixkit material.
"""
import math
import os
import random
import struct
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parents[1]
SOUNDS = ROOT / "sounds"


# --------------------------------------------------------------------------- #
#  DSP helpers
# --------------------------------------------------------------------------- #
def _noise(n, rng):
    return rng.standard_normal(n).astype(np.float32)


def _fft_filter(x, lo=None, hi=None):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1.0 / (1.0 + (lo / np.maximum(f, 1e-3)) ** 4)
    if hi:
        g *= 1.0 / (1.0 + (f / hi) ** 4)
    return np.fft.irfft(X * g, len(x)).astype(np.float32)


def _env(n, attack=0.01, decay=0.3):
    t = np.arange(n) / SR
    a = np.minimum(1.0, t / max(attack, 1e-4))
    d = np.exp(-t / max(decay, 1e-4))
    return (a * d).astype(np.float32)


def _loopify(x, fade=0.4):
    """Crossfade the tail into the head so the result loops without a click."""
    f = int(fade * SR)
    if f <= 1 or len(x) <= f + 10:
        return x.astype(np.float32)
    n = len(x) - f
    y = x[:n].copy()
    a = np.sin(np.linspace(0.0, math.pi / 2, f)) ** 2
    y[:f] = x[:n][:f] * a + x[n:n + f] * (1.0 - a)
    return y.astype(np.float32)


def _normalize(x, peak=0.78):
    m = float(np.max(np.abs(x))) + 1e-9
    return (x / m * peak).astype(np.float32)


def _stereo(fn, dur, seed, peak=0.78, loop=False):
    extra = int(0.4 * SR) if loop else 0
    n = int(dur * SR) + extra
    out = np.zeros((n, 2), np.float32)
    for ch in range(2):
        rng = np.random.default_rng(seed + ch * 101)
        out[:, ch] = fn(n, rng, ch)
    if loop:
        final = np.zeros((n - extra, 2), np.float32)
        for ch in range(2):
            final[:, ch] = _loopify(out[:, ch], 0.4)
        out = final
    for ch in range(2):
        out[:, ch] = _normalize(out[:, ch], peak)
    return out


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path.stat().st_size


# --------------------------------------------------------------------------- #
#  Individual sounds
# --------------------------------------------------------------------------- #
def sled_runner(n, rng, ch, fast=False, ice=False):
    t = np.arange(n) / SR
    body = _fft_filter(_noise(n, rng), 70 if not fast else 100, 1400 if not fast else 2600)
    hiss = _fft_filter(_noise(n, rng), 1200 if not ice else 2800,
                       6500 if not fast else 9500)
    lfo = 0.65 + 0.2 * np.sin(2 * math.pi * (0.6 if not fast else 1.1) * t + ch)
    x = body * 0.75 * lfo + hiss * (0.28 if not fast else 0.4)
    if ice:
        x += 0.22 * _fft_filter(_noise(n, rng), 3500, 12000)
        x += 0.10 * np.sin(2 * math.pi * 900 * t) * (0.5 + 0.5 * np.sin(2 * math.pi * 2.1 * t))
    # runners crossing snow ripples
    step = 0.62 if not fast else 0.34
    for k in range(int(n / SR / step)):
        i = int((k * step + rng.uniform(0, 0.08)) * SR)
        m = int(0.09 * SR)
        if i + m >= n:
            break
        b = _fft_filter(_noise(m, rng), 350, 2600) * _env(m, 0.003, 0.025)
        x[i:i + m] += b * (0.30 if not fast else 0.42)
    return x


def ski_carve(n, rng, ch, hard=False):
    t = np.arange(n) / SR
    fc_lo = 1200 if hard else 900
    fc_hi = 9000 if hard else 6000
    body = _fft_filter(_noise(n, rng), fc_lo, fc_hi)
    mod = (0.45 + 0.3 * np.sin(2 * math.pi * (0.85 if hard else 0.55) * t + ch * 0.7)
           + 0.15 * np.sin(2 * math.pi * (2.7 if hard else 1.9) * t))
    x = body * mod * 0.8
    x += _fft_filter(_noise(n, rng), 90, 320) * 0.55
    if hard:
        edge = np.sin(2 * math.pi * (1150 + 60 * np.sin(2 * math.pi * 3.1 * t)) * t)
        x += edge * 0.07 * (0.5 + 0.5 * np.sin(2 * math.pi * 2.3 * t))
    return x


def ski_edge(n, rng, ch):
    t = np.arange(n) / SR
    scrape = _fft_filter(_noise(n, rng), 2200, 10000) * (0.4 + 0.6 * np.minimum(1, t / 0.04))
    scrape *= np.exp(-t / 0.35)
    ring = sum(np.sin(2 * math.pi * f * t) * np.exp(-t / d) for f, d in
               ((1180, 0.18), (1730, 0.14), (2610, 0.09)))
    return scrape * 0.8 + ring * 0.18


def snow_spray(n, rng, ch, long=False):
    t = np.arange(n) / SR
    x = _fft_filter(_noise(n, rng), 500, 9000) * _env(n, 0.004, 0.55 if long else 0.28)
    x += _fft_filter(_noise(n, rng), 40, 260) * _env(n, 0.01, 0.4) * 0.5
    if long:
        x += _fft_filter(_noise(n, rng), 700, 11000) * _env(n, 0.15, 0.8) * 0.35
    return x


def snow_steps(n, rng, ch):
    x = np.zeros(n, np.float32)
    step = 0.56
    for k in range(int(n / SR / step) + 1):
        i = int((k * step + rng.uniform(0, 0.03)) * SR)
        m = int(0.20 * SR)
        if i >= n:
            break
        m = min(m, n - i)
        crunch = _fft_filter(_noise(m, rng), 700, 5000) * _env(m, 0.002, 0.045)
        thump = np.sin(2 * math.pi * rng.uniform(75, 105) * np.arange(m) / SR) * _env(m, 0.002, 0.04)
        x[i:i + m] += (crunch * 0.7 + thump * 0.5) * rng.uniform(0.75, 1.0)
    return x


def lift_hum(n, rng, ch, deep=False):
    t = np.arange(n) / SR
    base = 38 if deep else 52
    x = np.zeros(n, np.float32)
    for mult, amp in ((1, 0.5), (2, 0.22), (3, 0.12), (4.5, 0.06)):
        x += amp * np.sin(2 * math.pi * base * mult * t + ch * 0.8)
    x += _fft_filter(_noise(n, rng), 80, 500) * 0.45
    x *= 0.8 + 0.2 * np.sin(2 * math.pi * (0.21 if deep else 0.37) * t)
    # sheave / cable clunks
    step = 3.1 if deep else 2.35
    for k in range(int(n / SR / step)):
        i = int((k * step + 0.7) * SR)
        m = int(0.35 * SR)
        if i + m >= n:
            break
        th = np.sin(2 * math.pi * 62 * np.arange(m) / SR) * _env(m, 0.002, 0.09)
        ring = sum(np.sin(2 * math.pi * f * np.arange(m) / SR) * _env(m, 0.002, d)
                   for f, d in ((740, 0.16), (1180, 0.11)))
        x[i:i + m] += th * 0.55 + ring * 0.10
    return x


def cable_clunk(n, rng, ch):
    t = np.arange(n) / SR
    th = np.sin(2 * math.pi * 58 * t) * np.exp(-t / 0.10)
    ring = sum(a * np.sin(2 * math.pi * f * t) * np.exp(-t / d)
               for f, a, d in ((610, 0.35, 0.22), (980, 0.25, 0.16), (1530, 0.12, 0.10)))
    click = _fft_filter(_noise(n, rng), 1200, 7000) * _env(n, 0.001, 0.012)
    return th * 0.8 + ring + click * 0.4


def cable_vibration(n, rng, ch):
    t = np.arange(n) / SR
    x = _fft_filter(_noise(n, rng), 180, 1400)
    x *= 0.55 + 0.45 * np.sin(2 * math.pi * 4.8 * t)
    x += 0.10 * np.sin(2 * math.pi * 310 * t + 2 * np.sin(2 * math.pi * 1.3 * t))
    return x


def onsen_bubbles(n, rng, ch):
    t = np.arange(n) / SR
    x = _fft_filter(_noise(n, rng), 90, 700) * 0.6
    x *= 0.7 + 0.3 * np.sin(2 * math.pi * 0.23 * t)
    i = int(0.1 * SR)
    while i < n - int(0.2 * SR):
        m = int(rng.uniform(0.05, 0.16) * SR)
        f0 = rng.uniform(240, 850)
        f1 = f0 * rng.uniform(1.4, 2.3)
        tt = np.arange(m) / SR
        f = np.linspace(f0, f1, m)
        ph = 2 * math.pi * np.cumsum(f) / SR
        b = np.sin(ph) * _env(m, 0.002, rng.uniform(0.015, 0.05)) * rng.uniform(0.12, 0.3)
        x[i:i + m] += b
        i += int(rng.uniform(0.10, 0.55) * SR)
    return x


def steam_vent(n, rng, ch):
    t = np.arange(n) / SR
    x = _fft_filter(_noise(n, rng), 1800, 9000)
    x *= 0.35 + 0.4 * np.sin(2 * math.pi * 0.19 * t + ch) ** 2
    x += _fft_filter(_noise(n, rng), 200, 900) * 0.25
    return x


def wind_gust(n, rng, ch, strong=False):
    t = np.arange(n) / SR
    x = _fft_filter(_noise(n, rng), 45, 900 if strong else 600)
    lfo = (0.45 + 0.35 * np.sin(2 * math.pi * 0.11 * t + ch)
           + 0.20 * np.sin(2 * math.pi * 0.37 * t + 1.7))
    x *= lfo
    if strong:
        x += _fft_filter(_noise(n, rng), 250, 2200) * 0.35
        x += 0.06 * np.sin(2 * math.pi * (260 + 40 * np.sin(2 * math.pi * 0.2 * t)) * t)
    return x


def fireplace(n, rng, ch):
    t = np.arange(n) / SR
    x = _fft_filter(_noise(n, rng), 35, 320) * 0.7
    x *= 0.75 + 0.25 * np.sin(2 * math.pi * 0.4 * t)
    for _ in range(int(n / SR * 9)):
        i = int(rng.uniform(0, n - 0.05 * SR))
        m = int(rng.uniform(0.003, 0.018) * SR)
        c = _fft_filter(_noise(m, rng), 1200, 8000) * _env(m, 0.0005, 0.004)
        x[i:i + m] += c * rng.uniform(0.15, 0.75)
    return x


def taiko_roll(n, rng, ch):
    x = np.zeros(n, np.float32)
    times = []
    t = 0.15
    while t < n / SR - 0.4:
        times.append(t)
        t += rng.uniform(0.11, 0.22)
    for tt in times:
        i = int(tt * SR)
        m = int(0.9 * SR)
        m = min(m, n - i)
        if m <= 0:
            break
        lt = np.arange(m) / SR
        f = 72 * np.exp(-lt / 0.08) + 46
        ph = 2 * math.pi * np.cumsum(f) / SR
        drum = np.sin(ph) * np.exp(-lt / 0.28)
        skin = _fft_filter(_noise(m, rng), 80, 900) * _env(m, 0.001, 0.09)
        stick = _fft_filter(_noise(m, rng), 1500, 7000) * _env(m, 0.0005, 0.012)
        g = rng.uniform(0.55, 1.0)
        x[i:i + m] += (drum * 0.9 + skin * 0.5 + stick * 0.22) * g
    return x


def gong_swell(n, rng, ch):
    t = np.arange(n) / SR
    x = np.zeros(n, np.float32)
    partials = ((98, 0.6, 3.2), (137, 0.4, 2.7), (189, 0.3, 2.2),
                (263, 0.22, 1.8), (351, 0.16, 1.4), (497, 0.1, 1.0))
    for f, a, d in partials:
        x += a * np.sin(2 * math.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t / d)
    swell = np.minimum(1.0, t / 0.9) ** 1.5
    shimmer = _fft_filter(_noise(n, rng), 2000, 9000) * np.exp(-t / 1.2) * 0.06
    return x * swell + shimmer


def taiko_hit(n, rng, ch, pitch=1.0, soft=False):
    t = np.arange(n) / SR
    f0 = rng.uniform(52, 58) * pitch
    bend = f0 * (1.0 + 0.55 * np.exp(-t / 0.06))
    ph = 2 * math.pi * np.cumsum(bend) / SR
    body = np.sin(ph) * np.exp(-t / (0.55 if not soft else 0.4))
    over = 0.28 * np.sin(2 * math.pi * f0 * 2.7 * t) * np.exp(-t / 0.18)
    skin = _fft_filter(_noise(n, rng), 70, 700) * _env(n, 0.001, 0.10)
    stick = _fft_filter(_noise(n, rng), 1400, 7500) * _env(n, 0.0004, 0.010)
    return body * (0.9 if not soft else 0.6) + over + skin * 0.45 + stick * (0.18 if not soft else 0.10)


def taiko_double(n, rng, ch):
    x = np.zeros(n, np.float32)
    for i, (tt, pitch, amp) in enumerate(((0.02, 0.92, 1.0), (0.34, 1.08, 0.75))):
        m = min(n - int(tt * SR), int(1.0 * SR))
        hit = taiko_hit(m, rng, ch, pitch=pitch)
        start = int(tt * SR)
        x[start:start + m] += hit * amp
    return x


def gong_hit(n, rng, ch, deep=False):
    t = np.arange(n) / SR
    scale = 0.78 if deep else 1.0
    partials = ((86, 0.55, 4.0), (121, 0.38, 3.4), (167, 0.30, 2.8),
                (238, 0.24, 2.3), (337, 0.17, 1.8), (471, 0.12, 1.3),
                (659, 0.08, 0.9), (921, 0.05, 0.6))
    x = np.zeros(n, np.float32)
    for f, a, d in partials:
        x += a * np.sin(2 * math.pi * f * scale * t + rng.uniform(0, 6.28)) * np.exp(-t / d)
    strike = _fft_filter(_noise(n, rng), 300, 6500) * _env(n, 0.001, 0.04)
    x += strike * (0.45 if not deep else 0.6)
    x *= np.minimum(1.0, t / 0.008)
    return x


def woodblock(n, rng, ch, high=False):
    t = np.arange(n) / SR
    base = (1180 if high else 820) * rng.uniform(0.97, 1.03)
    x = np.zeros(n, np.float32)
    for mult, a, d in ((1.0, 0.7, 0.055), (1.73, 0.35, 0.035), (2.91, 0.2, 0.022),
                       (4.2, 0.1, 0.014)):
        x += a * np.sin(2 * math.pi * base * mult * t) * np.exp(-t / d)
    click = _fft_filter(_noise(n, rng), 1800, 9000) * _env(n, 0.0003, 0.006)
    return x + click * 0.35


def bamboo_hit(n, rng, ch, hollow=False):
    t = np.arange(n) / SR
    base = (300 if hollow else 430) * rng.uniform(0.95, 1.06)
    x = np.zeros(n, np.float32)
    for mult, a, d in ((1.0, 0.6, 0.12), (2.41, 0.4, 0.08), (4.13, 0.25, 0.05),
                       (6.7, 0.12, 0.03)):
        x += a * np.sin(2 * math.pi * base * mult * t + rng.uniform(0, 6)) * np.exp(-t / d)
    knock = _fft_filter(_noise(n, rng), 500, 4500) * _env(n, 0.0005, 0.012)
    return x + knock * 0.5


def chime_bar(n, rng, ch, high=False):
    t = np.arange(n) / SR
    base = (1046.5 if high else 783.99) * rng.uniform(0.995, 1.005)
    x = np.zeros(n, np.float32)
    for mult, a, d in ((1.0, 0.65, 1.6), (2.76, 0.30, 1.0), (5.40, 0.14, 0.55),
                       (8.93, 0.06, 0.3)):
        x += a * np.sin(2 * math.pi * base * mult * t) * np.exp(-t / d)
    strike = _fft_filter(_noise(n, rng), 2500, 12000) * _env(n, 0.0004, 0.008)
    return x * np.minimum(1.0, t / 0.002) + strike * 0.25


def ice_crack(n, rng, ch):
    t = np.arange(n) / SR
    crack = _fft_filter(_noise(n, rng), 1800, 14000) * _env(n, 0.0004, 0.015)
    low = np.sin(2 * math.pi * 95 * t) * np.exp(-t / 0.06)
    x = crack * 0.9 + low * 0.5
    # small shards travelling over the ice
    for _ in range(7):
        start = int(rng.uniform(0.03, 0.55) * SR)
        m = min(int(rng.uniform(0.01, 0.05) * SR), n - start)
        if m <= 0:
            break
        shard = _fft_filter(_noise(m, rng), 2500, 12000) * _env(m, 0.0005, 0.012)
        x[start:start + m] += shard * rng.uniform(0.1, 0.35)
    return x


def snow_impact(n, rng, ch, hard=False):
    t = np.arange(n) / SR
    thump = np.sin(2 * math.pi * (55 if hard else 42) * t) * np.exp(-t / 0.09)
    burst = _fft_filter(_noise(n, rng), 180, 5000 if hard else 3000) * _env(n, 0.001, 0.14 if hard else 0.22)
    powder = _fft_filter(_noise(n, rng), 600, 9000) * _env(n, 0.02, 0.35) * 0.25
    return thump * (0.8 if hard else 0.6) + burst * 0.8 + powder


# --------------------------------------------------------------------------- #
#  Sounds for the gaps in sounds/MISSING.md
# --------------------------------------------------------------------------- #
def _ping_at(x, off, freq, amp, decay):
    i = max(0, int(off * SR))
    m = min(len(x) - i, int(0.9 * SR))
    if m <= 0:
        return
    t = np.arange(m) / SR
    x[i:i + m] += amp * np.sin(2 * math.pi * freq * t) * np.exp(-t / decay)


def _burst_at(x, rng, off, lo, hi, amp, decay, peak_dur=0.5):
    i = max(0, int(off * SR))
    m = min(len(x) - i, int((peak_dur + decay * 4) * SR))
    if m <= 0:
        return
    seg = _fft_filter(_noise(m, rng), lo, hi) * _env(m, 0.0015, decay)
    x[i:i + m] += seg * amp


def _thump_at(x, off, freq, amp, decay):
    i = max(0, int(off * SR))
    m = min(len(x) - i, int(0.6 * SR))
    if m <= 0:
        return
    t = np.arange(m) / SR
    x[i:i + m] += amp * np.sin(2 * math.pi * freq * t) * np.exp(-t / decay)


def _snap(x, rng, off, amp=1.0):
    _burst_at(x, rng, off, 1800, 6500, 0.8 * amp, 0.025)
    _ping_at(x, off, rng.uniform(2300, 2800), 0.35 * amp, 0.07)
    _burst_at(x, rng, off, 800, 2400, 0.4 * amp, 0.02)


def _ratchet(x, rng, off, count=4, amp=1.0):
    for k in range(count):
        _burst_at(x, rng, off + k * 0.045, 2800, 7500, (0.5 - 0.08 * k) * amp, 0.008)


def ski_bindings(n, rng, ch, fasten=True):
    x = np.zeros(n, np.float32)
    if fasten:
        _thump_at(x, 0.05, 85, 0.5, 0.09)                    # boot steps in
        _burst_at(x, rng, 0.10, 120, 500, 0.6, 0.06)         # boot in snow
        _snap(x, rng, 0.30)                                  # toe piece locks
        _ratchet(x, rng, 0.55, 4)                            # heel lever ratchet
        _snap(x, rng, 0.85, 0.9)
        _burst_at(x, rng, 1.05, 700, 2200, 0.7, 0.03)        # second buckle
        _ratchet(x, rng, 1.20, 3, 0.8)
        _snap(x, rng, 1.45, 0.85)
        _burst_at(x, rng, 1.70, 150, 700, 0.5, 0.10)         # strap settles
    else:
        _snap(x, rng, 0.15)                                  # buckle releases
        _ping_at(x, 0.20, 1500, 0.3, 0.18)                   # spring boing (metal)
        _ping_at(x, 0.22, 900, 0.2, 0.22)
        _ratchet(x, rng, 0.45, 3, 0.7)                       # strap loosens
        _burst_at(x, rng, 0.75, 700, 2200, 0.7, 0.03)
        _snap(x, rng, 1.00, 0.9)                             # other buckle
        _ping_at(x, 1.05, 1350, 0.28, 0.18)
        _burst_at(x, rng, 1.30, 150, 700, 0.5, 0.10)
    return x


def gear_toss_snow(n, rng, ch):
    x = np.zeros(n, np.float32)
    # poles / bindings clatter through the air and on landing
    for off, f, a in ((0.08, 1850, 0.5), (0.11, 2630, 0.35), (0.16, 1420, 0.4),
                      (0.34, 2150, 0.35), (0.40, 980, 0.3)):
        _ping_at(x, off, f * rng.uniform(0.97, 1.03), a, 0.16)
    _burst_at(x, rng, 0.08, 2500, 8000, 0.5, 0.015)
    _burst_at(x, rng, 0.36, 2000, 7000, 0.45, 0.015)
    # board/skis thump into snow
    _thump_at(x, 0.62, 62, 0.9, 0.13)
    _burst_at(x, rng, 0.62, 180, 2600, 0.8, 0.16)
    _burst_at(x, rng, 0.85, 500, 4000, 0.3, 0.05)
    _thump_at(x, 0.92, 78, 0.4, 0.09)
    return x


def sled_snowbank_stop(n, rng, ch):
    t = np.arange(n) / SR
    x = np.zeros(n, np.float32)
    # wooden runners groan as speed dies (0 - 0.5 s)
    f = np.linspace(115, 72, int(0.55 * SR))
    ph = 2 * math.pi * np.cumsum(f) / SR
    groan = np.sin(ph) * (0.6 + 0.4 * np.sin(2 * math.pi * 9 * t[:len(f)]))
    x[:len(f)] += groan * np.exp(-t[:len(f)] / 0.45) * 0.5
    x[:len(f)] += _fft_filter(_noise(len(f), rng), 250, 900) * _env(len(f), 0.01, 0.3) * 0.4
    # the hit: big snow burst + wood crack
    _thump_at(x, 0.50, 54, 1.0, 0.20)
    _burst_at(x, rng, 0.50, 140, 3300, 1.1, 0.30, peak_dur=0.4)
    _burst_at(x, rng, 0.50, 900, 3200, 0.5, 0.05)
    _ping_at(x, 0.52, 320, 0.25, 0.12)
    # settling: powder trickles down the bank
    for k in range(6):
        _burst_at(x, rng, 0.95 + k * rng.uniform(0.12, 0.22), 1400, 5200,
                  rng.uniform(0.08, 0.2), 0.03)
    _thump_at(x, 1.15, 70, 0.3, 0.12)
    return x


def gondola_door(n, rng, ch, opening=True):
    t = np.arange(n) / SR
    x = np.zeros(n, np.float32)
    slide = np.zeros(n, np.float32)
    if opening:
        _burst_at(x, rng, 0.06, 2600, 9000, 0.35, 0.30)      # pneumatic release
        _burst_at(x, rng, 0.06, 1200, 4000, 0.2, 0.02)
        a, b = 0.18, 1.35
        _thump_at(x, 1.38, 82, 0.45, 0.14)                   # panel stops
    else:
        a, b = 0.05, 1.20
        _burst_at(x, rng, 1.22, 2600, 9000, 0.4, 0.22)       # seal puff
        _thump_at(x, 1.30, 72, 0.8, 0.20)                    # seal thud
        _burst_at(x, rng, 1.55, 2000, 6000, 0.3, 0.015)      # latch
    i0, i1 = int(a * SR), int(b * SR)
    m = i1 - i0
    env = np.ones(m, np.float32)
    r = int(0.18 * SR)
    env[:r] = np.linspace(0, 1, r)
    env[-r:] = np.linspace(1, 0.2, r)
    slide[i0:i1] = _fft_filter(_noise(m, rng), 110, 650) * env
    slide[i0:i1] *= (0.75 + 0.25 * np.sin(2 * math.pi * 6.5 * t[i0:i1]))   # rollers
    x += slide * 0.85
    return x


def wood_veranda_steps(n, rng, ch):
    x = np.zeros(n, np.float32)
    step = 0.56
    k = 0
    while k * step < n / SR - 0.7:
        off = k * step + rng.uniform(-0.015, 0.015)
        _thump_at(x, off, rng.uniform(140, 195), 0.75, 0.09)          # plank knock
        _burst_at(x, rng, off, 90, 550, 0.8, 0.05)
        # creaking board as weight shifts
        i = int((off + 0.03) * SR)
        m = int(0.20 * SR)
        if i + m < n:
            tt = np.arange(m) / SR
            f = np.linspace(rng.uniform(260, 340), rng.uniform(180, 230), m)
            f *= 1.0 + 0.03 * np.sin(2 * math.pi * 11 * tt)
            ph = 2 * math.pi * np.cumsum(f) / SR
            x[i:i + m] += np.sin(ph) * _env(m, 0.01, 0.09) * rng.uniform(0.16, 0.3)
            x[i:i + m] += _fft_filter(_noise(m, rng), 600, 1900) * _env(m, 0.01, 0.08) * 0.18
        k += 1
    return x


def mug_on_wood(n, rng, ch):
    x = np.zeros(n, np.float32)
    _thump_at(x, 0.15, 132, 0.85, 0.12)                                # wooden table knock
    _burst_at(x, rng, 0.15, 100, 650, 0.7, 0.04)
    for f, a, d in ((2350, 0.5, 0.45), (3180, 0.32, 0.32), (4270, 0.18, 0.2)):
        _ping_at(x, 0.16, f * rng.uniform(0.99, 1.01), a, d)          # ceramic ring
    _burst_at(x, rng, 0.16, 2500, 7500, 0.35, 0.012)
    # liquid sloshes inside
    i = int(0.38 * SR)
    m = int(0.35 * SR)
    tt = np.arange(m) / SR
    x[i:i + m] += _fft_filter(_noise(m, rng), 650, 1800) * _env(m, 0.01, 0.16) * (0.6 + 0.4 * np.sin(2 * math.pi * 6 * tt)) * 0.22
    # second, lighter touch: handle / coaster
    _thump_at(x, 0.95, 165, 0.4, 0.09)
    _ping_at(x, 0.96, 2620, 0.28, 0.3)
    _burst_at(x, rng, 0.96, 200, 800, 0.3, 0.03)
    return x


def capybara_snort(n, rng, ch):
    x = np.zeros(n, np.float32)
    for off in (0.15, 0.58, 1.0):
        _burst_at(x, rng, off, 240, 1050, 0.85, 0.085)                # breath puff
        i = int(off * SR)
        m = int(0.16 * SR)
        tt = np.arange(m) / SR
        rumble = np.sin(2 * math.pi * rng.uniform(150, 185) * tt) * (0.5 + 0.5 * np.sin(2 * math.pi * 24 * tt))
        x[i:i + m] += rumble * _env(m, 0.01, 0.07) * 0.35             # contented rumble
    for off in (0.38, 0.82):                                          # soft happy chirr
        i = int(off * SR)
        m = int(0.13 * SR)
        tt = np.arange(m) / SR
        f = np.linspace(820, 1240, m)
        ph = 2 * math.pi * np.cumsum(f) / SR
        x[i:i + m] += np.sin(ph) * _env(m, 0.01, 0.05) * 0.13
    return x


def pigeon_coo(n, rng, ch):
    x = np.zeros(n, np.float32)
    for off in (0.20, 0.98, 1.76):
        i = int(off * SR)
        m = int(0.62 * SR)
        tt = np.arange(m) / SR
        f = np.where(tt < 0.3, np.linspace(410, 275, m), np.linspace(275, 325, m))
        # smooth the two segments
        f = np.convolve(f, np.ones(120) / 120, mode="same")
        ph = 2 * math.pi * np.cumsum(f) / SR
        vib = 0.85 + 0.15 * np.sin(2 * math.pi * 12 * tt)
        coo = (np.sin(ph) + 0.4 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph)) * vib
        x[i:min(i + m, n)] += coo[:max(0, min(m, n - i))] * _env(min(m, n - i), 0.07, 0.30) * 0.55
        _burst_at(x, rng, off, 450, 1200, 0.07, 0.25)
    return x


def pigeon_flap(n, rng, ch):
    x = np.zeros(n, np.float32)
    off = 0.05
    amp = 1.0
    for gap in (0.24, 0.20, 0.16, 0.13, 0.11, 0.10):
        _burst_at(x, rng, off, 650, 3300, amp, 0.055)
        _burst_at(x, rng, off, 180, 700, amp * 0.4, 0.05)
        off += gap
        amp *= 0.82
    return x


def firecracker_pops(n, rng, ch):
    x = np.zeros(n, np.float32)
    times = []
    t = 0.08
    while t < 0.85:
        times.append(t)
        t += rng.uniform(0.05, 0.13)
    t = 0.95
    while t < 2.3:
        times.append(t)
        t += rng.uniform(0.18, 0.42)
    times += [2.55, 2.95]
    for off in times:
        a = rng.uniform(0.45, 1.0)
        _burst_at(x, rng, off, 1700, 10000, a, 0.016)                 # crack
        i = int(off * SR)
        m = int(0.05 * SR)
        tt = np.arange(m) / SR
        f = np.linspace(290, 75, m)
        ph = 2 * math.pi * np.cumsum(f) / SR
        x[i:i + m] += np.sin(ph) * _env(m, 0.001, 0.02) * a * 0.55     # body pop
        _burst_at(x, rng, off + 0.07, 2000, 6500, a * 0.2, 0.008)      # echo tick
    return x


def crowd_aah(n, rng, ch):
    t = np.arange(n) / SR
    f0 = np.linspace(195, 245, n) * (1.0 + 0.006 * np.sin(2 * math.pi * 5.3 * t))
    env = _env(n, 0.5, 9.9) * np.exp(-np.maximum(0, t - 1.7) / 0.55)
    x = np.zeros(n, np.float32)
    for mult, g in ((0.94, 0.30), (1.0, 0.50), (1.06, 0.30)):          # crowd layers
        ph = 2 * math.pi * np.cumsum(f0 * mult) / SR + rng.uniform(0, 6)
        voice = np.zeros(n, np.float32)
        for k in range(1, 13):
            fk = 210 * mult * k
            w = 0.0
            for formant in (730, 1090, 2440):
                w += math.exp(-((fk - formant) / (formant * 0.38)) ** 2)
            amp = w * (1.0 / (k ** 0.7)) * 0.32 + (0.05 if k == 1 else 0.0)
            voice += amp * np.sin(k * ph + rng.uniform(0, 0.4))
        x += voice * g
    x = x * env
    x += _fft_filter(_noise(n, rng), 800, 2600) * env * 0.05           # breath
    return x


def wet_barefoot_steps(n, rng, ch):
    x = np.zeros(n, np.float32)
    step = 0.52
    k = 0
    while k * step < n / SR - 0.5:
        off = k * step + rng.uniform(-0.01, 0.01)
        gain = rng.uniform(0.8, 1.0) * (1.0 if k % 2 == 0 else 0.85)
        _burst_at(x, rng, off, 320, 3600, 0.9 * gain, 0.032)           # wet slap
        _burst_at(x, rng, off, 550, 1600, 0.35 * gain, 0.085)          # squelch
        _thump_at(x, off, 175, 0.35 * gain, 0.05)
        for d_off in (0.05, 0.13):                                     # droplets
            i = int((off + d_off) * SR)
            m = int(0.06 * SR)
            if i + m < n:
                tt = np.arange(m) / SR
                f = np.linspace(rng.uniform(1200, 1600), 620, m)
                ph = 2 * math.pi * np.cumsum(f) / SR
                x[i:i + m] += np.sin(ph) * _env(m, 0.002, 0.025) * 0.16 * gain
        k += 1
    return x


def shoji_slide(n, rng, ch):
    t = np.arange(n) / SR
    x = np.zeros(n, np.float32)
    m = int(1.25 * SR)
    slide = _fft_filter(_noise(m, rng), 420, 1750)
    env = np.ones(m, np.float32)
    env[:int(0.25 * SR)] = np.linspace(0, 1, int(0.25 * SR))
    env[int(0.95 * SR):] = np.linspace(1, 0.25, m - int(0.95 * SR))
    x[:m] += slide * env * (0.8 + 0.2 * np.sin(2 * math.pi * 0.8 * t[:m])) * 0.65
    for off in (0.35, 0.72, 1.05):                                     # paper/wood friction
        i = int(off * SR)
        mm = int(0.16 * SR)
        tt = np.arange(mm) / SR
        f = np.linspace(rng.uniform(700, 850), rng.uniform(950, 1200), mm)
        ph = 2 * math.pi * np.cumsum(f) / SR
        x[i:i + mm] += np.sin(ph) * _env(mm, 0.01, 0.06) * 0.07
    _burst_at(x, rng, 0.03, 800, 2600, 0.3, 0.015)                     # start tick
    _thump_at(x, 1.32, 210, 0.45, 0.08)                                # frame knock
    _burst_at(x, rng, 1.32, 500, 1800, 0.35, 0.03)
    return x


def onsen_splash(n, rng, ch):
    x = np.zeros(n, np.float32)
    _burst_at(x, rng, 0.10, 180, 2600, 1.05, 0.34, peak_dur=0.25)      # body enters
    _thump_at(x, 0.10, 88, 0.55, 0.22)
    _burst_at(x, rng, 0.72, 300, 3200, 0.5, 0.20, peak_dur=0.15)       # secondary splash
    for _ in range(12):                                                # droplets
        off = rng.uniform(0.12, 1.0)
        i = int(off * SR)
        m = int(0.06 * SR)
        if i + m >= n:
            continue
        tt = np.arange(m) / SR
        f = np.linspace(rng.uniform(1000, 1900), 520, m)
        ph = 2 * math.pi * np.cumsum(f) / SR
        x[i:i + m] += np.sin(ph) * _env(m, 0.002, 0.03) * rng.uniform(0.1, 0.26)
    for k in range(7):                                                 # bubbles rise
        off = 1.25 + k * rng.uniform(0.10, 0.20)
        i = int(off * SR)
        m = int(0.08 * SR)
        if i + m >= n:
            continue
        tt = np.arange(m) / SR
        f = np.linspace(280, 640, m)
        ph = 2 * math.pi * np.cumsum(f) / SR
        x[i:i + m] += np.sin(ph) * _env(m, 0.005, 0.04) * 0.12
    return x


def polaroid_print(n, rng, ch):
    x = np.zeros(n, np.float32)
    _burst_at(x, rng, 0.05, 2000, 8000, 0.8, 0.014)                    # shutter
    _ping_at(x, 0.05, 850, 0.3, 0.04)
    _burst_at(x, rng, 0.17, 1100, 4200, 0.6, 0.028)                    # mirror slap
    t = np.arange(n) / SR
    whir = _fft_filter(_noise(n, rng), 680, 1350) * (0.5 + 0.5 * np.sin(2 * math.pi * 27 * t))
    env = np.zeros(n, np.float32)
    i0, i1 = int(0.28 * SR), int(1.05 * SR)
    env[i0:i0 + int(0.1 * SR)] = np.linspace(0, 1, int(0.1 * SR))
    env[i0 + int(0.1 * SR):i1 - int(0.15 * SR)] = 1.0
    env[i1 - int(0.15 * SR):i1] = np.linspace(1, 0, int(0.15 * SR))
    x += whir * env * 0.30                                             # motor ejecting print
    slide = _fft_filter(_noise(n, rng), 450, 1900) * _env(n, 0.45, 1.1)
    x += slide * np.roll(np.ones(n, np.float32), 0) * 0.0 + slide * 0.16 * (t > 0.5)
    _burst_at(x, rng, 2.25, 1800, 6000, 0.35, 0.015)                   # print stops
    _thump_at(x, 2.28, 240, 0.25, 0.06)
    return x


def final_musicbox_note(n, rng, ch):
    x = np.zeros(n, np.float32)
    _burst_at(x, rng, 0.0, 3000, 8000, 0.12, 0.008)                    # mechanism tick
    notes = ((659.25, 0.55, 3.6), (830.61, 0.42, 3.1), (987.77, 0.36, 2.7),
             (1318.5, 0.20, 2.0))
    for j, (f, a, d) in enumerate(notes):
        _ping_at(x, j * 0.03, f, a, d)
        _ping_at(x, j * 0.03, f * 2, a * 0.28, d * 0.5)
        _ping_at(x, j * 0.03, f * 3.01, a * 0.10, d * 0.32)
    return x


def _midi_freq(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def pad_loop(n, rng, ch):
    """Slow seamless pad: Cmaj9 - Am9 - Fmaj9 - G6, 8 s per chord (loop)."""
    t = np.arange(n) / SR
    chords = ((48, 52, 55, 59, 62), (45, 48, 52, 55, 59),
              (41, 45, 48, 52, 55), (43, 47, 50, 53, 57))
    seg = 8.0
    x = np.zeros(n, np.float32)
    for ci, chord in enumerate(chords):
        start = ci * seg - 1.5
        i0 = max(0, int(start * SR))
        if i0 >= n:
            break
        m = min(n - i0, int((seg + 3.0) * SR))
        tt = np.arange(m) / SR
        env = np.minimum(1.0, tt / 2.5) * np.minimum(1.0, np.maximum(0.0, (seg + 1.5 - tt) / 2.5))
        for midi in chord:
            f = _midi_freq(midi) * rng.uniform(0.999, 1.001)
            tone = np.sin(2 * math.pi * f * t[i0:i0 + m] + rng.uniform(0, 6))
            tone += 0.35 * np.sin(2 * math.pi * f * 2 * t[i0:i0 + m])
            tone += 0.12 * np.sin(2 * math.pi * f * 3 * t[i0:i0 + m])
            x[i0:i0 + m] += tone * env * (0.16 if midi > 52 else 0.20)
    x *= 0.85 + 0.15 * np.sin(2 * math.pi * 0.07 * t)
    return x


# --------------------------------------------------------------------------- #
#  Registry
# --------------------------------------------------------------------------- #
GENERATED = [
    # folder, filename, title, duration, builder, kwargs, loop
    ("sfx/09_sled_ski", "01_sled_runners_soft__generated-sled-runner-soft.wav",
     "Sled runners on soft snow (loop)", 6.0, sled_runner, dict(fast=False), True),
    ("sfx/09_sled_ski", "02_sled_runners_fast__generated-sled-runner-fast.wav",
     "Sled runners at speed (loop)", 6.0, sled_runner, dict(fast=True), True),
    ("sfx/09_sled_ski", "03_sled_runners_ice__generated-sled-runner-ice.wav",
     "Sled runners on icy crust (loop)", 5.0, sled_runner, dict(fast=True, ice=True), True),
    ("sfx/09_sled_ski", "04_ski_carve_soft__generated-ski-carve-soft.wav",
     "Ski carving, soft snow (loop)", 6.0, ski_carve, dict(hard=False), True),
    ("sfx/09_sled_ski", "05_ski_carve_hard__generated-ski-carve-hard.wav",
     "Ski carving, hard packed snow (loop)", 6.0, ski_carve, dict(hard=True), True),
    ("sfx/09_sled_ski", "06_ski_edge_scrape__generated-ski-edge-scrape.wav",
     "Ski edge scrape", 2.0, ski_edge, {}, False),
    ("sfx/09_sled_ski", "07_snow_spray_short__generated-snow-spray-short.wav",
     "Short snow spray", 1.2, snow_spray, dict(long=False), False),
    ("sfx/09_sled_ski", "08_snow_spray_long__generated-snow-spray-long.wav",
     "Long snow spray / powder cloud", 3.0, snow_spray, dict(long=True), False),
    ("sfx/09_sled_ski", "09_snow_crunch_steps__generated-snow-crunch-steps.wav",
     "Crunchy footsteps in snow (loop)", 6.0, snow_steps, {}, True),
    ("sfx/08_lift_gondola", "01_chairlift_hum__generated-chairlift-hum.wav",
     "Chairlift motor and sheaves (loop)", 8.0, lift_hum, dict(deep=False), True),
    ("sfx/08_lift_gondola", "02_gondola_hum__generated-gondola-hum.wav",
     "Gondola cable hum, deep (loop)", 8.0, lift_hum, dict(deep=True), True),
    ("sfx/08_lift_gondola", "03_lift_cable_clunk__generated-lift-cable-clunk.wav",
     "Lift cable clunk", 1.2, cable_clunk, {}, False),
    ("sfx/08_lift_gondola", "04_cable_vibration__generated-cable-vibration.wav",
     "Cable vibration (loop)", 4.0, cable_vibration, {}, True),
    ("ambience/02_onsen_water", "09_onsen_bubbling__generated-onsen-bubbling.wav",
     "Onsen bubbling, gentle (loop)", 8.0, onsen_bubbles, {}, True),
    ("ambience/02_onsen_water", "10_steam_vent__generated-steam-vent.wav",
     "Steam vent (loop)", 6.0, steam_vent, {}, True),
    ("ambience/03_mountain_forest", "10_wind_gust_soft__generated-wind-gust-soft.wav",
     "Soft mountain wind gust (loop)", 10.0, wind_gust, dict(strong=False), True),
    ("ambience/03_mountain_forest", "11_wind_gust_strong__generated-wind-gust-strong.wav",
     "Strong mountain wind gust (loop)", 10.0, wind_gust, dict(strong=True), True),
    ("ambience/05_fireplace", "09_fireplace_crackle__generated-fireplace-crackle.wav",
     "Fireplace crackle and roar (loop)", 10.0, fireplace, {}, True),
    ("sfx/17_asia_percussion", "16_taiko_roll__generated-taiko-roll.wav",
     "Taiko drum roll", 6.0, taiko_roll, {}, False),
    ("sfx/17_asia_percussion", "17_gong_swell__generated-gong-swell.wav",
     "Gong swell", 6.0, gong_swell, {}, False),
    ("sfx/01_snow_wind", "09_snow_impact_soft__generated-snow-impact-soft.wav",
     "Snow impact, soft landing", 1.8, snow_impact, dict(hard=False), False),
    ("sfx/01_snow_wind", "10_snow_impact_hard__generated-snow-impact-hard.wav",
     "Snow impact, hard landing", 1.4, snow_impact, dict(hard=True), False),
    ("sfx/01_snow_wind", "11_ice_crack__generated-ice-crack.wav",
     "Ice crust crack", 1.2, ice_crack, {}, False),
    ("sfx/17_asia_percussion", "18_taiko_hit_low__generated-taiko-hit-low.wav",
     "Taiko hit, low", 1.8, taiko_hit, dict(pitch=0.82), False),
    ("sfx/17_asia_percussion", "19_taiko_hit_high__generated-taiko-hit-high.wav",
     "Taiko hit, high", 1.8, taiko_hit, dict(pitch=1.22), False),
    ("sfx/17_asia_percussion", "20_taiko_hit_soft__generated-taiko-hit-soft.wav",
     "Taiko hit, soft", 1.6, taiko_hit, dict(pitch=1.0, soft=True), False),
    ("sfx/17_asia_percussion", "21_taiko_double_hit__generated-taiko-double-hit.wav",
     "Taiko double hit", 1.8, taiko_double, {}, False),
    ("sfx/17_asia_percussion", "22_gong_hit__generated-gong-hit.wav",
     "Gong hit", 5.0, gong_hit, {}, False),
    ("sfx/17_asia_percussion", "23_gong_deep__generated-gong-deep.wav",
     "Gong hit, deep", 6.0, gong_hit, dict(deep=True), False),
    ("sfx/17_asia_percussion", "24_woodblock__generated-woodblock.wav",
     "Woodblock", 0.6, woodblock, {}, False),
    ("sfx/17_asia_percussion", "25_woodblock_high__generated-woodblock-high.wav",
     "Woodblock, high", 0.5, woodblock, dict(high=True), False),
    ("sfx/17_asia_percussion", "26_bamboo_hit__generated-bamboo-hit.wav",
     "Bamboo hit", 0.9, bamboo_hit, {}, False),
    ("sfx/17_asia_percussion", "27_bamboo_hollow__generated-bamboo-hollow.wav",
     "Bamboo hit, hollow", 1.1, bamboo_hit, dict(hollow=True), False),
    ("sfx/17_asia_percussion", "28_chime_bar__generated-chime-bar.wav",
     "Chime bar", 3.5, chime_bar, {}, False),
    ("sfx/17_asia_percussion", "29_chime_bar_high__generated-chime-bar-high.wav",
     "Chime bar, high", 3.0, chime_bar, dict(high=True), False),
    # --- gaps from sounds/MISSING.md (folder sfx/18_missing_for_film) ---
    ("sfx/18_missing_for_film", "41_ski_binding_click_fasten__generated-ski-bindings-fasten.wav",
     "Ski/snowboard bindings fasten: clicks and ratchet (scene 5)", 2.2, ski_bindings, dict(fasten=True), False),
    ("sfx/18_missing_for_film", "42_ski_binding_click_release__generated-ski-bindings-release.wav",
     "Ski/snowboard bindings release: buckles open (scene 5)", 2.2, ski_bindings, dict(fasten=False), False),
    ("sfx/18_missing_for_film", "43_gear_toss_on_snow__generated-gear-toss-snow.wav",
     "Board/skis and poles tossed onto snow: clatter + thump (scene 5)", 2.0, gear_toss_snow, {}, False),
    ("sfx/18_missing_for_film", "44_sled_snowbank_stop__generated-sled-snowbank-stop.wav",
     "Sled crashes into snowbank and stops (scene 4)", 2.5, sled_snowbank_stop, {}, False),
    ("sfx/18_missing_for_film", "45_gondola_door_open__generated-gondola-door-open.wav",
     "Gondola cabin door opens: hiss + slide (scenes 3-4)", 2.2, gondola_door, dict(opening=True), False),
    ("sfx/18_missing_for_film", "46_gondola_door_close__generated-gondola-door-close.wav",
     "Gondola cabin door closes: slide + seal thud (scenes 3-4)", 2.2, gondola_door, dict(opening=False), False),
    ("sfx/18_missing_for_film", "47_wood_veranda_steps__generated-wood-veranda-steps.wav",
     "Steps on creaky wooden veranda boards (loop, scene 6)", 6.0, wood_veranda_steps, {}, True),
    ("sfx/18_missing_for_film", "48_mug_on_wood_table__generated-mug-on-wood.wav",
     "Ceramic mug set on wooden table, liquid slosh (scene 6 cafe)", 1.6, mug_on_wood, {}, False),
    ("sfx/18_missing_for_film", "49_capybara_contented_snort__generated-capybara-snort.wav",
     "Capybara contented snort and rumble (scenes 2-4)", 2.4, capybara_snort, {}, False),
    ("sfx/18_missing_for_film", "50_pigeon_coo_close__generated-pigeon-coo-close.wav",
     "Pigeon cooing close-up (hero pigeon)", 2.8, pigeon_coo, {}, False),
    ("sfx/18_missing_for_film", "51_pigeon_wing_flap__generated-pigeon-wing-flap.wav",
     "Pigeon wings flapping, takeoff/landing", 1.6, pigeon_flap, {}, False),
    ("sfx/18_missing_for_film", "52_firecracker_pops__generated-firecracker-pops.wav",
     "Party firecracker pops (scene 6 finale)", 3.5, firecracker_pops, {}, False),
    ("sfx/18_missing_for_film", "53_crowd_aah__generated-crowd-aah.wav",
     "Crowd 'aaah' of delight at the fireworks (scene 6)", 2.8, crowd_aah, {}, False),
    ("sfx/18_missing_for_film", "54_wet_barefoot_steps__generated-wet-barefoot-steps.wav",
     "Barefoot steps on wet deck, slaps and droplets (loop, scene 2)", 6.0, wet_barefoot_steps, {}, True),
    ("sfx/18_missing_for_film", "55_shoji_slide_door__generated-shoji-slide.wav",
     "Sliding shoji door of the ryokan (scene 2)", 1.8, shoji_slide, {}, False),
    ("sfx/18_missing_for_film", "56_onsen_body_splash__generated-onsen-body-splash.wav",
     "Body splash entering hot spring water + bubbles (scene 2)", 2.6, onsen_splash, {}, False),
    ("sfx/18_missing_for_film", "57_polaroid_print_eject__generated-polaroid-print.wav",
     "Instant camera: shutter, motor whir, photo prints out (scene 2)", 3.0, polaroid_print, {}, False),
    ("sfx/18_missing_for_film", "58_final_musicbox_note__generated-final-musicbox-note.wav",
     "Quiet final music-box chord with natural decay (scene 6 end)", 6.0, final_musicbox_note, {}, False),
    ("music/03_cablecar", "90_cablecar_pad_loop__generated-pad-loop.wav",
     "Seamless calm pad loop for the cable car scene (loop)", 32.0, pad_loop, {}, True),
]


def generate_all(verbose=True):
    records = []
    for i, (folder, fname, title, dur, fn, kwargs, loop) in enumerate(GENERATED, 1):
        path = SOUNDS / folder / fname
        data = _stereo(lambda n, rng, ch, fn=fn, kwargs=kwargs: fn(n, rng, ch, **kwargs),
                       dur, seed=1000 + i, peak=0.72 if loop else 0.8, loop=loop)
        size = _write(path, data)
        real_dur = data.shape[0] / SR
        records.append(dict(
            kind=("music" if folder.startswith("music/")
                  else "ambience" if folder.startswith("ambience/") else "sfx"),
            folder=folder, index=i, title=title, file=fname,
            path=path.relative_to(ROOT).as_posix(),
            page="project-generated", url="", source="Generated",
            source_id=f"generated-{i:02d}", license="CC0 1.0 (generated for this project)",
            ext=".wav", scene="", duration_s=round(real_dur, 3),
            channels=2, sample_rate=SR, bits=16, bytes=size, status="generated",
        ))
        if verbose:
            print(f"  generated {folder}/{fname}  {real_dur:.1f}s  {size/1024:.0f} KB")
    return records


def main():
    recs = generate_all()
    print(f"Generated {len(recs)} files in {SOUNDS}")


if __name__ == "__main__":
    main()

