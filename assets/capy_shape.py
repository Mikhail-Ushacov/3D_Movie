"""Pure-numpy capybara geometry (no bpy): anatomical signed-distance shapes -> surface-nets mesh, fur zones,
groomed hair-flow directions and bone weights.

Units: millimetres in the shape code (`SCALE` converts to the film's metres).  The animal faces -Y, origin on the
ground under the body, Z up.  Proportions were measured from photographs of adult Hydrochoerus hydrochaeris
(tools/capy_overlay.py draws the model's side silhouette over the reference photos): high rounded rump, deep barrel
with a low belly, short straight forelegs, a big deep head with a long blunt muzzle, small almond eyes and small
rounded cupped ears high on the back of the skull, nostrils on top of the muzzle tip.

Poses: 'stand', 'sit' (dog-sit, forelegs straight), 'loaf' (lying on the belly, head up), 'bath' (sitting in water).
"""
import math
import numpy as np

SCALE = 0.60e-3          # model mm -> metres

F32 = np.float32


# ------------------------------------------------------------------ SDF primitives (points are (N,3) float32)
def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - 0.25 * h * h * k


def smax(a, b, k):
    return -smin(-a, -b, k)


def ell(p, c, r):
    c = np.asarray(c, F32)
    r = np.asarray(r, F32)
    q = (p - c) / r
    k0 = np.sqrt((q * q).sum(1)) + 1e-9
    k1 = np.sqrt(((q / r) ** 2).sum(1)) + 1e-9
    return k0 * (k0 - 1.0) / k1


def rcone(p, a, b, ra, rb):
    """Capsule with linearly varying radius (distance-to-segment approximation)."""
    a = np.asarray(a, F32)
    b = np.asarray(b, F32)
    ab = b - a
    t = np.clip(((p - a) @ ab) / (float(ab @ ab) + 1e-9), 0.0, 1.0)
    d = np.sqrt(((p - (a + t[:, None] * ab)) ** 2).sum(1))
    return d - (ra + (rb - ra) * t)


def rbox(p, c, h, r):
    q = np.abs(p - np.asarray(c, F32)) - np.asarray(h, F32) + r
    return np.sqrt((np.maximum(q, 0.0) ** 2).sum(1)) + np.minimum(q.max(1), 0.0) - r


def _rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], F32)


class Frame:
    """Local frame (used for the head): origin `o`, nose pitched up by `pitch` (radians)."""

    def __init__(self, o, pitch=0.0, s=None):
        self.o = np.asarray(o, F32)
        self.R = _rot_x(-pitch)              # local -> world  (local -Y is the nose direction)
        self.s = float(HEAD_S if s is None else s)   # uniform scale: local mm * s = world mm

    def to_local(self, p):
        return (p - self.o) @ self.R / self.s

    def to_world(self, q):
        return (np.asarray(q, F32) * self.s) @ self.R.T + self.o


# ------------------------------------------------------------------ the head, local frame (origin = cranium centre)
HEAD_S = 1.18                      # capybara heads are big: about a third of the body length
EYE_L = (11.6, -5.5, 3.6)          # almond eye centre (left side, +X)
EAR_L = (9.4, 8.0, 12.2)
NOSTRIL_L = (3.5, -24.0, 4.6)


