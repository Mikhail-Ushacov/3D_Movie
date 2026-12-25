"""Scene 5 - gondola to the summit and the long ski / snowboard descent.  250 s, story frame == scene frame.

 1-945      closed gondola up the mountain (wind, big snow, towers, clouds)
 946-1300   summit: the heroes step out, wind and big flakes, the capybara takes a snowboard, the pigeon skis and poles
 1300-2400  together down the upper slope (big turns)
 2400-3410  they split at a fork: camera alternates between them (jumps, spin, moguls)

 3410-3870  the two lines run side by side again (the merge at ~3850)
 3870-4600  split: capybara (red piste) and pigeon (orange piste) take their own zig-zags, meet at the "arch": a big snow
            trapezoid with a round groove - the pigeon rides through the groove, the capybara flips over it (slow motion)
 4600-5220  both ride on to the end of the slope and pass the finish gate one after another
 5220-6000  reunion at the foot, camera rises toward the village lights (dusk) -> scene 6
"""
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler, Quaternion, bvhtree

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_bone, kf_constraint, set_key_interp, flush_interp, set_child_of_bone, unwrap_yaw,
)
from core.materials import get_snow_material, get_mountain_material, get_wood_material, get_matte_material, get_emissive_material
from core import animation
from core.animation import pose_pigeon_seated, pose_capybara_seated, key_pigeon_root_drop, pose_pigeon_ski
from core.camera import add_shot
from core.choreo import Actor
from core.soften import soften_rig, clear_bone_keys
from core.fx import create_falling_snow_system, retime_snow, hide_snow_in_boxes, add_camera_veil
from core.terrain import GroundSampler, heightfield, fbm, snow_drift
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_pine_tree, _box_to_bm, paint_sign_texture
from assets.props_extra import build_trail_flag, build_flying_bird, fly_bird, animate_sway, story_range, _finish, clear_props_near, push_props_aside
from core.trails import build_trails
from core.dusk import animate_world_dusk
from assets.props_winter import (
    build_chalet, build_lift_tower, build_gondola_cabin, build_ski_pair, build_ski_pole, build_xmas_tree,
    build_trail_sign, build_snowboard_capy,
)
from assets.people import random_person
from assets.props_winter import animate_gondola_doors
from assets.riders import animate_rider, RiderPath, sample_path, _at, anchors_fn, offset_polyline
from assets.lift import CableLoop
from assets.lift_parts import build_lift_wheel, spin_wheel, build_terminal_drift
from core.continuity import CAB_CLOSE_CAM, CAB_CLOSE_TGT, CAB_CLOSE_LENS, CAB_CLOSE_FSTOP, CAB_VEIL_RGB, CAB_WIDE_CAM, CAB_WIDE_TGT

SCENE = "05_SkiDescent"
SX, SY = 1.3, 1.25
SUMMIT_Z = 26.0


def _sc(pts):
    return [(x * SX, y * SY) for x, y in pts]


T0 = _sc([(0, -3), (0.5, -8), (-1.5, -14), (-4, -20), (-3, -27), (0, -33), (2.5, -39), (3.5, -45)])
A = _sc([(3.5, -45), (1, -50), (-3, -55), (-6.5, -60), (-8, -66), (-6, -71), (-3, -75), (0, -79)])
B = _sc([(3.5, -45), (6, -50), (8.5, -56), (8, -62), (6, -68), (4, -73), (2, -77), (0, -79)])
T1 = _sc([(0, -79), (0, -84), (0, -90), (-1, -93)])
J = T1[-1]                                              # the junction where the two heroes meet again (~frame 3740)
YS = -131.5                                             # the arch (snow trapezoid with a round groove) stands here
# capybara (red piste): out to the west, back east across the arch (flies over the groove), then down to the finish
# (every bend has a turning radius of >= 2.2 BU, the straight at the arch runs along y = YS from x = -3.6 to 4.2, the run-out behind the finish gate is 9 BU long)
C_LEAD = [(-2.01, -117.34), (-3.14, -118.02), (-4.39, -118.4), (-5.69, -118.65), (-6.98, -118.89), (-8.25, -119.24), (-9.4, -119.87), (-10.18, -120.91)]
C_TAIL = [(-10.4, -122.2), (-9.4, -126.4), (-7.4, -129.2), (-5.4, -130.9), (-3.6, YS), (-2.0, YS),
          (-0.5, YS), (1.0, YS), (2.5, YS), (4.2, YS), (6.2, YS - 0.5), (7.6, -134.2), (7.4, -137.0), (5.6, -139.8), (3.2, -142.0), (1.15, -144.0),
          (1.0, -146.8), (0.9, -149.6)]
C_FINISH = [(5.4, -139.6), (2.6, -141.6), (0.7, -143.4), (0.6, -146.8), (0.6, -149.6)]
C = [J] + C_LEAD + C_TAIL[:-5] + C_FINISH
# pigeon (orange piste): to the east, S-bends, then straight south through the groove of the arch, down to the finish
D_LEAD = [(-1.44, -117.6), (-0.77, -118.77), (0.37, -119.51), (1.65, -120.0), (2.97, -120.36), (4.23, -120.85), (5.03, -121.94), (4.97, -123.28)]
D_TAIL = [(4.2, -124.4), (1.8, -126.6), (0.35, -128.6), (0.0, -130.3), (0.0, YS),
          (0.0, -133.0), (-0.2, -136.5), (-0.4, -140.0), (-0.3, -143.4), (-0.2, -146.5), (0.0, -149.6)]
D = [J] + D_LEAD + D_TAIL
FOREST_SEG = {'C': [J, (-2.5, -105.0), (-6.2, -111.0), (-9.4, -117.0)] + C_TAIL,
              'D': [J, (2.6, -105.0), (6.0, -111.0), (8.4, -117.0), (7.0, -121.5)] + D_TAIL}
FIN = (0.45, -143.4)                                    # finish gate centre
VSH = 8.0                                               # the base village / plaza stand this much further down the slope than in the first cut (longer run-out)
LIFT_PTS = [(7.8, -50.0), (3.47, -37.6), (2.0, -2.0)]   # the cable: bottom terminal -> boarding platform -> summit station (x, y)
LIFT_LINE = [LIFT_PTS[2], LIFT_PTS[1]]                  # top, boarding platform (the terrain's lift corridor is cut along LIFT_PTS)
PROFILE = [(30, SUMMIT_Z), (-1, SUMMIT_Z), (-8, 25.2), (-25, 21.5), (-44, 17.0), (-62, 13.5), (-81, 9.5), (-100, 6.0), (-119, 2.5),
           (-135, 0.6), (-150, 0.0), (-190, 0.0)]
def _shifted_t1(shift=1.5):
    p, _ = sample_path(T1, step=1.0)
    n = len(p)
    return [(q.x + shift * math.sin(math.pi * i / (n - 1)) ** 0.8, q.y) for i, q in enumerate(p)]


T1C = _shifted_t1()                  # the capybara's line runs on the snow plateau next to the pigeon's line
SEG = {'T0': T0, 'A': A, 'B': B, 'T1': T1, 'T1C': T1C, 'C': C, 'D': D}
# jump ramps: (segment, distance along it, trick).  The trick sets the size and steepness of the ramp.
TRICKS = {'hop': dict(h=0.14, L=1.5, w=0.50, frames=26, arc=0.16),
          'spin': dict(h=0.24, L=1.9, w=0.55, frames=32, arc=0.26),
          'flip': dict(h=0.42, L=2.5, w=0.62, frames=40, arc=0.26)}
KICKERS = [('A', 14.0, 'spin'), ('A', 33.0, 'flip'), ('B', 12.0, 'hop')]
yield_deck = []
# flat building pads (cx, cy, half-x, half-y, falloff, mode): station platforms, the start plateau and the arch
PADS = [(1.6, -3.1, 3.1, 3.0, 1.6, 'flat'), (3.6, -35.9, 2.5, 3.0, 1.8, 'flat'), (8.1, -49.7, 1.2, 1.6, 1.2, 'flat'),
        (0.0, YS, 5.9, 1.5, 1.6, 'tilt')]
NO_TREE = [(1.6, -3.1, 4.2, 4.3), (3.6, -35.9, 3.4, 3.8), (8.1, -49.7, 2.6, 3.0), (0.0, YS, 7.6, 3.2), (FIN[0], FIN[1], 3.0, 1.8),
           (0.5, -147.0, 3.4, 5.0)]


def _profile_z(y):
    ys = np.array([p[0] for p in PROFILE][::-1], dtype=float)
    zs = np.array([p[1] for p in PROFILE][::-1], dtype=float)
    yy = np.linspace(-195, 35, 4000)
    zz = np.interp(yy, ys, zs)
    k = 110
    zz = np.convolve(np.pad(zz, (k // 2, k // 2), mode='edge'), np.ones(k) / k, mode='valid')[:len(yy)]
    return np.interp(y, yy, zz)


def _profile_slope(y):
    return float(_profile_z(y + 0.5) - _profile_z(y - 0.5))


def _apply_pads(Z, X, Y):
    for cx, cy, hx, hy, fall, mode in PADS:
        dd = np.sqrt(np.maximum(np.abs(X - cx) - hx, 0.0) ** 2 + np.maximum(np.abs(Y - cy) - hy, 0.0) ** 2)
        w = 1.0 - np.clip(dd / fall, 0.0, 1.0)
        w = w * w * (3.0 - 2.0 * w)
        zp = float(_profile_z(cy)) + (_profile_slope(cy) * (Y - cy) if mode == 'tilt' else 0.0)
        Z = Z * (1.0 - w) + zp * w
    return Z


def _in_zone(x, y, m=0.0):
    return any(abs(x - cx) < hx + m and abs(y - cy) < hy + m for cx, cy, hx, hy in NO_TREE)


def _seg_at(name, s):
    path, cum = sample_path(SEG[name], step=0.05)
    return _at(path, cum, s)


PISTE_HW = {'T0': 1.7, 'A': 1.5, 'B': 1.5, 'T1': 1.6, 'C': 1.4, 'D': 1.4}      # half-widths of the groomed ribbons
_PISTE_PTS = []


def piste_pts():
    if not _PISTE_PTS:
        pts = []
        for nm, seg in SEG.items():
            p, _ = sample_path(seg, step=0.5)
            pts += [(q.x, q.y) for q in p]
        _PISTE_PTS.append(np.array(pts))
    return _PISTE_PTS[0]


def piste_dist(x, y):
    """Distance from (x, y) to the nearest piste centre line (all lines, also the capybara's link T1C)."""
    P = piste_pts()
    return float(np.sqrt(((P[:, 0] - x) ** 2 + (P[:, 1] - y) ** 2).min()))


def lift_dist(x, y):
    """Distance to the cable (up line or down line) in the plan view."""
    best = 1e9
    for a, b in zip(LIFT_PTS[:-1], LIFT_PTS[1:]):
        for dx in (0.0, 0.6):
            ax, ay, bx, by = a[0] + dx, a[1], b[0] + dx, b[1]
            vx, vy = bx - ax, by - ay
            u = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy)))
            best = min(best, math.hypot(x - (ax + vx * u), y - (ay + vy * u)))
    return best


def piste_band_pts(extra=0.35, step=0.5):
    """Points that densely cover every groomed ribbon (and `extra` beyond its edges) - for clearing props off the pistes."""
    out = []
    for nm, seg in SEG.items():
        hw = PISTE_HW.get(nm, 1.5) + extra
        p, _ = sample_path(seg, step=step)
        n = len(p)
        for i in range(n):
            d = p[min(n - 1, i + 1)] - p[max(0, i - 1)]
            if d.x * d.x + d.y * d.y < 1e-10:
                continue
            d = Vector((d.x, d.y, 0.0)).normalized()
            k = -hw
            while k <= hw + 1e-6:
                out.append((p[i].x + d.y * k, p[i].y - d.x * k))
                k += step
    return out


_gp, _gc = sample_path(T0, step=0.05)
_gpos, _gdir = _at(_gp, _gc, 0.8)
GATE = (_gpos.x, _gpos.y)              # the start gate stands on the pigeon's / capybara's line, 0.8 BU after the start spot
GATE_DIR = (_gdir.x, _gdir.y)


_LIFT_SEG = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(LIFT_PTS[:-1], LIFT_PTS[1:])]
LIFT_LEN = sum(_LIFT_SEG)
BOARD_S = _LIFT_SEG[0] / LIFT_LEN                          # the boarding platform sits at this fraction of the cable


def lift_cable(s):
    """The up-line cable point at fraction s (0 = bottom terminal, 1 = summit station): a polyline that follows the slope."""
    d = max(0.0, min(1.0, s)) * LIFT_LEN
    for (a, b), ln in zip(zip(LIFT_PTS[:-1], LIFT_PTS[1:]), _LIFT_SEG):
        if d <= ln + 1e-9:
            u = d / ln
            x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
            break
        d -= ln
    clr = 0.50 + 0.55 * math.sin(math.pi * s) ** 0.8
    return Vector((x, y, float(_apply_pads(_profile_z(y), x, y)) + clr))


LOOP = CableLoop(lift_cable, 0.60, n_samples=700)
CAB_DROP = 0.43
N_CAB = 14
N_TOWER = 10
F_STOP = 930
V_CAB = 0.9 / 24.0


def cab_speed(f):
    if f < 850:
        return V_CAB
    if f < F_STOP:
        return V_CAB * (1 - (f - 850) / (F_STOP - 850.0))
    if f < 1060:
        return 0.0
    return 0.25 * V_CAB


_DACC = [0.0]
for _f in range(1, 6004):
    _DACC.append(_DACC[-1] + cab_speed(_f))
HERO_D0 = LOOP.L - 0.03 - _DACC[F_STOP]


def terrain_factory(nx, ny):
    pts = []
    for nm, seg in SEG.items():
        p, _ = sample_path(seg, step=0.35)
        pts += [(q.x, q.y, 0.0) for q in p]
    lp, _ = sample_path(LIFT_PTS[::-1], step=0.35)
    pts += [(q.x, q.y, -0.55) for q in lp]               # lift corridor: flat strip, wider
    P = np.array(pts)
    rn = np.clip(1.0 - np.abs(fbm(nx, ny, seed=17, octaves=5, base=4)), 0, 1)
    bump = fbm(nx, ny, seed=33, octaves=4, base=14)
    mog_p, _ = sample_path(B, step=0.1)
    _tp, _ = sample_path(T1, step=0.1)
    trench_ref = np.array([(q.x, q.y) for q in _tp])
    mog = np.array([(q.x, q.y) for q in mog_p])

    def mindist(XY, ref):
        out = np.empty(len(XY))
        for i in range(0, len(XY), 3000):
            ch = XY[i:i + 3000]
            out[i:i + 3000] = np.sqrt(((ch[:, None, 0] - ref[None, :, 0]) ** 2 + (ch[:, None, 1] - ref[None, :, 1]) ** 2).min(axis=1))
        return out

    def fn(X, Y):
        XY = np.stack([X.ravel(), Y.ravel()], axis=1)
        d = np.empty(len(XY))
        for i in range(0, len(XY), 2500):
            ch = XY[i:i + 2500]
            dd = np.sqrt((ch[:, None, 0] - P[None, :, 0]) ** 2 + (ch[:, None, 1] - P[None, :, 1]) ** 2) + P[None, :, 2]
            d[i:i + 2500] = dd.min(axis=1)
        d = d.reshape(X.shape)
        Z = _profile_z(Y)
        berm = 0.35 * np.clip((d - 0.8) / 1.2, 0, 1) ** 1.5
        hills = 9.0 * np.clip((d - 2.6) / 9.0, 0, 1) ** 1.4 * (0.5 + 0.5 * rn)
        outer = 16.0 * np.clip((np.abs(X) - 24.0) / 9.0, 0, 1) ** 1.5
        front = 10.0 * np.clip((-Y - 172.0) / 14.0, 0, 1) ** 1.5 * (0.5 + 0.5 * rn)
        back = 14.0 * np.clip((Y - 10.0) / 8.0, 0, 1) ** 1.4 * (0.5 + 0.5 * rn)
        Z = Z + berm + hills + outer + front + back + 0.025 * bump * np.clip((d - 0.9) / 0.8, 0, 1)
        dt = mindist(XY, trench_ref).reshape(X.shape)
        tap = np.clip((-80.0 - Y) / 1.6, 0, 1) * np.clip((Y + 92.0) / 1.6, 0, 1)
        Z = Z - tap * (0.30 * np.clip((0.62 - dt) / 0.30, 0, 1) ** 0.8) + tap * 0.22 * np.exp(-((dt - 0.95) / 0.30) ** 2)
        dm = mindist(XY, mog).reshape(X.shape)
        win = np.clip((Y - (-96.0)) / 4.0, 0, 1) * np.clip(((-62.0) - Y) / 4.0, 0, 1)
        Z = Z + 0.05 * np.sin(2 * np.pi * Y / 1.3) * np.cos(2 * np.pi * X / 1.1) * np.exp(-(dm / 1.4) ** 2) * win
        return _apply_pads(Z, X, Y)
    return fn


def build_terrain(col):
    nx, ny = 200, 540
    return heightfield(col, "Mountain", -35.0, 35.0, -176.0, 16.0, nx, ny, terrain_factory(nx, ny), material=get_mountain_material())


# --------------------------------------------------------------------------- dressing
def build_stations_and_lift(col, ground):
    zat = lambda x, y: ground.z(x, y, default=SUMMIT_Z)
    bm = bmesh.new()

    def ring_at(p):
        return [bm.verts.new(p + Vector((dx, 0.0, dz))) for dx, dz in ((-0.0035, 0), (0, 0.0035), (0.0035, 0), (0, -0.0035))]

    def sweep(points):
        prev = None
        for p in points:
            r = ring_at(p)
            if prev is not None:
                for j in range(4):
                    jn = (j + 1) % 4
                    bm.faces.new([prev[j], prev[jn], r[jn], r[j]])
            prev = r
    sweep([lift_cable(k / 480.0) for k in range(481)])
    sweep([lift_cable(k / 480.0) + Vector((LOOP.dx, 0, 0)) for k in range(481)])
    top = lift_cable(1.0)
    sweep([Vector((top.x + LOOP.R * (1 - math.cos(a)), top.y + LOOP.R * math.sin(a), top.z)) for a in np.linspace(0, math.pi, 14)])
    bot = lift_cable(0.0)
    sweep([Vector((bot.x + LOOP.dx - LOOP.R * (1 - math.cos(a)), bot.y - LOOP.R * math.sin(a), bot.z)) for a in np.linspace(0, math.pi, 14)])
    cab, _ = finalize_mesh(bm, "Gondola_Cables", "Gondola_Cables", col, smooth=True)
    bm.free()
    cab.data.materials.append(get_matte_material("Mat_Cable", (0.07, 0.07, 0.08), rough=0.4, metallic=0.8))
    worst = 9.0
    for k in range(0, 201):
        s = k / 200.0
        if 0.05 < s < 0.95:
            for dx in (-0.25, 0.0, 0.25, LOOP.dx - 0.25, LOOP.dx, LOOP.dx + 0.25):
                p = lift_cable(s) + Vector((dx, 0, 0))
                worst = min(worst, p.z - CAB_DROP - ground.z(p.x, p.y, default=0.0))
    print(f"[S05] min gondola-to-snow clearance = {worst:.3f}")
    assert worst >= 0.15, f"gondola would hit the slope ({worst:.3f})"
    for k in range(1, N_TOWER + 1):
        s = k / (N_TOWER + 1.0)
        p = lift_cable(s)
        zg = zat(p.x, p.y)
        build_lift_tower(col, f"Gondola_Tower_{k}", (p.x, p.y, zg - 0.02), p.z - zg + 0.04, masts=(-0.40, 1.00), sheaves=(0.0, LOOP.dx))
    # boarding platforms (like the gondola station of scene 4: a solid plank deck level with the snow + the station chalet next to it).
    # The ground under them is a flat pad (PADS), so the deck edges meet the snow cleanly.
    wood = get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22))
    top, bot, board = lift_cable(1.0), lift_cable(0.0), lift_cable(BOARD_S)
    DECKS = {"Top": ((2.1, -1.65), (2.7, 2.5), top, 1), "Bot": ((board.x + 1.05, -35.9), (3.3, 3.8), board, -1)}
    for nm, (c, size, p, sgn) in DECKS.items():
        zf = ground.z(c[0], c[1], default=SUMMIT_Z)
        bm = bmesh.new()
        _box_to_bm(bm, (c[0], c[1], zf + 0.014 - 0.03), (size[0], size[1], 0.06), 0)
        d, _ = finalize_mesh(bm, f"Gondola_Deck_{nm}", f"Gondola_Deck_{nm}", col, smooth=False)
        bm.free()
        d.data.materials.append(wood)
        yield_deck.append(d)
        cy_ = c[1] if nm == "Bot" else p.y + sgn * 0.2            # the bottom chalet stands in the middle of its (widened) platform
        build_chalet(col, f"Gondola_Station_{nm}", (p.x + 1.9, cy_, zat(p.x + 1.9, cy_) - 0.003), rot_z=-math.pi / 2,
                     w=1.1, d=0.7, h=0.36, scale=1.5, sign=["GONDOLA"], mat_wall=(0.30, 0.30, 0.34), fdn=0.1)
    # the bottom terminal: an enormous snow drift the cabins drive out of / into (a tunnel mouth towards the mountain); the bull wheel stands on its post inside
    y_mouth = bot.y + 2.1
    zc_ = lift_cable(2.1 / LIFT_LEN).z
    arch_top = zc_ + 0.22
    zg_m = zat(bot.x + LOOP.dx / 2, y_mouth)
    build_terminal_drift(col, "Gondola_Drift", ground, bot.x + LOOP.dx / 2, 2.9, bot.y - LOOP.R - 0.5, y_mouth, 3.0, arch_top - zg_m + 0.65, 0.68, arch_top)
    w_bot, _ = build_lift_wheel(col, "Gondola_BullWheel_Bottom", bot.x + LOOP.R, bot.y, bot.z, LOOP.R, zat(bot.x + LOOP.R, bot.y), post_r=0.040, plate_r=0.10)
    # the drive: a post with the red wheel at the top station (the cable runs round it; it is what pulls the whole line)
    w_top, _ = build_lift_wheel(col, "Gondola_BullWheel_Top", top.x + LOOP.R, top.y, top.z, LOOP.R, zat(top.x + LOOP.R, top.y) + 0.014, post_r=0.050, plate_r=0.12, plate_h=0.04)
    return w_bot, w_top


