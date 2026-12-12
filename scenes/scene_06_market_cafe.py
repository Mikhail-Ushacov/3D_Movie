"""Scene 6 - Christmas market, the roofed cafe veranda above the little town, fireworks, the final greeting.  1990 frames.

 1-60      from the dusk village (S5 ends there) up to the market street
 60-540    the heroes stroll along the decorated market (stalls with sweets, lanterns, tinsel, lights)
 540-700   up the steps onto the veranda, they sit down at the table
 700-1000  close-ups: two cocoa mugs with dense steam, marshmallows, ornaments (nobody drinks)
 1000-1800 long fireworks above the decorated town, camera drifts round the veranda
 1830-1990 the greeting "Merry Christmas and Happy New Year!" in gold; the film ends on frame 1990 (no fly-away)
"""
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_bone, set_key_interp, flush_interp, _fcurves_of,
)
from core.materials import get_snow_material, get_wood_material, get_matte_material, get_emissive_material
from core.animation import pose_pigeon_seated, pose_capybara_seated, key_pigeon_root_drop
from core.camera import add_shot
from core.choreo import Actor
from core.fx import create_falling_snow_system, create_steam_volume_box, create_firework_burst
from core.terrain import GroundSampler, heightfield, fbm, mountain_range
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_pine_tree, build_garland_string, _box_to_bm
from assets.props_extra import build_snowman, build_cat, build_fire_bowl, build_flying_bird, fly_bird, add_point_glow, story_range, _finish, _sphere
from assets.props_shared import build_street_lamp
from assets.props_winter import (
    build_chalet, build_market_stall, build_light_string, build_tinsel, build_xmas_tree, build_cocoa_cup, build_gingerbread_house, _prism_roof, _gumdrop, _candy_cane,
    hang_lantern, point_on_string,
)
from assets.people import random_person, animate_person_walk
from assets.props_extra import animate_flicker

SCENE = "06_Market_Cafe"
DZ = 0.10                           # veranda deck height above the plaza
TABLE = (1.50, -0.20)
STREET_Y = -0.10
STALLS_N = [-5.6, -4.5, -3.4, -2.3, -1.2]
KINDS = ["sweets", "toys", "wine", "sweets", "toys", "wine"]


def terrain_fn(X, Y):
    plaza = 0.0
    slope = -2.2 * np.clip((-2.6 - Y) / 2.2, 0, 1) ** 1.2 * 1.0
    n = fbm(X.shape[1], X.shape[0], seed=8, octaves=4, base=4)
    far = 9.0 * np.clip((-Y - 20.0) / 14.0, 0, 1) ** 1.4 * (0.6 + 0.5 * n)
    sides = 6.0 * np.clip((np.abs(X) - 13.0) / 9.0, 0, 1) ** 1.4
    back = 4.0 * np.clip((Y - 9.0) / 8.0, 0, 1) ** 1.3
    return plaza + slope + far + sides + back + 0.01 * n


def _rig_loc_at(rig, f):
    vals = [0.0, 0.0, 0.0]
    for fc in _fcurves_of(rig):
        if fc.data_path == "location":
            vals[fc.array_index] = fc.evaluate(f)
    return Vector(vals)


def build_veranda(col, ground):
    bm = bmesh.new()
    # deck + steps
    _box_to_bm(bm, (1.40, -0.10, DZ / 2), (2.40, 1.80, DZ), 1)
    for k in range(3):                    # 3 low treads, each flush against the next one and the deck edge (x = 0.20)
        hk = DZ * (3 - k) / 4.0
        _box_to_bm(bm, (0.20 - 0.12 * k - 0.06 + 0.005, -0.10, hk / 2), (0.13, 1.00, hk), 1)
    # posts + roof
    for px in (0.25, 2.55):
        for py in (-0.90, 0.60):
            _box_to_bm(bm, (px, py, DZ + 0.28), (0.035, 0.035, 0.56), 1)
            _box_to_bm(bm, (px, py, DZ + 0.01), (0.07, 0.07, 0.02), 2)
    z_r = _prism_roof(bm, 1.40, -0.15, DZ + 0.56, 1.45, 1.05, 0.22, 0.04, 3, 1)
    _prism_roof(bm, 1.40, -0.15, DZ + 0.575, 1.42, 1.03, 0.22, 0.03, 4, 4)
    # railing (open at the west steps and a gap on the north side for the cafe door)
    for px in np.linspace(0.40, 2.60, 12):
        _box_to_bm(bm, (px, -0.92, DZ + 0.06), (0.012, 0.012, 0.12), 1)
    _box_to_bm(bm, (1.50, -0.92, DZ + 0.12), (2.30, 0.018, 0.016), 1)
    for py in np.linspace(-0.85, 0.5, 7):
        _box_to_bm(bm, (2.58, py, DZ + 0.06), (0.012, 0.012, 0.12), 1)
    _box_to_bm(bm, (2.58, -0.2, DZ + 0.12), (0.018, 1.45, 0.016), 1)
    # back wall of the cafe (windows glow)
    _box_to_bm(bm, (1.40, 0.95, DZ + 0.30), (2.60, 0.08, 0.60), 1)
    for wx in (0.7, 1.4, 2.1):
        _box_to_bm(bm, (wx, 0.90, DZ + 0.32), (0.40, 0.012, 0.32), 5)
        _box_to_bm(bm, (wx, 0.895, DZ + 0.32), (0.44, 0.008, 0.36), 2)
    mats = [get_snow_material(),
            get_wood_material("Mat_Verandah_Wood", (0.36, 0.22, 0.12), (0.54, 0.35, 0.20)),
            get_matte_material("Mat_Verandah_Trim", (0.95, 0.92, 0.85), rough=0.5),
            get_matte_material("Mat_Verandah_Roof", (0.20, 0.12, 0.09), rough=0.7),
            get_snow_material(),
            get_emissive_material("Mat_Cafe_Window", (1.0, 0.76, 0.40), strength=4.5)]
    v = _finish(col, bm, "Cafe_Veranda", mats)
    # garlands + wreaths + lanterns
    build_light_string(col, "Ver_Lights_Front", (0.25, -0.90, DZ + 0.54), (2.55, -0.90, DZ + 0.54), sag=0.07, n=36, strength=10.0)
    build_light_string(col, "Ver_Lights_Back", (0.25, 0.60, DZ + 0.54), (2.55, 0.60, DZ + 0.54), sag=0.07, n=36, strength=10.0)
    roof_under = lambda x: DZ + 0.52 + 0.206 * max(0.0, 1.0 - abs(x - 1.40) / 1.45)       # underside of the veranda roof (see _prism_roof)
    build_light_string(col, "Ver_Lights_Mid", (0.25, -0.15, roof_under(0.25) - 0.002), (2.55, -0.15, roof_under(2.55) - 0.002), sag=0.09, n=36, strength=10.0)
    build_light_string(col, "Ver_Lights_Side", (2.55, -0.90, DZ + 0.52), (2.55, 0.60, DZ + 0.52), sag=0.05, n=18, strength=10.0)
    build_tinsel(col, "Ver_Tinsel_F", (0.25, -0.91, DZ + 0.50), (2.55, -0.91, DZ + 0.50), sag=0.05, colour=(0.9, 0.2, 0.2))
    build_tinsel(col, "Ver_Tinsel_G", (0.25, -0.91, DZ + 0.46), (2.55, -0.91, DZ + 0.46), sag=0.03, colour=(0.2, 0.7, 0.3))
    from assets.props_shared import build_chinese_lantern
    for i, x in enumerate((0.55, 1.1, 1.7, 2.3)):
        hang_lantern(col, f"Ver_Lantern_{i}", (x, -0.45, roof_under(x) - 0.002), roof_under(x) - 0.002 - (DZ + 0.46),
                     color_srgb=((0.9, 0.12, 0.08), (0.95, 0.7, 0.12))[i % 2], scale=0.5)
    # wreaths on the window frames
    bm = bmesh.new()
    for wx in (0.7, 1.4, 2.1):
        for k in range(18):
            a = 2 * math.pi * k / 18
            _sphere(bm, (wx + 0.075 * math.cos(a), 0.88, DZ + 0.40 + 0.075 * math.sin(a)), (0.016,) * 3, 0, 1)
        for k in range(4):
            a = 2 * math.pi * k / 4 + 0.4
            _sphere(bm, (wx + 0.075 * math.cos(a), 0.865, DZ + 0.40 + 0.075 * math.sin(a)), (0.011,) * 3, 1, 1)
    _finish(col, bm, "Ver_Wreaths", [get_matte_material("Mat_Wreath", (0.07, 0.30, 0.14), rough=0.85, bump_str=0.4),
                                    get_matte_material("Mat_Wreath_Bow", (0.85, 0.08, 0.08), rough=0.4)], smooth=True)
    for i, x in enumerate((0.7, 1.4, 2.1)):
        add_point_glow(col, f"Ver_WinGlow_{i}", (x, 0.55, DZ + 0.35), 1.8, (1.0, 0.72, 0.38), 0.05)
    return v


