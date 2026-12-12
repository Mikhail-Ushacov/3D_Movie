"""Scene 5 - gondola to the summit and the long ski / snowboard descent.  250 s, story frame == scene frame.

 1-945      closed gondola up the mountain (wind, big snow, towers, clouds)
 946-1300   summit: the heroes step out, wind and big flakes, the capybara takes a snowboard, the pigeon skis and poles
 1300-2350  together down the upper slope (big turns)
 2350-3300  they split at a fork: camera alternates between them (jumps, spin, moguls)
 3300-3700  the big kicker: the capybara flips OVER the pigeon, who waits in the landing zone
 3700-5300  split again - they come down to the village from different sides
 5300-6000  reunion at the foot, camera rises toward the village lights (dusk) -> scene 6
"""
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_bone, kf_constraint, set_key_interp, flush_interp, set_child_of_bone, unwrap_yaw,
)
from core.materials import get_snow_material, get_mountain_material, get_wood_material, get_matte_material, get_emissive_material
from core.animation import pose_pigeon_seated, pose_capybara_seated, key_pigeon_root_drop, pose_pigeon_ski
from core.camera import add_shot
from core.choreo import Actor
from core.fx import create_falling_snow_system
from core.terrain import GroundSampler, heightfield, fbm, snow_drift
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_pine_tree, _box_to_bm, paint_sign_texture
from assets.props_extra import build_trail_flag, build_flying_bird, fly_bird, animate_sway, story_range, _finish, clear_props_near, push_props_aside
from core.trails import build_trails
from core.dusk import animate_world_dusk
from assets.props_winter import (
    build_chalet, build_lift_tower, build_gondola_cabin, build_ski_pair, build_snowboard, build_ski_pole, build_xmas_tree,
    build_trail_sign, build_snowboard_capy,
)
from assets.people import random_person
from assets.props_winter import animate_gondola_doors
from assets.riders import animate_rider, RiderPath, sample_path, _at, anchors_fn, offset_polyline
from assets.lift import CableLoop

SCENE = "05_SkiDescent"
SX, SY = 1.3, 1.25
SUMMIT_Z = 26.0


def _sc(pts):
    return [(x * SX, y * SY) for x, y in pts]


T0 = _sc([(0, -3), (0.5, -8), (-1.5, -14), (-4, -20), (-3, -27), (0, -33), (2.5, -39), (3.5, -45)])
A = _sc([(3.5, -45), (1, -50), (-3, -55), (-6.5, -60), (-8, -66), (-6, -71), (-3, -75), (0, -79)])
B = _sc([(3.5, -45), (6, -50), (8.5, -56), (8, -62), (6, -68), (4, -73), (2, -77), (0, -79)])
T1 = _sc([(0, -79), (0, -84), (0, -90), (-1, -93)])
C = _sc([(-1, -93), (-4, -97), (-7.5, -101), (-8, -106), (-5, -110), (-2, -113)])
D = _sc([(-1, -93), (2, -97), (6, -101), (8.5, -106), (5.5, -110), (2.5, -113)])
LIFT_LINE = [(2.0, -2.0), (3.4, -36.0)]            # top, bottom (x, y)
GATE = (0.8, -3.2)
PROFILE = [(30, SUMMIT_Z), (-1, SUMMIT_Z), (-8, 25.2), (-25, 21.5), (-44, 17.0), (-62, 13.5), (-81, 9.5), (-100, 6.0), (-119, 2.5),
           (-135, 0.6), (-150, 0.0), (-190, 0.0)]
def _shifted_t1(shift=1.5):
    p, _ = sample_path(T1, step=1.0)
    n = len(p)
    return [(q.x + shift * math.sin(math.pi * i / (n - 1)) ** 0.8, q.y) for i, q in enumerate(p)]


T1C = _shifted_t1()                  # the capybara's line runs on the snow plateau next to the pigeon's roofless trench
SEG = {'T0': T0, 'A': A, 'B': B, 'T1': T1, 'T1C': T1C, 'C': C, 'D': D}
KICKERS = [('A', 14.0, 0.15), ('A', 33.0, 0.20), ('B', 12.0, 0.14), ('T1C', 7.0, 0.34), ('C', 14.0, 0.20), ('D', 16.0, 0.16)]
yield_deck = []


