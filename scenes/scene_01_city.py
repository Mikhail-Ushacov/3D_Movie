import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_constraint, add_cam_marker, create_tracked_camera, set_key_interp, yaw_for_neg_y, flush_interp,
)
from core.materials import (
    get_snow_material, get_asphalt_material, get_matte_material, get_emissive_material,
    get_image_material, get_mountain_material,
)
from core.animation import (
    animate_pigeon_walk, animate_capybara_walk, animate_pigeon_idle, animate_capybara_idle,
    animate_camera_sequence, pose_pigeon_seated, pose_capybara_seated,
)
from core.fx import create_falling_snow_system, create_steam_volume_box
from core.terrain import GroundSampler, snow_drift, heightfield, mountain_range, fbm
from core import timing
from assets.props_shared import (
    build_billboard, build_chinese_lantern, build_garland_string, build_beijing_taxi,
    build_street_lamp, build_snow_bench, paint_sign_texture, _box_to_bm,
)
from assets.people import build_person, animate_driver, random_person, animate_person_walk
from core.continuity import TAXI_SCALE, door_closeup
from core.camera import add_shot
from assets.props_extra import (
    _cyl, _finish,
    build_car, drive_vehicle, build_snowman, build_trash_bin, build_planter_spruce,
    build_flying_bird, fly_bird, animate_sway, add_point_glow, build_backdrop_row,
)

SCENE = "01_China_Street"
ROAD_HW = 0.95            # road half width: parking lane + 2 lanes per direction + parking lane
WALK_X1 = 1.47            # outer edge of the sidewalks (shop fronts)
STREET_Y0, STREET_Y1 = -9.0, 13.0
LANE_S = (-0.16, -0.47)   # southbound lanes (inner, outer)   - cars drive on the right, facing -Y
LANE_N = (0.16, 0.47)     # northbound lanes
PARK_X = 0.79             # centre of the parking lanes (x = +-PARK_X)
SHIFT = 0.55              # how far everything on the pavements moved outwards when the road was widened
PERSON_SCALE = 1.0        # people use build_person's own HUMAN_SCALE


def W(x):
    """Old pavement x (road half-width 0.40) -> new x (road half-width 0.95)."""
    return x + SHIFT * (1 if x > 0 else -1) if abs(x) >= 0.38 else x


# taxi: where it stops (root origin) and its parking pose (right-hand door towards the left pavement)
TAXI_STOP = (-0.78, -0.35, 0.0)


def _build_ground(col):
    """Road, curbs, snow-covered sidewalks.  Returns (GroundSampler, snow-surface objects)."""
    L = STREET_Y1 - STREET_Y0
    yc = (STREET_Y0 + STREET_Y1) / 2
    bm = bmesh.new()
    _box_to_bm(bm, (0.0, yc, -0.010), (ROAD_HW * 2, L, 0.020), 0)                 # road (top z=0)
    for s in (-1, 1):
        _box_to_bm(bm, (s * (ROAD_HW + WALK_X1) / 2, yc, 0.0075), (WALK_X1 - ROAD_HW, L, 0.0300), 1)  # sidewalk (top 0.0225)
    _box_to_bm(bm, (0.0, STREET_Y0 - 8.0, -0.03), (60.0, 16.0, 0.02), 2)          # far snowfield beyond street ends
    _box_to_bm(bm, (0.0, STREET_Y1 + 8.0, -0.03), (60.0, 16.0, 0.02), 2)
    _box_to_bm(bm, (-(WALK_X1 + 14.0), yc, -0.03), (28.0, L + 0.5, 0.02), 2)     # snowy hills / blocks beside the street
    _box_to_bm(bm, ((WALK_X1 + 14.0), yc, -0.03), (28.0, L + 0.5, 0.02), 2)
    for s in (-1, 1):                                                              # plinth under the shop row (no gaps / floating)
        _box_to_bm(bm, (s * (WALK_X1 + 0.42), yc, 0.0075), (0.84, L, 0.0300), 1)
    base, _ = finalize_mesh(bm, "City_Ground_Mesh", "City_Ground", col, smooth=False)
    bm.free()
    base.data.materials.append(get_asphalt_material())
    base.data.materials.append(get_matte_material("Mat_Sidewalk_Stone", (0.36, 0.37, 0.40), rough=0.86))
    base.data.materials.append(get_snow_material())

    snow = get_snow_material()
    surfaces = []
    for s, nm in ((-1, "L"), (1, "R")):
        x0, x1 = (ROAD_HW + 0.012, WALK_X1) if s > 0 else (-WALK_X1, -(ROAD_HW + 0.012))

        def h(X, Y, s=s):
            n = fbm(*X.shape[::-1], seed=7 + s, octaves=4, base=4)
            fade = np_clip((np_abs(X) - ROAD_HW) / 0.05)
            return 0.0225 + 0.004 + 0.007 * (0.5 + 0.5 * n) * (0.4 + 0.6 * fade)
        surf = heightfield(col, f"City_Sidewalk_Snow_{nm}", x0, x1, STREET_Y0, STREET_Y1, 14, 560, h, snow)
        surfaces.append(surf)
    # thin patchy snow on the asphalt edges (sampled as ground too)
    ground = GroundSampler([base] + surfaces)
    return ground, base, surfaces


def np_clip(a):
    import numpy as np
    return np.clip(a, 0.0, 1.0)


def np_abs(a):
    import numpy as np
    return np.abs(a)


