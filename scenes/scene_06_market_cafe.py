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
    get_mat_tree, set_bsdf, srgb_to_linear, rec_interp_path,
)
from core.materials import get_snow_material, get_wood_material, get_matte_material, get_emissive_material
from core.animation import pose_pigeon_seated, pose_capybara_seated, key_pigeon_root_drop, PIGEON_SEAT_DROP
from core import animation
from core.camera import add_shot
from core.choreo import Actor
from core.soften import soften_rig
from core.fx import create_falling_snow_system
from core.terrain import GroundSampler, heightfield, fbm, mountain_range
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_pine_tree, build_garland_string, _box_to_bm, build_snow_bench
from assets.props_extra import build_snowman, build_cat, build_fire_bowl, build_flying_bird, fly_bird, add_point_glow, story_range, _finish, _sphere
from assets.props_shared import build_street_lamp
from assets.props_winter import (
    build_chalet, build_market_stall, build_market_filler, build_light_string, build_tinsel, build_xmas_tree, build_cocoa_cup, build_gingerbread_house, _prism_roof, _gumdrop,
    hang_lantern, point_on_string,
)
from assets.people import random_person, animate_person_walk
from assets.props_extra import animate_flicker

SCENE = "06_Market_Cafe"
DZ = 0.10                           # veranda deck height above the plaza
TABLE = (1.50, -0.20)
TAIL_HOP, TAIL_SEATED = 0.85, 0.30         # tail_base rotation (rad): raised for balance in the hop (~38 deg above the horizon) / resting in the chair gap
SIT_FWD = 0.038                            # the pigeon flies this far in front of its place: the tail passes in front of the chair back, not through it
PIGEON_CX = TABLE[0] - 0.144            # pigeon's chair/seat x: far enough that its chest stays clear of the table disc (r=0.087)
STREET_Y = -0.10
STALLS_N = [-5.36, -4.38, -3.40, -2.42, -1.44]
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
    ts = tz + 0.003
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
    # the pigeon's chair: open back (two posts + top rail + low rail) so its tail can rest in the gap between the rails
    cy = ty + 0.01
    pcx = PIGEON_CX
    seat_cx = pcx - 0.021                         # seat spans pigeon-local y -0.014 .. 0.056 (body ends at y~0.052, back posts at 0.056..0.064)
    _box_to_bm(bm, (seat_cx, cy, DZ + 0.034), (0.070, 0.075, 0.008), 0)
    _box_to_bm(bm, (seat_cx, cy, DZ + 0.040), (0.062, 0.067, 0.006), 2)
    for lx in (pcx - 0.060, pcx + 0.006):
        for ly in (-0.034, 0.034):
            _box_to_bm(bm, (lx, cy + ly, DZ + 0.016), (0.008, 0.008, 0.032), 0)
    for ly in (-0.034, 0.034):                    # back posts rise above the seat
        _box_to_bm(bm, (pcx - 0.060, cy + ly, DZ + 0.070), (0.008, 0.008, 0.080), 0)
    _box_to_bm(bm, (pcx - 0.060, cy, DZ + 0.103), (0.008, 0.076, 0.012), 0)    # top rail
    _box_to_bm(bm, (pcx - 0.060, cy, DZ + 0.011), (0.008, 0.076, 0.010), 0)    # low rail under the tail
    for cx in (tx + 0.105,):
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
    m1, s1 = build_cocoa_cup(props_col, "Mug_Pigeon", (tx - 0.042, ty - 0.010, ts), rot_z=math.radians(10), srgb=(0.20, 0.52, 0.78))
    m2, s2 = build_cocoa_cup(props_col, "Mug_Capybara", (tx + 0.042, ty - 0.010, ts), rot_z=math.radians(170), srgb=(0.86, 0.24, 0.18))
    for m in (m1, m2):
        m.scale = (1.15, 1.15, 1.15)
    bm = bmesh.new()
    # marshmallow bowl
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.014, radius2=0.020, depth=0.012)
    for v in ret["verts"]:
        v.co += Vector((tx - 0.042, ty + 0.042, ts + 0.006))
        for f in v.link_faces:
            f.material_index = 0
    for k in range(9):
        a = 2.399 * k
        r = 0.010 * math.sqrt(k % 4 + 1)
        _sphere(bm, (tx - 0.042 + r * math.cos(a), ty + 0.042 + r * math.sin(a), ts + 0.013 + 0.003 * (k // 4)), (0.0058, 0.0058, 0.0052), 1, 1)
    # ornaments
    for k, (ox, oy, c) in enumerate(((-0.010, 0.068, 2), (0.012, 0.075, 3), (-0.072, 0.020, 4), (0.058, -0.052, 2), (-0.060, -0.050, 3))):
        _sphere(bm, (tx + ox, ty + oy, ts + 0.0065), (0.0065,) * 3, c, 2)
    # gifts
    for (ox, oy, sz, c) in ((0.045, 0.050, 0.016, 2), (0.064, 0.032, 0.012, 3)):
        _box_to_bm(bm, (tx + ox, ty + oy, ts + sz / 2), (sz, sz, sz), c)
        _box_to_bm(bm, (tx + ox, ty + oy, ts + sz / 2), (sz * 1.05, sz * 0.2, sz * 1.02), 5)
        _box_to_bm(bm, (tx + ox, ty + oy, ts + sz / 2), (sz * 0.2, sz * 1.05, sz * 1.02), 5)
    # cookies / gingerbread men
    for k, (ox, oy) in enumerate(((0.0, -0.004),)):
        _box_to_bm(bm, (tx + ox, ty + oy, ts + 0.0015), (0.016, 0.018, 0.003), 6)
        _sphere(bm, (tx + ox, ty + oy + 0.012, ts + 0.003), (0.006,) * 3, 6, 1)
    obj = _finish(props_col, bm, "Table_Decor", [get_matte_material("Mat_Marshmallow", (0.98, 0.95, 0.92), rough=0.7),
                                                get_matte_material("Mat_Marsh", (0.98, 0.95, 0.92), rough=0.7),
                                                get_matte_material("Mat_Bauble_R", (0.85, 0.08, 0.08), rough=0.15, metallic=0.5),
                                                get_matte_material("Mat_Bauble_G", (0.9, 0.7, 0.15), rough=0.15, metallic=0.9),
                                                get_matte_material("Mat_Bauble_B", (0.15, 0.35, 0.85), rough=0.15, metallic=0.5),
                                                get_matte_material("Mat_Ribbon_Gold", (0.95, 0.78, 0.2), rough=0.3, metallic=0.9),
                                                get_matte_material("Mat_Cookie", (0.55, 0.30, 0.12), rough=0.8)], smooth=True)
    # mini tree + candle lantern
    build_xmas_tree(props_col, "Table_Tree", (tx + 0.0, ty - 0.050, ts), height=0.085, seed=2, with_lights=True)
    bm = bmesh.new()
    lx_, ly_ = tx + 0.0, ty + 0.025
    _box_to_bm(bm, (lx_, ly_, ts + 0.002), (0.022, 0.022, 0.004), 0)            # base
    _box_to_bm(bm, (lx_, ly_, ts + 0.029), (0.024, 0.024, 0.004), 0)            # cap
    _box_to_bm(bm, (lx_, ly_, ts + 0.033), (0.012, 0.012, 0.004), 0)            # cap top knob
    for dx_ in (-0.0095, 0.0095):
        for dy_ in (-0.0095, 0.0095):
            _box_to_bm(bm, (lx_ + dx_, ly_ + dy_, ts + 0.0155), (0.003, 0.003, 0.025), 0)   # corner posts
    _box_to_bm(bm, (lx_, ly_, ts + 0.0155), (0.014, 0.014, 0.022), 1)           # glowing candle glass (inside the posts)
    _finish(props_col, bm, "Table_Lantern", [get_matte_material("Mat_Lantern_Frame", (0.12, 0.10, 0.08), rough=0.4, metallic=0.8),
                                            get_emissive_material("Mat_Lantern_Glow_v2", (1.0, 0.72, 0.32), strength=3.0)])
    add_point_glow(props_col, "Table_Lamp", (tx, ty + 0.025, ts + 0.04), 0.8, (1.0, 0.78, 0.5), 0.02, flicker=0.08, seed=3)
    add_point_glow(props_col, "Table_Fill", (tx, ty + 0.10, tz + 0.18), 1.1, (1.0, 0.82, 0.6), 0.04)
    return (s1, s2)


def build_potted_tree(col, name, loc, height=0.30, seed=1):
    from assets.props_extra import _cyl as _tub_cyl
    bm_t = bmesh.new()
    _tub_cyl(bm_t, (0.0, 0.0, 0.035), 0.075, 0.062, 0.070, 0, 16)
    _tub_cyl(bm_t, (0.0, 0.0, 0.072), 0.078, 0.078, 0.008, 1, 16)
    _finish(col, bm_t, name + "_Tub", [get_wood_material(name + "_TubWood", (0.36, 0.22, 0.12), (0.52, 0.34, 0.20))],
            loc=loc, rot=0.0, scale=1.0)
    build_xmas_tree(col, name, (loc[0], loc[1], loc[2] + 0.076), height=height, seed=seed, with_lights=True)


def build_market(col, ground, rng):
    zat = lambda x, y: 0.0
    for i, x in enumerate(STALLS_N):
        build_market_stall(col, f"Stall_N{i}", (x, 0.95, 0.0), rot_z=0.0, scale=1.45, kind=KINDS[i % 6], seed=i)
        build_light_string(col, f"Stall_N{i}_Lights", (x - 0.265, 0.95 - 0.236, 0.272), (x + 0.265, 0.95 - 0.236, 0.272), sag=0.03, n=8, strength=9.0)
        add_point_glow(col, f"Stall_N{i}_Glow", (x, 0.6, 0.25), 0.8, (1.0, 0.75, 0.4), 0.04)
    for i, x in enumerate(STALLS_N[:4]):
        xx = x + 0.55
        build_market_stall(col, f"Stall_S{i}", (xx, -1.15, 0.0), rot_z=math.pi, scale=1.45, kind=KINDS[(i + 3) % 6], seed=10 + i)
    for i, kg in enumerate(("crates", "firewood", "cocoa", "crates")):
        xg = 0.5 * (STALLS_N[i] + STALLS_N[i + 1])
        build_market_filler(col, f"Gap_N{i}", (xg, 0.95, 0.0), kind=kg, seed=i)
    for i, kg in enumerate(("snowman", "firewood", "crates")):
        xg = STALLS_N[i] + 0.55 + 0.49
        build_market_filler(col, f"Gap_S{i}", (xg, -1.15, 0.0), kind=kg, seed=20 + i)
        build_light_string(col, f"Stall_S{i}_Lights", (xx - 0.265, -1.15 + 0.236, 0.272), (xx + 0.265, -1.15 + 0.236, 0.272), sag=0.03, n=8, strength=9.0)
        add_point_glow(col, f"Stall_S{i}_Glow", (xx, -0.8, 0.25), 0.8, (1.0, 0.75, 0.4), 0.04)
    # strings of lights and tinsel across the street: hooked onto the ridge ends of a north and a south stall roof
    # (roof ridge top = stall height 0.20 * 1.45 + rise 0.075 * 1.45; front edge = stall y -/+ (D/2 + 0.05) * 1.45)
    from assets.props_shared import build_chinese_lantern
    ridge_z = (0.20 + 0.075) * 1.45 + 0.004
    pairs = [(STALLS_N[0], STALLS_N[0] + 0.55), (STALLS_N[1], STALLS_N[1] + 0.55), (STALLS_N[2], STALLS_N[2] + 0.55),
             (STALLS_N[3], STALLS_N[3] + 0.55)]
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
    for i, (tx_, ty_) in enumerate(((-7.4, 0.5), (-7.0, -0.4), (-6.6, 0.5), (-7.8, -0.2))):
        build_xmas_tree(col, f"Market_Tree_{i}", (tx_, ty_, 0.0), height=0.75 - 0.08 * i, seed=30 + i)
    build_gingerbread_house(col, "Market_Gingerbread", (-0.80, 1.78, 0.0), rot_z=math.radians(-25), scale=1.5, seed=7)
    build_xmas_tree(col, "Plaza_Big_Tree", (-2.9, 3.5, 0.0), height=1.6, seed=11)
    build_snowman(col, "Market_Snowman", (-0.45, -1.4, 0.0), rot=0.5, scale=1.6)
    build_snow_bench(col, "Market_Bench_0", (-2.1, -1.9, 0.0), rot_z=0.0)
    build_snow_bench(col, "Market_Bench_1", (-4.6, -1.9, 0.0), rot_z=0.0)
    for i, (px_, py_) in enumerate(((-5.9, 1.40), (-3.6, 1.36), (-1.9, 1.46), (-3.0, -1.95), (0.9, -1.95))):
        build_potted_tree(col, f"Market_Potted_{i}", (px_, py_, 0.0), height=0.30, seed=50 + i)
    for i, (x, y) in enumerate(((-2.0, 1.9), (-4.0, 1.8), (-0.55, 2.45), (-5.5, 1.9))):
        build_chalet(col, f"Market_Chalet_{i}", (x, y + 0.5, 0.0), rot_z=math.radians(rng.uniform(-8, 8)), scale=1.6, w=0.7, d=0.45, h=0.26,
                     mat_wall=rng.choice(((0.40, 0.24, 0.13), (0.55, 0.28, 0.14), (0.33, 0.22, 0.16))), fdn=0.04)
    # the cafe itself behind the veranda
    build_chalet(col, "Cafe_Building", (1.40, 1.55, 0.0), rot_z=0.0, w=1.60, d=0.90, h=0.42, scale=1.75, sign=["COZY", "COCOA"], sign_extra=True, mat_wall=(0.50, 0.25, 0.14), fdn=0.04)
    # shoppers
    for j in range(16):
        pr = random_person(col, f"Shopper_{j}", rng, pose="stand", scale=1.0)
        band = j // 2
        cx = -6.0 + 0.7 * band
        y = (0.30 if j % 2 == 0 else -0.55) + rng.uniform(-0.04, 0.04)
        xs = [cx + rng.uniform(-0.2, 0.2)]
        d = 1.0 if (band % 2 == 0) else -1.0
        for _k in range(5):
            nxt = cx + (0.2 if d > 0 else -0.2) + rng.uniform(-0.05, 0.05)
            xs.append(nxt)
            d = -d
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


# ====================================================================== mug steam
def build_mug_steam(col, name, base, width=0.10, height=0.17, density=26.0, seed=1, total=None):
    """One realistic steam column above a mug.  `base` = centre of the cocoa surface.  A thin volume box; the shader makes
    thin, vertically stretched wisps that leave the cocoa as a narrow column, widen, meander and thin out with height
    (no hard box edges: radius mask with ragged noise edge + base / top fade).  All motion is a function of time T that
    comes from an animated Mapping node (same trick as core.fx.create_steam_volume_box)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= width
        v.co.y *= width
        v.co.z *= height
    obj, _ = finalize_mesh(bm, name + "_Mesh", name, col, smooth=False)
    bm.free()
    obj.location = (base[0], base[1], base[2] + height / 2.0)
    obj.display_type = 'WIRE'

    mat = bpy.data.materials.new(f"Mat_{name}")
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    def M(op, a=None, b=None, c=None, clamp=False):
        n = nodes.new('ShaderNodeMath')
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = float(v)
            else:
                links.new(v, n.inputs[i])
        return n.outputs[0]

    def MR(val, lo, hi, o0, o1):
        n = nodes.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        n.clamp = True
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = lo, hi
        n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = o0, o1
        links.new(val, n.inputs['Value'])
        return n.outputs['Result']

    out = nodes.new('ShaderNodeOutputMaterial')
    vol = nodes.new('ShaderNodeVolumePrincipled')
    set_bsdf(vol, 'Color', srgb_to_linear((0.97, 0.98, 1.0)))
    set_bsdf(vol, 'Anisotropy', 0.35)
    tc = nodes.new('ShaderNodeTexCoord')
    sep = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    gx, gy, h = sep.outputs['X'], sep.outputs['Y'], sep.outputs['Z']
    # time (seconds) = X of an animated Mapping node
    tmap = nodes.new('ShaderNodeMapping')
    tsep = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tmap.outputs['Vector'], tsep.inputs['Vector'])
    T = tsep.outputs['X']
    # column centre: gentle sway that grows with height
    ph = seed * 1.7
    swx = M('MULTIPLY', h, M('ADD', M("MULTIPLY", M("SINE", M("ADD", M("MULTIPLY", T, 1.9), ph)), 0.095),
                              M('MULTIPLY', M('SINE', M('ADD', M('MULTIPLY', T, 4.3), ph * 2.3)), 0.020)))
    swy = M('MULTIPLY', h, M('ADD', M("MULTIPLY", M("SINE", M("ADD", M("MULTIPLY", T, 1.4), ph + 1.3)), 0.085),
                              M('MULTIPLY', M('SINE', M('ADD', M('MULTIPLY', T, 3.7), ph * 1.9)), 0.018)))
    px = M('SUBTRACT', gx, M('ADD', 0.5, swx))
    py = M('SUBTRACT', gy, M('ADD', 0.5, swy))
    r = M('SQRT', M('ADD', M('MULTIPLY', px, px), M('MULTIPLY', py, py)))
    # wisp noise: stretched along Z, scrolling upward (a bit faster higher up), domain-warped by the noise's own distortion
    rise = 3.2
    zc = M('SUBTRACT', M('MULTIPLY', h, 4.6), M('MULTIPLY', T, rise))
    nvec = nodes.new('ShaderNodeCombineXYZ')
    links.new(M('MULTIPLY', px, 12.0), nvec.inputs['X'])
    links.new(M('MULTIPLY', py, 12.0), nvec.inputs['Y'])
    links.new(zc, nvec.inputs['Z'])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 1.0
    noise.inputs['Detail'].default_value = 4.0
    noise.inputs['Roughness'].default_value = 0.55
    noise.inputs['Distortion'].default_value = 1.2
    links.new(nvec.outputs['Vector'], noise.inputs['Vector'])
    nz = noise.outputs['Fac']
    wisps = MR(nz, 0.34, 0.66, 0.0, 1.0)
    # radius of the column: narrow at the cocoa, wider higher; ragged edge from the noise
    R = M('MULTIPLY_ADD', M('POWER', h, 0.8), 0.17, 0.12)
    q = M('ADD', M('DIVIDE', r, R), M('MULTIPLY', M('SUBTRACT', nz, 0.5), 0.55))
    radial = MR(q, 0.25, 1.0, 1.0, 0.0)
    base_fade = MR(h, 0.0, 0.09, 0.0, 1.0)
    top_fade = MR(h, 0.25, 0.95, 1.0, 0.0)
    dens = M('MULTIPLY', M('MULTIPLY', M('MULTIPLY', wisps, radial), M('MULTIPLY', base_fade, top_fade)), float(density))
    links.new(dens, vol.inputs['Density'])
    links.new(vol.outputs['Volume'], out.inputs['Volume'])
    obj.data.materials.append(mat)

    total = total or timing.total()
    dur = (total - 1) / 24.0
    set_key_interp('LINEAR')
    sock = tmap.inputs['Location']
    sock.default_value = (0.0, 0.0, 0.0)
    sock.keyframe_insert(data_path="default_value", frame=1)
    rec_interp_path(tmap.id_data, sock.path_from_id('default_value'), 1)
    sock.default_value = (dur, 0.0, 0.0)
    sock.keyframe_insert(data_path="default_value", frame=total)
    rec_interp_path(tmap.id_data, sock.path_from_id('default_value'), total)
    set_key_interp('BEZIER')
    obj.visible_shadow = False
    return obj


# ====================================================================== snow: none under the veranda roof
def shelter_snow(snow_objs, lo, hi, margin=0.07):
    """Edit the camera-following snow node groups (core.fx) so that flakes whose world position is inside the box lo..hi
    shrink to nothing (the veranda roof keeps snow off the heroes); flakes outside - the background - are unchanged."""
    for ob in snow_objs:
        tree = ob.modifiers["SnowFall"].node_group
        nd, ln = tree.nodes, tree.links
        setpos = next(n for n in nd if n.bl_idname == 'GeometryNodeSetPosition')
        iop = next(n for n in nd if n.bl_idname == 'GeometryNodeInstanceOnPoints')
        pos_socket = setpos.inputs['Position'].links[0].from_socket          # world position of the flake
        scale_socket = iop.inputs['Scale'].links[0].from_socket

        def math_(op, a, b, clamp=False):
            m = nd.new('ShaderNodeMath')
            m.operation = op
            m.use_clamp = clamp
            for i, v in enumerate((a, b)):
                if isinstance(v, (int, float)):
                    m.inputs[i].default_value = float(v)
                else:
                    ln.new(v, m.inputs[i])
            return m.outputs[0]
        sp = nd.new('ShaderNodeSeparateXYZ')
        ln.new(pos_socket, sp.inputs['Vector'])
        depth = None
        for ax, (a, b) in zip(('X', 'Y', 'Z'), zip(lo, hi)):
            v = sp.outputs[ax]
            d = math_('MINIMUM', math_('SUBTRACT', v, a), math_('SUBTRACT', b, v))
            depth = d if depth is None else math_('MINIMUM', depth, d)
        inside = math_('MULTIPLY', depth, 1.0 / margin, clamp=True)
        keep = math_('SUBTRACT', 1.0, inside, clamp=True)
        vm = nd.new('ShaderNodeVectorMath')
        vm.operation = 'SCALE'
        ln.new(scale_socket, vm.inputs[0])
        ln.new(keep, vm.inputs['Scale'])
        ln.new(vm.outputs['Vector'], iop.inputs['Scale'])


# ====================================================================== sky (Chinese new-year) lanterns
def _sky_lantern_proto(name):
    """Unit lantern (height 1, radius ~0.45, origin at the bottom rim): body, gold bands, flame.  Materials 0 paper, 1 gold, 2 flame."""
    bm = bmesh.new()
    segs = 14
    prof = [(0.0, 0.30), (0.07, 0.34), (0.40, 0.46), (0.78, 0.45), (0.95, 0.30)]
    rings = [[bm.verts.new((r * math.cos(2 * math.pi * k / segs), r * math.sin(2 * math.pi * k / segs), z)) for k in range(segs)] for z, r in prof]
    for i in range(len(rings) - 1):
        for k in range(segs):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % segs], rings[i + 1][(k + 1) % segs], rings[i + 1][k]))
            f.material_index = 1 if i == 0 else 0
    top = bm.verts.new((0.0, 0.0, 1.0))
    for k in range(segs):
        f = bm.faces.new((rings[-1][k], rings[-1][(k + 1) % segs], top))
        f.material_index = 1
    ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.09)
    for v in ret["verts"]:
        v.co += Vector((0.0, 0.0, 0.10))
        for f in v.link_faces:
            f.material_index = 2
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    mesh.update()
    return mesh


def _lantern_mats(idx, c_bottom, c_top, strength=4.5):
    mat = bpy.data.materials.new(f"Mat_S06_SkyLantern_{idx}")
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    em = nodes.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = strength
    tc = nodes.new('ShaderNodeTexCoord')
    sp = nodes.new('ShaderNodeSeparateXYZ')
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.05
    ramp.color_ramp.elements[0].color = srgb_to_linear(c_bottom)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = srgb_to_linear(c_top)
    links.new(tc.outputs['Object'], sp.inputs['Vector'])
    links.new(sp.outputs['Z'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], em.inputs['Color'])
    links.new(em.outputs['Emission'], out.inputs['Surface'])
    return mat


def _glow_halo_mat(idx, color):
    """Soft round halo: emission that fades to transparent toward the silhouette (alpha-blended sphere)."""
    mat = bpy.data.materials.new(f"Mat_S06_LanternHalo_{idx}")
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    em = nodes.new('ShaderNodeEmission')
    tr = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    lw = nodes.new('ShaderNodeLayerWeight')
    lw.inputs['Blend'].default_value = 0.5
    inv = nodes.new('ShaderNodeMath')
    inv.operation = 'SUBTRACT'
    inv.inputs[0].default_value = 1.0
    sq = nodes.new('ShaderNodeMath')
    sq.operation = 'POWER'
    sq.inputs[1].default_value = 3.0
    em.inputs['Color'].default_value = srgb_to_linear(color)
    em.inputs["Strength"].default_value = 1.0
    links.new(lw.outputs['Facing'], inv.inputs[1])
    links.new(inv.outputs[0], sq.inputs[0])
    links.new(sq.outputs[0], mix.inputs['Fac'])
    links.new(tr.outputs['BSDF'], mix.inputs[1])
    links.new(em.outputs['Emission'], mix.inputs[2])
    links.new(mix.outputs['Shader'], out.inputs['Surface'])
    for attr, val in (("surface_render_method", 'BLENDED'), ("blend_method", 'BLEND'), ("use_transparency_overlap", False),
                      ("show_transparent_back", False)):
        try:
            setattr(mat, attr, val)
        except Exception:
            pass
    return mat


def build_sky_lanterns(col, rng, first, last, count=56):
    """Chinese new-year sky lanterns released from the town: they rise slowly, sway and drift away over the fireworks."""
    palette = [((1.0, 0.62, 0.20), (0.86, 0.07, 0.04)), ((1.0, 0.78, 0.32), (1.0, 0.38, 0.08)), ((1.0, 0.80, 0.42), (1.0, 0.50, 0.14)),
               ((1.0, 0.55, 0.30), (0.78, 0.05, 0.10))]
    protos = []
    for i, (cb, ct) in enumerate(palette):
        me = _sky_lantern_proto(f"S06_SkyLantern{i}")
        me.materials.append(_lantern_mats(i, cb, ct))
        me.materials.append(get_emissive_material("Mat_S06_Lantern_Gold", (1.0, 0.72, 0.18), strength=4.0))
        me.materials.append(get_emissive_material("Mat_S06_Lantern_Flame", (1.0, 0.85, 0.45), strength=9.0))
        halo = bpy.data.meshes.new(f"S06_LanternHalo{i}_Mesh")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1.0)
        bm.to_mesh(halo)
        bm.free()
        halo.materials.append(_glow_halo_mat(i, ct if i % 2 else cb))
        protos.append((me, halo))
    lanterns = []
    for k in range(count):
        near = k >= count - 8
        if near:
            y0 = rng.uniform(-5.4, -2.8)
            side = rng.choice((-1.0, 1.0))
            x0 = 1.5 + side * rng.uniform(2.9, 6.5)
            z0 = rng.uniform(-0.2, 0.5)
            hgt = rng.uniform(0.07, 0.11)
            t0 = rng.uniform(1010, 1600)
        else:
            y0 = rng.uniform(-17.0, -7.2)
            x0 = rng.uniform(-9.5, 9.5) * (0.55 + 0.045 * (-y0))
            z0 = rng.uniform(-1.4, -0.6)
            hgt = 0.11 + 0.009 * (-y0 - 6.0) + rng.uniform(-0.015, 0.03)
            t0 = rng.uniform(880, 1750)
        vz = rng.uniform(0.0042, 0.0085) * (0.5 if near else 1.0)
        vx = rng.uniform(-0.0008, 0.0016)
        vy = rng.uniform(-0.0014, 0.0002)
        t0 = int(t0)
        me, halo = protos[k % len(protos)]
        o = bpy.data.objects.new(f"S06_SkyLantern_{k}", me)
        col.objects.link(o)
        o.visible_shadow = False
        h = bpy.data.objects.new(f"S06_SkyLantern_{k}_Halo", halo)
        col.objects.link(h)
        h.parent = o
        h.location = (0.0, 0.0, 0.42)
        h.scale = (1.5, 1.5, 1.7)
        h.visible_shadow = False
        ph = rng.uniform(0, 6.28)
        yaw0 = rng.uniform(0, 6.28)
        step = 16
        f = t0
        while f <= last + step:
            fr = min(f, last)
            dt = fr - t0
            sway = 0.10 * math.sin(dt / 24.0 * 0.9 + ph)
            loc = (x0 + vx * dt + sway, y0 + vy * dt + 0.06 * math.sin(dt / 24.0 * 0.6 + ph * 1.7), z0 + vz * dt * (1.0 + 0.15 * math.sin(dt / 24.0 * 0.4 + ph)))
            rot = (0.07 * math.sin(dt / 24.0 * 1.1 + ph), 0.07 * math.cos(dt / 24.0 * 0.8 + ph), yaw0 + dt * 0.004)
            sc = hgt * min(1.0, 0.05 + dt / 14.0)
            kf_obj(o, fr, loc=loc, rot=rot, scale=(sc, sc, sc))
            if fr >= last:
                break
            f += step
        kf_obj(o, t0 - 1, scale=(0.0001,) * 3)
        lanterns.append(o)
    return lanterns


# ====================================================================== fireworks (richer than core.fx.create_firework_burst)
_OCT_V = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], dtype=np.float64)
_OCT_F = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
FW_KINDS = ["peony", "chrysanthemum", "willow", "crackle"]
FW_COLORS = [(1.0, 0.22, 0.18), (1.0, 0.72, 0.18), (0.25, 0.75, 1.0), (0.40, 1.0, 0.45), (1.0, 0.35, 0.78), (0.78, 0.50, 1.0), (1.0, 0.98, 0.86),
             (1.0, 0.55, 0.12), (0.30, 1.0, 0.90)]


def _fib_sphere(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1.0 - 2.0 * i / n)
    th = math.pi * (1.0 + 5.0 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], axis=1)


def _fw_shape(kind, n, rng):
    """-> (directions (n,3), speed multipliers (n,)) for one burst component, in the burst's local frame (camera looks along -Y: XZ is the screen plane)."""
    ones = np.ones(n)
    if kind == "sphere":
        return _fib_sphere(n) + rng.normal(0, 0.04, (n, 3)), rng.choice([0.72, 1.0], size=n, p=[0.3, 0.7])
    if kind == "ring":
        a = np.linspace(0, 2 * math.pi, n, endpoint=False)
        tilt = rng.uniform(0.25, 1.15)
        return np.stack([np.cos(a), np.sin(a) * math.sin(tilt) * 0.55, np.sin(a) * math.cos(tilt)], axis=1), ones
    if kind == "heart":
        t = np.linspace(0, 2 * math.pi, n, endpoint=False)
        hx = 16 * np.sin(t) ** 3
        hz = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
        return np.stack([hx / 17.0, np.zeros_like(t), hz / 17.0 + 0.1], axis=1), ones
    if kind == "star":
        pts = []
        for k in range(10):
            a = math.pi / 2 + k * math.pi / 5
            rr = 1.0 if k % 2 == 0 else 0.42
            pts.append((rr * math.cos(a), rr * math.sin(a)))
        pts.append(pts[0])
        out = []
        per = n // 10
        for k in range(10):
            for j in range(per):
                u = j / per
                out.append((pts[k][0] * (1 - u) + pts[k + 1][0] * u, 0.0, pts[k][1] * (1 - u) + pts[k + 1][1] * u))
        return np.array(out), np.ones(len(out))
    if kind == "spiral":
        arms = 3
        out, mult = [], []
        per = n // arms
        for a_ in range(arms):
            for j in range(per):
                u = j / per
                ang = 2 * math.pi * (1.35 * u) + a_ * 2 * math.pi / arms
                rr = 0.12 + 0.88 * u
                out.append((rr * math.cos(ang), 0.1 * (u - 0.5), rr * math.sin(ang)))
        return np.array(out), np.ones(len(out))
    if kind == "palm":
        arms = 9
        per = n // arms
        out, mult = [], []
        for a_ in range(arms):
            az = 2 * math.pi * a_ / arms + rng.uniform(-0.15, 0.15)
            el = rng.uniform(0.15, 0.95)
            d = np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el) * 0.6, math.sin(el)])
            for j in range(per):
                out.append(d)
                mult.append(0.25 + 0.75 * (j / per))
        return np.array(out), np.array(mult)
    if kind == "fountain":
        a = rng.uniform(0.0, 0.50, n)
        ph = rng.uniform(0, 2 * math.pi, n)
        return np.stack([np.sin(a) * np.cos(ph), np.sin(a) * np.sin(ph), np.cos(a)], axis=1), rng.uniform(0.45, 1.0, n)
    if kind == "butterfly":
        t = np.linspace(0, 2 * math.pi, n, endpoint=False)
        rr = np.exp(np.cos(t)) - 2 * np.cos(4 * t) - np.sin(t / 12) ** 5
        return np.stack([np.sin(t) * rr / 3.2, np.zeros_like(t), np.cos(t) * rr / 3.2 + 0.1], axis=1), ones
    return _fib_sphere(n), ones