def _profile_z(y):
    ys = np.array([p[0] for p in PROFILE][::-1], dtype=float)
    zs = np.array([p[1] for p in PROFILE][::-1], dtype=float)
    yy = np.linspace(-195, 35, 4000)
    zz = np.interp(yy, ys, zs)
    k = 110
    zz = np.convolve(np.pad(zz, (k // 2, k // 2), mode='edge'), np.ones(k) / k, mode='valid')[:len(yy)]
    return np.interp(y, yy, zz)


def _seg_at(name, s):
    path, cum = sample_path(SEG[name], step=0.05)
    return _at(path, cum, s)


def lift_cable(s):
    (x0, y0), (x1, y1) = LIFT_LINE[0], LIFT_LINE[1]
    y = y1 + (y0 - y1) * s
    x = x1 + (x0 - x1) * s
    clr = 0.50 + 0.55 * math.sin(math.pi * s) ** 0.8
    return Vector((x, y, float(_profile_z(y)) + clr))


LOOP = CableLoop(lift_cable, 0.60)
CAB_DROP = 0.43
N_CAB = 12


def terrain_factory(nx, ny):
    pts = []
    for nm, seg in SEG.items():
        p, _ = sample_path(seg, step=0.35)
        pts += [(q.x, q.y, 0.0) for q in p]
    lp, _ = sample_path([LIFT_LINE[1], LIFT_LINE[0]], step=0.35)
    pts += [(q.x, q.y, -0.55) for q in lp]               # lift corridor: flat strip, wider
    P = np.array(pts)
    rn = np.clip(1.0 - np.abs(fbm(nx, ny, seed=17, octaves=5, base=4)), 0, 1)
    bump = fbm(nx, ny, seed=33, octaves=4, base=14)
    kick = []
    for nm, sl, hk in KICKERS:
        p, d = _seg_at(nm, sl)
        pp, _ = sample_path(SEG[nm], step=0.1)
        kick.append((nm, p.y, hk, np.array([(q.x, q.y) for q in pp])))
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
        for nm, yk, hk, ref in kick:
            dk = mindist(XY, ref).reshape(X.shape)
            t = Y - yk
            ramp = np.where(t >= 0, np.clip(1 - t / 1.6, 0, 1) ** 1.6, np.clip(1 + t / 0.30, 0, 1) ** 2.0)
            Z = Z + hk * ramp * np.exp(-(dk / 0.9) ** 2)
        dt = mindist(XY, trench_ref).reshape(X.shape)
        tap = np.clip((-80.0 - Y) / 1.6, 0, 1) * np.clip((Y + 92.0) / 1.6, 0, 1)
        Z = Z - tap * (0.30 * np.clip((0.62 - dt) / 0.30, 0, 1) ** 0.8) + tap * 0.22 * np.exp(-((dt - 0.95) / 0.30) ** 2)
        dm = mindist(XY, mog).reshape(X.shape)
        win = np.clip((Y - (-96.0)) / 4.0, 0, 1) * np.clip(((-62.0) - Y) / 4.0, 0, 1)
        Z = Z + 0.05 * np.sin(2 * np.pi * Y / 1.3) * np.cos(2 * np.pi * X / 1.1) * np.exp(-(dm / 1.4) ** 2) * win
        return Z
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
    sweep([lift_cable(k / 160.0) for k in range(161)])
    sweep([lift_cable(k / 160.0) + Vector((LOOP.dx, 0, 0)) for k in range(161)])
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
    for k in range(1, 8):
        s = k / 8.0
        p = lift_cable(s)
        zg = zat(p.x, p.y)
        build_lift_tower(col, f"Gondola_Tower_{k}", (p.x, p.y, zg - 0.02), p.z - zg + 0.04, masts=(-0.40, 1.00), sheaves=(0.0, LOOP.dx))
    for nm, p, sgn in (("Top", lift_cable(1.0), 1), ("Bot", lift_cable(0.0), -1)):
        zf = zat(p.x, p.y)
        bm = bmesh.new()
        _box_to_bm(bm, (p.x + LOOP.dx / 2, p.y - sgn * 0.2, zf + 0.0055), (1.3, 1.9, 0.011), 0)
        d, _ = finalize_mesh(bm, f"Gondola_Deck_{nm}", f"Gondola_Deck_{nm}", col, smooth=False)
        bm.free()
        d.data.materials.append(get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22)))
        yield_deck.append(d)
        build_chalet(col, f"Gondola_Station_{nm}", (p.x + 1.9, p.y + sgn * 0.2, zat(p.x + 1.9, p.y) - 0.003), rot_z=-math.pi / 2,
                     w=1.1, d=0.7, h=0.36, scale=1.5, sign=["GONDOLA"], mat_wall=(0.30, 0.30, 0.34), fdn=0.1)


def build_summit(col, ground, rng):
    zat = lambda x, y: ground.z(x, y, default=SUMMIT_Z)
    gx, gy = GATE
    bm = bmesh.new()
    for sx in (-0.45, 0.45):
        _box_to_bm(bm, (gx + sx, gy, SUMMIT_Z + 0.20), (0.03, 0.03, 0.40), 0)
    _box_to_bm(bm, (gx, gy, SUMMIT_Z + 0.40), (0.95, 0.03, 0.04), 0)
    g, _ = finalize_mesh(bm, "Start_Gate", "Start_Gate", col, smooth=False)
    bm.free()
    g.data.materials.append(get_matte_material("Mat_Gate", (0.12, 0.12, 0.16), rough=0.4, metallic=0.8))
    img = paint_sign_texture("Tex_Start", (0.85, 0.12, 0.10), (1, 1, 1), ["START"], scale_px=8)
    from core.materials import get_image_material
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    vs = [bm.verts.new(p) for p in ((gx - 0.42, gy - 0.02, SUMMIT_Z + 0.30), (gx + 0.42, gy - 0.02, SUMMIT_Z + 0.30),
                                    (gx + 0.42, gy - 0.02, SUMMIT_Z + 0.39), (gx - 0.42, gy - 0.02, SUMMIT_Z + 0.39))]
    f = bm.faces.new(vs[::-1])
    for li, uvv in zip(f.loops, ((0, 1), (1, 1), (1, 0), (0, 0))):
        li[uv].uv = uvv
    _finish(col, bm, "Start_Banner", [get_image_material("Mat_Start_Banner", img, rough=0.5, emit_strength=0.8)])
    for i in range(12):
        x = gx + rng.uniform(-3.0, 3.0)
        y = gy + rng.uniform(-1.5, 2.5)
        fl = build_trail_flag(col, f"Summit_Flag_{i}", (x, y, zat(x, y)), srgb=rng.choice(((0.9, 0.15, 0.12), (0.15, 0.3, 0.9), (0.95, 0.75, 0.1))), h=0.2)
        animate_sway(fl, amp_deg=9.0, period_s=0.9, phase=i * 0.7, axis=1)
    build_chalet(col, "Summit_Hut", (-3.5, 3.0, zat(-3.5, 3.0) - 0.003), rot_z=math.radians(50), w=0.9, d=0.55, h=0.3, scale=1.5, sign=["2400 M"], mat_wall=(0.45, 0.28, 0.14))
    build_trail_sign(col, "Summit_Sign_1", (gx + 1.0, gy + 0.2, zat(gx + 1.0, gy + 0.2)), rot_z=0.3, colour=(0.85, 0.12, 0.1), scale=2.2)
    build_trail_sign(col, "Summit_Sign_2", (gx - 1.2, gy + 0.2, zat(gx - 1.2, gy + 0.2)), rot_z=-0.3, colour=(0.05, 0.05, 0.08), scale=2.2)
    return (gx, gy)


def build_forest(col, ground, rng):
    masters = [build_pine_tree(col, f"S5Pine_Master_{i}", (0, 0, -80), height=1.0, snow_covered=True) for i in range(6)]
    pts = []
    for nm, seg in SEG.items():
        p, _ = sample_path(seg, step=0.5)
        pts += [(q.x, q.y) for q in p]
    pts = np.array(pts)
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
        if dmin < 1.0:
            continue
        if y > -95 and z > 17.5:
            continue
        if y > -12 and abs(x) < 14:
            continue
        if abs(x - 3.0) < 2.6 and -40 < y < 0:
            continue
        if y < -138 and abs(x) < 15:
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < 0.25 for px, py in placed[-90:]):
            continue
        placed.append((x, y))
        o = bpy.data.objects.new(f"S5Pine_{n}", masters[n % 6].data)
        col.objects.link(o)
        h = rng.uniform(0.45, 1.25)
        o.scale = (h, h, h)
        o.location = (x, y, z - 0.01)
        o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        n += 1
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
        if abs(x - 2.7) < 1.8 and abs(y + 5.0) < 2.5:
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
        y = -6.0 - 3.6 * i + rng.uniform(-0.6, 0.6)
        tt = (y - y0) / (y1 - y0)
        cx = x0 + (x1 - x0) * tt
        side = -1 if i % 2 else 1
        x = cx + side * rng.uniform(3.8, 6.5) + (0.6 if side > 0 else 0.0)
        build_chalet(col, f"S5Asc_Chalet_{i}", (x, y, ground.z(x, y, default=0.0) - 0.003), rot_z=math.radians(90 * side + rng.uniform(-20, 20)),
                     w=rng.uniform(0.6, 0.9), d=rng.uniform(0.4, 0.55), h=rng.uniform(0.22, 0.32), scale=rng.uniform(1.1, 1.6),
                     mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.58, 0.24, 0.16))))
    for i in range(16):
        y = rng.uniform(-37.0, -3.0)
        tt = (y - y0) / (y1 - y0)
        cx = x0 + (x1 - x0) * tt
        side = rng.choice((-1, 1))
        x = cx + side * rng.uniform(1.8, 5.0) + (0.6 if side > 0 else 0.0)
        snow_drift(col, f"S5Asc_Drift_{i}", (x, y, 0.0), rng.uniform(1.0, 2.2), rng.uniform(0.6, 1.2), rng.uniform(0.10, 0.22),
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
        if d < 1.2 or d > 9.0:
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


def build_base_village(col, ground, rng):
    for i in range(22):
        for row, yy in enumerate((-148.0, -153.0, -159.0)):
            x = -14.0 + 1.35 * i + rng.uniform(-0.2, 0.2)
            y = yy + rng.uniform(-0.3, 0.3)
            if abs(x) < 3.2 and row == 0:
                continue
            build_chalet(col, f"Base_{i}_{row}", (x, y, ground.z(x, y) - 0.003), rot_z=math.radians((0 if row == 0 else 180) + rng.uniform(-8, 8)),
                         w=rng.uniform(0.55, 0.9), d=rng.uniform(0.4, 0.6), h=rng.uniform(0.22, 0.34), scale=rng.uniform(1.1, 1.7),
                         mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.33, 0.22, 0.16), (0.58, 0.24, 0.16))))
    build_xmas_tree(col, "Plaza_Tree", (0.0, -149.0, ground.z(0.0, -149.0)), height=1.1, seed=9)
    for i in range(6):
        x = -3.0 + i * 1.2
        build_xmas_tree(col, f"Plaza_Tree_{i}", (x, -146.5, ground.z(x, -146.5)), height=0.5, seed=20 + i)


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
    build_stations_and_lift(col_env, GroundSampler([slope]))
    ground = GroundSampler([slope] + yield_deck)
    zat = lambda x, y: ground.z(x, y, default=SUMMIT_Z)
    gate = build_summit(col_env, ground, rng)
    build_forest(col_env, ground, rng)
    build_rocks(col_env, ground, rng)
    build_base_village(col_env, ground, rng)
    build_ascent_dressing(col_env, ground, rng)

    sun_data = bpy.data.lights.new("S05_Sun", type='SUN')
    sun_data.energy = 4.0
    sun_data.color = (1.0, 0.95, 0.88)
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("S05_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(50.0), math.radians(-20.0), math.radians(35.0))
    col_cams.objects.link(sun_obj)
    create_falling_snow_system(col_fx, "S05_Snow", seed=55, fall_speed=0.35, wind=(0.55, 0.05, 0.0), flake_radius=0.0032, density=0.9)
    # day -> dusk, so the cross-dissolve into the evening market (scene 6) is a smooth match instead of a day/night jump
    F_DUSK0 = 4700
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

    def cab_frame(i, f):
        p_, y_, l_ = LOOP.pose(HERO_D0 + i * (LOOP.TOT / N_CAB) + Dof(f))
        return p_, y_ + math.pi, l_          # front glass looks along the direction of travel
    cab_cols = [(0.80, 0.10, 0.10), (0.1, 0.35, 0.8), (0.1, 0.55, 0.3), (0.9, 0.65, 0.1)]
    cabs = []
    for i in range(N_CAB):
        c = build_gondola_cabin(col_life if i else col_chars, f"S05_Cab{i}", cab_cols[i % 4])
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
    pose_pigeon_seated(rig_pigeon, first, leg_angle=1.18, lean=0.06)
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
    F_OUT0 = 960
    for rig, sl, d0 in ((rig_capy, SEAT_C, 0), (rig_pigeon, SEAT_P, 14)):
        f_ = F_OUT0 + d0
        kf_constraint(rig, "RideCab", f_ - 1, 1.0)
        kf_obj(rig, f_ - 1, loc=tuple(cab_world(F_STOP, *sl)), rot=(0, 0, math.pi))
        kf_constraint(rig, "RideCab", f_, 0.0)
        kf_obj(rig, f_, loc=tuple(cab_world(F_STOP, *sl)), rot=(0, 0, math.pi))
    for f in range(first, F_OUT0, 10):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 * math.sin(sec * 1.4), 0.0, 0.30 * math.sin(sec * 0.6)))
        kf_bone(rig_capy, "head", f, rot=(0.05 * math.cos(sec * 1.3), 0.0, -0.25 * math.sin(sec * 0.5)))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.2 * math.sin(sec * 3.0), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.2 * math.sin(sec * 3.0), 0.0))
    top_p = lift_cable(1.0)
    deck_z = zat(top_p.x + 0.3, top_p.y - 0.4)
    exit_c = Vector((top_p.x + 0.45, top_p.y - 0.55, deck_z))
    exit_p = Vector((top_p.x + 0.25, top_p.y - 0.60, deck_z))
    for rig, sl, d0, ex in ((rig_capy, SEAT_C, 0, exit_c), (rig_pigeon, SEAT_P, 14, exit_p)):
        a = cab_world(F_STOP, *sl)
        for k in range(0, 31, 2):
            u = k / 30.0
            e = u * u * (3 - 2 * u)
            pos = a.lerp(ex, e) + Vector((0, 0, math.sin(math.pi * e) * 0.06))
            kf_obj(rig, F_OUT0 + d0 + k, loc=tuple(pos), rot=(0, 0, math.pi))
    pose_pigeon_seated(rig_pigeon, F_OUT0 + 12, leg_angle=1.18, lean=0.06)
    key_pigeon_root_drop(rig_pigeon, F_OUT0 + 44, 0.0)
    for b in ("leg.L", "leg.R", "foot.L", "foot.R", "pelvis", "wing_upper.L", "wing_upper.R"):
        kf_bone(rig_pigeon, b, F_OUT0 + 44, rot=(0.0, 0.0, 0.0))
    pose_capybara_seated(rig_capy, F_OUT0 + 10, lean=0.03)
    for b in ("foot.L", "foot.R", "arm.L", "arm.R", "body"):
        kf_bone(rig_capy, b, F_OUT0 + 40, rot=(0.0, 0.0, 0.0))
    PA = Actor(rig_pigeon, "pigeon", (exit_p.x, exit_p.y), math.pi, ground)
    CA = Actor(rig_capy, "capy", (exit_c.x, exit_c.y), math.pi, ground)
    gx, gy = gate
    PA.idle(F_OUT0 + 45, 1010, yaw=PA.face((gx, gy)))
    CA.idle(F_OUT0 + 45, 1010, yaw=CA.face((gx, gy)))
    timing.add_event("steps", 1011, dur=200)
    # rental stand: the heroes walk over, take their gear from the rack, carry it to the gate
    RS = Vector((2.7, -5.0, 0.0))
    RS.z = zat(RS.x, RS.y)
    build_chalet(col_env, "Rental_Stand", (RS.x + 1.5, RS.y - 0.2, zat(RS.x + 1.5, RS.y - 0.2) - 0.003), rot_z=math.pi / 2,
                 w=0.9, d=0.55, h=0.28, scale=1.3, sign=["RENTAL"], mat_wall=(0.50, 0.25, 0.12))
    bmr = bmesh.new()
    for dx in (-0.35, 0.35):
        _box_to_bm(bmr, (dx, 0.0, 0.10), (0.02, 0.02, 0.20), 0)
    _box_to_bm(bmr, (0, 0.0, 0.19), (0.74, 0.02, 0.02), 0)
    _box_to_bm(bmr, (0, 0.0, 0.07), (0.74, 0.02, 0.02), 0)
    _finish(col_env, bmr, "Rental_Rack", [get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22))], loc=(RS.x, RS.y, RS.z))
    wR_c = (RS.x - 0.30, RS.y - 0.30)
    wR_p = (RS.x + 0.22, RS.y - 0.30)
    CA.walk(1011, 1090, [wR_c], step_frames=2)
    PA.walk(1011, 1090, [wR_p], step_frames=2)
    CA.idle(1091, 1130, yaw=CA.face((RS.x, RS.y)), head_pitch=0.05)
    PA.idle(1091, 1130, yaw=PA.face((RS.x, RS.y)), head_pitch=0.05)
    CA.walk(1131, 1230, [(gx - 0.05, gy + 0.18)], step_frames=2)
    PA.walk(1131, 1230, [(gx + 0.25, gy + 0.15)], step_frames=2)
    timing.add_event("land", 1100, dur=10)
    board = build_snowboard_capy(col_life, "S05_Snowboard", scale=1.6)
    skis = build_ski_pair(col_life, "S05_Skis", scale=1.4, srgb=(0.92, 0.18, 0.12))
    board_c = bpy.data.objects.new("S05_Snowboard_Carry", board.data)
    skis_c = bpy.data.objects.new("S05_Skis_Carry", skis.data)
    col_life.objects.link(board_c)
    col_life.objects.link(skis_c)
    board_c.scale = (1.6,) * 3
    skis_c.scale = (1.4,) * 3
    def lerp_xy(a, b, f, f0, f1):
        u = min(1.0, max(0.0, (f - f0) / float(f1 - f0)))
        u = u * u * (3 - 2 * u)
        return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
    gate_c, gate_p = (gx - 0.05, gy + 0.18), (gx + 0.25, gy + 0.15)
    set_key_interp('BEZIER')
    kf_obj(board_c, first, loc=(RS.x - 0.12, RS.y + 0.04, RS.z + 0.05), rot=(-1.30, 0, -0.2))
    kf_obj(skis_c, first, loc=(RS.x + 0.12, RS.y + 0.04, RS.z + 0.05), rot=(-1.30, 0, 0.2))
    kf_obj(board_c, 1100, loc=(RS.x - 0.12, RS.y + 0.04, RS.z + 0.05), rot=(-1.30, 0, -0.2))
    kf_obj(skis_c, 1100, loc=(RS.x + 0.12, RS.y + 0.04, RS.z + 0.05), rot=(-1.30, 0, 0.2))
    for f in range(1110, 1231, 6):
        cx_, cy_ = lerp_xy(wR_c, gate_c, f, 1131, 1230)
        px_, py_ = lerp_xy(wR_p, gate_p, f, 1131, 1230)
        carry = 1.0 - min(1.0, max(0.0, (f - 1200) / 30.0))          # lower to the snow at the gate
        kf_obj(board_c, f, loc=(cx_ + 0.05 * carry, cy_, zat(cx_, cy_) + 0.06 * carry), rot=(-1.1 * carry, 0, -math.pi / 2 * (1 - carry) - 0.2 * carry))
        kf_obj(skis_c, f, loc=(px_ - 0.05 * carry, py_, zat(px_, py_) + 0.07 * carry), rot=(-1.1 * carry, 0, 0.2 * carry))
    for o in (board_c, skis_c):
        sc_ = o.scale[0]
        kf_obj(o, 1259, scale=(sc_,) * 3)
        kf_obj(o, 1260, scale=(0.0001,) * 3)
    poles = [build_ski_pole(col_life, f"S05_Pole{t}", scale=1.8) for t in "LR"]
    board.parent = rig_capy
    board.location = (0, 0, 0)
    board.rotation_euler = (0, 0, -math.pi / 2)
    skis.parent = rig_pigeon
    skis.location = (0, 0, 0)
    GEAR_ON = 1260
    for o in (board, skis):
        sc = o.scale[0]
        kf_obj(o, first, scale=(0.0001,) * 3)
        kf_obj(o, GEAR_ON - 1, scale=(0.0001,) * 3)
        kf_obj(o, GEAR_ON, scale=(sc,) * 3)
    for t, pole in zip("LR", poles):
        bn = rig_pigeon.data.bones[f"wing_lower.{t}"]
        tail = Vector(bn.tail_local)
        sc = pole.scale[0]
        set_child_of_bone(pole, rig_pigeon, f"wing_lower.{t}", fit_loc=tuple(tail + Vector((0, -0.004, -0.004))), fit_rot_euler=(0.5, 0, 0))
        kf_obj(pole, first, scale=(0.0001,) * 3)
        kf_obj(pole, GEAR_ON - 1, scale=(0.0001,) * 3)
        kf_obj(pole, GEAR_ON, scale=(sc,) * 3)
    timing.add_event("land", GEAR_ON, dur=10)
    timing.add_event("bindings", GEAR_ON, dur=48)
    PA.idle(1231, 1299, yaw=0.0)
    CA.idle(1231, 1299, yaw=0.0)
    key_pigeon_root_drop(rig_pigeon, GEAR_ON - 1, 0.0)             # the skis appear under the pigeon: lift it onto them
    key_pigeon_root_drop(rig_pigeon, GEAR_ON + 8, -0.0187)
    key_pigeon_root_drop(rig_pigeon, 1299, -0.0187)

    # ------------------------------------------------------------------ the descent
    F_D0, F_T0, F_FORK, F_R, F_END = 1300, 1330, 2350, 3300, 5330
    pts_c = offset_polyline(T0, -0.14) + A[1:] + T1C[1:] + C[1:]
    pts_p = offset_polyline(T0, 0.14) + B[1:] + T1[1:] + D[1:]
    lens = {k: sample_path(v, step=0.05)[1][-1] for k, v in SEG.items()}
    sR = lens['T0'] + lens['A']
    sRp = lens['T0'] + lens['B']
    print("[S05] lengths", {k: round(v, 1) for k, v in lens.items()})
    L_AIR, LIP = 3.8, 7.0
    cap_a = [(F_D0, 0.0), (F_T0, 0.0), (F_FORK, lens['T0']), (F_R, sR)]
    f_lip = F_R + 150
    f_land = f_lip + 84
    cap_a += [(f_lip, sR + LIP), (f_land, sR + LIP + L_AIR), (f_land + 130, sR + lens['T1C']), (F_END, sR + lens['T1C'] + lens['C'])]
    pig_a = [(F_D0, 0.0), (F_T0 + 8, 0.0), (F_FORK, lens['T0']), (F_R - 110, sRp),
             (F_R + 60, sRp + 4.0), (f_lip + 42, sRp + 9.5), (f_land + 180, sRp + lens['T1']), (F_END + 10, sRp + lens['T1'] + lens['D'])]
    s_cap = anchors_fn(cap_a, smooth=24)
    s_pig = anchors_fn(pig_a, smooth=24)
    rp_c = RiderPath(pts_c, F_D0, F_END, s_fn=s_cap)
    rp_p = RiderPath(pts_p, F_D0, F_END + 10, s_fn=s_pig)

    def airs_for(s_fn, segs, base_s):
        out = []
        for nm, sl, hk in KICKERS:
            if nm in segs:
                out.append((nm, _frame_of_s(s_fn, base_s[nm] + sl, F_D0, F_END)))
        return out
    base_c = {'A': lens['T0'], 'T1C': sR, 'C': sR + lens['T1C']}
    base_p = {'B': lens['T0'], 'T1': sRp, 'D': sRp + lens['T1']}
    ac = airs_for(s_cap, ('A', 'T1C', 'C'), base_c)
    ap = airs_for(s_pig, ('B', 'D'), base_p)
    print("[S05] capy kicker frames", ac, "pigeon", ap)
    spec_c = {'A': [(26, 0.12), (30, 0.14)], 'T1C': [(84, 0.50)], 'C': [(32, 0.20)]}
    cap_air = []
    cnt = {}
    for nm, fl in ac:
        k = cnt.get(nm, 0)
        cnt[nm] = k + 1
        spec = spec_c[nm][min(k, len(spec_c[nm]) - 1)]
        d = {'f0': fl, 'f1': fl + spec[0], 'h': spec[1]}
        if nm == 'T1C':
            d['flip'] = 1.0
        elif nm == 'A' and k == 0:
            d['spin'] = 1.0
        elif nm == 'A':
            d['flip'] = 1.0
        elif nm == 'C':
            d['spin'] = 1.0
        cap_air.append(d)
    pig_air = [{'f0': fl, 'f1': fl + 34, 'h': 0.16, 'spin': 1.0 if nm == 'D' else 0.0} for nm, fl in ap]
    poses_c, poses_p = {}, {}
    animate_rider(rig_capy, ground, pts_c, F_D0, F_END, s_fn=s_cap, step=3, carve=0.40, air=cap_air, hide_outside=False,
                  yaw_off=math.pi / 2, poses=poses_c)
    animate_rider(rig_pigeon, ground, pts_p, F_D0, F_END + 10, s_fn=s_pig, step=3, carve=0.40, air=pig_air, hide_outside=False, poses=poses_p)
    # tracks in the snow: two ski lines for the pigeon, one wide board line for the capybara (they appear behind the riders)
    build_trails(col_env, "S05_Trail_Board", poses_c, ground, [(0.0, 0.062)], F_D0, F_END, timing.total())
    build_trails(col_env, "S05_Trail_Skis", poses_p, ground, [(-0.017, 0.014), (0.017, 0.014)], F_D0, F_END + 10, timing.total())
    in_air = lambda f, airs: any(a['f0'] - 2 <= f <= a['f1'] + 2 for a in airs)
    for f in range(F_D0 + 3, F_END + 11, 3):
        sec = f / 24.0
        a_c, a_p = in_air(f, cap_air), in_air(f, pig_air)
        pose_pigeon_ski(rig_pigeon, f, crouch=0.55 if a_p else 0.40 + 0.08 * math.sin(sec * 1.1), lean=0.30 + 0.06 * math.sin(sec * 1.5),
                        push=0.0 if a_p else math.sin(sec * 3.4), spread=0.55 if a_p else 0.18)
        pose_capybara_seated(rig_capy, f, lean=0.14 + 0.05 * math.sin(sec * 1.2), foot_tuck=0.0)
        kf_bone(rig_capy, "arm.L", f, rot=(-1.1 if a_c else -0.5 + 0.2 * math.sin(sec * 2.0), 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-1.1 if a_c else -0.5 - 0.2 * math.sin(sec * 2.0), 0.0, 0.0))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.3 * math.sin(sec * 2.3), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.3 * math.sin(sec * 2.3 + 1), 0.0))
    for f in (F_R - 90, f_lip - 30):
        kf_bone(rig_pigeon, "head", f, rot=(-0.15, 0.0, 0.0))
    kf_bone(rig_pigeon, "head", f_lip + 30, rot=(-0.7, 0.0, 0.0))
    kf_bone(rig_pigeon, "head", f_lip + 62, rot=(0.1, 0.0, 0.0))
    timing.add_event("land", f_land, dur=10)

    pc_end = Vector(poses_c[max(poses_c)][0])
    pp_end = Vector(poses_p[max(poses_p)][0])
    yaw_c = math.atan2(pp_end.x - pc_end.x, -(pp_end.y - pc_end.y))
    yaw_p = math.atan2(pc_end.x - pp_end.x, -(pc_end.y - pp_end.y))
    # ---- ending: joy hops on the gear, gear off, carried to the village (no more endless hopping in place)
    SKI_DROP = -0.0187
    F_J0, F_G, F_Gp, F_PK, F_W0, F_W1 = F_END + 14, F_END + 100, F_END + 132, F_END + 150, F_END + 190, last - 190
    pose_capybara_seated(rig_capy, F_J0, lean=0.0, foot_tuck=0.0)
    for b_ in ("arm.L", "arm.R"):
        kf_bone(rig_capy, b_, F_J0, rot=(0.0, 0.0, 0.0))
    pose_pigeon_ski(rig_pigeon, F_J0, crouch=0.0, lean=0.0, push=0.0, spread=0.1)
    C2 = Actor(rig_capy, "capy", (pc_end.x, pc_end.y), yaw_c, ground)
    P2 = Actor(rig_pigeon, "pigeon", (pp_end.x, pp_end.y), yaw_p, ground)
    C2.idle(F_J0, F_G - 1, yaw=yaw_c, happy_hop=True)
    P2.idle(F_J0, F_Gp - 1, yaw=yaw_p, excited_flap=True)
    for f_, v_ in ((F_J0, SKI_DROP), (F_Gp - 1, SKI_DROP), (F_Gp, 0.0)):         # still on the skis until they come off
        key_pigeon_root_drop(rig_pigeon, f_, v_)
    for b_ in ("arm.L", "arm.R"):
        for f_ in range(F_J0 + 6, F_G - 6, 12):
            kf_bone(rig_capy, b_, f_, rot=(-1.3 if (f_ // 12) % 2 else -0.2, 0.0, 0.0))
    # the gear: hidden on the feet at F_G, lying in front of them, then carried
    gear = [(board, 1.6, F_G), (skis, 1.4, F_Gp)] + [(pl_, pl_.scale[0], F_Gp) for pl_ in poles]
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
    lay_b, carry_b = ((0.0, -0.20, 0.006), (0.0, 0.0, -math.pi / 2)), ((0.12, -0.03, 0.13), (-1.45, 0.0, 0.25))
    lay_s, carry_s = ((0.0, -0.20, 0.004), (0.0, 0.0, 0.0)), ((-0.10, -0.03, 0.14), (-1.40, 0.0, -0.20))
    for o_, lay, carry, fg_ in ((board_f, lay_b, carry_b, F_G), (skis_f, lay_s, carry_s, F_Gp)):
        kf_obj(o_, fg_, loc=lay[0], rot=lay[1])
        kf_obj(o_, F_PK, loc=lay[0], rot=lay[1])
        kf_obj(o_, F_PK + 34, loc=carry[0], rot=carry[1])
    timing.add_event("gear_toss", F_G, dur=36)
    timing.add_event("gear_toss", F_Gp, dur=36)
    # pose reset (standing on the snow) and turning towards the village (-Y)
    C2.idle(F_G, F_PK, yaw=yaw_c)
    P2.idle(F_Gp, F_PK, yaw=yaw_p, head_pitch=0.0)
    for f_ in (F_G, F_PK):
        pose_capybara_seated(rig_capy, f_, lean=0.0, foot_tuck=0.0)
        kf_bone(rig_capy, "arm.L", f_, rot=(0.0, 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f_, rot=(0.0, 0.0, 0.0))
    for f_ in (F_Gp, F_PK):
        pose_pigeon_ski(rig_pigeon, f_, crouch=0.0, lean=0.0, push=0.0, spread=0.05, drop=0.0)
        key_pigeon_root_drop(rig_pigeon, f_, 0.0)
    C2.idle(F_PK + 1, F_W0 - 1, yaw=0.0)
    P2.idle(F_PK + 1, F_W0 - 1, yaw=0.0)
    VILLAGE = (0.0, -144.9)
    C2.walk(F_W0, F_W1, [(VILLAGE[0] - 0.45, VILLAGE[1])], step_frames=2)
    P2.walk(F_W0, F_W1, [(VILLAGE[0] + 0.45, VILLAGE[1])], step_frames=2)
    C2.idle(F_W1 + 1, last, yaw=0.0, head_pitch=-0.25)
    P2.idle(F_W1 + 1, last, yaw=0.0, head_pitch=-0.25)
    timing.add_event("steps", F_W0, dur=F_W1 - F_W0)
    timing.add_event("sled_run", F_D0, dur=2000)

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
    for j in range(12):
        pr = random_person(col_life, f"S05_Crowd{j}", rng, pose="stand", scale=1.0)
        x = gate[0] + rng.uniform(-3.8, 3.8)
        y = gate[1] + rng.uniform(-1.0, 3.5)
        pr["root"].location = (x, y, zat(x, y))
        pr["root"].rotation_euler = (0, 0, rng.uniform(0, 6.28))
    for j in range(16):
        pr = random_person(col_life, f"S05_Plaza{j}", rng, pose="stand", scale=1.0)
        x, y = rng.uniform(-5, 5), rng.uniform(-146.0, -141.0)
        while abs(x) < 1.7 or min(math.hypot(x - q.x, y - q.y) for q in (pc_end, pp_end)) < 1.2:
            x, y = rng.uniform(-5, 5), rng.uniform(-146.0, -141.0)
        pr["root"].location = (x, y, zat(x, y))
        pr["root"].rotation_euler = (0, 0, rng.uniform(0, 6.28))
    for i in range(8):
        b = build_flying_bird(col_life, f"S05_Bird{i}", srgb=(0.25, 0.28, 0.34), scale=2.4)
        fly_bird(b, [(first + 20 * i, (-6.0 + 0.5 * i, -30.0, 27.0)), (2500 + 20 * i, (-2.0, -80.0, 14.0)), (5000 + 20 * i, (1.0, -140.0, 6.0))], flap_hz=5.5 + 0.4 * i)

    # ------------------------------------------------------------------ cameras
    K = dict(pullback=1.0, lens_scale=1.0, ground=ground)

    def cab_pt(f, dx=0.0, dy=0.0, dz=0.14):
        p, yaw, _ = cab_frame(0, f)
        return (p.x + dx, p.y + dy, p.z - CAB_DROP + dz)

    def gz(x, y, dz=0.0):
        return ground.z(x, y, default=0.0) + dz
    add_shot(scene, col_cams, "01_CabinFront", 1, [(1, cab_pt(1, 0.10, 0.62, 0.16)), (160, cab_pt(160, -0.10, 0.58, 0.14)), (300, cab_pt(300, 0.12, 0.60, 0.16))],
             [(1, cab_pt(1, 0.0, -0.07, 0.07)), (160, cab_pt(160, 0.0, -0.07, 0.07)), (300, cab_pt(300, 0.0, -0.07, 0.07))], lens=30, fstop=4, seed=51, name="S05_01_CabinFront", **K)
    add_shot(scene, col_cams, "02_OutsideSide", 301, [(301, cab_pt(301, 1.2, -0.9, 0.35)), (430, cab_pt(430, 1.5, 0.2, 0.3)), (560, cab_pt(560, 1.3, 1.0, 0.45))],
             [(301, cab_pt(301)), (430, cab_pt(430)), (560, cab_pt(560))], lens=40, fstop=6, seed=52, name="S05_02_OutsideSide", **K)
    add_shot(scene, col_cams, "03_Valley", 561, [(561, cab_pt(561, 0.0, 0.10, 0.14)), (700, cab_pt(700, 0.0, 0.12, 0.17)), (780, cab_pt(780, 0.0, 0.10, 0.14))],
             [(561, cab_pt(561, 0.0, -0.6, -0.3)), (700, cab_pt(700, -0.4, -1.0, -0.4)), (780, cab_pt(780, 0.4, -0.8, -0.3))], lens=20, fstop=7, seed=53, name="S05_03_Valley", **K)
    add_shot(scene, col_cams, "04_TowerBelow", 781, [(781, cab_pt(781, 0.8, -2.5, -0.1)), (860, cab_pt(860, 0.8, -1.3, 0.0)), (945, cab_pt(945, 0.9, 0.8, 0.2))],
             [(781, cab_pt(781)), (860, cab_pt(860)), (945, cab_pt(945))], lens=32, fstop=6, seed=54, name="S05_04_TowerBelow", **K)
    tp = lift_cable(1.0)
    add_shot(scene, col_cams, "05_SummitExit", 946, [(946, (tp.x + 1.2, tp.y - 1.4, gz(tp.x + 1.2, tp.y - 1.4, 0.35))), (1050, (tp.x + 0.9, tp.y - 1.6, gz(tp.x + 0.9, tp.y - 1.6, 0.30))), (1120, (tp.x + 0.2, tp.y - 1.8, gz(tp.x + 0.2, tp.y - 1.8, 0.32)))],
             [(946, (tp.x + 0.35, tp.y - 0.58, gz(tp.x, tp.y, 0.10))), (1050, (tp.x + 0.0, tp.y - 0.65, gz(tp.x, tp.y, 0.10))), (1120, (gate[0] + 1.0, gate[1], gz(gate[0], gate[1], 0.1)))],
             lens=32, fstop=5, shake=0.003, seed=55, name="S05_05_SummitExit", **K)
    add_shot(scene, col_cams, "06_Gate", 1121, [(1121, (gate[0] - 0.6, gate[1] + 2.0, gz(gate[0] - 0.6, gate[1] + 2.0, 0.4))), (1220, (gate[0] - 0.2, gate[1] + 1.2, gz(gate[0], gate[1] + 1.2, 0.25))), (1299, (gate[0] + 1.6, gate[1] + 1.0, gz(gate[0], gate[1], 0.2)))],
             [(1121, (gate[0] + 0.5, gate[1], gz(gate[0], gate[1], 0.1))), (1220, (gate[0] + 0.1, gate[1], gz(gate[0], gate[1], 0.1))), (1299, (gate[0], gate[1], gz(gate[0], gate[1], 0.08)))],
             lens=34, fstop=5, shake=0.003, seed=56, name="S05_06_Gate", **K)

    def relp(rp, f, back, side, up):
        p = rp.pos(f)
        d = rp.dir(f)
        q = p - d * back + Vector((d.y, -d.x, 0)) * side
        return (q.x, q.y, ground.z(q.x, q.y, default=0.0) + up)

    def at_r(rp, f, up=0.07):
        p = rp.pos(f)
        return (p.x, p.y, ground.z(p.x, p.y, default=0.0) + up)

    modes = {
        'chase': dict(back=(0.75, 0.85, 0.7), side=(0.2, 0.3, 0.1), up=(0.20, 0.22, 0.18), lens=30),
        'front': dict(back=(-0.9, -0.8, -0.95), side=(0.1, 0.25, 0.0), up=(0.12, 0.14, 0.12), lens=28),
        'side': dict(back=(1.6, 0.0, -1.6), side=(1.5, 1.6, 1.5), up=(0.28, 0.3, 0.28), lens=60),
        'drone': dict(back=(0.4, 0.2, -0.2), side=(0.2, 0.1, 0.2), up=(1.7, 2.0, 1.8), lens=26),
        'low': dict(back=(0.35, 0.4, 0.3), side=(0.35, 0.3, 0.4), up=(0.05, 0.06, 0.05), lens=24),
        'wide': dict(back=(2.5, 2.8, 2.5), side=(1.8, 2.0, 1.6), up=(0.9, 1.0, 0.9), lens=26),
    }
    shot_id = [6]

    def descent_shot(f0, f1, who, mode, seed):
        if f1 - f0 < 8:
            print('[S05] skipped shot', f0, f1)
            return
        rp = rp_c if who == 'c' else rp_p
        m = modes[mode]
        fm = (f0 + f1) // 2
        fr = (f0, fm, f1)
        keys_c = [(f, relp(rp, f, m['back'][i], m['side'][i], m['up'][i])) for i, f in enumerate(fr)]
        keys_t = [(f, at_r(rp, f)) for f in fr]
        shot_id[0] += 1
        add_shot(scene, col_cams, f"{shot_id[0]:02d}_{mode}_{who}", f0, keys_c, keys_t, lens=m['lens'], fstop=6, shake=0.003, seed=seed,
                 name=f"S05_{shot_id[0]:02d}_{mode}_{who}", **K)

    def static_shot(f0, f1, who, ahead, side, up, seed, lens=45):
        rp = rp_c if who == 'c' else rp_p
        fm = (f0 + f1) // 2
        p = rp.pos(fm)
        d = rp.dir(fm)
        q = p + d * ahead + Vector((d.y, -d.x, 0)) * side
        cp = (q.x, q.y, ground.z(q.x, q.y, default=0.0) + up)
        shot_id[0] += 1
        add_shot(scene, col_cams, f"{shot_id[0]:02d}_static_{who}", f0, [(f0, cp), (f1, cp)], [(f, at_r(rp, f)) for f in (f0, fm, f1)],
                 lens=lens, fstop=5, shake=0.001, seed=seed, name=f"S05_{shot_id[0]:02d}_static_{who}", **K)

    descent_shot(1300, 1420, 'c', 'front', 61)
    descent_shot(1421, 1560, 'p', 'chase', 62)
    descent_shot(1561, 1760, 'c', 'side', 63)
    descent_shot(1761, 1920, 'c', 'drone', 64)
    static_shot(1921, 2070, 'c', 3.2, 1.2, 0.25, 65)
    descent_shot(2071, 2210, 'p', 'low', 66)
    descent_shot(2211, 2350, 'c', 'wide', 67)
    descent_shot(2351, 2480, 'c', 'chase', 68)
    descent_shot(2481, 2610, 'p', 'front', 69)
    fa = [fl for nm, fl in ac if nm == 'A']
    f_a1 = fa[0] if fa and 2700 < fa[0] < 3000 else 2760
    descent_shot(2611, 2770, 'c', 'side', 70)
    descent_shot(2771, 2930, 'p', 'chase', 71)
    descent_shot(2931, 3070, 'c', 'side', 72)
    descent_shot(3071, 3200, 'p', 'low', 73)
    descent_shot(3201, 3250, 'p', 'chase', 74)
    add_shot(scene, col_cams, "BigKickerWide", 3251, [(3251, relp(rp_p, 3251, 2.5, 1.6, 0.45)), (f_lip - 5, relp(rp_p, f_lip - 5, 3.0, 2.2, 0.55)), (f_lip + 12, relp(rp_p, f_lip + 12, 2.5, 2.4, 0.45))],
             [(3251, at_r(rp_p, 3251)), (f_lip - 5, at_r(rp_p, f_lip + 40, 0.25)), (f_lip + 12, at_r(rp_p, f_lip + 40, 0.25))], lens=26, fstop=6, shake=0.002, seed=75, name="S05_BigKicker_Wide", **K)
    pstar = rp_p.pos(f_lip + 40)
    dstar = rp_p.dir(f_lip + 40)
    sidev = Vector((dstar.y, -dstar.x, 0))
    cam_bk = pstar + sidev * 1.6
    cam_bk2 = pstar + sidev * 1.5 - dstar * 0.2
    gps = ground.z(pstar.x, pstar.y)
    add_shot(scene, col_cams, "BigKickerSide", f_lip + 13, [(f_lip + 13, (cam_bk.x, cam_bk.y, ground.z(cam_bk.x, cam_bk.y) + 0.12)), (f_land + 30, (cam_bk2.x, cam_bk2.y, ground.z(cam_bk2.x, cam_bk2.y) + 0.14))],
             [(f_lip + 13, (pstar.x, pstar.y, gps + 0.22)), (f_lip + 42, (pstar.x, pstar.y, gps + 0.38)), (f_land + 30, (pstar.x + dstar.x * 2.0, pstar.y + dstar.y * 2.0, gps + 0.1))],
             lens=40, fstop=5, shake=0.001, seed=76, name="S05_BigKicker_Side", **K)
    f2 = f_land + 31
    descent_shot(f2, f2 + 150, 'c', 'front', 77)
    t = f2 + 151
    fC = [fl for nm, fl in ac if nm == 'C'][0]
    fD = [fl for nm, fl in ap if nm == 'D'][0]
    seq = [('p', 'chase', 140), ('c', 'side', 170), ('p', 'drone', 160), ('c', 'low', 140), ('p', 'front', 150)]
    for i, (who, mode, dur) in enumerate(seq):
        if t + dur > fC - 40:
            break
        descent_shot(t, t + dur - 1, who, mode, 80 + i)
        t += dur
    if t < fC - 30:
        descent_shot(t, fC - 31, 'c', 'chase', 86)
    descent_shot(fC - 30, fC + 60, 'c', 'side', 87)
    descent_shot(fC + 61, fD - 25, 'p', 'front', 88)
    descent_shot(fD - 24, fD + 60, 'p', 'side', 89)
    t = fD + 61
    seq2 = [('c', 'drone', 150), ('p', 'low', 140), ('c', 'front', 150), ('p', 'wide', 150)]
    for i, (who, mode, dur) in enumerate(seq2):
        if t + dur > F_END - 100:
            break
        descent_shot(t, t + dur - 1, who, mode, 95 + i)
        t += dur
    print("[S05] descent cameras end at", t)
    pm = (pc_end + pp_end) * 0.5
    add_shot(scene, col_cams, "ArrivalWide", t, [(t, (pm.x, pm.y + 6.0, pm.z + 1.6)), (F_END + 60, (pm.x, pm.y + 3.0, pm.z + 0.7))],
             [(t, (pm.x, pm.y, pm.z + 0.1)), (F_END + 60, (pm.x, pm.y, pm.z + 0.08))], lens=24, fstop=7, shake=0.002, seed=90, name="S05_Arrival", **K)
    # the heroes stop 6.4 BU apart (the two lines end at the two village approaches), so each one gets its own close-up
    # first and the wide shot then follows them as they walk towards each other.  The camera always stays above the snow.
    cz = lambda x, y, up: gz(x, y, up)
    ca = (pc_end.x + 0.9, pc_end.y - 0.7)
    add_shot(scene, col_cams, "ReunionCapy", F_END + 61, [(F_END + 61, (ca[0], ca[1], cz(ca[0], ca[1], 0.20))), (F_Gp - 1, (ca[0] - 0.1, ca[1] + 0.1, cz(ca[0], ca[1], 0.24)))],
             [(F_END + 61, (pc_end.x, pc_end.y, pc_end.z + 0.09)), (F_Gp - 1, (pc_end.x, pc_end.y, pc_end.z + 0.09))], lens=34, fstop=4, shake=0.002, seed=91, name="S05_ReunionCapy", **K)
    cb = (pp_end.x - 0.9, pp_end.y - 0.7)
    add_shot(scene, col_cams, "ReunionPigeon", F_Gp, [(F_Gp, (cb[0], cb[1], cz(cb[0], cb[1], 0.18))), (F_PK + 40, (cb[0] + 0.1, cb[1] + 0.1, cz(cb[0], cb[1], 0.22)))],
             [(F_Gp, (pp_end.x, pp_end.y, pp_end.z + 0.08)), (F_PK + 40, (pp_end.x, pp_end.y, pp_end.z + 0.08))], lens=34, fstop=4, shake=0.002, seed=92, name="S05_ReunionPigeon", **K)
    mid_at = lambda f: (lambda u: (pm.x + (VILLAGE[0] - pm.x) * u, pm.y + (VILLAGE[1] - pm.y) * u))(
        min(1.0, max(0.0, (f - F_W0) / float(F_W1 - F_W0))) ** 2 * (3 - 2 * min(1.0, max(0.0, (f - F_W0) / float(F_W1 - F_W0)))))
    def tgt(f, up=0.12):
        x, y = mid_at(f)
        return (x, y, gz(x, y, up))
    f_w = F_PK + 41
    f_mid = (f_w + F_W1) // 2
    w0, w1, w2 = (0.3, -133.0), (-0.3, -137.4), (-1.0, -141.0)
    add_shot(scene, col_cams, "ToVillage", f_w, [(f_w, (w0[0], w0[1], cz(w0[0], w0[1], 1.5))), (f_mid, (w1[0], w1[1], cz(w1[0], w1[1], 1.0))), (F_W1, (w2[0], w2[1], cz(w2[0], w2[1], 0.55)))],
             [(f_w, tgt(f_w)), (f_mid, tgt(f_mid)), (F_W1, tgt(F_W1))], lens=26, fstop=6, shake=0.002, seed=93, name="S05_ToVillage", **K)
    add_shot(scene, col_cams, "DuskRise", F_W1 + 1, [(F_W1 + 1, (w2[0], w2[1], cz(w2[0], w2[1], 0.55))), (F_W1 + 90, (-0.6, -139.5, cz(-0.6, -139.5, 2.0))), (last, (0.0, -134.0, cz(0.0, -134.0, 7.5)))],
             [(F_W1 + 1, tgt(F_W1)), (F_W1 + 90, (0.0, -150.0, 1.4)), (last, (0.0, -160.0, 3.0))], lens=28, fstop=7, shake=0.002, seed=94, name="S05_DuskRise", **K)
    # no tree or rock may stand on a rider's line (heroes and NPC) or on the camera paths: crown / rock size + a margin
    from core.compat import _fcurves_of
    cam_xy = []
    for co in [o for o in col_cams.objects if o.type == 'CAMERA']:
        fcs = {fc.array_index: fc for fc in _fcurves_of(co) if fc.data_path == "location"}
        if 0 in fcs and 1 in fcs:
            fr0, fr1 = int(fcs[0].keyframe_points[0].co.x), int(fcs[0].keyframe_points[-1].co.x)
            cam_xy += [(fcs[0].evaluate(f_), fcs[1].evaluate(f_)) for f_ in range(fr0, fr1 + 1, 6)]
    props = [o for o in col_env.objects if o.name.startswith(("S5Pine_", "S5Rock_")) and "Master" not in o.name and "TPL" not in o.name]
    gone = clear_props_near(props, ride_xy + cam_xy + [(0.0, -144.9), (-0.45, -144.9), (0.45, -144.9)],
                            lambda o: (0.16 + 0.38 * o.scale[0]) if o.name.startswith("S5Pine_") else (0.20 + 1.05 * o.scale[0]))
    print(f"[S05] trees / rocks cleared off the riders' lines and camera paths: {gone}")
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
    moved, hid = push_props_aside(asc, ride_xy + cam_xy, lambda o: 0.16 + 0.38 * o.scale[0], right_of_camera, ground)
    scene.frame_set(scene.frame_start)
    print(f"[S05] ascent pines moved to the right of the riders' lines: {moved}; hidden: {hid}")
    scene.camera = [o for o in col_cams.objects if o.type == 'CAMERA'][0]
    flush_interp()
    return scene
