"""Scene 3 - the chairlift up a big resort mountain (rebuilt).  100 s, story frame == scene frame.

 1-229    descend out of the clouds (S2's white steam) over the village, base station
 230-345  the heroes walk to the platform and hop on the slowly passing chair
 346-2200 the long ride: towers, skiers / boarders / sledders on the pistes, gingerbread house, cafe, top lodge
 2200-2400 arriving at the top, camera rises into falling snow -> white -> scene 4
The chairs form ONE endless loop (up line facing uphill, bull-wheel arc, down line facing downhill), so
chairs, their lights and riders always move forward and never into the slope (clearance is asserted).
"""
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_bone, kf_constraint, set_key_interp, flush_interp,
)
from core.materials import (
    get_snow_material, get_wood_material, get_matte_material, get_emissive_material,
)
from core.animation import (
    animate_pigeon_idle, animate_capybara_idle, animate_pigeon_walk, animate_capybara_walk,
    pose_pigeon_seated, pose_capybara_seated,
)
from core import animation
from core.camera import add_shot
from core.soften import soften_rig
from core.fx import create_falling_snow_system, create_steam_volume_box
from core.trails import build_snow_track
from core.terrain import GroundSampler, heightfield, fbm
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_chairlift_seat, build_pine_tree, build_garland_string, _box_to_bm
from assets.props_extra import (
    build_flying_bird, fly_bird, animate_sway, add_point_glow, build_trail_flag, story_range, _finish, _sphere,
)
from assets.props_winter import (
    build_gingerbread_house, build_chalet, build_lift_station, build_lift_tower, build_wooden_sled, build_snowmobile,
    build_groomer, build_trail_sign,
)
from assets.people import build_person, random_person, _limb
from core.continuity import SKY_DIR, SKY_LENS
from core.compat import unwrap_yaw
from assets.riders import animate_rider, person_ride_pose

SCENE = "03_CableCar"
DOWN_X = 0.36
R_ARC = DOWN_X / 2.0
Y_BOT, Y_TOP = 0.08, 8.60
H_MTN = 2.4                       # height of the top station above the base
CLR_END, CLR_MID = 0.34, 0.70     # cable height above the snow (at the stations / mid-span)
N_CHAIRS = 20
DECK_TOP = 0.058


# ---------------------------------------------------------------- terrain / cable profile
def base_z(y):
    t = np.clip((np.asarray(y, dtype=float) - 0.5) / 8.5, 0.0, 1.0)
    return H_MTN * t * t * (3 - 2 * t)


PADS = [  # (x, y, rx, ry)   flattened building sites
    (-1.50, 3.30, 0.62, 0.55), (-1.80, -0.55, 0.85, 0.60), (-2.60, 4.20, 0.80, 0.55), (-1.90, 8.55, 0.80, 0.55),
    (1.95, 8.60, 0.75, 0.55), (1.80, 0.70, 0.55, 0.45), (2.30, -0.80, 0.60, 0.50), (-0.20, 8.60, 0.70, 0.60),
    (-3.40, 2.00, 0.55, 0.45), (3.10, 4.80, 0.60, 0.50),
]


FLAT_EXTRA = [(-1.40, 3.25, 1.00, 0.90)]
YARD_KEEP = (-1.22, 3.20, 0.60, 0.60)


def height_fn_factory(nx, ny):
    rn = np.clip(1.0 - np.abs(fbm(nx, ny, seed=11, octaves=5, base=3)), 0, 1)
    rn2 = np.clip(1.0 - np.abs(fbm(nx, ny, seed=29, octaves=5, base=2)), 0, 1)
    bump = fbm(nx, ny, seed=5, octaves=4, base=6)

    def fn(X, Y):
        core = base_z(Y)
        edge = 2.0 + 5.0 * np.clip((1.0 - Y) / 4.0, 0, 1)
        sx = np.clip((np.abs(X) - edge) / 9.0, 0, 1)
        side = 7.5 * sx ** 1.5 * (0.5 + 0.5 * rn)
        sy = np.clip((Y - 10.0) / 7.0, 0, 1)
        back = 8.0 * sy ** 1.4 * (0.5 + 0.5 * rn2)
        sf = np.clip((-Y - 7.0) / 7.0, 0, 1)
        front = 5.0 * sf ** 1.5 * (0.5 + 0.5 * rn2)
        hills = np.maximum(np.maximum(side, back), front)
        Z = core + hills + 0.03 * bump * np.clip((np.abs(X) - 1.8) / 1.0, 0, 1) * (0.3 + hills)
        for (px, py, rx, ry) in PADS + FLAT_EXTRA:
            d = np.sqrt(((X - px) / rx) ** 2 + ((Y - py) / ry) ** 2)
            w = 1.0 - np.clip((d - 1.0) / 0.7, 0, 1)
            w = w * w * (3 - 2 * w)
            Z = Z * (1 - w) + float(base_z(py)) * w
        return Z
    return fn


def cable_z(s):
    y = Y_BOT + s * (Y_TOP - Y_BOT)
    clr = CLR_END + (CLR_MID - CLR_END) * math.sin(math.pi * s) ** 0.8
    return float(base_z(y)) + clr


def cable_pt(s, x=0.0):
    return Vector((x, Y_BOT + s * (Y_TOP - Y_BOT), cable_z(s)))