def head_sdf(q):
    cran = smin(rbox(q, (0, 0.5, -0.5), (11.6, 15.0, 13.0), 7.5), ell(q, (0, 0, 0), (12.0, 16.0, 13.8)), 3.0)   # flat broad forehead
    muz = rbox(q, (0, -15.5, -4.8), (9.0, 10.0, 10.8), 5.0)          # long, deep, square blunt muzzle (straight top line)
    d = smin(cran, muz, 9.0)
    for s in (-1, 1):
        d = smin(d, ell(q, (s * 8.4, -5.0, -11.5), (7.6, 12.5, 8.2)), 6.0)          # big masseter cheeks / jaw
        d = smin(d, ell(q, (s * 8.4, -6.0, 6.6), (3.6, 6.5, 2.2)), 2.5)           # brow over the eye
        d = smax(d, -rcone(q, (s * 8.0, -27.0, -12.6), (s * 9.4, -13.0, -14.0), 0.55, 0.45), 0.8)   # mouth line
    d = smin(d, ell(q, (0, -24.0, -0.5), (7.8, 2.0, 6.0)), 3.0)                  # slightly full rhinarium front
    for s in (-1, 1):                                                            # nostril slits on top
        d = smax(d, -ell(q, (s * NOSTRIL_L[0], NOSTRIL_L[1], NOSTRIL_L[2]), (0.65, 1.7, 1.1)), 0.4)
    return d


def ears_sdf(q):
    out = None
    for s in (-1, 1):
        c = np.array([s * EAR_L[0], EAR_L[1], EAR_L[2]], F32)
        e = ell(q, c, (1.3, 3.7, 3.4))
        cup = ell(q, c + np.array([s * 1.0, -1.0, 0.8], F32), (0.85, 2.7, 2.5))      # cupped, forward-facing opening
        e = smax(e, -cup, 0.6)
        out = e if out is None else np.minimum(out, e)
    return out


def eye_centres(frame, embed=0.5):
    """Eye centres on the head surface (marched out along local X), sunk `embed` mm into the skin."""
    out = []
    for s in (1, -1):
        q = np.array([[s * 6.0, EYE_L[1], EYE_L[2]]], F32)
        for _ in range(200):
            if head_sdf(q)[0] > 0:
                break
            q[0, 0] += s * 0.05
        q[0, 0] -= s * embed
        out.append(frame.to_world(q)[0])
    return out


# ------------------------------------------------------------------ poses
def _foot(p, c, n_toes, toe_len=1.4, toe_dir=-1.0):
    """Foot pad + webbed toes (the dark hoof-like nails come from the zone colour)."""
    x, y, z = c
    d = ell(p, (x, y, z), (4.4, 6.0, 2.5))
    for k in range(n_toes):
        dx = (k - (n_toes - 1) / 2.0) * 2.4
        d = smin(d, ell(p, (x + dx, y + toe_dir * 5.6, 1.5), (1.25, toe_len, 1.45)), 1.2)
    return d


def _pose_stand():
    head = Frame((0, -43.0, 73.0), pitch=-0.06)
    pivot = np.array([0, -24.0, 63.0], F32)

    def body(p):
        d = ell(p, (0, 10, 50), (24.5, 31, 31))                                   # barrel (deep, low belly)
        d = smin(d, ell(p, (0, 42, 48), (24.5, 27, 34)), 14)                      # high rounded rump
        d = smin(d, ell(p, (0, -17, 52), (21, 21, 24)), 12)                       # chest / shoulders
        d = smin(d, rcone(p, (0, -22, 59), (0, -36, 65), 19.5, 15.5), 9)           # short thick neck
        return d

    def legs(p):
        d = None
        for s in (-1, 1):
            fl = rcone(p, (s * 14.5, -11, 37), (s * 13.5, -9, 17), 7.6, 5.6)      # upper foreleg
            fl = smin(fl, rcone(p, (s * 13.5, -9, 17), (s * 12.5, -9, 3.0), 5.4, 3.7), 2.5)
            fl = smin(fl, _foot(p, (s * 12.5, -10.5, 2.4), 4), 2.0)
            hl = ell(p, (s * 16.5, 40, 33), (10.5, 20, 23))                         # thigh (inside the rump)
            hl = smin(hl, rcone(p, (s * 16.0, 49, 23), (s * 15.0, 52, 4.0), 6.8, 4.2), 4)
            hl = smin(hl, _foot(p, (s * 14.8, 46.5, 2.4), 3, 1.8, 1.0), 2.0)
            d = fl if d is None else np.minimum(d, fl)
            d = np.minimum(d, hl)
        return d
    return dict(head=head, pivot=pivot, body=body, legs=legs,
                front_legs=[((s * 14.5, -11, 37), (s * 12.5, -9, 2)) for s in (1, -1)],
                hind_legs=[((s * 16.5, 40, 33), (s * 15.0, 50, 2)) for s in (1, -1)])