def build_table_setting(col, props_col):
    tx, ty = TABLE
    tz = DZ + 0.056                 # table-top height (top surface)
    bm = bmesh.new()
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=26, radius1=0.085, radius2=0.085, depth=0.009)
    for v in ret["verts"]:
        v.co += Vector((tx, ty, tz - 0.0045))
        for f in v.link_faces:
            f.material_index = 0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=26, radius1=0.087, radius2=0.087, depth=0.003)    # white cloth
    for v in ret["verts"]:
        v.co += Vector((tx, ty, tz + 0.0015))
        for f in v.link_faces:
            f.material_index = 1
    for dz in (0.028,):
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.011, radius2=0.011, depth=0.052)
        for v in ret["verts"]:
            v.co += Vector((tx, ty, DZ + dz))
            for f in v.link_faces:
                f.material_index = 0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=18, radius1=0.04, radius2=0.03, depth=0.008)
    for v in ret["verts"]:
        v.co += Vector((tx, ty, DZ + 0.004))
        for f in v.link_faces:
            f.material_index = 0
    # chairs
    for cx in (tx - 0.105, tx + 0.105):
        cy = ty + 0.01
        _box_to_bm(bm, (cx, cy, DZ + 0.034), (0.065, 0.065, 0.008), 0)
        _box_to_bm(bm, (cx, cy, DZ + 0.040), (0.056, 0.056, 0.006), 2)
        for lx in (-0.026, 0.026):
            for ly in (-0.026, 0.026):
                _box_to_bm(bm, (cx + lx, cy + ly, DZ + 0.016), (0.008, 0.008, 0.032), 0)
        _box_to_bm(bm, (cx + (-0.032 if cx < tx else 0.032), cy, DZ + 0.075), (0.008, 0.065, 0.07), 0)
    mats = [get_wood_material("Mat_Cafe_Table_Wood", (0.42, 0.26, 0.14), (0.60, 0.38, 0.22)),
            get_matte_material("Mat_Table_Cloth", (0.92, 0.90, 0.86), rough=0.9),
            get_matte_material("Mat_Chair_Cushion", (0.76, 0.12, 0.10), rough=0.88)]
    _finish(col, bm, "Cafe_Table", mats)
    # on the table: two mugs, marshmallow bowl, ornaments, candle lantern, mini tree, gifts, cookies
    m1, s1 = build_cocoa_cup(props_col, "Mug_Pigeon", (tx - 0.040, ty - 0.012, tz + 0.001), rot_z=math.radians(10), srgb=(0.20, 0.52, 0.78))
    m2, s2 = build_cocoa_cup(props_col, "Mug_Capybara", (tx + 0.042, ty - 0.012, tz + 0.001), rot_z=math.radians(170), srgb=(0.86, 0.24, 0.18))
    for m in (m1, m2):
        m.scale = (1.15, 1.15, 1.15)
    bm = bmesh.new()
    # marshmallow bowl
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.014, radius2=0.020, depth=0.012)
    for v in ret["verts"]:
        v.co += Vector((tx + 0.0, ty + 0.045, tz + 0.007))
        for f in v.link_faces:
            f.material_index = 0
    for k in range(9):
        a = 2.399 * k
        r = 0.010 * math.sqrt(k % 4 + 1)
        _sphere(bm, (tx + r * math.cos(a), ty + 0.045 + r * math.sin(a), tz + 0.016 + 0.003 * (k // 4)), (0.0058, 0.0058, 0.0052), 1, 1)
    # ornaments
    for k, (ox, oy, c) in enumerate(((-0.065, 0.040, 2), (-0.050, 0.055, 3), (0.060, 0.045, 4), (0.075, 0.030, 2), (-0.07, -0.045, 3))):
        _sphere(bm, (tx + ox, ty + oy, tz + 0.009), (0.0085,) * 3, c, 2)
        _box_to_bm(bm, (tx + ox, ty + oy, tz + 0.0195), (0.004, 0.004, 0.003), 5)
    # gifts
    for (ox, oy, sz, c) in ((0.045, 0.062, 0.016, 2), (0.062, 0.058, 0.012, 3)):
        _box_to_bm(bm, (tx + ox, ty + oy, tz + sz / 2), (sz, sz, sz), c)
        _box_to_bm(bm, (tx + ox, ty + oy, tz + sz / 2), (sz * 1.05, sz * 0.2, sz * 1.02), 5)
        _box_to_bm(bm, (tx + ox, ty + oy, tz + sz / 2), (sz * 0.2, sz * 1.05, sz * 1.02), 5)
    # cookies / gingerbread men
    for k, (ox, oy) in enumerate(((-0.02, 0.058), (0.02, 0.07))):
        _box_to_bm(bm, (tx + ox, ty + oy, tz + 0.002), (0.016, 0.018, 0.003), 6)
        _sphere(bm, (tx + ox, ty + oy + 0.012, tz + 0.003), (0.006,) * 3, 6, 1)
    obj = _finish(props_col, bm, "Table_Decor", [get_matte_material("Mat_Marshmallow", (0.98, 0.95, 0.92), rough=0.7),
                                                get_matte_material("Mat_Marsh", (0.98, 0.95, 0.92), rough=0.7),
                                                get_matte_material("Mat_Bauble_R", (0.85, 0.08, 0.08), rough=0.15, metallic=0.5),
                                                get_matte_material("Mat_Bauble_G", (0.9, 0.7, 0.15), rough=0.15, metallic=0.9),
                                                get_matte_material("Mat_Bauble_B", (0.15, 0.35, 0.85), rough=0.15, metallic=0.5),
                                                get_matte_material("Mat_Ribbon_Gold", (0.95, 0.78, 0.2), rough=0.3, metallic=0.9),
                                                get_matte_material("Mat_Cookie", (0.55, 0.30, 0.12), rough=0.8)], smooth=True)
    # mini tree + candle lantern
    build_xmas_tree(props_col, "Table_Tree", (tx + 0.058, ty - 0.052, tz), height=0.085, seed=2, with_lights=True)
    bm = bmesh.new()
    _box_to_bm(bm, (tx + 0.0, ty - 0.06, tz + 0.015), (0.020, 0.020, 0.030), 0)
    _box_to_bm(bm, (tx + 0.0, ty - 0.06, tz + 0.015), (0.016, 0.016, 0.028), 1)
    _finish(props_col, bm, "Table_Lantern", [get_matte_material("Mat_Lantern_Frame", (0.12, 0.10, 0.08), rough=0.4, metallic=0.8),
                                            get_emissive_material("Mat_Lantern_Glow", (1.0, 0.72, 0.32), strength=9.0)])
    add_point_glow(props_col, "Table_Lamp", (tx, ty - 0.06, tz + 0.04), 1.6, (1.0, 0.78, 0.5), 0.02, flicker=0.08, seed=3)
    add_point_glow(props_col, "Table_Fill", (tx, ty + 0.10, tz + 0.18), 2.2, (1.0, 0.82, 0.6), 0.04)
    return (s1, s2)


def build_market(col, ground, rng):
    zat = lambda x, y: 0.0
    for i, x in enumerate(STALLS_N):
        build_market_stall(col, f"Stall_N{i}", (x, 0.95, 0.0), rot_z=0.0, scale=1.45, kind=KINDS[i % 6], seed=i)
        build_light_string(col, f"Stall_N{i}_Lights", (x - 0.265, 0.95 - 0.236, 0.272), (x + 0.265, 0.95 - 0.236, 0.272), sag=0.03, n=8, strength=9.0)
        add_point_glow(col, f"Stall_N{i}_Glow", (x, 0.6, 0.25), 0.8, (1.0, 0.75, 0.4), 0.04)
    for i, x in enumerate(STALLS_N[:4]):
        xx = x + 0.55
        build_market_stall(col, f"Stall_S{i}", (xx, -1.15, 0.0), rot_z=math.pi, scale=1.45, kind=KINDS[(i + 3) % 6], seed=10 + i)
        build_light_string(col, f"Stall_S{i}_Lights", (xx - 0.265, -1.15 + 0.236, 0.272), (xx + 0.265, -1.15 + 0.236, 0.272), sag=0.03, n=8, strength=9.0)
        add_point_glow(col, f"Stall_S{i}_Glow", (xx, -0.8, 0.25), 0.8, (1.0, 0.75, 0.4), 0.04)
    # strings of lights and tinsel across the street: hooked onto the ridge ends of a north and a south stall roof
    # (roof ridge top = stall height 0.20 * 1.45 + rise 0.075 * 1.45; front edge = stall y -/+ (D/2 + 0.05) * 1.45)
    from assets.props_shared import build_chinese_lantern
    ridge_z = (0.20 + 0.075) * 1.45 + 0.004
    pairs = [(STALLS_N[0], STALLS_N[0] + 0.55), (STALLS_N[1], STALLS_N[1] + 0.55), (STALLS_N[2], STALLS_N[2] + 0.55),
             (STALLS_N[3], STALLS_N[3] + 0.55), (STALLS_N[4], STALLS_N[3] + 0.55)]
    lan_cols = ((0.9, 0.12, 0.08), (0.95, 0.7, 0.12), (0.9, 0.3, 0.5), (0.2, 0.7, 0.8))
    for i, (xn, xs_) in enumerate(pairs):
        p0 = (xn, 0.95 - 0.232, ridge_z)
        p1 = (xs_, -1.15 + 0.232, ridge_z)
        build_light_string(col, f"Cross_Lights_{i}", p0, p1, sag=0.10, n=18, strength=11.0,
                           colors=[(1.0, 0.78, 0.30), (0.95, 0.25, 0.18), (0.20, 0.85, 0.45), (0.25, 0.65, 1.0)])
        if i % 2 == 0:
            q0 = (p0[0] + 0.012, p0[1], p0[2] - 0.004)
            q1 = (p1[0] + 0.012, p1[1], p1[2] - 0.004)
            build_tinsel(col, f"Cross_Tinsel_{i}", q0, q1, sag=0.075, colour=(0.95, 0.75, 0.2) if i % 4 == 0 else (0.85, 0.15, 0.2))
        for k, t in enumerate((0.3, 0.7)):
            ax, ay, az = point_on_string(p0, p1, 0.10, t)
            hang_lantern(col, f"Street_Lantern_{i}_{k}", (ax, ay, az), 0.05, color_srgb=lan_cols[(i + k) % 4], scale=0.45)
    for i in range(4):
        build_xmas_tree(col, f"Market_Tree_{i}", (-6.8 + 0.5 * i, 0.2 + (i % 2) * 0.5, 0.0), height=0.75 - 0.08 * i, seed=30 + i)
    build_gingerbread_house(col, "Market_Gingerbread", (-0.8, 1.5, 0.0), rot_z=math.radians(-25), scale=1.5, seed=7)
    build_xmas_tree(col, "Plaza_Big_Tree", (-3.4, 2.4, 0.0), height=1.6, seed=11)
    build_snowman(col, "Market_Snowman", (-0.45, -1.4, 0.0), rot=0.5, scale=1.6)
    for i, (x, y) in enumerate(((-2.0, 1.9), (-4.0, 1.8), (0.2, 1.9), (-5.5, 1.9))):
        build_chalet(col, f"Market_Chalet_{i}", (x, y + 0.5, 0.0), rot_z=math.radians(rng.uniform(-8, 8)), scale=1.6, w=0.7, d=0.45, h=0.26,
                     mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.55, 0.28, 0.14), (0.33, 0.22, 0.16))), fdn=0.04)
    # the cafe itself behind the veranda
    build_chalet(col, "Cafe_Building", (1.40, 1.55, 0.0), rot_z=0.0, w=1.60, d=0.90, h=0.42, scale=1.75, sign=["COZY", "COCOA"], mat_wall=(0.50, 0.25, 0.14), fdn=0.04)
    # shoppers
    for j in range(16):
        pr = random_person(col, f"Shopper_{j}", rng, pose="stand", scale=1.0)
        x0 = rng.uniform(-6.0, -1.4)
        y = (0.30 if j % 2 == 0 else -0.55) + rng.uniform(-0.05, 0.05)
        d = 1.0 if (j // 2) % 2 == 0 else -1.0
        xs = [x0]
        for _k in range(5):                       # stroll back and forth through the market at an easy pace
            nxt = xs[-1] + d * rng.uniform(2.0, 3.5)
            if nxt > -1.1 or nxt < -6.2:
                d = -d
                nxt = xs[-1] + d * rng.uniform(2.0, 3.5)
            xs.append(min(-1.1, max(-6.2, nxt)))
        animate_person_walk(pr, ground, [(xx, y) for xx in xs], 0, 2300, step=3, bob=0.003)
    for i in range(3):
        build_street_lamp(col, f"Plaza_Lamp_{i}", (-1.0 + i * -2.4, -1.6, 0.0))


def build_town(col, ground, rng):
    z0 = -2.2
    # blocks of chalets in a grid + church, lit windows; many with garlands (emissive strings)
    for iy, y in enumerate(np.arange(-6.0, -15.0, -1.05)):
        for ix, x in enumerate(np.arange(-10.0, 10.5, 1.1)):
            if iy == 0 and abs(x - 1.5) < 1.0:
                continue
            xx = x + rng.uniform(-0.2, 0.2)
            yy = y + rng.uniform(-0.2, 0.2)
            gz = ground.z(xx, yy, default=z0)
            build_chalet(col, f"Town_{iy}_{ix}", (xx, yy, gz - 0.003), rot_z=math.radians(rng.choice((0, 180, 90, -90)) + rng.uniform(-6, 6)),
                         w=rng.uniform(0.5, 0.8), d=rng.uniform(0.4, 0.6), h=rng.uniform(0.22, 0.4), scale=rng.uniform(1.2, 1.9),
                         mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.33, 0.22, 0.16), (0.58, 0.24, 0.16), (0.62, 0.55, 0.40))))
            if rng.random() < 0.35:
                build_xmas_tree(col, f"TownTree_{iy}_{ix}", (xx + rng.uniform(-0.3, 0.3), yy + 0.5, gz), height=rng.uniform(0.35, 0.7), seed=iy * 40 + ix)
    # bigger decorated tree on the main square
    build_xmas_tree(col, "Town_Square_Tree", (1.5, -6.3, z0), height=1.8, seed=77)
    # trees on the slope
    for k in range(60):
        x, y = rng.uniform(-12, 12), rng.uniform(-3.8, -5.5)
        gz = ground.z(x, y, default=z0)
        build_pine_tree(col, f"Slope_Pine_{k}", (x, y, gz - 0.01), height=rng.uniform(0.5, 1.2), snow_covered=True)
    for k in range(120):
        x, y = rng.uniform(-24, 24), rng.uniform(-30, -16)
        gz = ground.z(x, y, default=z0)
        build_pine_tree(col, f"Far_Pine_{k}", (x, y, gz - 0.01), height=rng.uniform(1.0, 2.2), snow_covered=True)