_ncs = 400
_cum = [0.0]
for _i in range(_ncs):
    _cum.append(_cum[-1] + (cable_pt((_i + 1) / _ncs) - cable_pt(_i / _ncs)).length)
L_UP = _cum[-1]
L_ARC = math.pi * R_ARC
L_TOT = 2 * L_UP + 2 * L_ARC


def _s_of_dist(dd):
    lo, hi = 0, _ncs
    while hi - lo > 1:
        m = (lo + hi) // 2
        if _cum[m] <= dd:
            lo = m
        else:
            hi = m
    seg = _cum[hi] - _cum[lo]
    return (lo + (dd - _cum[lo]) / seg) / _ncs


def loop_pose(d):
    """distance along the endless chair loop -> (position of the cable clamp, yaw of the chair, on_up_line)."""
    d = d % L_TOT
    if d < L_UP:                                          # up line (facing uphill => yaw = pi)
        s = _s_of_dist(d)
        return cable_pt(s, 0.0), math.pi, 'up'
    d -= L_UP
    if d < L_ARC:                                         # top bull-wheel
        th = d / R_ARC
        p = cable_pt(1.0)
        return Vector((R_ARC * (1 - math.cos(th)), p.y + R_ARC * math.sin(th), p.z)), math.pi - th, 'arc'
    d -= L_ARC
    if d < L_UP:                                          # down line
        s = _s_of_dist(L_UP - d)
        return cable_pt(s, DOWN_X), 0.0, 'down'
    d -= L_UP
    th = d / R_ARC                                        # bottom bull-wheel
    p = cable_pt(0.0)
    return Vector((DOWN_X - R_ARC * (1 - math.cos(th)), p.y - R_ARC * math.sin(th), p.z)), -th, 'arc'


def V_chain(f):
    """chain speed (BU / frame)."""
    slow, fast = 0.05 / 24.0, 0.115 / 24.0
    if f < 400:
        return slow
    if f < 700:
        u = (f - 400) / 300.0
        return slow + (fast - slow) * u * u * (3 - 2 * u)
    if f < 2050:
        return fast
    u = min(1.0, (f - 2050) / 350.0)
    return fast + (slow - fast) * u * u * (3 - 2 * u)


_D = [0.0]
for _f in range(1, 2500):
    _D.append(_D[-1] + V_chain(_f))


def D_of(f):
    f = max(0.0, min(2499.0, float(f)))
    i = int(f)
    return _D[i] + (_D[min(i + 1, 2499)] - _D[i]) * (f - i)


F_BOARD = 335
HERO_D0 = 0.14 - D_of(F_BOARD)                     # hero chair is at d = 0.14 (just past the bottom wheel) at F_BOARD
CHAIR_DROP = 0.265


def chair_frame(i, f):
    d0 = HERO_D0 + i * (L_TOT / N_CHAIRS)
    p, yaw, line = loop_pose(d0 + D_of(f))
    return p, yaw, line


def hero_chair_pos(f, dx=0.0, dy=0.0, dz=0.10):
    p, yaw, _ = chair_frame(0, f)
    return (p.x + dx, p.y + dy, p.z - CHAIR_DROP + dz)


def build_terrain(col):
    nx, ny = 190, 200
    fn = height_fn_factory(nx, ny)
    slope = heightfield(col, "Resort_Slope", -14.0, 14.0, -12.0, 15.0, nx, ny, fn, material=get_snow_material())
    return slope


