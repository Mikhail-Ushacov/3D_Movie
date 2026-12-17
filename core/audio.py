import os
import wave
import struct
import math
import random
import bpy


def _synthesize_wav(filepath, duration_sec, sample_fn, sample_rate=22050):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    num_samples = int(duration_sec * sample_rate)
    with wave.open(filepath, 'wb') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = i / sample_rate
            val = sample_fn(t, duration_sec)
            val = max(-1.0, min(1.0, val))
            sample_int = int(val * 32767.0)
            frames.extend(struct.pack('<h', sample_int))
        wav_file.writeframes(frames)


def generate_short_film_audio(audio_dir):
    os.makedirs(audio_dir, exist_ok=True)

    # 1. Cozy winter music melody (Music Box Bells)
    music_path = os.path.join(audio_dir, "music_winter_theme.wav")
    if not os.path.exists(music_path):
        notes = [261.63, 293.66, 329.63, 392.00, 440.00, 523.25, 587.33, 659.25]
        pattern = [0, 2, 4, 7, 5, 4, 2, 0, 3, 5, 7, 4, 2, 4, 0, 2]
        note_dur = 0.65
        def music_fn(t, total_dur):
            idx = int(t / note_dur) % len(pattern)
            local_t = t % note_dur
            freq = notes[pattern[idx]]
            env = math.exp(-local_t * 4.2)
            wave_val = math.sin(2.0 * math.pi * freq * local_t) + 0.35 * math.sin(4.0 * math.pi * freq * local_t)
            sub = 0.25 * math.sin(2.0 * math.pi * (freq * 0.5) * local_t) * math.exp(-local_t * 2.0)
            return (wave_val * env + sub) * 0.42
        _synthesize_wav(music_path, 42.0, music_fn)

    # 2. Ambient winter wind
    wind_path = os.path.join(audio_dir, "sfx_winter_wind.wav")
    if not os.path.exists(wind_path):
        rng = random.Random(42)
        noise_table = [rng.uniform(-1.0, 1.0) for _ in range(44100)]
        def wind_fn(t, total_dur):
            gust = 0.45 + 0.35 * math.sin(t * 0.4) + 0.20 * math.sin(t * 1.1)
            idx = int(t * 11000) % len(noise_table)
            low_noise = noise_table[idx] * 0.18
            whistle = 0.08 * math.sin(2.0 * math.pi * (240.0 + 60.0 * math.sin(t * 0.6)) * t)
            return (low_noise + whistle) * gust * 0.55
        _synthesize_wav(wind_path, 42.0, wind_fn)

    # 3. Taxi approach & engine idle
    taxi_path = os.path.join(audio_dir, "sfx_taxi_engine.wav")
    if not os.path.exists(taxi_path):
        def taxi_fn(t, total_dur):
            rpm = 38.0 if t < 8.0 else (26.0 - 6.0 * min(1.0, (t - 8.0) / 3.0))
            vol = min(1.0, t / 4.0) if t < 9.0 else 0.45
            rumble = math.sin(2.0 * math.pi * rpm * t) + 0.5 * math.sin(2.0 * math.pi * (rpm * 2.0) * t)
            return rumble * vol * 0.35
        _synthesize_wav(taxi_path, 22.0, taxi_fn)

    # 4. Door Open
    door_open_path = os.path.join(audio_dir, "sfx_door_open.wav")
    if not os.path.exists(door_open_path):
        def d_open_fn(t, total_dur):
            click = math.sin(2.0 * math.pi * 1400.0 * t) * math.exp(-t * 60.0) if t < 0.1 else 0.0
            creak = 0.25 * math.sin(2.0 * math.pi * (180.0 + 80.0 * t) * t) * math.exp(-t * 4.0)
            return click + creak
        _synthesize_wav(door_open_path, 1.2, d_open_fn)

    # 5. Door Close (solid thud)
    door_close_path = os.path.join(audio_dir, "sfx_door_close.wav")
    if not os.path.exists(door_close_path):
        def d_close_fn(t, total_dur):
            thud = math.sin(2.0 * math.pi * 85.0 * t) * math.exp(-t * 22.0)
            latch = math.sin(2.0 * math.pi * 950.0 * t) * math.exp(-t * 80.0)
            return (thud * 0.85 + latch * 0.35)
        _synthesize_wav(door_close_path, 0.8, d_close_fn)

    # 6. Crunchy snow footsteps
    steps_path = os.path.join(audio_dir, "sfx_snow_steps.wav")
    if not os.path.exists(steps_path):
        rng = random.Random(17)
        noise_b = [rng.uniform(-1.0, 1.0) for _ in range(22050)]
        def step_fn(t, total_dur):
            local_t = t % 0.45
            if local_t < 0.18:
                idx = int(local_t * 18000) % len(noise_b)
                return noise_b[idx] * math.sin(math.pi * local_t / 0.18) * 0.40
            return 0.0
        _synthesize_wav(steps_path, 6.0, step_fn)

    return {
        "music": music_path,
        "wind": wind_path,
        "taxi": taxi_path,
        "door_open": door_open_path,
        "door_close": door_close_path,
        "steps": steps_path,
    }