def fw_burst(col, name, center, f0, color, kind="sphere", radius=1.2, n=130, seed=1, life=90, spark=0.02, trail=0, droop=0.45,
             peak=14.0, color2=None, strobe=False, flash=0.0, tilt=0.0, roll=0.0):
    """One burst component (own mesh).  Sparks fly out along `kind` directions (shape key Burst, eased out), sink with gravity
    (shape key Droop) and fade.  trail=1/2 adds 1/2 dimmer streak sparks behind every head.  `f0` = story frame of the explosion."""
    rng = np.random.default_rng(seed)
    dirs, mult = _fw_shape(kind, n, rng)
    n = len(dirs)
    if tilt or roll:                                   # rotate the whole shape about the Y axis (roll) / X axis (tilt)
        cr, sr, ct_, st_ = math.cos(roll), math.sin(roll), math.cos(tilt), math.sin(tilt)
        dirs = dirs @ np.array([[cr, 0, sr], [0, 1, 0], [-sr, 0, cr]]).T @ np.array([[1, 0, 0], [0, ct_, -st_], [0, st_, ct_]]).T
    lags = (1.0, 0.84, 0.66)[:1 + trail]
    sizes = (1.0, 0.72, 0.52)
    verts, faces, fmat, burst_off, droop_off = [], [], [], [], []
    for i in range(n):
        d = dirs[i] * mult[i] * radius
        dv = np.array([0.0, 0.0, -droop * radius * (0.75 + 0.5 * mult[i])])
        for k, lag in enumerate(lags):
            o = len(verts)
            verts.extend((_OCT_V * spark * sizes[k]).tolist())
            faces.extend([tuple(o + a for a in f) for f in _OCT_F])
            fmat.extend([0 if k == 0 else 1] * 8)
            burst_off.extend([d * lag] * 6)
            droop_off.extend([dv * lag] * 6)
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    for p, m_ in zip(me.polygons, fmat):
        p.material_index = m_
    obj = bpy.data.objects.new(name, me)
    obj.location = center
    col.objects.link(obj)
    obj.visible_shadow = False
    obj.shape_key_add(name="Basis")
    kb_b = obj.shape_key_add(name="Burst")
    kb_d = obj.shape_key_add(name="Droop")
    base = np.array(verts, dtype=np.float32)
    kb_b.data.foreach_set('co', (base + np.array(burst_off, dtype=np.float32)).ravel())
    kb_d.data.foreach_set('co', (base + np.array(droop_off, dtype=np.float32)).ravel())
    ems = []
    for mi in range(2 if trail else 1):
        mat = bpy.data.materials.new(f"{name}_Mat{mi}")
        nt = get_mat_tree(mat)
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        em = nt.nodes.new('ShaderNodeEmission')
        em.inputs['Color'].default_value = (color[0], color[1], color[2], 1.0)
        em.inputs['Strength'].default_value = 0.0
        nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
        obj.data.materials.append(mat)
        ems.append(em)
    set_key_interp('BEZIER')
    T = timing.T
    kb = obj.data.shape_keys.key_blocks
    for fr, v in ((f0 - 2, 0.0), (f0 + 3, 0.52), (f0 + 9, 0.80), (f0 + 26, 0.97), (f0 + life, 1.0)):
        kb["Burst"].value = v
        kb["Burst"].keyframe_insert("value", frame=T(fr))
    for fr, v in ((f0 + 6, 0.0), (f0 + life * 0.5, 0.22), (f0 + life, 1.0)):
        kb["Droop"].value = v
        kb["Droop"].keyframe_insert("value", frame=T(fr))
    for mi, em in enumerate(ems):
        pk = peak if mi == 0 else peak * 0.8
        end_f = life if mi == 0 else life * 0.6
        sock = em.inputs['Strength']
        keys = [(f0 - 3, 0.0), (f0 - 1, 0.0), (f0 + 2, pk), (f0 + end_f * 0.45, pk * 0.5), (f0 + end_f * 0.85, pk * 0.18), (f0 + end_f, 0.0)]
        if strobe and mi == 0:
            keys = [(f0 - 3, 0.0), (f0 - 1, 0.0), (f0 + 2, pk)]
            r2 = random.Random(seed)
            for fr in range(f0 + 12, f0 + life - 4, 3):
                keys.append((fr, pk * r2.uniform(0.04, 0.9)))
            keys.append((f0 + life, 0.0))
        for fr, val in keys:
            sock.default_value = val
            sock.keyframe_insert("default_value", frame=T(fr))
        if color2 is not None:
            csock = em.inputs['Color']
            for fr, c in ((f0 + life * 0.28, color), (f0 + life * 0.5, color2)):
                csock.default_value = (c[0], c[1], c[2], 1.0)
                csock.keyframe_insert("default_value", frame=T(fr))
    for fr, sc in ((f0 - 4, 0.0001), (f0 - 2, 1.0), (f0 + life + 1, 1.0), (f0 + life + 2, 0.0001)):
        obj.scale = (sc, sc, sc)
        obj.keyframe_insert("scale", frame=T(fr))
    if flash > 0:
        ld = bpy.data.lights.new(name + "_Light", 'POINT')
        ld.color = color
        ld.shadow_soft_size = 0.3
        ld.use_shadow = False                          # dozens of these: shadow maps would overflow EEVEE's pool
        lo = bpy.data.objects.new(name + "_Light", ld)
        lo.location = center
        col.objects.link(lo)
        for fr, e in ((f0 - 2, 0.0), (f0 + 1, 2200.0 * flash), (f0 + 24, 500.0 * flash), (f0 + life * 0.8, 0.0)):
            ld.energy = e
            ld.keyframe_insert("energy", frame=T(fr))
    return obj