def build_resort(col, hero_lib):
    slope = build_terrain(col)
    # boarding decks (walkable)
    bm = bmesh.new()
    _box_to_bm(bm, (DOWN_X / 2, 0.15, DECK_TOP / 2), (0.78, 0.62, DECK_TOP), 0)
    plat, _ = finalize_mesh(bm, "Resort_Platform_Bottom", "Resort_Platform_Bottom", col, smooth=False)
    bm.free()
    plat.data.materials.append(get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22)))
    ground = GroundSampler([slope, plat])

    # ---- cables (both lines + the wheel arcs) ----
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
                    bm.faces.new([prev[j], prev[jn], r[jn], r[j]]).material_index = 0
            prev = r
    sweep([cable_pt(k / 120.0, 0.0) for k in range(121)])
    sweep([cable_pt(k / 120.0, DOWN_X) for k in range(121)])
    top = cable_pt(1.0)
    sweep([Vector((R_ARC * (1 - math.cos(a)), top.y + R_ARC * math.sin(a), top.z)) for a in np.linspace(0, math.pi, 14)])
    bot = cable_pt(0.0)
    sweep([Vector((DOWN_X - R_ARC * (1 - math.cos(a)), bot.y - R_ARC * math.sin(a), bot.z)) for a in np.linspace(0, math.pi, 14)])
    cab, _ = finalize_mesh(bm, "Resort_Cables", "Resort_Cables", col, smooth=True)
    bm.free()
    cab.data.materials.append(get_matte_material("Mat_Cable", (0.07, 0.07, 0.08), rough=0.4, metallic=0.8))

    # ---- clearance assertion: nothing hanging from the cable may touch the snow ----
    worst = 9.0
    for k in range(0, 241):
        s = k / 240.0
        if 0.04 < s < 0.96:
            for x in (-0.12, 0.0, 0.12, DOWN_X - 0.12, DOWN_X, DOWN_X + 0.12):
                p = cable_pt(s, x)
                g = ground.z(x, p.y, default=0.0)
                worst = min(worst, p.z - CHAIR_DROP - g)
    print(f"[S03] min chair-to-snow clearance = {worst:.3f}")
    assert worst >= 0.07, f"chairs would hit the slope (clearance {worst:.3f})"

    # ---- stations & towers ----
    st_b = build_lift_station(col, "Resort_Station_Bottom", (DOWN_X / 2, 0.20, DECK_TOP), rot_z=0.0, wheel=False)
    st_t = build_lift_station(col, "Resort_Station_Top", (DOWN_X / 2, Y_TOP + 0.12, float(base_z(Y_TOP)) + 0.011), rot_z=0.0, wheel=False)
    top_floor = float(base_z(Y_TOP))
    bm = bmesh.new()
    _box_to_bm(bm, (DOWN_X / 2, Y_TOP + 0.15, top_floor + 0.0055), (0.78, 0.62, 0.011), 0)
    tp, _ = finalize_mesh(bm, "Resort_Platform_Top", "Resort_Platform_Top", col, smooth=False)
    bm.free()
    tp.data.materials.append(get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22)))
    for k in range(1, 9):
        s = k / 9.0
        p = cable_pt(s)
        zg = float(base_z(p.y))
        h = p.z - zg + 0.035
        build_lift_tower(col, f"Resort_Tower_{k}", (0.0, p.y, zg - 0.01), h + 0.01)
    # bull wheels (discs)
    for nm, p, sgn in (("Bot", cable_pt(0.0), -1), ("Top", cable_pt(1.0), 1)):
        bm = bmesh.new()
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28, radius1=R_ARC, radius2=R_ARC, depth=0.02)
        for v in ret["verts"]:
            v.co = Vector((v.co.x + R_ARC, v.co.y + p.y, v.co.z + p.z - 0.012))
            for f in v.link_faces:
                f.material_index = 0
        w, _ = finalize_mesh(bm, f"Resort_Wheel_{nm}", f"Resort_Wheel_{nm}", col, smooth=True)
        bm.free()
        w.data.materials.append(get_matte_material("Mat_Lift_WheelDark", (0.16, 0.17, 0.2), rough=0.4, metallic=0.7))
    return slope, ground


def build_village(col, ground, rng):
    def zat(x, y):
        return ground.z(x, y, default=0.0)

    def place_chalet(name, x, y, rot, **kw):
        return build_chalet(col, name, (x, y, zat(x, y) - 0.003), rot_z=rot, **kw)
    # base village around the boarding area
    place_chalet("Base_Lodge", -1.80, -0.55, math.radians(-70), w=0.95, d=0.60, h=0.30, scale=1.3, sign=["SKI", "RESORT"])
    place_chalet("Base_Rental", 1.80, 0.70, math.radians(75), w=0.60, d=0.40, h=0.22, scale=1.1, sign=["RENTAL"], mat_wall=(0.50, 0.25, 0.12))
    place_chalet("Base_Chalet_B", 2.30, -0.80, math.radians(120), scale=1.2, mat_wall=(0.32, 0.20, 0.16))
    build_gingerbread_house(col, "Resort_Gingerbread", (-1.50, 3.30, zat(-1.50, 3.30) - 0.002), rot_z=math.radians(70), scale=1.5, seed=4)
    # mid-station cafe + top lodge + more
    place_chalet("Mid_Cafe", -2.60, 4.20, math.radians(-80), w=0.85, d=0.55, h=0.28, scale=1.3, sign=["MOUNTAIN", "CAFE"])
    place_chalet("Top_Lodge", -1.90, 8.55, math.radians(-85), w=0.90, d=0.55, h=0.28, scale=1.3, sign=["SUMMIT"], mat_wall=(0.45, 0.28, 0.14))
    place_chalet("Top_Hut", 1.95, 8.60, math.radians(85), scale=1.1, mat_wall=(0.30, 0.18, 0.12))
    place_chalet("Hut_W", -3.40, 2.00, math.radians(-60), scale=1.0, mat_wall=(0.45, 0.22, 0.14))
    place_chalet("Hut_E", 3.10, 4.80, math.radians(110), scale=1.0, mat_wall=(0.35, 0.25, 0.14))
    # village in the valley (y < -2)
    for i in range(14):
        x = -5.5 + 0.9 * i + rng.uniform(-0.2, 0.2)
        for row, yy in enumerate((-2.6, -4.2)):
            if abs(x) < 0.9 and row == 0:
                continue
            y = yy + rng.uniform(-0.2, 0.2)
            place_chalet(f"Village_{i}_{row}", x, y, math.radians(rng.choice((0, 180)) + rng.uniform(-10, 10)),
                         w=rng.uniform(0.5, 0.8), d=rng.uniform(0.4, 0.55), h=rng.uniform(0.2, 0.32),
                         scale=rng.uniform(1.0, 1.5), mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.33, 0.22, 0.16), (0.58, 0.24, 0.16))))
    # valley houses are spread after placement, so the random draws above stay the same and the riders keep their timing
    for i in range(14):
        for row in (0, 1):
            hs = bpy.data.objects.get(f"Village_{i}_{row}")
            if hs is not None:
                hs.location.x = (-6.0 + 1.3 * i) + 0.25 * (hs.location.x - (-5.5 + 0.9 * i))
                hs.scale = tuple(0.85 * c for c in hs.scale)
    # vehicles
    sm1 = build_snowmobile(col, "Snowmobile_A", (1.40, 0.20, zat(1.40, 0.20)), rot_z=math.radians(160), scale=1.5)
    build_snowmobile(col, "Snowmobile_B", (1.55, 0.50, zat(1.55, 0.50)), rot_z=math.radians(200), scale=1.5, srgb=(0.15, 0.4, 0.85))
    build_trail_sign(col, "Sign_Blue", (-0.55, 0.25, zat(-0.55, 0.25)), rot_z=0.3, colour=(0.1, 0.35, 0.9), scale=1.6)
    build_trail_sign(col, "Sign_Red", (0.95, 0.25, zat(0.95, 0.25)), rot_z=-0.3, colour=(0.85, 0.12, 0.1), scale=1.6)
    # garlands over the boarding area & base
    build_garland_string(col, "Base_Garland_1", (-0.15, 0.02, 0.43), (0.51, 0.02, 0.43), sag=0.03, n_bulbs=12)
    build_garland_string(col, "Base_Garland_2", (-1.20, -0.2, 0.30), (-0.15, 0.02, 0.43), sag=0.05, n_bulbs=10)
    bm = bmesh.new()
    for (gx, gy, gtop) in ((-1.20, -0.2, 0.30),):
        gz0 = zat(gx, gy) - 0.01
        _limb(bm, (gx, gy, gz0), (gx, gy, gtop + 0.004), 0.0075, 0.006, 0, segs=8)
        _sphere(bm, (gx, gy, gtop + 0.006), (0.0085, 0.0085, 0.0085), 0, 1)
    poles, _ = finalize_mesh(bm, "Base_Garland_Poles_Mesh", "Base_Garland_Poles", col, smooth=True)
    bm.free()
    poles.data.materials.append(get_wood_material("Mat_Garland_Pole", (0.30, 0.19, 0.11), (0.44, 0.30, 0.18)))