def add_scene_audio_tracks(scene, audio_dict):
    """Integrates audio tracks into Blender Video Sequencer (Blender 5.x compatible)."""
    if not scene.sequence_editor:
        scene.sequence_editor_create()
    se = scene.sequence_editor

    # В Blender 5.x коллекция называется se.strips, в Blender 4.x — se.sequences
    coll = se.strips if hasattr(se, "strips") else se.sequences

    for s in list(coll):
        coll.remove(s)

    # Track 1: Music Box Theme (frames 1..960)
    coll.new_sound(name="Music_Winter", filepath=audio_dict["music"], channel=1, frame_start=1)
    # Track 2: Ambient Wind (frames 1..960)
    coll.new_sound(name="SFX_Wind", filepath=audio_dict["wind"], channel=2, frame_start=1)
    # Track 3: Taxi Arrival Engine (frames 460..960)
    coll.new_sound(name="SFX_Taxi", filepath=audio_dict["taxi"], channel=3, frame_start=460)
    # Track 4: Door Open (frame 680)
    coll.new_sound(name="SFX_DoorOpen", filepath=audio_dict["door_open"], channel=4, frame_start=680)
    # Track 5: Footsteps to Taxi (frames 700..830)
    coll.new_sound(name="SFX_Steps", filepath=audio_dict["steps"], channel=5, frame_start=700)
    # Track 6: Door Slam Shut (frame 910)
    coll.new_sound(name="SFX_DoorClose", filepath=audio_dict["door_close"], channel=4, frame_start=910)

# =====================================================================================
#  Full soundtrack: stereo 44.1 kHz synth (music + ambience + SFX placed from the
#  timing.EVENTS the scenes reported) and optional user files from sounds/custom/.
# =====================================================================================
import numpy as np
from core import timing

SR = 44100
_CUSTOM_EXT = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac")


def _root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _find_custom(stem):
    d = os.path.join(_root(), "sounds", "custom")
    if not os.path.isdir(d):
        return None
    for fn in sorted(os.listdir(d)):
        base, ext = os.path.splitext(fn)
        if base.lower() == stem.lower() and ext.lower() in _CUSTOM_EXT:
            return os.path.join(d, fn)
    return None