def _pose_sit():
    """Dog-sit (reference photo 2): forelegs straight, chest up, haunches and folded hind legs on the ground."""
    head = Frame((0, -22.0, 88.0), pitch=math.radians(2))
    pivot = np.array([0, -10.0, 75.0], F32)

    def body(p):
        d = rcone(p, (0, 24, 30), (0, -6, 64), 29, 21.5)                           # barrel, ~50 deg up
        d = smin(d, ell(p, (0, 22, 25), (27, 30, 25)), 14)                         # haunches on the ground
        d = smin(d, ell(p, (0, -6, 58), (21.5, 20, 22)), 10)                       # chest
        d = smin(d, rcone(p, (0, -6, 68), (0, -16, 80), 19.0, 15.5), 8)            # neck
        return d

    def legs(p):
        d = None
        for s in (-1, 1):
            fl = rcone(p, (s * 14.5, -10, 50), (s * 13.5, -15, 18), 7.6, 5.4)
            fl = smin(fl, rcone(p, (s * 13.5, -15, 18), (s * 12.8, -17, 3.0), 5.2, 3.7), 2.5)
            fl = smin(fl, _foot(p, (s * 12.8, -18.5, 2.4), 4), 2.0)
            hl = ell(p, (s * 21, 24, 24), (11, 21, 19))                              # thigh on the side of the haunch
            hl = smin(hl, rcone(p, (s * 21, 38, 9), (s * 18, 14, 4.5), 7.0, 4.6), 4)  # shin flat on the ground
            hl = smin(hl, _foot(p, (s * 17.5, 9.0, 2.4), 3, 1.8, 1.0), 2.0)
            d = fl if d is None else np.minimum(d, fl)
            d = np.minimum(d, hl)
        return d
    return dict(head=head, pivot=pivot, body=body, legs=legs,
                front_legs=[((s * 14.5, -10, 50), (s * 12.8, -17, 2)) for s in (1, -1)],
                hind_legs=[((s * 21, 24, 24), (s * 17.5, 9, 2)) for s in (1, -1)])


def _pose_loaf():
    """Resting on the belly with the head held up (reference photo 3)."""
    head = Frame((0, -42.5, 51.5), pitch=math.radians(1))
    pivot = np.array([0, -22.0, 42.0], F32)

    def body(p):
        d = ell(p, (0, 10, 30), (25.5, 32, 29))
        d = smin(d, ell(p, (0, 40, 29), (26, 26, 28.5)), 14)
        d = smin(d, ell(p, (0, -16, 33), (22, 21, 24)), 12)
        d = smin(d, rcone(p, (0, -20, 40), (0, -35, 46), 19.5, 15.5), 9)
        return d

    def legs(p):
        d = None
        for s in (-1, 1):
            fl = rcone(p, (s * 13, -18, 14), (s * 12, -27, 3.0), 6.5, 4.0)              # forearm folded forward
            fl = smin(fl, _foot(p, (s * 12, -29, 2.4), 4), 2.0)
            hl = ell(p, (s * 21, 38, 12), (9, 15, 10))
            hl = smin(hl, _foot(p, (s * 19, 24, 2.4), 3, 1.8, 1.0), 2.5)
            d = fl if d is None else np.minimum(d, fl)
            d = np.minimum(d, hl)
        return d
    return dict(head=head, pivot=pivot, body=body, legs=legs,
                front_legs=[((s * 13, -18, 14), (s * 12, -29, 2)) for s in (1, -1)],
                hind_legs=[((s * 21, 38, 12), (s * 19, 24, 2)) for s in (1, -1)])


