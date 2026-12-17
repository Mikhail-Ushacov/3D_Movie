"""Persistent crowd of the China street (scene 1) - pure Python (no bpy), so tools/crowd_check.py can verify it.

Rules (the reason for this module):
  * the number of people is FIXED for the whole scene - nobody is created, deleted, scale-popped or hidden;
  * every person has a movement plan: "patrol" = walk A -> B along a fixed lane of the pavement, stop and look at a
    shop window, turn round smoothly, walk back, stop ... for the whole film (so the streets are never empty);
  * "static" people (chatting pairs, window shoppers) stand where they are and only gesture;
  * the plan is checked against street furniture, the heroes' zone, each other and the camera paths.

Frames are STORY frames (scene 1: -1151 .. 1008).  Units: Blender units.  Yaw convention of the project: faces -Y at 0,
travelling +Y == pi, +X == pi/2, -X == -pi/2.
"""
import math
import random

F0, F1 = -1151, 1008
RAMP = 12                  # frames of acceleration / braking at the ends of a walk
TURN = 16                  # frames of a turn at the ends of a walk
PERSON_R = 0.028           # body radius of a grown-up (HUMAN_SCALE 2.0)
CAM_CLEAR = 0.16           # nobody walks closer than this to the camera (xy)
CORRIDOR = 0.055           # nobody walks through the line camera -> heroes while a hero shot is on
HERO_C = (-1.20, -0.50)
LANES = [round(1.09 + 0.01 * i, 2) for i in range(0, 34)]      # |x| of a lane on the pavement

# ---------------------------------------------------------------------------------------------- street furniture
CIRCLES = []               # (x, y, r)
for (x, y) in ((-1.02, -1.75), (-1.02, 2.60), (1.02, -1.05), (1.02, 0.30), (1.02, 1.65), (1.02, 2.9)):
    CIRCLES.append((x, y, 0.025))
for ly in [3.4 + 1.9 * k for k in range(5)] + [-2.2 - 1.9 * k for k in range(4)]:
    for sx in (-1.02, 1.02):
        CIRCLES.append((sx, ly, 0.025))
for (x, y) in ((-1.37, -0.12), (1.35, 0.98), (-1.35, 1.55), (1.35, -1.30)):        # bins
    CIRCLES.append((x, y, 0.03))
for (x, y) in ((-1.39, 0.28), (1.39, 0.52), (-1.39, -1.52), (1.39, 2.46)):        # planter spruces
    CIRCLES.append((x, y, 0.05))
CIRCLES.append((1.36, -0.50, 0.075))                                             # snowman (scale 1.9), moved to the shop front
CIRCLES.append((1.42, -0.34, 0.05))                                              # snow kid
RECTS = [                                                                         # (x0, x1, y0, y1)
    (-1.36, -1.22, 0.85, 1.05),                                                   # bench
    (-1.47, -0.92, -1.14, 0.25),                                                  # billboard + heroes + taxi door zone
]