def build_forest(col, ground, rng):
    # a few master trees whose mesh data is shared by all instances
    masters = []
    for i in range(6):
        t = build_pine_tree(col, f"Pine_Master_{i}", (0, 0, -50), height=1.0, snow_covered=True)
        masters.append(t)
    placed = []
    n = 0
    tries = 0
    while n < 420 and tries < 6000:
        tries += 1
        x = rng.uniform(-13, 13)
        y = rng.uniform(-10.5, 14)
        ax = abs(x)
        if ax < 2.35 and y > -0.8 and y < 9.8:
            continue
        if -3.2 < y < -1.8 and ax < 6.5:
            continue
        if ax < 6.5 and -5.0 < y < -1.3 and rng.random() < 0.55:
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < 0.16 for px, py in placed[-60:]):
            continue
        if any(((x - p[0]) / (p[2] + 0.1)) ** 2 + ((y - p[1]) / (p[3] + 0.1)) ** 2 < 1.2 for p in PADS + FLAT_EXTRA):
            continue
        z = ground.z(x, y, default=-9)
        if z < -5 or z > 5.2:
            continue
        placed.append((x, y))
        m = masters[n % len(masters)]
        o = bpy.data.objects.new(f"Pine_{n}", m.data)
        col.objects.link(o)
        h = rng.uniform(0.30, 0.85) * (1.0 + 0.4 * max(0.0, (abs(x) - 4) / 6.0))
        o.scale = (h, h, h)
        o.location = (x, y, z - 0.01)
        o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        n += 1
    for m in masters:
        m.scale = (0.0001,) * 3
    print(f"[S03] trees: {n}")