RACK = (1.25, -3.80)                    # gear rack next to the start gate (the heroes pick their gear up here)


def build_gate(col, ground, name, cx, cy, half, text, bg_srgb, hang=0.50, banner_w=0.9, banner_h=0.40, fg=(1, 1, 1), checker=False):
    """Start / finish arch standing on the snow at (cx, cy): two posts with a foot plate each, a cross-beam below and one above, a dark
    backing board filling the space between the posts and the banner (readable from both sides) fixed to it."""
    from core.materials import get_image_material
    zg = ground.z(cx, cy, default=SUMMIT_Z)
    top = hang + banner_h + 0.06
    bm = bmesh.new()
    for sx in (-half, half):
        _box_to_bm(bm, (cx + sx, cy, zg + top / 2 - 0.02), (0.040, 0.040, top + 0.04), 0)                 # post
        _box_to_bm(bm, (cx + sx, cy, zg + 0.012), (0.090, 0.090, 0.030), 0)                              # foot plate
    _box_to_bm(bm, (cx, cy, zg + hang), (2 * half + 0.04, 0.040, 0.045), 0)                                # lower beam
    _box_to_bm(bm, (cx, cy, zg + top), (2 * half + 0.06, 0.044, 0.045), 0)                                 # top beam
    _box_to_bm(bm, (cx, cy, zg + hang + (top - hang) / 2), (2 * half - 0.04, 0.012, top - hang - 0.04), 1)    # backing board between the beams
    g = _finish(col, bm, name, [get_matte_material("Mat_Gate", (0.12, 0.12, 0.16), rough=0.4, metallic=0.8),
                                get_emissive_material("Mat_Gate_Board_" + name, bg_srgb, strength=0.55)])
    img = paint_sign_texture("Tex_" + name, bg_srgb, fg, [text], scale_px=8)
    mat_b = get_image_material("Mat_" + name + "_Banner", img, rough=0.5, emit_strength=0.8)
    z0 = zg + hang + 0.025
    for k, (yy, flip) in enumerate(((cy + 0.014, False), (cy - 0.014, True))):     # one plane readable from uphill (+Y), one from downhill
        bm = bmesh.new()
        uv = bm.loops.layers.uv.verify()
        vs = [bm.verts.new(p) for p in ((cx - banner_w / 2, yy, z0), (cx + banner_w / 2, yy, z0),
                                        (cx + banner_w / 2, yy, z0 + banner_h), (cx - banner_w / 2, yy, z0 + banner_h))]
        f = bm.faces.new(vs[::-1])
        uvs = ((0, 1), (1, 1), (1, 0), (0, 0)) if flip else ((1, 1), (0, 1), (0, 0), (1, 0))
        for li, uvv in zip(f.loops, uvs):
            li[uv].uv = uvv
        _finish(col, bm, f"{name}_Banner{k}", [mat_b])
    if checker:                                                    # chequered panels left and right of the banner (+ the line across the snow)
        side_w = (2 * half - 0.04 - banner_w) / 2
        mat_c = _checker_material()
        for sgn in (-1, 1):
            for k, yy in enumerate((cy + 0.014, cy - 0.014)):
                x_a = cx + sgn * (banner_w / 2 + side_w / 2)
                _checker_quad(col, f"{name}_Chk{sgn}_{k}", (x_a, yy, z0 + banner_h / 2), (side_w, banner_h), mat_c, up=False, flip=(k == 1))
        nx = max(2, int(round((2 * half) / 0.14)))
        _checker_quad(col, f"{name}_Line", (cx, cy, zg + 0.010), (2 * half, 0.28), mat_c, up=True, nx=nx, ny=2)
    return g


def _checker_material():
    mat = bpy.data.materials.get("Mat_S5_Checker")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("Mat_S5_Checker")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    attr = nt.nodes.new('ShaderNodeAttribute')
    attr.attribute_type = 'GEOMETRY'
    attr.attribute_name = "pcol"
    nt.links.new(attr.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    bsdf.inputs['Roughness'].default_value = 0.6
    return mat


def _checker_quad(col, name, c, size, mat, up=False, nx=None, ny=3, flip=False):
    """A flat black / white chequered rectangle: vertical (plane XZ) or lying on the snow (plane XY); colours on the faces."""
    w, h = size
    nx = nx or max(2, int(round(w / (h / ny))))
    bm = bmesh.new()
    lay = bm.loops.layers.color.new("pcol")
    for i in range(nx):
        for j in range(ny):
            x0_, x1_ = c[0] - w / 2 + w * i / nx, c[0] - w / 2 + w * (i + 1) / nx
            y0_, y1_ = -h / 2 + h * j / ny, -h / 2 + h * (j + 1) / ny
            if up:
                vs = [bm.verts.new((x0_, c[1] + y0_, c[2])), bm.verts.new((x1_, c[1] + y0_, c[2])),
                      bm.verts.new((x1_, c[1] + y1_, c[2])), bm.verts.new((x0_, c[1] + y1_, c[2]))]
            else:
                vs = [bm.verts.new((x0_, c[1], c[2] + y0_)), bm.verts.new((x1_, c[1], c[2] + y0_)),
                      bm.verts.new((x1_, c[1], c[2] + y1_)), bm.verts.new((x0_, c[1], c[2] + y1_))]
            f = bm.faces.new(vs)
            v_ = (0.05, 0.05, 0.06, 1.0) if (i + j) % 2 == 0 else (0.96, 0.96, 0.96, 1.0)
            for l in f.loops:
                l[lay] = v_
    return _finish(col, bm, name, [mat])


def build_summit(col, ground, rng):
    zat = lambda x, y: ground.z(x, y, default=SUMMIT_Z)
    gx, gy = GATE
    build_gate(col, ground, "Start_Gate", gx, gy, 0.95, "START", (0.85, 0.12, 0.10), banner_w=0.9, banner_h=0.40)
    for i in range(12):                                          # flags: only on the open snow around the plateau (not on the deck / walking lines)
        for _try in range(30):
            x, y = gx + rng.uniform(-4.2, 3.0), gy + rng.uniform(-0.8, 4.2)
            if 0.45 < x < 3.8 and -3.4 < y < -0.1:               # deck + station
                continue
            if -0.9 < x < 2.2 and -4.9 < y < -2.4:               # walking lines, rack, gate
                continue
            break
        fl = build_trail_flag(col, f"Summit_Flag_{i}", (x, y, zat(x, y)), srgb=rng.choice(((0.9, 0.15, 0.12), (0.15, 0.3, 0.9), (0.95, 0.75, 0.1))), h=0.2)
        animate_sway(fl, amp_deg=9.0, period_s=0.9, phase=i * 0.7, axis=1)
    build_chalet(col, "Summit_Hut", (-3.5, 3.0, zat(-3.5, 3.0) - 0.003), rot_z=math.radians(50), w=0.9, d=0.55, h=0.3, scale=1.5, sign=["2400 M"], mat_wall=(0.45, 0.28, 0.14))
    build_trail_sign(col, "Summit_Sign_1", (gx - 1.5, gy + 0.9, zat(gx - 1.5, gy + 0.9)), rot_z=math.pi - 0.3, colour=(0.85, 0.12, 0.1), scale=2.2)
    build_trail_sign(col, "Summit_Sign_2", (gx - 2.3, gy + 0.6, zat(gx - 2.3, gy + 0.6)), rot_z=math.pi + 0.3, colour=(0.05, 0.05, 0.08), scale=2.2)
    return (gx, gy)


def build_forest(col, ground, rng):
    masters = [build_pine_tree(col, f"S5Pine_Master_{i}", (0, 0, -80), height=1.0, snow_covered=True) for i in range(6)]
    pts = []
    for nm, seg in SEG.items():
        p, _ = sample_path(FOREST_SEG.get(nm, seg), step=0.5)
        pts += [(q.x, q.y) for q in p]
    pts = np.array(pts)
    pts_now = np.array([(q.x, q.y) for nm in ('C', 'D') for q in sample_path(SEG[nm], step=0.5)[0]])
    placed = []
    n, tries = 0, 0
    while n < 1300 and tries < 24000:
        tries += 1
        x = rng.uniform(-33, 33)
        y = rng.uniform(-170.0, 4.0)
        z = ground.z(x, y, default=-9)
        if z < -5:
            continue
        dmin = float(np.sqrt(((pts[:, 0] - x) ** 2 + (pts[:, 1] - y) ** 2).min()))
        if dmin < 2.5:                                       # nothing stands on a groomed ribbon (half-width up to 1.7) or right at its edge
            continue
        if y > -95 and z > 17.5:
            continue
        if y > -12 and abs(x) < 14:
            continue
        if lift_dist(x, y) < 2.0:
            continue
        if _in_zone(x, y, 0.8):
            continue
        if y < -138 and abs(x) < 15:
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < 0.25 for px, py in placed[-90:]):
            continue
        placed.append((x, y))
        h = rng.uniform(0.45, 1.25)
        yaw = rng.uniform(0, 6.28)
        n += 1
        if float(np.sqrt(((pts_now[:, 0] - x) ** 2 + (pts_now[:, 1] - y) ** 2).min())) < 2.5:
            continue
        o = bpy.data.objects.new(f"S5Pine_{n - 1}", masters[(n - 1) % 6].data)
        col.objects.link(o)
        o.scale = (h, h, h)
        o.location = (x, y, z - 0.01)
        o.rotation_euler = (0, 0, yaw)
    for m in masters:
        m.scale = (0.0001,) * 3
    print(f"[S05] trees {n}")


def build_ascent_dressing(col, ground, rng):
    """Pines, drifts, chalets and rocks along the whole gondola line so the ride has something to look at."""
    (x0, y0), (x1, y1) = LIFT_LINE[1], LIFT_LINE[0]
    masters = [build_pine_tree(col, f"S5Asc_Master_{i}", (0, 0, -80), height=1.0, snow_covered=True) for i in range(4)]
    n, tries, placed = 0, 0, []
    while n < 340 and tries < 14000:
        tries += 1
        y = rng.uniform(-38.0, -1.0)
        tt = (y - y0) / (y1 - y0)
        cx = x0 + (x1 - x0) * tt
        side = rng.choice((-1, 1))
        x = cx + side * rng.uniform(2.0, 9.5) + (0.6 if side > 0 else 0.0)
        if y > -9.0 and abs(x - GATE[0]) < 5.0:
            continue
        if _in_zone(x, y, 0.8):
            continue
        if abs(x - 2.7) < 1.8 and abs(y + 5.0) < 2.5:
            continue
        if piste_dist(x, y) < 2.5 or lift_dist(x, y) < 2.0:
            continue
        z = ground.z(x, y, default=-9)
        if z < -5 or any((x - px) ** 2 + (y - py) ** 2 < 0.20 for px, py in placed[-60:]):
            continue
        placed.append((x, y))
        o = bpy.data.objects.new(f"S5Asc_Pine_{n}", masters[n % 4].data)
        col.objects.link(o)
        h = rng.uniform(0.5, 1.3)
        o.scale = (h, h, h)
        o.location = (x, y, z - 0.01)
        o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        n += 1
    for m in masters:
        m.scale = (0.0001,) * 3
    for i in range(9):
        for _try in range(60):
            y = -6.0 - 3.6 * i + rng.uniform(-1.2, 1.2)
            tt = (y - y0) / (y1 - y0)
            cx = x0 + (x1 - x0) * tt
            side = rng.choice((-1, 1))
            x = cx + side * rng.uniform(3.8, 8.5) + (0.6 if side > 0 else 0.0)
            if piste_dist(x, y) > 3.9 and lift_dist(x, y) > 3.0 and not _in_zone(x, y, 1.0):       # a chalet is ~1.5 BU wide: its walls must stay clear of the piste edge
                break
        else:
            continue
        build_chalet(col, f"S5Asc_Chalet_{i}", (x, y, ground.z(x, y, default=0.0) - 0.003), rot_z=math.radians(90 * side + rng.uniform(-20, 20)),
                     w=rng.uniform(0.6, 0.9), d=rng.uniform(0.4, 0.55), h=rng.uniform(0.22, 0.32), scale=rng.uniform(1.1, 1.6),
                     mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.58, 0.24, 0.16))))
    for i in range(16):
        ln = rng.uniform(1.0, 2.2)
        for _try in range(60):
            y = rng.uniform(-37.0, -3.0)
            tt = (y - y0) / (y1 - y0)
            cx = x0 + (x1 - x0) * tt
            side = rng.choice((-1, 1))
            x = cx + side * rng.uniform(1.8, 7.0) + (0.6 if side > 0 else 0.0)
            if piste_dist(x, y) > 1.9 + 0.5 * ln and lift_dist(x, y) > 1.4 + 0.5 * ln and not _in_zone(x, y, 0.6):
                break
        else:
            continue
        snow_drift(col, f"S5Asc_Drift_{i}", (x, y, 0.0), ln, rng.uniform(0.6, 1.2), rng.uniform(0.10, 0.22),
                   rot=rng.uniform(0, 3.14), seed=i + 3, material=get_snow_material(), ground=ground)


def build_rocks(col, ground, rng):
    bm = bmesh.new()
    ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    for v in ret["verts"]:
        v.co = Vector((v.co.x * rng.uniform(0.8, 1.3), v.co.y * rng.uniform(0.8, 1.3), v.co.z * rng.uniform(0.5, 0.9)))
    tpl = _finish(col, bm, "S5Rock_TPL", [get_matte_material("Mat_Rock", (0.52, 0.53, 0.58), rough=0.9, bump_str=0.4)], smooth=False)
    pts = []
    for nm, seg in SEG.items():
        p, _ = sample_path(seg, step=0.6)
        pts += [(q.x, q.y) for q in p]
    pts = np.array(pts)
    n, tries = 0, 0
    while n < 260 and tries < 6000:
        tries += 1
        x, y = rng.uniform(-30, 30), rng.uniform(-150.0, 6.0)
        d = float(np.sqrt(((pts[:, 0] - x) ** 2 + (pts[:, 1] - y) ** 2).min()))
        if d < 2.5 or d > 9.0 or _in_zone(x, y, 0.6):
            continue
        z = ground.z(x, y, default=-9)
        if z < -5:
            continue
        o = bpy.data.objects.new(f"S5Rock_{n}", tpl.data)
        col.objects.link(o)
        r = rng.uniform(0.12, 0.55)
        o.scale = (r, r * rng.uniform(0.8, 1.2), r * 0.7)
        o.location = (x, y, z + r * 0.15)
        o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        n += 1
    tpl.scale = (0.0001,) * 3


_SNOW_ATTR_MATS = {}


def _grid_mesh(col, name, grid_xyz, mat, smooth=True):
    """grid_xyz: array (nu, nv, 3) -> quad mesh object."""
    nu, nv = grid_xyz.shape[:2]
    bm = bmesh.new()
    vs = [[bm.verts.new(tuple(grid_xyz[i, j])) for j in range(nv)] for i in range(nu)]
    for i in range(nu - 1):
        for j in range(nv - 1):
            bm.faces.new([vs[i][j], vs[i][j + 1], vs[i + 1][j + 1], vs[i + 1][j]])
    obj, _ = finalize_mesh(bm, name + "_Mesh", name, col, smooth=smooth)
    bm.free()
    obj.data.materials.append(mat)
    return obj


def _soft_route(pts, iters=3, min_gap=0.25):
    """Rider route control points: drop near-duplicates (they make the spline kink) and round the corners, ends kept."""
    P = [Vector((p[0], p[1])) for p in pts]
    Q = [P[0]]
    for p in P[1:-1]:
        if (p - Q[-1]).length >= min_gap:
            Q.append(p)
    Q.append(P[-1])
    for _ in range(iters):
        R = [Q[0]]
        for a, b in zip(Q[:-1], Q[1:]):
            R += [a.lerp(b, 0.25), a.lerp(b, 0.75)]
        R.append(Q[-1])
        Q = R
    return [(v.x, v.y) for v in Q]


LANE = 0.36                                    # capybara: west lane (west fork A), pigeon: east lane (east fork B) - they never cross
ROUTE_C = _soft_route(offset_polyline(T0, LANE) + A[1:] + T1C[1:] + C[1:])
ROUTE_P = _soft_route(offset_polyline(T0, -LANE) + B[1:] + T1[1:] + D[1:])


def _route_at(name, s):
    route, anchor = (ROUTE_C, A[0]) if name == 'A' else (ROUTE_P, B[0])
    path, cum = sample_path(route, step=0.05)
    i0 = min(range(len(path)), key=lambda i: (path[i].x - anchor[0]) ** 2 + (path[i].y - anchor[1]) ** 2)
    return _at(path, cum, cum[i0] + s)


def _lift_into_surface(rig, frames, gs, mesh_prefixes, airs):
    """Keep the rider out of the snow: on the given frames, raise the rig root by the deepest penetration of its body
    into the ground (sampler gs) and into the snow / kicker meshes named by mesh_prefixes (first hit from above).
    On the ground the lift is smoothed in time; inside a flight (airs: f0/f1 windows) it is applied as measured, so the
    smoothing never reaches back into the air.  The rig moves as one, so a plain z offset is exact."""
    scn = rig.users_scene[0]
    dg = scn.view_layers[0].depsgraph
    tops = []
    for o in scn.objects:
        if o.type == 'MESH' and o.name.startswith(mesh_prefixes) and "Flag" not in o.name:
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            tops.append((o, bvhtree.BVHTree.FromObject(o.evaluated_get(dg), dg),
                         (min(v.x for v in bb) - 0.3, max(v.x for v in bb) + 0.3, min(v.y for v in bb) - 0.3, max(v.y for v in bb) + 0.3)))
    meshes = [c for c in rig.children if c.type == 'MESH' and not c.name.startswith("S05_Snow") and "Hold" not in c.name and "Final" not in c.name]
    from core.compat import _fcurves_of
    fc = next((c for c in _fcurves_of(rig) if c.data_path == "location" and c.array_index == 2), None)
    f_keep = scn.frame_current
    base, need = {}, {}
    in_air = lambda f: any(a_['f0'] <= f <= a_['f1'] for a_ in airs)
    evaluate = set(f for f in frames if in_air(f)) | set(frames[::3])
    last = 0.0
    for f in frames:
        base[f] = fc.evaluate(f) if fc is not None else rig.location.z
        if f not in evaluate:
            need[f] = last
            continue
        scn.frame_set(f)
        dg.update()
        worst = 0.0
        for m in meshes:
            ev = m.evaluated_get(dg)
            W = ev.matrix_world
            vs_ = ev.data.vertices
            for k_ in range(0, len(vs_), 2):
                p = W @ vs_[k_].co
                g = gs.z(p.x, p.y, default=None)
                if g is not None and g - p.z > worst:
                    worst = g - p.z
                for o, t, (x0, x1, y0, y1) in tops:
                    if not (x0 <= p.x <= x1 and y0 <= p.y <= y1):
                        continue
                    hit = t.ray_cast(o.matrix_world.inverted() @ Vector((p.x, p.y, 90.0)), Vector((0.0, 0.0, -1.0)), 200.0)
                    if hit[0] is not None and (o.matrix_world @ hit[0]).z - p.z > worst:
                        worst = (o.matrix_world @ hit[0]).z - p.z
        need[f] = last = worst + 0.0008 if worst > 0.0 else 0.0
    ground = [f for f in frames if not in_air(f)]
    peak = {f: max(need[g] for g in ground if abs(g - f) <= 6) for f in ground}
    for f in frames:
        if in_air(f):
            off = need[f]
        else:
            sm = [peak[g] for g in ground if abs(g - f) <= 3]
            off = sum(sm) / len(sm)
        rig.location.z = base[f] + off
        rig.keyframe_insert(data_path="location", index=2, frame=f)
    scn.frame_set(f_keep)