def _mtof(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def _add(buf, start_s, sig, pan=0.0, gain=1.0):
    """Mix a mono signal into the stereo buffer at start_s with equal-power pan [-1, 1]."""
    i0 = int(start_s * SR)
    if i0 >= buf.shape[0] or i0 + len(sig) <= 0:
        return
    s0 = max(0, -i0)
    i1 = min(buf.shape[0], i0 + len(sig))
    seg = sig[s0:s0 + (i1 - max(i0, 0))] * gain
    a = (pan + 1.0) * math.pi / 4.0
    buf[max(i0, 0):i1, 0] += seg * math.cos(a)
    buf[max(i0, 0):i1, 1] += seg * math.sin(a)


def _noise(n, rng):
    return rng.standard_normal(n).astype(np.float32)


def _fft_filter(x, lo=None, hi=None, sr=SR):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    g = np.ones_like(f)
    if lo:
        g *= 1.0 / (1.0 + (lo / np.maximum(f, 1e-3)) ** 4)
    if hi:
        g *= 1.0 / (1.0 + (f / hi) ** 4)
    return np.fft.irfft(X * g, len(x)).astype(np.float32)


def _env(n, a, d_tau):
    t = np.arange(n) / SR
    e = np.exp(-t / d_tau)
    if a > 0:
        e *= np.minimum(1.0, t / a)
    return e.astype(np.float32)


def _smooth_env(n, fade_in, fade_out):
    e = np.ones(n, np.float32)
    a, b = int(fade_in * SR), int(fade_out * SR)
    if a > 0:
        e[:a] = np.sin(np.linspace(0, math.pi / 2, min(a, n))[:n]) ** 2
    if b > 0:
        e[-b:] *= np.cos(np.linspace(0, math.pi / 2, min(b, n))[-n:] if b > n else np.linspace(0, math.pi / 2, b)) ** 2
    return e


# ------------------------------------------------------------------ instruments
def _bell(freq, dur=2.6, bright=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    idx = 1.6 * bright * np.exp(-t / 0.35)
    mod = np.sin(2 * math.pi * freq * 3.5 * t)
    sig = np.sin(2 * math.pi * freq * t + idx * mod) * np.exp(-t / 0.9)
    sig += 0.35 * np.sin(2 * math.pi * freq * 2.0 * t) * np.exp(-t / 0.45)
    sig *= np.minimum(1.0, t / 0.004)
    return sig.astype(np.float32)


def _pad(freq, dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for det in (-0.004, 0.0, 0.004):
        ph = rng.uniform(0, 6.28)
        f = freq * (1 + det)
        sig += np.sin(2 * math.pi * f * t + ph) + 0.30 * np.sin(2 * math.pi * 2 * f * t + ph) + 0.10 * np.sin(2 * math.pi * 3 * f * t)
    a = min(dur * 0.45, 2.0)
    env = np.minimum(1.0, t / a) * np.minimum(1.0, (dur - t) / min(dur * 0.45, 2.5))
    return (sig * env * env * 0.12).astype(np.float32)


def _bass(freq, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.sin(2 * math.pi * freq * t) + 0.25 * np.sin(2 * math.pi * 2 * freq * t)
    env = np.minimum(1.0, t / 0.02) * np.exp(-t / (dur * 0.7)) * np.minimum(1.0, (dur - t) / 0.08)
    return (sig * env * 0.30).astype(np.float32)


def _kick():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t / 0.03)
    ph = 2 * math.pi * np.cumsum(f) / SR
    return (np.sin(ph) * np.exp(-t / 0.11) * 0.9).astype(np.float32)


def _hat(rng):
    n = int(0.06 * SR)
    return (_fft_filter(_noise(n, rng), lo=6000) * _env(n, 0.0, 0.012) * 0.35).astype(np.float32)


def _reverb(x, rng, rt=2.4, wet=0.35):
    """Stereo reverb by FFT convolution with a synthetic decaying-noise impulse (per channel)."""
    n_ir = int(rt * SR)
    t = np.arange(n_ir) / SR
    out = np.zeros_like(x)
    for ch in range(2):
        ir = _noise(n_ir, rng) * np.exp(-t / (rt / 6.5))
        ir = _fft_filter(ir, hi=5500)
        ir[:int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))
        ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
        blk = 1 << 18
        nfft = 1 << 19
        IR = np.fft.rfft(ir, nfft)
        y = np.zeros(len(x) + n_ir, np.float32)
        for s in range(0, len(x), blk):
            seg = x[s:s + blk, ch]
            conv = np.fft.irfft(np.fft.rfft(seg, nfft) * IR, nfft)[:len(seg) + n_ir - 1]
            y[s:s + len(conv)] += conv.astype(np.float32)
        out[:, ch] = y[:len(x)]
    return x * (1 - wet * 0.5) + out * wet


# ------------------------------------------------------------------ music
# per-scene mood: (root midi, chord progression as degree lists, scale for bells, bells/bar, bass, drums)
_MAJ = [0, 2, 4, 7, 9]
_MIN_PENT = [0, 3, 5, 7, 10]
_HIRA = [0, 2, 3, 7, 8]
_MOOD = {
    "01_China_Street": dict(root=60, chords=[(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)], sc=_MAJ, per_bar=3, bass=False, drums=False, vol=0.9),
    "02_Onsen_Courtyard": dict(root=57, chords=[(0, 7, 10), (5, 12, 15), (3, 10, 14), (7, 12, 17)], sc=_HIRA, per_bar=2, bass=False, drums=False, vol=0.85),
    "03_CableCar": dict(root=62, chords=[(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)], sc=_MAJ, per_bar=4, bass=True, drums=False, vol=0.95),
    "04_Sledding": dict(root=64, chords=[(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)], sc=_MAJ, per_bar=8, bass=True, drums=True, vol=1.05),
    "05_SkiDescent": dict(root=65, chords=[(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)], sc=_MAJ, per_bar=8, bass=True, drums=True, vol=1.1),
    "06_Market_Cafe": dict(root=60, chords=[(5, 9, 12), (0, 4, 7), (7, 11, 14), (9, 12, 16)], sc=_MAJ, per_bar=3, bass=True, drums=False, vol=0.85),
}
_BPM = {"01_China_Street": 76, "02_Onsen_Courtyard": 66, "03_CableCar": 84, "04_Sledding": 124, "05_SkiDescent": 116, "06_Market_Cafe": 72}


def _music(total_s, rng):
    buf = np.zeros((int(total_s * SR) + 4 * SR, 2), np.float32)
    for sname in timing.SCENES_ORDER:
        t0 = (timing.master_start(sname) - 1) / 24.0
        dur = timing.SCENE_FRAMES[sname] / float(timing.FPS)
        m = _MOOD[sname]
        bar = 4 * 60.0 / _BPM[sname]
        nbars = int(math.ceil(dur / bar))
        for b in range(nbars):
            ch = m["chords"][b % len(m["chords"])]
            tb = t0 + b * bar
            for k, semi in enumerate(ch):
                _add(buf, tb - 0.4, _pad(_mtof(m["root"] + semi - 12), bar + 1.6, rng), pan=-0.4 + 0.4 * k, gain=0.9 * m["vol"])
            if m["bass"]:
                step = bar / (4 if m["drums"] else 2)
                for q in range(4 if m["drums"] else 2):
                    _add(buf, tb + q * step, _bass(_mtof(m["root"] + ch[0] - 24), step * 0.95), gain=m["vol"])
            # bells: pentatonic arpeggio drawn around the chord tones, softer in intro/outro of the scene
            nb = m["per_bar"]
            for q in range(nb):
                if rng.random() < 0.18:
                    continue
                semi = rng.choice(m["sc"]) + 12 * rng.choice([0, 0, 1])
                if rng.random() < 0.6:
                    semi = ch[rng.integers(0, 3)] % 12 + 12 * rng.choice([0, 1])
                note = m["root"] + 12 + semi
                _add(buf, tb + q * bar / nb + rng.uniform(0, 0.03), _bell(_mtof(note), 2.4),
                     pan=rng.uniform(-0.6, 0.6), gain=0.22 * m["vol"])
            if m["drums"]:
                for q in range(8):
                    _add(buf, tb + q * bar / 8, _hat(rng), pan=0.3 if q % 2 else -0.3, gain=0.45 if q % 2 else 0.25)
                for q in (0, 2):
                    _add(buf, tb + q * bar / 4, _kick(), gain=0.55)
    buf = buf[:int(total_s * SR)]
    return _reverb(buf, rng, rt=2.6, wet=0.42)


# ------------------------------------------------------------------ ambience & SFX
def _wind(total_s, rng):
    sr = 4000
    n = int(total_s * sr)
    w = _fft_filter(_noise(n, rng), lo=60, hi=700, sr=sr)
    t = np.arange(n) / sr
    lfo = 0.55 + 0.30 * np.sin(2 * math.pi * t / 11.0 + 1.3) + 0.15 * np.sin(2 * math.pi * t / 4.3)
    w = w * lfo
    w /= np.max(np.abs(w)) + 1e-9
    x = np.interp(np.arange(int(total_s * SR)) / SR, t, w).astype(np.float32)
    # a little air on top
    hiss = _fft_filter(_noise(len(x), rng), lo=1500, hi=5000) * (0.03 + 0.03 * np.interp(np.arange(len(x)) / SR, t, lfo))
    return (x * 0.28 + hiss).astype(np.float32)


def _steps(buf, f0, dur_f, rng, snow=True):
    t0, d = (f0 - 1) / 24.0, dur_f / 24.0
    k, tt = 0, 0.0
    while tt < d:
        n = int(0.11 * SR)
        s = _fft_filter(_noise(n, rng), lo=900 if snow else 300, hi=4500)
        s *= _env(n, 0.002, 0.03)
        s += 0.5 * np.sin(2 * math.pi * rng.uniform(70, 110) * np.arange(n) / SR) * _env(n, 0.002, 0.03)
        _add(buf, t0 + tt, s * 0.28, pan=(-0.12 if k % 2 else 0.12), gain=rng.uniform(0.7, 1.0))
        tt += 0.46 + rng.uniform(-0.04, 0.04)
        k += 1


def _engine(dur, f_start, f_end, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = np.linspace(f_start, f_end, n)
    ph = 2 * math.pi * np.cumsum(f) / SR
    s = np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sign(np.sin(3 * ph))
    s *= 0.8 + 0.2 * np.sin(2 * math.pi * 11 * t)
    rumble = _fft_filter(_noise(n, rng), hi=300) * 0.6
    return (_fft_filter((s * 0.5 + rumble).astype(np.float32), hi=900) * 0.55).astype(np.float32)


def _thunk(rng, f=95, dur=0.18, click=True):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * math.pi * f * t) * np.exp(-t / 0.04)
    if click:
        s += _fft_filter(_noise(n, rng), lo=1500, hi=6000) * np.exp(-t / 0.006) * 0.8
    return s.astype(np.float32)


def _whoosh(dur, rng, f0=400, f1=2500):
    n = int(dur * SR)
    x = _noise(n, rng)
    out = np.zeros(n, np.float32)
    # swept band: blend three fixed bands with moving gains
    for fc, w in ((f0, 1.0), ((f0 + f1) / 2, 1.0), (f1, 1.0)):
        out += _fft_filter(x, lo=fc * 0.6, hi=fc * 1.4)
    u = np.linspace(0, 1, n)
    return (out * np.sin(math.pi * u) ** 2 * 0.5).astype(np.float32)


def _place_sfx(buf, rng, skip):
    for ev in timing.EVENTS:
        k = ev["kind"]
        if k in skip:
            continue
        t0 = (ev["frame"] - 1) / 24.0
        d = (ev["dur"] or 24) / 24.0
        if k == "taxi_arrive":
            _add(buf, t0, _engine(d, 140, 60, rng) * _smooth_env(int(d * SR), 1.5, 0.5), pan=0.2, gain=0.8)
            _add(buf, t0 + d - 0.2, _fft_filter(_noise(int(0.7 * SR), rng), lo=2500, hi=6500) * _env(int(0.7 * SR), 0.1, 0.25) * 0.15)
        elif k == "taxi_leave":
            _add(buf, t0, _engine(d, 70, 190, rng) * _smooth_env(int(d * SR), 0.3, 1.6), pan=-0.2, gain=0.8)
        elif k == "door_open":
            _add(buf, t0, _thunk(rng, 120, 0.22), gain=0.9)
            _add(buf, t0 + 0.05, _fft_filter(_noise(int(0.4 * SR), rng), lo=1200, hi=3000) * _env(int(0.4 * SR), 0.05, 0.15) * 0.2)
        elif k == "door_close":
            _add(buf, t0, _thunk(rng, 80, 0.3), gain=1.1)
        elif k == "car_pass":
            n = int(d * SR)
            sig = _engine(d, 120, 95, rng) * np.sin(np.linspace(0, math.pi, n)) ** 1.6
            for i0 in range(0, 1):
                pass
            sig = sig + _fft_filter(_noise(n, rng), lo=400, hi=3000) * np.sin(np.linspace(0, math.pi, n)) ** 2 * 0.3
            pan_dir = 1 if (int(t0) % 2) else -1
            seg_n = 24
            for i in range(seg_n):
                a, b = i * n // seg_n, (i + 1) * n // seg_n
                _add(buf, t0 + a / SR, sig[a:b], pan=pan_dir * (-0.9 + 1.8 * i / seg_n), gain=0.5)
        elif k == "steps":
            _steps(buf, ev["frame"], ev["dur"] or 48, rng)
        elif k == "cloth_whoosh":
            _add(buf, t0, _whoosh(d, rng, 500, 3500), gain=0.6)
        elif k == "lift_start":
            n = int(d * SR)
            hum = _fft_filter(_noise(n, rng), lo=40, hi=220) * 0.5
            t = np.arange(n) / SR
            hum *= 0.6 + 0.4 * np.sin(2 * math.pi * 0.9 * t)
            _add(buf, t0, hum * _smooth_env(n, 3.0, 4.0), gain=0.7)
            for tc in np.arange(2.0, d - 1.0, 5.3):      # rhythmic clunks at the tower sheaves
                _add(buf, t0 + tc, _thunk(rng, 60, 0.35, click=False), pan=rng.uniform(-0.3, 0.3), gain=0.35)
        elif k == "lift_arrive":
            n = int(d * SR)
            _add(buf, t0, _fft_filter(_noise(n, rng), lo=60, hi=500) * _smooth_env(n, 1.0, 2.0) * 0.3, gain=0.6)
        elif k == "bar_close":
            _add(buf, t0, _thunk(rng, 220, 0.25) , gain=0.8)
            _add(buf, t0, _bell(1800, 0.6, 0.3), gain=0.1)
        elif k == "sled_run":
            n = int(d * SR)
            u = np.linspace(0, 1, n)
            sp = np.clip(u * 5, 0, 1) ** 1.2 * (1.0 - 0.15 * u)
            hiss = _fft_filter(_noise(n, rng), lo=1200, hi=7000) * sp
            rum = _fft_filter(_noise(n, rng), lo=60, hi=400) * sp * 0.7
            _add(buf, t0, (hiss * 0.45 + rum * 0.35).astype(np.float32), gain=0.9)
        elif k == "sled_jump":
            _add(buf, t0 - 0.1, _whoosh(0.9, rng, 800, 4000), gain=0.5)
            _add(buf, t0 + 0.75, _thunk(rng, 70, 0.4), gain=1.0)
            _add(buf, t0 + 0.75, _fft_filter(_noise(int(0.5 * SR), rng), lo=800, hi=6000) * _env(int(0.5 * SR), 0.01, 0.12) * 0.5)
        elif k == "sled_glide":
            n = int(d * SR)
            u = np.linspace(0, 1, n)
            _add(buf, t0, _fft_filter(_noise(n, rng), lo=1200, hi=6000) * (1 - u) ** 1.5 * 0.2, gain=0.8)
        elif k == "gondola":
            n = int(d * SR)
            hum = _fft_filter(_noise(n, rng), lo=40, hi=260) * 0.5
            _add(buf, t0, hum * _smooth_env(n, 2.0, 3.0), gain=0.6)
        elif k == "shutter":
            _add(buf, t0, _thunk(rng, 900, 0.05), gain=0.8)
            _add(buf, t0 + 0.09, _thunk(rng, 600, 0.06), gain=0.7)
        elif k == "carve":
            n = int(d * SR)
            u = np.linspace(0, 1, n)
            sig = _fft_filter(_noise(n, rng), lo=1500, hi=7500) * (0.5 + 0.5 * np.sin(u * 20.0)) ** 2
            _add(buf, t0, (sig * _smooth_env(n, 0.3, 0.5) * 0.35).astype(np.float32), gain=0.7)
        elif k == "land":
            _add(buf, t0, _thunk(rng, 60, 0.35), gain=0.9)
            _add(buf, t0, _fft_filter(_noise(int(0.5 * SR), rng), lo=700, hi=6000) * _env(int(0.5 * SR), 0.01, 0.15) * 0.6)
        elif k == "firework":
            _add(buf, t0, _whoosh(0.6, rng, 1200, 5000), gain=0.35)
            nb = int(1.2 * SR)
            boom = _fft_filter(_noise(nb, rng), lo=40, hi=420) * _env(nb, 0.005, 0.5)
            _add(buf, t0 + 0.6, boom.astype(np.float32), pan=rng.uniform(-0.7, 0.7), gain=0.7)
            for j in range(18):
                nc = int(rng.uniform(0.004, 0.02) * SR)
                c = _fft_filter(_noise(nc, rng), lo=3000) * _env(nc, 0.0, 0.004)
                _add(buf, t0 + 0.7 + rng.uniform(0, 1.2), c.astype(np.float32), pan=rng.uniform(-0.7, 0.7), gain=0.25)
        elif k == "bells":
            for j, fr in enumerate((1568, 1976, 2349, 2637)):
                _add(buf, t0 + j * 0.13, _bell(fr, 1.6, 0.4), gain=0.14, pan=-0.3 + 0.2 * j)
        elif k == "cup_clink":
            for fr, dl, gn in ((2350, 0.0, 0.25), (3100, 0.02, 0.18), (4700, 0.04, 0.08)):
                _add(buf, t0 + dl, _bell(fr, 1.8, 0.1), gain=gn, pan=0.0)


def _ambience(buf, rng):
    """Per-scene background beds: birds, bubbling spring, crackling fire."""
    for sname in timing.SCENES_ORDER:
        t0 = (timing.master_start(sname) - 1) / 24.0
        dur = timing.SCENE_FRAMES[sname] / float(timing.FPS)
        if sname in ("01_China_Street", "02_Onsen_Courtyard"):
            for _ in range(int(dur / 3.2)):
                f0 = rng.uniform(2800, 4600)
                n = int(0.13 * SR)
                t = np.arange(n) / SR
                for j in range(rng.integers(2, 5)):
                    ch = np.sin(2 * math.pi * (f0 * (1 + 0.25 * np.sin(2 * math.pi * 14 * t))) * t) * np.exp(-t / 0.05) * 0.07
                    _add(buf, t0 + rng.uniform(0, dur - 1) + j * 0.17, ch.astype(np.float32), pan=rng.uniform(-0.8, 0.8))
        if sname == "02_Onsen_Courtyard":
            n = int(dur * SR)
            bub = _fft_filter(_noise(n, rng), lo=150, hi=900) * (0.5 + 0.5 * np.sin(2 * math.pi * 0.37 * np.arange(n) / SR)) ** 2 * 0.22
            _add(buf, t0, bub.astype(np.float32), gain=0.8)
            for _ in range(int(dur * 2.0)):
                f0 = rng.uniform(300, 900)
                n2 = int(0.07 * SR)
                t = np.arange(n2) / SR
                bb = np.sin(2 * math.pi * (f0 * (1 + 4 * t)) * t) * np.exp(-t / 0.02) * 0.12
                _add(buf, t0 + rng.uniform(0, dur - 0.2), bb.astype(np.float32), pan=rng.uniform(-0.5, 0.5))
        if sname == "06_Market_Cafe":
            for _ in range(int(dur * 9)):
                n2 = int(rng.uniform(0.004, 0.02) * SR)
                c = _fft_filter(_noise(n2, rng), lo=1500) * _env(n2, 0.0, 0.004) * rng.uniform(0.1, 0.5)
                _add(buf, t0 + rng.uniform(0, dur), c.astype(np.float32), pan=0.45, gain=0.35)


def _duck(music, sfx):
    """Lower the music up to ~35% while SFX are prominent (100 Hz envelope, smoothed)."""
    blk = SR // 100
    nb = len(sfx) // blk
    lvl = np.abs(sfx[:nb * blk]).reshape(nb, blk).max(axis=1)
    lvl = np.convolve(lvl, np.ones(40) / 40.0, mode="same")
    g = 1.0 - 0.35 * np.clip(lvl / 0.35, 0.0, 1.0)
    gx = np.interp(np.arange(len(music)) / blk, np.arange(nb), g).astype(np.float32)
    return music * gx[:, None]


def synthesize_mix(total_s, out_path, skip_kinds=(), with_music=True, seed=7, with_ambience=True,
                   wind_scale=1.0):
    rng = np.random.default_rng(seed)
    n = int(total_s * SR)
    sfx = np.zeros((n + 6 * SR, 2), np.float32)
    _place_sfx(sfx, rng, set(skip_kinds))
    if with_ambience:
        _ambience(sfx, rng)
    sfx = sfx[:n]
    wind = _wind(total_s, rng)
    st5 = (timing.master_start("05_SkiDescent") - 1) / 24.0
    wind_gain = np.interp(np.arange(n) / SR,
                          [0, 60, 300, 420, st5, st5 + 40, st5 + 220, total_s - 90, total_s],
                          [0.5, 0.55, 0.8, 0.9, 0.9, 1.25, 0.9, 0.35, 0.3]).astype(np.float32)
    bed = np.stack([wind * wind_gain, wind[::-1] * wind_gain], axis=1) * 0.55 * wind_scale
    dry = sfx + bed
    mix = dry.copy()
    if with_music:
        music = _music(total_s, rng)
        mix = _duck(music, np.abs(sfx).max(axis=1)) * 0.75 + dry
    # fades, soft limiter, normalise
    fade = np.ones(n, np.float32)
    a, b = int(2.5 * SR), int(5.0 * SR)
    fade[:a] = np.linspace(0, 1, a) ** 2
    fade[-b:] = np.linspace(1, 0, b) ** 2
    mix *= fade[:, None]
    peak = np.max(np.abs(mix)) + 1e-9
    mix = np.tanh(mix / peak * 1.35) / np.tanh(1.35) * 0.89
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with wave.open(out_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return float(np.max(np.abs(mix)))


def find_sound(spec):
    """'music/01_china_street/01' -> absolute path of the file whose name starts with 01 in that
    folder; a bare name ('Silent Night - Instrumental') is a file directly in sounds/."""
    base = os.path.join(_root(), "sounds")
    folder, _, pref = spec.rpartition("/")
    d = os.path.join(base, *folder.split("/")) if folder else base
    if not os.path.isdir(d):
        return None
    for fn in sorted(os.listdir(d)):
        b, ext = os.path.splitext(fn)
        if ext.lower() in _CUSTOM_EXT and (b.startswith(pref + "_") or b == pref or
                                           (len(pref) == 2 and b[:3] == pref + "_")):
            return os.path.join(d, fn)
    return None


_SPECS = []        # every sound strip laid on the master: copied into each scene by add_preview_audio()


def _strip_collection(scene):
    if not scene.sequence_editor:
        scene.sequence_editor_create()
    se = scene.sequence_editor
    return se.strips if hasattr(se, "strips") else se.sequences


def add_preview_audio(only=None):
    """Copy the sound strips of the master into the sequencer of every scene 01..06 (shifted to the scene's own
    timeline), so the sound is also heard when a single scene is played in Blender.  Sound-only sequencers do not
    replace the 3D render of a scene."""
    from core.compat import remove_fcurves
    if not _SPECS:                                         # fresh process: take the specs stored by build_soundtrack
        import json as _json
        m = bpy.data.scenes.get("00_Master_Film")
        try:
            _SPECS.extend(_json.loads(m.get("wf_specs", "[]")))
        except Exception:
            pass
    n_total = 0
    for sname in timing.SCENES_ORDER:
        if only is not None and sname not in only:
            continue
        sc = bpy.data.scenes.get(sname)
        if sc is None:
            continue
        coll = _strip_collection(sc)
        for st in [q for q in coll if q.type == 'SOUND']:
            coll.remove(st)
        remove_fcurves(sc, lambda p: "sequence_editor" in p and p.endswith(".volume"))
        a = timing.master_start(sname)
        b = a + timing.SCENE_FRAMES[sname]
        shift = a - 1
        for sp in _SPECS:
            f0, f1 = sp["frame"], sp["frame"] + sp["dur"]
            if f1 <= a or f0 >= b:
                continue
            st = coll.new_sound(name=sp["name"][:60], filepath=sp["path"], channel=sp["ch"], frame_start=f0 - shift)
            try:
                st.frame_final_duration = max(1, min(sp["dur"], st.frame_final_duration))
            except Exception:
                pass
            if sp["keys"]:
                for fr, v in sp["keys"]:
                    st.volume = v
                    st.keyframe_insert("volume", frame=fr - shift)
            else:
                st.volume = sp["vol"]
            n_total += 1
    print(f"[audio] preview strips copied into the scenes: {n_total}")


def build_soundtrack(master_scene):
    """Lay real music / ambience / sfx files (core/sound_map.py) on the master VSE; whatever has
    no real file (and the wind bed) is synthesized to sounds/generated/winter_film_mix.wav."""
    from core import sound_map as sm
    fps = float(timing.FPS)
    total = timing.TOTAL_FRAMES
    total_s = total / fps
    custom_music = _find_custom("music")
    kinds = sorted({e["kind"] for e in timing.EVENTS})
    custom_sfx = {k: _find_custom("sfx_" + k) for k in kinds}
    custom_sfx = {k: v for k, v in custom_sfx.items() if v}
    real = {}
    for k, (spec, vol) in sm.SFX.items():
        if k in custom_sfx:
            continue
        p = find_sound(spec)
        if p:
            real[k] = (p, vol)
    music_items = []
    if custom_music is None:
        for (sc, spec, st, ln, vol, fi, fo) in sm.MUSIC:
            p = find_sound(spec)
            if p:
                music_items.append((sc, p, st, ln, vol, fi, fo))
            else:
                print("[audio] music not found:", spec)
    amb_items = []
    for (sc, spec, st, en, vol) in sm.AMBIENCE:
        p = find_sound(spec)
        if p:
            amb_items.append((sc, p, st, en, vol))
    out = os.path.join(_root(), "sounds", "generated", "winter_film_mix.wav")
    skip = set(custom_sfx) | set(real)
    kw = dict(skip_kinds=skip, with_music=(custom_music is None and not music_items),
              with_ambience=not amb_items, wind_scale=0.5 if amb_items else 1.0)
    # cache: the synthesized mix depends only on the events, these options and this file's code
    import hashlib
    import json
    try:
        with open(__file__, "rb") as f:
            code_h = hashlib.md5(f.read().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        code_h = ""
    key = hashlib.md5(json.dumps([total_s, sorted(skip), kw["with_music"], kw["with_ambience"], kw["wind_scale"],
                                  [(e["kind"], e["frame"], e.get("dur")) for e in timing.EVENTS], code_h],
                                 default=str).encode()).hexdigest()
    key_file = out + ".key"
    peak = None
    try:
        if os.path.exists(out):
            with open(key_file, encoding="utf-8") as f:
                k, pk = f.read().split()
            if k == key:
                peak = float(pk)
                print("[audio] mix unchanged - synthesis skipped (cache)")
    except (OSError, ValueError):
        pass
    if peak is None:
        peak = synthesize_mix(total_s, out, **kw)
        try:
            with open(key_file, "w", encoding="utf-8") as f:
                f.write(f"{key} {peak}")
        except OSError:
            pass
    print(f"[audio] mix {total_s:.0f}s (rest), peak {peak:.3f}; real sfx kinds: {sorted(real)}")

    if not master_scene.sequence_editor:
        master_scene.sequence_editor_create()
    se = master_scene.sequence_editor
    coll = se.strips if hasattr(se, "strips") else se.sequences
    for s in list(coll):
        if s.type == 'SOUND':
            coll.remove(s)
    from core.compat import remove_fcurves
    remove_fcurves(master_scene, lambda p: "sequence_editor" in p and p.endswith(".volume"))
    _SPECS.clear()

    def add_sound(name, path, ch, frame, vol=1.0, length=None, fi=0, fo=0):
        st = coll.new_sound(name=name, filepath=path, channel=ch, frame_start=frame)
        if length is not None:
            try:
                st.frame_final_duration = max(1, min(int(length), st.frame_final_duration))
            except Exception:
                pass
        dur = max(2, st.frame_final_duration)
        keys = [(0, 0.0 if fi else vol), (fi, vol), (dur - fo, vol), (dur, 0.0 if fo else vol)] if (fi or fo) else None
        if keys:
            for off, v in keys:
                st.volume = v
                st.keyframe_insert("volume", frame=frame + off)
        else:
            st.volume = vol
        _SPECS.append(dict(name=name, path=path, ch=ch, frame=frame, dur=dur, vol=vol,
                           keys=[(frame + off, v) for off, v in keys] if keys else None))
        return st

    add_sound("Mix_Synth", out, 3, 1)
    if custom_music:
        add_sound("Music_Custom", custom_music, 4, 1, vol=0.8, length=total, fi=72, fo=120)
        print("[audio] custom music:", custom_music)

    def scene_span(sc):
        a = timing.master_start(sc)
        return a, timing.SCENE_FRAMES[sc]

    for i, (sc, p, st, ln, vol, fi, fo) in enumerate(music_items):
        a, nfr = scene_span(sc)
        f0 = a + int(st * fps)
        length = int(ln * fps) if ln else (a + nfr - f0)
        add_sound(f"Music_{i}_{os.path.basename(p)[:24]}", p, 4 + (i % 2) * 10, f0, vol,
                  length=length, fi=int(fi * fps), fo=int(fo * fps))
    print(f"[audio] music strips: {len(music_items)}")

    def tiled(prefix, p, ch0, f0, f1, vol, fi=12, fo=12):
        """loop file p over [f0,f1)"""
        n, f = 0, f0
        while f < f1 and n < 40:
            st = add_sound(f"{prefix}_{n}", p, ch0 + (n % 2), f, vol, length=f1 - f,
                           fi=fi if n == 0 else 6, fo=fo if f + 1 >= f1 else 6)
            f += max(2, st.frame_final_duration - 6)
            n += 1

    for i, (sc, p, st, en, vol) in enumerate(amb_items):
        a, nfr = scene_span(sc)
        f0 = a + int(st * fps)
        f1 = a + (int(en * fps) if en else nfr)
        tiled(f"Amb_{i}", p, 21 + 2 * i, f0, min(f1, total + 1), vol, fi=48, fo=48)

    ch = 40
    nreal = 0
    for ev in timing.EVENTS:
        r = real.get(ev["kind"]) or ((custom_sfx[ev["kind"]], 1.0) if ev["kind"] in custom_sfx else None)
        if not r:
            continue
        p, vol = r
        f0 = ev["frame"]
        if f0 > total:
            continue
        dur = ev["dur"]
        if dur and dur > 24:
            tiled(f"SFX_{ev['kind']}_{f0}", p, ch, f0, f0 + dur, vol, fi=6, fo=10)
        else:
            add_sound(f"SFX_{ev['kind']}_{f0}", p, ch, f0, vol, length=dur or 24 * 8, fo=6)
        ch = 40 + (ch - 40 + 2) % 16
        nreal += 1
    print(f"[audio] real sfx strips: {nreal}")
    import json as _json
    master_scene["wf_specs"] = _json.dumps(_SPECS)       # lets update_scenes redo only the scene previews
    return out