def _build_snowbanks(col, ground):
    rng = random.Random(4)
    snow = get_snow_material()
    objs = []
    # banks hugging both curbs, different spacing / size on each side (no mirrored rows!)
    y = STREET_Y0 + 0.2
    i = 0
    while y < STREET_Y1 - 0.2:
        ln = rng.uniform(0.35, 0.85)
        side = -1 if i % 3 else 1
        if rng.random() < 0.75:
            x = side * (ROAD_HW - 0.028 - rng.uniform(0.0, 0.012))
            objs.append(snow_drift(col, f"Bank_{i}", (x, y + ln / 2), ln, rng.uniform(0.035, 0.06), rng.uniform(0.02, 0.04),
                                   ground_z=0.0, rot=math.pi / 2 + rng.uniform(-0.06, 0.06), seed=i + 3, material=snow, ground=ground))
        y += ln * rng.uniform(0.7, 1.1)
        i += 1
    # plow ridge down the middle of the road, broken up by gaps
    for k in range(21):
        yy = -8.4 + k * 1.0 + rng.uniform(-0.2, 0.2)
        objs.append(snow_drift(col, f"Ridge_{k}", (0.012 * (1 if k % 2 else -1), yy), rng.uniform(0.3, 0.5), 0.05, 0.016,
                               rot=math.pi / 2, seed=40 + k, material=snow, ground=ground))
    return objs


