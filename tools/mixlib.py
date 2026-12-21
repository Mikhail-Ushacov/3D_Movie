"""Audio engine for the film soundtrack (numpy/scipy only, ffmpeg for decoding).  Used by mix_soundtrack.py."""
import os
import glob
import hashlib
import subprocess
import numpy as np
from scipy import signal

SR = 48000
FPS = 24
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOUNDS = os.path.join(ROOT, "sounds")
CACHE = os.path.join(ROOT, "render", "audio", "cache")
_EXT = (".wav", ".mp3", ".ogg", ".flac", ".m4a")


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def resolve(spec):
    """'music/01_china_street/01' | 'songs/Carol' -> absolute path (never a *generated* file)."""
    folder, _, pref = spec.rpartition("/")
    d = os.path.join(SOUNDS, *folder.split("/")) if folder else SOUNDS
    if not os.path.isdir(d):
        raise FileNotFoundError(spec)
    for fn in sorted(os.listdir(d)):
        b, ext = os.path.splitext(fn)
        if ext.lower() not in _EXT or "generated" in fn.lower():
            continue
        if pref.isdigit():
            ok = b.startswith(pref + "_")
        else:
            ok = b.lower().startswith(pref.lower())
        if ok:
            return os.path.join(d, fn)
    raise FileNotFoundError(spec)


_mem = {}


def load(spec):
    """decoded stereo float32 @ SR, shape (n, 2); cached on disk"""
    if spec in _mem:
        return _mem[spec]
    p = resolve(spec)
    key = hashlib.md5((p + str(os.path.getmtime(p))).encode("utf-8")).hexdigest()[:16]
    os.makedirs(CACHE, exist_ok=True)
    cp = os.path.join(CACHE, key + ".npy")
    if os.path.exists(cp):
        x = np.load(cp)
    else:
        r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", p, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                           capture_output=True, check=True)
        x = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()
        np.save(cp, x)
    _mem[spec] = x
    return x