def _pose_bath():
    """Sitting in the hot spring up to the shoulders: low body, neck up, head clear of the water."""
    head = Frame((0, -40.0, 61.5), pitch=math.radians(4))
    pivot = np.array([0, -20.0, 50.0], F32)

    def body(p):
        d = ell(p, (0, 10, 30), (25.5, 32, 29))
        d = smin(d, ell(p, (0, 40, 27), (26, 26, 27)), 14)
        d = smin(d, ell(p, (0, -15, 37), (22, 21, 26)), 12)
        d = smin(d, rcone(p, (0, -18, 45), (0, -33, 56), 19.5, 15.5), 9)
        return d

    def legs(p):
        d = None
        for s in (-1, 1):
            fl = rcone(p, (s * 13, -16, 16), (s * 12, -20, 3.0), 6.5, 4.0)
            fl = smin(fl, _foot(p, (s * 12, -22, 2.4), 4), 2.0)
            d = fl if d is None else np.minimum(d, fl)
        return d
    return dict(head=head, pivot=pivot, body=body, legs=legs,
                front_legs=[((s * 13, -16, 16), (s * 12, -22, 2)) for s in (1, -1)],
                hind_legs=[((s * 21, 38, 12), (s * 19, 30, 2)) for s in (1, -1)])


POSES = {"stand": _pose_stand, "sit": _pose_sit, "loaf": _pose_loaf, "bath": _pose_bath}


class Shape:
    def __init__(self, pose):
        P = POSES[pose]()
        self.pose = pose
        self.head = P["head"]
        self.pivot = P["pivot"]
        self._body, self._legs = P["body"], P["legs"]
        self.front_legs, self.hind_legs = P["front_legs"], P["hind_legs"]

    def d_head(self, p):
        return head_sdf(self.head.to_local(p)) * self.head.s

    def d_ears(self, p):
        return ears_sdf(self.head.to_local(p)) * self.head.s

    def d_torso(self, p):
        return self._body(p)

    def d_legs(self, p):
        return self._legs(p)

    def d_all(self, p):
        d = smin(self._body(p), self.d_head(p), 8.0)
        d = smin(d, self._legs(p), 4.0)
        d = smin(d, self.d_ears(p), 1.6)
        return smax(d, -p[:, 2] + 0.4, 1.2)

    def eye_centres(self, embed=0.4):
        """Eye centres on the final surface (marched out along the head's local X), sunk `embed` mm into it."""
        out = []
        for s in (1, -1):
            p = self.head.to_world(np.array([[s * 6.0, EYE_L[1], EYE_L[2]]], F32))
            ax = (self.head.to_world(np.array([[s * 1.0, 0, 0]], F32)) - self.head.o)[0]
            for _ in range(300):
                if self.d_all(p)[0] > 0:
                    break
                p = p + ax * 0.05
            out.append((p - ax * embed)[0])
        return out

    def bounds(self):
        return np.array([-40, -80, 0.0]), np.array([40, 80, 112.0])


# ------------------------------------------------------------------ surface nets
_CORN = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1]])
_EDGES = np.array([[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]])


def _eval_grid(fn, lo, hi, h):
    xs = np.arange(lo[0], hi[0] + h, h, dtype=F32)
    ys = np.arange(lo[1], hi[1] + h, h, dtype=F32)
    zs = np.arange(lo[2], hi[2] + h, h, dtype=F32)
    nx, ny, nz = len(xs), len(ys), len(zs)
    F = np.empty((nx, ny, nz), F32)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    for k, z in enumerate(zs):
        pts = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z, F32)], 1)
        F[:, :, k] = fn(pts).reshape(nx, ny)
    return F