def fw_rocket(col, name, end, f_burst, start=None, color=(1.0, 0.82, 0.5), flight=26):
    """Launch streak: a bright head with a tapering tail climbs to the burst point, arriving at `f_burst`."""
    if start is None:
        start = (end[0] + 0.5, end[1] + 0.3, end[2] - 3.6)
    verts, faces = [], []
    for k in range(9):
        o = len(verts)
        verts.extend((_OCT_V * 0.022 * (1.0 - 0.09 * k)).tolist())
        verts[o:o + 6] = [(x, y, z - 0.07 * k) for x, y, z in verts[o:o + 6]]
        faces.extend([tuple(o + a for a in f) for f in _OCT_F])
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    obj.visible_shadow = False
    mat = bpy.data.materials.new(name + "_Mat")
    nt = get_mat_tree(mat)
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (color[0], color[1], color[2], 1.0)
    em.inputs['Strength'].default_value = 9.0
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    obj.data.materials.append(mat)
    T = timing.T
    f_a = f_burst - flight
    set_key_interp('LINEAR')
    for fr, loc in ((f_a, start), (f_burst - 1, end)):
        obj.location = loc
        obj.keyframe_insert("location", frame=T(fr))
        rec_interp_path(obj, "location", T(fr))
    for fr, sc in ((f_a - 1, 0.0001), (f_a, 1.0), (f_burst - 1, 1.0), (f_burst, 0.0001)):
        obj.scale = (sc, sc, sc)
        obj.keyframe_insert("scale", frame=T(fr))
    set_key_interp('BEZIER')
    return obj


