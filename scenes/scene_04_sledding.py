"""Scene 4 - the sled shop and the long sled run (rebuilt).  100 s, story frame == scene frame.

 1-250     out of the clouds (S3 ended in white) onto the summit plateau with the Christmas sled shop
 160-480   the heroes walk to the shop; ONLY THE PIGEON pulls a sled out of the rack and drags it to the start
 480-700   the capybara sits down, the pigeon holds the sled, pushes it, runs after it and hops on (no floating)
 700-2230  the long run: serpentine track, berms, three kickers (hop / spin / big air), forest, village in the valley
 2230-2400 crash into the big snow bank at the bottom -> snow burst -> white -> scene 5
"""
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_bone, kf_constraint, set_key_interp, flush_interp,
)
from core.materials import get_snow_material, get_wood_material, get_matte_material, get_emissive_material
from core.animation import pose_pigeon_seated, pose_capybara_seated, key_pigeon_root_drop
from core.camera import add_shot
from core.choreo import Actor
from core.fx import create_falling_snow_system, create_steam_volume_box, create_sled_spray_plumes
from core.terrain import GroundSampler, heightfield, fbm, snow_drift
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_pine_tree, build_garland_string, _box_to_bm
from assets.props_extra import (
    build_trail_flag, build_snowman, build_flying_bird, fly_bird, add_point_glow, story_range, _finish, clear_props_near,
)
from assets.props_winter import (
    build_chalet, build_wooden_sled, build_xmas_tree, build_light_string, build_tinsel, build_trail_sign,
    build_gondola_cabin, animate_gondola_doors,
)
from assets.people import random_person
from assets.riders import animate_rider, RiderPath, make_speed_fn, sample_path, _at

SCENE = "04_Sledding"
TOP_Z = 6.0

# centre line of the run (x, y), from the launch spot down to the bank in the valley
TRACK = [(0.0, -0.7), (0.0, -3.0), (0.6, -5.5), (2.0, -8.0), (2.8, -10.5), (1.6, -13.0), (-0.6, -15.0), (-2.4, -17.5), (-3.0, -20.5),
         (-2.0, -23.0), (0.0, -25.0), (1.8, -27.5), (2.2, -30.5), (1.0, -33.5), (0.0, -36.5), (0.0, -39.5)]
_PATH, _CUM = sample_path(TRACK, step=0.03)
TRACK_L = _CUM[-1]
KICK_S = (10.5, 21.0, 31.0)               # arc-length of the kicker lips
KICK_H = (0.10, 0.12, 0.17)
PROFILE = [(12.0, TOP_Z), (-1.0, TOP_Z), (-3.5, 5.7), (-8.0, 4.7), (-12.0, 4.0), (-16.0, 3.1), (-21.0, 2.2), (-25.0, 1.5), (-29.0, 0.95),
           (-34.0, 0.35), (-40.0, 0.0), (-60.0, 0.0)]
PADS = [(-2.1, 0.5, 1.1, 0.9), (-1.0, 3.5, 0.6, 0.6), (1.8, 1.8, 0.7, 0.6), (-3.2, -1.2, 0.6, 0.5),
        (2.45, -41.3, 1.45, 1.25), (0.6, -41.9, 0.9, 0.7)]           # flat pads under the gondola deck and the sled rack