def surface_nets(fn, lo, hi, h):
    """Returns (verts (N,3) float32, quads (M,4) int32) of the zero set of fn."""
    F = _eval_grid(fn, lo, hi, h)
    nx, ny, nz = F.shape
    cx, cy, cz = nx - 1, ny - 1, nz - 1
    C = np.stack([F[i:cx + i, j:cy + j, k:cz + k] for (i, j, k) in _CORN], -1)
    neg = C < 0
    mixed = neg.any(-1) & (~neg).any(-1)
    idx = np.argwhere(mixed)
    vid = -np.ones((cx, cy, cz), np.int64)
    vid[mixed] = np.arange(len(idx))
    Cc = C[mixed]
    pos = np.zeros((len(idx), 3), F32)
    cnt = np.zeros(len(idx), F32)
    cxyz = _CORN.astype(F32)
    for e0, e1 in _EDGES:
        f0, f1 = Cc[:, e0], Cc[:, e1]
        cross = (f0 < 0) != (f1 < 0)
        t = np.where(cross, f0 / (f0 - f1 + 1e-12), 0.0)
        pt = cxyz[e0][None, :] + t[:, None] * (cxyz[e1] - cxyz[e0])[None, :]
        pos += np.where(cross[:, None], pt, 0.0)
        cnt += cross
    pos = pos / np.maximum(cnt, 1)[:, None]
    verts = (idx.astype(F32) + pos) * h + np.asarray(lo, F32)[None, :]

    quads = []
    for axis in range(3):
        a1, a2 = [(1, 2), (2, 0), (0, 1)][axis]
        sl0 = [slice(None)] * 3
        sl1 = [slice(None)] * 3
        sl0[axis] = slice(0, -1)
        sl1[axis] = slice(1, None)
        f0, f1 = F[tuple(sl0)], F[tuple(sl1)]
        e = np.argwhere((f0 < 0) != (f1 < 0))
        if len(e) == 0:
            continue
        inside0 = f0[tuple(e.T)] < 0

        def cell(d1, d2):
            c = e.copy()
            c[:, a1] += d1
            c[:, a2] += d2
            ok = (c >= 0).all(1) & (c[:, 0] < cx) & (c[:, 1] < cy) & (c[:, 2] < cz)
            r = -np.ones(len(c), np.int64)
            r[ok] = vid[c[ok, 0], c[ok, 1], c[ok, 2]]
            return r
        q = np.stack([cell(-1, -1), cell(0, -1), cell(0, 0), cell(-1, 0)], 1)
        q[~inside0] = q[~inside0][:, ::-1]
        quads.append(q[(q >= 0).all(1)])
    return verts, np.concatenate(quads).astype(np.int32)


def _grad(fn, v, eps=0.05):
    d = fn(v)
    g = np.stack([fn(v + np.array([eps, 0, 0], F32)) - d, fn(v + np.array([0, eps, 0], F32)) - d,
                  fn(v + np.array([0, 0, eps], F32)) - d], 1) / eps
    return d, g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-9)


def edges_of(quads):
    e = np.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]])
    return np.concatenate([e, e[:, ::-1]])


def relax(verts, quads, fn, iters=3, lam=0.5):
    """Laplacian relax, then project back onto the surface (Newton on the SDF)."""
    n = len(verts)
    e = edges_of(quads)
    deg = np.bincount(e[:, 0], minlength=n).astype(F32)
    v = verts.copy()
    for _ in range(iters):
        acc = np.zeros_like(v)
        np.add.at(acc, e[:, 0], v[e[:, 1]])
        v = v + lam * (acc / np.maximum(deg, 1)[:, None] - v)
        for _ in range(2):
            d, g = _grad(fn, v)
            v = v - d[:, None] * g
    return v


def ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _seg_dist(p, a, b):
    a = np.asarray(a, F32)
    b = np.asarray(b, F32)
    ab = b - a
    t = np.clip(((p - a) @ ab) / (float(ab @ ab) + 1e-9), 0.0, 1.0)
    return np.sqrt(((p - (a + t[:, None] * ab)) ** 2).sum(1)), t