def onset_time(x, frac=0.3, search=2.5):
    """seconds from the start of `x` to its first sample above `frac` of the peak (searched in the first `search` s)"""
    m = np.abs(x).max(axis=1)[: int(search * SR)]
    if not len(m) or m.max() < 1e-7:
        return 0.0
    step = int(0.002 * SR)
    e = m[: len(m) // step * step].reshape(-1, step).max(axis=1)
    return float(np.argmax(e >= frac * e.max())) * step / SR


def db(x):
    return 10.0 ** (x / 20.0)


def fsec(f):
    return f / float(FPS)


# ------------------------------------------------------------------ DSP helpers
def filt(x, hp=None, lp=None, order=2):
    if hp:
        sos = signal.butter(order, hp, "hp", fs=SR, output="sos")
        x = signal.sosfilt(sos, x, axis=0)
    if lp:
        sos = signal.butter(order, lp, "lp", fs=SR, output="sos")
        x = signal.sosfilt(sos, x, axis=0)
    return x.astype(np.float32)


def fade_env(n, fi, fo):
    e = np.ones(n, np.float32)
    a, b = int(fi * SR), int(fo * SR)
    if a > 0:
        a = min(a, n)
        e[:a] *= np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if b > 0:
        b = min(b, n)
        e[n - b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return e


def resample(x, rate):
    """change speed/pitch by `rate` (>1 faster)"""
    if abs(rate - 1.0) < 1e-3:
        return x
    n = int(len(x) / rate)
    t = np.arange(n) * rate
    i = np.minimum(t.astype(np.int64), len(x) - 2)
    fr = (t - i)[:, None].astype(np.float32)
    return x[i] * (1 - fr) + x[i + 1] * fr


def pan_apply(x, pan):
    """pan: scalar -1..1 or array len n (equal-power); x stereo"""
    pan = np.asarray(pan, np.float32)
    a = (pan + 1.0) * np.pi / 4.0
    m = x.mean(axis=1)
    return np.stack([m * np.cos(a), m * np.sin(a)], axis=1).astype(np.float32) * np.sqrt(2.0) * 0.9 \
        if pan.ndim else np.stack([x[:, 0] * np.cos(a) * 1.41, x[:, 1] * np.sin(a) * 1.41], axis=1)


def auto_env(n, keys, fps_t=True):
    """keys [(t_seconds_rel, dB)] -> linear gain array length n (dB-linear interpolation)"""
    if not keys:
        return np.ones(n, np.float32)
    ts = np.array([k[0] for k in keys], float)
    ds = np.array([k[1] for k in keys], float)
    t = np.arange(n) / SR
    return (10.0 ** (np.interp(t, ts, ds) / 20.0)).astype(np.float32)


def tile_loop(x, n, xfade=2.0, rng=None, start=None):
    """loop stereo x to length n with equal-power crossfades"""
    L = len(x)
    xf = int(min(xfade * SR, L // 3))
    if L >= n and start is None:
        return x[:n]
    if rng is not None and start is None:
        start = int(rng.integers(0, max(1, L // 2)))
    start = start or 0
    out = np.zeros((n + L + 2 * xf, 2), np.float32)
    pos, first = 0, True
    ramp = np.linspace(0, np.pi / 2, xf)
    fin, fout = np.sin(ramp)[:, None].astype(np.float32), np.cos(ramp)[:, None].astype(np.float32)
    s0 = start
    while pos < n:
        seg = x[s0:] if first else x
        if first:
            first = False
        ln = len(seg)
        if pos > 0:
            seg = seg.copy()
            seg[:xf] *= fin
            out[pos:pos + xf] *= 1.0  # earlier tail already faded below
        end = pos + ln
        tail = seg.copy()
        tail[-xf:] *= fout
        out[pos:end] += tail if True else seg
        pos = end - xf
    return out[:n]


# ------------------------------------------------------------------ analysis
def rms_curve(x, win=1.0):
    n = int(win * SR)
    m = x.mean(axis=1)
    k = len(m) // n
    return np.sqrt((m[:k * n].reshape(k, n) ** 2).mean(axis=1))


def onset_env(x, hop=512):
    m = x.mean(axis=1)
    f, t, S = signal.stft(m, SR, nperseg=1024, noverlap=1024 - hop)
    mag = np.log1p(np.abs(S) * 20)
    flux = np.maximum(0, np.diff(mag, axis=1)).sum(axis=0)
    return flux, SR / hop


def tempo(x):
    flux, fr = onset_env(x[: SR * 90])
    flux = flux - flux.mean()
    ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
    lo, hi = int(fr * 60 / 200), int(fr * 60 / 60)
    k = lo + int(np.argmax(ac[lo:hi]))
    bpm = 60.0 * fr / k
    return bpm


def beat_grid(x, bpm):
    """phase (s) of the beat grid that best matches onsets in the first 60 s"""
    flux, fr = onset_env(x[: SR * 60])
    per = 60.0 / bpm * fr
    best, bp = -1, 0
    for ph in np.arange(0, per, 0.5):
        idx = (ph + np.arange(0, len(flux) - per, per)).astype(int)
        idx = idx[idx < len(flux)]
        sc = flux[idx].sum()
        if sc > best:
            best, bp = sc, ph
    return bp / fr


def loudness_lufs(x):
    """integrated BS.1770 loudness of stereo float array @48k"""
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]
    a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]
    y = signal.lfilter(b1, a1, x, axis=0)
    y = signal.lfilter(b2, a2, y, axis=0)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    if len(y) < blk:
        return -70.0
    z = np.array([np.mean(y[i:i + blk] ** 2, axis=0).sum() for i in range(0, len(y) - blk, hop)])
    l = -0.691 + 10 * np.log10(z + 1e-12)
    g = l > -70
    if not g.any():
        return -70.0
    rel = -0.691 + 10 * np.log10(np.mean(z[g])) - 10
    g2 = l > rel
    return -0.691 + 10 * np.log10(np.mean(z[g2]) + 1e-12)


def true_peak_db(x):
    y = signal.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.abs(y).max() + 1e-12)


def limiter(x, ceiling_db=-1.5, look=0.005):
    """lookahead limiter: gain reduction = moving average of the running-min of the required gain"""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    c = db(ceiling_db)
    pk = np.abs(x).max(axis=1)
    g = np.minimum(1.0, c / np.maximum(pk, 1e-9)).astype(np.float32)
    w = int(look * SR)
    gr = minimum_filter1d(g, size=2 * w + 1)
    gr = uniform_filter1d(gr, size=2 * w + 1)
    return x * gr[:, None]


# ------------------------------------------------------------------ rooms (cheap convolution reverb)
# name: (decay to -60 dB in s, low-pass of the tail in Hz, pre-delay in s, seed)
ROOMS = {"cabin": (0.28, 4500, 0.003, 1), "yard": (0.85, 5000, 0.015, 2), "valley": (2.4, 3200, 0.075, 3),
         "hall": (1.6, 6500, 0.02, 4)}
_ir_cache = {}


def _ir(room):
    if room not in _ir_cache:
        dec, lpf, pre, seed = ROOMS[room]
        n = int(dec * 1.15 * SR)
        rng = np.random.default_rng(seed)
        env = np.exp(-6.9 * (np.arange(n) / SR) / dec)[:, None]
        ir = rng.standard_normal((n, 2)).astype(np.float32) * env
        ir = filt(ir, hp=160, lp=lpf)
        ir = np.concatenate([np.zeros((int(pre * SR), 2), np.float32), ir], axis=0)
        ir /= np.sqrt((ir ** 2).sum(axis=0, keepdims=True)) + 1e-9      # unit energy per channel
        _ir_cache[room] = ir.astype(np.float32)
    return _ir_cache[room]


def reverb(x, room, wet_db=-12.0):
    """dry + convolved tail (longer than x by the room's decay)"""
    ir = _ir(room)
    wet = signal.fftconvolve(x, ir, axes=0).astype(np.float32) * db(wet_db)
    out = wet
    out[:len(x)] += x
    return out


# ------------------------------------------------------------------ the mix
LEN = {1: 2160, 2: 3600, 3: 2400, 4: 2880, 5: 6000, 6: 1990}      # scene frames == film frames
START = {}
_acc = 0
for _s in range(1, 7):
    START[_s] = _acc
    _acc += LEN[_s]
TOTAL_FRAMES = _acc
# clips of the FilmCraft edit: (name, scene, first frame, last frame)  (scene-local, inclusive)
CLIPS = [("01_0001-2160", 1, 1, 2160), ("02_0001-3400", 2, 1, 3400), ("02_3400-3600", 2, 3400, 3600),
         ("03_0001-2400", 3, 1, 2400), ("04_0001-2880", 4, 1, 2880), ("05_0001-6000", 5, 1, 6000),
         ("06_0001-1500", 6, 1, 1500), ("06_1500-1990", 6, 1500, 1990)]


def gt(scene, f):
    """scene frame -> seconds on the film timeline (frame 1 of scene = its start)"""
    return (START[scene] + f - 1) / float(FPS)


class Mix:
    def __init__(self, seed=11):
        self.rng = np.random.default_rng(seed)
        self.n = int((TOTAL_FRAMES / FPS + 12) * SR)
        self.music = np.zeros((self.n, 2), np.float32)
        self.amb = np.zeros((self.n, 2), np.float32)
        self.sfx = np.zeros((self.n, 2), np.float32)
        self.duck = []            # (t0, t1, depth_db) - music only
        self.duck_amb = []        # the same for the ambience bus ("holding the breath" before a hit)
        self.used = []            # every file spec used (validator)
        self.log = []
        self._last = {}

    # ---------- helpers
    def _put(self, bus, x, t):
        i0 = int(round(t * SR))
        if i0 >= self.n or i0 + len(x) <= 0:
            return
        s0 = max(0, -i0)
        i1 = min(self.n, i0 + len(x))
        bus[max(i0, 0):i1] += x[s0:s0 + i1 - max(i0, 0)]

    def pick(self, spec):
        if isinstance(spec, (list, tuple)):
            k = tuple(spec)
            choices = [s for s in spec if s != self._last.get(k)] or list(spec)
            spec = choices[int(self.rng.integers(0, len(choices)))]
            self._last[k] = spec
        return spec

    # ---------- music
    def music_item(self, scene, spec, at=None, to=None, src_in=0.0, gain=0.0, fi=2.0, fo=3.0, auto=None,
                   ends=None, cuts=None, lufs=-20.0, hp=None, lp=None, active_end=None, from_f=None, name="", slow=None):
        x = load(spec)
        self.used.append(spec)
        if cuts:                                          # remove source intervals (s), crossfaded
            parts, pos, xf = [], 0.0, int(1.6 * SR)
            for a, b in sorted(cuts):
                parts.append((pos, a))
                pos = b
            parts.append((pos, len(x) / SR))
            out = None
            for (a, b) in parts:
                seg = x[int(a * SR):int(b * SR)].copy()
                if out is None:
                    out = seg
                else:
                    r = np.linspace(0, np.pi / 2, xf)
                    fin, fout = np.sin(r)[:, None], np.cos(r)[:, None]
                    out[-xf:] = out[-xf:] * fout + seg[:xf] * fin
                    out = np.concatenate([out, seg[xf:]], axis=0)
            x = out.astype(np.float32)
        x = x[int(src_in * SR):]
        t0 = gt(scene, at) if at is not None else None
        if ends is not None:                              # backtime: the file's (active) end lands on frame `ends`
            tail = (len(x) / SR) if active_end is None else (active_end - src_in)
            t0 = gt(scene, ends) - tail
        if from_f is not None and gt(scene, from_f) > t0:     # drop the head of the file before `from_f`
            cut = int((gt(scene, from_f) - t0) * SR)
            x = x[cut:]
            t0 = gt(scene, from_f)
        if slow:                                          # slow motion: tape-style rate dip (slows down and drops in pitch) over frames fa..fb
            fa, fb, rmin = slow
            ta, tb = gt(scene, fa) - t0, gt(scene, fb) - t0
            n_est = int(len(x) * 1.15) + SR
            tt = np.arange(n_est) / SR
            u = np.clip((tt - ta) / max(tb - ta, 1e-6), 0.0, 1.0)
            rate = 1.0 - (1.0 - rmin) * np.sin(np.pi * u) ** 2
            pos = np.concatenate([[0.0], np.cumsum(rate)[:-1]])
            k = int(np.searchsorted(pos, len(x) - 1))
            pos = pos[:k]
            xi = np.arange(len(x))
            x = np.stack([np.interp(pos, xi, x[:, c]) for c in range(x.shape[1])], axis=1).astype(np.float32)
        if to is not None:
            n = int((gt(scene, to) - t0) * SR)
            x = x[:max(n, 1)]
        if hp or lp:
            x = filt(x, hp=hp, lp=lp)
        ref = x[: min(len(x), 60 * SR)]
        g = db(lufs - loudness_lufs(ref)) * db(gain)
        x = x * g * fade_env(len(x), fi, fo)[:, None]
        if auto:
            ts = [(gt(scene, f) - t0, d) for f, d in auto]
            x = x * auto_env(len(x), ts)[:, None]
        self._put(self.music, x, t0)
        self.log.append(("music", scene, spec, round(t0, 2), round(t0 + len(x) / SR, 2)))

    # ---------- ambience (looped bed)
    def amb_item(self, scene, spec, f0, f1, gain=0.0, fi=3.0, fo=3.0, hp=None, lp=None, auto=None, rms_db=-30.0,
                 xfade=3.0, pan=0.0):
        x = load(spec)
        self.used.append(spec)
        t0, t1 = gt(scene, f0), gt(scene, f1)
        n = int((t1 - t0) * SR)
        y = tile_loop(x, n, xfade=xfade, rng=self.rng)
        if hp or lp:
            y = filt(y, hp=hp, lp=lp)
        rms = np.sqrt(np.mean(y[:: 7] ** 2)) + 1e-9
        y = y * (db(rms_db) / rms) * db(gain) * fade_env(len(y), fi, fo)[:, None]
        if pan:
            y = pan_apply(y, pan)
        if auto:
            y = y * auto_env(len(y), [(gt(scene, f) - t0, d) for f, d in auto])[:, None]
        self._put(self.amb, y, t0)
        self.log.append(("amb", scene, spec, round(t0, 2), round(t1, 2)))

    # ---------- one-shot / looped sfx
    def sfx_item(self, scene, spec, f, gain=0.0, pan=0.0, hp=None, lp=None, trim=None, ends=None, rate=1.0,
                 fi=0.004, fo=0.05, loop_to=None, sweep=None, duck=None, auto=None, norm="peak", delay=0.0,
                 vary=0.0, xfade=1.0, reverse=False, center=None, verb=None, sync=False):
        """sync=True (or a fraction 0.1-0.6): the first strong onset of the clip (after trim/rate) lands exactly on frame f
        instead of the start of the file, so a hit with a lead-in (door, voice, tap) is in sync with the picture"""
        spec = self.pick(spec)
        x = load(spec)
        self.used.append(spec)
        if trim:
            a, ln = trim
            x = x[int(a * SR): int((a + ln) * SR)]
        if vary:
            rate = rate * (1.0 + float(self.rng.uniform(-vary, vary)))
        x = resample(x, rate)
        if reverse:
            x = x[::-1]
        t0 = gt(scene, f) + delay
        if loop_to is not None:
            n = int((gt(scene, loop_to) - t0) * SR)
            x = tile_loop(x, n, xfade=xfade, rng=self.rng)
        if ends is not None:
            t0 = gt(scene, ends) - len(x) / SR
        if center is not None:
            t0 = gt(scene, center) - len(x) / SR / 2.0
        if sync:
            t0 = gt(scene, f) + delay - onset_time(x, 0.3 if sync is True else float(sync))
        if hp or lp:
            x = filt(x, hp=hp, lp=lp)
        if norm == "rms":
            ref = np.sqrt(np.mean(x[:: 5] ** 2)) + 1e-9
            x = x * (db(-24.0) / ref)
        else:
            x = x / (np.abs(x).max() + 1e-9) * 0.5
        x = x * db(gain) * fade_env(len(x), fi, fo)[:, None]
        if auto:
            x = x * auto_env(len(x), [(gt(scene, ff) - t0, d) for ff, d in auto])[:, None]
        if verb:                                          # (room, wet dB): the tail may ring on past the end of the clip
            x = reverb(x, verb[0], verb[1])
        if sweep is not None:
            pn = np.linspace(sweep[0], sweep[1], len(x))
            x = pan_apply(x, pn)
        elif pan:
            x = pan_apply(x, pan)
        self._put(self.sfx, x, t0)
        if duck:
            depth, hold = duck
            self.duck.append((t0, t0 + len(x) / SR + hold, depth))
        self.log.append(("sfx", scene, spec, round(t0, 2), round(t0 + len(x) / SR, 2)))

    def duck_window(self, scene, f0, f1, depth, amb=False):
        """music (and, with amb=True, the ambience bed too) drops by `depth` dB between the frames"""
        self.duck.append((gt(scene, f0), gt(scene, f1), depth))
        if amb:
            self.duck_amb.append((gt(scene, f0), gt(scene, f1), depth))

    # ---------- render
    def duck_env(self, items=None):
        items = self.duck if items is None else items
        rate = 200
        m = int(self.n / SR * rate) + 2
        d = np.zeros(m)
        for t0, t1, depth in items:
            a, b = int(max(t0, 0) * rate), int(t1 * rate)
            d[a:b] = np.minimum(d[a:b], depth)
        from scipy.ndimage import uniform_filter1d
        d = uniform_filter1d(d, size=int(0.45 * rate), mode="nearest")
        return np.interp(np.arange(self.n) / SR, np.arange(m) / rate, d)

    def render(self, target_lufs=-16.0, ceiling=-1.5, sfx_trim=4.0, amb_trim=0.0):
        de = (10.0 ** (self.duck_env() / 20.0)).astype(np.float32)
        music = self.music * de[:, None]
        n_end = int(TOTAL_FRAMES / FPS * SR)
        sfxb = self.sfx * db(sfx_trim)
        ambb = self.amb * db(amb_trim)
        if self.duck_amb:
            ambb = ambb * (10.0 ** (self.duck_env(self.duck_amb) / 20.0)).astype(np.float32)[:, None]
        mix = (music + ambb + sfxb)[:n_end]
        lu = loudness_lufs(mix)
        g = db(target_lufs - lu)
        mix = mix * g
        out = limiter(mix, ceiling)
        tp = true_peak_db(out)
        if tp > -1.0:
            out = out * db(-1.0 - tp)
        self.master_gain = g
        self.final = out.astype(np.float32)
        self.stems = {"music": music[:n_end] * g, "amb": ambb[:n_end] * g, "sfx": sfxb[:n_end] * g}
        return lu, loudness_lufs(self.final), true_peak_db(self.final)

    def slice(self, arr, scene, f0, f1):
        a = int(round((START[scene] + f0 - 1) / FPS * SR))
        n = int(round((f1 - f0 + 1) / FPS * SR))
        return arr[a:a + n]