def _profile_z(y):
    ys = np.array([p[0] for p in PROFILE][::-1], dtype=float)
    zs = np.array([p[1] for p in PROFILE][::-1], dtype=float)
    yy = np.linspace(-62, 14, 3000)
    zz = np.interp(yy, ys, zs)
    k = 90
    ker = np.ones(k) / k
    zz = np.convolve(np.pad(zz, (k // 2, k // 2), mode='edge'), ker, mode='valid')[:len(yy)]
    return np.interp(y, yy, zz)


def _kicker_y():
    return [float(_at(_PATH, _CUM, s)[0].y) for s in KICK_S]


def terrain_factory(nx, ny):
    pts = np.array([[p.x, p.y] for p in _PATH[::2]])
    rn = np.clip(1.0 - np.abs(fbm(nx, ny, seed=7, octaves=5, base=3)), 0, 1)
    bump = fbm(nx, ny, seed=21, octaves=4, base=7)
    kys = _kicker_y()

    def fn(X, Y):
        shp = X.shape
        P = np.stack([X.ravel(), Y.ravel()], axis=1)
        d = np.empty(len(P))
        for i in range(0, len(P), 4000):
            ch = P[i:i + 4000]
            dd = ((ch[:, None, 0] - pts[None, :, 0]) ** 2 + (ch[:, None, 1] - pts[None, :, 1]) ** 2)
            d[i:i + 4000] = np.sqrt(dd.min(axis=1))
        d = d.reshape(shp)
        # the corridor stays on the plateau: for y > launch the "run" is the whole plateau
        d = np.where(Y > -0.7, np.maximum(0.0, np.abs(X) - 1.0) * 0.0 + d, d)
        Z = _profile_z(Y)
        berm = 0.30 * np.clip((d - 0.75) / 1.0, 0, 1) ** 1.5
        hills = 6.0 * np.clip((d - 2.4) / 7.0, 0, 1) ** 1.4 * (0.5 + 0.5 * rn)
        outer = 9.0 * np.clip((np.abs(X) - 9.0) / 5.0, 0, 1) ** 1.5
        front = 6.0 * np.clip((-Y - 47.0) / 8.0, 0, 1) ** 1.5 * (0.5 + 0.5 * rn)
        Z = Z + berm + hills + outer + front + 0.02 * bump * np.clip((d - 0.8) / 0.8, 0, 1)
        for yk, hk in zip(kys, KICK_H):
            t = Y - yk
            ramp = np.where(t >= 0, np.clip(1 - t / 1.1, 0, 1) ** 1.6, np.clip(1 + t / 0.30, 0, 1) ** 2.0)
            Z = Z + hk * ramp * np.exp(-(d / 0.9) ** 2)
        for (px, py, rx, ry) in PADS:
            dd = np.sqrt(((X - px) / rx) ** 2 + ((Y - py) / ry) ** 2)
            w = 1.0 - np.clip((dd - 1.0) / 0.7, 0, 1)
            w = w * w * (3 - 2 * w)
            Z = Z * (1 - w) + float(_profile_z(py)) * w
        return Z
    return fn


def build_terrain(col):
    nx, ny = 170, 380
    return heightfield(col, "Run_Slope", -13.0, 13.0, -55.0, 12.0, nx, ny, terrain_factory(nx, ny), material=get_snow_material())


def build_shop(col, ground):
    zat = lambda x, y: ground.z(x, y, default=TOP_Z)
    shop = build_chalet(col, "Sled_Shop", (-2.1, 0.5, zat(-2.1, 0.5) - 0.003), rot_z=math.pi / 2, w=1.0, d=0.62, h=0.32, scale=1.5,
                        sign=["SLED", "SHOP"], mat_wall=(0.55, 0.22, 0.14), fdn=0.06)
    # rack with sleds leaning on the wall (index 2 is the hero sled)
    rack = []
    for k in range(6):
        y = 0.0 + k * 0.22 + (0.0 if k < 3 else 0.28)
        s = build_wooden_sled(col, f"Shop_Sled_{k}", scale=1.0, rope=False)
        s.location = (-1.42, y, zat(-1.42, y))
        s.rotation_euler = (-1.30, 0.0, -math.pi / 2)
        rack.append(s)
    for k, c in enumerate(((0.85, 0.12, 0.10), (0.15, 0.45, 0.85), (0.9, 0.7, 0.1))):
        pass
    build_xmas_tree(col, "Shop_Tree", (-1.25, 1.35, zat(-1.25, 1.35)), height=0.62, seed=3)
    build_xmas_tree(col, "Shop_Tree2", (-1.45, -0.45, zat(-1.45, -0.45)), height=0.48, seed=5)
    build_snowman(col, "Shop_Snowman", (-0.55, 1.6, zat(-0.55, 1.6)), rot=0.5, scale=1.6)
    build_trail_sign(col, "Start_Sign", (0.9, -0.6, zat(0.9, -0.6)), rot_z=0.4, colour=(0.85, 0.12, 0.1), scale=1.8)
    z0 = zat(-1.6, 0.5)
    build_light_string(col, "Shop_Lights_1", (-1.50, -0.30, z0 + 0.52), (-1.50, 1.30, z0 + 0.52), sag=0.08, n=26)
    build_light_string(col, "Shop_Lights_2", (-1.50, -0.30, z0 + 0.60), (-1.25, 1.35, z0 + 0.60), sag=0.05, n=14)
    build_tinsel(col, "Shop_Tinsel", (-1.55, -0.2, z0 + 0.47), (-1.55, 1.2, z0 + 0.47), sag=0.06)
    # a few chalets on the plateau
    build_chalet(col, "Plateau_Chalet_A", (1.8, 1.8, zat(1.8, 1.8) - 0.003), rot_z=math.radians(200), scale=1.3, mat_wall=(0.35, 0.22, 0.14))
    build_chalet(col, "Plateau_Chalet_B", (-3.2, -1.2, zat(-3.2, -1.2) - 0.003), rot_z=math.radians(-100), scale=1.2, mat_wall=(0.5, 0.3, 0.15))
    return rack


def build_flags_and_trees(col, ground, rng):
    # trail flags on both sides every ~1.4 BU
    for i, s in enumerate(np.arange(2.0, TRACK_L - 1.0, 1.4)):
        p, d = _at(_PATH, _CUM, float(s))
        rgt = Vector((d.y, -d.x, 0.0))
        for side, srgb in ((-1, (0.9, 0.15, 0.12)), (1, (0.15, 0.3, 0.9))):
            q = p + rgt * 0.95 * side
            build_trail_flag(col, f"Run_Flag_{i}_{'L' if side < 0 else 'R'}", (q.x, q.y, ground.z(q.x, q.y)), srgb=srgb)
    masters = [build_pine_tree(col, f"S4Pine_Master_{i}", (0, 0, -80), height=1.0, snow_covered=True) for i in range(6)]
    pts = [(p.x, p.y) for p in _PATH[::10]]
    placed = []
    n, tries = 0, 0
    while n < 520 and tries < 9000:
        tries += 1
        x = rng.uniform(-12.5, 12.5)
        y = rng.uniform(-52.0, 10.0)
        if min((x - px) ** 2 + (y - py) ** 2 for px, py in pts) < 1.5 ** 2 and y < 0.5:
            continue
        if y > -0.7 and abs(x) < 1.6 and y < 3.0:
            continue
        if any(((x - p[0]) / (p[2] + 0.2)) ** 2 + ((y - p[1]) / (p[3] + 0.2)) ** 2 < 1.2 for p in PADS):
            continue
        if -52 < y < -41 and abs(x) < 6.0 and rng.random() < 0.8:
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < 0.14 for px, py in placed[-70:]):
            continue
        z = ground.z(x, y, default=-9)
        if z < -5 or z > 9.0:
            continue
        placed.append((x, y))
        o = bpy.data.objects.new(f"S4Pine_{n}", masters[n % 6].data)
        col.objects.link(o)
        h = rng.uniform(0.35, 0.95)
        o.scale = (h, h, h)
        o.location = (x, y, z - 0.01)
        o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        n += 1
    for m in masters:
        m.scale = (0.0001,) * 3
    print(f"[S04] trees {n}, track length {TRACK_L:.1f}")


def build_valley_village(col, ground, rng):
    for i in range(16):
        x = -7.0 + 0.9 * i + rng.uniform(-0.2, 0.2)
        for row, yy in enumerate((-44.5, -46.5)):
            y = yy + rng.uniform(-0.3, 0.3)
            if abs(x) < 1.0 and row == 0:
                continue
            build_chalet(col, f"Valley_{i}_{row}", (x, y, ground.z(x, y) - 0.003), rot_z=math.radians(rng.choice((0, 180)) + rng.uniform(-8, 8)),
                         w=rng.uniform(0.5, 0.8), d=rng.uniform(0.4, 0.55), h=rng.uniform(0.2, 0.32), scale=rng.uniform(1.0, 1.5),
                         mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.33, 0.22, 0.16), (0.58, 0.24, 0.16))))


def _frame_of_s(s_fn, s, f_lo, f_hi):
    lo, hi = float(f_lo), float(f_hi)
    for _ in range(40):
        m = (lo + hi) / 2
        if s_fn(m) < s:
            lo = m
        else:
            hi = m
    return int(round((lo + hi) / 2))