def fw_show(col, rng, k, t, kind, center, I, big=False, rad_cap=None):
    """One firework 'recipe' at story frame t.  I = intensity 0..1 (grows toward the finale): radius, spark count, brightness."""
    cx, cy, cz = center
    pal = FW_COLORS
    c1 = pal[int(rng.integers(len(pal)))]
    c2 = pal[int(rng.integers(len(pal)))]
    while c2 == c1:
        c2 = pal[int(rng.integers(len(pal)))]
    rad = rng.uniform(1.0, 1.55) * (1.0 + 0.55 * I) * (1.25 if big else 1.0)
    if rad_cap:
        rad = min(rad, rad_cap)
    nn = int(rng.uniform(110, 150) * (1.0 + 0.55 * I) * (1.2 if big else 1.0))
    pk = 22.0 + 14.0 * I
    sp = 0.020 * (1.0 + 0.45 * I) * max(0.8, rad / 1.3)
    life = int(rng.uniform(80, 100))
    fl = (0.9 + 0.9 * I) * (1.3 if big else 1.0) if k % 2 == 0 else 0.0
    nm = f"FW_{k}"
    sd = int(rng.integers(1, 10 ** 6))
    if kind != "fountain":
        fw_rocket(col, f"{nm}_Rocket", center, t, color=(1.0, 0.85, 0.55))
    if kind == "peony":
        fw_burst(col, nm, center, t, c1, "sphere", rad, nn, sd, life, sp, 0, 0.42, pk, flash=fl)
        fw_burst(col, nm + "b", center, t + 3, c2, "sphere", rad * 0.55, int(nn * 0.55), sd + 1, int(life * 0.85), sp * 0.9, 0, 0.35, pk, flash=0)
    elif kind == "chrysanthemum":
        fw_burst(col, nm, center, t, c1, "sphere", rad, nn, sd, int(life * 1.1), sp, 2, 0.5, pk, color2=c2, flash=fl)
    elif kind == "ring":
        fw_burst(col, nm, center, t, c1, "ring", rad, nn, sd, life, sp * 1.15, 1, 0.38, pk, flash=fl, tilt=rng.uniform(-0.4, 0.4), roll=rng.uniform(-0.6, 0.6))
    elif kind == "double_ring":
        fw_burst(col, nm, center, t, c1, "ring", rad, nn, sd, life, sp, 1, 0.38, pk, flash=fl, roll=0.5)
        fw_burst(col, nm + "b", center, t + 4, c2, "ring", rad * 0.7, int(nn * 0.7), sd + 1, life, sp, 1, 0.38, pk, flash=0, roll=-0.5)
    elif kind == "willow":
        fw_burst(col, nm, center, t, (1.0, 0.72, 0.22), "sphere", rad * 1.1, int(nn * 1.15), sd, int(life * 1.4), sp * 0.9, 2, 1.1, pk * 0.8, flash=fl)
    elif kind == "heart":
        fw_burst(col, nm, center, t, (1.0, 0.28, 0.45), "heart", rad * 1.1, nn, sd, life, sp * 1.2, 1, 0.3, pk, flash=fl)
    elif kind == "butterfly":
        fw_burst(col, nm, center, t, c1, "butterfly", rad * 1.15, int(nn * 1.3), sd, life, sp * 1.1, 1, 0.3, pk, color2=c2, flash=fl)
    elif kind == "saturn":
        fw_burst(col, nm, center, t, c1, "sphere", rad * 0.8, int(nn * 0.9), sd, life, sp, 0, 0.4, pk, flash=fl)
        fw_burst(col, nm + "r", center, t + 2, c2, "ring", rad * 1.35, nn, sd + 1, life, sp * 1.1, 1, 0.3, pk, flash=0, tilt=0.0, roll=rng.uniform(0.25, 0.55))
    elif kind == "star":
        fw_burst(col, nm, center, t, (1.0, 0.85, 0.3), "star", rad, int(nn * 1.2), sd, life, sp * 1.2, 1, 0.3, pk, flash=fl)
        fw_burst(col, nm + "c", center, t + 5, (1.0, 1.0, 0.95), "sphere", rad * 0.35, 40, sd + 1, int(life * 0.6), sp, 0, 0.2, pk * 0.8, strobe=True)
    elif kind == "spiral":
        fw_burst(col, nm, center, t, c1, "spiral", rad, int(nn * 1.2), sd, life, sp * 1.1, 1, 0.3, pk, flash=fl, color2=c2)
    elif kind == "palm":
        fw_burst(col, nm, center, t, (1.0, 0.75, 0.28), "palm", rad * 1.15, int(nn * 1.3), sd, int(life * 1.3), sp * 1.1, 2, 0.95, pk, flash=fl)
    elif kind == "crackle":
        fw_burst(col, nm, center, t, (1.0, 0.95, 0.80), "sphere", rad, nn, sd, life, sp * 0.9, 0, 0.5, pk, strobe=True, flash=fl)
        fw_burst(col, nm + "b", center, t + 2, c1, "sphere", rad * 0.5, int(nn * 0.5), sd + 1, int(life * 0.8), sp, 0, 0.35, pk, flash=0)
    elif kind == "cluster":
        # 8 heavy comets fly out, each ends in its own small burst
        fw_burst(col, nm, center, t, c1, "palm", rad * 0.9, 9 * 9, sd, 34, sp * 1.3, 2, 0.15, pk, flash=fl)
        for j in range(8):
            d = _fib_sphere(8)[j] * rad * 0.8
            cc = (cx + d[0], cy + d[1], cz + d[2] - 0.15)
            fw_burst(col, f"{nm}s{j}", cc, t + 24 + (j % 3), c2 if j % 2 else c1, "sphere", rad * 0.42, 46, sd + 10 + j, int(life * 0.7), sp * 0.9, 0, 0.5, pk, flash=0)
    elif kind == "fountain":
        fw_burst(col, nm, center, t, (1.0, 0.72, 0.28), "fountain", rad * 0.85, int(nn * 1.2), sd, 70, sp, 1, 1.5, pk * 0.8, flash=0)
        fw_burst(col, nm + "b", center, t + 10, (1.0, 0.95, 0.8), "fountain", rad * 0.65, int(nn * 0.8), sd + 1, 60, sp, 0, 1.3, pk * 0.8, flash=fl)
    timing.add_event("firework", t, dur=60)