def build_ramps(col, ground):
    """Snow kickers on the jump spots.  Size and steepness follow the trick that is performed (hop < spin < flip)."""
    out = []
    for k, (nm, sl, trick) in enumerate(KICKERS):
        sp = TRICKS[trick]
        p, d = _route_at(nm, sl)
        d = Vector((d.x, d.y, 0.0)).normalized()
        side = Vector((d.y, -d.x, 0.0))
        h, L, w = sp['h'], sp['L'], sp['w']
        ts = np.concatenate([np.linspace(-0.20, -0.02, 4), np.linspace(0.0, L, 36)])
        vs = np.linspace(-w, w, 19)
        grid = np.zeros((len(ts), len(vs), 3))
        for i, t in enumerate(ts):
            prof = h * max(0.0, 1.0 + t / 0.20) if t < 0 else h * (1.0 - t / L) ** 1.6
            for j, v in enumerate(vs):
                q = p - d * t + side * v
                u = abs(v) / w
                taper = 1.0 if u < 0.55 else 0.5 + 0.5 * math.cos(math.pi * (u - 0.55) / 0.45)
                grid[i, j] = (q.x, q.y, ground.z(q.x, q.y, default=0.0) + prof * taper + 0.012)
        out.append(_grid_mesh(col, f"S5_Kicker_{k}_{trick}", grid, get_snow_material()))
        # two marker flags on the lip corners (taller for bigger tricks)
        for sgn, srgb in ((-1, (0.95, 0.45, 0.05)), (1, (0.95, 0.45, 0.05))):
            q = p + side * (sgn * (w * 0.75))
            build_trail_flag(col, f"S5_KickerFlag_{k}_{sgn}", (q.x, q.y, ground.z(q.x, q.y, default=0.0) + h * 0.5), srgb=srgb, h=0.10 + 0.25 * h)
    return out


# The arch: a big snow table with a round tunnel through it.  West: a long take-off ramp (concave, 25 deg at the lip), then the flat
# top (the roof of the tunnel), then a landing slope down the east side (23 deg at the steepest).  The capybara takes off at the west lip
# and flies over the top, the pigeon rides through the tunnel and spins on a small kicker inside it.
ARCH = dict(R=0.45, deck=1.15, lip=1.30, xl=-1.0, xr=1.0, x_w=-5.4, x_e=5.2, depth=2.4, tk_lip=0.46, tk_h=0.13)


def _arch_profiles():
    A_ = ARCH
    R, deck, lip, xl, xr = A_['R'], A_['deck'], A_['lip'], A_['xl'], A_['xr']
    n = 34
    west = [(A_['x_w'], -0.15)]
    for i in range(n + 1):
        u = i / n
        west.append((A_['x_w'] + (xl - A_['x_w']) * u, lip * u ** 1.55))
    west += [(xl, deck), (0.0, deck), (0.0, 2 * R)]
    m = 32
    for i in range(1, m + 1):                                                  # left half of the tunnel: top -> bottom
        a = math.pi / 2 + math.pi * i / m
        west.append((R * math.cos(a), R + R * math.sin(a)))
    west.append((0.0, -0.15))
    east = [(0.0, -0.15), (0.0, 0.0)]
    for i in range(1, m + 1):                                                  # right half of the tunnel: bottom -> top
        a = 1.5 * math.pi + math.pi * i / m
        east.append((R * math.cos(a), R + R * math.sin(a)))
    east += [(0.0, deck), (xr, deck)]
    for i in range(1, n + 1):
        u = i / n
        east.append((xr + (A_['x_e'] - xr) * u, deck * (0.5 + 0.5 * math.cos(math.pi * u))))
    east.append((A_['x_e'], -0.15))
    return west, east


def build_arch(col, ground):
    west, east = _arch_profiles()
    D_ = ARCH['depth']
    zc = float(_profile_z(YS))
    sl = _profile_slope(YS)
    out = []
    mat = get_snow_material()
    mat_in = get_matte_material("Mat_S5_Tunnel_Snow", (0.66, 0.77, 0.92), rough=0.9)           # the inside of the tunnel lies in the shade: a cooler, darker snow
    mat_wall = get_matte_material("Mat_S5_Arch_Wall", (0.72, 0.82, 0.95), rough=0.9)
    m_ = 32
    n_ = 34
    circle = {"L": range(n_ + 4, n_ + 4 + m_), "R": range(1, m_ + 1)}
    for nm, prof in (("L", west), ("R", east)):
        bm = bmesh.new()
        rings = []
        for y in (YS + D_ / 2, YS - D_ / 2):
            rings.append([bm.verts.new((x, y, zc + sl * (y - YS) + z)) for x, z in prof])
        n = len(prof)
        for i in range(n):
            j = (i + 1) % n
            f_ = bm.faces.new([rings[0][i], rings[0][j], rings[1][j], rings[1][i]])
            f_.material_index = 1 if i in circle[nm] else 0
        for cap_ in (bm.faces.new(rings[0]), bm.faces.new(rings[1][::-1])):
            cap_.material_index = 2                                                          # the end walls: a little cooler, so the block reads against the snow
        obj, _ = finalize_mesh(bm, f"S5_Arch_{nm}_Mesh", f"S5_Arch_{nm}", col, smooth=False)
        bm.free()
        obj.data.materials.append(mat)
        obj.data.materials.append(mat_in)
        obj.data.materials.append(mat_wall)
        out.append(obj)
    return out


def arch_surface_z(x):
    """Height of the arch top surface above the pad plane at x (only for the capybara's line y = YS)."""
    A_ = ARCH
    if x < A_['x_w'] or x > A_['x_e']:
        return 0.0
    if x <= A_['xl']:
        return A_['lip'] * ((x - A_['x_w']) / (A_['xl'] - A_['x_w'])) ** 1.55
    if x <= A_['xr']:
        return A_['deck']
    u = (x - A_['xr']) / (A_['x_e'] - A_['xr'])
    return A_['deck'] * (0.5 + 0.5 * math.cos(math.pi * u))


def build_tunnel_kicker(col, ground):
    """A small snow kicker on the floor of the tunnel (the pigeon takes off from its lip, spins once and lands further inside)."""
    A_ = ARCH
    h, w = A_['tk_h'], 0.30
    y_in = YS + A_['depth'] / 2 - 0.05
    L_ramp = y_in - (YS + A_['tk_lip'])
    ts = np.concatenate([np.linspace(0.0, L_ramp, 20), np.linspace(L_ramp + 0.02, L_ramp + 0.22, 6)])
    xs = np.linspace(-w, w, 15)
    grid = np.zeros((len(ts), len(xs), 3))
    for i, t in enumerate(ts):
        prof = h * (t / L_ramp) ** 1.4 if t <= L_ramp else h * max(0.0, 1.0 - (t - L_ramp) / 0.20)
        y = y_in - t
        for j, x in enumerate(xs):
            u = abs(x) / w
            taper = 0.5 + 0.5 * math.cos(math.pi * u)
            grid[i, j] = (x, y, ground.z(x, y, default=0.0) + prof * taper + 0.004)
    return _grid_mesh(col, "S5_Tunnel_Kicker", grid, get_snow_material())


def build_finish(col, ground):
    build_gate(col, ground, "Finish_Gate", FIN[0], FIN[1], 1.3, "FINISH", (0.08, 0.08, 0.10), hang=0.55, banner_w=1.0, banner_h=0.50, checker=True)
    for sx in (-1.3, 1.3):                                         # flags on the outside of the posts
        zg = ground.z(FIN[0] + sx * 1.12, FIN[1], default=0.0)
        build_trail_flag(col, f"Finish_Flag_{sx}", (FIN[0] + sx * 1.12, FIN[1] + 0.05, zg), srgb=(0.95, 0.95, 0.95), h=0.9)


PISTE_RED, PISTE_ORANGE = (0.86, 0.10, 0.09), (0.97, 0.52, 0.06)
STEEP_ON, STEEP_OFF = 0.215, 0.195            # terrain gradient above which the edge line turns red (below: orange), with a hysteresis


def _piste_material():
    name = "Mat_S5_Piste_v2"
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    attr = nt.nodes.new('ShaderNodeAttribute')
    attr.attribute_type = 'GEOMETRY'
    attr.attribute_name = "pcol"
    nt.links.new(attr.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    bsdf.inputs['Roughness'].default_value = 0.78
    try:
        bsdf.inputs['Specular IOR Level'].default_value = 0.25
    except KeyError:
        pass
    return mat


def build_piste(col, ground):
    """Groomed ribbons along every line: WHITE rolled snow (fine corduroy stripes) with a crisp coloured edge line - RED on the steep
    stretches, ORANGE on the gentle ones (one colour per stretch, chosen from the terrain gradient, never both).  Where two ribbons meet
    (the forks / merges) the later one is trimmed so nothing is drawn twice, edge lines never run across another piste, and the
    poles stand only on the outside edges."""
    masters = {rgb: build_trail_flag(col, f"S5_PisteMaster_{k}", (0, 0, -80), srgb=rgb, h=0.15) for k, rgb in enumerate((PISTE_RED, PISTE_ORANGE))}
    order = list(PISTE_HW)
    info = {}
    for rank, nm in enumerate(order):
        path, cum = sample_path(SEG[nm], step=0.25)
        n = len(path)
        zs = [ground.z(q.x, q.y, default=0.0) for q in path]
        grad = []
        for i in range(n):
            q = path[i]
            gx = (ground.z(q.x + 0.4, q.y, default=zs[i]) - ground.z(q.x - 0.4, q.y, default=zs[i])) / 0.8
            gy = (ground.z(q.x, q.y + 0.4, default=zs[i]) - ground.z(q.x, q.y - 0.4, default=zs[i])) / 0.8
            grad.append(math.hypot(gx, gy))
        k_ = 8
        grad = [sum(grad[max(0, i - k_):i + k_ + 1]) / len(grad[max(0, i - k_):i + k_ + 1]) for i in range(n)]
        steep, st = [], False
        for g_ in grad:
            st = (g_ > STEEP_OFF) if st else (g_ > STEEP_ON)
            steep.append(st)
        i = 0
        while i < n:                                                  # no flicker: a stretch shorter than 6 BU takes its neighbour's colour
            j = i
            while j < n and steep[j] == steep[i]:
                j += 1
            if (cum[min(j, n) - 1] - cum[i]) < 6.0 and i > 0:
                for t in range(i, j):
                    steep[t] = steep[i - 1]
            i = j
        curv = []
        for i in range(n):
            a, b = max(0, i - 4), min(n - 1, i + 4)
            da, db_ = path[i] - path[a], path[b] - path[i]
            curv.append((da.x * db_.y - da.y * db_.x) / max(1e-4, da.length * db_.length))
        info[nm] = dict(path=path, cum=cum, zs=zs, steep=steep, curv=curv, rank=rank, hw=PISTE_HW[nm],
                        xy=np.array([(q.x, q.y) for q in path]))

    def dist_to(nm_, x, y):
        P = info[nm_]['xy']
        return float(np.sqrt(((P[:, 0] - x) ** 2 + (P[:, 1] - y) ** 2).min()))

    n_pole = 0
    # lateral sample positions: a crisp edge line (0.88..1.0 of the half-width) and a narrow white-to-line ramp
    US = [-1.0, -0.97, -0.94, -0.74, -0.52, -0.26, 0.0, 0.26, 0.52, 0.74, 0.94, 0.97, 1.0]
    for nm in order:
        I = info[nm]
        path, cum, hw0 = I['path'], I['cum'], I['hw']
        others = [o for o in order if o != nm]
        n = len(path)
        bm = bmesh.new()
        lay = bm.loops.layers.color.new("pcol")
        vcol = {}
        prev = None
        prev_ok = None
        next_pole = 1.0
        for i in range(n):
            q = path[i]
            if abs(q.x) < 6.4 and abs(q.y - YS) < 1.9:               # the arch has its own surface
                prev = None
                continue
            d = path[min(n - 1, i + 1)] - path[max(0, i - 1)]
            d.z = 0.0
            d.normalize()
            side = Vector((d.y, -d.x, 0.0))
            hw = hw0
            edge_rgb = PISTE_RED if I['steep'][i] else PISTE_ORANGE
            row, inside = [], []
            for uu in US:
                c = q + side * (uu * hw)
                v = bm.verts.new((c.x, c.y, ground.z(c.x, c.y, default=I['zs'][i]) + (0.011 if abs(uu) > 0.96 else 0.004) + 0.0007 * I['rank']))      # the edge line sits higher: bumps of the snow cut it into dashes
                row.append(v)
                # inside the body of another (earlier or later) ribbon: this vertex must never carry an edge colour
                ins = any(dist_to(o, c.x, c.y) < info[o]['hw'] * 0.80 for o in others)
                inside.append(any(dist_to(o, c.x, c.y) < info[o]['hw'] * 0.97 and info[o]['rank'] < I['rank'] for o in others))
                if abs(uu) >= 0.965 and not ins:
                    cc = edge_rgb
                else:
                    cc = (0.965, 0.975, 1.0)
                    if abs(uu) > 0.5 or abs(uu) < 0.01:
                        pass
                    if int(round((uu + 1.0) * 3.0)) % 2:
                        cc = tuple(0.975 * x_ for x_ in cc)                                   # corduroy stripes
                    if abs(curv_i := I['curv'][i]) > 0.02 and uu * (1.0 if curv_i > 0 else -1.0) < -0.3:
                        cc = tuple(0.96 * x_ for x_ in cc)                                    # a little shade on the outside of a turn
                vcol[v] = cc
            if prev is not None:
                for j in range(len(US) - 1):
                    if all(inside[j:j + 2]) and all(prev_ok[j:j + 2]):                         # the quad lies completely inside an earlier ribbon: not drawn twice
                        continue
                    bm.faces.new([prev[j], prev[j + 1], row[j + 1], row[j]])
            prev, prev_ok = row, inside
            if cum[i] >= next_pole:                                                         # edge poles (only on the outside of the piste, never on another one)
                next_pole += 3.0
                for sg in (-1, 1):
                    c = q + side * (sg * (hw + 0.10))
                    if _in_zone(c.x, c.y, 0.0) or any(dist_to(o, c.x, c.y) < info[o]['hw'] + 0.25 for o in others):
                        continue
                    if abs(c.x) < 6.8 and abs(c.y - YS) < 2.2:
                        continue
                    o = bpy.data.objects.new(f"S5_Pole_{nm}_{n_pole}", masters[edge_rgb].data)
                    col.objects.link(o)
                    o.location = (c.x, c.y, ground.z(c.x, c.y, default=0.0))
                    n_pole += 1
        for f in bm.faces:
            for l in f.loops:
                l[lay] = (*vcol[l.vert], 1.0)
        obj, _ = finalize_mesh(bm, f"S5_Piste_{nm}_Mesh", f"S5_Piste_{nm}", col, smooth=False)
        bm.free()
        obj.data.materials.append(_piste_material())
        obj.visible_shadow = False
        if nm in ('A', 'B', 'C', 'D'):                                                      # sign at the start of the descent (colour of the edge line there)
            q, d = _at(path, cum, 1.2)
            sd = Vector((d.y, -d.x, 0.0))
            c = q + sd * (hw0 + 0.35)
            rgb = PISTE_RED if I['steep'][min(n - 1, 5)] else PISTE_ORANGE
            build_trail_sign(col, f"S5_PisteSign_{nm}", (c.x, c.y, ground.z(c.x, c.y, default=0.0)), rot_z=math.pi, colour=rgb, scale=2.0)
    g_all = [g for nm in order for g in info[nm]['steep']]
    print(f"[S05] piste ribbons built, {n_pole} edge poles; steep stretches {sum(g_all) / len(g_all) * 100:.0f}% of the length")


def build_base_village(col, ground, rng):
    for i in range(22):
        for row, yy in enumerate((-148.0 - VSH, -153.0 - VSH, -159.0 - VSH)):
            x = -14.0 + 1.35 * i + rng.uniform(-0.2, 0.2)
            y = yy + rng.uniform(-0.3, 0.3)
            if abs(x) < 3.2 and row == 0:
                continue
            build_chalet(col, f"Base_{i}_{row}", (x, y, ground.z(x, y) - 0.003), rot_z=math.radians((0 if row == 0 else 180) + rng.uniform(-8, 8)),
                         w=rng.uniform(0.55, 0.9), d=rng.uniform(0.4, 0.6), h=rng.uniform(0.22, 0.34), scale=rng.uniform(1.1, 1.7),
                         mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.33, 0.22, 0.16), (0.58, 0.24, 0.16))))
    build_xmas_tree(col, "Plaza_Tree", (0.0, -149.0 - VSH, ground.z(0.0, -149.0 - VSH)), height=1.1, seed=9)
    for i in range(6):
        x = -3.0 + i * 1.2
        build_xmas_tree(col, f"Plaza_Tree_{i}", (x, -146.5 - VSH, ground.z(x, -146.5 - VSH)), height=0.5, seed=20 + i)


def _frame_of_s(s_fn, s, lo, hi):
    a, b = float(lo), float(hi)
    for _ in range(40):
        m = (a + b) / 2
        if s_fn(m) < s:
            a = m
        else:
            b = m
    return int(round((a + b) / 2))