def build_scene_04(hero_lib):
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Alpine_Crisp", horizon_srgb=(0.86, 0.93, 1.0), zenith_srgb=(0.66, 0.82, 1.0), strength=1.3)
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, motion_blur=True, world=world, fog_density=0.0)
    first, last = story_range()
    rng = random.Random(404)
    col_env = make_collection("01_Environment", scene.collection)
    col_chars = make_collection("02_Heroes", scene.collection)
    col_cams = make_collection("03_Cameras_Lights", scene.collection)
    col_fx = make_collection("04_FX", scene.collection)
    col_life = make_collection("05_Life", scene.collection)

    slope = build_terrain(col_env)
    ground = GroundSampler([slope])
    zat = lambda x, y: ground.z(x, y, default=0.0)
    rack = build_shop(col_env, ground)
    build_flags_and_trees(col_env, ground, rng)
    build_valley_village(col_env, ground, rng)
    # the bank at the bottom
    end = _PATH[-1]

    sun_data = bpy.data.lights.new("S04_Slope_Sun", type='SUN')
    sun_data.energy = 5.2
    sun_data.color = (1.0, 0.95, 0.88)
    sun_obj = bpy.data.objects.new("S04_Slope_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(46.0), math.radians(-24.0), math.radians(32.0))
    col_cams.objects.link(sun_obj)
    create_falling_snow_system(col_fx, "S04_Snow", seed=44, fall_speed=0.24, wind=(0.0, 0.16, 0.0))
    create_steam_volume_box(col_fx, "S04_Clouds", (0.0, 0.0, TOP_Z + 3.6), (18.0, 18.0, 1.6), density=9.0, rise_speed=0.02)
    create_steam_volume_box(col_fx, "S04_Shop_Smoke", (-2.1, 0.8, zat(-2.1, 0.8) + 0.75), (0.16, 0.16, 0.30), density=2.2, rise_speed=0.05)
    # ------------------------------------------------------------------ the hero sled + its run
    sled = rack[2]
    sled.name = "S04_Hero_Sled"
    for i, r in enumerate(rack):
        if i != 2:
            pass
    F_PUSH0, F_PUSH1, F_RUN_END = 600, 690, 2230
    VP = 0.010                                              # push speed, BU / frame
    drop = lambda sf: TOP_Z - float(_profile_z(float(_at(_PATH, _CUM, sf * TRACK_L)[0].y)))
    v_rel = lambda sf: (0.55 + 1.0 * math.sqrt(max(0.0, drop(sf)) / 6.0)) * (1.0 if sf < 0.90 else 0.06 + 0.94 * ((1.0 - sf) / 0.10) ** 1.2)
    s_fn = make_speed_fn(F_PUSH0, F_RUN_END, TRACK_L, v_rel, push=(F_PUSH1, VP))
    run = RiderPath(TRACK, F_PUSH0, F_RUN_END, s_fn=s_fn)
    airs = []
    for k, (sk, hk) in enumerate(zip(KICK_S, KICK_H)):
        fl = _frame_of_s(s_fn, sk, F_PUSH0, F_RUN_END)
        dur = (22, 30, 40)[k]
        airs.append({'f0': fl, 'f1': fl + dur, 'h': (0.07, 0.10, 0.18)[k], 'spin': (0.0, 1.0, 1.0)[k], 'pitch': (0.0, 0.0, -0.25)[k]})
    print("[S04] kicker frames:", [(a['f0'], a['f1']) for a in airs])
    poses = {}

    # ---- stage A: pull out of the rack, drag to the start (sled keyed by hand) ----
    set_key_interp('BEZIER')
    rack_pos = Vector(sled.location)
    p_stand = Vector((-1.05, 0.55, 0.0))
    # --- heroes ---
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S04", location=(1.0, 2.2, TOP_Z), rot_z=0.0)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S04", location=(1.3, 2.4, TOP_Z), rot_z=0.0)
    rig_hat, _ = hero_lib.spawn_hat(scene, col_chars, "S04")
    rig_poncho, _ = hero_lib.spawn_poncho(scene, col_chars, "S04")
    attach_hat_to_pigeon(rig_hat, rig_pigeon, influence=1.0)
    attach_poncho_to_capybara(rig_poncho, rig_capy, influence=1.0)
    P = Actor(rig_pigeon, "pigeon", (1.0, 2.2), math.pi * 0.8, ground)
    C = Actor(rig_capy, "capy", (1.3, 2.4), math.pi * 0.8, ground)
    P.idle(first, 150)
    C.idle(first, 150)
    P.walk(151, 290, [(-1.0, 0.75)])
    C.walk(171, 300, [(-0.80, 0.30)])
    P.idle(291, 335, yaw=P.face((rack_pos.x, rack_pos.y)))
    C.idle(301, 480, yaw=C.face((rack_pos.x, rack_pos.y)))
    timing.add_event("steps", 151, dur=140)
    # pull the sled out: it tips off the wall and falls flat in front of the pigeon
    f_a, f_b = 336, 400
    kf_obj(sled, first, loc=tuple(rack_pos), rot=(-1.30, 0, -math.pi / 2))
    kf_obj(sled, f_a, loc=tuple(rack_pos), rot=(-1.30, 0, -math.pi / 2))
    mid = Vector((-1.22, rack_pos.y, zat(-1.22, rack_pos.y) + 0.07))
    kf_obj(sled, f_a + 24, loc=tuple(mid), rot=(-0.55, 0, -math.pi / 4))
    flat = Vector((-1.10, 0.62, zat(-1.10, 0.62) + 0.0))
    kf_obj(sled, f_b, loc=tuple(flat), rot=(0.0, 0.0, 0.0))
    timing.add_event("land", f_b, dur=10)
    for f in range(f_a, f_b + 1, 4):                               # pigeon tugs while the sled falls
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.25 * math.sin((f - f_a) * 0.5), 0.0, 0.0))
    # the pigeon takes the rope in its beak and walks the sled to the start, holding it
    pl = [(-1.10, 0.25), (-0.85, -0.45), (-0.30, -0.85), (0.0, -1.15)]
    F0, F1 = 405, 500
    P.idle(f_b + 1, F0 - 1, yaw=0.0)
    last_p = P.walk(F0, F1, pl, step_frames=2)
    ppath, pcum = sample_path([(-1.10, 0.25)] + pl[0:] , step=0.02)
    for f in range(F0, F1 + 1, 3):
        u = (f - F0) / (F1 - F0)
        pp, dd = _at(ppath, pcum, u * pcum[-1])
        # sled trails 0.20 behind the pigeon (nose toward the pigeon)
        back = pp - dd * 0.20
        yaw = math.atan2(dd.x, -dd.y)
        kf_obj(sled, f, loc=(back.x, back.y, zat(back.x, back.y)), rot=(0.0, 0.0, yaw))
    launch = Vector((0.0, -0.7, zat(0.0, -0.7)))
    kf_obj(sled, F1 + 4, loc=tuple(launch), rot=(0.0, 0.0, 0.0))
    kf_obj(sled, F_PUSH0, loc=tuple(launch), rot=(0.0, 0.0, 0.0))
    # pigeon walks round the sled to the back (hands over the rope)
    P.pos = (last_p[0], last_p[1], 0.0)
    P.yaw = last_p[3]
    P.walk(F1 + 6, 560, [(-0.35, -0.75), (-0.30, -0.30), (0.0, -0.20)], step_frames=2)
    P.idle(561, F_PUSH0 - 1, yaw=0.0)
    # capybara walks to the sled and hops on, facing downhill
    C.walk(481, 520, [(-0.22, -0.62)])
    CAPY_L = (0.0, -0.028, 0.0425)
    PIG_L = (0.0, 0.050, 0.0425)
    def pz(f):
        k = min(max(F_PUSH0, int(f)), F_RUN_END)
        k = F_PUSH0 + 3 * int(round((k - F_PUSH0) / 3.0))
        return poses[min(k, max(poses))]

    def sled_world(f, loc):
        pp = pz(f)
        return Matrix.LocRotScale(Vector(pp[0]), Euler(pp[1], 'XYZ'), None) @ Vector(loc)
    # static pose of the sled while parked
    parked_M = Matrix.Translation(launch)
    cap_a = Vector((C.pos[0], C.pos[1], zat(C.pos[0], C.pos[1])))
    cap_b = launch + Vector(CAPY_L)
    for k in range(0, 41, 2):
        u = k / 40.0
        e = u * u * (3 - 2 * u)
        pos = cap_a.lerp(cap_b, e) + Vector((0, 0, math.sin(math.pi * e) * 0.05))
        kf_obj(rig_capy, 522 + k, loc=tuple(pos), rot=(0, 0, 0))
    pose_capybara_seated(rig_capy, 566, lean=0.04)
    # --- ride: the sled follows the path from F_PUSH0 on ---
    animate_rider(sled, ground, TRACK, F_PUSH0, F_RUN_END, s_fn=s_fn, step=3, carve=0.30, air=airs, hide_outside=False, poses=poses)
    create_sled_spray_plumes(col_fx, sled, F_PUSH0 + 60, F_RUN_END)
    timing.add_event("sled_run", F_PUSH0 + 30, dur=1600)
    # capybara rides: ChildOf sled
    for rig, loc_l, f_attach in ((rig_capy, CAPY_L, 604), (rig_pigeon, PIG_L, 716)):
        pass
    # keep capy glued to the (still parked) sled until the push starts, then ChildOf
    con = rig_capy.constraints.new('CHILD_OF')
    con.name = "RideSled"
    con.target = sled
    con.inverse_matrix = Matrix.LocRotScale(Vector(pz(F_PUSH0)[0]), Euler(pz(F_PUSH0)[1], 'XYZ'), None).inverted()
    kf_constraint(rig_capy, "RideSled", first, 0.0)
    kf_constraint(rig_capy, "RideSled", F_PUSH0, 1.0)
    kf_obj(rig_capy, F_PUSH0, loc=tuple(cap_b), rot=(0, 0, 0))
    # the pigeon pushes the sled (walking behind it) and then jumps on
    pushpts = []
    for f in range(F_PUSH0, F_PUSH1 + 1, 6):
        p = run.pos(f)
        pushpts.append((p.x, p.y + 0.24))
    P.pos = (0.0, -0.20, 0.0)
    P.yaw = 0.0
    P.walk(F_PUSH0, F_PUSH1 - 4, pushpts[1:], step_frames=2)
    PIG_JUMP0, PIG_JUMP1 = F_PUSH1 - 2, F_PUSH1 + 24
    pa = Vector((pushpts[-1][0], pushpts[-1][1], zat(pushpts[-1][0], pushpts[-1][1])))
    for k in range(0, PIG_JUMP1 - PIG_JUMP0 + 1, 2):
        f = PIG_JUMP0 + k
        u = k / float(PIG_JUMP1 - PIG_JUMP0)
        e = u * u * (3 - 2 * u)
        f_ = min(f, F_RUN_END)
        tgt = Vector(sled_world(f_, PIG_L))
        pos = pa.lerp(tgt, e) + Vector((0, 0, math.sin(math.pi * e) * 0.09))
        kf_obj(rig_pigeon, f, loc=tuple(pos), rot=(0, 0, 0))
    pose_pigeon_seated(rig_pigeon, PIG_JUMP1, leg_angle=1.18, lean=0.08)
    con = rig_pigeon.constraints.new('CHILD_OF')
    con.name = "RideSled"
    con.target = sled
    con.inverse_matrix = Matrix.LocRotScale(Vector(pz(PIG_JUMP1)[0]), Euler(pz(PIG_JUMP1)[1], 'XYZ'), None).inverted()
    kf_constraint(rig_pigeon, "RideSled", first, 0.0)
    kf_constraint(rig_pigeon, "RideSled", PIG_JUMP1, 1.0)
    kf_obj(rig_pigeon, PIG_JUMP1, loc=tuple(sled_world(PIG_JUMP1, PIG_L)), rot=(0, 0, 0))
    # ride animation: wind in the feathers / ears, leaning and cheering in the air
    for f in range(PIG_JUMP1 + 6, F_RUN_END + 1, 6):
        sec = f / 24.0
        in_air = any(a['f0'] - 2 <= f <= a['f1'] + 4 for a in airs)
        pose_pigeon_seated(rig_pigeon, f, leg_angle=1.18, lean=0.08 + 0.05 * math.sin(sec * 1.3), wing_spread=0.12 + (0.55 if in_air else 0.12 * math.sin(sec * 3.0) ** 2))
        pose_capybara_seated(rig_capy, f, lean=0.04 + 0.05 * math.sin(sec * 0.9), foot_tuck=0.45 + (0.4 if in_air else 0.0))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.35 * math.sin(sec * 9.0), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.35 * math.sin(sec * 9.0 + 1), 0.0))
        kf_bone(rig_capy, "arm.L", f, rot=(-0.8 if in_air else -0.22, 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-0.8 if in_air else -0.22, 0.0, 0.0))

    # ------------------------------------------------------------------ NEW ENDING: park the sled, walk to the gondola, ride up
    E0 = F_RUN_END
    zs = lambda x, y: ground.z(x, y, default=0.0)
    M_end = Matrix.LocRotScale(Vector(pz(E0)[0]), Euler(pz(E0)[1], 'XYZ'), None)
    sled_end = Vector(pz(E0)[0])
    for f in range(E0 + 3, E0 + 100, 6):                           # the sled stays where it stopped (until the pigeon pushes it at E0+100)
        kf_obj(sled, f, loc=tuple(sled_end), rot=tuple(pz(E0)[1]))
    def world_of(f_att, local):
        Ma = Matrix.LocRotScale(Vector(pz(f_att)[0]), Euler(pz(f_att)[1], 'XYZ'), None)
        W = M_end @ Ma.inverted() @ Matrix.Translation(Vector(local))
        return W.to_translation(), W.to_euler('XYZ')
    wc, ec = world_of(F_PUSH0, cap_b)
    wp, ep = world_of(PIG_JUMP1, tuple(sled_world(PIG_JUMP1, PIG_L)))
    STAT = Vector((2.35, -41.3, 0.0))
    STAT.z = zs(STAT.x, STAT.y) + 0.012
    # gondola deck: a solid plank platform sunk into the flat pad; the heroes walk on it (ground sampler includes it)
    bm = bmesh.new()
    _box_to_bm(bm, (0.0, 0.0, -0.010), (1.5, 1.7, 0.036), 0)
    deck = _finish(col_env, bm, "S04_Gondola_Deck", [get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22))],
                   loc=(STAT.x + 0.1, STAT.y, STAT.z - 0.012))
    gz2 = GroundSampler([slope, deck])
    zs = lambda x, y: gz2.z(x, y, default=0.0)
    P.g = C.g = gz2
    # no tree may stand in the corridor of the departing cabin (x = STAT.x, climbing along +Y)
    trees = [o for o in bpy.data.objects if o.name.startswith("S4Pine_") and "Master" not in o.name and o.users_scene and o.users_scene[0] is scene]
    cleared = clear_props_near(trees, [(STAT.x, STAT.y + 0.35 * k) for k in range(0, 40)], 0.85)
    print(f"[S04] trees cleared from the cabin corridor: {cleared}")
    def dismount(rig, f_d, w, e, to, f_land, arc=0.05):
        kf_constraint(rig, "RideSled", f_d - 1, 1.0)
        kf_constraint(rig, "RideSled", f_d, 0.0)
        kf_obj(rig, f_d, loc=tuple(w), rot=(0, 0, e.z))
        for k in range(0, f_land - f_d + 1, 2):
            u = k / float(f_land - f_d)
            ee = u * u * (3 - 2 * u)
            pos = w.lerp(Vector(to), ee) + Vector((0, 0, math.sin(math.pi * ee) * arc))
            kf_obj(rig, f_d + k, loc=tuple(pos), rot=(0, 0, e.z))
    side = Vector((M_end.col[0][0], M_end.col[0][1], 0.0)).normalized()          # the sled's right
    cap_land = sled_end - side * 0.13
    pig_land = sled_end + side * 0.13 + Vector((0, 0.05, 0))
    cap_land.z = zs(cap_land.x, cap_land.y)
    pig_land.z = zs(pig_land.x, pig_land.y)
    dismount(rig_capy, E0 + 20, wc, ec, cap_land, E0 + 50, 0.05)
    dismount(rig_pigeon, E0 + 34, wp, ep, pig_land, E0 + 64, 0.07)
    for f in (E0 + 50, E0 + 56):
        for b in ("foot.L", "foot.R", "arm.L", "arm.R", "body"):
            kf_bone(rig_capy, b, f, rot=(0.0, 0.0, 0.0))
    for f in (E0 + 64, E0 + 70):
        key_pigeon_root_drop(rig_pigeon, f, 0.0)
        for b in ("leg.L", "leg.R", "foot.L", "foot.R", "pelvis", "wing_upper.L", "wing_upper.R", "wing_lower.L", "wing_lower.R"):
            kf_bone(rig_pigeon, b, f, rot=(0.0, 0.0, 0.0))
    yaw_h = math.atan2(0.0, 1.0)
    P.pos = (pig_land.x, pig_land.y, pig_land.z)
    C.pos = (cap_land.x, cap_land.y, cap_land.z)
    P.yaw = ep.z
    C.yaw = ec.z
    P.idle(E0 + 71, E0 + 90, yaw=P.face((sled_end.x, sled_end.y)), head_pitch=0.10)
    C.idle(E0 + 51, E0 + 100, yaw=C.face((sled_end.x, sled_end.y)), head_pitch=0.10)
    # rack next to the gondola station
    RACK = Vector((0.55, -41.9, 0.0))
    RACK.z = zs(RACK.x, RACK.y)
    bmr = bmesh.new()
    for dx in (-0.28, 0.28):
        _box_to_bm(bmr, (dx, 0.0, 0.11), (0.02, 0.02, 0.22), 0)
    _box_to_bm(bmr, (0, 0.0, 0.20), (0.60, 0.02, 0.02), 0)
    _box_to_bm(bmr, (0, 0.0, 0.10), (0.60, 0.02, 0.02), 0)
    rk = _finish(col_env, bmr, "S04_Sled_Rack", [get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22))], loc=tuple(RACK))
    rk.parent = None
    # pigeon pushes the sled (from the back, holding the handle) over to the rack
    dirv = (RACK + Vector((0.0, 0.22, 0.0)) - sled_end)
    dirv.z = 0.0
    L_push = dirv.length
    dirv.normalize()
    yaw_sled = math.atan2(dirv.x, -dirv.y)
    FP0, FP1 = E0 + 100, E0 + 215
    for f in range(FP0, FP1 + 1, 3):
        u = (f - FP0) / float(FP1 - FP0)
        e = u * u * (3 - 2 * u)
        q = sled_end + dirv * (L_push * e)
        kf_obj(sled, f, loc=(q.x, q.y, zs(q.x, q.y)), rot=(0, 0, yaw_sled if u > 0.02 else pz(E0)[1][2]))
    behind = lambda e_: sled_end + dirv * (L_push * e_) - dirv * 0.27
    pp = [behind(k / 6.0) for k in range(0, 7)]
    P.walk(E0 + 91, E0 + 100, [(pp[0].x, pp[0].y)], step_frames=2)
    P.walk(FP0, FP1, [(q.x, q.y) for q in pp[1:]], step_frames=2)
    # lean it against the rack
    qf = sled_end + dirv * L_push
    kf_obj(sled, FP1 + 3, loc=(qf.x, qf.y, zs(qf.x, qf.y)), rot=(0, 0, yaw_sled))
    kf_obj(sled, FP1 + 30, loc=(RACK.x, RACK.y + 0.07, RACK.z + 0.0), rot=(-1.30, 0, math.pi))
    for f in range(FP1 + 36, last + 1, 40):
        kf_obj(sled, f, loc=(RACK.x, RACK.y + 0.07, RACK.z + 0.0), rot=(-1.30, 0, math.pi))
    # the heroes walk over to the lower gondola station
    DOOR_X = STAT.x - 0.17
    C.walk(E0 + 105, E0 + 270, [(1.2, -40.6), (DOOR_X - 0.20, STAT.y - 0.02)], step_frames=2)
    P.walk(FP1 + 3, FP1 + 90, [(1.4, -41.2), (DOOR_X - 0.26, STAT.y + 0.05)], step_frames=2)
    timing.add_event("steps", E0 + 105, dur=170)
    # station + cabin
    build_chalet(col_env, "S04_Gondola_Station", (STAT.x + 1.9, STAT.y, zs(STAT.x + 1.9, STAT.y) - 0.003), rot_z=-math.pi / 2,
                 w=1.1, d=0.7, h=0.36, scale=1.5, sign=["GONDOLA"], mat_wall=(0.30, 0.30, 0.34), fdn=0.1)
    cab = build_gondola_cabin(col_chars, "S04_Cabin", (0.80, 0.10, 0.10))
    cab_t = {}
    V = 0.9 / 24.0
    T_DEP = E0 + 410
    def cab_xyz(f):
        if f <= T_DEP:
            return Vector(STAT)
        u = min(1.0, (f - T_DEP) / 50.0)
        dist = V * (0.5 * 50.0 * (u * u * (3 - 2 * u) if False else u * u)) if f - T_DEP < 50 else V * (25.0 + (f - T_DEP - 50))
        y = STAT.y + dist
        z = max(STAT.z + 0.05 * dist, zs(STAT.x, y) + 0.10)
        return Vector((STAT.x, y, z))
    for f in range(first, last + 1, 6 if True else 1):
        if f > T_DEP - 6 or f in (first,):
            q = cab_xyz(f)
            kf_obj(cab, f, loc=tuple(q), rot=(0.0, 0.0, 0.0))
    kf_obj(cab, first, loc=tuple(STAT), rot=(0.0, 0.0, 0.0))
    kf_obj(cab, T_DEP, loc=tuple(STAT), rot=(0.0, 0.0, 0.0))
    for f in range(T_DEP + 2, last + 1, 2):
        q = cab_xyz(f)
        kf_obj(cab, f, loc=tuple(q), rot=(0.0, 0.0, 0.0))
    D_OPEN0, D_CLOSE0 = E0 + 262, E0 + 372
    animate_gondola_doors(cab, [(first, 0.0), (D_OPEN0, 0.0), (D_OPEN0 + 24, 1.0), (D_CLOSE0, 1.0), (D_CLOSE0 + 28, 0.0), (last, 0.0)])
    timing.add_event("gondola", D_OPEN0, dur=D_CLOSE0 - D_OPEN0 + 200)
    timing.add_event("sled_stop", E0, dur=60)
    timing.add_event("laughter", E0 + 70, dur=40)
    timing.add_event("gondola_open", D_OPEN0, dur=48)
    timing.add_event("gondola_close", D_CLOSE0, dur=48)
    SEAT_P, SEAT_C = (-0.065, -0.070, 0.050), (0.065, -0.070, 0.050)
    FB_C, FB_P = D_OPEN0 + 38, D_OPEN0 + 76
    for rig, sl, fb, Ac, arc in ((rig_capy, SEAT_C, FB_C, C, 0.07), (rig_pigeon, SEAT_P, FB_P, P, 0.09)):
        a = Vector((Ac.pos[0], Ac.pos[1], Ac.pos[2]))
        pass
    # boarding: hop through the open door (the doors are on the side walls, heroes arrive from -X)
    def board(rig, Actor_, sl, f0, f1, arc, kind):
        a = Vector(Actor_.pos)
        a.z = zs(a.x, a.y)
        b = STAT + Vector(sl)
        mid = Vector((STAT.x - 0.17, STAT.y + sl[1] * 0.5, STAT.z + 0.04))
        for k in range(0, f1 - f0 + 1, 2):
            u = k / float(f1 - f0)
            e = u * u * (3 - 2 * u)
            q = a.lerp(mid, min(1.0, e * 2.0)) if e < 0.5 else mid.lerp(b, (e - 0.5) * 2.0)
            q = q + Vector((0, 0, math.sin(math.pi * e) * arc))
            kf_obj(rig, f0 + k, loc=tuple(q), rot=(0, 0, math.pi * (e if e < 1 else 1) * 0.0 + math.pi * (0.0 if u < 0.0 else e)))
    C.idle(E0 + 271, FB_C - 1, yaw=C.face((STAT.x, STAT.y)), head_pitch=0.0)
    board(rig_capy, C, SEAT_C, FB_C, FB_C + 34, 0.07, 'c')
    P.idle(FP1 + 91, FB_P - 1, yaw=P.face((STAT.x, STAT.y)), head_pitch=0.0)
    board(rig_pigeon, P, SEAT_P, FB_P, FB_P + 34, 0.09, 'p')
    pose_capybara_seated(rig_capy, FB_C + 30, lean=0.03)
    pose_pigeon_seated(rig_pigeon, FB_P + 30, leg_angle=1.18, lean=0.06)
    cab_mat = Matrix.Translation(STAT)
    for rig, sl, fb in ((rig_capy, SEAT_C, FB_C), (rig_pigeon, SEAT_P, FB_P)):
        con = rig.constraints.new('CHILD_OF')
        con.name = "RideCab"
        con.target = cab
        con.inverse_matrix = cab_mat.inverted()
        kf_constraint(rig, "RideCab", first, 0.0)
        kf_constraint(rig, "RideCab", fb + 34, 0.0)
        kf_constraint(rig, "RideCab", fb + 35, 1.0)
        kf_obj(rig, fb + 35, loc=tuple(STAT + Vector(sl)), rot=(0, 0, math.pi))
    for f in range(FB_P + 40, last + 1, 10):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 * math.sin(sec * 1.4), 0.0, 0.30 * math.sin(sec * 0.6)))
        kf_bone(rig_capy, "head", f, rot=(0.05 * math.cos(sec * 1.3), 0.0, -0.25 * math.sin(sec * 0.5)))
    # ------------------------------------------------------------------ life: skiers / sledders on side lines, birds
    for j in range(5):
        pr = random_person(col_life, f"S04_Walker{j}", rng, pose="stand", scale=1.0)
        x, y = rng.uniform(-3.0, 3.0), rng.uniform(0.5, 3.0)
        if abs(x) < 0.9:
            x += 1.8
        pr["root"].location = (x, y, zat(x, y))
        pr["root"].rotation_euler = (0, 0, rng.uniform(0, 6.28))
    for j in range(8):
        kind = ('ski', 'board', 'sled', 'ski')[j % 4]
        f0 = 120 + j * 230
        dur = 900
        pts = [(p.x + 1.7 * (1 if j % 2 else -1), p.y) for p in _PATH[::60]]
        if kind == 'sled':
            sl = build_wooden_sled(col_life, f"S04_NPCSled{j}", rope=False)
            pr = random_person(col_life, f"S04_NPCRider{j}", rng, pose="sit", scale=0.85)
            pr["root"].parent = sl
            pr["root"].location = (0.0, 0.012, 0.042)
            animate_rider(sl, ground, pts[:14], f0, f0 + dur, 'lin', carve=0.3)
        else:
            pr = random_person(col_life, f"S04_NPC{kind}{j}", rng, gear=kind, pose="crouch", scale=0.9)
            animate_rider(pr["root"], ground, pts[:14], f0, f0 + dur, 'lin', carve=0.45)
    for i in range(6):
        b = build_flying_bird(col_life, f"S04_Bird{i}", srgb=(0.25, 0.28, 0.34), scale=2.4)
        fly_bird(b, [(first + 20 * i, (-3.0 + 0.4 * i, 3.0, TOP_Z + 1.4)), (900 + 20 * i, (-1.0, -14.0, 4.0)), (1900 + 20 * i, (1.0, -36.0, 1.8))], flap_hz=5.5 + 0.4 * i)

    # ------------------------------------------------------------------ cameras
    def rel(f, back=0.0, side=0.0, up=0.10, lift=None):
        p = run.pos(max(f, F_PUSH0))
        d = run.dir(max(f, F_PUSH0))
        q = p - d * back + Vector((d.y, -d.x, 0)) * side
        z = ground.z(q.x, q.y, default=0.0) + up
        return (q.x, q.y, z)

    def at_sled(f, up=0.06):
        p = run.pos(max(f, F_PUSH0))
        return (p.x, p.y, ground.z(p.x, p.y) + up)

    def gz(x, y, dz=0.0):
        return ground.z(x, y, default=0.0) + dz
    K = dict(pullback=1.0, lens_scale=1.0, ground=ground)
    add_shot(scene, col_cams, "01_Clouds", 1, [(1, (1.2, 3.8, TOP_Z + 3.7)), (120, (0.2, 3.0, TOP_Z + 1.3)), (250, (-0.2, 1.9, TOP_Z + 0.65))],
             [(1, (-1.0, 0.3, TOP_Z + 0.6)), (120, (-1.6, 0.4, TOP_Z + 0.4)), (250, (-1.7, 0.5, TOP_Z + 0.3))], lens=22, fstop=6, seed=41, name="S04_01_Clouds", **K)
    add_shot(scene, col_cams, "02_PullOut", 251, [(251, (-0.45, 1.65, gz(-0.45, 1.65, 0.45))), (360, (-0.35, 1.30, gz(-0.35, 1.30, 0.38))), (440, (-0.50, 0.05, gz(-0.5, 0.05, 0.30)))],
             [(251, (-1.2, 0.60, TOP_Z + 0.15)), (360, (-1.15, 0.50, TOP_Z + 0.12)), (440, (-0.85, 0.2, TOP_Z + 0.07))], lens=34, fstop=4, seed=42, name="S04_02_PullOut", **K)
    add_shot(scene, col_cams, "03_Start", 441, [(441, (0.85, -0.10, gz(0.85, -0.10, 0.24))), (540, (0.62, -0.55, gz(0.62, -0.55, 0.20))), (600, (0.55, -0.35, gz(0.55, -0.35, 0.18)))],
             [(441, (-0.4, -0.55, TOP_Z + 0.08)), (540, (0.0, -0.70, TOP_Z + 0.06)), (600, (0.0, -0.60, TOP_Z + 0.07))], lens=34, fstop=4, seed=43, name="S04_03_Start", **K)
    add_shot(scene, col_cams, "04_Push", 601, [(601, rel(601, -0.65, 0.40, 0.14)), (690, rel(690, -0.55, 0.45, 0.12)), (760, rel(760, 0.5, 0.40, 0.14))],
             [(601, at_sled(601, 0.08)), (690, at_sled(690, 0.08)), (760, at_sled(760, 0.08))], lens=32, fstop=4, seed=44, name="S04_04_Push", **K)
    add_shot(scene, col_cams, "05_ChaseFront", 761, [(761, rel(761, -0.55, 0.0, 0.14)), (900, rel(900, -0.60, 0.10, 0.16)), (1000, rel(1000, -0.55, -0.12, 0.13))],
             [(761, at_sled(761, 0.07)), (900, at_sled(900, 0.07)), (1000, at_sled(1000, 0.07))], lens=30, fstop=5, seed=45, name="S04_05_ChaseFront", **K)
    add_shot(scene, col_cams, "06_SideTele", 1001, [(1001, rel(1001, 1.8, 1.8, 0.4)), (1100, rel(1100, 0.0, 2.0, 0.35)), (1250, rel(1250, -1.6, 1.8, 0.4))],
             [(1001, at_sled(1001)), (1100, at_sled(1100)), (1250, at_sled(1250))], lens=70, fstop=6, seed=46, name="S04_06_SideTele", **K)
    add_shot(scene, col_cams, "07_Drone", 1251, [(1251, rel(1251, 0.6, 0.4, 2.2)), (1350, rel(1350, 0.4, 0.2, 2.6)), (1450, rel(1450, -0.4, 0.2, 2.4))],
             [(1251, at_sled(1251)), (1350, at_sled(1350)), (1450, at_sled(1450))], lens=30, fstop=7, seed=47, name="S04_07_Drone", **K)
    a2, a3 = airs[1], airs[2]
    add_shot(scene, col_cams, "08_SpinJump", 1451, [(1451, rel(1451, -0.9, 0.9, 0.18)), (a2['f0'] - 5, rel(a2['f0'] - 5, -0.8, 1.0, 0.22)), (1560, rel(1560, -0.6, 1.0, 0.28))],
             [(1451, at_sled(1451)), (a2['f0'] - 5, at_sled(a2['f0'] - 5)), (1560, at_sled(1560))], lens=36, fstop=5, seed=48, name="S04_08_SpinJump", **K)
    add_shot(scene, col_cams, "09_OverShoulder", 1561, [(1561, rel(1561, 0.26, 0.0, 0.16)), (1660, rel(1660, 0.30, 0.08, 0.18)), (1760, rel(1760, 0.26, -0.06, 0.16))],
             [(1561, rel(1561, -1.0, 0.0, 0.05)), (1660, rel(1660, -1.0, 0.0, 0.05)), (1760, rel(1760, -1.0, 0.0, 0.05))], lens=22, fstop=8, seed=49, name="S04_09_OverShoulder", **K)
    add_shot(scene, col_cams, "10_BigAir", 1761, [(1761, rel(1761, -1.6, 1.4, 0.22)), (a3['f0'], rel(a3['f0'] + 8, -1.4, 1.3, 0.12)), (1900, rel(1900, -1.2, 1.6, 0.3))],
             [(1761, at_sled(1761)), (a3['f0'], at_sled(a3['f0'] + 10, 0.12)), (1900, at_sled(1900))], lens=45, fstop=5, seed=50, name="S04_10_BigAir", **K)
    add_shot(scene, col_cams, "11_Bank", 1901, [(1901, rel(1901, 1.2, 1.0, 0.25)), (F_RUN_END, rel(F_RUN_END, -0.8, 1.2, 0.30)), (E0 + 60, (sled_end.x - 0.9, sled_end.y + 0.6, gz(sled_end.x - 0.9, sled_end.y + 0.6, 0.25)))],
             [(1901, at_sled(1901)), (F_RUN_END, at_sled(F_RUN_END)), (E0 + 60, (sled_end.x, sled_end.y, gz(sled_end.x, sled_end.y, 0.06)))], lens=30, fstop=6, seed=51, name="S04_11_Bank", **K)
    add_shot(scene, col_cams, "12_Unload", E0 + 61, [(E0 + 61, (sled_end.x - 0.9, sled_end.y + 0.6, gz(sled_end.x - 0.9, sled_end.y + 0.6, 0.25))), (E0 + 200, (sled_end.x + 0.5, sled_end.y + 1.1, gz(sled_end.x + 0.5, sled_end.y + 1.1, 0.24)))],
             [(E0 + 61, (sled_end.x, sled_end.y, gz(sled_end.x, sled_end.y, 0.06))), (E0 + 200, (RACK.x - 0.1, RACK.y + 0.2, gz(RACK.x, RACK.y, 0.08)))], lens=32, fstop=5, seed=52, name="S04_12_Unload", **K)
    add_shot(scene, col_cams, "13_ToStation", E0 + 201, [(E0 + 201, (0.6, -39.0, gz(0.6, -39.0, 0.35))), (E0 + 330, (1.0, -39.6, gz(1.0, -39.6, 0.30)))],
             [(E0 + 201, (1.0, -41.0, gz(1.0, -41.0, 0.06))), (E0 + 330, (STAT.x - 0.5, STAT.y, gz(STAT.x - 0.5, STAT.y, 0.08)))], lens=28, fstop=6, seed=53, name="S04_13_ToStation", **K)
    add_shot(scene, col_cams, "14_Doors", E0 + 331, [(E0 + 331, (STAT.x - 1.1, STAT.y - 0.55, gz(STAT.x - 1.1, STAT.y - 0.55, 0.20))), (T_DEP - 10, (STAT.x - 0.95, STAT.y - 0.35, gz(STAT.x - 0.95, STAT.y - 0.35, 0.18)))],
             [(E0 + 331, (STAT.x - 0.15, STAT.y, STAT.z + 0.10)), (T_DEP - 10, (STAT.x - 0.1, STAT.y, STAT.z + 0.10))], lens=30, fstop=5, seed=54, name="S04_14_Doors", **K)
    def cab_pt(f, dx=0.0, dy=0.0, dz=0.14):
        q = cab_xyz(f)
        return (q.x + dx, q.y + dy, q.z + dz)
    add_shot(scene, col_cams, "15_Depart", T_DEP - 9, [(T_DEP - 9, cab_pt(T_DEP - 9, 1.0, -0.8, 0.30)), (T_DEP + 60, cab_pt(T_DEP + 60, 0.10, 0.62, 0.16)), (last, cab_pt(last, 0.10, 0.62, 0.16))],
             [(T_DEP - 9, cab_pt(T_DEP - 9, 0.0, 0.0, 0.10)), (T_DEP + 60, cab_pt(T_DEP + 60, 0.0, -0.07, 0.07)), (last, cab_pt(last, 0.0, -0.07, 0.07))], lens=30, fstop=4, seed=55, name="S04_15_Depart", **K)
    scene.camera = [o for o in col_cams.objects if o.type == 'CAMERA'][0]
    flush_interp()
    return scene