# ---------------------------------------------------------------------------------------------- the roster
# curated colours (coat, hat, pants) - no blue/brown coats (those are the heroes), nothing pink-on-pink with the shops
OUTFITS = [
    ((0.88, 0.62, 0.08), (0.12, 0.14, 0.20), (0.12, 0.13, 0.18)),    # mustard
    ((0.10, 0.45, 0.42), (0.92, 0.90, 0.84), (0.10, 0.11, 0.15)),    # teal
    ((0.92, 0.90, 0.82), (0.55, 0.12, 0.14), (0.16, 0.16, 0.20)),    # cream
    ((0.20, 0.21, 0.25), (0.90, 0.45, 0.10), (0.10, 0.10, 0.14)),    # charcoal
    ((0.15, 0.40, 0.20), (0.95, 0.85, 0.40), (0.12, 0.13, 0.17)),    # forest
    ((0.50, 0.11, 0.17), (0.88, 0.86, 0.80), (0.14, 0.14, 0.18)),    # burgundy
    ((0.95, 0.50, 0.10), (0.15, 0.16, 0.22), (0.10, 0.11, 0.16)),    # orange
    ((0.58, 0.48, 0.78), (0.95, 0.95, 0.92), (0.15, 0.15, 0.20)),    # lavender
    ((0.45, 0.50, 0.18), (0.20, 0.20, 0.24), (0.14, 0.13, 0.12)),    # olive
    ((0.96, 0.86, 0.42), (0.15, 0.30, 0.34), (0.14, 0.14, 0.18)),    # butter
    ((0.10, 0.10, 0.12), (0.85, 0.20, 0.18), (0.08, 0.08, 0.10)),    # black
    ((0.82, 0.30, 0.22), (0.22, 0.24, 0.28), (0.12, 0.12, 0.16)),    # brick
    ((0.25, 0.62, 0.55), (0.96, 0.78, 0.20), (0.12, 0.13, 0.18)),    # jade
    ((0.88, 0.78, 0.62), (0.28, 0.16, 0.12), (0.18, 0.17, 0.20)),    # sand
    ((0.38, 0.14, 0.40), (0.92, 0.88, 0.70), (0.12, 0.12, 0.16)),    # plum
    ((0.92, 0.38, 0.16), (0.90, 0.90, 0.88), (0.10, 0.10, 0.14)),    # tangerine
]
SKINS = [(0.95, 0.75, 0.62), (0.80, 0.58, 0.42), (0.62, 0.42, 0.30), (0.98, 0.82, 0.70)]

# side, y_a, y_b, speed (BU/frame), stand time at A, stand time at B (frames)
PATROL_SPECS = [
    (+1, -8.2, -4.4, 0.0098, 90, 120), (+1, -5.6, -3.0, 0.0090, 110, 80),
    (+1, 0.5, 4.2, 0.0092, 120, 90), (+1, 3.4, 7.0, 0.0102, 80, 110), (+1, 6.2, 9.6, 0.0094, 130, 100),
    (+1, 9.0, 12.6, 0.0099, 90, 100),
    (-1, -8.2, -5.0, 0.0096, 100, 90), (-1, -5.6, -1.9, 0.0104, 80, 120), (-1, 0.8, 3.8, 0.0093, 110, 100),
    (-1, 3.2, 6.4, 0.0100, 100, 110), (-1, 5.8, 8.8, 0.0091, 120, 80), (-1, 8.2, 11.0, 0.0098, 90, 130),
    (-1, 10.0, 12.6, 0.0095, 110, 90),
]
# standing people: (x, y, yaw, hand-gesture flag) - pairs face each other, singles look at the shop window
CHAT_SPECS = [
    ((1.38, 4.90), (1.38, 5.08)), ((1.32, -6.90), (1.32, -6.72)),
    ((-1.38, 6.10), (-1.38, 6.28)), ((-1.36, -4.10), (-1.36, -3.92)),
]
SINGLE_SPECS = [(1.40, -4.6, +1), (-1.40, 9.9, -1), (1.40, 12.1, +1), (-1.40, -6.9, -1),
                (1.42, -1.0, +1), (1.42, 1.9, +1), (1.43, -2.3, +1)]