def build_scene_06(hero_lib):
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Xmas_Dusk", horizon_srgb=(0.50, 0.28, 0.36), zenith_srgb=(0.04, 0.06, 0.20), strength=0.55,
                            sun_tint_srgb=(1.0, 0.7, 0.5))
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, motion_blur=True, world=world, fog_density=0.0)
    first, last = story_range()
    rng = random.Random(606)
    col_env = make_collection("01_Environment", scene.collection)
    col_chars = make_collection("02_Heroes", scene.collection)
    col_props = make_collection("03_Mugs_Props", scene.collection)
    col_cams = make_collection("04_Cameras_Lights", scene.collection)
    col_fx = make_collection("05_FX", scene.collection)
    col_life = make_collection("06_Life", scene.collection)

    ter = heightfield(col_env, "Market_Terrain", -26.0, 26.0, -34.0, 12.0, 260, 230, terrain_fn, material=get_snow_material())
    base_ground = GroundSampler([ter])

    class G:
        def z(self, x, y, default=0.0, **kw):
            if 0.20 <= x <= 2.65 and -0.95 <= y <= 0.8:
                return DZ
            if -0.16 <= x < 0.20 and abs(y + 0.10) <= 0.50:                # the three treads (heights DZ*3/4, DZ/2, DZ/4)
                return DZ * (3 - min(2, int((0.20 - x) // 0.12))) / 4.0
            return base_ground.z(x, y, default=default)
    ground = G()
    build_veranda(col_env, ground)
    s_mugs = build_table_setting(col_env, col_props)
    build_market(col_env, ground, rng)
    build_town(col_env, base_ground, rng)
    mountain_range(col_env, "S06_Far_Mountains", -40.0, 40.0, -34.0, 30.0, 14.0, seed=31, material=get_snow_material(), base_z=1.0)

    # light: dusk blue "moon" + warm glows
    sun_data = bpy.data.lights.new("S06_Moon", type='SUN')
    sun_data.energy = 0.9
    sun_data.color = (0.55, 0.65, 1.0)
    sun_obj = bpy.data.objects.new("S06_Moon", sun_data)
    sun_obj.rotation_euler = (math.radians(52.0), math.radians(8.0), math.radians(-30.0))
    col_cams.objects.link(sun_obj)
    create_falling_snow_system(col_fx, "S06_Snow", seed=66, fall_speed=0.14, wind=(0.02, 0.0, 0.0), flake_radius=0.0014, density=0.6)
    tx, ty = TABLE
    tz = DZ + 0.056
    for nm, loc in (("S06_Mug_Pigeon_Steam", (tx - 0.040, ty - 0.012, tz + 0.060)), ("S06_Mug_Capy_Steam", (tx + 0.042, ty - 0.012, tz + 0.060))):
        create_steam_volume_box(col_fx, nm, loc, (0.09, 0.09, 0.16), density=22.0, rise_speed=0.14)
        create_steam_volume_box(col_fx, nm + "_2", (loc[0], loc[1], loc[2] + 0.07), (0.14, 0.14, 0.16), density=12.0, rise_speed=0.10)
    # bonfire bowl + cat on the veranda for life
    build_fire_bowl(col_env, "S06_Fire_Bowl", (2.35, 0.40, DZ), scale=1.1)
    add_point_glow(col_cams, "S06_Fire_Light", (2.35, 0.40, DZ + 0.06), 1.6, (1.0, 0.55, 0.22), 0.02, flicker=0.35, seed=5)
    build_cat(col_env, "S06_Cat", (0.50, -0.72, DZ + 0.01), rot=math.radians(60), scale=0.8)
    for i in range(5):
        b = build_flying_bird(col_life, f"S06_Bird{i}", srgb=(0.2, 0.2, 0.28), scale=2.2)
        fly_bird(b, [(first + 40 * i, (-3.0, -3.0 + 0.5 * i, 1.8)), (900 + 30 * i, (1.5, -5.0, 2.6)), (1900 + 30 * i, (5.0, -6.0, 3.6))], flap_hz=5.5 + 0.3 * i)

    # ------------------------------------------------------------------ heroes
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S06", location=(-4.4, STREET_Y + 0.12, 0.0), rot_z=math.pi / 2)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S06", location=(-4.4, STREET_Y - 0.10, 0.0), rot_z=math.pi / 2)
    rig_hat, _ = hero_lib.spawn_hat(scene, col_chars, "S06")
    rig_poncho, _ = hero_lib.spawn_poncho(scene, col_chars, "S06")
    attach_hat_to_pigeon(rig_hat, rig_pigeon, influence=1.0)
    attach_poncho_to_capybara(rig_poncho, rig_capy, influence=1.0)
    G_ = dict(ground=ground)
    P = Actor(rig_pigeon, "pigeon", (-4.4, STREET_Y + 0.12), math.pi / 2, ground)
    C = Actor(rig_capy, "capy", (-4.4, STREET_Y - 0.10), math.pi / 2, ground)
    # they stop at stalls, look, and walk on
    P.idle(first, 90)
    C.idle(first, 90)
    waypoints = [(-3.6, 0.20), (-3.0, 0.30), (-2.2, 0.05), (-1.2, -0.15), (-0.10, STREET_Y)]
    legs = [(91, 190), (191, 230), (231, 330), (331, 380), (381, 470), (471, 540)]
    tp, tc = [(-3.6, STREET_Y + 0.15)], [(-3.6, STREET_Y - 0.12)]
    # walk with stops: positions pass through the street, pausing at stalls (looking toward them)
    P.walk(91, 480, [(-3.6, STREET_Y + 0.20), (-2.3, STREET_Y + 0.15), (-0.9, STREET_Y + 0.15), (-0.10, STREET_Y + 0.15)], step_frames=2)
    C.walk(91, 480, [(-3.65, STREET_Y - 0.10), (-2.35, STREET_Y - 0.12), (-0.9, STREET_Y - 0.12), (-0.10, STREET_Y - 0.12)], step_frames=2)
    for f in range(100, 480, 20):                         # they glance at the stalls while they walk
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.0, 0.0, 0.45 * math.sin(sec * 0.9)))
        kf_bone(rig_capy, "head", f, rot=(0.0, 0.0, -0.45 * math.sin(sec * 0.8 + 1)))
    timing.add_event("steps", 91, dur=390)
    timing.add_event("steps_wood", 481, dur=80)
    timing.add_event("cup_clink", 605, dur=20)
    # up the steps, to the chairs
    cx_p, cx_c = TABLE[0] - 0.105, TABLE[0] + 0.105
    P.walk(481, 560, [(0.45, -0.10), (cx_p, TABLE[1] + 0.12)], step_frames=2)
    C.walk(481, 560, [(0.45, -0.30), (cx_c, TABLE[1] + 0.12)], step_frames=2)
    set_key_interp('BEZIER')
    seat_z = DZ + 0.049
    pose_pigeon_seated(rig_pigeon, 561, leg_angle=0.0, lean=0.0, wing_spread=0.0)
    seat_yaw = {}                             # final yaw of each hero on the chair (held to the end: no slow 360-degree drift)
    for rig, cx, yaw, f0, y_in in ((rig_capy, cx_c, -1.45, 566, C.yaw), (rig_pigeon, cx_p, 1.45, 576, P.yaw)):
        a = _rig_loc_at(rig, 560)
        dyaw = (yaw - y_in + math.pi) % (2 * math.pi) - math.pi
        if rig is rig_capy:                   # the capybara turns round through the table side (never the long way)
            while dyaw > 0.0:
                dyaw -= 2 * math.pi
        seat_yaw[rig.name] = y_in + dyaw
        b = Vector((cx, TABLE[1] + 0.01, seat_z))
        for k in range(0, 17, 2):
            u = k / 16.0
            e = u * u * (3 - 2 * u)
            pos = Vector(a).lerp(b, e) + Vector((0, 0, math.sin(math.pi * e) * 0.04))
            kf_obj(rig, f0 + k, loc=tuple(pos), rot=(0, 0, y_in + dyaw * e))
    pose_pigeon_seated(rig_pigeon, 600, leg_angle=1.15, lean=0.06, wing_spread=0.06)
    pose_capybara_seated(rig_capy, 590, lean=0.04, foot_tuck=0.38)
    for f in range(601, last + 1, 14):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 + 0.05 * math.sin(sec * 1.7), 0.0, 0.35 * math.sin(sec * 0.45) - (0.1 if f > 1000 else 0.0)))
        kf_bone(rig_pigeon, "chest", f, rot=(0.05 + 0.02 * math.sin(sec * 1.6), 0.0, 0.0))
        kf_bone(rig_capy, "head", f, rot=(0.05 + 0.04 * math.sin(sec * 1.9), 0.0, -0.30 * math.sin(sec * 0.4)))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.10 * math.sin(sec * 3.4), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.10 * math.sin(sec * 3.4), 0.0))
    # fix seated yaw (hold)
    kf_obj(rig_capy, last, loc=(cx_c, TABLE[1] + 0.01, seat_z), rot=(0, 0, seat_yaw[rig_capy.name]))
    kf_obj(rig_pigeon, last, loc=(cx_p, TABLE[1] + 0.01, seat_z), rot=(0, 0, seat_yaw[rig_pigeon.name]))
    # other guests: four more (bigger) tables with visitors; ours is the small one in the middle
    def visitor_table(idx, tx_, ty_):
        bmv = bmesh.new()
        _box_to_bm(bmv, (tx_, ty_, DZ + 0.088), (0.20, 0.20, 0.012), 0)
        _box_to_bm(bmv, (tx_, ty_, DZ + 0.044), (0.020, 0.020, 0.088), 1)
        _box_to_bm(bmv, (tx_, ty_, DZ + 0.004), (0.11, 0.11, 0.008), 1)
        for cy_ in (-0.17, 0.17):
            _box_to_bm(bmv, (tx_, ty_ + cy_, DZ + 0.05), (0.10, 0.10, 0.008), 1)
            for lx in (-0.04, 0.04):
                for ly in (-0.04, 0.04):
                    _box_to_bm(bmv, (tx_ + lx, ty_ + cy_ + ly, DZ + 0.025), (0.008, 0.008, 0.05), 1)
            _box_to_bm(bmv, (tx_, ty_ + cy_ + (0.045 if cy_ > 0 else -0.045), DZ + 0.095), (0.10, 0.008, 0.09), 1)
        for mx, my in ((-0.05, 0.0), (0.05, 0.02)):
            _box_to_bm(bmv, (tx_ + mx, ty_ + my, DZ + 0.104), (0.020, 0.020, 0.026), 2)
        _finish(col_env, bmv, f"Guest_Table_{idx}", [get_wood_material("Mat_Cafe_Table_Wood", (0.42, 0.26, 0.14), (0.60, 0.38, 0.22)),
                                                      get_wood_material("Mat_Cafe_Table_Wood2", (0.30, 0.18, 0.10), (0.45, 0.28, 0.16)),
                                                      get_matte_material("Mat_Guest_Mug", (0.9, 0.9, 0.9), rough=0.4)])
        for k, cy_ in enumerate((-0.17, 0.17)):
            pr = random_person(col_life, f"Guest_{idx}_{k}", rng, pose="sit", scale=1.0)
            pr["root"].location = (tx_, ty_ + cy_, DZ + 0.054)
            pr["root"].rotation_euler = (0, 0, 0.0 if cy_ > 0 else math.pi)
            for f in range(first, last + 1, 36):
                sec = f / 24.0
                kf_obj(pr["arm_L"], f, rot=(-0.9 + 0.25 * math.sin(sec * 0.7 + idx + k), 0, 0.1))
                kf_obj(pr["arm_R"], f, rot=(-0.6 - 0.15 * math.sin(sec * 0.5 + idx), 0, -0.1))
    for idx, (gx_, gy_) in enumerate(((0.72, 0.18), (2.30, 0.12), (0.72, -0.66), (2.30, -0.60))):
        visitor_table(idx, gx_, gy_)
    # cafe counter on the veranda (the cafe where everything is sold): counter, barista, espresso machine, cups, menu board
    bmk = bmesh.new()
    CX, CY = 1.75, 0.60
    _box_to_bm(bmk, (CX, CY, DZ + 0.045), (0.70, 0.11, 0.090), 0)
    _box_to_bm(bmk, (CX, CY, DZ + 0.093), (0.74, 0.14, 0.012), 1)
    _box_to_bm(bmk, (CX - 0.20, CY + 0.01, DZ + 0.125), (0.10, 0.07, 0.052), 2)       # espresso machine
    _box_to_bm(bmk, (CX - 0.20, CY - 0.03, DZ + 0.112), (0.014, 0.014, 0.028), 2)
    for k in range(5):
        _box_to_bm(bmk, (CX + 0.02 + 0.05 * k, CY - 0.03, DZ + 0.108), (0.016, 0.016, 0.022), 3)    # cups
    for k in range(3):
        _box_to_bm(bmk, (CX + 0.17, CY + 0.01, DZ + 0.103 + 0.019 * k), (0.06, 0.05, 0.016), 4)    # cakes / pastry trays
    for sx in (-0.34, 0.34):
        _box_to_bm(bmk, (CX + sx, CY + 0.04, DZ + 0.26), (0.012, 0.012, 0.34), 1)     # awning posts
    _box_to_bm(bmk, (CX, CY + 0.02, DZ + 0.425), (0.78, 0.22, 0.016), 5)              # awning
    _box_to_bm(bmk, (CX, CY - 0.085, DZ + 0.39), (0.74, 0.010, 0.05), 6)               # menu board
    cafe_k = _finish(col_env, bmk, "Cafe_Counter", [get_wood_material("Mat_Counter_Wood", (0.36, 0.22, 0.12), (0.54, 0.35, 0.20)),
                                                    get_matte_material("Mat_Counter_Top", (0.92, 0.9, 0.86), rough=0.5),
                                                    get_matte_material("Mat_Espresso", (0.55, 0.57, 0.60), rough=0.3, metallic=0.8),
                                                    get_matte_material("Mat_Cup_White", (0.95, 0.95, 0.95), rough=0.4),
                                                    get_matte_material("Mat_Cake", (0.85, 0.55, 0.40), rough=0.7),
                                                    get_matte_material("Mat_Awning", (0.75, 0.10, 0.10), rough=0.8),
                                                    get_matte_material("Mat_MenuBoard", (0.05, 0.12, 0.08), rough=0.9)])
    bar = random_person(col_life, "Barista", rng, pose="stand", scale=1.0)
    bar["root"].location = (CX + 0.05, CY + 0.15, DZ)
    bar["root"].rotation_euler = (0, 0, math.pi)
    for f in range(first, last + 1, 30):
        sec = f / 24.0
        kf_obj(bar["arm_L"], f, rot=(-0.7 + 0.3 * math.sin(sec * 1.1), 0, 0.1))
        kf_obj(bar["arm_R"], f, rot=(-0.6 - 0.3 * math.sin(sec * 1.3), 0, -0.1))
    add_point_glow(col_env, "Cafe_Counter_Glow", (CX, CY - 0.05, DZ + 0.3), 1.6, (1.0, 0.72, 0.40), 0.04)

    # ------------------------------------------------------------------ fireworks
    colors = [(1.0, 0.25, 0.2), (1.0, 0.75, 0.2), (0.3, 0.8, 1.0), (0.45, 1.0, 0.45), (1.0, 0.4, 0.8), (0.8, 0.55, 1.0), (1.0, 1.0, 0.9)]
    kinds = ["sphere", "ring", "willow", "sphere", "heart", "sphere", "ring"]
    t = 1010
    n_fw = 0
    while t < last - 20:
        k = n_fw
        cx = rng.uniform(-6.5, 6.5)
        cy = rng.uniform(-14.0, -9.0)
        cz = rng.uniform(2.2, 4.8)
        col = colors[k % len(colors)]
        create_firework_burst(col_fx, f"FW_{k}", (cx, cy, cz), t, col, radius=rng.uniform(0.9, 1.6), kind=kinds[(k * 3) % len(kinds)],
                              n=120, seed=k + 1, life=90, flash=(k % 2 == 0))
        timing.add_event("firework", t, dur=60)
        n_fw += 1
        t += int(rng.uniform(18, 44)) if t < 1760 else int(rng.uniform(8, 16))
    print(f"[S06] fireworks: {n_fw}")

    # ------------------------------------------------------------------ the greeting
    import os
    font = None
    for fp in (r"C:\Windows\Fonts\Gabriola.ttf", r"C:\Windows\Fonts\segoescb.ttf", r"C:\Windows\Fonts\FREESCPT.TTF"):
        if os.path.exists(fp):
            try:
                font = bpy.data.fonts.load(fp)
                break
            except Exception:
                font = None
    cu = bpy.data.curves.new("Greeting_Curve", 'FONT')
    cu.body = "Merry Christmas\nand Happy New Year!"
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.size = 1.0
    cu.extrude = 0.025
    cu.bevel_depth = 0.012
    cu.bevel_resolution = 3
    cu.space_line = 0.95
    if font:
        cu.font = font
        cu.font_bold = font
    txt = bpy.data.objects.new("Greeting_Text", cu)
    col_env.objects.link(txt)
    txt.location = (1.5, -7.0, 4.6)
    txt.rotation_euler = (math.pi / 2, 0.0, math.pi)
    gold = bpy.data.materials.new("Mat_Greeting_Gold")
    gold.use_nodes = True
    nt = gold.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    em = nt.nodes.new('ShaderNodeEmission')
    mix = nt.nodes.new('ShaderNodeAddShader')
    bsdf.inputs['Base Color'].default_value = (1.0, 0.72, 0.18, 1.0)
    bsdf.inputs['Metallic'].default_value = 1.0
    bsdf.inputs['Roughness'].default_value = 0.25
    em.inputs['Color'].default_value = (1.0, 0.62, 0.12, 1.0)
    em.inputs['Strength'].default_value = 0.0
    nt.links.new(bsdf.outputs['BSDF'], mix.inputs[0])
    nt.links.new(em.outputs['Emission'], mix.inputs[1])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    txt.data.materials.append(gold)
    F_T = 1830
    set_key_interp('BEZIER')
    for fr, sc in ((first, 0.0001), (F_T - 1, 0.0001), (F_T + 36, 1.15), (F_T + 60, 1.0), (last, 1.04)):
        kf_obj(txt, fr, scale=(sc * 1.35,) * 3 if sc > 0.01 else (0.0001,) * 3)
    for fr, v in ((F_T - 1, 0.0), (F_T + 40, 6.0), (F_T + 90, 2.5), (last, 3.5)):
        em.inputs['Strength'].default_value = v
        em.inputs['Strength'].keyframe_insert("default_value", frame=timing.T(fr))
    add_point_glow(col_cams, "Greeting_Glow", (1.5, -6.0, 4.6), 600.0, (1.0, 0.75, 0.35), 0.3)
    for k, (ox, oz) in enumerate(((-2.4, 0.4), (2.4, 0.5), (0.0, 1.0), (-1.4, -0.7), (1.4, -0.7))):
        create_firework_burst(col_fx, f"FWT_{k}", (1.5 + ox, -7.2, 4.6 + oz), F_T + 4 + k * 9, (1.0, 0.8, 0.35), radius=0.8, kind="willow", n=90, seed=200 + k, life=100, flash=False)
    timing.add_event("bells", F_T, dur=min(200, last - F_T))
    timing.add_event("firecracker", 1760, dur=last - 1760)
    timing.add_event("crowd_aah", F_T, dur=150)
    timing.add_event("final_note", last - 110, dur=100)

    # ------------------------------------------------------------------ cameras
    K = dict(pullback=1.0, lens_scale=1.0)

    def hp(rig, f, dz=0.07):
        v = _rig_loc_at(rig, f)
        return (v.x, v.y, v.z + dz)

    def mid(f, dz=0.08):
        a, b = _rig_loc_at(rig_pigeon, f), _rig_loc_at(rig_capy, f)
        return ((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2 + dz)
    add_shot(scene, col_cams, "01_MarketCrane", 1, [(1, (-7.6, -3.2, 0.95)), (110, (-6.7, -1.0, 0.45)), (200, (-5.6, -0.55, 0.22))],
             [(1, (-3.4, 0.2, 0.25)), (110, (-4.2, STREET_Y, 0.10)), (200, mid(200))], lens=24, fstop=6, seed=61, name="S06_01_MarketCrane", **K)
    add_shot(scene, col_cams, "02_WalkFront", 201, [(201, (-2.6, STREET_Y + 0.15, 0.18)), (260, (-2.2, STREET_Y - 0.1, 0.20)), (330, (-1.2, STREET_Y - 0.2, 0.18))],
             [(201, mid(201)), (260, mid(260)), (330, mid(330))], lens=30, fstop=4, seed=62, name="S06_02_WalkFront", **K)
    add_shot(scene, col_cams, "03_StallClose", 331, [(331, (-2.2, -0.55, 0.20)), (400, (-1.6, -0.55, 0.22)), (480, (-0.7, -0.55, 0.20))],
             [(331, mid(331)), (400, mid(400)), (480, mid(480))], lens=34, fstop=4, seed=63, name="S06_03_StallClose", **K)
    add_shot(scene, col_cams, "04_ToVeranda", 481, [(481, (-0.7, -0.60, 0.20)), (540, (-0.25, -0.52, 0.19)), (600, (0.25, -0.42, 0.20))],
             [(481, mid(481)), (540, mid(540)), (600, mid(600))], lens=28, fstop=5, seed=64, name="S06_04_ToVeranda", **K)
    add_shot(scene, col_cams, "05_TableWide", 601, [(601, (1.50, 0.45, DZ + 0.22)), (700, (1.52, 0.40, DZ + 0.20))],
             [(601, (1.50, TABLE[1], DZ + 0.10)), (700, (1.50, TABLE[1], DZ + 0.10))], lens=30, fstop=3.5, seed=65, name="S06_05_TableWide", **K)
    add_shot(scene, col_cams, "06_MugClose", 701, [(701, (TABLE[0] - 0.02, TABLE[1] + 0.20, tz + 0.06)), (820, (TABLE[0] + 0.02, TABLE[1] + 0.15, tz + 0.07)), (900, (TABLE[0] + 0.00, TABLE[1] + 0.17, tz + 0.08))],
             [(701, (TABLE[0] - 0.04, TABLE[1] - 0.012, tz + 0.05)), (820, (TABLE[0] + 0.04, TABLE[1] - 0.012, tz + 0.05)), (900, (TABLE[0], TABLE[1] - 0.012, tz + 0.06))], lens=45, fstop=2.8, seed=66, name="S06_06_MugClose", **K)
    add_shot(scene, col_cams, "07_FacesAndSteam", 901, [(901, (TABLE[0] - 0.22, TABLE[1] + 0.12, DZ + 0.13)), (1000, (TABLE[0] - 0.18, TABLE[1] + 0.20, DZ + 0.14))],
             [(901, (TABLE[0] + 0.04, TABLE[1], DZ + 0.09)), (1000, (TABLE[0] + 0.05, TABLE[1], DZ + 0.10))], lens=40, fstop=3.0, seed=67, name="S06_07_FacesAndSteam", **K)
    add_shot(scene, col_cams, "08_OverShoulderCity", 1001, [(1001, (TABLE[0] + 0.02, TABLE[1] + 0.38, DZ + 0.16)), (1150, (TABLE[0] + 0.06, TABLE[1] + 0.30, DZ + 0.14)), (1300, (TABLE[0] - 0.02, TABLE[1] + 0.34, DZ + 0.15))],
             [(1001, (TABLE[0], -8.0, -1.4)), (1150, (TABLE[0] + 0.8, -9.0, -1.2)), (1300, (TABLE[0] - 0.8, -9.0, -1.0))], lens=24, fstop=5, seed=68, name="S06_08_OverShoulderCity", **K)
    add_shot(scene, col_cams, "09_VerandaOrbit", 1301, [(1301, (0.50, 0.40, DZ + 0.30)), (1450, (1.00, 0.40, DZ + 0.34)), (1600, (1.95, 0.37, DZ + 0.32))],
             [(1301, (TABLE[0], TABLE[1], DZ + 0.10)), (1450, (TABLE[0], TABLE[1], DZ + 0.12)), (1600, (TABLE[0], TABLE[1], DZ + 0.12))], lens=26, fstop=5, seed=69, name="S06_09_VerandaOrbit", **K)
    add_shot(scene, col_cams, "10_SkyShow", 1601, [(1601, (1.5, -0.4, DZ + 0.12)), (1700, (1.5, -1.0, 0.18)), (1829, (1.5, -1.6, 0.25))],
             [(1601, (1.5, -9.0, 2.6)), (1700, (1.5, -9.5, 3.0)), (1829, (1.5, -8.0, 3.8))], lens=22, fstop=8, seed=70, name="S06_10_SkyShow", **K)
    add_shot(scene, col_cams, "11_Greeting", 1830, [(1830, (1.5, -1.6, 0.25)), (last, (1.5, -2.2, 0.35))],
             [(1830, (1.5, -7.0, 4.2)), (last, (1.5, -7.0, 4.3))], lens=20, fstop=8, seed=71, name="S06_11_Greeting", **K)
    scene.camera = [o for o in col_cams.objects if o.type == 'CAMERA'][0]
    flush_interp()
    return scene
