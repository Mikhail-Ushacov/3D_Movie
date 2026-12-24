"""Ground-following animation for people / vehicles on snow (skiers, boarders, sledders, groomers).
Path = list of (x, y); motion is arc-length parameterised, so speed is exact and nothing slides sideways."""
import math
from mathutils import Vector, Euler
from core.compat import kf_obj, set_key_interp


def _cr(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


def sample_path(pts, step=0.02):
    """Catmull-Rom through pts -> dense list of Vector(x, y, 0) with cumulative length list."""
    P = [Vector((p[0], p[1], 0.0)) for p in pts]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        n = max(4, int((P[i + 1] - P[i]).length / step))
        for k in range(n):
            out.append(_cr(P[i - 1], P[i], P[i + 1], P[i + 2], k / n))
    out.append(P[-2].copy())
    cum = [0.0]
    for a, b in zip(out[:-1], out[1:]):
        cum.append(cum[-1] + (b - a).length)
    return out, cum


def _at(path, cum, s):
    s = max(0.0, min(cum[-1], s))
    lo, hi = 0, len(cum) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if cum[m] <= s:
            lo = m
        else:
            hi = m
    seg = cum[hi] - cum[lo]
    u = 0.0 if seg < 1e-9 else (s - cum[lo]) / seg
    return path[lo].lerp(path[hi], u), (path[hi] - path[lo]).normalized() if seg > 1e-9 else Vector((0, -1, 0))


def launch_ease(a=0.12):
    """accelerate over the first fraction `a` of the time, then constant speed."""
    k = 1.0 - a / 2.0
    return lambda t: (t * t / (2 * a) if t < a else t - a / 2.0) / k


def ease(t, mode):
    t = max(0.0, min(1.0, t))
    if callable(mode):
        return mode(t)
    if mode == 'in':
        return t * t
    if mode == 'out':
        return 1 - (1 - t) ** 2
    if mode == 'inout':
        return t * t * (3 - 2 * t)
    return t


def _smooth(vals, k):
    """Moving average (window 2k+1, edges clamped)."""
    n = len(vals)
    if k <= 0 or n < 3:
        return list(vals)
    out = []
    pre = [0.0]
    for v in vals:
        pre.append(pre[-1] + v)
    for i in range(n):
        a, b = max(0, i - k), min(n - 1, i + k)
        out.append((pre[b + 1] - pre[a]) / (b - a + 1))
    return out


def animate_rider(root, ground, pts, f0, f1, ease_mode='lin', lift=0.0, carve=0.45, pitch_gain=1.0, step=2,
                  air=None, hide_outside=True, extra_pitch=0.0, sit_tilt=0.0, s_fn=None, poses=None, yaw_off=0.0, anchors=None,
                  smooth=7, air_dense=False, clear=None, roll_pts=None, soft=0.0):
    """soft > 0: the keyed rotation is low-passed (sigma in frames) and the roll is held over the lip of a jump, where one runner
    is already past the edge and the measured ground under it is meaningless (the sled twitched by 10-30 degrees there)."""
    set_key_interp('BEZIER')
    path, cum = sample_path(pts)
    L = cum[-1]
    sc0 = root.scale[0]
    f0, f1 = int(f0), int(f1)
    air = air or []
    fr = list(range(f0, f1 + 1))

    def S(f):
        return s_fn(f) if s_fn else ease((f - f0) / max(1, f1 - f0), ease_mode) * L
    LA = 0.28                                              # look-around distance for heading / slope
    P, H, PI, Z = [], [], [], []
    prev_h = None
    for f in fr:
        s = S(f)
        p, _ = _at(path, cum, s)
        a, _ = _at(path, cum, max(0.0, s - LA))
        b, _ = _at(path, cum, min(L, s + LA))
        d = b - a
        h = math.atan2(d.x, -d.y) if (d.x * d.x + d.y * d.y) > 1e-10 else (prev_h if prev_h is not None else 0.0)
        if prev_h is not None:
            while h - prev_h > math.pi:
                h -= 2 * math.pi
            while h - prev_h < -math.pi:
                h += 2 * math.pi
        prev_h = h
        za, zb = ground.z(a.x, a.y, default=0.0), ground.z(b.x, b.y, default=0.0)
        slope = (zb - za) / max(1e-4, math.hypot(d.x, d.y))
        P.append(p)
        H.append(h)
        PI.append(-math.atan(slope) * pitch_gain + extra_pitch)
        Z.append(ground.z(p.x, p.y, default=0.0))
    Hs = _smooth(H, smooth)
    PIs = _smooth(PI, smooth)
    Zs = _smooth(Z, 3)
    rate = [0.0] + [Hs[i] - Hs[i - 1] for i in range(1, len(Hs))]
    bank = _smooth([max(-carve, min(carve, -r * 9.0)) for r in rate], smooth)
    for a in air:
        if not a.get('hermite'):
            continue
        i0 = min(len(P) - 2, max(3, a['f0'] - f0))
        i1 = min(len(P) - 1, max(i0 + 1, a['f1'] - f0))

        def _sl(i):
            ia, ib = max(0, i - 3), min(len(P) - 1, i + 3)
            return (Z[ib] - Z[ia]) / max(1e-4, math.hypot(P[ib].x - P[ia].x, P[ib].y - P[ia].y))
        Lf = sum(math.hypot(P[k + 1].x - P[k].x, P[k + 1].y - P[k].y) for k in range(i0, i1))
        a['H'] = dict(z0=Z[i0], z1=Z[i1], m0=_sl(i0) * Lf, m1=_sl(i1) * Lf, L=max(Lf, 1e-3))
    for a in air:
        if not a.get('ball'):
            continue
        i0 = min(len(P) - 2, max(5, a['f0'] - f0))
        if not a.get('exact'):
            lo_ = max(4, i0 - 8)
            i0 = max(range(lo_, min(len(P) - 2, i0 + 5)), key=lambda i: Z[i])
        a['f0'] = fr[i0]
        i1 = min(len(P) - 1, max(i0 + 2, a['f1'] - f0))
        dist = lambda i, j: math.hypot(P[j].x - P[i].x, P[j].y - P[i].y)
        vh = dist(i0 - 3, i0) / 3.0
        z0 = Z[i0]
        vz = (Z[i0] - Z[i0 - 3]) / 3.0
        T = float(i1 - i0)
        g = 2.0 * (z0 + vz * T - Z[i1]) / (T * T)
        if a.get('apex') is not None:
            # the arc is set by its apex height above the take-off point (not by the slope before it): solve the parabola
            # z(T) = Z[i1] and peak = apex, with peak = vz^2 / (2g)
            D = Z[i1] - z0
            Hh = max(a['apex'], D + 0.01, 0.01)
            g = 2.0 * ((2.0 * Hh - D) + 2.0 * math.sqrt(Hh * (Hh - D))) / (T * T)
            vz = D / T + g * T / 2.0
        ib0 = max(0, i0 - 3)
        sb0 = (Z[i0] - Z[ib0]) / max(1e-4, dist(ib0, i0))
        a['B'] = dict(rx_lip=-math.atan(sb0) * pitch_gain + extra_pitch, i0=i0, i1=i1, T=T, z0=z0, vz=vz, g=g, vh=max(vh, 1e-5), rx0=-math.atan2(vz, max(vh, 1e-5)) * pitch_gain + extra_pitch, rx1=PIs[i1])
        print("[ballistic] lip f%d -> land f%d: launch angle %.1f deg, climb %.4f/f, peak above lip %.3f, g=%.5f" % (
            a['f0'], a['f1'], math.degrees(math.atan2(vz, max(vh, 1e-5))), vz, vz * vz / (2 * max(g, 1e-6)), g))
    keys = list(range(0, len(fr), step))
    if keys[-1] != len(fr) - 1:
        keys.append(len(fr) - 1)
    if air:
        ks = set(keys)
        for a in air:
            for ff in range(a['f0'] - 4, a['f1'] + 9):
                if f0 <= ff <= f1:
                    ks.add(ff - f0)
        keys = sorted(ks)
    if air_dense:
        keys = sorted(set(keys) | {i for i, f_ in enumerate(fr) if any(a['f0'] - 2 <= f_ <= a['f1'] + 2 for a in air)})
    rows, ry_hold = [], 0.0
    for i in keys:
        f = fr[i]
        p = P[i]
        zz = Zs[i] + lift
        for a in air:
            if a.get('ball') and a['f0'] - 8 <= f <= a['f1'] + 14:
                zz = Z[i] + lift
        rx, ry, rz = PIs[i], bank[i], Hs[i] + yaw_off
        for a in air:
            if a.get('ball') and a['B']['i0'] - 48 <= i < a['B']['i0']:
                ib = max(0, i - 3)
                sb = (Z[i] - Z[ib]) / max(1e-4, math.hypot(P[i].x - P[ib].x, P[i].y - P[ib].y))
                wb = (i - (a['B']['i0'] - 48)) / 10.0
                wb = min(1.0, wb)
                wb = wb * wb * (3 - 2 * wb)
                rx = PIs[i] * (1 - wb) + (-math.atan(sb) * pitch_gain + extra_pitch) * wb
        for a in air:
            if a.get('ball') and a['f0'] <= f <= a['f1']:
                B = a['B']
                tau = float(f - a['f0'])
                u = tau / float(max(1, a['f1'] - a['f0']))
                zb = B['z0'] + B['vz'] * tau - 0.5 * B['g'] * tau * tau
                if a.get('apex') is not None:
                    wz = _ballistic_blend(tau, B['T'])
                    zz = max(zz, zz * (1.0 - wz) + (zb + lift) * wz)
                else:
                    zz = max(zz, zb + lift) if tau > 0 else zz
                w_ = u * u * (3 - 2 * u)
                rx = B['rx0'] * (1 - w_) + B['rx1'] * w_ + 0.0
                if a.get('apex') is not None:
                    wl = min(1.0, tau / 6.0)
                    wl = wl * wl * (3 - 2 * wl)
                    rx = B['rx_lip'] * (1 - wl) + rx * wl
                e = ease(u, 'inout')
                rx += 2 * math.pi * a.get('flip', 0.0) * e
                rz += 2 * math.pi * a.get('spin', 0.0) * e
                rz += a.get('yaw_swing', 0.0) * math.sin(math.pi * u)
                ry += 2 * math.pi * a.get('roll', 0.0) * e
                if a.get('pitch'):
                    rx += a['pitch'] * math.sin(math.pi * u)
                a['_rx_last'] = rx
            elif a.get('ball') and a['f1'] < f <= a['f1'] + 8 and '_rx_last' in a:
                w = (f - a['f1']) / 8.0
                w = w * w * (3 - 2 * w)
                rx += ((a['_rx_last'] - rx + math.pi) % (2 * math.pi) - math.pi) * (1 - w)
            elif a['f0'] <= f <= a['f1'] and a.get('hermite'):
                H = a['H']
                u = (f - a['f0']) / float(max(1, a['f1'] - a['f0']))
                h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
                bump = a.get('h', 0.0) * math.sin(math.pi * u) ** 2
                zb = h00 * H['z0'] + h10 * H['m0'] + h01 * H['z1'] + h11 * H['m1'] + bump
                dz = ((6 * u ** 2 - 6 * u) * H['z0'] + (3 * u ** 2 - 4 * u + 1) * H['m0'] + (-6 * u ** 2 + 6 * u) * H['z1']
                      + (3 * u ** 2 - 2 * u) * H['m1'] + a.get('h', 0.0) * math.pi * math.sin(2 * math.pi * u))
                zz = max(zz, zb + lift)
                rx = -math.atan(dz / H['L']) * pitch_gain + extra_pitch
                e = ease(u, 'inout')
                rx += 2 * math.pi * a.get('flip', 0.0) * e
                rz += 2 * math.pi * a.get('spin', 0.0) * e
                ry += 2 * math.pi * a.get('roll', 0.0) * e
                if a.get('pitch'):
                    rx += a['pitch'] * math.sin(math.pi * u)
            elif a['f0'] <= f <= a['f1']:
                if 'z0' not in a:                       # ballistic arc from the lip height to the landing height
                    pa = P[min(len(P) - 1, max(0, a['f0'] - f0))]
                    pb = P[min(len(P) - 1, max(0, a['f1'] - f0))]
                    a['z0'] = ground.z(pa.x, pa.y, default=0.0)
                    a['z1'] = ground.z(pb.x, pb.y, default=0.0)
                u = (f - a['f0']) / max(1, a['f1'] - a['f0'])
                zb = a['z0'] + (a['z1'] - a['z0']) * u + a.get('h', 0.0) * 4 * u * (1 - u)
                zz = max(zz, zb + lift)
                if a.get('rot'):
                    u0, u1 = a['rot']
                    e = ease((u - u0) / max(1e-6, u1 - u0), 'inout')
                else:
                    e = ease(u, 'inout')
                rx += 2 * math.pi * a.get('flip', 0.0) * e
                rz += 2 * math.pi * a.get('spin', 0.0) * e
                ry += 2 * math.pi * a.get('roll', 0.0) * e
                if a.get('pitch'):
                    rx += a['pitch'] * math.sin(math.pi * u)
        near_lip = soft > 0 and any(a['f0'] - 7 <= f < a['f0'] for a in air)
        if roll_pts and not near_lip and not any(a['f0'] <= f <= a['f1'] for a in air):
            for _ in range(2):
                R = Euler((rx, ry, rz), 'XYZ').to_matrix()
                wl, wr = R @ Vector(roll_pts[0]), R @ Vector(roll_pts[1])
                gl = ground.z(p.x + wl.x, p.y + wl.y, default=None)
                gr = ground.z(p.x + wr.x, p.y + wr.y, default=None)
                if gl is None or gr is None:
                    break
                diff = (zz + wl.z - gl) - (zz + wr.z - gr)
                if abs(diff) > 0.03:
                    break
                ry -= diff / 0.09
        if soft > 0:
            fly = next((a for a in air if a['f0'] <= f <= a['f1']), None)
            if near_lip:
                ry = ry_hold
            elif fly is not None:
                wr_ = min(1.0, (f - fly['f0']) / 14.0)
                ry = ry_hold + (ry - ry_hold) * wr_ * wr_ * (3 - 2 * wr_)
            else:
                ry_hold = ry
        rows.append([f, p, zz, rx, ry, rz])
    if soft > 0:
        fs = [r[0] for r in rows]
        cols = [[r[k] for r in rows] for k in (3, 4, 5)]
        n = len(rows)
        for i in range(n):
            a_, b_ = i, i
            while a_ > 0 and fs[i] - fs[a_ - 1] <= 3 * soft:
                a_ -= 1
            while b_ < n - 1 and fs[b_ + 1] - fs[i] <= 3 * soft:
                b_ += 1
            # (weight = gaussian * the span of frames a key stands for: the keys are denser around the jumps)
            ws = [math.exp(-0.5 * ((fs[j] - fs[i]) / soft) ** 2) * (fs[min(n - 1, j + 1)] - fs[max(0, j - 1)]) for j in range(a_, b_ + 1)]
            for k in range(3):
                rows[i][3 + k] = sum(w * cols[k][j] for w, j in zip(ws, range(a_, b_ + 1))) / sum(ws)
    for f, p, zz, rx, ry, rz in rows:
        if clear:
            R = Euler((rx, ry, rz), 'XYZ').to_matrix()
            need = 0.0
            for cp in clear:
                w = R @ Vector(cp)
                g = ground.z(p.x + w.x, p.y + w.y, default=None)
                if g is not None:
                    need = max(need, g - (zz + w.z) + 0.0008)
            zz += need
        kf_obj(root, f, loc=(p.x, p.y, zz), rot=(rx, ry, rz))
        if poses is not None:
            poses[f] = ((p.x, p.y, zz), (rx, ry, rz))
    if hide_outside:
        kf_obj(root, f0 - 1, scale=(0.0001,) * 3)
        kf_obj(root, f0, scale=(sc0,) * 3)
        kf_obj(root, f1, scale=(sc0,) * 3)
        kf_obj(root, f1 + 1, scale=(0.0001,) * 3)
    return L


def _ballistic_blend(tau, T, n=6):
    """Weight of the ballistic arc: full from the take-off point (the rider leaves the lip, it does not sink with the falling
    ground), eased out over the last n frames before landing so the touch-down meets the snow without a kink."""
    s_ = lambda x: x * x * (3.0 - 2.0 * x)
    return s_(max(0.0, min(1.0, (T - tau) / float(n))))


def person_ride_pose(person, f0, f1, kind='ski', seed=0, step=6):
    """Arm swing / tuck while riding (arms forward-down with gentle pumping)."""
    import random
    rnd = random.Random(seed)
    ph = rnd.uniform(0, 6)
    for f in range(f0, f1 + 1, step):
        sec = f / 24.0
        if kind == 'sled':
            kf_obj(person["arm_L"], f, rot=(-0.9 + 0.1 * math.sin(sec * 3 + ph), 0.0, 0.5))
            kf_obj(person["arm_R"], f, rot=(-0.9 + 0.1 * math.sin(sec * 3 + ph + 1), 0.0, -0.5))
        elif kind == 'board':
            kf_obj(person["arm_L"], f, rot=(0.0, 0.0, 1.0 + 0.25 * math.sin(sec * 2.2 + ph)))
            kf_obj(person["arm_R"], f, rot=(0.0, 0.0, -1.0 - 0.25 * math.sin(sec * 2.2 + ph)))
        else:
            kf_obj(person["arm_L"], f, rot=(-0.55 + 0.35 * math.sin(sec * 3.2 + ph), 0.0, 0.25))
            kf_obj(person["arm_R"], f, rot=(-0.55 - 0.35 * math.sin(sec * 3.2 + ph), 0.0, -0.25))


class RiderPath:
    """Path + time mapping, so scenes (cameras!) can ask where a rider is at a given frame."""

    def __init__(self, pts, f0, f1, ease_mode='lin', s_fn=None):
        self.path, self.cum = sample_path(pts)
        self.L = self.cum[-1]
        self.f0, self.f1, self.mode, self.s_fn = f0, f1, ease_mode, s_fn

    def s_at(self, f):
        if self.s_fn:
            return self.s_fn(f)
        return ease((f - self.f0) / max(1, self.f1 - self.f0), self.mode) * self.L

    def pos(self, f):
        return _at(self.path, self.cum, self.s_at(f))[0]

    def dir(self, f):
        return _at(self.path, self.cum, self.s_at(f))[1]

    def frame_of_s(self, s):
        lo, hi = float(self.f0), float(self.f1)
        for _ in range(40):
            m = (lo + hi) / 2
            if self.s_at(m) < s:
                lo = m
            else:
                hi = m
        return int(round((lo + hi) / 2))


def make_speed_fn(f_start, f_end, total_len, v_fn, push=None):
    """Integrate a speed profile into a distance function.  v_fn(frac_s) -> relative speed (any units, >0).
    `push` = (f_push_end, v_push_bu_per_frame): constant slow start (pushed by hand) before the free run.
    The free run is scaled so that the whole path is covered exactly at f_end.  Returns s_fn(frame)."""
    s0, f0 = 0.0, f_start
    if push:
        f_pe, vp = push
        s0 = vp * (f_pe - f_start)
        f0 = f_pe
    n = max(1, int(f_end - f0))
    # distance-domain integration: dt = ds / v
    N = 2000
    ds = (total_len - s0) / N
    t_acc = [0.0]
    for i in range(N):
        sf = (s0 + (i + 0.5) * ds) / total_len
        t_acc.append(t_acc[-1] + ds / max(1e-4, v_fn(sf)))
    k = (f_end - f0) / t_acc[-1]
    frames = [f0 + t * k for t in t_acc]

    def s_fn(f):
        if f <= f_start:
            return 0.0
        if push and f < push[0]:
            return push[1] * (f - f_start)
        if f >= f_end:
            return total_len
        lo, hi = 0, N
        while hi - lo > 1:
            m = (lo + hi) // 2
            if frames[m] <= f:
                lo = m
            else:
                hi = m
        u = (f - frames[lo]) / max(1e-9, frames[hi] - frames[lo])
        return s0 + (lo + u) * ds
    return s_fn


def anchors_fn(anchors, smooth=30):
    """anchors = [(frame, distance)] (non-decreasing) -> smooth s_fn(frame) (moving-average of the piecewise-linear curve)."""
    import numpy as np
    fr = np.array([a[0] for a in anchors], dtype=float)
    ss = np.array([a[1] for a in anchors], dtype=float)
    f_lo, f_hi = int(fr[0]) - smooth, int(fr[-1]) + smooth
    grid = np.arange(f_lo, f_hi + 1, dtype=float)
    base = np.interp(grid, fr, ss)
    k = max(1, int(smooth))
    ker = np.ones(2 * k + 1) / (2 * k + 1)
    sm = np.convolve(np.pad(base, (k, k), mode='edge'), ker, mode='valid')

    def fn(f):
        return float(np.interp(f, grid, sm))
    return fn


def offset_polyline(pts, d):
    """Shift an (x, y) polyline sideways by d (positive = to the right of travel)."""
    out = []
    n = len(pts)
    for i, p in enumerate(pts):
        a = pts[max(0, i - 1)]
        b = pts[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        out.append((p[0] + dy / ln * d, p[1] - dx / ln * d))
    return out