class Patrol:
    """Walk A -> B (accelerate, cruise, brake), stand and look at the shop, turn, walk back, stand, ... forever."""

    def __init__(self, name, side, x, ya, yb, speed, da, db, phase=0, tilt=0.0):
        self.name, self.side, self.x, self.ya, self.yb = name, side, x, ya, yb
        self.speed, self.da, self.db, self.phase, self.tilt = speed, da, db, int(phase), tilt
        self.D = abs(yb - ya)
        self.Tw = int(round(self.D / speed))
        self.P = 2 * self.Tw + da + db
        self.up = 1.0 if yb > ya else -1.0
        self.yaw_ab = math.pi if self.up > 0 else 0.0           # heading while walking A -> B
        self.yaw_ba = 0.0 if self.up > 0 else math.pi
        self.yaw_shop = side * math.pi * 0.5 + tilt             # looks at the shop window

    def _trap(self, u):
        a = min(0.45, RAMP / float(self.Tw))
        vmax = 1.0 / (1.0 - a)
        u = max(0.0, min(1.0, u))
        if u < a:
            return vmax * u * u / (2 * a), u / a
        if u > 1 - a:
            return 1 - vmax * (1 - u) ** 2 / (2 * a), (1 - u) / a
        return vmax * (u - a / 2), 1.0

    @staticmethod
    def _arc(a, b, u):
        d = (b - a + math.pi) % (2 * math.pi) - math.pi
        e = u * u * (3 - 2 * u)
        return a + d * e

    def _turn(self, k, dwell, y0, y1):
        if k < TURN:
            return self._arc(y0, self.yaw_shop, k / float(TURN))
        if k > dwell - TURN:
            return self._arc(self.yaw_shop, y1, (k - (dwell - TURN)) / float(TURN))
        return self.yaw_shop

    def state(self, f):
        """-> (x, y, yaw, travelled distance s, speed envelope 0..1)  at story frame f"""
        t = (f - self.phase) % self.P
        Tw, D = self.Tw, self.D
        if t < Tw:
            fr, env = self._trap(t / float(Tw))
            return self.x, self.ya + self.up * D * fr, self.yaw_ab, D * fr, env
        t -= Tw
        if t < self.db:
            return self.x, self.yb, self._turn(t, self.db, self.yaw_ab, self.yaw_ba), D, 0.0
        t -= self.db
        if t < Tw:
            fr, env = self._trap(t / float(Tw))
            return self.x, self.yb - self.up * D * fr, self.yaw_ba, D + D * fr, env
        t -= Tw
        return self.x, self.ya, self._turn(t, self.da, self.yaw_ba, self.yaw_ab), 2 * D, 0.0

    def xy(self, f):
        s = self.state(f)
        return s[0], s[1]


# ---------------------------------------------------------------------------------------------- checks
def _cam_at(shot, f):
    """linear interpolation of a shot's [(frame, (x,y,z))] keys"""
    keys = shot
    if f <= keys[0][0]:
        return keys[0][1]
    for (fa, pa), (fb, pb) in zip(keys[:-1], keys[1:]):
        if f <= fb:
            u = (f - fa) / float(max(1, fb - fa))
            return tuple(pa[i] + (pb[i] - pa[i]) * u for i in range(3))
    return keys[-1][1]


def cam_frames(shots):
    """shots: [dict(f0, f1, cam=[(f,(x,y,z))], tgt=[...])] -> function frame -> (cam xyz, target xyz) or None"""
    def at(f):
        for s in shots:
            if s["f0"] <= f <= s["f1"]:
                return _cam_at(s["cam"], f), _cam_at(s["tgt"], f)
        return None
    return at


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 < 1e-9:
        return math.hypot(p[0] - ax, p[1] - ay), 0.0
    u = ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2
    uc = max(0.0, min(1.0, u))
    return math.hypot(p[0] - (ax + dx * uc), p[1] - (ay + dy * uc)), u


def cam_violations(xy_of, cams, step=2):
    """frames where a person is too close to the camera or stands in the line camera -> heroes"""
    bad = 0
    for f in range(F0, F1 + 1, step):
        c = cams(f)
        if c is None:
            continue
        (cx, cy, _), (tx, ty, _) = c
        x, y = xy_of(f)
        if math.hypot(x - cx, y - cy) < CAM_CLEAR:
            bad += 1
            continue
        if math.hypot(tx - HERO_C[0], ty - HERO_C[1]) < 0.9:
            d, u = _seg_dist((x, y), (cx, cy), (tx, ty))
            if 0.0 < u < 1.0 and d < CORRIDOR:
                bad += 1
    return bad


def lane_ok(side, x, ya, yb, static_pts=()):
    """geometric check of a lane against the street furniture and the standing people"""
    lo, hi = min(ya, yb) - 0.04, max(ya, yb) + 0.04
    ax = abs(x)
    for (cx, cy, r) in CIRCLES:
        if cx * side > 0 and lo - r <= cy <= hi + r and abs(abs(cx) - ax) < r + PERSON_R + 0.012:
            return False
    for (x0, x1, y0, y1) in RECTS:
        if (x0 + x1) * side > 0 and not (y1 + PERSON_R < lo or y0 - PERSON_R > hi):
            if x0 - PERSON_R - 0.01 < side * ax < x1 + PERSON_R + 0.01:
                return False
    for (px, py) in static_pts:
        if px * side > 0 and lo - 0.06 <= py <= hi + 0.06 and abs(abs(px) - ax) < 2 * PERSON_R + 0.012:
            return False
    return True