def _build_shops(col, ground):
    shop_specs = [
        (-1, -1.65, 0.50, 0.30, 0.50, (0.72, 0.26, 0.20), (0.18, 0.20, 0.25), ["TEA", "HOUSE"], (0.88, 0.14, 0.10)),
        (-1, -0.95, 0.54, 0.32, 0.58, (0.24, 0.44, 0.58), (0.22, 0.16, 0.14), ["BAKERY", "COZY"], (0.92, 0.58, 0.16)),
        (-1, -0.28, 0.46, 0.30, 0.52, (0.82, 0.62, 0.28), (0.16, 0.18, 0.22), ["GIFTS", "CHINA"], (0.16, 0.52, 0.64)),
        (-1, 0.42, 0.56, 0.32, 0.62, (0.44, 0.24, 0.34), (0.18, 0.20, 0.24), ["SILK", "SHOP"], (0.75, 0.18, 0.26)),
        (-1, 1.15, 0.50, 0.30, 0.54, (0.30, 0.50, 0.40), (0.18, 0.20, 0.24), ["DUMPLING", "BAR"], (0.85, 0.30, 0.12)),
        (-1, 1.85, 0.58, 0.32, 0.60, (0.64, 0.30, 0.22), (0.16, 0.18, 0.22), ["HOT", "POT"], (0.95, 0.20, 0.10)),
        (-1, 2.60, 0.52, 0.30, 0.50, (0.35, 0.42, 0.60), (0.20, 0.18, 0.22), ["TEA", "SHOP"], (0.90, 0.60, 0.20)),
        (1, -1.60, 0.54, 0.30, 0.56, (0.26, 0.52, 0.42), (0.18, 0.20, 0.24), ["NOODLE", "BAR"], (0.85, 0.20, 0.12)),
        (1, -0.85, 0.52, 0.32, 0.50, (0.76, 0.42, 0.20), (0.20, 0.18, 0.22), ["BOOK", "CAFE"], (0.22, 0.44, 0.66)),
        (1, -0.12, 0.56, 0.30, 0.62, (0.64, 0.18, 0.18), (0.16, 0.18, 0.22), ["LANTERN", "ART"], (0.86, 0.60, 0.14)),
        (1, 0.62, 0.50, 0.32, 0.54, (0.32, 0.38, 0.56), (0.18, 0.20, 0.24), ["WINTER", "WEAR"], (0.18, 0.58, 0.48)),
        (1, 1.35, 0.56, 0.30, 0.58, (0.55, 0.36, 0.18), (0.18, 0.20, 0.22), ["SOUP", "KITCHEN"], (0.80, 0.25, 0.20)),
        (1, 2.10, 0.50, 0.30, 0.52, (0.50, 0.20, 0.36), (0.18, 0.20, 0.24), ["TOY", "HOUSE"], (0.25, 0.55, 0.70)),
        (1, 2.85, 0.54, 0.32, 0.60, (0.30, 0.46, 0.34), (0.16, 0.18, 0.22), ["SWEETS"], (0.90, 0.35, 0.50)),
    ]
    rng_x = random.Random(91)
    pal = [(0.72, 0.26, 0.20), (0.24, 0.44, 0.58), (0.82, 0.62, 0.28), (0.44, 0.24, 0.34), (0.30, 0.50, 0.40),
           (0.64, 0.30, 0.22), (0.35, 0.42, 0.60), (0.26, 0.52, 0.42), (0.76, 0.42, 0.20), (0.55, 0.36, 0.18)]
    words = [["NOODLE", "HOUSE"], ["TEA", "ROOM"], ["JADE", "SHOP"], ["DIM", "SUM"], ["KITE", "STORE"], ["TOYS"], ["HERBS"],
             ["INN"], ["FLOWERS"], ["CANDY"], ["BOOKS"], ["LAMPS"], ["TAILOR"], ["CAKES"], ["FISH", "GRILL"]]
    scols = [(0.88, 0.14, 0.10), (0.92, 0.58, 0.16), (0.16, 0.52, 0.64), (0.75, 0.18, 0.26), (0.85, 0.30, 0.12), (0.25, 0.55, 0.70)]
    for side in (-1, 1):
        for rng_dir, y_start, y_end in ((1, 3.55 + (0.0 if side < 0 else 0.15), STREET_Y1 - 0.3),
                                        (-1, -2.45 - (0.0 if side < 0 else 0.1), STREET_Y0 + 0.3)):
            yy = y_start
            while (yy < y_end) if rng_dir > 0 else (yy > y_end):
                w = rng_x.uniform(0.46, 0.62)
                shop_specs.append((side, yy, w, rng_x.uniform(0.28, 0.34), rng_x.uniform(0.48, 0.74), rng_x.choice(pal),
                                   (0.18, 0.20, 0.25), rng_x.choice(words), rng_x.choice(scols)))
                yy += rng_dir * (w + 0.08)
    n_base = 15
    shops = []
    for idx, (side, sy, w, d, h, wcol, rcol, slines, scol) in enumerate(shop_specs):
        bm_s = bmesh.new()
        uv_layer = bm_s.loops.layers.uv.verify()
        _box_to_bm(bm_s, (0.0, 0.0, h * 0.5), (w, d, h), mat_idx=0)
        _box_to_bm(bm_s, (0.0, -0.015, h + 0.022), (w + 0.05, d + 0.06, 0.04), mat_idx=1)        # eaves
        _box_to_bm(bm_s, (0.0, -0.015, h + 0.050), (w + 0.04, d + 0.05, 0.026), mat_idx=4)        # roof snow
        _box_to_bm(bm_s, (0.0, -d * 0.5 - 0.004, h * 0.30), (w * 0.74, 0.010, h * 0.40), mat_idx=2)  # glowing window
        _box_to_bm(bm_s, (0.0, -d * 0.5 - 0.008, h * 0.085), (w * 0.78, 0.012, 0.016), mat_idx=3)
        # upper-floor lit window pair
        for wx in (-w * 0.24, w * 0.24):
            _box_to_bm(bm_s, (wx, -d * 0.5 - 0.004, h * 0.72), (w * 0.22, 0.010, h * 0.17), mat_idx=2)
        # awning
        _box_to_bm(bm_s, (0.0, -d * 0.5 - 0.035, h * 0.55), (w * 0.84, 0.07, 0.012), mat_idx=3)
        sw_sign, sh_sign = w * 0.30, 0.036
        sz, sy_p = h * 0.89, -d * 0.5 - 0.012
        vs = [bm_s.verts.new(p) for p in ((-sw_sign, sy_p, sz - sh_sign), (sw_sign, sy_p, sz - sh_sign),
                                          (sw_sign, sy_p, sz + sh_sign), (-sw_sign, sy_p, sz + sh_sign))]
        f_sgn = bm_s.faces.new(vs)
        f_sgn.material_index = 5
        for li, uvv in zip(f_sgn.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            li[uv_layer].uv = uvv
        # chimney
        _box_to_bm(bm_s, (w * 0.28, d * 0.22, h + 0.08), (0.04, 0.04, 0.09), mat_idx=0)
        _box_to_bm(bm_s, (w * 0.28, d * 0.22, h + 0.130), (0.05, 0.05, 0.012), mat_idx=4)
        cx = side * (WALK_X1 + d / 2)
        sobj, _ = finalize_mesh(bm_s, f"City_Shop_{idx}_Mesh", f"City_Shop_{idx}", col, smooth=False)
        bm_s.free()
        gz = ground.z(side * (WALK_X1 - 0.02), sy, default=0.0225)
        sobj.location = (cx, sy, gz - 0.002)
        sobj.rotation_euler = (0.0, 0.0, side * (-math.pi * 0.5) if side > 0 else math.pi * 0.5)
        simg = paint_sign_texture(f"Tex_ShopSign_{idx}", scol, (0.98, 0.95, 0.85), slines, scale_px=6)
        ck = "%d_%d_%d" % tuple(int(c * 100) for c in wcol)
        sobj.data.materials.append(get_matte_material(f"Mat_ShopWall_{ck}", wcol, rough=0.82))
        sobj.data.materials.append(get_matte_material(f"Mat_ShopRoof_{ck}", rcol, rough=0.72))
        sobj.data.materials.append(get_emissive_material("Mat_ShopWin", (1.0, 0.80, 0.45), strength=1.9))
        sobj.data.materials.append(get_matte_material(f"Mat_ShopTrim_{ck}", tuple(c * 0.7 for c in wcol), rough=0.7))
        sobj.data.materials.append(get_snow_material())
        sobj.data.materials.append(get_image_material(f"Mat_ShopSign_{idx}", simg, rough=0.4, emit_strength=1.4))
        shops.append((sobj, side, sy, h))
        # warm glow spilling onto the snow (every shop of the main street, every 3rd of the extension)
        if idx < n_base or idx % 3 == 0:
            add_point_glow(col, f"City_ShopGlow_{idx}", (side * (WALK_X1 - 0.07), sy, 0.12), 0.9, (1.0, 0.7, 0.38), 0.03,
                           flicker=0.06 if idx < n_base else 0.0, seed=idx)
    return shops


def _build_dressing(col, ground):
    out = {}
    # ---- overhead garlands + lanterns: gaps left at y=1.5..2.2 for the opening crane shot
    lantern_colors = [(0.95, 0.10, 0.08), (0.98, 0.62, 0.10), (0.16, 0.72, 0.78), (0.92, 0.22, 0.48)]
    lanterns = []
    for row_i, ly in enumerate((-1.30, -0.62, 0.02, 0.70, 2.40)):
        build_garland_string(col, f"City_Garland_{row_i}", (-(WALK_X1 - 0.01), ly, 0.66), (WALK_X1 - 0.01, ly, 0.66), sag=0.08, n_bulbs=26)
        for lx_i, lx in enumerate((-1.06, -0.54, 0.0, 0.54, 1.06)):
            sag = 0.08 * (1.0 - (lx / (WALK_X1 - 0.01)) ** 2)
            lcol = lantern_colors[(row_i + lx_i) % len(lantern_colors)]
            lan = build_chinese_lantern(col, f"City_Lantern_{row_i}_{lx_i}", (lx, ly, 0.595 - sag), color_srgb=lcol, scale=1.05)
            animate_sway(lan, amp_deg=2.4, period_s=3.5 + 0.3 * lx_i, phase=row_i * 1.3 + lx_i, axis=0)
            lanterns.append(lan)
    ext_rows = [round(3.4 + 0.95 * k, 2) for k in range(10)] + [round(-2.0 - 0.95 * k, 2) for k in range(8)]
    for row_i, ly in enumerate(ext_rows):
        build_garland_string(col, f"City_GarlandX_{row_i}", (-(WALK_X1 - 0.01), ly, 0.66), (WALK_X1 - 0.01, ly, 0.66), sag=0.08, n_bulbs=18)
        for lx_i, lx in enumerate((-0.8, 0.0, 0.8)):
            sag = 0.08 * (1.0 - (lx / (WALK_X1 - 0.01)) ** 2)
            lan = build_chinese_lantern(col, f"City_LanternX_{row_i}_{lx_i}", (lx, ly, 0.595 - sag),
                                        color_srgb=lantern_colors[(row_i + lx_i) % 4], scale=1.05)
            animate_sway(lan, amp_deg=2.2, period_s=3.5 + 0.3 * lx_i, phase=row_i * 1.1 + lx_i, axis=0, step=12)
    for i, ly in enumerate([3.4 + 1.9 * k for k in range(5)] + [-2.2 - 1.9 * k for k in range(4)]):
        for sx in (-(ROAD_HW + 0.07), ROAD_HW + 0.07):
            lgz = ground.z(sx, ly, default=0.0225)
            build_street_lamp(col, f"Street_LampX_{i}_{int(sx > 0)}", (sx, ly, lgz))
            if i % 2 == 0:
                add_point_glow(col, f"Lamp_GlowX_{i}_{int(sx > 0)}", (sx, ly, lgz + 0.365), 1.4, (1.0, 0.8, 0.5), 0.02)
    # ---- street lamps with real glow
    for i, (lx, ly) in enumerate(((-1.02, -1.75), (-1.02, 2.60), (1.02, -1.05), (1.02, 0.30), (1.02, 1.65), (1.02, 2.9))):
        gz = ground.z(lx, ly, default=0.0225)
        build_street_lamp(col, f"Street_Lamp_{i}", (lx, ly, gz))
        add_point_glow(col, f"Lamp_Glow_{i}", (lx, ly, gz + 0.365), 1.6, (1.0, 0.8, 0.5), 0.02, flicker=0.05, seed=20 + i)
    gz = ground.z(-1.29, 0.95)
    build_snow_bench(col, "Sidewalk_Bench", (-1.29, 0.95, gz), rot_z=math.pi * 0.5)
    # ---- ski-trip billboard on the left pavement (poster faces +Y, towards the heroes)
    bgz = ground.z(-1.17, -1.08)
    build_billboard(col, location=(-1.17, -1.08, bgz), rot_z=math.pi)
    # ---- little things: snowmen, bins, planters
    build_snowman(col, "Snowman_1", (1.17, -0.50, ground.z(1.17, -0.50)), rot=0.5, scale=1.9)
    build_snowman(col, "Snowman_Kid", (1.25, -0.38, ground.z(1.25, -0.38)), rot=0.2, scale=1.2)
    for i, (bx, by) in enumerate(((-1.37, -0.12), (1.35, 0.98), (-1.35, 1.55), (1.35, -1.30))):
        build_trash_bin(col, f"Bin_{i}", (bx, by, ground.z(bx, by)), rot=i)
    for i, (px, py) in enumerate(((-1.39, 0.28), (1.39, 0.52), (-1.39, -1.52), (1.39, 2.46))):
        build_planter_spruce(col, f"Planter_{i}", (px, py, ground.z(px, py)), height=0.22)
    return lanterns


def _row_across(col, name, y, facing, x0=-5.0, x1=5.0, heights=(1.0, 1.7), seed=1):
    """Row of tall buildings closing the street at one end (built along +Y then rotated onto the X axis)."""
    parent = bpy.data.objects.new(name + "_Root", None)
    col.objects.link(parent)
    parent.location = (0.0, y, 0.0)
    parent.rotation_euler = (0.0, 0.0, math.radians(90.0 * facing))
    for k, o in enumerate(build_backdrop_row(col, name, x0, -8.0, 8.0, side=1, heights=heights, seed=seed, depth=0.8)):
        o.parent = parent
        o.location = (0.0, o.location.y, 0.0)
    parent.location = (0.0, y, 0.0)
    return parent


def _build_backdrop(col):
    snow = get_snow_material()
    build_backdrop_row(col, "BD_L", -(WALK_X1 + 0.58), STREET_Y0 - 0.2, STREET_Y1 + 0.5, side=-1, heights=(0.95, 1.45), seed=2)
    build_backdrop_row(col, "BD_R", WALK_X1 + 0.58, STREET_Y0 - 0.2, STREET_Y1 + 0.5, side=1, heights=(0.9, 1.5), seed=3)
    # second, taller rank of city blocks behind the first
    build_backdrop_row(col, "BD_L2", -(WALK_X1 + 1.6), STREET_Y0 - 0.2, STREET_Y1 + 0.5, side=-1, heights=(1.5, 2.4), seed=12)
    build_backdrop_row(col, "BD_R2", WALK_X1 + 1.6, STREET_Y0 - 0.2, STREET_Y1 + 0.5, side=1, heights=(1.4, 2.6), seed=13)
    _row_across(col, "BD_END_A", STREET_Y1 + 1.0, 1, heights=(1.0, 1.9), seed=21)     # facade faces -Y (toward the street)
    _row_across(col, "BD_END_B", STREET_Y0 - 1.0, -1, heights=(1.0, 1.9), seed=22)    # facade faces +Y
    mat = get_mountain_material()
    mountain_range(col, "Mountains_Far", -30.0, 30.0, STREET_Y0 - 2.5, 9.0, 5.0, seed=3, material=mat, nx=140, ny=36)
    mountain_range(col, "Mountains_Near", -14.0, 14.0, STREET_Y0 - 1.6, 4.0, 2.0, seed=9, material=mat, nx=100, ny=26)
    mountain_range(col, "Mountains_Far_N", -30.0, 30.0, STREET_Y1 + 2.5, -9.0, 5.0, seed=5, material=mat, nx=140, ny=36)
    mountain_range(col, "Mountains_Side_W", STREET_Y0 - 6.0, STREET_Y1 + 6.0, -5.5, 8.0, 4.5, seed=14, material=mat, nx=160, ny=30, axis='y')
    mountain_range(col, "Mountains_Side_E", STREET_Y0 - 6.0, STREET_Y1 + 6.0, 5.5, -8.0, 4.5, seed=15, material=mat, nx=160, ny=30, axis='y')


def _taxi_waypoints():
    lane = LANE_S[1]
    return [(250, (lane, 12.4, 0.0)), (340, (lane, 9.0, 0.0)), (430, (lane, 3.5, 0.0)), (540, (lane - 0.03, 1.55, 0.0)),
            (640, (TAXI_STOP[0] + 0.06, 0.10, 0.0)), (692, TAXI_STOP)]


def build_scene_01(hero_lib):
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Early_Morning_China", horizon_srgb=(0.98, 0.72, 0.60),
                            zenith_srgb=(0.20, 0.30, 0.55), strength=1.15, sun_tint_srgb=(1.00, 0.78, 0.55))
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, world=world, fog_density=0.0)

    col_env = make_collection("01_Environment", scene.collection)
    col_chars = make_collection("02_Heroes", scene.collection)
    col_cams = make_collection("03_Cameras_Lights", scene.collection)
    col_fx = make_collection("04_Snow_FX", scene.collection)
    col_life = make_collection("05_Life", scene.collection)

    ground, base, surfaces = _build_ground(col_env)
    _build_snowbanks(col_env, ground)
    _build_shops(col_env, ground)
    _build_dressing(col_env, ground)
    _build_backdrop(col_env)

    # chimney smoke + steaming manhole (shops moved out with the wider road)
    cx_shop = WALK_X1 + 0.15
    for i, (sx, sy, h) in enumerate(((-cx_shop, 0.42, 0.62), (cx_shop, 1.35, 0.58), (cx_shop, -0.12, 0.62))):
        create_steam_volume_box(col_fx, f"S01_Chimney_Smoke_{i}", (sx + (0.04 if sx > 0 else -0.04), sy, h + 0.28), (0.16, 0.16, 0.34),
                                density=1.4, rise_speed=0.05)
    create_steam_volume_box(col_fx, "S01_Road_Steam", (0.0, -0.95, 0.09), (0.16, 0.16, 0.18), density=2.0, rise_speed=0.08)

    create_falling_snow_system(col_fx, "S01_Snow", seed=11, fall_speed=0.20, wind=(0.025, 0.0, 0.0), density=0.5)

    # ---------------- lighting ----------------
    sun_data = bpy.data.lights.new("S01_Morning_Sun", type='SUN')
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.80, 0.62)
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("S01_Morning_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(72.0), math.radians(12.0), math.radians(-70.0))
    col_cams.objects.link(sun_obj)
    sky_fill = bpy.data.lights.new("S01_Sky_Fill", type='AREA')
    sky_fill.energy = 140.0
    sky_fill.size = 3.4
    sky_fill.color = (0.70, 0.82, 1.0)
    fo = bpy.data.objects.new("S01_Sky_Fill", sky_fill)
    fo.location = (0.0, 0.2, 2.4)
    col_cams.objects.link(fo)

    # ---------------- heroes (their feet rest on the snow surface via the ground sampler) --------------
    pigeon_pos = (-1.17, -0.46, 0.0)
    capy_pos = (-1.25, -0.52, 0.0)
    yaw_bb = yaw_for_neg_y(0.0, -0.6)
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S01", location=pigeon_pos, rot_z=yaw_bb)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S01", location=capy_pos, rot_z=yaw_bb)
    G = dict(ground=ground)

    animate_pigeon_idle(rig_pigeon, -1151, -288, pigeon_pos, yaw_bb, head_pitch=0.16, head_yaw_amp=0.10, **G)
    animate_capybara_idle(rig_capy, -1151, -288, capy_pos, yaw_bb, head_pitch=0.14, **G)
    animate_pigeon_idle(rig_pigeon, -287, 270, pigeon_pos, yaw_bb, head_pitch=0.16, head_yaw_amp=0.10, **G)
    animate_pigeon_idle(rig_pigeon, 271, 560, pigeon_pos, yaw_bb, head_pitch=0.20, head_yaw_amp=0.10, excited_flap=True, **G)
    animate_capybara_idle(rig_capy, -287, 270, capy_pos, yaw_bb, head_pitch=0.14, **G)
    animate_capybara_idle(rig_capy, 271, 560, capy_pos, yaw_bb, head_pitch=0.18, happy_hop=True, **G)

    # ---------------- Taxi (scaled up so the heroes really fit inside) ----------------
    T = TAXI_SCALE
    taxi = build_beijing_taxi(col_env, "S01_Beijing_Taxi", location=(LANE_S[1], 12.4, 0.0), rot_z=0.0)
    root = taxi["root"]
    root.scale = (T,) * 3
    drive = {"root": root, "wheels": taxi["wheels"]}
    drive_vehicle(drive, _taxi_waypoints(), scale=T, wheel_radius=0.032)
    kf_obj(root, -1151, loc=(LANE_S[1], 12.4, 0.0), rot=(0, 0, 0.0))
    kf_obj(root, 1008, loc=tuple(TAXI_STOP), rot=(0, 0, 0.0))
    # ---- the driver (a person) behind the wheel on the left-hand side, parented to the taxi
    driver = build_person(col_env, "S01_Driver", pose="sit", coat=(0.20, 0.30, 0.42), hat=(0.15, 0.15, 0.18),
                          skin=(0.88, 0.66, 0.5), cap=True, scale=0.62)
    droot = driver["root"]
    droot.parent = root
    droot.location = (0.040, -0.022, 0.0735)
    droot.rotation_euler = (0.0, 0.0, 0.0)
    animate_driver(driver, -1151, 1008, step=12, seed=3)
    bmw = bmesh.new()
    _cyl(bmw, (0.0, 0.0, 0.0), 0.0125, 0.0125, 0.003, 0, 14, axis='y')
    wheel_o = _finish(col_env, bmw, "S01_SteeringWheel", [get_matte_material("Mat_SteerWheel", (0.04, 0.04, 0.05), rough=0.6)])
    wheel_o.parent = root
    wheel_o.location = (0.040, -0.052, 0.103)
    wheel_o.rotation_euler = (math.radians(-28.0), 0.0, 0.0)
    # door: swings OUTWARD (+Z rotation for the right-hand door), opens when it has stopped
    set_key_interp('BEZIER')
    d = taxi["door_RR"]
    for f, a in ((-1151, 0.0), (690, 0.0), (728, 1.15), (852, 1.15), (892, 0.0), (1008, 0.0)):
        kf_obj(d, f, rot=(0.0, 0.0, a))
    timing.add_event("taxi_arrive", 300, dur=395)
    timing.add_event("door_open", 700)
    timing.add_event("door_close", 888)

    # ---------------- heroes board the taxi ----------------
    yaw_to_taxi = yaw_for_neg_y(TAXI_STOP[0] - pigeon_pos[0], TAXI_STOP[1] - pigeon_pos[1])
    animate_pigeon_idle(rig_pigeon, 561, 690, pigeon_pos, yaw_to_taxi, head_pitch=0.04, **G)
    animate_capybara_idle(rig_capy, 561, 690, capy_pos, yaw_to_taxi, head_pitch=0.04, **G)
    door_y = TAXI_STOP[1] + 0.095 * T                    # middle of the door opening
    curb_x = -1.06
    cz = ground.z(curb_x, door_y)
    animate_capybara_walk(rig_capy, 691, 770, [capy_pos, (-1.15, -0.40, 0), (-1.08, door_y - 0.05, 0), (curb_x, door_y, 0)], **G)
    animate_pigeon_walk(rig_pigeon, 712, 800, [pigeon_pos, (-1.12, -0.34, 0), (-1.09, door_y + 0.02, 0), (curb_x - 0.06, door_y + 0.05, 0)], **G)
    seat_z = 0.073 * T
    seat_y = TAXI_STOP[1] + 0.066 * T
    capy_seat = (TAXI_STOP[0] + 0.040 * T, seat_y, seat_z - 0.004)
    pig_seat = (TAXI_STOP[0] - 0.035 * T, seat_y + 0.004, seat_z + 0.002)
    set_key_interp('BEZIER')
    for rig, a, b, f0, f1, arc in ((rig_capy, (curb_x, door_y, cz), capy_seat, 772, 800, 0.07),
                                   (rig_pigeon, (curb_x - 0.06, door_y + 0.05, cz), pig_seat, 802, 832, 0.09)):
        for k in range(0, f1 - f0 + 1, 2):
            u = k / (f1 - f0)
            e = u * u * (3 - 2 * u)
            p = (a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e,
                 a[2] + (b[2] - a[2]) * e + math.sin(math.pi * e) * arc)
            kf_obj(rig, f0 + k, loc=p, rot=(0, 0, 0.0))
    pose_capybara_seated(rig_capy, 800, lean=0.05)
    pose_pigeon_seated(rig_pigeon, 832, lean=0.10)
    timing.add_event("steps", 691, dur=140)
    parked = Matrix.LocRotScale(Vector(TAXI_STOP), None, Vector((T,) * 3))
    for rig in (rig_capy, rig_pigeon):
        con = rig.constraints.new('CHILD_OF')
        con.name = "RideTaxi"
        con.target = root
        con.inverse_matrix = parked.inverted()
        kf_constraint(rig, "RideTaxi", 1 - off, 0.0)
        kf_constraint(rig, "RideTaxi", 836, 1.0)

    # ---------------- life: traffic in four lanes, parked cars at both curbs ----------------
    CS = 1.2
    pk = [(PARK_X, 1.85, math.pi, (0.20, 0.38, 0.62), False), (PARK_X, -1.55, math.pi, (0.85, 0.72, 0.20), True),
          (PARK_X, 5.40, math.pi, (0.30, 0.55, 0.40), False), (PARK_X, 9.20, math.pi, (0.70, 0.22, 0.22), True),
          (PARK_X, -4.80, math.pi, (0.55, 0.30, 0.50), False), (PARK_X, -7.50, math.pi, (0.22, 0.55, 0.60), False),
          (-PARK_X, 3.60, 0.0, (0.75, 0.75, 0.78), False), (-PARK_X, 7.40, 0.0, (0.25, 0.30, 0.55), True),
          (-PARK_X, 10.80, 0.0, (0.80, 0.50, 0.18), False), (-PARK_X, -2.90, 0.0, (0.40, 0.60, 0.30), False),
          (-PARK_X, -5.70, 0.0, (0.60, 0.20, 0.30), True), (-PARK_X, -8.20, 0.0, (0.30, 0.45, 0.70), False)]
    for i, (px, py, rz, srgb, van) in enumerate(pk):
        build_car(col_life, f"S01_Parked_{i}", (px, py, 0.0), rz, body_srgb=srgb, scale=CS, van=van)

    def traffic(i, x, c0, c1, y0, y1, srgb, van=False, full_street=False):
        if full_street:                      # keep the speed, but drive the whole street (no stopping mid-road)
            sp = abs(y1 - y0) / float(c1 - c0)
            ya, yb = (-8.5, 12.5) if y1 > y0 else (12.5, -8.5)
            c0, c1 = int(c0 - abs(ya - y0) / sp), int(c1 + abs(yb - y1) / sp)
            y0, y1 = ya, yb
        c = build_car(col_life, f"S01_Traffic_{i}", (x, y0, 0.0), 0.0 if y1 < y0 else math.pi, body_srgb=srgb, scale=CS, van=van)
        drive_vehicle(c, [(c0, (x, y0, 0.0)), ((c0 + c1) // 2, (x, (y0 + y1) / 2, 0.0)), (c1, (x, y1, 0.0))], scale=CS, wheel_radius=0.030, hide_outside=True)
        timing.add_event("car_pass", (c0 + c1) // 2 - 40, dur=110)
    traffic(0, LANE_S[0], -1140, -840, 12.5, -8.5, (0.30, 0.55, 0.40))
    traffic(1, LANE_N[0], -1000, -700, -8.5, 12.5, (0.85, 0.72, 0.20), True)
    traffic(2, LANE_S[1], -760, -520, 12.5, -8.5, (0.55, 0.30, 0.50))
    traffic(3, LANE_N[1], -960, -640, -8.5, 12.5, (0.25, 0.50, 0.75))
    traffic(4, LANE_N[1], -250, 40, -2.4, 3.8, (0.30, 0.55, 0.40), full_street=True)
    traffic(5, LANE_S[0], 120, 400, 3.8, -2.4, (0.55, 0.30, 0.50), True, full_street=True)
    traffic(6, LANE_N[0], 20, 330, -8.5, 12.5, (0.80, 0.80, 0.82))
    traffic(7, LANE_N[1], 450, 760, -8.5, 12.5, (0.70, 0.25, 0.25))
    traffic(8, LANE_S[0], 380, 700, 12.5, -8.5, (0.30, 0.40, 0.65))
    traffic(9, LANE_N[0], 760, 1060, -8.5, 12.5, (0.25, 0.55, 0.50), True)

    # ---------------- pedestrians (ordinary people!) ----------------
    ped = random.Random(77)
    walkers = [  # (x, y0, y1, first frame)
        (1.22, 11.5, 5.0, -1140), (1.15, 1.0, 8.0, -1000), (1.30, 6.0, 0.5, -850), (1.12, -6.5, -1.0, -800),
        (1.25, 3.0, -3.5, -560), (1.18, -2.0, 4.0, -400), (1.30, 9.0, 3.5, -250), (1.10, 0.0, -5.0, -100),
        (1.25, -4.0, 2.0, 150), (1.20, 5.5, -1.0, 420), (1.12, 8.0, 2.0, 650),
        (-1.30, 11.0, 4.0, -1100), (-1.12, 3.5, 10.5, -950), (-1.34, -8.0, -2.2, -1000), (-1.14, -2.4, -7.0, -760),
        (-1.28, 9.0, 2.0, -600), (-1.30, -3.0, -8.0, -300), (-1.10, 8.0, 2.0, 0), (-1.35, 2.0, 8.0, 250),
    ]
    for k, (x, y0, y1, f0) in enumerate(walkers):
        pr = random_person(col_life, f"S01_Ped_{k}", ped, pose="stand", scale=PERSON_SCALE * ped.uniform(0.94, 1.06))
        f1 = f0 + int(abs(y1 - y0) / 0.0095)
        pts = [(x + 0.035 * math.sin(j * 1.7 + k), y0 + (y1 - y0) * j / 6.0) for j in range(7)]
        animate_person_walk(pr, ground, pts, f0, f1, step=2, hide_outside=True)
        if k % 3 == 0:
            timing.add_event("steps", f0, dur=f1 - f0)
    chat = [(1.36, 2.35, math.pi / 2), (1.36, 2.52, math.pi / 2 + 3.14), (-1.38, 6.1, -math.pi / 2), (-1.38, 6.26, -math.pi / 2 + 3.14),
            (1.34, 7.4, math.pi / 2), (1.34, 7.56, math.pi / 2 + 3.14), (-1.36, -4.1, -math.pi / 2), (1.36, -3.1, math.pi / 2),
            (-1.33, 0.95, -math.pi / 2 + 0.3), (-1.33, 1.12, -math.pi / 2 + 3.4)]
    for k, (x, y, yaw) in enumerate(chat):
        pr = random_person(col_life, f"S01_Chat_{k}", ped, pose="stand", scale=PERSON_SCALE)
        pr["root"].location = (x, y, ground.z(x, y))
        pr["root"].rotation_euler = (0, 0, yaw)
        for f in range(-1151, 1010, 48):
            kf_obj(pr["arm_L"], f, rot=(-0.25 * math.sin(f * 0.04 + k), 0, 0.1))
            kf_obj(pr["arm_R"], f, rot=(0.1, 0, -0.1 - 0.1 * math.sin(f * 0.05 + k)))

    birds = []
    for i in range(7):
        b = build_flying_bird(col_life, f"S01_Bird{i}", srgb=(0.30 + 0.04 * i, 0.30, 0.36), scale=2.2)
        ox, oy, oz = 0.25 * math.sin(i * 2.1), 0.35 * i, 0.12 * math.cos(i * 1.7)
        fly_bird(b, [(-1151, (2.4 + ox, 11.5 - oy, 1.9 + oz)), (-700, (1.9 + ox, 6.0 - oy, 1.7 + oz)),
                     (-287, (1.5 + ox, 2.6 - oy, 1.55 + oz)), (-170, (0.5 + ox, 0.8 - oy, 1.25 + oz)),
                     (-60, (-0.6 + ox, -0.9 - oy, 1.35 + oz)), (30, (-1.8 + ox, -2.6 - oy, 1.6 + oz))], flap_hz=6 + 0.4 * i)
        birds.append(b)

    # ---------------- cameras: many short, calm shots (3-5 s) ----------------
    K = dict(pullback=1.0, lens_scale=1.0)
    markers = []

    def shot(f0, f1, ca, cb, ta, tb, lens=30.0, lens_b=None, fstop=6.0, seed=0, shake=0.0010, clamp=True):
        kw = dict(K)
        if clamp:
            kw["clamp"] = {'x': (-1.44, 1.44)}
        return add_shot(scene, col_cams, f"{f0}", f0, [(f0, ca), (f1, cb)], [(f0, ta), (f1, tb)], lens=lens, fstop=fstop,
                        lens_keys=[(f0, lens), (f1, lens_b or lens)], shake=shake, seed=seed or (abs(f0) % 97 + 3), name=f"S01_{f0}", **kw)
    # prologue: the street comes to life
    shot(-1151, -1048, (1.30, 11.5, 0.30), (1.28, 10.8, 0.28), (0.0, 4.5, 0.25), (0.0, 4.2, 0.25), 24)
    shot(-1047, -944, (-1.28, 7.0, 0.12), (-1.28, 6.4, 0.12), (-0.9, 2.5, 0.15), (-0.9, 2.3, 0.15), 30)
    shot(-943, -840, (1.25, 7.0, 0.12), (1.25, 6.4, 0.13), (0.0, 4.0, 0.55), (0.0, 3.4, 0.62), 22)
    shot(-839, -736, (1.20, 3.2, 0.14), (1.20, 2.4, 0.14), (-1.55, 1.4, 0.30), (-1.55, 0.8, 0.30), 34)
    shot(-735, -632, (1.15, -2.5, 0.06), (1.15, -3.0, 0.06), (0.3, -5.0, 0.09), (0.3, -5.4, 0.09), 40)
    shot(-631, -528, (-1.25, -1.6, 0.13), (-1.25, -2.2, 0.13), (1.65, -1.3, 0.30), (1.65, -1.8, 0.30), 34)
    shot(-527, -424, (0.8, 9.5, 1.5), (0.4, 7.5, 1.1), (0.0, 3.0, 0.25), (0.0, 2.6, 0.25), 26)
    shot(-423, -320, (-1.08, 4.5, 0.16), (-1.08, 3.8, 0.16), (-1.35, 1.0, 0.18), (-1.35, 0.6, 0.18), 32)
    shot(-319, -288, (-0.55, 1.6, 0.35), (-0.70, 1.2, 0.30), (-1.2, -0.5, 0.12), (-1.2, -0.5, 0.11), 28)
    # the heroes wait in front of the ski-trip billboard
    shot(-287, -190, (-0.40, 1.1, 0.40), (-0.75, 0.7, 0.26), (-1.2, -0.50, 0.10), (-1.2, -0.50, 0.10), 30, fstop=5.0)
    shot(-189, -90, (-0.85, -0.05, 0.10), (-0.90, -0.15, 0.09), (-1.22, -0.50, 0.07), (-1.22, -0.50, 0.07), 42, fstop=4.0)
    shot(-89, 10, (-0.80, -1.5, 0.07), (-0.82, -1.3, 0.08), (-1.17, -1.08, 0.45), (-1.17, -1.0, 0.40), 26)
    shot(11, 110, (-0.70, 0.40, 0.10), (-0.90, 0.10, 0.10), (-1.22, -0.50, 0.08), (-1.22, -0.50, 0.08), 36, fstop=4.5)
    shot(111, 260, (-1.28, 0.90, 0.10), (-1.30, 0.70, 0.10), (-0.2, -3.5, 0.12), (-0.2, -4.0, 0.12), 28)
    shot(261, 390, (-0.95, -0.02, 0.10), (-0.99, -0.10, 0.11), (-1.19, -0.84, 0.17), (-1.19, -0.92, 0.22), 26, lens_b=30, fstop=5.0)
    shot(391, 520, (-1.05, -0.86, 0.075), (-1.10, -0.80, 0.08), (-1.23, -0.50, 0.075), (-1.21, -0.50, 0.09), 40, lens_b=48, fstop=4.0)
    shot(521, 640, (-1.30, 1.6, 0.16), (-1.28, 1.1, 0.18), (-0.5, 2.0, 0.14), (-0.6, 0.9, 0.14), 30)
    shot(641, 760, (-1.30, 0.55, 0.18), (-1.28, 0.15, 0.18), (-0.7, 0.1, 0.14), (-0.78, -0.28, 0.12), 28, fstop=5.0)
    shot(761, 855, (-1.35, -0.70, 0.17), (-1.32, -0.62, 0.20), (-0.93, -0.20, 0.10), (-0.85, -0.22, 0.13), 30, fstop=4.5)

    # ---- final shot: the door closes, the camera pushes in until only red metal and the door handle fill the frame
    def tl(lx, ly, lz):
        return (TAXI_STOP[0] + lx * T, TAXI_STOP[1] + ly * T, TAXI_STOP[2] + lz * T)
    cam_end, tgt_end = door_closeup(TAXI_STOP, T)
    shot(856, 1008, tl(-0.48, -0.10, 0.11), cam_end, tl(-0.10, 0.06, 0.09), tgt_end, 30, fstop=11.0, seed=5, shake=0.0004, clamp=False)
    cam5 = [o for o in col_cams.objects if o.name == "S01_Cam_856" or o.name.endswith("Cam_856")]
    for o in col_cams.objects:                       # the last shot shifts focus gently: keep the cut clean
        pass

    cams = sorted([m for m in scene.timeline_markers], key=lambda m: m.frame)
    scene.camera = cams[0].camera
    flush_interp()
    scene.frame_set(1)
    return scene