def dusk_to_night(world, f0=940, f1=1110, cam_to=0.30, light_to=0.26):
    """The sky (and the light it casts) darkens from dusk to night just before the fireworks, so the bursts read against it."""
    bgs = sorted((n for n in world.node_tree.nodes if n.bl_idname == 'ShaderNodeBackground'), key=lambda n: n.inputs['Strength'].default_value)
    light_bg, cam_bg = bgs[0], bgs[-1]
    set_key_interp('BEZIER')
    for bg, v1 in ((cam_bg, cam_to), (light_bg, light_to)):
        sock = bg.inputs['Strength']
        v0 = sock.default_value
        for fr, v in ((1, v0), (f0, v0), (f1, v1)):
            sock.default_value = v
            sock.keyframe_insert("default_value", frame=timing.T(fr))


def pigeon_sits_down(rig, f_stand, f0, a, b, yaw0, yaw1):
    """The pigeon hops sideways from a (take-off f0) in front of the chair back and glides back and down on to the cushion at b in one movement.
    It flies SIT_FWD nearer to the table, so the tail clears the chair back and only needs a small lift; on the way back the tail sinks into
    the gap between the posts (the seat is short: there is no room to stand on it)."""
    ss = lambda x_: (lambda c_: c_ * c_ * (3 - 2 * c_))(max(0.0, min(1.0, x_)))
    yaw_m = math.pi / 2                                   # square to the chair while the wide end of the tail passes between the posts
    set_key_interp('BEZIER')
    for k in range(0, 45):
        e = ss(k / 20.0)
        pos = Vector(a).lerp(b, e) + Vector((SIT_FWD * (ss(k / 9.0) - ss((k - 17) / 9.0)), 0.0, math.sin(math.pi * e) * 0.04))
        kf_obj(rig, f0 + k, loc=tuple(pos), rot=(0, 0, yaw0 + (yaw_m - yaw0) * e + (yaw1 - yaw_m) * ss((k - 28) / 16.0)))
    # (frame, legs forward, how far down it sits 0..1, lean, wings)
    for f, leg, sit, lean, wing in ((f_stand + 1, 0.0, 0.0, 0.0, 0.0), (f0 - 4, 0.0, 0.0, 0.10, 0.04), (f0, 0.0, 0.0, 0.02, 0.30), (f0 + 9, -0.42, 0.0, 0.05, 0.42),
                                    (f0 + 16, -0.45, 0.0, 0.02, 0.42), (f0 + 21, -0.30, 0.25, 0.02, 0.34),
                                    (f0 + 29, 1.15, 1.0, 0.10, 0.14), (f0 + 40, 1.15, 1.0, 0.06, 0.06)):
        pose_pigeon_seated(rig, f, leg_angle=leg, lean=lean, wing_spread=wing, drop=PIGEON_SEAT_DROP)
        key_pigeon_root_drop(rig, f, PIGEON_SEAT_DROP * sit)
        for t in "LR":
            kf_bone(rig, f"foot.{t}", f, rot=(0.45 * sit, 0.0, 0.0))
    # the tail: rises with the take-off, sinks to the height of the gap with the landing, a small settling swing
    for f, v in ((f_stand + 1, 0.0), (f0 - 4, 0.06), (f0 + 8, TAIL_HOP), (f0 + 14, TAIL_HOP), (f0 + 26, TAIL_SEATED), (f0 + 32, TAIL_SEATED + 0.06), (f0 + 41, TAIL_SEATED)):
        kf_bone(rig, "tail_base", f, rot=(v, 0.0, 0.0))