# ------------------------------------------------------------------ attributes on the mesh
def hair_flow(sh, v, n):
    """Groomed fur direction per vertex (unit, tangent): from the nose over the head and back to the rump, sweeping
    down the flanks and the rump, straight down the legs."""
    ql = sh.head.to_local(v)
    head_m = 1.0 - ss(-1.0, 6.0, sh.d_head(v) - np.minimum(sh.d_torso(v), sh.d_legs(v)))
    leg_m = 1.0 - ss(-0.5, 4.0, sh.d_legs(v) - sh.d_torso(v))
    side = np.clip(np.abs(n[:, 0]), 0, 1)
    f_t = np.stack([np.zeros(len(v), F32), np.ones(len(v), F32),
                    -(0.25 + 0.55 * side + 0.4 * ss(25.0, 55.0, v[:, 1]))], 1)
    hb = np.stack([np.zeros(len(v), F32), np.ones(len(v), F32), -0.25 - 0.5 * ss(-2.0, -10.0, ql[:, 2])], 1)
    f_h = hb @ sh.head.R.T
    f_l = np.tile(np.array([[0, 0.15, -1.0]], F32), (len(v), 1))
    f = (f_t * ((1 - head_m) * (1 - leg_m))[:, None] + f_h * head_m[:, None] + f_l * (leg_m * (1 - head_m))[:, None])
    f = f - (f * n).sum(1, keepdims=True) * n
    bad = np.linalg.norm(f, axis=1) < 1e-3
    f[bad] = np.cross(n[bad], np.array([1, 0, 0], F32))
    return (f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)).astype(F32)


def build_geometry(pose, h=0.75):
    """Everything the Blender side needs, in model mm.  Cached by the caller."""
    sh = Shape(pose)
    lo, hi = sh.bounds()
    verts, quads = surface_nets(sh.d_all, lo, hi, h)
    verts = relax(verts, quads, sh.d_all, iters=4)
    _, n = _grad(sh.d_all, verts, eps=0.1)
    ql = sh.head.to_local(verts)

    d_leg, d_tor, d_hd = sh.d_legs(verts), sh.d_torso(verts), sh.d_head(verts)
    head_m = 1.0 - ss(-0.5, 5.0, d_hd - np.minimum(d_tor, d_leg))
    leg_m = 1.0 - ss(-0.5, 4.0, d_leg - np.minimum(d_tor, d_hd))
    # fur zones RGBA: R dark skin / short dark hair, G light underside, B dorsal, A bare black skin (nostrils, lids)
    feet = leg_m * ss(14.0, 6.0, verts[:, 2])
    muzzle = head_m * ss(-6.0, -24.0, ql[:, 1])
    nose = head_m * ss(-21.5, -25.0, ql[:, 1]) * ss(-5.0, 1.5, ql[:, 2])
    ear = 1.0 - ss(0.2, 1.8, sh.d_ears(verts))
    eyes = sh.eye_centres()
    eye_d = np.min([np.linalg.norm((verts - e[None, :]) * np.array([1.0, 0.62, 1.0], F32), axis=1) for e in eyes], 0)
    ring = (1.0 - ss(1.8, 3.2, eye_d)) * 0.4
    R = np.clip(np.maximum.reduce([feet * 0.95, muzzle * 0.6, nose * 0.8, ear, ring * 0.85]), 0, 1)
    G = np.clip(ss(0.0, -0.85, n[:, 2]) * (1.0 - head_m) * (1 - feet), 0, 1)
    B = np.clip(ss(0.3, 0.95, n[:, 2]) * (1 - head_m * 0.5), 0, 1)
    A = 1.0 - ss(1.2, 1.8, eye_d)
    for s in (-1, 1):
        c = sh.head.to_world(np.array([[s * NOSTRIL_L[0], NOSTRIL_L[1], NOSTRIL_L[2] + 0.6]], F32))[0]
        A = np.maximum(A, 1.0 - ss(1.2, 2.2, np.linalg.norm((verts - c[None, :]) * np.array([1, 0.8, 0.7], F32), axis=1)))
    zones = np.stack([R, G, B, A], 1).astype(F32)

    flow = hair_flow(sh, verts, n)
    dens = np.clip(1.0 - np.maximum.reduce([ear * 0.85, nose, A * 1.5, feet * 0.6]), 0.0, 1.0)

    # bone weights (hero rig names; NPCs use a subset)
    pv = sh.pivot
    hc = sh.head.to_world(np.zeros((1, 3), F32))[0]
    hd = (hc - pv) / np.linalg.norm(hc - pv)
    t_head = ss(-5.0, 8.0, (verts - pv) @ hd) * (1 - leg_m)
    ears_w = {}
    for s, nm in ((1, "ear.L"), (-1, "ear.R")):
        c = sh.head.to_world(np.array([[s * EAR_L[0], EAR_L[1], EAR_L[2] - 2.5]], F32))[0]
        ears_w[nm] = 1.0 - ss(3.5, 6.5, np.linalg.norm(verts - c[None, :], axis=1))
    snout = head_m * ss(-12.0, -19.0, ql[:, 1])
    limbs = {}
    for nm, (a, b) in (("arm.L", sh.front_legs[0]), ("arm.R", sh.front_legs[1]),
                       ("foot.L", sh.hind_legs[0]), ("foot.R", sh.hind_legs[1])):
        dd, t = _seg_dist(verts, a, b)
        lm = (1.0 - ss(-0.5, 4.0, d_leg - d_tor)) * (1.0 - ss(10.0, 15.0, dd))
        limbs[nm] = lm * ss(0.05, 0.35, t)
    return dict(shape=sh, verts=verts, quads=quads, normals=n, zones=zones, flow=flow, density=dens,
                t_head=t_head.astype(F32), ears=ears_w, snout=snout.astype(F32), limbs=limbs, eyes=eyes,
                head_center=hc, pivot=pv)