def build_scene_03(hero_lib):
    animation.set_smooth(True)
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Winter_Sky_Match", horizon_srgb=(0.88, 0.94, 1.0),
                            zenith_srgb=(0.66, 0.82, 1.0), strength=1.3)
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, world=world, fog_density=0.0)
    first, last = story_range()
    rng = random.Random(303)

    col_env = make_collection("01_Environment", scene.collection)
    col_chars = make_collection("02_Heroes", scene.collection)
    col_cams = make_collection("03_Cameras_Lights", scene.collection)
    col_fx = make_collection("04_FX", scene.collection)
    col_life = make_collection("05_Life", scene.collection)

    slope, ground = build_resort(col_env, hero_lib)
    build_village(col_env, ground, rng)
    build_forest(col_env, ground, rng)

    sun_data = bpy.data.lights.new("S03_Alpine_Sun", type='SUN')
    sun_data.energy = 5.2
    sun_data.color = (1.0, 0.95, 0.88)
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("S03_Alpine_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(48.0), math.radians(-22.0), math.radians(38.0))
    col_cams.objects.link(sun_obj)
    create_falling_snow_system(col_fx, "S03_Snow", seed=33, fall_speed=0.18, wind=(0.03, 0.0, 0.0))
    # opening cloud layer (the camera descends out of it - continues S2's white steam)
    try:                                   # horizon haze (thin, grows with distance)
        scene.eevee.volumetric_end = 40.0
        scene.world.node_tree.nodes  # noqa
    except Exception:
        pass
    create_steam_volume_box(col_fx, "S03_Haze_N", (0.0, 22.0, 3.0), (30.0, 22.0, 5.0), density=0.045, rise_speed=0.0)
    create_steam_volume_box(col_fx, "S03_Haze_Low", (0.0, 9.0, 1.2), (14.0, 14.0, 1.8), density=0.03, rise_speed=0.0)
    cz = ground.z(-1.8, -0.55)
    create_steam_volume_box(col_fx, "S03_Lodge_Smoke", (-1.80, -0.55, cz + 0.62), (0.16, 0.16, 0.30), density=2.4, rise_speed=0.05)
    blizzard = create_steam_volume_box(col_fx, "S03_Blizzard", (-0.2, 8.6, 3.6), (9.0, 9.0, 5.0), density=0.0)
    blz_density = next(l.from_node for l in blizzard.data.materials[0].node_tree.links
                       if l.to_node.bl_idname == 'ShaderNodeVolumePrincipled' and l.to_socket.name == 'Density')
    for fr, dens in ((2300, 0.0), (2350, 3.0), (2399, 10.0)):
        blz_density.inputs[1].default_value = dens
        blz_density.inputs[1].keyframe_insert("default_value", frame=fr)

    # ------------------------------------------------------------------ the endless chair loop
    set_key_interp('BEZIER')
    # light bulbs on every chair share one mesh -> they ride with the chair (always forward)
    bm = bmesh.new()
    wire_a, wire_b, wire_c = (-0.078, 0.0535, 0.098), (0.078, 0.0535, 0.098), (0.0, 0.0535, 0.19)
    _limb(bm, wire_a, wire_c, 0.0012, 0.0012, 3, segs=4)
    _limb(bm, wire_b, wire_c, 0.0012, 0.0012, 3, segs=4)
    k = 0
    for t in (0.40, 0.75):
        for wa in (wire_a, wire_b):
            q = Vector(wa).lerp(Vector(wire_c), t) - Vector((0.0, 0.0, 0.0075))
            _sphere(bm, tuple(q), (0.0058, 0.0058, 0.0058), k % 3, 1)
            k += 1
    chair_lights_tpl = _finish(col_env, bm, "ChairLights_TPL", [get_emissive_material("Mat_CL_R", (1.0, 0.25, 0.15), strength=9.0),
                                                              get_emissive_material("Mat_CL_G", (0.3, 0.95, 0.4), strength=9.0),
                                                              get_emissive_material("Mat_CL_Y", (1.0, 0.8, 0.3), strength=9.0),
                                                              get_matte_material("Mat_CL_Wire", (0.04, 0.04, 0.05), rough=0.6)], smooth=True)
    chairs = []
    seat_riders = 0
    for i in range(N_CHAIRS):
        root, bar = build_chairlift_seat(col_life if i else col_chars, f"S03_Chair{i}", location=(0, 0, 0))
        lt = bpy.data.objects.new(f"S03_Chair{i}_Lights", chair_lights_tpl.data)
        col_life.objects.link(lt)
        lt.parent = root
        chairs.append((root, bar))
        prev_yaw = None
        for f in range(first, last + 1, 8):
            p, yaw, line = chair_frame(i, f)
            yaw = unwrap_yaw(prev_yaw, yaw)
            prev_yaw = yaw
            sway = 0.03 * math.sin(f * 0.045 + i * 1.7) * (1.0 if i else min(1.0, max(0.0, (f - 360) / 120.0)))
            kf_obj(root, f, loc=(p.x, p.y, p.z - CHAIR_DROP), rot=(sway, 0.0, yaw))
        if i:
            kf_obj(bar, first, rot=(0.0, 0.0, 0.0))
    chair_lights_tpl.scale = (0.0001,) * 3
    root0, bar0 = chairs[0]
    kf_obj(bar0, first, rot=(-1.30, 0.0, 0.0))
    kf_obj(bar0, 320, rot=(-1.30, 0.0, 0.0))
    kf_obj(bar0, 352, rot=(0.0, 0.0, 0.0))
    timing.add_event("lift_start", 400, dur=700)
    timing.add_event("bar_close", 345)
    # other riders (people + a capybara or two) on ~2/3 of the chairs
    for i in range(1, N_CHAIRS):
        p, yaw, line = chair_frame(i, first)
        if line == 'arc' or rng.random() < 0.30:
            pass
        for k, lx in enumerate((-0.038, 0.038)):
            if rng.random() < 0.55:
                continue
            pr = random_person(col_life, f"S03_Rider{i}_{k}", rng, pose="sit", scale=0.85)
            pr["root"].parent = chairs[i][0]
            pr["root"].location = (lx, 0.012, 0.0125)
            kf_obj(pr["arm_L"], first, rot=(-0.5, 0, 0.1))
            kf_obj(pr["arm_R"], first, rot=(-0.5, 0, -0.1))

    # ------------------------------------------------------------------ heroes
    G = dict(ground=ground)
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S03", location=(0.10, 0.24, 0.01), rot_z=math.pi)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S03", location=(0.20, 0.16, 0.01), rot_z=math.pi)
    rig_hat, _ = hero_lib.spawn_hat(scene, col_chars, "S03")
    rig_poncho, _ = hero_lib.spawn_poncho(scene, col_chars, "S03")
    attach_hat_to_pigeon(rig_hat, rig_pigeon, influence=1.0)
    attach_poncho_to_capybara(rig_poncho, rig_capy, influence=1.0)
    animate_pigeon_idle(rig_pigeon, first, 150, (0.10, 0.24, 0.0), -math.pi, head_pitch=0.10, **G)
    animate_capybara_idle(rig_capy, first, 150, (0.20, 0.16, 0.0), -math.pi, head_pitch=0.10, **G)
    def seat_lz(rig):
        return 0.025 if rig is rig_pigeon else 0.013
    def seat_world(i, f, lx, ly=-0.002, lz=0.013):
        p, yaw, _ = chair_frame(i, f)
        c, s = math.cos(yaw), math.sin(yaw)
        return Vector((p.x + lx * c - ly * s, p.y + lx * s + ly * c, p.z - CHAIR_DROP + lz))

    SEAT_C, SEAT_P = -0.038, 0.038
    YAW_UP = -math.pi
    L_C, L_P, HOP = 296, 330, 20
    LY0 = 0.100
    APEX, UA = 0.061, 0.40

    def _spot(f_hop, lx):
        w = seat_world(0, f_hop, lx, ly=-LY0)
        return (w.x, w.y, 0.0)
    last_p = animate_pigeon_walk(rig_pigeon, 151, 252, [(0.10, 0.24, 0.0), _spot(L_P - HOP, SEAT_P)], start_yaw=YAW_UP, **G)
    last_c = animate_capybara_walk(rig_capy, 151, 252, [(0.20, 0.16, 0.0), _spot(L_C - HOP, SEAT_C)], start_yaw=YAW_UP, **G)
    for rig, lx, f_land, wlast in ((rig_capy, SEAT_C, L_C, last_c), (rig_pigeon, SEAT_P, L_P, last_p)):
        x0, y0, z0, _yaw = wlast
        f_hop = f_land - HOP
        kf_obj(rig, 272, loc=(x0, y0, z0), rot=(0, 0, YAW_UP))      # turned to the chair's direction
        kf_obj(rig, f_hop, loc=(x0, y0, z0), rot=(0, 0, YAW_UP))
        zs = z0 - (chair_frame(0, f_hop)[0].z - CHAIR_DROP)
        for f in range(f_hop + 2, f_land + 1, 2):
            u = (f - f_hop) / float(HOP)
            e = u * u * (3 - 2 * u)
            ly = -LY0 + (LY0 - 0.002) * e
            if u <= UA:
                lz = zs + (APEX - zs) * math.sin(0.5 * math.pi * u / UA)
            else:
                lz = seat_lz(rig) + (APEX - seat_lz(rig)) * math.cos(0.5 * math.pi * (u - UA) / (1.0 - UA))
            kf_obj(rig, f, loc=tuple(seat_world(0, f, lx, ly, lz)), rot=(0, 0, YAW_UP))
        for f in range(f_land + 2, F_BOARD, 4):
            kf_obj(rig, f, loc=tuple(seat_world(0, f, lx, lz=seat_lz(rig))), rot=(0, 0, YAW_UP))
        kf_obj(rig, F_BOARD, loc=tuple(seat_world(0, F_BOARD, lx, lz=seat_lz(rig))), rot=(0, 0, YAW_UP))
    pose_pigeon_seated(rig_pigeon, L_P - HOP, leg_angle=0.0, lean=0.0, wing_spread=0.0)
    pose_capybara_seated(rig_capy, L_C - HOP, lean=0.0, foot_tuck=0.0)
    kf_bone(rig_capy, "arm.L", L_C - HOP, rot=(0.0, 0.0, 0.0))
    kf_bone(rig_capy, "arm.R", L_C - HOP, rot=(0.0, 0.0, 0.0))
    pose_pigeon_seated(rig_pigeon, 332, leg_angle=1.18, lean=0.08)
    pose_capybara_seated(rig_capy, 300, lean=0.04)
    # ride: ChildOf the hero chair from F_BOARD on
    chair_mat = Matrix.Translation(seat_world(0, F_BOARD, 0.0, 0.0, 0.0)) @ Matrix.Rotation(math.pi, 4, 'Z')
    for rig, lx in ((rig_capy, SEAT_C), (rig_pigeon, SEAT_P)):
        con = rig.constraints.new('CHILD_OF')
        con.name = "RideChair"
        con.target = root0
        con.inverse_matrix = chair_mat.inverted()
        kf_constraint(rig, "RideChair", first, 0.0)
        kf_constraint(rig, "RideChair", F_BOARD + 1, 1.0)
        kf_obj(rig, F_BOARD + 1, loc=tuple(seat_world(0, F_BOARD, lx, lz=seat_lz(rig))), rot=(0, 0, YAW_UP))
    for f in range(380, last + 1, 8):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 * math.sin(sec * 1.4), 0.0, 0.24 * math.sin(sec * 0.7)))
        kf_bone(rig_capy, "head", f, rot=(0.06 * math.cos(sec * 1.3), 0.0, -0.20 * math.sin(sec * 0.6)))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.2 * math.sin(sec * 3.0), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.2 * math.sin(sec * 3.0), 0.0))

    # ------------------------------------------------------------------ the pistes: skiers, boarders, sledders
    def run_pts(x0, amp, k, ph, y0=8.35, y1=-0.9, n=24):
        pts = []
        for j in range(n + 1):
            y = y0 + (y1 - y0) * j / n
            x = x0 + amp * math.sin(k * y + ph) * (1.0 if y > 0.2 else 0.5)
            pts.append((x, y))
        pts = _keep_out(pts)
        return pts
    def _push(pts, m):
        out = []
        for (x, y) in pts:
            for (px, py, rx, ry) in PADS + [YARD_KEEP]:
                ex, ey = rx + m, ry + m
                q = ((y - py) / ey) ** 2
                if q < 1.0 and ((x - px) / ex) ** 2 + q < 1.0:
                    w = ex * math.sqrt(1.0 - q)
                    x = px + w if x >= px else px - w
            out.append([x, y])
        return out

    def _keep_out(pts, m=0.30):
        out = _push(pts, m)
        for _ in range(4):
            out = [out[0]] + [[(out[i - 1][0] + 2 * out[i][0] + out[i + 1][0]) / 4.0, out[i][1]] for i in range(1, len(out) - 1)] + [out[-1]]
        out = _push(out, m * 0.9)
        return [(a, b) for a, b in out]
    runs = [(-1.15, 0.30, 1.1, 0.0), (-0.95, 0.28, 1.3, 2.0), (1.30, 0.32, 1.0, 1.0), (1.55, 0.25, 1.4, 3.0), (-1.45, 0.20, 0.9, 4.0)]
    riders = []
    kinds = ['ski', 'ski', 'board', 'sled', 'ski', 'board', 'sled', 'ski', 'board', 'ski', 'sled', 'ski', 'board', 'ski', 'sled', 'ski']
    f_start = -200
    SPAWN_DELAY = {4: 41, 12: -47, 13: 293, 14: 688, 15: 538, 16: 427, 19: 143, 20: 12}   # start point in frame: delay the appearance until it is off-screen
    for j, kind in enumerate(kinds * 2):
        r = runs[j % len(runs)]
        f0 = f_start + j * 78 + rng.randint(0, 30) + SPAWN_DELAY.get(j, 0)
        dur = {'ski': 640, 'board': 700, 'sled': 880}[kind] + rng.randint(-60, 60)
        if f0 + dur < first or f0 > last:
            continue
        pts = run_pts(r[0] + rng.uniform(-0.1, 0.1), r[1], r[2], r[3] + rng.uniform(-0.4, 0.4))
        nm = f"S03_{kind}{j}"
        poses = {}
        if kind == 'sled':
            sled = build_wooden_sled(col_life, nm + "_Sled", scale=1.0, rope=False, push_handle=False)
            pr = random_person(col_life, nm, rng, pose="sit", scale=0.85)
            pr["root"].parent = sled
            pr["root"].location = (0.0, 0.012, 0.042)
            person_ride_pose(pr, max(f0, first), min(f0 + dur, last), 'sled', seed=j)
            animate_rider(sled, ground, pts, f0, f0 + dur, 'lin', lift=0.0, carve=0.30, poses=poses)
        else:
            pr = random_person(col_life, nm, rng, gear=kind, pose="crouch", scale=0.9)
            if kind == 'board':
                pr["root"].rotation_euler = (0, 0, 0)
            person_ride_pose(pr, max(f0, first), min(f0 + dur, last), kind, seed=j)
            animate_rider(pr["root"], ground, pts, f0, f0 + dur, 'lin', lift=0.0, carve=0.45, poses=poses,
                          air=[{'f0': f0 + int(dur * 0.55), 'f1': f0 + int(dur * 0.55) + 14, 'h': 0.03, 'spin': 0.0}] if rng.random() < 0.5 else None)
        build_snow_track(col_fx, nm + "_Track", poses, ground, {'sled': [-0.045, 0.045], 'ski': [-0.035, 0.035], 'board': [0.0]}[kind],
                         max(f0, first), min(f0 + dur, last), timing.total())
    # the groomer climbing a side piste, and snowmobiles on the base road
    g = build_groomer(col_life, "S03_Groomer", scale=1.3)
    gposes = {}
    beacon = add_point_glow(col_life, "S03_Groomer_Beacon", (0, 0, 0), 0.6, (1.0, 0.55, 0.1), 0.01)
    gpts = [(2.35, 0.3), (2.45, 2.5), (2.30, 5.0), (2.45, 8.0)]
    animate_rider(g, ground, gpts, first + 20, last - 20, 'lin', carve=0.1, pitch_gain=0.9, step=6, poses=gposes)
    build_snow_track(col_fx, "S03_Groomer_Track", gposes, ground, [-0.10, 0.10], first + 20, last - 20, timing.total())
    beacon.parent = g
    beacon.location = (0, 0.02 / 1.3, 0.16)
    for o_ in (g, beacon):
        o_.hide_render = False
        o_.keyframe_insert("hide_render", frame=2329)
        o_.hide_render = True
        o_.keyframe_insert("hide_render", frame=2330)
    sm = build_snowmobile(col_life, "S03_Snowmobile_Run", scale=1.5, srgb=(0.9, 0.35, 0.08))
    smposes = {}
    drv = random_person(col_life, "S03_SledDriver", rng, pose="sit", scale=0.85)
    drv["root"].parent = sm
    drv["root"].location = (0.0, 0.045, 0.062)
    animate_rider(sm, ground, [(2.6, -0.6), (3.2, 1.2), (2.9, 3.5), (3.5, 5.5)], 700, 1500, 'inout', carve=0.15, step=6, poses=smposes)
    build_snow_track(col_fx, "S03_Snowmobile_Track", smposes, ground, [-0.06, 0.06], 700, 1500, timing.total())
    for i in range(6):
        b = build_flying_bird(col_life, f"S03_Bird{i}", srgb=(0.25, 0.28, 0.34), scale=2.4)
        fly_bird(b, [(first + 20 * i, (-3.0 + 0.3 * i, -1.0, 2.6 + 0.1 * i)), (800 + 20 * i, (-0.5, 3.0, 3.6 + 0.1 * i)), (1700 + 20 * i, (1.7, 8.0, 5.0))],
                 flap_hz=5.5 + 0.4 * i)
    animate_sway(None, 1) if False else None

    print('[S03] hero chair:', {f: tuple(round(v,2) for v in hero_chair_pos(f)) for f in (335,421,560,700,900,1101,1250,1380,1550,1700,1850,2000,2200,2400)})
    # ------------------------------------------------------------------ cameras
    def hp(f, dx=0.0, dy=0.0, dz=0.10):
        return hero_chair_pos(f, dx, dy, dz)
    C = dict(pullback=1.0, lens_scale=1.0, ground=ground)
    _c0 = (-1.2, -2.6, 1.6)
    _sky = (_c0[0] + SKY_DIR[0] * 3.0, _c0[1] + SKY_DIR[1] * 3.0, _c0[2] + SKY_DIR[2] * 3.0)
    add_shot(scene, col_cams, "01_SkyDown", 1, [(1, _c0), (60, _c0), (230, (-0.9, -1.2, 0.55))],
             [(1, _sky), (50, _sky), (120, (0.2, 1.2, 1.0)), (230, (0.15, 0.0, 0.10))], lens=SKY_LENS, fstop=8, lens_keys=[(1, SKY_LENS), (60, SKY_LENS), (230, 26)],
             seed=31, name="S03_01_SkyDown", **C)
    add_shot(scene, col_cams, "02_Boarding", 231, [(231, (-0.55, -0.38, 0.17)), (330, (-0.50, -0.32, 0.17)), (420, (-0.45, -0.20, 0.19))],
             [(231, (0.17, 0.03, 0.13)), (330, hp(330, 0, 0, 0.10)), (420, hp(420, 0, 0, 0.10))], lens=32, fstop=4, seed=32, name="S03_02_Boarding", **C)
    add_shot(scene, col_cams, "03_Departure", 421, [(421, (-0.62, -0.32, 0.30)), (560, (-0.62, 0.35, 0.34)), (700, (-0.70, 1.20, 0.52))],
             [(421, hp(421)), (560, hp(560)), (700, hp(700))], lens=30, fstop=5, seed=33, name="S03_03_Departure", **C)
    add_shot(scene, col_cams, "04_SideTrack", 701, [(701, (0.55, -0.55, 0.45)), (900, (0.62, -0.35, 0.80)), (1100, (0.60, -0.15, 1.00))],
             [(701, hp(701)), (900, hp(900)), (1100, hp(1100))], lens=34, fstop=5, seed=34, name="S03_04_SideTrack", **C)
    def gz(x, y, dz=0.0):
        return ground.z(x, y, default=0.0) + dz
    add_shot(scene, col_cams, "05_Gingerbread", 1101,
             [(1101, (-0.44, 0.81, gz(-0.42, 2.0, 0.55) - 0.23)), (1250, (-0.46, 1.41, gz(-0.44, 2.6, 0.60) - 0.23)), (1380, (-0.48, 2.11, gz(-0.46, 3.3, 0.75) - 0.23))],
             [(1101, (-1.19, 3.09, gz(-1.5, 3.3, 0.37))), (1250, (-1.19, 3.09, gz(-1.5, 3.3, 0.37))), (1380, hp(1380))], lens=42, fstop=6, seed=35, name="S03_05_Gingerbread", **C)
    add_shot(scene, col_cams, "06_LookBack", 1381, [(1381, hp(1381, 0.0, 0.32, 0.20)), (1550, hp(1550, 0.0, 0.34, 0.24)), (1700, hp(1700, 0.1, 0.30, 0.22))],
             [(1381, (0.0, -3.0, 0.2)), (1550, (0.0, -3.2, 0.1)), (1700, (0.0, -3.0, 0.2))], lens=26, fstop=7, seed=36, name="S03_06_LookBack", **C)
    add_shot(scene, col_cams, "07_Tower", 1701, [(1701, (-0.55, 5.2, 1.9)), (1850, (-0.45, 5.9, 2.0)), (2000, (-0.55, 6.6, 2.1))],
             [(1701, hp(1701)), (1850, hp(1850)), (2000, hp(2000))], lens=36, fstop=6, seed=37, name="S03_07_Tower", **C)
    add_shot(scene, col_cams, "08_TopArrival", 2001, [(2001, (-0.80, 7.0, 3.5)), (2200, (-0.40, 8.6, 3.6)), (2400, (0.1, 9.2, 5.5))],
             [(2001, hp(2001)), (2200, hp(2200)), (2400, (0.2, 8.8, 3.2))], lens=30, fstop=6, seed=38, name="S03_08_TopArrival", **C)
    scene.camera = [o for o in col_cams.objects if o.type == 'CAMERA'][0]
    flush_interp()
    for rig in (rig_pigeon, rig_capy):
        soften_rig(rig, last)
    return scene