def static_people():
    """[(x, y, yaw, kind)] - pairs face each other, singles look at the shop"""
    out = []
    for (a, b) in CHAT_SPECS:
        side = 1 if a[0] > 0 else -1
        out.append((a[0], a[1], math.pi, "chat"))        # lower one looks +Y (at the partner)
        out.append((b[0], b[1], 0.0, "chat"))            # upper one looks -Y
        _ = side
    for (x, y, side) in SINGLE_SPECS:
        out.append((x, y, side * math.pi * 0.5, "look"))
    return out


def static_ok(people):
    """static people vs furniture / heroes zone"""
    problems = []
    for (x, y, _, k) in people:
        for (cx, cy, r) in CIRCLES:
            if math.hypot(x - cx, y - cy) < r + PERSON_R + 0.01:
                problems.append((x, y, "furniture", cx, cy))
        for (x0, x1, y0, y1) in RECTS:
            if x0 - PERSON_R <= x <= x1 + PERSON_R and y0 - PERSON_R <= y <= y1 + PERSON_R:
                problems.append((x, y, "rect", x0, y0))
    return problems


def build_plan(shots, seed=5):
    """Create the roster.  Deterministic.  Returns (patrols, statics, report)."""
    rnd = random.Random(seed)
    statics = static_people()
    spts = [(x, y) for (x, y, _, _) in statics]
    cams = cam_frames(shots)
    patrols, report = [], []
    for i, (side, ya, yb, sp, da, db) in enumerate(PATROL_SPECS):
        best_all = None
        lanes = LANES[:]
        rnd.shuffle(lanes)
        for x in lanes:
            if not lane_ok(side, x, ya, yb, spts):
                continue
            # lanes of walkers whose route overlaps in y must differ by >= 0.07
            if any(p.side == side and abs(p.x - side * x) < 0.075 and not (max(p.ya, p.yb) < min(ya, yb) - 0.1
                                                                           or min(p.ya, p.yb) > max(ya, yb) + 0.1)
                   for p in patrols):
                continue
            p0 = Patrol(f"P{i}", side, side * x, ya, yb, sp, da, db, tilt=rnd.uniform(-0.25, 0.25))
            best = None
            for ph in rnd.sample(range(p0.P), min(p0.P, 240)):
                p0.phase = ph
                v = cam_violations(p0.xy, cams)
                if best is None or v < best[0]:
                    best = (v, ph)
                if v == 0:
                    break
            if best_all is None or best[0] < best_all[0]:
                best_all = (best[0], x, best[1], p0.tilt)
            if best[0] == 0:
                break
        if best_all is None:
            raise RuntimeError(f"no free lane for patrol {i} {(side, ya, yb)}")
        v, x, ph, tilt = best_all
        p0 = Patrol(f"P{i}", side, side * x, ya, yb, sp, da, db, phase=ph, tilt=tilt)
        report.append((p0.name, side, round(side * x, 2), ya, yb, v))
        patrols.append(p0)
    return patrols, statics, report


def coverage(patrols, statics, step=24):
    """min number of people per 3-unit window of the street (both pavements together) over all frames"""
    wins = [(-9 + 3 * k, -6 + 3 * k) for k in range(7)]
    worst = {}
    for (a, b) in wins:
        cnt_min = 10 ** 6
        for f in range(F0, F1 + 1, step):
            n = sum(1 for p in patrols if a <= p.state(f)[1] < b)
            n += sum(1 for (x, y, _, _) in statics if a <= y < b)
            cnt_min = min(cnt_min, n)
        worst[a] = cnt_min
    return worst


def person_count():
    return len(PATROL_SPECS) + 2 * len(CHAT_SPECS) + len(SINGLE_SPECS)


def outfit(i):
    coat, hat, pants = OUTFITS[i % len(OUTFITS)]
    return dict(coat=coat, hat=hat, pants=pants, skin=SKINS[(i * 3 + 1) % len(SKINS)], cap=(i % 4 == 1))