# ------------------------------------------------------------------ stand -> dog-sit morph (the hero's "Sit" shape)
SIT_SHIFT_Y = -10.0        # the sitting animal is moved back so the rig origin lies in the middle of its footprint


def _xf_x(angle, t):
    """4x4: rotation about the world X axis (front-up for angle > 0 on a -Y facing animal), then translation."""
    c, s = math.cos(angle), math.sin(angle)
    M = np.eye(4, dtype=np.float64)
    M[1, 1], M[1, 2], M[2, 1], M[2, 2] = c, -s, s, c
    M[:3, 3] = t
    return M


def _fit_x(P, Q):
    """Best rotation about X + translation taking points P to Q (least squares in the YZ plane, x by mean)."""
    P, Q = np.asarray(P, np.float64), np.asarray(Q, np.float64)
    pc, qc = P.mean(0), Q.mean(0)
    a, b = P[:, 1:] - pc[1:], Q[:, 1:] - qc[1:]
    ang = math.atan2(float((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()), float((a * b).sum()))
    M = _xf_x(ang, (0, 0, 0))
    M[:3, 3] = qc - M[:3, :3] @ pc
    return M


def _seg_fit(a0, b0, a1, b1):
    """Rotation about X turning segment a0->b0 to the direction of a1->b1, with b0 (the foot) landing on b1."""
    a0, b0, a1, b1 = (np.asarray(v, np.float64) for v in (a0, b0, a1, b1))
    d0, d1 = b0 - a0, b1 - a1
    ang = math.atan2(d1[2], d1[1]) - math.atan2(d0[2], d0[1])
    M = _xf_x(ang, (0, 0, 0))
    M[:3, 3] = b1 - M[:3, :3] @ b0
    return M


def _seg_map(a0, b0, a1, b1, along=True, frac=1.0):
    """a0 -> a1 and (with `along`) b0 -> b1 exactly: rotation about X (times `frac`) + stretch along the segment."""
    a0, b0, a1, b1 = (np.asarray(v, np.float64) for v in (a0, b0, a1, b1))
    d0, d1 = b0 - a0, b1 - a1
    ang = (math.atan2(d1[2], d1[1]) - math.atan2(d0[2], d0[1])) * frac
    u = d0 / np.linalg.norm(d0)
    k = np.linalg.norm(d1) / np.linalg.norm(d0) if along else 1.0
    S = np.eye(3) + (k - 1.0) * np.outer(u, u)
    R = _xf_x(ang, (0, 0, 0))[:3, :3]
    M = np.eye(4)
    M[:3, :3] = R @ S
    M[:3, 3] = (b1 if not along else a1) - M[:3, :3] @ (b0 if not along else a0)
    return M


def _apply(M, v):
    return (v @ M[:3, :3].T + M[:3, 3]).astype(F32)


def sit_morph(g, relax_iters=14):
    """g: build_geometry('stand').  Returns (target verts in mm, {part: 4x4}, weights {part: w}) where parts are
    body / head / arm.L / arm.R / foot.L / foot.R: rigid part transforms stand -> sit (blended by the weights they
    give the pre-aligned mesh), and the target = that mesh pulled on to the sit surface and relaxed there."""
    st = g["shape"]
    sit = Shape("sit")
    v = g["verts"].astype(F32)
    sh = np.array([0.0, SIT_SHIFT_Y, 0.0])
    T = {}
    # torso: rump, barrel, chest, base of the neck (stand -> sit landmarks)
    T["body"] = _fit_x([(0, 42, 48), (0, 10, 50), (0, -17, 52), (0, -24, 60)],
                       [(0, 22, 27), (0, 9, 47), (0, -6, 58), (0, -8, 68)])
    Hs = np.eye(4)
    Hs[:3, :3] = st.head.R * st.head.s
    Hs[:3, 3] = st.head.o
    Ht = np.eye(4)
    Ht[:3, :3] = sit.head.R * sit.head.s
    Ht[:3, 3] = sit.head.o
    T["head"] = Ht @ np.linalg.inv(Hs)
    for i, s in enumerate(("L", "R")):
        T["arm." + s] = _seg_map(*st.front_legs[i], *sit.front_legs[i])          # foreleg: shoulder rises, leg stretches
        # hind leg: the stand shin folds forward towards the ground (half way: the paw stays about flat), paw forward
        sx = 1.0 if s == "L" else -1.0
        T["foot." + s] = _seg_map((sx * 16.0, 49, 23), (sx * 14.8, 46.5, 2.4), (sx * 21, 30, 12), (sx * 17.5, 9.0, 2.4),
                                  along=False, frac=0.45)
    for k in T:
        T[k][:3, 3] += sh
    # weights for the pre-alignment (the same split the hero rig uses)
    hw = np.clip(g["t_head"], 0, 1)
    W = {"head": hw}
    for k, w in g["limbs"].items():
        W[k] = np.clip(w, 0, 1) * (1 - hw)
    W["body"] = np.clip(1.0 - sum(W.values()), 0, 1)
    tot = sum(W.values())
    W = {k: (w / np.maximum(tot, 1e-6)).astype(F32) for k, w in W.items()}
    pre = np.zeros_like(v)
    for k, w in W.items():
        pre += w[:, None] * _apply(T[k], v)

    def fn(p):
        return sit.d_all(p - sh.astype(F32))
    out = pre.copy()
    for _ in range(3):
        d, gr = _grad(fn, out)
        out = out - d[:, None] * gr
    # relax only where the pre-alignment was not exact (torso / hips / legs; never the rigid head)
    lam = (0.5 * (1.0 - hw)).astype(F32)[:, None]
    q = g["quads"]
    e = edges_of(q)
    deg = np.bincount(e[:, 0], minlength=len(v)).astype(F32)
    for _ in range(relax_iters):
        acc = np.zeros_like(out)
        np.add.at(acc, e[:, 0], out[e[:, 1]])
        out = out + lam * (acc / np.maximum(deg, 1)[:, None] - out)
        for _ in range(2):
            d, gr = _grad(fn, out)
            out = out - d[:, None] * gr
    return out.astype(F32), T, W