def build_scene_05(hero_lib):
    animation.set_smooth(True)
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Summit_Sky", horizon_srgb=(0.66, 0.80, 0.97), zenith_srgb=(0.30, 0.55, 0.95), strength=1.0)
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, motion_blur=True, world=world, fog_density=0.0)
    first, last = story_range()
    rng = random.Random(505)
    yield_deck.clear()
    col_env = make_collection("01_Environment", scene.collection)
    col_chars = make_collection("02_Heroes", scene.collection)
    col_cams = make_collection("03_Cameras_Lights", scene.collection)
    col_fx = make_collection("04_FX", scene.collection)
    col_life = make_collection("05_Life", scene.collection)

    slope = build_terrain(col_env)
    g0 = GroundSampler([slope])
    wheels5 = build_stations_and_lift(col_env, g0)
    ramps = build_ramps(col_env, g0)
    arch = build_arch(col_env, g0)
    tkick = build_tunnel_kicker(col_env, g0)
    ground = GroundSampler([slope] + yield_deck + ramps + arch + [tkick])
    ground_p = GroundSampler([slope] + yield_deck + ramps + [tkick])        # the pigeon rides INSIDE the arch: its ground has no roof
    zat = lambda x, y: ground.z(x, y, default=SUMMIT_Z)
    gate = build_summit(col_env, ground, rng)
    build_forest(col_env, ground, rng)
    build_rocks(col_env, ground, rng)
    build_base_village(col_env, ground, rng)
    build_ascent_dressing(col_env, ground, rng)
    build_finish(col_env, ground)
    build_piste(col_env, GroundSampler([slope] + yield_deck + arch + [tkick]))
    piste_objs = [o for o in col_env.objects if o.name.startswith("S5_Piste_")]
    ground_r = GroundSampler([slope] + yield_deck + ramps + arch + [tkick] + piste_objs)
    ground_rp = GroundSampler([slope] + yield_deck + ramps + [tkick] + piste_objs)

    sun_data = bpy.data.lights.new("S05_Sun", type='SUN')
    sun_data.energy = 4.0
    sun_data.color = (1.0, 0.95, 0.88)
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("S05_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(50.0), math.radians(-20.0), math.radians(35.0))
    col_cams.objects.link(sun_obj)
    snow_objs = create_falling_snow_system(col_fx, "S05_Snow", seed=55, fall_speed=0.35, wind=(0.55, 0.05, 0.0), flake_radius=0.0032, density=0.9)
    # day -> dusk, so the cross-dissolve into the evening market (scene 6) is a smooth match instead of a day/night jump
    F_DUSK0 = 4500
    animate_world_dusk(world, F_DUSK0, last, (0.50, 0.28, 0.36), (0.04, 0.06, 0.20), brightness=0.55)
    set_key_interp('LINEAR')
    for f_, e_, c_ in ((F_DUSK0, 4.0, (1.0, 0.95, 0.88)), (last, 0.9, (0.55, 0.65, 1.0))):
        sun_data.energy = e_
        sun_data.color = c_
        sun_data.keyframe_insert("energy", frame=timing.T(f_))
        sun_data.keyframe_insert("color", frame=timing.T(f_))
    set_key_interp('BEZIER')

    # ------------------------------------------------------------------ gondola cabins (one endless loop)
    set_key_interp('BEZIER')
    V = 0.9 / 24.0
    F_STOP = 930

    def Vc(f):
        if f < 850:
            return V
        if f < F_STOP:
            return V * (1 - (f - 850) / (F_STOP - 850.0))
        if f < 1060:
            return 0.0
        return 0.25 * V

    Dacc = [0.0]
    for f in range(1, last + 2):
        Dacc.append(Dacc[-1] + Vc(f))
    Dof = lambda f: Dacc[max(0, min(len(Dacc) - 1, int(f)))]
    HERO_D0 = LOOP.L - 0.03 - Dof(F_STOP)
    for w_ in wheels5:                                   # both wheels turn with the cable: they stop and start with the cabins
        spin_wheel(w_, sorted(set(list(range(first, last + 1, 4)) + [last])), Dof, LOOP.R)

    def cab_frame(i, f):
        p_, y_, l_ = LOOP.pose(HERO_D0 + i * (LOOP.TOT / N_CAB) + Dof(f))
        return p_, y_ + math.pi, l_          # front glass looks along the direction of travel
    cab_cols = [(0.80, 0.10, 0.10), (0.1, 0.35, 0.8), (0.1, 0.55, 0.3), (0.9, 0.65, 0.1)]
    cabs = []
    for i in range(N_CAB):
        c = build_gondola_cabin(col_life if i else col_chars, f"S05_Cab{i}", cab_cols[i % 4], tight=True, doorway=True)
        cabs.append(c)
        prev_yaw = None
        for f in range(first, last + 1, 8):
            p, yaw, line = cab_frame(i, f)
            yaw = unwrap_yaw(prev_yaw, yaw)
            prev_yaw = yaw
            wind = min(1.0, max(0.0, f / 120.0)) * (1.0 if f < 940 else 0.5)
            kf_obj(c, f, loc=(p.x, p.y, p.z - CAB_DROP),
                   rot=(0.035 * wind * math.sin(f * 0.07 + i), 0.05 * wind * math.sin(f * 0.043 + 1.7 * i) + 0.015, yaw))
        if i:
            for k, lx in enumerate((-0.07, 0.07)):
                if rng.random() < 0.35:
                    continue
                pr = random_person(col_life, f"S05_Pax{i}_{k}", rng, pose="sit", scale=0.8)
                pr["root"].parent = c
                pr["root"].location = (lx, -0.065, 0.05)
                pr["root"].rotation_euler = (0, 0, math.pi)
    hide_snow_in_boxes(snow_objs, cabs)                  # closed cabins: no snow flies in through the glass / roof
    cab0 = cabs[0]
    animate_gondola_doors(cab0, [(first, 0.0), (F_STOP - 6, 0.0), (F_STOP + 12, 1.0), (F_STOP + 110, 1.0), (F_STOP + 134, 0.0), (last, 0.0)])
    timing.add_event("gondola", first, dur=950)

    # ------------------------------------------------------------------ heroes
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S05", location=(0, 0, 0), rot_z=math.pi)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S05", location=(0, 0, 0), rot_z=math.pi)
    rig_hat, _ = hero_lib.spawn_hat(scene, col_chars, "S05")
    rig_poncho, _ = hero_lib.spawn_poncho(scene, col_chars, "S05")
    attach_hat_to_pigeon(rig_hat, rig_pigeon, influence=1.0)
    attach_poncho_to_capybara(rig_poncho, rig_capy, influence=1.0)

    def cab_world(f, lx, ly, lz, i=0):
        p, yaw, _ = cab_frame(i, f)
        c, s = math.cos(yaw), math.sin(yaw)
        return Vector((p.x + lx * c - ly * s, p.y + lx * s + ly * c, p.z - CAB_DROP + lz))
    SEAT_P, SEAT_C = (-0.065, -0.070, 0.050), (0.065, -0.070, 0.050)
    TAIL_TUCK = math.radians(105.0)                # tail folded up inside the cabin so it stays clear of the back panel
    pose_pigeon_seated(rig_pigeon, first, leg_angle=1.18, lean=0.06, tail_tuck=TAIL_TUCK)
    pose_capybara_seated(rig_capy, first, lean=0.03)
    p1, y1, _ = cab_frame(0, first)
    cab_mat = Matrix.Translation(Vector((p1.x, p1.y, p1.z - CAB_DROP))) @ Matrix.Rotation(y1, 4, 'Z')
    for rig, sl in ((rig_pigeon, SEAT_P), (rig_capy, SEAT_C)):
        con = rig.constraints.new('CHILD_OF')
        con.name = "RideCab"
        con.target = cab0
        con.inverse_matrix = cab_mat.inverted()
        kf_constraint(rig, "RideCab", first, 1.0)
        kf_obj(rig, first, loc=tuple(cab_world(first, *sl)), rot=(0, 0, math.pi))
    P_OUT, C_OUT = 944, 962                      # the pigeon (west seat) steps out first, the capybara follows through the same side door
    for rig, sl, f_ in ((rig_pigeon, SEAT_P, P_OUT), (rig_capy, SEAT_C, C_OUT)):
        kf_constraint(rig, "RideCab", f_ - 1, 1.0)
        kf_obj(rig, f_ - 1, loc=tuple(cab_world(first, *sl)), rot=(0, 0, math.pi))      # still carried by the cabin: its own offset (the world place here threw it away for one frame)
        kf_constraint(rig, "RideCab", f_, 0.0)
        kf_obj(rig, f_, loc=tuple(cab_world(F_STOP, *sl)), rot=(0, 0, math.pi))
    for f in range(first, P_OUT, 10):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 * math.sin(sec * 1.4), 0.0, 0.30 * math.sin(sec * 0.6)))
    for f in range(first, C_OUT, 10):
        sec = f / 24.0
        kf_bone(rig_capy, "head", f, rot=(0.05 * math.cos(sec * 1.3), 0.0, -0.25 * math.sin(sec * 0.5)))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.2 * math.sin(sec * 3.0), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.2 * math.sin(sec * 3.0), 0.0))
    top_p = lift_cable(1.0)
    bot_ch = lift_cable(BOARD_S) + Vector((1.9, 0.0, 0.0))

    # ---- walking: speed ~0.35 BU/s (the old 1 BU/s with 26 steps/s looked like fast-forward), long strides, no strobing
    from core.animation import animate_pigeon_walk, animate_capybara_walk

    def walk_to(A_, f0, pts, v=0.0145, start_yaw=None):
        L_ = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip([A_.pos] + list(pts[:-1]), pts))
        f1_ = f0 + max(24, int(round(L_ / v)))
        fn = animate_pigeon_walk if A_.kind == "pigeon" else animate_capybara_walk
        last_ = fn(A_.rig, f0, f1_, [A_.pos] + [(p[0], p[1], 0.0) for p in pts], ground=A_.g, step_frames=2,
                   stride_len=0.17 if A_.kind == "pigeon" else 0.15, start_yaw=start_yaw)
        A_.pos = (last_[0], last_[1], 0.0)
        A_.yaw = last_[3]
        return f1_

    # ---- leaving the cabin SIDEWAYS through the open door (west wall), then across the deck to the gear rack next to the start gate
    DOOR_LX = -0.19
    # each hero stands pressed against its gear: the body front (pigeon beak/chest 0.065, capybara 0.033 ahead of the rig origin) touches the gear's north face
    SP = {"pigeon": (RACK[0] + 0.12, RACK[1] + 0.162), "capy": (RACK[0] - 0.12, RACK[1] + 0.142)}
    ACT, END_W = {}, {}
    for rig, kind, sl, f0 in ((rig_pigeon, "pigeon", SEAT_P, P_OUT), (rig_capy, "capy", SEAT_C, C_OUT)):
        a = cab_world(F_STOP, *sl)
        stand = cab_world(F_STOP, -0.085, -0.02, 0.008)
        door = cab_world(F_STOP, DOOR_LX - 0.04, -0.02, 0.0)
        door.z = zat(door.x, door.y) + 0.004
        if kind == "pigeon":
            pose_pigeon_seated(rig, f0, leg_angle=1.18, lean=0.06, tail_tuck=TAIL_TUCK)
            pose_pigeon_seated(rig, f0 + 14, leg_angle=0.0, lean=0.0, tail_tuck=0.0)
            key_pigeon_root_drop(rig, f0 + 14, 0.0)
            for b in ("leg.L", "leg.R", "foot.L", "foot.R", "pelvis", "wing_upper.L", "wing_upper.R"):
                kf_bone(rig, b, f0 + 14, rot=(0.0, 0.0, 0.0))
        else:
            pose_capybara_seated(rig, f0, lean=0.03)
            for b in ("foot.L", "foot.R", "arm.L", "arm.R", "body"):
                kf_bone(rig, b, f0 + 14, rot=(0.0, 0.0, 0.0))
        for k in range(0, 17, 2):                                   # seat -> standing on the cabin floor, turning to the door
            e = (k / 16.0) ** 2 * (3 - 2 * k / 16.0)
            pos = a.lerp(stand, e)
            pos.z += math.sin(math.pi * e) * 0.010
            kf_obj(rig, f0 + k, loc=tuple(pos), rot=(0, 0, math.pi + 0.5 * math.pi * e))
        for k in range(0, 9, 2):                                    # through the door, one small step down onto the deck
            e = (k / 8.0) ** 2 * (3 - 2 * k / 8.0)
            pos = stand.lerp(door, e)
            kf_obj(rig, f0 + 16 + k, loc=tuple(pos), rot=(0, 0, 1.5 * math.pi))
        ACT[kind] = Actor(rig, kind, (door.x, door.y), 1.5 * math.pi, ground)
    top_deck_s = RACK[1] + 0.9
    END_W["pigeon"] = walk_to(ACT["pigeon"], P_OUT + 25, [(top_p.x - 0.30, top_deck_s), SP["pigeon"]], start_yaw=1.5 * math.pi)
    END_W["capy"] = walk_to(ACT["capy"], C_OUT + 25, [(top_p.x - 0.64, top_deck_s), SP["capy"]], start_yaw=1.5 * math.pi)
    PA, CA = ACT["pigeon"], ACT["capy"]
    print("[S05] walk to the rack ends", END_W)
    T_PK = max(END_W.values()) + 6
    gx, gy = gate
    timing.add_event("steps", P_OUT + 25, dur=T_PK - P_OUT - 25)

    # ---- the gear rack: the heroes take their gear, carry it to the start spot, put it down, step into it
    zr = zat(RACK[0], RACK[1])
    wood_m = get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22))
    build_chalet(col_env, "Rental_Stand", (-2.2, -3.4, zat(-2.2, -3.4) - 0.003), rot_z=-math.pi / 2,
                 w=0.9, d=0.55, h=0.28, scale=1.3, sign=["RENTAL"], mat_wall=(0.50, 0.25, 0.12))
    bmr = bmesh.new()
    for dx in (-0.35, 0.35):
        _box_to_bm(bmr, (dx, 0.0, 0.10), (0.02, 0.02, 0.20), 0)
    _box_to_bm(bmr, (0, 0.0, 0.19), (0.74, 0.02, 0.02), 0)
    _box_to_bm(bmr, (0, 0.0, 0.07), (0.74, 0.02, 0.02), 0)
    _finish(col_env, bmr, "Rental_Rack", [wood_m], loc=(RACK[0], RACK[1], zr))
    board = build_snowboard_capy(col_life, "S05_Snowboard", scale=1.6)
    skis = build_ski_pair(col_life, "S05_Skis", scale=1.4, srgb=(0.92, 0.18, 0.12))
    POLE_S = 1.05
    poles = [build_ski_pole(col_life, f"S05_Pole{t}", scale=POLE_S) for t in "LR"]
    board.parent = rig_capy
    board.location = (0, 0, 0)
    board.rotation_euler = (0, 0, -math.pi / 2)
    skis.parent = rig_pigeon
    skis.location = (0, 0, 0)
    set_key_interp('BEZIER')
    HIDE = (0.0001,) * 3
    SC = {"capy": 1.6, "pigeon": 1.4}
    # copies: on the rack (world), in the hands (child of the hero), lying in front of the feet (child of the hero)
    board_r = bpy.data.objects.new("S05_Snowboard_Rack", board.data)
    skis_r = bpy.data.objects.new("S05_Skis_Rack", skis.data)
    board_h = bpy.data.objects.new("S05_Snowboard_Hold", board.data)
    skis_h = bpy.data.objects.new("S05_Skis_Hold", skis.data)
    for o_ in (board_r, skis_r, board_h, skis_h):
        col_life.objects.link(o_)
    board_h.parent, skis_h.parent = rig_capy, rig_pigeon
    kf_obj(board_r, first, loc=(RACK[0] - 0.12, RACK[1] + 0.05, zr + 0.05), rot=(-1.30, 0, -0.2), scale=(1.6,) * 3)
    kf_obj(skis_r, first, loc=(RACK[0] + 0.12, RACK[1] + 0.05, zr + 0.05), rot=(-1.30, 0, 0.2), scale=(1.4,) * 3)
    for o_, kind in ((board_h, "capy"), (skis_h, "pigeon")):
        kf_obj(o_, first, scale=HIDE, loc=(0, 0, 0), rot=(0, 0, 0))
    # idle at the rack, then REALLY take the gear off it: step up to it, reach, grab, lift it off the crossbars and bring it into the carrying
    # pose.  The gear is ONE object per hero (the "hold" copy, a child of the hero): at the moment of the grab it replaces the rack copy at exactly the
    # same place and angle (nothing pops) and then travels, in the hero's own frame, rack -> lifted clear of the rack -> carrying pose.
    REACH, LIFT_F = 12, 22                               # frames: reaching out / lifting the gear off the rack into the carrying pose
    # start of the reach: the capybara (arrives later) takes first and rides off first; the pigeon waits a moment at its skis and follows 14 frames later:
    # the pigeon's glide curve crosses the spot where the capybara lays its board, so the capybara must be gone before the pigeon sets off
    T0_ = {"capy": END_W["capy"] + 20}
    T0_["pigeon"] = max(END_W["pigeon"] + 20, T0_["capy"] + 14)
    TAKE = {k_: v_ + REACH for k_, v_ in T0_.items()}    # the grab
    WALK0 = {k_: v_ + LIFT_F for k_, v_ in TAKE.items()}  # gear in the carrying pose: the walk to the start spot begins
    carry_pose = {"capy": ((0.12, -0.03, 0.13), (-1.45, 0.0, 0.25)), "pigeon": ((-0.10, -0.03, 0.14), (-1.40, 0.0, -0.20))}
    rack_w = {"capy": (Vector((RACK[0] - 0.12, RACK[1] + 0.05, zr + 0.05)), Euler((-1.30, 0, -0.2))),
              "pigeon": (Vector((RACK[0] + 0.12, RACK[1] + 0.05, zr + 0.05)), Euler((-1.30, 0, 0.2)))}
    BACK = {}
    for A_, kind in ((PA, "pigeon"), (CA, "capy")):
        gw_ = rack_w[kind][0]
        A_.idle(END_W[kind] + 2, T0_[kind] - 1, yaw=A_.face((gw_.x, gw_.y)), head_pitch=0.15)
        z_ = ground.z(A_.pos[0], A_.pos[1], default=0.0)
        t0_, tk_, tw_ = T0_[kind], TAKE[kind], WALK0[kind]
        # with the gear in its arms the hero steps back from the rack (the gear comes off the crossbars and clears them)
        bd_ = Vector((A_.pos[0] - gw_.x, A_.pos[1] - gw_.y, 0.0)).normalized() * 0.07
        BACK[kind] = (A_.pos[0] + bd_.x, A_.pos[1] + bd_.y, 0.0)
        for f_, p_ in ((t0_, A_.pos), (tk_, A_.pos), (tw_ - 1, BACK[kind])):
            kf_obj(A_.rig, f_, loc=(p_[0], p_[1], z_), rot=(0.0, 0.0, A_.yaw))
        # reach amount v: 0 -> 1 (arm out, body leaning in, head down at the gear) -> holds through the grab -> eases to the carrying pose
        for f_, v_ in ((t0_, 0.0), (tk_, 1.0), (tk_ + 4, 1.0), (tw_ - 1, 0.45)):
            if kind == "capy":
                for b_ in ("arm.L", "arm.R"):
                    kf_bone(A_.rig, b_, f_, rot=(-0.22 - 1.1 * v_, 0.0, 0.0))
                kf_bone(A_.rig, "head", f_, rot=(0.25 * v_, 0.0, 0.0))
                kf_bone(A_.rig, "body", f_, rot=(0.20 * v_, 0.0, 0.0))
            else:
                kf_bone(A_.rig, "wing_upper.L", f_, rot=(0.9 * v_, -0.15 * v_, 0.0))
                kf_bone(A_.rig, "wing_upper.R", f_, rot=(0.9 * v_, 0.15 * v_, 0.0))
                kf_bone(A_.rig, "head", f_, rot=(0.30 * v_, 0.0, 0.0))
                kf_bone(A_.rig, "chest", f_, rot=(0.15 * v_, 0.0, 0.0))
    for o_, ob, sc_, kind, A_ in ((board_r, board_h, 1.6, "capy", CA), (skis_r, skis_h, 1.4, "pigeon", PA)):
        z_ = ground.z(A_.pos[0], A_.pos[1], default=0.0)
        M_rig = Matrix.Translation(Vector((A_.pos[0], A_.pos[1], z_))) @ Matrix.Rotation(A_.yaw, 4, 'Z')
        pw_, ew_ = rack_w[kind]
        L_ = M_rig.inverted() @ Matrix.LocRotScale(pw_, ew_, None)             # the rack pose of the gear in the hero's frame
        cl, cr = carry_pose[kind]
        rl_, rr_ = L_.translation.copy(), L_.to_euler('XYZ', Euler(cr))
        tk, tw = TAKE[kind], WALK0[kind]
        kf_obj(o_, tk - 1, scale=(sc_,) * 3)
        kf_obj(o_, tk, scale=HIDE)
        kf_obj(ob, tk - 1, scale=HIDE, loc=tuple(rl_), rot=tuple(rr_))
        kf_obj(ob, tk, scale=(sc_,) * 3, loc=tuple(rl_), rot=tuple(rr_))
        mid_l = rl_.lerp(Vector(cl), 0.35) + Vector((0.0, 0.0, 0.07))          # up and clear of the crossbars first ...
        mid_r = Euler([a_ + (b_ - a_) * 0.35 for a_, b_ in zip(rr_, cr)], 'XYZ')
        kf_obj(ob, tk + 9, loc=tuple(mid_l), rot=tuple(mid_r))
        kf_obj(ob, tw, loc=cl, rot=cr)                                          # ... then in against the body, into the carrying pose
        timing.add_event("land", tk, dur=10)
    # ---- the gear goes to the ground right at the rack: the hero turns away from the rack (to the north), bends down and lays the gear on the snow in
    # front of its feet, steps onto it, and glides in a left-hand curve to the start spot (the path start of the descent).  From the grab to the
    # descent the gear is ONE object (the "hold" copy): in the arms, then lying on the snow (fixed in the WORLD while the hero steps forward onto it),
    # then under the feet.  Only at the very end it is swapped for the rider copy (identical pose) that the descent animation uses.
    pts_c, pts_p = ROUTE_C, ROUTE_P
    ST = {"pigeon": pts_p[0], "capy": pts_c[0]}

    def head_of(pts):
        return math.atan2(pts[1][0] - pts[0][0], -(pts[1][1] - pts[0][1]))
    yaw_st = {"pigeon": head_of(pts_p), "capy": head_of(pts_c) + math.pi / 2}
    TRAVEL_END = {"pigeon": head_of(pts_p), "capy": head_of(pts_c)}
    GEAR_ON = 1299                                 # the rider copy of the gear takes over (identical pose); the descent starts at 1300
    T_TURN, T_LOW, T_PAUSE, T_STEP = 15, 17, 4, 14   # frames: turning round / bending down and laying the gear / pause / stepping on
    V_RIDE = {"pigeon": 0.019, "capy": 0.024}      # mean glide speed (BU/frame)
    smooth_ = lambda u_: u_ * u_ * (3.0 - 2.0 * u_)
    yawdir = lambda y_: Vector((math.sin(y_), -math.cos(y_), 0.0))       # heading -> world direction (the rig faces -Y at yaw 0)
    LAY_L = Vector((0.0, -0.20, 0.004))            # the gear on the snow, in the hero's frame, while it stands (hero faces the gear)
    PH, RE, STEP_T = {}, {}, {}
    for A_, kind, ob, o_hide in ((PA, "pigeon", skis_h, skis), (CA, "capy", board_h, board)):
        tw = WALK0[kind]
        t_a, t_b = tw + T_TURN, tw + T_TURN + T_LOW                 # turned round / gear on the snow
        t_s0 = t_b + T_PAUSE
        t_s1 = t_s0 + T_STEP                                        # standing on the gear
        z0 = ground.z(A_.pos[0], A_.pos[1], default=0.0)
        P_b = Vector((BACK[kind][0], BACK[kind][1], 0.0))           # stepped-back standing point at the rack (the gear is in the arms)
        yaw_n = -math.pi                                            # facing north: away from the rack, towards the free snow
        P_s = P_b + Vector((0.0, 1.0, 0.0)) * 0.20                  # where the hero stands on the gear
        dst = Vector((ST[kind][0], ST[kind][1], 0.0))
        # the curve: starts heading north, ends heading along the piste at the start spot (Hermite; a wide left U-turn over free snow)
        h_e = TRAVEL_END[kind]
        chord = (dst - P_s).length
        Lh = min(1.3 * chord, 1.4)
        m0, m1 = Vector((0.0, 1.0, 0.0)) * Lh, yawdir(h_e) * Lh

        def hermite(t_):
            t2, t3 = t_ * t_, t_ ** 3
            return ((2 * t3 - 3 * t2 + 1) * P_s + (t3 - 2 * t2 + t_) * m0 + (-2 * t3 + 3 * t2) * dst + (t3 - t2) * m1)

        def hermite_d(t_):
            t2 = t_ * t_
            return ((6 * t2 - 6 * t_) * P_s + (3 * t2 - 4 * t_ + 1) * m0 + (-6 * t2 + 6 * t_) * dst + (3 * t2 - 2 * t_) * m1)
        Lp = sum((hermite((i + 1) / 40.0) - hermite(i / 40.0)).length for i in range(40))
        n_r = max(44, int(round(Lp / V_RIDE[kind])))
        re_ = t_s1 + n_r
        if re_ > GEAR_ON - 3:                                       # must be there in time: shrink the glide, never the start
            re_ = GEAR_ON - 3
        n_r = re_ - t_s1
        PH[kind], RE[kind], STEP_T[kind] = (t_a, t_b, t_s0, t_s1), re_, t_s1
        print(f"[S05] gear-down {kind}: turned {t_a}, laid {t_b}, stepping {t_s0}-{t_s1}, glide {t_s1}-{re_} ({Lp:.2f} BU)")
        off_yaw = math.pi / 2 if kind == "capy" else 0.0            # the snowboarder stands sideways on the board
        yaw_free = yaw_n + (0.0 if kind == "pigeon" else 0.0)
        # ---- the rig
        def key_rig(f_, pos_, yaw_, dz_=0.0):
            kf_obj(A_.rig, f_, loc=(pos_[0], pos_[1], A_.g.z(pos_[0], pos_[1], default=0.0) + dz_), rot=(0.0, 0.0, yaw_))
        key_rig(tw, P_b, 0.0)
        key_rig(t_a, P_b, yaw_n)                                    # turning round (clockwise: back to the rack, face to the free snow)
        key_rig(t_s0, P_b, yaw_n)
        rig_at = {}
        for f_ in range(t_s0, t_s1 + 1, 2):
            e_ = smooth_((f_ - t_s0) / float(t_s1 - t_s0))
            pos_ = P_b.lerp(P_s, e_)
            yw_ = yaw_n + (math.pi / 2 * e_ if kind == "capy" else 0.0)
            dz_ = 0.012 * math.sin(math.pi * e_)
            rig_at[f_] = (pos_, yw_, dz_)
            key_rig(f_, pos_, yw_, dz_)
        if (t_s1 - t_s0) % 2:
            f_ = t_s1
            rig_at[f_] = (P_s, yaw_n + (math.pi / 2 if kind == "capy" else 0.0), 0.0)
            key_rig(f_, P_s, rig_at[f_][1])
        yaw_prev = yaw_n + (math.pi / 2 if kind == "capy" else 0.0)
        ride_at = {}
        for f_ in range(t_s1 + 2, re_ + 1, 2):
            e_ = smooth_((f_ - t_s1) / float(max(1, n_r)))
            pos_ = hermite(e_)
            d_ = hermite_d(e_)
            if d_.length < 1e-6:
                yw_ = yaw_prev
            else:
                yw_ = math.atan2(d_.x, -d_.y) + off_yaw
                while yw_ - yaw_prev > math.pi:
                    yw_ -= 2 * math.pi
                while yw_ - yaw_prev < -math.pi:
                    yw_ += 2 * math.pi
            yaw_prev = yw_
            ride_at[f_] = (pos_, yw_)
            key_rig(f_, pos_, yw_)
        if re_ not in ride_at:
            ride_at[re_] = (dst, yaw_st[kind])
            key_rig(re_, dst, yaw_st[kind])
        key_rig(GEAR_ON, dst, yaw_st[kind])
        A_.pos = (dst.x, dst.y, 0.0)
        A_.yaw = yaw_st[kind]
        # ---- the gear
        cl, cr = carry_pose[kind]
        fin_rot = (0.0, 0.0, -math.pi / 2) if kind == "capy" else (0.0, 0.0, 0.0)
        kf_obj(ob, tw, loc=cl, rot=cr)
        kf_obj(ob, t_a, loc=cl, rot=cr)
        mid_ = (Vector(cl) * 0.5 + LAY_L * 0.5 + Vector((0.0, -0.03, 0.09)))
        mid_r = tuple(c_ * 0.5 for c_ in cr)
        kf_obj(ob, t_a + 9, loc=tuple(mid_), rot=mid_r)               # bent over, the gear on its way down ...
        kf_obj(ob, t_b, loc=tuple(LAY_L), rot=(0.0, 0.0, 0.0))        # ... laid flat on the snow
        kf_obj(ob, t_s0, loc=tuple(LAY_L), rot=(0.0, 0.0, 0.0))
        z_rig0 = ground.z(P_b.x, P_b.y, default=0.0)
        M_b = Matrix.Translation(Vector((P_b.x, P_b.y, z_rig0))) @ Matrix.Rotation(yaw_n, 4, 'Z')
        W_g = M_b @ Matrix.LocRotScale(LAY_L, Euler((0.0, 0.0, 0.0)), None)      # the world pose of the gear lying on the snow
        e_prev = Euler((0.0, 0.0, 0.0))
        for f_ in sorted(rig_at):
            pos_, yw_, dz_ = rig_at[f_]
            M_f = Matrix.Translation(Vector((pos_.x, pos_.y, ground.z(pos_.x, pos_.y, default=0.0) + dz_))) @ Matrix.Rotation(yw_, 4, 'Z')
            Lm = M_f.inverted() @ W_g                                  # the gear stays where it lies while the hero walks onto it
            e_prev = Lm.to_euler('XYZ', e_prev)
            kf_obj(ob, f_, loc=tuple(Lm.translation), rot=(e_prev.x, e_prev.y, e_prev.z))
        kf_obj(ob, t_s1 + 4, loc=(0.0, 0.0, 0.004), rot=fin_rot)       # under the feet from here on (the small settle from the step)
        kf_obj(ob, GEAR_ON - 1, loc=(0.0, 0.0, 0.004), rot=fin_rot)
        kf_obj(ob, GEAR_ON - 1, scale=(SC[kind],) * 3)
        kf_obj(ob, GEAR_ON, scale=HIDE)
        # the rider copy takes over
        sc = SC[kind]
        kf_obj(o_hide, first, scale=HIDE)
        kf_obj(o_hide, GEAR_ON - 1, scale=HIDE)
        kf_obj(o_hide, GEAR_ON, scale=(sc,) * 3)
        timing.add_event("land", t_b, dur=10)
        timing.add_event("bindings", t_s1 - 6, dur=40)
        # ---- the body: bows (arms down with the gear), straightens, then the riding stance
        def bow(f_, v_):
            if kind == "capy":
                for b_ in ("arm.L", "arm.R"):
                    kf_bone(A_.rig, b_, f_, rot=(-0.22 - 1.1 * v_, 0.0, 0.0))
                kf_bone(A_.rig, "head", f_, rot=(0.25 * v_, 0.0, 0.0))
                kf_bone(A_.rig, "body", f_, rot=(0.30 * v_, 0.0, 0.0))
            else:
                kf_bone(A_.rig, "wing_upper.L", f_, rot=(0.9 * v_, -0.15 * v_, 0.0))
                kf_bone(A_.rig, "wing_upper.R", f_, rot=(0.9 * v_, 0.15 * v_, 0.0))
                kf_bone(A_.rig, "head", f_, rot=(0.40 * v_, 0.0, 0.0))
                kf_bone(A_.rig, "chest", f_, rot=(0.25 * v_, 0.0, 0.0))
        bow(tw, 0.45)
        bow(t_a, 0.45)
        bow(t_a + 9, 1.0)
        bow(t_b, 1.0)
        bow(t_b + 3, 0.5)
        bow(t_s0, 0.0)
        if kind == "capy":
            kf_bone(A_.rig, "body", t_s0, rot=(0.0, 0.0, 0.0))
        else:
            kf_bone(A_.rig, "chest", t_s0, rot=(0.0, 0.0, 0.0))
        # riding stance (the same formulas as the descent uses, so the poses join without a jump at 1300)
        for f_ in sorted(set(list(range(t_s1, GEAR_ON, 3)) + [GEAR_ON - 1])):
            sec = f_ / 24.0
            u_ = min(1.0, (f_ - t_s0) / float(t_s1 - t_s0))
            if kind == "pigeon":
                pose_pigeon_ski(A_.rig, f_, crouch=0.40 + 0.08 * math.sin(sec * 1.1) + 0.4 * (1.0 - u_), lean=0.30 * u_ + 0.06 * math.sin(sec * 1.5) * u_,
                                push=(math.sin(sec * 3.4) if f_ < re_ else 0.0) * 0.8, spread=0.18)
            else:
                pose_capybara_seated(A_.rig, f_, lean=0.14 + 0.05 * math.sin(sec * 1.2), foot_tuck=0.0)
                kf_bone(A_.rig, "arm.L", f_, rot=(-0.5 + 0.2 * math.sin(sec * 2.0), 0.0, 0.0))
                kf_bone(A_.rig, "arm.R", f_, rot=(-0.5 - 0.2 * math.sin(sec * 2.0), 0.0, 0.0))
                kf_bone(A_.rig, "ear.L", f_, rot=(0.0, 0.3 * math.sin(sec * 2.3), 0.0))
                kf_bone(A_.rig, "ear.R", f_, rot=(0.0, -0.3 * math.sin(sec * 2.3 + 1), 0.0))
        if kind == "pigeon":
            for f_, d_ in ((t_s0, 0.0), (t_s1, -0.0187)):
                key_pigeon_root_drop(rig_pigeon, f_, d_)
    ride_end = max(RE.values())
    print("[S05] riders at the start spot:", RE, " rider copies take over at", GEAR_ON)
    for t, pole in zip("LR", poles):
        bn = rig_pigeon.data.bones[f"wing_lower.{t}"]
        tail = Vector(bn.tail_local)
        sc = POLE_S
        # held like a skier's poles: grip in the wing tip, the pole leans back at ~35 deg and its basket reaches the snow
        a_ = 0.075
        set_child_of_bone(pole, rig_pigeon, f"wing_lower.{t}", fit_loc=tuple(tail + Vector((0, 0.82 * a_, -0.57 * a_))),
                          fit_rot_euler=(0.96, 0, 0.10 if t == "L" else -0.10))
        kf_obj(pole, first, scale=HIDE)
        kf_obj(pole, PH["pigeon"][2], scale=HIDE)                     # the pigeon takes the poles up while it steps onto the skis
        kf_obj(pole, PH["pigeon"][2] + 8, scale=(sc,) * 3)
    GEAR_T = {"on": GEAR_ON, "take": dict(TAKE)}

    # ------------------------------------------------------------------ the descent
    F_D0, F_T0, F_FORK, F_R, F_END = 1300, 1330, 2400, 3410, 5030      # (after the arch they ride ~50 % faster than before: the end was 5220, the gate 4910 / 4990)
    G_P, G_C = 4795, 4845                          # the pigeon, then the capybara ride through the finish gate
    F_MC, F_MP = 3830, 3870                       # capybara / pigeon reach the junction: "the merge"
    # the run to the arch keeps the pace of the descent (it used to crawl there at half speed), only the jump itself is in slow motion (1/3)
    F_X, W_SLOW, VS = 4480, 90, 0.016             # the arch moment: centre frame, half-length of the slow motion, speed inside it (BU/frame)
    path_c, cum_c = sample_path(pts_c, step=0.05)
    path_p, cum_p = sample_path(pts_p, step=0.05)

    def s_near(path, cum, x, y, s_min=0.0):
        best = None
        for q_, s_ in zip(path, cum):
            if s_ < s_min:
                continue
            d_ = (q_.x - x) ** 2 + (q_.y - y) ** 2
            if best is None or d_ < best[0]:
                best = (d_, s_)
        return best[1]
    lens = {k: sample_path(v, step=0.05)[1][-1] for k, v in SEG.items()}
    print("[S05] lengths", {k: round(v, 1) for k, v in lens.items()})
    sT0c, sT0p = s_near(path_c, cum_c, *A[0]), s_near(path_p, cum_p, *B[0])
    sRc, sRp = s_near(path_c, cum_c, *A[-1], s_min=sT0c + 5), s_near(path_p, cum_p, *B[-1], s_min=sT0p + 5)
    sJc, sJp = s_near(path_c, cum_c, *J, s_min=sRc + 5), s_near(path_p, cum_p, *J, s_min=sRp + 5)
    s_cx, s_px = s_near(path_c, cum_c, 0.0, YS, s_min=sJc + 5), s_near(path_p, cum_p, 0.0, YS, s_min=sJp + 5)
    s_gc, s_gp = s_near(path_c, cum_c, 1.15, FIN[1], s_min=s_cx + 3), s_near(path_p, cum_p, -0.3, FIN[1], s_min=s_px + 3)
    Lc, Lp = cum_c[-1], cum_p[-1]
    print(f"[S05] capy: T0 {sT0c:.1f} A-end {sRc:.1f} junction {sJc:.1f} arch {s_cx:.1f} finish {s_gc:.1f} end {Lc:.1f}")
    print(f"[S05] pigeon: T0 {sT0p:.1f} B-end {sRp:.1f} junction {sJp:.1f} arch {s_px:.1f} finish {s_gp:.1f} end {Lp:.1f}")
    def run_out(fg_, sg_, fe_, se_, T=80, tail=10):
        """gate -> full speed -> an even braking to a standstill (it used to stop dead from half the speed in one frame)"""
        fb = fe_ - tail - T
        v_ = (se_ - sg_) / (fb - fg_ + T / 2.0)
        sb = sg_ + v_ * (fb - fg_)
        return [(fb + k, sb + v_ * (k - k * k / (2.0 * T))) for k in range(0, T, 8)] + [(fe_ - tail, se_), (fe_ + 60, se_)]

    cap_a = [(F_D0, 0.0), (F_T0, 0.0), (F_FORK, sT0c), (F_R, sRc), (F_MC, sJc), (F_X - W_SLOW, s_cx - VS * W_SLOW), (F_X + W_SLOW, s_cx + VS * W_SLOW),
             (G_C, s_gc)] + run_out(G_C, s_gc, F_END, Lc)
    pig_a = [(F_D0, 0.0), (F_T0 + 8, 0.0), (F_FORK, sT0p), (F_R - 60, sRp), (F_MP, sJp), (F_X - W_SLOW, s_px - VS * W_SLOW), (F_X + W_SLOW, s_px + VS * W_SLOW),
             (G_P, s_gp)] + run_out(G_P, s_gp, F_END + 10, Lp)
    print(f"[S05] speeds BU/frame: capy J->arch {(s_cx - VS * W_SLOW - sJc) / (F_X - W_SLOW - F_MC):.3f}, arch->gate {(s_gc - s_cx - VS * W_SLOW) / (G_C - F_X - W_SLOW):.3f}, "
          f"run-out {(Lc - s_gc) / (F_END - G_C):.3f}; pigeon J->arch {(s_px - VS * W_SLOW - sJp) / (F_X - W_SLOW - F_MP):.3f}, arch->gate {(s_gp - s_px - VS * W_SLOW) / (G_P - F_X - W_SLOW):.3f}, "
          f"run-out {(Lp - s_gp) / (F_END + 10 - G_P):.3f}")
    # the camera / effect frames below were tuned on the first timing of the descent: tm() carries them over to the present one
    tm = lambda f_: int(round(float(np.interp(f_, (1300, 1330, 2350, 2619, 2983, 3300, 3700), (1300, 1330, 2400, 2686, 3073, 3410, 3830)))))
    s_cap = anchors_fn(cap_a, smooth=24)
    s_pig = anchors_fn(pig_a, smooth=24)
    rp_c = RiderPath(pts_c, F_D0, F_END, s_fn=s_cap)
    rp_p = RiderPath(pts_p, F_D0, F_END + 10, s_fn=s_pig)

    # jumps: ramps (KICKERS) -> the trick sets the airtime / height; the arch flip is added by hand
    base_c = {'A': sT0c}
    base_p = {'B': sT0p}
    cap_air, pig_air = [], []
    for nm, sl, trick in KICKERS:
        sp = TRICKS[trick]
        if nm in base_c:
            f0 = _frame_of_s(s_cap, base_c[nm] + sl, F_D0, F_END)
            d = {'f0': f0, 'f1': f0 + sp['frames'], 'h': sp['arc'], 'trick': trick, 'ball': True, 'exact': True, 'apex': sp['arc']}
            d['flip' if trick == 'flip' else 'spin'] = 1.0
            if trick == 'flip':
                d['cam_h'] = 0.55
            if trick == 'hop':
                d.pop('spin', None)
            else:
                d['rot'] = (0.16, 0.86)                  # the rotation starts after take-off and is finished before the landing
            cap_air.append(d)
        else:
            f0 = _frame_of_s(s_pig, base_p[nm] + sl, F_D0, F_END)
            pig_air.append({'f0': f0, 'f1': f0 + sp['frames'], 'h': sp['arc'], 'trick': trick, 'spin': 1.0 if trick == 'spin' else 0.0, 'ball': True, 'exact': True, 'apex': sp['arc'],
                            **({'rot': (0.16, 0.86)} if trick == 'spin' else {})})
    # the arch (slow motion F_X +- W_SLOW): the capybara leaves the west lip (x = -1) and flies over the roof of the tunnel (landing at x = +1) in a full BACK flip
    # that only runs in the middle of the flight; the pigeon takes off from the kicker inside the tunnel (lip 0.46 before the middle) and spins once
    # around its own axis, landing 0.49 behind the middle: both are in the air at the same time
    f_lip = _frame_of_s(s_cap, s_cx - ARCH['xr'] + 0.02, F_D0, F_END)
    f_land = _frame_of_s(s_cap, s_cx + ARCH['xr'] - 0.02, F_D0, F_END)
    cap_air.append({'f0': f_lip, 'f1': f_land, 'h': 0.62, 'flip': -1.0, 'rot': (0.14, 0.88), 'trick': 'arch', 'ball': True, 'apex': 0.50})
    pig_air.append({'f0': _frame_of_s(s_pig, s_px - ARCH['tk_lip'], F_D0, F_END + 10), 'f1': _frame_of_s(s_pig, s_px + 0.49, F_D0, F_END + 10),
                    'h': 0.15, 'spin': 1.0, 'rot': (0.10, 0.90), 'trick': 'tunnel'})
    print("[S05] capy jumps", [(a['f0'], a['f1'], a['trick']) for a in cap_air], "pigeon", [(a['f0'], a['f1'], a['trick']) for a in pig_air],
          "arch lip/land", f_lip, f_land, "pigeon in the groove at", _frame_of_s(s_pig, s_px, F_D0, F_END + 10))
    poses_c, poses_p = {}, {}
    animate_rider(rig_capy, ground_r, pts_c, F_D0, F_END, s_fn=s_cap, step=3, carve=0.40, air=cap_air, hide_outside=False,
                  yaw_off=math.pi / 2, poses=poses_c, air_dense=True, smooth=30)
    animate_rider(rig_pigeon, ground_rp, pts_p, F_D0, F_END + 10, s_fn=s_pig, step=3, carve=0.40, air=pig_air, hide_outside=False, poses=poses_p, air_dense=True, smooth=30)
    # the snowboarder stands SIDEWAYS on the board: animate_rider turns the model by yaw_off about the world Z axis, which also swapped
    # the pitch and flip axes (the capybara rolled like a log on slopes and landings).  Re-key with the right order: heading, then
    # pitch / bank in the heading frame, then the model's quarter turn.
    prev_e = None
    for f in sorted(poses_c):
        (px_, py_, pz_), (rx_, ry_, rz_) = poses_c[f]
        Hh = rz_ - math.pi / 2
        R_ = Matrix.Rotation(Hh, 4, 'Z') @ Matrix.Rotation(ry_, 4, 'Y') @ Matrix.Rotation(rx_, 4, 'X') @ Matrix.Rotation(math.pi / 2, 4, 'Z')
        e_ = R_.to_euler('XYZ', prev_e) if prev_e is not None else R_.to_euler('XYZ')
        prev_e = e_
        kf_obj(rig_capy, f, loc=(px_, py_, pz_), rot=(e_.x, e_.y, e_.z))
    # tracks in the snow (lifted above the piste ribbon)
    build_trails(col_env, "S05_Trail_Board", poses_c, ground_r, [(0.0, 0.062)], F_D0, F_END, timing.total(), lift=0.009)
    build_trails(col_env, "S05_Trail_Skis", poses_p, ground_rp, [(-0.017, 0.014), (0.017, 0.014)], F_D0, F_END + 10, timing.total(), lift=0.009)
    in_air = lambda f, airs: any(a['f0'] - 2 <= f <= a['f1'] + 2 for a in airs)
    landing = lambda f, airs: any(a['f1'] + 2 < f <= a['f1'] + 16 for a in airs)
    for f in range(F_D0 + 3, F_END + 11, 3):
        sec = f / 24.0
        a_c, a_p = in_air(f, cap_air), in_air(f, pig_air)
        l_c, l_p = landing(f, cap_air), landing(f, pig_air)
        pose_pigeon_ski(rig_pigeon, f, crouch=0.55 if a_p else (0.85 if l_p else 0.40 + 0.08 * math.sin(sec * 1.1)),
                        lean=0.30 + 0.06 * math.sin(sec * 1.5), push=0.0 if (a_p or l_p) else math.sin(sec * 3.4), spread=0.55 if a_p else 0.18)
        pose_capybara_seated(rig_capy, f, lean=0.32 if l_c else 0.14 + 0.05 * math.sin(sec * 1.2), foot_tuck=0.0)
        kf_bone(rig_capy, "arm.L", f, rot=(-1.1 if a_c else (-0.9 if l_c else -0.5 + 0.2 * math.sin(sec * 2.0)), 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-1.1 if a_c else (-0.9 if l_c else -0.5 - 0.2 * math.sin(sec * 2.0)), 0.0, 0.0))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.3 * math.sin(sec * 2.3), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.3 * math.sin(sec * 2.3 + 1), 0.0))
    for a in cap_air + pig_air:
        timing.add_event("land", a['f1'], dur=10)
    # the pigeon looks down into the groove, then up at the capybara flying over
    f_pg = _frame_of_s(s_pig, s_px, F_D0, F_END + 10)
    for f_, v_ in ((f_pg - 90, -0.15), (f_pg - 25, -0.15), (f_pg + 10, -0.75), (f_pg + 60, 0.1)):
        kf_bone(rig_pigeon, "head", f_, rot=(v_, 0.0, 0.0))
    timing.add_event("slowmo", F_X - W_SLOW, dur=2 * W_SLOW)
    # the snow slows down with the riders (its own clock runs at 1/3 during the slow motion)
    fs0_, fs1_ = F_X - W_SLOW, F_X + W_SLOW
    clock, t_ = [(first, first / 24.0)], first / 24.0
    prev_f = first
    for f_ in list(range(fs0_ - 24, fs1_ + 25, 4)) + [last + 1]:
        mid = 0.5 * (prev_f + f_)
        k_ = min(1.0, max(0.0, min(mid - (fs0_ - 24), fs1_ + 24 - mid) / 48.0))
        t_ += (f_ - prev_f) / 24.0 * (1.0 - 0.67 * k_)
        clock.append((f_, t_))
        prev_f = f_
    retime_snow(snow_objs, clock)

    pc_end = Vector(poses_c[max(poses_c)][0])
    pp_end = Vector(poses_p[max(poses_p)][0])
    # the capybara keeps the heading it finished the ride with (no extra half turn to face the pigeon right after the last riding frame, ~175 deg in 14 frames)
    yaw_c = poses_c[max(poses_c)][1][2]
    yaw_p = math.atan2(pc_end.x - pp_end.x, -(pc_end.y - pp_end.y))
    # no body part may sink into the snow or the kickers around the jumps (measured per frame; in flight the measured value is used as is)
    for lo_, hi_ in ((tm(2545), tm(2760)), (tm(2900), tm(3040)), (F_X - W_SLOW - 5, F_X + W_SLOW + 20)):
        _lift_into_surface(rig_capy, range(lo_, hi_ + 1), ground_r, ('Mountain', 'S5_Piste', 'S5_Kicker', 'S5_Tunnel_Kicker', 'S5_Arch'), cap_air)
        _lift_into_surface(rig_pigeon, range(lo_, hi_ + 1), ground_rp, ('Mountain', 'S5_Piste', 'S5_Kicker'), pig_air)
    # ---- ending: joy hops on the gear, both jump off it (the gear stays lying on the snow), pick it up and carry it to the village
    SKI_DROP = -0.0288                                # standing upright on the bindings (legs straight: lower than the riding stance)
    F_J0, F_W0, F_W1 = F_END + 14, 5442, last - 262   # (the walk to the village starts where it always did: the edit of the film relies on it)
    F_G, F_Gp, F_PK = 5158, 5222, 5396                # take-off of the capybara / the pigeon, end of the reunion
    CROUCH, AIR, SETTLE = 10, 15, 16                  # frames of a hop: bend the knees / in the air / soft landing
    F_POLE, PICK_C, PICK_P, T_LIFT = 5284, 5318, 5326, 34       # the poles go down on the skis; the gear is lifted into the arms
    BACK_C, SIDE_P = 0.20, 0.17                       # how far they jump: the snowboarder back off the heel edge, the skier sideways off the skis
    sm5 = lambda x_: (lambda c_: c_ * c_ * c_ * (c_ * (6 * c_ - 15) + 10))(max(0.0, min(1.0, x_)))
    pose_capybara_seated(rig_capy, F_J0, lean=0.0, foot_tuck=0.0)
    for b_ in ("arm.L", "arm.R"):
        kf_bone(rig_capy, b_, F_J0, rot=(0.0, 0.0, 0.0))
    pose_pigeon_ski(rig_pigeon, F_J0, crouch=0.0, lean=0.0, push=0.0, spread=0.1, drop=SKI_DROP)
    # (they stand on the visible piste, which lies 5-8 mm above the mountain: with the mountain as the ground the skis lay buried in the snow)
    class _OnGear:                                    # the long flat gear rests on the highest point under it
        def __init__(self, up):
            self.up = up

        def z(self, x, y, default=0.0):
            return ground_rp.z(x, y, default=default) + self.up

    C2 = Actor(rig_capy, "capy", (pc_end.x, pc_end.y), yaw_c, _OnGear(0.0035))
    P2 = Actor(rig_pigeon, "pigeon", (pp_end.x, pp_end.y), poses_p[max(poses_p)][1][2], _OnGear(0.0010))
    C2.idle(F_J0, F_G - CROUCH, yaw=yaw_c, happy_hop=True)
    P2.idle(F_J0, F_Gp - CROUCH, yaw=yaw_p, turn_frames=26, excited_flap=True)
    for f_ in (F_J0, F_Gp - CROUCH):                  # still on the skis until the jump
        key_pigeon_root_drop(rig_pigeon, f_, SKI_DROP)
    for b_ in ("arm.L", "arm.R"):
        for f_ in range(F_J0 + 6, F_G - CROUCH - 6, 12):
            kf_bone(rig_capy, b_, f_, rot=(-1.3 if (f_ // 12) % 2 else -0.2, 0.0, 0.0))
    # the gear on the feet is swapped for the "final" copy at the take-off, at exactly the same place: from there on it lies still in the world
    gear = [(board, 1.6, F_G), (skis, 1.4, F_Gp)] + [(pl_, POLE_S, F_POLE) for pl_ in poles]     # (never read .scale back here: it may hold the hidden value, the poles then shrink on the way down)
    for o_, sc_, fg_ in gear:
        o_.scale = (sc_,) * 3
        kf_obj(o_, fg_ - 1, scale=(sc_,) * 3)
        kf_obj(o_, fg_, scale=(0.0001,) * 3)
    board_f = bpy.data.objects.new("S05_Snowboard_Final", board.data)
    skis_f = bpy.data.objects.new("S05_Skis_Final", skis.data)
    for o_, par, sc_, fg_ in ((board_f, rig_capy, 1.6, F_G), (skis_f, rig_pigeon, 1.4, F_Gp)):
        col_life.objects.link(o_)
        o_.parent = par
        kf_obj(o_, first, scale=(0.0001,) * 3, loc=(0, 0, 0), rot=(0, 0, 0))
        kf_obj(o_, fg_ - 1, scale=(0.0001,) * 3)
        kf_obj(o_, fg_, scale=(sc_,) * 3)

    def rig_mat(x, y, z, yaw):
        return Matrix.Translation(Vector((x, y, z))) @ Matrix.Rotation(yaw, 4, 'Z')

    def hop_off(A_, ob, fit, fg_, p1, yaw1, arc):
        """The hero jumps from its gear to p1 (turning to yaw1).  ob is a child of the hero, fit its pose on the feet: it is keyed on every
        frame so that it stays where it lies while the hero moves."""
        x0, y0, yaw0 = A_.pos[0], A_.pos[1], A_.yaw
        z0, z1 = A_.g.z(x0, y0, default=0.0), ground_rp.z(p1[0], p1[1], default=0.0)
        W_ = rig_mat(x0, y0, z0, yaw0) @ fit
        e_ = None
        for f_ in range(fg_ - CROUCH, fg_ + AIR + SETTLE + 1):
            u = max(0.0, min(1.0, (f_ - fg_) / float(AIR)))
            eu = 0.85 * u + 0.15 * sm5(u)                                   # nearly constant speed over the ground while in the air
            x, y, yw = x0 + (p1[0] - x0) * eu, y0 + (p1[1] - y0) * eu, yaw0 + (yaw1 - yaw0) * sm5(u)
            z = z0 + (z1 - z0) * eu + arc * 4.0 * u * (1.0 - u)
            kf_obj(A_.rig, f_, loc=(x, y, z), rot=(0.0, 0.0, yw))
            if f_ >= fg_:
                Lm = rig_mat(x, y, z, yw).inverted() @ W_
                e_ = Lm.to_euler('XYZ', e_) if e_ is not None else Lm.to_euler('XYZ')
                kf_obj(ob, f_, loc=tuple(Lm.translation), rot=(e_.x, e_.y, e_.z))
        A_.pos, A_.yaw, A_.g = (p1[0], p1[1], 0.0), yaw1, ground_rp
        return tuple(Lm.translation), (e_.x, e_.y, e_.z)

    bk = Vector((-math.sin(C2.yaw), math.cos(C2.yaw)))                      # behind the capybara
    lay_b = hop_off(C2, board_f, Matrix.Rotation(-math.pi / 2, 4, 'Z'), F_G, (C2.pos[0] + bk.x * BACK_C, C2.pos[1] + bk.y * BACK_C), C2.yaw, 0.060)
    # the pigeon jumps uphill off the skis and turns to them: it lands facing the skis and the village
    lay_s = hop_off(P2, skis_f, Matrix.Identity(4), F_Gp, (P2.pos[0], P2.pos[1] + SIDE_P), 0.0, 0.070)
    # body language of the two jumps
    for f_, by, arm, ft, sq in ((F_G - CROUCH, 0.0, 0.0, 0.0, 1.0), (F_G - 3, 0.24, 0.5, 0.0, 0.90), (F_G + 3, -0.10, -1.5, 0.35, 1.05), (F_G + 9, 0.0, -1.7, 0.45, 1.03),
                                (F_G + AIR, 0.10, -0.9, 0.0, 1.0), (F_G + AIR + 4, 0.26, -0.2, 0.0, 0.88), (F_G + AIR + SETTLE, 0.0, 0.0, 0.0, 1.0)):
        kf_bone(rig_capy, "body", f_, rot=(by, 0.0, 0.0), scale=(1.0, 1.0, sq))
        for t_ in "LR":
            kf_bone(rig_capy, f"arm.{t_}", f_, rot=(arm, 0.0, 0.0))
            kf_bone(rig_capy, f"foot.{t_}", f_, rot=(-ft, 0.0, 0.0))
    for f_, cr, ln, wg, tk, dr in ((F_Gp - CROUCH, 0.0, 0.0, 0.10, 0.0, SKI_DROP), (F_Gp - 3, 0.9, 0.30, 0.25, 0.0, SKI_DROP), (F_Gp + 3, 0.0, 0.05, 0.95, 0.25, -0.020),
                                   (F_Gp + 7, 0.0, 0.0, 0.45, 0.55, -0.008), (F_Gp + 11, 0.0, 0.05, 0.95, 0.30, 0.0), (F_Gp + AIR, 0.1, 0.10, 0.60, 0.0, 0.0),
                                   (F_Gp + AIR + 4, 0.7, 0.28, 0.35, 0.0, 0.0), (F_Gp + AIR + SETTLE, 0.0, 0.0, 0.05, 0.0, 0.0)):
        pose_pigeon_ski(rig_pigeon, f_, crouch=cr, lean=ln, push=0.0, spread=wg, drop=dr)
        for t_ in "LR":
            kf_bone(rig_pigeon, f"leg.{t_}", f_, rot=(-cr * 0.55 - tk, 0.0, 0.0))
    timing.add_event("gear_toss", F_G, dur=36)
    timing.add_event("gear_toss", F_Gp, dur=36)
    timing.add_event("land", F_G + AIR, dur=10)
    timing.add_event("land", F_Gp + AIR, dur=10)
    # they stand behind the gear, bend down and lift it into their arms (the pigeon first lays the poles on the skis)
    C2.idle(F_G + AIR + SETTLE + 1, PICK_C + T_LIFT + 2, yaw=C2.yaw, head_pitch=0.10)
    P2.idle(F_Gp + AIR + SETTLE + 1, PICK_P + T_LIFT + 2, yaw=0.0, head_pitch=0.10)
    clear_bone_keys(rig_capy, ("arm.L", "arm.R", "body", "head"), PICK_C - 14, PICK_C + T_LIFT + 1)
    clear_bone_keys(rig_pigeon, ("wing_upper.L", "wing_upper.R", "chest", "head"), F_POLE - 16, PICK_P + T_LIFT + 1)
    for f_, v_ in ((PICK_C - 14, 0.0), (PICK_C - 1, 1.0), (PICK_C + 5, 1.0), (PICK_C + T_LIFT, 0.30)):
        kf_bone(rig_capy, "body", f_, rot=(0.30 * v_ if v_ != 0.30 else 0.0, 0.0, 0.0))
        kf_bone(rig_capy, "head", f_, rot=(0.10 + 0.15 * v_, 0.0, 0.0))
        for t_ in "LR":
            kf_bone(rig_capy, f"arm.{t_}", f_, rot=(-1.3 * v_, 0.0, 0.0))
    for f_, v_ in ((F_POLE - 16, 0.0), (F_POLE - 2, 0.9), (F_POLE + 12, 1.0), (PICK_P + 5, 1.0), (PICK_P + T_LIFT, 0.35)):
        kf_bone(rig_pigeon, "chest", f_, rot=(0.28 * v_ if v_ != 0.35 else 0.0, 0.0, 0.0))
        kf_bone(rig_pigeon, "head", f_, rot=(0.10 + 0.30 * v_, 0.0, 0.0))
        kf_bone(rig_pigeon, "wing_upper.L", f_, rot=(0.9 * v_, -0.05 - 0.12 * v_, 0.0))
        kf_bone(rig_pigeon, "wing_upper.R", f_, rot=(0.9 * v_, 0.05 + 0.12 * v_, 0.0))
    carry_b, carry_s = ((0.12, -0.03, 0.13), (-1.45, 0.0, 0.25)), ((-0.10, -0.03, 0.14), (-1.40, 0.0, -0.20))
    for o_, lay, carry, fp_ in ((board_f, lay_b, carry_b, PICK_C), (skis_f, lay_s, carry_s, PICK_P)):
        q0 = Euler(lay[1], 'XYZ').to_quaternion()
        q1 = Euler(carry[1], 'XYZ').to_quaternion()
        kf_obj(o_, fp_, loc=lay[0], rot=lay[1])
        e_ = Euler(lay[1], 'XYZ')
        for k_ in range(2, T_LIFT + 1, 2):
            u = sm5(k_ / float(T_LIFT))
            e_ = q0.slerp(q1, u).to_euler('XYZ', e_)
            kf_obj(o_, fp_ + k_, loc=tuple(Vector(lay[0]).lerp(Vector(carry[0]), u) + Vector((0.0, -0.03, 0.02)) * math.sin(math.pi * u)), rot=(e_.x, e_.y, e_.z))
    # the poles leave the wings, are laid along the skis and are carried away together with them (they used to vanish)
    scene.frame_set(timing.T(F_POLE - 1))
    bpy.context.view_layer.update()
    for t_, pl_ in zip("LR", poles):
        pf_ = bpy.data.objects.new(f"S05_Pole{t_}_Final", pl_.data)
        col_life.objects.link(pf_)
        pf_.parent = skis_f
        M_w = pl_.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.copy()          # where the wing holds it
        W_s = rig_mat(P2.pos[0], P2.pos[1], P2.g.z(P2.pos[0], P2.pos[1], default=0.0), P2.yaw) @ Matrix.LocRotScale(Vector(lay_s[0]), Euler(lay_s[1], 'XYZ'), Vector((1.4,) * 3))
        L0 = W_s.inverted() @ M_w
        l0, q0 = L0.translation.copy(), L0.to_quaternion()
        l1, q1 = Vector((-0.0125 if t_ == "L" else 0.0125, 0.050, 0.0190)), Euler((math.pi / 2, 0.0, 0.0)).to_quaternion()
        sp_ = POLE_S / 1.4
        kf_obj(pf_, first, scale=(0.0001,) * 3, loc=(0, 0, 0), rot=(0, 0, 0))
        kf_obj(pf_, F_POLE - 1, scale=(0.0001,) * 3)
        kf_obj(pf_, F_POLE, scale=(sp_,) * 3)
        e_ = None
        for k_ in range(0, 19):
            u = sm5(k_ / 18.0)
            q_ = q0.slerp(q1, u)
            e_ = q_.to_euler('XYZ', e_) if e_ is not None else q_.to_euler('XYZ')
            kf_obj(pf_, F_POLE + k_, loc=tuple(l0.lerp(l1, u) + Vector((0, 0, 0.02 * math.sin(math.pi * u)))), rot=(e_.x, e_.y, e_.z))
    scene.frame_set(timing.T(first))
    # turning towards the village (-Y) with the gear in the arms
    C2.idle(PICK_C + T_LIFT + 3, F_W0 - 1, yaw=0.0, turn_frames=40)
    P2.idle(PICK_P + T_LIFT + 3, F_W0 - 1, yaw=0.0, turn_frames=30)
    VILLAGE = (0.0, -144.9 - VSH)
    for A_, vx in ((C2, 0.45), (P2, -0.45)):             # they finished side by side (capybara east): walk on without crossing
        pts_w = [(VILLAGE[0] + vx, VILLAGE[1])]
        L_ = math.hypot(pts_w[0][0] - A_.pos[0], pts_w[0][1] - A_.pos[1])
        fn = animate_pigeon_walk if A_.kind == "pigeon" else animate_capybara_walk
        last_ = fn(A_.rig, F_W0, F_W1, [A_.pos, (pts_w[0][0], pts_w[0][1], 0.0)], ground=A_.g, step_frames=2,
                   stride_len=0.17 if A_.kind == "pigeon" else 0.15, start_yaw=A_.yaw)
        A_.pos, A_.yaw = (last_[0], last_[1], 0.0), last_[3]
        print(f"[S05] village walk {A_.kind}: {L_:.2f} BU in {F_W1 - F_W0} frames = {L_ / (F_W1 - F_W0):.4f} BU/frame")
    C2.idle(F_W1 + 1, last, yaw=0.0, head_pitch=-0.25)
    P2.idle(F_W1 + 1, last, yaw=0.0, head_pitch=-0.25)
    timing.add_event("steps", F_W0, dur=F_W1 - F_W0)
    timing.add_event("sled_run", F_D0, dur=2000)

    # the yaw keys of the different animators (idle / walk / ride) were computed independently and could differ by 2*pi: the rig then spun a full
    # turn between two keys (frame ~1276, before the start).  Make every yaw key the shortest way round from the previous one.
    from core.compat import _fcurves_of as _fcz
    for rig_ in (rig_capy, rig_pigeon):
        for fc in _fcz(rig_):
            if fc.data_path != "rotation_euler" or fc.array_index != 2:
                continue
            off, prev_v, fixed = 0.0, None, 0
            for kp in sorted(fc.keyframe_points, key=lambda k_: k_.co.x):
                v = kp.co.y + off
                if prev_v is not None:
                    while v - prev_v > math.pi:
                        v -= 2 * math.pi
                        off -= 2 * math.pi
                    while v - prev_v < -math.pi:
                        v += 2 * math.pi
                        off += 2 * math.pi
                sh = v - kp.co.y
                if abs(sh) > 1e-9:
                    kp.co.y += sh
                    kp.handle_left.y += sh
                    kp.handle_right.y += sh
                    fixed += 1
                prev_v = v
            fc.update()
            print(f"[S05] yaw keys unwrapped on {rig_.name}: {fixed}")

    # ------------------------------------------------------------------ life
    full = T0 + A[1:] + T1C[1:] + C[1:]
    ride_xy = [(v[0][0], v[0][1]) for v in list(poses_c.values()) + list(poses_p.values())]
    for j in range(14):
        kind = ('ski', 'board')[j % 2]
        f0 = 1300 + j * 260
        pts = [(p.x + rng.uniform(-1.2, 1.2) + (2.5 if j % 2 else -2.5), p.y) for p in sample_path(full, step=3.0)[0][:36]]
        pr = random_person(col_life, f"S05_NPC{j}", rng, gear=kind, pose="crouch", scale=1.0)
        animate_rider(pr["root"], ground, pts, f0, f0 + 1300, 'lin', carve=0.45)
        ride_xy += [(q.x, q.y) for q in sample_path(pts, step=0.5)[0]]
    for j in range(12):                                          # people waiting at the start: west of the gate, away from the walking lines
        pr = random_person(col_life, f"S05_Crowd{j}", rng, pose="stand", scale=1.0)
        x, y = gate[0] - rng.uniform(1.4, 5.0), gate[1] + rng.uniform(3.6, 7.5)
        while math.hypot(x + 3.5, y - 3.0) < 1.3:
            x, y = gate[0] - rng.uniform(1.4, 5.0), gate[1] + rng.uniform(3.6, 7.5)
        pr["root"].location = (x, y, zat(x, y))
        pr["root"].rotation_euler = (0, 0, rng.uniform(0, 6.28))
    for j in range(16):
        pr = random_person(col_life, f"S05_Plaza{j}", rng, pose="stand", scale=1.0)
        x, y = rng.uniform(-5, 5), rng.uniform(-146.0 - VSH, -141.0 - VSH)
        while abs(x) < 1.7 or min(math.hypot(x - q.x, y - q.y) for q in (pc_end, pp_end)) < 1.2:
            x, y = rng.uniform(-5, 5), rng.uniform(-146.0 - VSH, -141.0 - VSH)
        pr["root"].location = (x, y, zat(x, y))
        pr["root"].rotation_euler = (0, 0, rng.uniform(0, 6.28))
    for i in range(8):
        b = build_flying_bird(col_life, f"S05_Bird{i}", srgb=(0.25, 0.28, 0.34), scale=2.4)
        fly_bird(b, [(first + 20 * i, (-6.0 + 0.5 * i, -30.0, 27.0)), (2500 + 20 * i, (-2.0, -80.0, 14.0)), (5000 + 20 * i, (1.0, -140.0, 6.0))], flap_hz=5.5 + 0.4 * i)

    # ------------------------------------------------------------------ cameras
    from core.camera import _hermite_eval
    K = dict(pullback=1.0, lens_scale=1.0, ground=ground)
    prev_end = [None]
    SOFT = 14                                     # frames over which a new shot glides out of the framing of the previous one

    def shot(tag, f0, cam_keys, tgt_keys, lens=30, fstop=6, shake=0.003, seed=0, name=None, soft=True, lens_keys=None, step=2):
        """add_shot + soft cut: the first SOFT frames blend from where the previous camera stopped (position AND look-at point) into
        this shot's own path, so the picture never jumps between two framings (only when they are close; far cuts stay cuts)."""
        ck = [(f, Vector(p)) for f, p in cam_keys]
        tk = [(f, Vector(p)) for f, p in tgt_keys]
        f1 = max(ck[-1][0], tk[-1][0])
        if soft and prev_end[0] is not None:
            c0, t0 = prev_end[0]
            cn, tn = _hermite_eval(ck, f0), _hermite_eval(tk, f0)
            if (c0 - cn).length < 9.0 and (t0 - tn).length < 9.0:
                ang = math.degrees((t0 - c0).angle(tn - cn)) if (t0 - c0).length > 1e-6 and (tn - cn).length > 1e-6 else 0.0
                # the glide is as long as the change needs: at most ~1 degree of turn and ~0.06 BU of travel per frame on average
                blend = int(min(100, max(SOFT, ang / 0.7, (c0 - cn).length / 0.04)))
                blend = min(blend, max(10, int((f1 - f0) * 0.5)))
                d0, l0 = (t0 - c0).normalized(), (t0 - c0).length
                ck2, tk2 = [], []
                for f in range(int(f0), int(f1) + 1, 2):
                    u = min(1.0, (f - f0) / float(blend))
                    e = u * u * u * (u * (6 * u - 15) + 10)
                    cf, tf = _hermite_eval(ck, f), _hermite_eval(tk, f)
                    cc = c0.lerp(cf, e)
                    d1, l1 = (tf - cf).normalized(), (tf - cf).length
                    qd = Quaternion().slerp(d0.rotation_difference(d1), e)       # the aim turns at a steady rate instead of sweeping past the camera
                    ck2.append((f, cc))
                    tk2.append((f, cc + (qd @ d0) * (l0 + (l1 - l0) * e)))
                if ck2[-1][0] != f1:
                    ck2.append((f1, _hermite_eval(ck, f1)))
                    tk2.append((f1, _hermite_eval(tk, f1)))
                ck, tk = ck2, tk2
        prev_end[0] = (_hermite_eval(ck, f1).copy(), _hermite_eval(tk, f1).copy())
        return add_shot(scene, col_cams, tag, f0, [(f, tuple(p)) for f, p in ck], [(f, tuple(p)) for f, p in tk], lens=lens, fstop=fstop,
                        shake=shake, seed=seed, name=name or f"S05_{tag}", lens_keys=lens_keys, step=step, **K)

    def cab_pt(f, dx=0.0, dy=0.0, dz=0.14):
        p, yaw, _ = cab_frame(0, f)
        return (p.x + dx, p.y + dy, p.z - CAB_DROP + dz)

    def gz(x, y, dz=0.0):
        return ground.z(x, y, default=0.0) + dz
    # the lines of the gondola: up cabin x+0, down cabin x+0.6, masts at x-0.4 / x+1.0 -> the outside shots stay WEST of everything (x-1.05 or more)
    # The cabin moves 0.0375 BU per frame along a slanted cable, so a few world-space keys (the old 1 / 160 / 300) made the spline lag behind
    # it and the camera sank INTO the cabin (frames ~15-110).  The three cabin shots are therefore keyed cabin-relative, every 6 frames.
    ss_ = lambda x_: (lambda c_: c_ * c_ * (3 - 2 * c_))(max(0.0, min(1.0, x_)))

    def cab_keys(f0, f1, off, step=1):          # every camera sample is a key: with wider steps the spline eased in and lagged behind the moving cabin for the first frames
        return [(f_, cab_pt(f_, *off(f_))) for f_ in sorted(set(list(range(f0, f1, step)) + [f1]))]

    def hermite_off(keys):
        ks_ = [(f_, Vector(v_)) for f_, v_ in keys]
        return lambda f_: _hermite_eval(ks_, f_)
    # 1: opens on the frame the transition from scene 4 ends on: the camera is pressed against the red FRONT wall of the cabin (the whole picture is
    # red) and rides along with it while scene 4 dissolves into this frame.  Then the camera slides sideways out of the cabin's way and brakes to a
    # halt in the WORLD, the cabin drives on up the line past it, the camera catches up on the west side, overtakes and settles into the old
    # framing in front of the cabin (CAB_WIDE_CAM), which it keeps until frame 300 as before.
    t1_Vc = lambda f_: Vector(cab_pt(f_, 0.0, 0.0, 0.0))                         # cabin origin (floor centre) in the world
    def t1_Vcf(g_):
        g0_ = int(math.floor(g_))
        return t1_Vc(g0_).lerp(t1_Vc(g0_ + 1), g_ - g0_)
    t1_F_H, t1_F_S1 = timing.TRANSITION["04_Sledding"] + 11, 80          # close-up held until t1_F_H (>= the 30-frame dissolve); lateral slide ends at t1_F_S1
    t1_F_D0, t1_F_D1, t1_F_H2 = 45, 85, 110                                  # braking of the camera rig starts / ends (stands still), catch-up starts
    t1_F_END = 270                                                     # back in the old framing
    t1_SIDE = Vector((-1.05, 0.30, 0.15))                              # where the camera waits (west of the cable line, clear of the masts at -0.4)
    t1_CEN, t1_WIDE_T = Vector((0.0, 0.0, 0.10)), Vector(CAB_WIDE_TGT)
    def t1_rig_time(f_):
        """cabin time of the camera rig: = f while it rides along, brakes (speed 1 -> 0 on a smoothstep) and stands still"""
        if f_ <= t1_F_D0:
            return float(f_)
        n_ = 40
        u_ = min(1.0, (f_ - t1_F_D0) / float(t1_F_D1 - t1_F_D0))
        lost = sum(ss_((k_ + 0.5) / n_ * u_) for k_ in range(n_)) / n_ * u_ * (t1_F_D1 - t1_F_D0)
        return f_ - lost if f_ < t1_F_D1 else t1_F_D1 - 0.5 * (t1_F_D1 - t1_F_D0)
    def t1_vc_dir(f_):
        return t1_Vc(f_ + 1) - t1_Vc(f_)
    def t1_hs(p0, v0, p1, v1, f0_, f1_, f_):
        u_ = (f_ - f0_) / float(f1_ - f0_)
        dt_ = float(f1_ - f0_)
        return (p0 * (2 * u_ ** 3 - 3 * u_ ** 2 + 1) + v0 * dt_ * (u_ ** 3 - 2 * u_ ** 2 + u_) + p1 * (-2 * u_ ** 3 + 3 * u_ ** 2) + v1 * dt_ * (u_ ** 3 - u_ ** 2))
    t1_W_STOP = t1_Vcf(t1_rig_time(t1_F_D1)) + t1_SIDE
    t1_CATCH = [(t1_F_H2, t1_W_STOP, Vector((0.0, 0.0, 0.0))), (195, t1_Vc(195) + Vector((-0.95, 0.45, 0.18)), t1_vc_dir(195) * 1.3),
             (230, t1_Vc(230) + Vector((0.0, 0.60, 0.16)), t1_vc_dir(230)), (t1_F_END, t1_Vc(t1_F_END) + Vector(CAB_WIDE_CAM), t1_vc_dir(t1_F_END))]
    t1_drift = hermite_off([(t1_F_END, CAB_WIDE_CAM), (300, (0.12, 0.60, 0.16))])
    def t1_cam1_world(f_):
        if f_ <= t1_F_D1 or f_ <= t1_F_H2:
            off_ = Vector(CAB_CLOSE_CAM).lerp(t1_SIDE, ss_((f_ - t1_F_H) / float(t1_F_S1 - t1_F_H)))
            return t1_Vcf(t1_rig_time(f_)) + off_
        if f_ >= t1_F_END:
            return t1_Vc(f_) + t1_drift(f_)
        for (a_, pa_, va_), (b_, pb_, vb_) in zip(t1_CATCH[:-1], t1_CATCH[1:]):
            if f_ <= b_:
                return t1_hs(pa_, va_, pb_, vb_, a_, b_, f_)
    def t1_tgt1_world(f_):
        rel_ = Vector(CAB_CLOSE_TGT).lerp(t1_CEN, ss_((f_ - t1_F_H) / float(t1_F_D1 - t1_F_H)))
        rel_ = rel_.lerp(t1_WIDE_T, ss_((f_ - 230) / float(t1_F_END - 230)))
        return t1_Vc(f_) + rel_
    t1_fr1_ = sorted(set(list(range(1, 300, 2)) + [41, 45, 80, 85, 110, 195, 230, 270, 300]))
    cam01_ = shot("01_CabinFront", 1, [(f_, tuple(t1_cam1_world(f_))) for f_ in t1_fr1_], [(f_, tuple(t1_tgt1_world(f_))) for f_ in t1_fr1_],
                  lens=CAB_CLOSE_LENS, fstop=CAB_CLOSE_FSTOP, shake=0.0003, seed=51, name="S05_01_CabinFront")
    add_camera_veil(col_cams, cam01_, "S05_Veil", CAB_VEIL_RGB, [(1, 1.0), (36, 1.0), (48, 0.0)], dist=0.016)     # (close to the lens: no snowflake gets in front of it) same flat red as the end of scene 4, gone before the camera leaves the wall
    cam01_.data["wf_near"] = 0.012                    # starts 5.6 cm from the (animated) cabin wall: see clip_tune
    # ascent: every cut keeps the viewing direction (front of the cabin -> its west side -> out of the window towards the east -> the east side of the tower)
    # (cabin-relative from the very first frame: it starts exactly where shot 1 stopped and glides round the front corner to the west side)
    shot("02_OutsideSide", 301,
         cab_keys(301, 560, hermite_off([(301, (0.12, 0.60, 0.16)), (345, (-0.62, 0.66, 0.28)), (400, (-1.15, 0.30, 0.32)), (470, (-1.3, -0.3, 0.32)), (560, (-1.2, 0.5, 0.40))])),
         cab_keys(301, 560, hermite_off([(301, (0.0, -0.07, 0.07)), (345, (0.0, -0.03, 0.10)), (400, (0.0, 0.0, 0.14)), (470, (0.0, 0.0, 0.14)), (560, (0.0, 0.0, 0.14))])),
         lens=30, fstop=6, seed=52, name="S05_02_OutsideSide", soft=False, step=1, lens_keys=[(301, 30.0), (400, 40.0), (560, 40.0)])
    # 3: from INSIDE the cabin (in front of the heroes, 4-5 cm clear of the front glass), looking back over them down the valley
    shot("03_Valley", 561,
         cab_keys(561, 780, hermite_off([(561, (0.0, 0.07, 0.14)), (700, (0.0, 0.08, 0.17)), (780, (0.0, 0.07, 0.14))])),
         cab_keys(561, 780, hermite_off([(561, (0.0, -0.6, -0.3)), (700, (-0.4, -1.0, -0.4)), (780, (-0.2, -0.8, -0.3))])),
         lens=20, fstop=7, seed=53, name="S05_03_Valley", soft=False, step=1)
    shot("04_TowerBelow", 781, [(781, cab_pt(781, 1.18, 2.0, -0.05)), (860, cab_pt(860, 1.18, 1.0, 0.0)), (945, cab_pt(945, 1.18, 0.0, 0.2))],
         [(781, cab_pt(781)), (860, cab_pt(860)), (945, cab_pt(945))], lens=32, fstop=6, seed=54, name="S05_04_TowerBelow", soft=False)
    # summit: the heroes leave through the west door, cross the deck, take the gear from the rack next to the start gate and carry it to the gate
    zt = ground.z(top_p.x, top_p.y - 0.8, default=SUMMIT_Z)
    shot("05_SummitExit", 946, [(946, (top_p.x + 1.5, top_p.y - 1.9, zt + 0.35)), (1020, (top_p.x + 1.2, top_p.y - 2.0, zt + 0.30)), (min(T0_.values()) - 1, (top_p.x + 0.6, top_p.y - 1.6, zt + 0.26))],
         [(946, (top_p.x - 0.1, top_p.y - 0.1, zt + 0.10)), (1020, (top_p.x - 0.4, top_p.y - 0.8, zt + 0.08)), (min(T0_.values()) - 1, (RACK[0] + 0.05, RACK[1] + 0.45, zt + 0.08))],
         lens=32, fstop=5, shake=0.003, seed=55, name="S05_05_SummitExit")
    # the three summit shots all stay east of the heroes (looking west), then the camera rises behind the start line, looking south the way the descent goes
    # close and low, from the north-east (the heroes face south, towards the rack): the reach, the grab and the lift are readable; the aim moves from the
    # pigeon's skis to the capybara's board and the camera drifts back towards where 07_Ride starts
    shot("06_Rack", T0_["capy"], [(T0_["capy"], (RACK[0] + 0.62, RACK[1] + 0.62, zt + 0.20)), (TAKE["pigeon"], (RACK[0] + 0.55, RACK[1] + 0.58, zt + 0.19)),
                                  (WALK0["pigeon"], (RACK[0] + 1.05, RACK[1] + 0.15, zt + 0.22))],
         [(T0_["capy"], (RACK[0] - 0.12, RACK[1] + 0.16, zt + 0.12)), (TAKE["capy"], (RACK[0] - 0.10, RACK[1] + 0.16, zt + 0.12)), (TAKE["pigeon"], (RACK[0] + 0.08, RACK[1] + 0.16, zt + 0.13)),
          (WALK0["pigeon"], (RACK[0] + 0.05, RACK[1] + 0.25, zt + 0.10))], lens=34, fstop=4, shake=0.0015, seed=56, name="S05_06_Rack", soft=False)
    # the heroes lay the gear down north of the rack, step on and glide to the start spot: a high view from the north-east that drifts round to the start gate
    shot("07_Ride", WALK0["pigeon"] + 1, [(WALK0["pigeon"] + 1, (RACK[0] + 1.05, RACK[1] + 0.25, zt + 0.22)), (PH["capy"][3], (RACK[0] + 0.95, RACK[1] + 1.20, zt + 0.30)),
                                        (PH["pigeon"][3] + 20, (RACK[0] + 0.55, RACK[1] + 1.55, zt + 0.34)), (RE["pigeon"], (gate[0] + 1.0, gate[1] + 2.6, zt + 0.30)),
                                        (1299, (gate[0] + 0.9, gate[1] + 2.7, zt + 0.30))],
         [(WALK0["pigeon"] + 1, (RACK[0] + 0.0, RACK[1] + 0.40, zt + 0.08)), (PH["capy"][3], (RACK[0] + 0.0, RACK[1] + 0.45, zt + 0.08)),
          (PH["pigeon"][3] + 20, (RACK[0] - 0.45, RACK[1] + 0.45, zt + 0.06)), (RE["pigeon"], (gate[0] + 0.1, gate[1] + 0.7, zt + 0.08)), (1299, (gate[0] + 0.1, gate[1] + 0.7, zt + 0.08))],
         lens=34, fstop=5, shake=0.002, seed=57, name="S05_07_Ride")

    # ------------------------------------------------------------------ the descent cameras
    # Few, long shots.  Inside one shot the camera only glides slowly (smoothed rider position / heading, offsets interpolated with
    # smoothstep), so it never whips around a corner.  The camera only cuts to the OTHER hero (the two are 12-20 BU apart): both shots
    # use the same reference framing and the cut frame is chosen where both riders head the same way -> the picture hardly changes.
    def _heading(rp, f):
        v = Vector((0, 0, 0))
        for k in range(-36, 37, 6):
            d = rp.dir(f + k)
            v += Vector((d.x, d.y, 0))
        return v.normalized() if v.length > 1e-6 else Vector((0, -1, 0))

    def _spos(rp, f):
        v = Vector((0, 0, 0))
        n = 0
        for k in range(-9, 10, 3):
            p = rp.pos(f + k)
            v += Vector((p.x, p.y, 0))
            n += 1
        return v / n

    def _lift(f, air):
        for a in air:
            if a['f0'] <= f <= a['f1']:
                return a.get('cam_h', a['h']) * math.sin(math.pi * (f - a['f0']) / float(max(1, a['f1'] - a['f0'])))
        return 0.0

    REF = (0.9, 0.5, 0.25, 30.0)                  # back, side, up, lens: the reference framing every cut to the other hero uses
    FRONT = (-2.0, 0.25, 0.25, 30.0)

    def _offs(wps, f):
        if f <= wps[0][0]:
            return wps[0][1:]
        for a, b in zip(wps, wps[1:]):
            if a[0] <= f <= b[0]:
                u = (f - a[0]) / float(max(1, b[0] - a[0]))
                e = u * u * (3 - 2 * u)
                return tuple(a[i] + (b[i] - a[i]) * e for i in range(1, 5))
        return wps[-1][1:]

    def follow_pt(rp, air, f, back, side, up, gt=None):
        gt = gt or (ground_p if rp is rp_p else ground)             # the pigeon's own ground: no roof over the tunnel
        P, D = _spos(rp, f), _heading(rp, f)
        q = P - D * back + Vector((D.y, -D.x, 0)) * side
        lf = _lift(f, air)
        return (q.x, q.y, ground.z(q.x, q.y, default=0.0) + up + 0.5 * lf), (P.x + D.x * 0.12, P.y + D.y * 0.12, gt.z(P.x, P.y, default=0.0) + 0.07 + 0.8 * lf)

    follow_n = [0]

    def follow(who, f0, f1, wps, seed, shake=0.0015):
        rp, air = (rp_c, cap_air) if who == 'c' else (rp_p, pig_air)
        fr = list(range(int(f0), int(f1), 15)) + [int(f1)]
        ck, tk = [], []
        for f in fr:
            b, s_, u_, _ = _offs(wps, f)
            c_, t_ = follow_pt(rp, air, f, b, s_, u_)
            ck.append((f, c_))
            tk.append((f, t_))
        lk = [(f, _offs(wps, f)[3]) for f in fr]
        follow_n[0] += 1
        shot(f"{10 + follow_n[0]:02d}_{who}", f0, ck, tk, lens=wps[0][4], fstop=6, shake=shake, seed=60 + follow_n[0], lens_keys=lk,
             name=f"S05_{10 + follow_n[0]:02d}_follow_{who}")
        return ck[-1][1], tk[-1][1]

    def heading_gap(f):
        return math.degrees(_heading(rp_c, f).angle(_heading(rp_p, f)))

    _good, _st = [], None
    for _f in range(1300, 5000, 4):                                      # where do the riders head the same way (< 15 deg)?  (printed for tuning the cuts)
        _g = heading_gap(_f) < 15.0
        if _g and _st is None:
            _st = _f
        if not _g and _st is not None:
            _good.append((_st, _f))
            _st = None
    print("[S05] headings agree (<15 deg) in:", [(a_, b_) for a_, b_ in _good if b_ - a_ >= 24])

    def pick_cut(nom, win=36):
        best = min(range(nom - win, nom + win + 1, 2), key=lambda f: heading_gap(f) + 0.02 * abs(f - nom))
        print(f"[S05] cut {nom}: chosen {best}, riders' headings differ {heading_gap(best):.0f} deg")
        return best

    R_ = REF
    SIDE = (0.2, 1.4, 0.2, 36.0)
    FLIPV = (0.2, 2.0, 0.5, 32.0)
    # cuts between the heroes: chosen where both ride the same way (their headings agree), always out of / into the same reference framing
    cut_nom = [(tm(1655), 36), (tm(1990), 36), (tm(2330), 30), (3480, 20), (4128, 12)]
    fA, fB, fC, fD, fG = [pick_cut(n_, w_) for n_, w_ in cut_nom]
    fH0 = pick_cut(2680, 4)
    fB, fC = max(fB, fA + 200), max(fC, fB + 200)
    follow('c', 1300, fA - 1, [(1300, 0.9, 0.20, 0.25, 30.0), (tm(1450), 1.3, 0.9, 0.6, 28.0), (fA - 1,) + R_], 61)      # starts closer to the line: it passes between the posts of the start gate
    follow('p', fA, fB - 1, [(fA,) + R_, (tm(1760),) + SIDE, (tm(1880), 1.8, 1.1, 0.8, 28.0), (fB - 1,) + R_], 62)
    follow('c', fB, fC - 1, [(fB,) + R_, (tm(2100), 0.5, 0.9, 0.08, 26.0), (tm(2230), 1.6, 1.5, 1.4, 26.0), (fC - 1,) + R_], 63)
    # the pigeon's hop (2565) is seen from the side; the cut to the capybara happens inside the same side framing, before its spin (2614)
    follow('p', fC, fH0 - 1, [(fC,) + R_, (tm(2430), 1.0, 0.7, 0.15, 28.0), (tm(2500),) + SIDE, (fH0 - 1,) + SIDE], 64)
    follow('c', fH0, fD - 1, [(fH0,) + SIDE, (tm(2680),) + SIDE, (tm(2790), 1.4, 1.2, 0.9, 28.0), (tm(2900), 1.0, 0.9, 0.3, 32.0), (tm(2950),) + FLIPV, (tm(3040),) + FLIPV,
                               (tm(3150), 1.6, 1.4, 1.2, 26.0), (tm(3250), 0.8, 0.9, 0.15, 28.0), (fD - 1,) + R_], 65)       # spin and flip from the side
    M0, M1 = F_MC - 50, F_MP + 40                 # the merge shot
    follow('p', fD, M0, [(fD,) + R_, (tm(3440), 1.2, 0.8, 0.5, 28.0), (tm(3540), 0.5, 1.1, 0.1, 26.0), (M0,) + R_], 74)
    # the merge: the camera waits behind the junction and both riders flow into the frame together, heading away like in the shots around it
    jz = ground.z(J[0], J[1], default=0.0)
    Dj = _heading(rp_c, F_MC)
    mq = Vector((J[0], J[1], 0)) - Dj * 3.2
    mz = max(jz + 0.9, ground.z(mq.x, mq.y, default=0.0) + 0.7)
    mq2 = Vector((J[0], J[1], 0)) - Dj * 2.6
    shot("Merge", M0 + 1, [(M0 + 1, (mq.x, mq.y, mz)), (M1, (mq2.x, mq2.y, max(jz + 0.8, ground.z(mq2.x, mq2.y, default=0.0) + 0.6)))],
         [(M0 + 1, (J[0] + Dj.x * 0.3, J[1] + Dj.y * 0.3, jz + 0.15)), (F_MC + 20, (J[0], J[1], jz + 0.12)), (M1, (J[0] + Dj.x * 1.5, J[1] + Dj.y * 1.5, jz + 0.1))],
         lens=30, fstop=5, shake=0.0015, seed=78, name="S05_Merge")
    follow('p', M1 + 1, fG - 1, [(M1 + 1,) + R_, (3975, 1.4, 1.0, 0.7, 28.0), (4055, 0.9, 1.15, 0.3, 27.0), (fG - 1,) + R_], 68)
    follow('c', fG, F_X - 161, [(fG,) + R_, (4225, 1.5, 1.4, 1.0, 26.0), (F_X - 161,) + R_], 69)
    # the arch (slow motion): the camera leaves the chase of the capybara and glides round to the front of the arch (no cut): the pigeon spins in the
    # tunnel while the capybara flips over its roof
    za = ground_p.z(0.0, YS, default=0.0)                        # the floor of the tunnel (= the pad plane), not the roof
    f_a0, f_a1 = F_X - 160, F_X + 80
    f_a2, f_a3 = F_X - 110, F_X - 68
    c0, t0_ = follow_pt(rp_c, cap_air, f_a0, *REF[:3])
    pc_ = lambda f: rp_c.pos(f)
    pp_ = lambda f: rp_p.pos(f)
    zf = za + 0.95
    shot("Arch", f_a0,
         [(f_a0, c0), (f_a2, (-5.4, YS - 4.4, za + 1.3)), (f_a3, (-3.2, YS - 4.0, za + 1.05)), (F_X, (-1.0, YS - 3.8, za + 1.0)), (f_a1, (0.9, YS - 3.6, za + 0.9))],
         [(f_a0, t0_), (f_a2, (pc_(f_a2).x + 0.6, YS, za + 0.8)), (f_a3, (-1.0, YS, za + 0.85)), (F_X, (0.0, YS, za + 0.85)), (f_a1, (0.5, YS, za + 0.5))],
         lens=30, fstop=6, shake=0.0008, seed=91, name="S05_Arch", lens_keys=[(f_a0, 30.0), (f_a3, 32.0), (F_X, 32.0), (f_a1, 32.0)])
    # after the arch the camera stays AHEAD of the pigeon (it rides towards it) until the finish camera takes over
    f_fin0 = G_P - 100
    q0, _ = follow_pt(rp_p, pig_air, f_a1 + 1, FRONT[0] - 1.4, -0.25, 0.25)
    up0 = zf - ground.z(q0[0], q0[1], default=0.0)
    follow('p', f_a1 + 1, f_fin0 - 1, [(f_a1 + 1, -3.4, -0.25, up0, 32.0), (f_a1 + 110, FRONT[0], 0.25, 0.25, 30.0), (f_fin0 - 1,) + FRONT], 70, shake=0.0008)
    fz = ground.z(FIN[0], FIN[1], default=0.0)
    print("[S05] descent cameras: cuts", fA, fB, fC, fH0, fD, fG, "finish camera from", f_fin0)
    # finish: a camera south-east of the gate looks north-west, the way the last shots looked; the pigeon, then the capybara ride through the gate
    # and run out towards the village
    pm = (pc_end + pp_end) * 0.5
    fcx, fcy = FIN[0] + 3.5, FIN[1] - 3.4
    fcz = gz(fcx, fcy, 0.34)
    sm = lambda u: (lambda v: v * v * (3 - 2 * v))(min(1.0, max(0.0, u)))
    f_keys = list(range(f_fin0, F_END, 20)) + [F_END]
    ftg = []
    for f in f_keys:
        pp, pc = pp_(f), pc_(f)
        t = Vector((pp.x, pp.y, 0.0)).lerp(Vector((pc.x, pc.y, 0.0)), sm((f - (G_P + 25)) / 90.0))
        t = t.lerp(Vector((pm.x, pm.y, 0.0)), sm((f - (G_C + 40)) / float(max(1, F_END - G_C - 40))))
        ftg.append((f, (t.x, t.y, gz(t.x, t.y, 0.14))))
    shot("Finish", f_fin0, [(f_fin0, (fcx, fcy, fcz)), (F_END, (fcx + 0.2, fcy - 0.4, fcz + 0.04))], ftg,
         lens=30, fstop=5, shake=0.0012, seed=96, name="S05_Finish")
    rc_a = (pm.x + 3.3, pm.y + 1.9, max(pm.z + 0.9, gz(pm.x + 3.3, pm.y + 1.9, 0.6)))        # the camera stays north-east of the heroes (the way the walk to the village then looks): no swing round them
    rc_b = (pm.x + 3.0, pm.y + 1.7, max(pm.z + 0.7, gz(pm.x + 3.0, pm.y + 1.7, 0.5)))
    rc_c = (pm.x + 2.8, pm.y + 1.5, max(pm.z + 0.55, gz(pm.x + 2.8, pm.y + 1.5, 0.4)))
    shot("ArrivalWide", F_END + 1, [(F_END + 1, (fcx + 0.2, fcy - 0.4, fcz + 0.04)), (F_END + 60, rc_a)],
         [(F_END + 1, (pm.x, pm.y, pm.z + 0.2)), (F_END + 60, (pm.x, pm.y, pm.z + 0.12))], lens=28, fstop=7, shake=0.0012, seed=90, name="S05_Arrival")
    cz = lambda x, y, up: gz(x, y, up)
    # one calm two-shot of the reunion (no cut between the heroes): the camera rises a little and drifts closer
    shot("Reunion", F_END + 61, [(F_END + 61, rc_a), (F_Gp, rc_b), (F_PK + 40, rc_c)],
         [(F_END + 61, (pm.x, pm.y, pm.z + 0.12)), (F_Gp, (pm.x, pm.y, pm.z + 0.14)), (F_PK + 40, (pm.x, pm.y, pm.z + 0.14))], lens=32, fstop=5, shake=0.0012, seed=91, name="S05_Reunion")
    mid_at = lambda f: (lambda u: (pm.x + (VILLAGE[0] - pm.x) * u, pm.y + (VILLAGE[1] - pm.y) * u))(
        min(1.0, max(0.0, (f - F_W0) / float(F_W1 - F_W0))) ** 2 * (3 - 2 * min(1.0, max(0.0, (f - F_W0) / float(F_W1 - F_W0)))))

    def tgt(f, up=0.12):
        x, y = mid_at(f)
        return (x, y, gz(x, y, up))
    f_w = F_PK + 41
    f_mid = (f_w + F_W1) // 2
    w0, w1, w2 = (0.3, -133.0 - VSH), (-0.3, -137.4 - VSH), (-1.0, -141.0 - VSH)
    shot("ToVillage", f_w, [(f_w, (w0[0], w0[1], cz(w0[0], w0[1], 1.5))), (f_mid, (w1[0], w1[1], cz(w1[0], w1[1], 1.0))), (F_W1, (w2[0], w2[1], cz(w2[0], w2[1], 0.55)))],
         [(f_w, tgt(f_w)), (f_mid, tgt(f_mid)), (F_W1, tgt(F_W1))], lens=26, fstop=6, shake=0.002, seed=93, name="S05_ToVillage")
    shot("DuskRise", F_W1 + 1, [(F_W1 + 1, (w2[0], w2[1], cz(w2[0], w2[1], 0.55))), (F_W1 + 90, (-0.6, -139.5 - VSH, cz(-0.6, -139.5 - VSH, 2.0))), (last, (0.0, -134.0 - VSH, cz(0.0, -134.0 - VSH, 7.5)))],
         [(F_W1 + 1, tgt(F_W1)), (F_W1 + 90, (0.0, -150.0 - VSH, 1.4)), (last, (0.0, -160.0 - VSH, 3.0))], lens=28, fstop=7, shake=0.002, seed=94, name="S05_DuskRise")
    # ---- the ascent cameras must never fly through a cabin, a tower or the chalets (checked frame by frame, printed)
    from core.compat import _fcurves_of as _fc
    bad = []
    for co in [o for o in col_cams.objects if o.type == 'CAMERA' and o.name.startswith("05_Cam_0")]:
        fcs = {fc.array_index: fc for fc in _fc(co) if fc.data_path == "location"}
        if len(fcs) < 3:
            continue
        fr0, fr1 = int(fcs[0].keyframe_points[0].co.x), int(fcs[0].keyframe_points[-1].co.x)
        inside_ok = co.name.startswith(("05_Cam_01", "05_Cam_03"))
        for f_ in range(fr0, min(fr1, 1000) + 1, 3):
            c_ = Vector((fcs[0].evaluate(f_), fcs[1].evaluate(f_), fcs[2].evaluate(f_)))
            for i_ in range(N_CAB):
                if i_ == 0 and inside_ok:
                    continue
                pw, yw, _ = cab_frame(i_, f_)
                d_ = c_ - Vector((pw.x, pw.y, pw.z - CAB_DROP))
                cy_, sy_ = math.cos(-yw), math.sin(-yw)
                lx_, ly_ = d_.x * cy_ - d_.y * sy_, d_.x * sy_ + d_.y * cy_
                if abs(lx_) < 0.25 and abs(ly_) < 0.22 and -0.05 < d_.z < 0.47:
                    bad.append((co.name, f_, f"cab{i_}"))
            for k_ in range(1, N_TOWER + 1):
                tp_ = lift_cable(k_ / (N_TOWER + 1.0))
                if -0.55 < c_.x - tp_.x < 1.15 and abs(c_.y - tp_.y) < 0.15 and c_.z < tp_.z + 0.2:
                    bad.append((co.name, f_, f"tower{k_}"))
            for (bx, by, bw, bd) in ((-2.2, -3.4, 0.5, 0.75), (3.9, -1.8, 0.6, 1.0), (bot_ch.x, bot_ch.y, 0.6, 1.0)):
                if abs(c_.x - bx) < bw and abs(c_.y - by) < bd and c_.z < ground.z(bx, by, default=0.0) + 0.9:
                    bad.append((co.name, f_, "chalet"))
    bad_o = [b_ for b_ in bad if not b_[0].startswith(("05_Cam_01", "05_Cam_03"))]       # shots 1 and 3 are inside / in front of the cabin by design
    print("[S05] camera collisions (ascent, outside shots):", bad_o[:12], len(bad_o), "| inside shots:", len(bad) - len(bad_o))
    # no tree or rock may stand on a rider's line (heroes and NPC), the pistes or the camera paths: crown / rock size + a margin
    from core.compat import _fcurves_of
    cam_xy = []
    for co in [o for o in col_cams.objects if o.type == 'CAMERA']:
        fcs = {fc.array_index: fc for fc in _fcurves_of(co) if fc.data_path == "location"}
        if 0 in fcs and 1 in fcs:
            fr0, fr1 = int(fcs[0].keyframe_points[0].co.x), int(fcs[0].keyframe_points[-1].co.x)
            cam_xy += [(fcs[0].evaluate(f_), fcs[1].evaluate(f_)) for f_ in range(fr0, fr1 + 1, 6)]
    piste_xy = piste_band_pts(extra=0.45, step=0.5)               # every point of every groomed ribbon (+ its edge): nothing may stand on a piste
    props = [o for o in col_env.objects if o.name.startswith(("S5Pine_", "S5Rock_")) and "Master" not in o.name and "TPL" not in o.name]
    gone = clear_props_near(props, ride_xy + cam_xy + piste_xy + [(0.0, -144.9 - VSH), (-0.45, -144.9 - VSH), (0.45, -144.9 - VSH)],
                            lambda o: (0.30 + 0.38 * o.scale[0]) if o.name.startswith("S5Pine_") else (0.30 + 1.05 * o.scale[0]))
    print(f"[S05] trees / rocks cleared off the riders' lines, pistes and camera paths: {gone}")
    # the pines along the gondola line (S5Asc_Pine_*) are not hidden but slid to the RIGHT (as seen by the camera at the moment
    # the rider passes) until they are clear of the riders' lines and camera paths (e.g. the pigeon at frame ~1495)
    asc = [o for o in col_env.objects if o.name.startswith("S5Asc_Pine_") and "Master" not in o.name and o.scale[0] > 0.01]
    rider_f = [(f_, Vector(v_[0])) for d_ in (poses_c, poses_p) for f_, v_ in d_.items()]

    def right_of_camera(o):
        bf, _ = min(rider_f, key=lambda fv: (fv[1].x - o.location.x) ** 2 + (fv[1].y - o.location.y) ** 2)
        scene.frame_set(int(bf))
        cam_o = scene.camera
        if cam_o is None:
            return Vector((1.0, 0.0))
        rv = cam_o.matrix_world.to_quaternion() @ Vector((1.0, 0.0, 0.0))
        v2 = Vector((rv.x, rv.y))
        return v2.normalized() if v2.length > 1e-4 else Vector((1.0, 0.0))
    moved, hid = push_props_aside(asc, ride_xy + cam_xy + piste_xy, lambda o: 0.30 + 0.38 * o.scale[0], right_of_camera, ground)
    scene.frame_set(scene.frame_start)
    print(f"[S05] ascent pines moved to the right of the riders' lines: {len(moved)}; hidden: {len(hid)}")
    scene.camera = [o for o in col_cams.objects if o.type == 'CAMERA'][0]
    flush_interp()
    for rig in (rig_pigeon, rig_capy):
        soften_rig(rig, last)
    return scene