def build_scene_06(hero_lib):
    animation.set_smooth(True)
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Xmas_Dusk", horizon_srgb=(0.50, 0.28, 0.36), zenith_srgb=(0.04, 0.06, 0.20), strength=0.55,
                            sun_tint_srgb=(1.0, 0.7, 0.5))
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, motion_blur=True, world=world, fog_density=0.0)
    dusk_to_night(world)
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
    snow = create_falling_snow_system(col_fx, "S06_Snow", seed=66, fall_speed=0.14, wind=(0.02, 0.0, 0.0), flake_radius=0.0014, density=0.6)
    # no snow under the veranda roof (roof footprint x -0.05..2.85, y -1.2..0.9, eaves ~0.62 high); the background snow stays
    shelter_snow(snow, (-0.02, -1.18, -6.0), (2.82, 0.95, 0.85))
    tx, ty = TABLE
    tz = DZ + 0.056
    for i, (nm, mx) in enumerate((("S06_Mug_Pigeon_Steam", tx - 0.042), ("S06_Mug_Capy_Steam", tx + 0.042))):
        build_mug_steam(col_fx, nm, (mx, ty - 0.010, tz + 0.048), width=0.06, height=0.12, density=9.0, seed=i + 1)
    # bonfire bowl + cat on the veranda for life
    build_fire_bowl(col_env, "S06_Fire_Bowl", (2.35, 0.40, DZ), scale=1.1)
    add_point_glow(col_cams, "S06_Fire_Light", (2.35, 0.40, DZ + 0.06), 1.6, (1.0, 0.55, 0.22), 0.02, flicker=0.35, seed=5)
    build_cat(col_env, "S06_Cat", (0.50, -0.72, DZ + 0.01), rot=math.radians(60), scale=0.8)
    for i in range(5):
        b = build_flying_bird(col_life, f"S06_Bird{i}", srgb=(0.2, 0.2, 0.28), scale=2.2)
        side = -1.0 if i % 2 else 1.0
        # they circle over the town, then (during the sky show, frames ~1560-1750) fly off far out of frame left / right, so
        # nothing is left in the corner of the frame when the greeting appears at 1830
        fly_bird(b, [(first + 40 * i, (-3.0, -3.0 + 0.5 * i, 1.8)), (900 + 30 * i, (1.5, -5.0, 2.6)),
                     (1560 + 15 * i, (1.5 + side * 2.0, -6.0 - 0.4 * i, 3.0 + 0.2 * i)),
                     (1700 + 12 * i, (1.5 + side * 26.0, -12.0 - 2.0 * i, 8.0 + 1.5 * i))], flap_hz=5.5 + 0.3 * i)

    build_sky_lanterns(col_life, random.Random(2027), first, last)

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
    # one continuous walk: along the street, up the three steps without a halt and between the tables to their own one.  The pigeon goes round
    # the table on the north side, the capybara on the south side (clear of the guests' chairs, of our table and of its own chair).
    cx_p, cx_c = PIGEON_CX, TABLE[0] + 0.105
    F_WP, F_WC = 588, 596                                 # the pigeon / the capybara stands next to its chair

    def z_walk(x, y):
        if x >= 0.25 or x < -0.26:
            return ground.z(x, y)
        z = base_ground.z(min(x, -0.16), y, default=0.0)
        for xr in (-0.16, -0.04, 0.08, 0.20):             # risers: the body is lifted during the last bit before each of them
            u = min(1.0, max(0.0, (x - (xr - 0.065)) / 0.065))
            z += (DZ - base_ground.z(-0.17, y, default=0.0)) / 4.0 * u * u * (3 - 2 * u)
        return z

    def glance(amp, w, ph):                               # they look at the stalls while they walk
        def fn(f):
            k = min(1.0, max(0.0, min((f - 100) / 40.0, (500 - f) / 50.0)))
            return amp * k * k * (3 - 2 * k) * math.sin(f / 24.0 * w + ph)
        return fn
    P.walk(91, F_WP, [(-3.6, STREET_Y + 0.20), (-2.3, STREET_Y + 0.15), (-0.9, STREET_Y + 0.15), (-0.10, STREET_Y + 0.13), (0.45, -0.13), (0.80, -0.16),
                      (1.12, -0.12), (cx_p, TABLE[1] + 0.12)], head_fn=glance(0.45, 0.9, 0.0), z_fn=z_walk)
    C.walk(91, F_WC, [(-3.65, STREET_Y - 0.10), (-2.35, STREET_Y - 0.12), (-0.9, STREET_Y - 0.12), (-0.10, STREET_Y - 0.14), (0.45, -0.28), (0.90, -0.32),
                      (1.28, -0.39), (1.53, -0.405), (cx_c, TABLE[1] - 0.13)], head_fn=glance(-0.45, 0.8, 1.0), z_fn=z_walk)
    timing.add_event("steps", 91, dur=390)
    timing.add_event("steps_wood", 481, dur=115)
    timing.add_event("cup_clink", 640, dur=20)
    # onto the chairs
    set_key_interp('BEZIER')
    seat_z = DZ + 0.049
    seat_yaw = {}                             # final yaw of each hero on the chair (held to the end: no slow 360-degree drift)
    for rig, cx, yaw, f0, y_in in ((rig_capy, cx_c, -1.45, F_WC + 2, C.yaw), (rig_pigeon, cx_p, 1.45, F_WP + 12, P.yaw)):
        a = _rig_loc_at(rig, F_WC + 1)
        kf_obj(rig, f0, loc=tuple(a), rot=(0, 0, y_in))
        dyaw = (yaw - y_in + math.pi) % (2 * math.pi) - math.pi
        seat_yaw[rig.name] = y_in + dyaw
        b = Vector((cx, TABLE[1] + 0.01, seat_z))
        if rig is rig_pigeon:
            pigeon_sits_down(rig, F_WP, f0, a, b, y_in, y_in + dyaw)
            continue
        for k in range(0, 21, 2):
            u = k / 20.0
            e = u * u * (3 - 2 * u)
            pos = Vector(a).lerp(b, e) + Vector((0, 0, math.sin(math.pi * e) * 0.04))
            kf_obj(rig, f0 + k, loc=tuple(pos), rot=(0, 0, y_in + dyaw * e))
    pose_capybara_seated(rig_capy, F_WC + 26, lean=0.04, foot_tuck=0.38)
    for f in range(637, last + 1, 14):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 + 0.05 * math.sin(sec * 1.7), 0.0, 0.35 * math.sin(sec * 0.45) - 0.1 * min(1.0, max(0.0, (f - 960) / 80.0))))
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
    from assets.props_extra import _cyl
    from assets.people import _limb
    from core.materials import get_glass_material, get_image_material
    from assets.props_shared import paint_sign_texture

    def u(m):
        return m * 0.1086

    bmk = bmesh.new()
    DZ_ = DZ
    H_C = u(0.90)
    SLAB = u(0.03)
    TOP = DZ_ + H_C
    SURF = TOP + SLAB
    BAY_Z = 0.16
    SB = SURF
    WALL_Y = 0.755
    (M_WOOD, M_TOP, M_STEEL, M_DARK, M_WHITE, M_CAKE, M_CREAM, M_CHOC, M_GOLD, M_AMBER, M_SCREEN, M_BOARD,
     M_GLASS, M_GREEN, M_PLATE, M_SACK, M_CHALK, M_WOOD2) = range(18)

    CXs, CYs = 1.80, 0.57
    DC = u(0.60)
    _box_to_bm(bmk, (CXs, CYs, DZ_ + H_C / 2), (0.90, DC, H_C), M_WOOD)
    _box_to_bm(bmk, (CXs, CYs, TOP + SLAB / 2), (0.92, DC + u(0.05), SLAB), M_TOP)
    BACK_Y = CYs + DC / 2 + u(0.05) / 2
    rxk, ryk = 1.50, 0.555
    _box_to_bm(bmk, (rxk, ryk, SURF + u(0.12) / 2), (u(0.35), u(0.25), u(0.12)), M_DARK)
    _box_to_bm(bmk, (rxk, ryk + u(0.25) / 2 - 0.0009, SURF + u(0.12) + u(0.13) / 2), (u(0.22), 0.0018, u(0.13)), M_SCREEN)
    px, py = 1.92, 0.575
    PW, PD, PH = u(0.50), u(0.30), u(0.25)
    _box_to_bm(bmk, (px, py, SURF + 0.0011), (PW, PD, 0.0022), M_WOOD2)
    _box_to_bm(bmk, (px, py, SURF + PH), (PW, PD, 0.0008), M_GLASS)
    _box_to_bm(bmk, (px, py - PD / 2, SURF + PH / 2), (PW, 0.0008, PH), M_GLASS)
    _box_to_bm(bmk, (px, py + PD / 2, SURF + PH / 2), (PW, 0.0008, PH), M_GLASS)
    _box_to_bm(bmk, (px - PW / 2, py, SURF + PH / 2), (0.0008, PD, PH), M_GLASS)
    _box_to_bm(bmk, (px + PW / 2, py, SURF + PH / 2), (0.0008, PD, PH), M_GLASS)
    for dx in (-0.0195, -0.0065, 0.0065, 0.0195):
        _box_to_bm(bmk, (px + dx, py + 0.0015, SURF + 0.0022 + 0.0027), (u(0.08), u(0.06), u(0.05)), M_CAKE)
        _box_to_bm(bmk, (px + dx, py + 0.0015, SURF + 0.0022 + 0.0054 + 0.0004), (u(0.08), u(0.06), 0.0008), M_CREAM)
    for k in range(3):
        _cyl(bmk, (px - 0.018, py - 0.006, SURF + 0.0022 + 0.0006 + k * 0.0011), 0.0038, 0.0038, 0.0011, M_CHOC, 12)
    _cyl(bmk, (2.12, 0.57, SURF + 0.0054), 0.0054, 0.0054, 0.0109, M_CHALK, 14)
    _cyl(bmk, (2.12, 0.57, SURF + 0.0100), 0.0043, 0.0043, 0.0008, M_GOLD, 12)
    _box_to_bm(bmk, (2.17, 0.545, SURF + 0.0054), (u(0.12), u(0.06), u(0.10)), M_WHITE)
    _cyl(bmk, (2.21, 0.575, SURF + 0.0006), 0.0076, 0.0076, 0.0011, M_WHITE, 16)
    for j in range(6):
        _cyl(bmk, (2.21, 0.575, SURF + 0.0011 + j * 0.0045 + 0.0049), 0.0027, 0.0043, 0.0098, M_WHITE, 14)
    MW, MH = u(0.90), u(0.60)
    _box_to_bm(bmk, (CXs, BACK_Y - 0.0018, SURF + MH / 2), (MW, 0.0018, MH), M_BOARD)

    BBX, BBY = 2.495, 0.700
    BBD = u(0.60)
    _box_to_bm(bmk, (BBX, BBY, (BAY_Z + SB - SLAB) / 2), (0.45, BBD, SB - SLAB - BAY_Z), M_WOOD)
    _box_to_bm(bmk, (BBX, BBY, SB - SLAB / 2), (0.47, BBD + u(0.05), SLAB), M_TOP)
    BAY_FRONT = BBY - BBD / 2 - u(0.05) / 2
    ex, ey = 2.36, BBY - 0.005
    _box_to_bm(bmk, (ex, ey, SB + u(0.40) / 2), (u(0.50), u(0.40), u(0.40)), M_STEEL)
    _box_to_bm(bmk, (ex, ey, SB + u(0.40) + 0.0004), (u(0.50), u(0.40), 0.0008), M_DARK)
    for gx in (ex - 0.0136, ex + 0.0136):
        _cyl(bmk, (gx, ey - u(0.40) / 2 - 0.0015, SB + 0.018), 0.0014, 0.0014, 0.003, M_DARK, 10, axis='y')
        _cyl(bmk, (gx, BAY_FRONT + 0.0027 + 0.0005, SB), 0.0027, 0.0027, 0.0054, M_WHITE, 12)
    _limb(bmk, (ex + 0.0272, ey + 0.0105, SB + 0.020), (ex + 0.0300, BAY_FRONT + 0.0028, SB + 0.0060), 0.0004, 0.0004, M_STEEL, 6)
    ux, uy = 2.60, BBY - 0.005
    UR, UH = 0.019, u(0.45)
    _cyl(bmk, (ux, uy, SB + UH / 2), UR, UR, UH, M_STEEL, 20)
    _cyl(bmk, (ux, uy, SB + UH + 0.0011), 0.0175, 0.0175, 0.0022, M_STEEL, 20)
    _sphere(bmk, (ux, uy, SB + UH + 0.0022 + 0.0027), (0.0027, 0.0027, 0.0027), M_STEEL, 1)
    _cyl(bmk, (ux, uy - UR - 0.0030, SB + 0.0150), 0.0008, 0.0008, 0.006, M_STEEL, 8, axis='y')
    _cyl(bmk, (ux, BAY_FRONT + 0.0027 + 0.0005, SB), 0.0027, 0.0027, 0.0054, M_WHITE, 12)
    _cyl(bmk, (2.52, 0.715, SB + 0.0109), 0.0054, 0.0054, 0.0217, M_CHOC, 12)
    _cyl(bmk, (2.52, 0.715, SB + 0.0223), 0.0059, 0.0059, 0.0011, M_GOLD, 12)
    _cyl(bmk, (2.675, 0.685, SB + 0.0065), 0.0027, 0.0027, 0.013, M_AMBER, 10)
    _cyl(bmk, (2.700, 0.725, SB + 0.0065), 0.0027, 0.0027, 0.013, M_GREEN, 10)

    SH_Z = SB + u(0.50)
    _box_to_bm(bmk, (2.50, 0.7275, SH_Z), (0.49, 0.016, 0.0033), M_WOOD2)
    for bx in (2.28, 2.72):
        _box_to_bm(bmk, (bx, 0.7275, SH_Z - 0.0054), (0.0022, 0.012, 0.0054), M_WOOD2)
    for x_ in (2.31, 2.35, 2.39, 2.43, 2.47):
        for j in range(3):
            _cyl(bmk, (x_, 0.7275, SH_Z + 0.00165 + j * 0.0045 + 0.0049), 0.0027, 0.0043, 0.0098, M_WHITE, 12)
    for j in range(3):
        _cyl(bmk, (2.62, 0.7275, SH_Z + 0.00165 + j * 0.0022 + 0.0011), 0.0136, 0.0136, 0.0022, M_PLATE, 16)
    for x_ in (2.56, 2.65):
        _cyl(bmk, (x_, 0.7275, SH_Z + 0.00165 + 0.0065), 0.0027, 0.0027, 0.013, M_GREEN, 10)

    tx_, ty_ = 2.52, 0.47
    TTOP = DZ_ + u(0.85)
    _box_to_bm(bmk, (tx_, ty_, TTOP - 0.0017), (u(0.60), u(0.40), 0.0033), M_TOP)
    for lx_ in (tx_ - u(0.27), tx_ + u(0.27)):
        for ly_ in (ty_ - u(0.17), ty_ + u(0.17)):
            _box_to_bm(bmk, (lx_, ly_, (DZ_ + TTOP) / 2 - 0.0016), (0.0054, 0.0054, TTOP - DZ_ - 0.0033), M_WOOD2)
    _cyl(bmk, (tx_ - 0.0190, ty_ + 0.0030, TTOP + 0.0054), 0.0136, 0.0120, 0.0109, M_WHITE, 16)
    _cyl(bmk, (tx_ + 0.0190, ty_ - 0.0050, TTOP + 0.0004), 0.0109, 0.0109, 0.0008, M_PLATE, 14)
    _box_to_bm(bmk, (tx_ + 0.0200, ty_ + 0.0100, TTOP + 0.0109), (u(0.20), u(0.15), u(0.20)), M_SACK)

    for sx, sy_ in ((1.30, 0.52), (2.735, 0.72)):
        _box_to_bm(bmk, (sx, sy_, DZ_ + 0.15), (0.0054, 0.0054, 0.30), M_WOOD2)
    _box_to_bm(bmk, (2.00, 0.61, DZ_ + 0.302), (1.45, 0.22, 0.0027), M_WOOD2)

    cafe_k = _finish(col_env, bmk, "Cafe_Kitchen", [
        get_wood_material("Mat_Counter_Wood", (0.36, 0.22, 0.12), (0.54, 0.35, 0.20)),
        get_matte_material("Mat_Counter_Top", (0.92, 0.90, 0.86), rough=0.5),
        get_matte_material("Mat_Espresso", (0.55, 0.57, 0.60), rough=0.3, metallic=0.8),
        get_matte_material("Mat_Machine_Dark", (0.10, 0.10, 0.11), rough=0.4),
        get_matte_material("Mat_Cup_White", (0.95, 0.95, 0.95), rough=0.4),
        get_matte_material("Mat_Cake", (0.85, 0.55, 0.40), rough=0.7),
        get_matte_material("Mat_Cream", (0.97, 0.95, 0.90), rough=0.5),
        get_matte_material("Mat_Choc", (0.33, 0.17, 0.08), rough=0.6),
        get_matte_material("Mat_Gold", (0.85, 0.62, 0.18), rough=0.3, metallic=0.9),
        get_matte_material("Mat_Syrup_Amber", (0.80, 0.42, 0.10), rough=0.2, coat=0.5),
        get_emissive_material("Mat_POS_Screen", (0.55, 0.80, 1.0), strength=2.0),
        get_matte_material("Mat_MenuBoard", (0.05, 0.12, 0.08), rough=0.9),
        get_glass_material("Mat_Vitrine_Glass", (0.80, 0.90, 0.96), rough=0.04, trans=0.9, alpha=0.18),
        get_matte_material("Mat_Syrup_Green", (0.14, 0.50, 0.22), rough=0.2, coat=0.5),
        get_matte_material("Mat_Plate", (0.96, 0.96, 0.94), rough=0.4),
        get_matte_material("Mat_Flour_Sack", (0.92, 0.90, 0.85), rough=0.9),
        get_matte_material("Mat_Glass_Jar", (0.85, 0.88, 0.90), rough=0.2),
        get_wood_material("Mat_Shelf_Wood", (0.30, 0.18, 0.10), (0.48, 0.30, 0.18)),
    ], loc=(0.0, 0.0, 0.0))

    menu_img = paint_sign_texture("Tex_Menu_Cafe", (0.05, 0.12, 0.08), (0.95, 0.95, 0.90),
                                  ["COCOA 3", "COFFEE 2", "CAKE 4"], scale_px=6, extra=True)
    bs = bmesh.new()
    uvl = bs.loops.layers.uv.verify()
    mw, mh = MW / 2 - 0.002, MH / 2 - 0.002
    vs = [bs.verts.new(p_) for p_ in ((-mw, 0, 0), (mw, 0, 0), (mw, 0, 2 * mh), (-mw, 0, 2 * mh))]
    fm = bs.faces.new(vs)
    for li, uvv in zip(fm.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        li[uvl].uv = uvv
    _finish(col_env, bs, "Cafe_Menu_Text", [get_image_material("Mat_Menu_Text", menu_img, rough=0.5, emit_strength=0.5)],
            loc=(CXs, BACK_Y - 0.0018 - 0.0012, SURF + 0.002))

    bar = random_person(col_life, "Barista", rng, pose="stand", scale=1.0)
    bar["root"].location = (2.49, 0.60, BAY_Z)
    bar["root"].rotation_euler = (0, 0, math.pi)
    for f in range(first, last + 1, 30):
        sec = f / 24.0
        kf_obj(bar["arm_L"], f, rot=(-0.7 + 0.3 * math.sin(sec * 1.1), 0, 0.1))
        kf_obj(bar["arm_R"], f, rot=(-0.6 - 0.3 * math.sin(sec * 1.3), 0, -0.1))
    add_point_glow(col_env, "Cafe_Counter_Glow", (CXs, 0.56, DZ_ + 0.25), 1.6, (1.0, 0.72, 0.40), 0.04)

    # ------------------------------------------------------------------ fireworks
    # a long show that grows: opening salvos (1010+), a build-up with simultaneous pairs (1560+) and a dense finale (1760-1990)
    # with big multi-layer bursts and three grand salvos (1826 / 1905 / 1962).  Variety: see FW_KINDS / fw_show.
    frng = np.random.default_rng(66)
    deck = []

    def draw_kind():
        if not deck:
            deck.extend(frng.permutation(FW_KINDS).tolist())
        return deck.pop()

    def pick_center(kind, I, t_=0):
        cy = float(frng.uniform(-15.0, -9.0))
        dist = -cy + 0.5
        cx = 1.0 + float(frng.uniform(-0.75, 0.75)) * dist * 0.85
        cz = float(frng.uniform(2.4, 4.8 + 2.0 * I))
        if t_ >= 1770 and kind != "fountain":
            # the greeting is on screen from 1830: keep the bursts out of the frame area behind the text - low band under it or far to the sides
            if frng.random() < 0.55:
                cz = float(frng.uniform(0.4, 2.9))
            else:
                side = 1.0 if frng.random() < 0.5 else -1.0
                cx = 1.5 + side * (0.62 * (-cy + 2.0) + float(frng.uniform(1.5, 3.0)))
                cz = float(frng.uniform(2.0, 6.5))
        if kind == "fountain":                       # ground fountains from the town roofs
            cz = float(frng.uniform(-1.7, -1.0))
        return (cx, cy, cz)

    n_fw = 0
    t = 1012
    while t < last - 12:
        I = float(np.clip((t - 1500) / 490.0, 0.0, 1.0))
        kind = draw_kind()
        fw_show(col_fx, frng, n_fw, t, kind, pick_center(kind, I, t), I, big=(I > 0.55 and n_fw % 3 == 0), rad_cap=(2.1 if t >= 1770 else None))
        n_fw += 1
        if t >= 1560 and frng.random() < (0.45 + 0.4 * I):          # a second burst almost together with the first
            kind2 = draw_kind()
            fw_show(col_fx, frng, n_fw, t + int(frng.integers(2, 7)), kind2, pick_center(kind2, I, t), I, big=(I > 0.55), rad_cap=(2.1 if t >= 1770 else None))
            n_fw += 1
        gap = frng.uniform(24, 46) if t < 1560 else (frng.uniform(14, 28) if t < 1760 else frng.uniform(5, 12))
        t += max(4, int(gap))
    for ts in (1826, 1905, 1962):                                   # grand salvos: 9 big bursts around / under the greeting
        for j in range(9):
            kind = draw_kind()
            ctr = pick_center(kind, 1.0, 1800)
            fw_show(col_fx, frng, n_fw, ts + int(frng.integers(0, 14)), kind, ctr, 1.0, big=True, rad_cap=2.1)
            n_fw += 1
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
    for fr, v in ((F_T - 1, 0.0), (F_T + 40, 9.0), (F_T + 90, 5.0), (last, 6.0)):
        em.inputs['Strength'].default_value = v
        em.inputs['Strength'].keyframe_insert("default_value", frame=timing.T(fr))
    add_point_glow(col_cams, "Greeting_Glow", (1.5, -6.0, 4.6), 600.0, (1.0, 0.75, 0.35), 0.3)
    # gold sprays around the greeting, renewed every ~1.2 s until the end
    for k, (ox, oz) in enumerate(((-2.4, 0.4), (2.4, 0.5), (0.0, 1.0), (-1.4, -0.7), (1.4, -0.7))):
        fw_burst(col_fx, f"FWT_{k}", (1.5 + ox, -7.2, 4.6 + oz), F_T + 4 + k * 9, (1.0, 0.8, 0.35), "sphere", 0.9, 110, 200 + k, 100, 0.03, 1, 0.9, 20.0, flash=0)
    for k in range(7):
        ox, oz = ((-2.8, 0.1), (2.8, 0.2), (-1.6, 1.0), (1.7, 1.0), (0.0, -1.0), (-3.2, -0.8), (3.2, -0.7))[k]
        fw_burst(col_fx, f"FWT2_{k}", (1.5 + ox, -7.3, 4.6 + oz), F_T + 70 + k * 14, (1.0, 0.85, 0.45) if k % 2 else (1.0, 0.6, 0.25), "sphere", 1.0, 120, 300 + k, 90, 0.03, 2, 1.0, 22.0, flash=0)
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
    for rig in (rig_pigeon, rig_capy):
        soften_rig(rig, last)
    return scene
