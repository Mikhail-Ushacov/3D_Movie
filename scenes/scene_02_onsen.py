"""Scene 2 - the big onsen courtyard (rebuilt).  150 s, story frame == scene frame.

 1-120    match cut from the taxi door; taxi drives away and uncovers the two heroes at the gate
 121-560  they enter the courtyard
 561-900  the big steaming onsen full of bathing capybaras
 901-1100 they meet the big wise capybara by the New-Year bonsai
 1101-2000 long fly-over of the whole site (meanwhile the heroes are dressed: hat + poncho; no dressing animation)
 2001-3300 the little capybara photographs everybody in front of the decorated bonsai (tripod, timer, flash)
 3301-3600 camera rises into the steam -> white -> scene 3
"""
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

from core.compat import (
    make_collection, build_sky_world, configure_scene_base, finalize_mesh,
    kf_obj, kf_bone, kf_constraint, add_cam_marker, set_key_interp, yaw_for_neg_y, flush_interp, set_child_of_bone,
)
from core.materials import (
    get_snow_material, get_asphalt_material, get_wood_material, get_matte_material,
    get_emissive_material, get_mountain_material,
)
from core.animation import pose_capybara_seated, pose_pigeon_seated
from core.camera import add_shot
from core.choreo import Actor
from core.fx import create_falling_snow_system, create_steam_volume_box
from core.terrain import GroundSampler, snow_drift, mountain_range
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import (
    build_beijing_taxi, build_chinese_arch, build_chinese_lantern, build_pine_tree, _box_to_bm, add_upturned_roof_to_bm,
)
from assets.props_extra import (
    drive_vehicle, build_stone_lantern, build_bamboo_cluster, build_cat, build_flying_bird, fly_bird,
    animate_sway, add_point_glow, story_range, hide_scale, _finish,
)
from assets.props_onsen import (
    build_ryokan, build_onsen_pool, build_wood_deck, build_wood_fence, build_stepping_stones, build_ny_bonsai,
    build_tripod_camera, _chain_to_bm,
)
from assets.people import build_person, animate_driver
from assets.capybaras_npc import (
    create_realistic_capybara, animate_realistic_capybara, animate_realistic_walk, stone_rise, animate_bather_idle, head_crown,
)
from core.continuity import TAXI_SCALE, door_closeup, SKY_DIR, SKY_LENS

SCENE = "02_Onsen_Courtyard"
Z_ROAD = -0.0225                      # road surface (sidewalks / courtyard are at z = 0)
TAXI_STOP = (-0.215, -0.35, Z_ROAD)   # the taxi of scene 1 (same size, door close-up is the match cut)
GX = 0.90                             # gate / front wall x
STEP_STONES = [(1.05, -0.25), (1.25, -0.12), (1.45, 0.06), (1.62, 0.22), (1.82, 0.36), (2.05, 0.50), (2.30, 0.68), (2.45, 0.82)]
POOL_C = (2.03, -0.5)          # pool rocks span x 1.12..2.94: they must stay clear of the ryokan's porch (x >= 3.07)
POOL_RX, POOL_RY = 0.655, 0.55
WATER_Z = 0.016
BONSAI = (2.78, 1.22)
BIG_POS = (2.42, 1.04)               # clear of the New-Year bonsai's pot (radius ~0.23 m at (2.78, 1.22))
TRI_S = 0.9
CAM_FRONT = (1.28, 1.18)              # tripod position (lens looks +X)


def _wall(bm, x0, y0, x1, y1, h=0.16, th=0.05):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    sx, sy = abs(x1 - x0) + th, abs(y1 - y0) + th
    _box_to_bm(bm, (cx, cy, h / 2), (sx, sy, h), 0)
    _box_to_bm(bm, (cx, cy, h + 0.012), (sx + 0.02, sy + 0.02, 0.024), 1)
    _box_to_bm(bm, (cx, cy, h + 0.032), (sx + 0.012, sy + 0.012, 0.018), 2)


def _build_world(col, rng):
    """Ground, road, compound walls, scenery.  Returns GroundSampler."""
    bm = bmesh.new()
    _box_to_bm(bm, (0.0, 0.0, Z_ROAD - 0.01), (0.80, 26.0, 0.02), 0)                      # road (top = Z_ROAD)
    _box_to_bm(bm, (-0.70, 0.0, -0.01), (0.60, 26.0, 0.02), 2)                           # west pavement (snow)
    _box_to_bm(bm, (0.65, 0.0, -0.01), (0.50, 26.0, 0.02), 2)                            # east pavement
    _box_to_bm(bm, (2.75, 0.0, -0.01), (3.70, 4.50, 0.02), 1)                            # courtyard flagstones
    _box_to_bm(bm, (3.0, 0.0, -0.06), (60.0, 60.0, 0.06), 2)                             # snow plain (top -0.03, below the road)
    g, _ = finalize_mesh(bm, "Onsen_Ground_Mesh", "Onsen_Ground", col, smooth=False)
    bm.free()
    g.data.materials.append(get_asphalt_material())
    g.data.materials.append(get_matte_material("Mat_Courtyard_Flagstone2", (0.46, 0.45, 0.44), rough=0.84, bump_str=0.14))
    g.data.materials.append(get_snow_material())
    ground = GroundSampler([g])
    snow = get_snow_material()

    # compound walls with a gate opening
    bm = bmesh.new()
    _wall(bm, GX, -2.25, GX, -0.40)
    _wall(bm, GX, -0.10, GX, 2.25)
    _wall(bm, GX, -2.25, 4.60, -2.25)
    _wall(bm, GX, 2.25, 4.60, 2.25)
    _wall(bm, 4.60, -2.25, 4.60, 2.25)
    w = _finish(col, bm, "Onsen_Walls", [get_matte_material("Mat_House_Plaster", (0.86, 0.83, 0.78), rough=0.84),
                                         get_matte_material("Mat_Slate_Tile", (0.18, 0.20, 0.24), rough=0.68),
                                         snow])
    arch = build_chinese_arch(col, "Onsen_Chinese_Arch", location=(GX, -0.25, 0.0), rot_z=math.pi / 2)
    # gold chains: each gate lantern hangs from the arch roof underside (found by a ray cast straight up)
    from mathutils.bvhtree import BVHTree
    _abm = bmesh.new()
    _abm.from_mesh(arch.data)
    _abm.transform(arch.matrix_basis)
    _bvh = BVHTree.FromBMesh(_abm)
    _abm.free()
    _cbm = bmesh.new()
    for yy in (-0.40, -0.10):
        z_lan_top = 0.205 + 0.0385 * 0.85
        hit = _bvh.ray_cast((GX - 0.05, yy, z_lan_top), (0.0, 0.0, 1.0), 0.2)
        z_roof = hit[0].z if hit[0] is not None else z_lan_top + 0.03
        _box_to_bm(_cbm, (GX - 0.05, yy, z_roof - 0.002), (0.016, 0.016, 0.004), 0)      # hook plate on the soffit
        _chain_to_bm(_cbm, GX - 0.05, yy, z_lan_top - 0.002, z_roof - 0.003, 0)
    _ch, _ = finalize_mesh(_cbm, "Onsen_GateChains_Mesh", "Onsen_GateChains", col, smooth=True)
    _cbm.free()
    _ch.data.materials.append(get_matte_material("Mat_Lantern_Gold", (0.85, 0.64, 0.16), rough=0.35, metallic=0.85))
    for i, yy in enumerate((-0.40, -0.10)):
        lan = build_chinese_lantern(col, f"Onsen_GateLantern{i}", (GX - 0.05, yy, 0.205), color_srgb=(0.95, 0.10, 0.08), scale=0.85)
        animate_sway(lan, amp_deg=3.0, period_s=3.4 + 0.3 * i, phase=i * 1.9, axis=0, step=12)
    add_point_glow(col, "Onsen_GateGlow", (GX - 0.1, -0.25, 0.20), 1.4, (1.0, 0.45, 0.25), 0.03, flicker=0.05, seed=2)

    # buildings
    main = build_ryokan(col, "Onsen_Ryokan", (3.72, 0.0, 0.0), rot_z=-math.pi / 2, w=2.3, d=0.82, floors=2)
    spa = build_ryokan(col, "Onsen_BathHouse", (2.25, -1.78, 0.0), rot_z=math.pi, w=1.15, d=0.5, floors=1, h1=0.26)
    tea = build_ryokan(col, "Onsen_TeaHouse", (1.75, 1.95, 0.0), rot_z=0.0, w=0.95, d=0.5, floors=1, h1=0.26)
    spa2 = build_ryokan(col, "Onsen_Pavilion", (3.65, -1.7, 0.0), rot_z=math.pi, w=0.8, d=0.45, floors=1, h1=0.24)
    build_cat(col, "Onsen_RoofCat", (3.72, 0.38, 0.46), rot=math.radians(200), scale=1.0)

    # pool + deck + rim details
    pool = build_onsen_pool(col, "Onsen_Pool", POOL_C, POOL_RX, POOL_RY, seed=3, water_z=WATER_Z)
    # boardwalk on the strip between the pool's south rocks (y>=-1.03) and the bath-house porch rail (y<=-1.29);
    # the old 0.9x0.55 deck at (3.3,-0.95) sat on the pool rocks/water and inside the main ryokan's porch
    build_wood_deck(col, "Onsen_Deck", (2.45, -1.17), (0.9, 0.20), z=0.012)
    build_wood_fence(col, "Onsen_Fence_N1", (1.35, 0.64), (1.90, 0.64), h=0.07)
    build_wood_fence(col, "Onsen_Fence_N2", (2.55, 0.64), (3.05, 0.64), h=0.07)
    build_wood_fence(col, "Onsen_Fence_S", (1.35, -1.04), (1.9, -1.04), h=0.07)   # south-west rim of the pool, in front of the bath house

    # stepping stones: gate -> pool -> garden
    build_stepping_stones(col, "Onsen_Path", STEP_STONES, ground, rng)
    pts2 = [(2.9 + 0.15 * i, 0.05 + 0.02 * ((-1) ** i)) for i in range(-1, 4)]
    # stone lanterns
    for i, (x, y, s) in enumerate(((1.02, -0.52, 1.1), (1.02, 0.02, 1.1), (1.68, 0.55, 1.0), (3.0, 0.55, 1.1), (2.65, 1.62, 1.0), (3.25, 1.55, 1.0), (1.4, -1.35, 1.0))):
        build_stone_lantern(col, f"Onsen_StoneLantern_{i}", (x, y, ground.z(x, y)), scale=s)
        add_point_glow(col, f"Onsen_LanternGlow_{i}", (x, y, ground.z(x, y) + 0.095 * s), 0.35, (1.0, 0.72, 0.4), 0.01, flicker=0.12, seed=30 + i)
    # bamboo along the back and sides
    for i, (x, y) in enumerate(((4.4, -1.9), (4.4, 1.9), (4.4, -0.9), (4.4, 0.9), (1.05, -2.05), (1.05, 2.05), (2.8, 2.05), (3.7, 2.05), (3.0, -2.05))):
        for st in build_bamboo_cluster(col, f"Onsen_Bamboo_{i}", (x, y, ground.z(x, y)), n=6, height=0.36 + 0.05 * (i % 3), seed=60 + i):
            animate_sway(st, amp_deg=2.5, period_s=4.5, phase=st["sway_phase"], axis=0, step=12)
    # snow drifts hugging walls, pool and path
    for i in range(16):
        x, y = rng.uniform(1.0, 4.4), rng.uniform(-2.1, 2.1)
        if abs(y - POOL_C[1]) < 0.9 and 1.2 < x < 3.2:
            continue
        snow_drift(col, f"Onsen_Drift_{i}", (x, y), rng.uniform(0.3, 0.7), rng.uniform(0.07, 0.12), rng.uniform(0.02, 0.04),
                   ground_z=0.0, rot=rng.uniform(0, 3.14), seed=i + 5, material=snow, ground=ground)
    # pines in and around the compound, forest outside
    for i in range(70):
        x, y = rng.uniform(-6.0, 12.0), rng.uniform(-8.0, 8.0)
        if -1.3 < x < 4.8 and -2.5 < y < 2.5:
            if not (4.0 < x < 4.8 and abs(y) > 1.0):
                continue
        if -0.5 < x < 1.0 and abs(y) < 8:                    # keep the road free
            continue
        build_pine_tree(col, f"Onsen_Pine_{i}", (x, y, ground.z(x, y, default=-0.02)), height=rng.uniform(0.45, 0.95))
    mat = get_mountain_material()
    mountain_range(col, "Onsen_Mountains_E", -16.0, 16.0, 9.0, -12.0, 5.0, seed=21, material=mat, nx=150, ny=36, axis='y')
    mountain_range(col, "Onsen_Mountains_N", -6.0, 14.0, 9.0, -10.0, 4.5, seed=22, material=mat, nx=120, ny=30)
    mountain_range(col, "Onsen_Mountains_S", -6.0, 14.0, -9.0, 10.0, 4.5, seed=23, material=mat, nx=120, ny=30)
    mountain_range(col, "Onsen_Mountains_W", -16.0, 16.0, -6.0, 10.0, 3.6, seed=24, material=mat, nx=120, ny=30, axis='y')
    return ground, pool, main, [spa, tea, spa2]


def _hero_hide(rig, f_show):
    first, _ = story_range()
    hide_scale(rig, f_show, 10 ** 6, full_scale=1.0)


def build_scene_02(hero_lib):
    off, total = timing.begin_scene(SCENE)
    scene = bpy.data.scenes.new(SCENE)
    world = build_sky_world("World_Winter_Sky_Match", horizon_srgb=(0.88, 0.94, 1.0),
                            zenith_srgb=(0.66, 0.82, 1.0), strength=1.35)
    configure_scene_base(scene, fps=24, frame_start=1, frame_end=total, world=world, fog_density=0.0)
    try:
        scene.eevee.volumetric_end = 14.0
    except Exception:
        pass
    col_env = make_collection("01_Environment", scene.collection)
    col_chars = make_collection("02_Heroes", scene.collection)
    col_npcs = make_collection("03_Capybaras_NPC", scene.collection)
    col_cams = make_collection("04_Cameras_Lights", scene.collection)
    col_fx = make_collection("05_Snow_Steam_FX", scene.collection)
    rng = random.Random(12)
    first, last = 1, total

    ground, pool, main, houses = _build_world(col_env, rng)

    # ---------------- light ----------------
    sun_data = bpy.data.lights.new("S02_Morning_Sun", type='SUN')
    sun_data.energy = 2.7
    sun_data.color = (1.0, 0.93, 0.82)
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("S02_Morning_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(58.0), math.radians(-10.0), math.radians(-60.0))
    col_cams.objects.link(sun_obj)
    fill = bpy.data.lights.new("S02_Fill", type='AREA')
    fill.energy = 45.0; fill.size = 5.0; fill.color = (0.75, 0.85, 1.0)
    fo = bpy.data.objects.new("S02_Fill", fill); fo.location = (2.5, 0.0, 3.0); col_cams.objects.link(fo)

    create_falling_snow_system(col_fx, "S02_Snow", seed=22, fall_speed=0.15, wind=(0.01, 0.0, 0.0))
    cx, cy = POOL_C
    # steam over the hot water: ONE volume that stays inside the pool outline; practically invisible near the water
    # (clear view of the bathers) and thickening with height (cold air on top), soft top, rises slowly
    create_steam_volume_box(col_fx, "S02_Steam_Core", (cx, cy + 0.07, 0.25), (1.65, 1.05, 0.50), density=6.0, rise_speed=0.06,
                            profile='cold_lid')
    # chimney smoke: grey (visible against the snow / sky), a taller plume that thins out toward the top
    create_steam_volume_box(col_fx, "S02_House_Smoke", (main["chimney"][0], main["chimney"][1], main["chimney"][2] + 0.28), (0.20, 0.20, 0.60),
                            density=120.0, rise_speed=0.05, smoke=True, profile='plume')
    create_steam_volume_box(col_fx, "S02_BathHouse_Smoke", (houses[0]["chimney"][0], houses[0]["chimney"][1], houses[0]["chimney"][2] + 0.21),
                            (0.16, 0.16, 0.46), density=110.0, rise_speed=0.05, smoke=True, profile='plume')

    # ---------------- the New-Year bonsai ----------------
    ny_bonsai = build_ny_bonsai(col_env, "Onsen_NY_Bonsai", (BONSAI[0], BONSAI[1], 0.0), scale=2.1)

    # ---------------- bathing capybaras: ~16 cute plush bathers ----------------
    crown, _up = head_crown('bath')
    bathers = []
    tries = 0
    while len(bathers) < 18 and tries < 900:
        tries += 1
        x = cx + rng.uniform(-0.80, 0.80)
        y = cy + rng.uniform(-0.58, 0.58)
        if not pool["inside"](x, y, 0.30):
            continue
        sc = rng.choice((0.8, 1.0, 1.2, 1.4, 1.4, 1.6))
        if any((x - bx) ** 2 + (y - by) ** 2 < (0.085 * max(sc, bsc)) ** 2 for bx, by, bsc in bathers):
            continue
        bathers.append((x, y, sc))
    for i, (x, y, sc) in enumerate(bathers):
        yaw0 = rng.uniform(-math.pi, math.pi)
        rig, _ = create_realistic_capybara(scene, col_npcs, f"Bath{i}", (x, y, -0.0105 * sc), rot_z=yaw0, pose='bath', scale=sc,
                                           tone=i % 3, hair_count=6000, child=6)
        ph = rng.uniform(0, 6.28)
        kind = i % 5                                     # five idle characters (look around / doze / sniff / ears / watch)
        animate_bather_idle(rig, first, last, kind=kind, seed=i + 3, step=6)
        turn = (0.30, 0.04, 0.10, 0.06, 0.18)[kind]     # slow whole-body swing, depends on the character
        for f in range(first, last + 1, 24):
            sec = f / 24.0
            kf_obj(rig, f, loc=(x, y, -0.0105 * sc + 0.0012 * math.sin(sec * 1.3 + ph)),
                   rot=(0.02 * math.sin(sec * 0.8 + ph), 0.02 * math.sin(sec * 1.0 + ph * 2), yaw0 + turn * math.sin(sec * 0.31 + ph)))
        _ripples(col_fx, f"Bath{i}", (x, y), sc, first, last, seed=i, kind=kind)
        if i % 4 == 0:        # yuzu on the head
            yz = _finish(col_npcs, _yuzu_bm(), f"Yuzu_{i}", [get_matte_material("Mat_Onsen_Yuzu", (0.95, 0.60, 0.08), rough=0.5, bump_str=0.2)], smooth=True)
            set_child_of_bone(yz, rig, "head", fit_loc=(0.0, crown[1], crown[2] + 0.0014), fit_rot_euler=(0, 0, 0))
        elif i % 4 == 2:      # folded towel resting on the crown
            bmt = bmesh.new()
            _box_to_bm(bmt, (0, 0, 0), (0.0095, 0.0068, 0.0024), 0)
            tw = _finish(col_npcs, bmt, f"Towel_{i}", [get_matte_material("Mat_Onsen_Towel", (0.92, 0.92, 0.94), rough=0.9, bump_str=0.4)])
            set_child_of_bone(tw, rig, "head", fit_loc=(0.0, crown[1], crown[2] + 0.0008), fit_rot_euler=(-0.07, 0, 0))
    # a few capybaras lying on the deck / rocks next to the pool
    for i, (x0, y0, yaw, sc) in enumerate(((1.20, 1.15, 0.6, 1.6), (2.72, 0.38, -2.2, 1.8), (1.25, -1.08, 0.3, 1.5))):
        r, _ = create_realistic_capybara(scene, col_npcs, f"Lie{i}", (x0, y0, 0.0), rot_z=yaw, pose='loaf', scale=sc, tone=(i + 1) % 3,
                                         hair_count=10000, child=8)
        animate_realistic_capybara(r, first, last, seed=40 + i, step=12, look=0.5)

    # ---------------- big wise capybara (realistic, furry) ----------------
    rig_big, _ = create_realistic_capybara(scene, col_npcs, "Big", (BIG_POS[0], BIG_POS[1], 0.0), rot_z=yaw_for_neg_y(-0.6, -0.3), pose='sit',
                                           scale=3.4, tone=1, hair_count=14000, child=8)
    yaw_big_a = yaw_for_neg_y(-0.6, -0.3)
    yaw_big_b = yaw_for_neg_y(-1.0, 0.0)
    kf_obj(rig_big, 1, loc=(BIG_POS[0], BIG_POS[1], 0.0), rot=(0, 0, yaw_big_a))
    kf_obj(rig_big, 1950, loc=(BIG_POS[0], BIG_POS[1], 0.0), rot=(0, 0, yaw_big_a))
    kf_obj(rig_big, 2400, loc=(BIG_POS[0], BIG_POS[1], 0.0), rot=(0, 0, yaw_big_b))
    kf_obj(rig_big, 3600, loc=(BIG_POS[0], BIG_POS[1], 0.0), rot=(0, 0, yaw_big_b))
    animate_realistic_capybara(rig_big, first, last, seed=7, step=12, look=0.25)

    # ---------------- the photographer (a real capybara) + tripod camera ----------------
    PH_YAW = yaw_for_neg_y(1.0, 0.0)
    PH_POS = (CAM_FRONT[0] - 0.19, CAM_FRONT[1] + 0.02)
    PH_SCALE = 2.6                                     # a little smaller than the big one, walks upright on real legs
    rig_small, _ = create_realistic_capybara(scene, col_npcs, "Photographer", (0.95, -0.6, 0.0), rot_z=PH_YAW, pose='stand',
                                             scale=PH_SCALE, tone=2)
    tri = build_tripod_camera(col_env, "S02_Tripod", (CAM_FRONT[0], CAM_FRONT[1], 0.0), rot_z=math.pi / 2, scale=TRI_S)
    troot = tri["root"]

    # ---------------- taxi (continues the door shot of scene 1) ----------------
    taxi = build_beijing_taxi(col_env, "S02_Beijing_Taxi", location=TAXI_STOP, rot_z=0.0)
    root = taxi["root"]
    root.scale = (TAXI_SCALE,) * 3
    drive = {"root": root, "wheels": taxi["wheels"]}
    drive_vehicle(drive, [(1, TAXI_STOP), (60, TAXI_STOP), (120, (TAXI_STOP[0], -0.95, Z_ROAD)), (180, (TAXI_STOP[0] - 0.02, -3.2, Z_ROAD)),
                          (240, (TAXI_STOP[0] - 0.02, -7.5, Z_ROAD))], scale=TAXI_SCALE, wheel_radius=0.032, yaw0=0.0)
    kf_obj(taxi["door_RR"], 1, rot=(0, 0, 0.0))
    # the driver is still behind the wheel
    driver = build_person(col_env, "S02_Driver", pose="sit", coat=(0.20, 0.30, 0.42), hat=(0.15, 0.15, 0.18),
                          skin=(0.88, 0.66, 0.5), cap=True, scale=0.62)
    driver["root"].parent = root
    driver["root"].location = (0.040, -0.022, 0.0735)
    animate_driver(driver, 1, 250, step=10, seed=3)
    bmw = bmesh.new()
    from assets.props_extra import _cyl
    _cyl(bmw, (0.0, 0.0, 0.0), 0.0125, 0.0125, 0.003, 0, 14, axis='y')
    wheel_o = _finish(col_env, bmw, "S02_SteeringWheel", [get_matte_material("Mat_SteerWheel", (0.04, 0.04, 0.05), rough=0.6)])
    wheel_o.parent = root
    wheel_o.location = (0.040, -0.052, 0.103)
    wheel_o.rotation_euler = (math.radians(-28.0), 0.0, 0.0)
    timing.add_event("taxi_leave", 60, dur=130)

    # ---------------- heroes (+ clothes appear while the camera flies away) ----------------
    P0, C0 = (0.78, -0.33), (0.72, -0.17)
    yaw_road = yaw_for_neg_y(1.0, 0.0)
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S02", location=(P0[0], P0[1], 0.0), rot_z=yaw_road)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S02", location=(C0[0], C0[1], 0.0), rot_z=yaw_road)
    rig_hat, _ = hero_lib.spawn_hat(scene, col_chars, "S02", location=(0.0, 0.0, -5.0))
    rig_poncho, _ = hero_lib.spawn_poncho(scene, col_chars, "S02", location=(0.0, 0.0, -5.0))
    pig = Actor(rig_pigeon, "pigeon", P0, yaw_road, ground)
    cap = Actor(rig_capy, "capy", C0, yaw_road, ground)
    con_hat = attach_hat_to_pigeon(rig_hat, rig_pigeon, influence=0.0)
    con_poncho = attach_poncho_to_capybara(rig_poncho, rig_capy, influence=0.0)
    DRESS = 1140                                      # frame (inside the fly-over) when they are suddenly dressed
    for rig, con in ((rig_hat, con_hat), (rig_poncho, con_poncho)):
        kf_obj(rig, 1, loc=(0.0, 0.0, -5.0), rot=(0, 0, 0), scale=(1, 1, 1))
        kf_obj(rig, DRESS - 1, loc=(0.0, 0.0, -5.0), rot=(0, 0, 0), scale=(1, 1, 1))
        set_key_interp('CONSTANT')
        kf_constraint(rig, con.name, 1, 0.0)
        kf_constraint(rig, con.name, DRESS - 1, 0.0)
        kf_constraint(rig, con.name, DRESS, 1.0)
        kf_obj(rig, DRESS, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0))
        set_key_interp('BEZIER')

    # --- story beats ---
    pig.idle(1, 290, yaw=pig.face((GX + 0.3, -0.25)), head_pitch=0.06)
    cap.idle(1, 290, yaw=cap.face((GX + 0.3, -0.25)), head_pitch=0.06)
    # through the gate to the pool
    pig.walk(291, 470, [(GX + 0.05, -0.28), (1.20, -0.14), (1.55, 0.14), (1.82, 0.40)])
    cap.walk(301, 480, [(GX + 0.0, -0.20), (1.30, -0.02), (1.60, 0.26), (1.98, 0.52)])
    timing.add_event("steps_wet", 291, dur=190)
    timing.add_event("shoji", 285, dur=36)
    timing.add_event("splash", 565, dur=60)
    timing.add_event("capy", 1030, dur=48)
    pig.idle(471, 560, yaw=pig.face(POOL_C), turn_frames=32, head_pitch=0.14)
    cap.idle(481, 560, yaw=cap.face(POOL_C), turn_frames=32, head_pitch=0.16)
    # (they turn round on the spot in ~1.7 s before they set off: the walk itself would swing them round within a few frames)
    TURN_P, TURN_C = 838, 846
    pig.idle(561, TURN_P - 1, yaw=pig.face(POOL_C), head_pitch=0.16, head_yaw_amp=0.30)
    cap.idle(561, TURN_C - 1, yaw=cap.face(POOL_C), head_pitch=0.18, happy_hop=False)
    pig.idle(TURN_P, 880, yaw=pig.face((2.02, 0.66)), turn_frames=36, head_pitch=0.06, head_yaw_amp=0.10)
    cap.idle(TURN_C, 890, yaw=cap.face((2.22, 0.72)), turn_frames=38, head_pitch=0.08)
    for rig, f0_, bl, br in ((rig_pigeon, TURN_P, "leg.L", "leg.R"), (rig_capy, TURN_C, "foot.L", "foot.R")):      # little steps while turning
        for k in range(0, 37, 2):
            a_ = 0.22 * math.sin(math.pi * k / 36.0) * math.sin(2.0 * math.pi * k / 12.0)
            kf_bone(rig, bl, f0_ + k, rot=(a_, 0.0, 0.0))
            kf_bone(rig, br, f0_ + k, rot=(-a_, 0.0, 0.0))
    # to the bonsai garden: meet the wise capybara
    pig.walk(881, 1010, [(2.02, 0.66), (2.04, 0.92)], start_yaw=pig.yaw)
    cap.walk(891, 1020, [(2.22, 0.72), (2.08, 1.08)], start_yaw=cap.yaw)
    timing.add_event("steps", 881, dur=140)
    pig.idle(1011, 1140, yaw=pig.face(BIG_POS), turn_frames=28, head_pitch=0.08)
    cap.idle(1021, 1140, yaw=cap.face(BIG_POS), turn_frames=36, head_pitch=0.10)
    # (during the fly-over they simply stand, dressed; positions for the photo come later)
    pig.idle(1141, 2479, yaw=pig.face(BIG_POS), head_pitch=0.05, excited_flap=False)
    cap.idle(1141, 2479, yaw=cap.face(BIG_POS), head_pitch=0.06)
    timing.add_event("cloth_whoosh", DRESS - 6, dur=30)

    # ---------------- the photo ----------------
    # the little one comes in from the gate, unfolds the tripod, sets the timer, runs into the group
    kf_obj(rig_small, 1, loc=(0.95, -0.6, -3.0), rot=(0, 0, 0))
    kf_obj(rig_small, 2159, loc=(0.95, -0.6, -3.0), rot=(0, 0, 0))
    set_key_interp('CONSTANT')
    arrive_bumps = [(x, y, 0.065, 0.011) for x, y in STEP_STONES]
    kf_obj(rig_small, 2160, loc=(0.98, -0.20, stone_rise(0.98, -0.20, arrive_bumps)), rot=(0, 0, math.atan2(0.14, -0.10)))
    set_key_interp('BEZIER')
    animate_realistic_walk(rig_small, [(0.98, -0.20), (1.12, -0.10), (1.20, 0.20), (1.26, 0.50), PH_POS], 2161, 2330, PH_YAW, PH_SCALE,
                           bumps=arrive_bumps)
    timing.add_event("steps", 2160, dur=170)
    kf_obj(rig_small, 3600, loc=(PH_POS[0], PH_POS[1], 0.0), rot=(0, 0, PH_YAW))
    # tripod folded -> unfolded
    for f, s in ((1, 0.0001), (2335, 0.0001), (2336, 0.3), (2352, 1.1), (2362, 1.0)):
        kf_obj(troot, f, scale=(TRI_S * max(s, 0.0001),) * 3)
    kf_obj(troot, 1, loc=(CAM_FRONT[0], CAM_FRONT[1], 0.0), rot=(0, 0, math.pi / 2))
    # peeks into the viewfinder, then presses the shutter with a paw
    animate_realistic_capybara(rig_small, 2331, 2379, seed=21, step=12, look=0.10)
    for f, v in ((2380, 0.0), (2420, -0.42), (2490, -0.42), (2520, 0.0)):
        kf_bone(rig_small, "head", f, rot=(v, 0.0, 0.0))
    animate_realistic_capybara(rig_small, 2532, last, seed=21, step=12, look=0.10)
    for f, v in ((2480, 0.0), (2500, -0.9), (2512, -0.9), (2528, 0.0)):
        kf_bone(rig_small, "arm.L", f, rot=(v, 0.0, 0.0))
    # the group (big wise one, the hero capybara and the pigeon) gathers in front of the lens
    GROUP = {"pig": (2.05, 0.98), "cap": (2.08, 1.25), "big": BIG_POS}
    pig.walk(2480, 2540, [GROUP["pig"]], start_yaw=pig.yaw)
    cap.walk(2480, 2540, [GROUP["cap"]], start_yaw=cap.yaw)
    yaw_cam = yaw_for_neg_y(-1.0, 0.0)
    pig.idle(2541, 2870, yaw=yaw_cam, turn_frames=32, head_pitch=0.0, head_yaw_amp=0.0)
    cap.idle(2541, 2870, yaw=yaw_cam, turn_frames=32, head_pitch=0.0)
    # timer LED blinking faster, then FLASH
    led_mat = tri["led"].data.materials[0]
    FLASH = 2871
    PHOTO_HOLD = 120                    # frames the printed photo is shown (5 s @ 24 fps)
    CHEER = FLASH + 6 + PHOTO_HOLD      # = 2997: first frame after the photo (also in core/cue_sheet.py)
    ems =[n for n in led_mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]
    set_key_interp('CONSTANT')
    t = 2640
    gap = 28
    on = False
    while t < FLASH - 2:
        for ff, val in ((t, 12.0), (t + 5, 0.0)):
            ems.inputs['Emission Strength'].default_value = val
            ems.inputs['Emission Strength'].keyframe_insert('default_value', frame=timing.T(ff))
        t += gap
        gap = max(6, gap - 4)
    ems.inputs['Emission Strength'].default_value = 12.0
    ems.inputs['Emission Strength'].keyframe_insert('default_value', frame=timing.T(FLASH - 2))
    ems.inputs['Emission Strength'].default_value = 0.0
    ems.inputs['Emission Strength'].keyframe_insert('default_value', frame=timing.T(FLASH + 1))
    for f, e in ((FLASH - 1, 0.0), (FLASH, 900.0), (FLASH + 3, 200.0), (FLASH + 10, 0.0)):
        tri["light"].energy = e
        tri["light"].keyframe_insert('energy', frame=timing.T(f))
    timing.add_event("shutter", FLASH, dur=72)
    timing.add_event("pigeon_coo", 2545, dur=72)
    timing.add_event("capy", FLASH + 30, dur=48)
    timing.add_event("cup_clink", 2700, dur=10)
    set_key_interp('BEZIER')
    # everybody cheers after the photo
    # the photo (frame + caption) stays on screen PHOTO_HOLD frames = 5 s; the cheer starts right after it
    for f, a in ((CHEER, 0.0), (CHEER + 20, 1.0), (CHEER + 40, 0.0), (CHEER + 60, 1.0), (CHEER + 80, 0.0), (CHEER + 100, 1.0), (CHEER + 120, 0.0)):
        kf_bone(rig_capy, "arm.L", f, rot=(-2.4 * a, 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-2.4 * a, 0.0, 0.0))
    pig.idle(2871, CHEER - 1, yaw=yaw_cam, head_pitch=0.0)
    pig.idle(CHEER, 3140, yaw=yaw_cam, head_pitch=0.05, excited_flap=True)
    cap.idle(2871, CHEER - 1, yaw=yaw_cam, head_pitch=0.0)
    cap.idle(CHEER, 3140, yaw=yaw_cam, head_pitch=0.0, happy_hop=True)
    # then they all gather round to look at the photo on the camera, final calm
    pig.walk(3141, 3230, [(1.78, 1.10)], start_yaw=pig.yaw)
    cap.walk(3141, 3240, [(1.74, 1.30)], start_yaw=cap.yaw)
    yaw_t = yaw_for_neg_y(CAM_FRONT[0] - 1.7, CAM_FRONT[1] - 1.2)
    pig.idle(3231, last, yaw=yaw_t, head_pitch=0.12)
    cap.idle(3241, last, yaw=yaw_t, head_pitch=0.12)

    # photo frame + flash plane glued to the "photo camera" (the tripod's point of view)
    PL = 26.0
    photo_cam = add_shot(scene, col_cams, "Photo", FLASH, [(FLASH - 1, (1.40, 1.15, 0.15)), (CHEER - 1, (1.42, 1.15, 0.15))],
                         [(FLASH - 1, (2.45, 1.15, 0.10)), (CHEER - 1, (2.45, 1.15, 0.10))],
                         lens=PL, fstop=10.0, shake=0.0, pullback=1.0, lens_scale=1.0, marker=False)
    bmf = bmesh.new()
    d = 0.16
    hw, hh = d * 0.5 * 36 / PL * 0.995, d * 0.5 * 20.25 / PL * 0.995
    bt = hw * 0.17
    _box_to_bm(bmf, (0, 0, -d + 0.0), (2 * hw + 0.02, 0.003, 0.0), 0)       # degenerate guard
    bmf.free()
    bmf = bmesh.new()
    _box_to_bm(bmf, (0, hh - bt * 0.4, -d), (2 * hw + 0.06, bt * 0.8, 0.002), 0)
    _box_to_bm(bmf, (0, -hh + bt * 0.95, -d), (2 * hw + 0.06, bt * 1.9, 0.002), 0)
    _box_to_bm(bmf, (-hw + bt * 0.5, 0, -d), (bt, 2 * hh + 0.06, 0.002), 0)
    _box_to_bm(bmf, (hw - bt * 0.5, 0, -d), (bt, 2 * hh + 0.06, 0.002), 0)
    pframe = _finish(col_cams, bmf, "S02_PhotoFrame", [get_emissive_material("Mat_PhotoFrame", (0.96, 0.94, 0.88), strength=2.2)])
    pframe.parent = photo_cam
    # Chinese caption in the bottom margin of the photo
    cap_font = None
    for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/msyh.ttf"):
        try:
            cap_font = bpy.data.fonts.load(fp)
            break
        except Exception:
            continue
    cu = bpy.data.curves.new("S02_PhotoCaption_Curve", 'FONT')
    cu.body = "新年快乐 · 温泉 2027"
    cu.size = 0.0165
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    if cap_font:
        cu.font = cap_font
    cap_o = bpy.data.objects.new("S02_PhotoCaption", cu)
    col_cams.objects.link(cap_o)
    cap_o.parent = photo_cam
    cap_o.location = (0.0, -hh + bt * 0.95, -d + 0.003)
    cu.materials.append(get_emissive_material("Mat_PhotoCaption", (0.55, 0.04, 0.03), strength=1.4))
    bmf = bmesh.new()
    _box_to_bm(bmf, (0, 0, -d * 0.7), (3 * hw, 3 * hh, 0.002), 0)
    pflash = _finish(col_cams, bmf, "S02_FlashPlane", [get_emissive_material("Mat_FlashWhite", (1.0, 1.0, 1.0), strength=22.0)])
    pflash.parent = photo_cam
    for o, spec in ((pflash, ((1, 0.0001), (FLASH - 1, 0.0001), (FLASH, 1.0), (FLASH + 5, 1.0), (FLASH + 6, 0.0001))),
                    (pframe, ((1, 0.0001), (FLASH + 5, 0.0001), (FLASH + 6, 1.0), (CHEER - 1, 1.0), (CHEER, 0.0001))),
                    (cap_o, ((1, 0.0001), (FLASH + 5, 0.0001), (FLASH + 6, 1.0), (CHEER - 1, 1.0), (CHEER, 0.0001)))):
        set_key_interp('CONSTANT')
        for f, s in spec:
            kf_obj(o, f, scale=(s,) * 3)
    set_key_interp('BEZIER')

    # ---------------- life ----------------
    for i in range(6):
        b = build_flying_bird(col_env, f"S02_Bird{i}", srgb=(0.28 + 0.05 * (i % 4), 0.30, 0.36), scale=2.2)
        fly_bird(b, [(1 + 60 * i, (-1.0, 3.0 + 0.4 * i, 1.1 + 0.1 * i)), (700 + 60 * i, (2.0, 0.5, 1.2 + 0.1 * i)),
                     (1500 + 40 * i, (4.5, -2.0, 1.3)), (2400 + 20 * i, (7.0, -3.0, 1.5))], flap_hz=6 + i * 0.5)

    # ---------------- cameras ----------------
    S = dict(shake=0.0012, pullback=1.0, lens_scale=0.85)
    dz = Z_ROAD
    # door match cut (identical framing to the last shot of scene 1) -> pull back as the taxi leaves
    cam0, tgt0 = door_closeup(TAXI_STOP, TAXI_SCALE)
    add_shot(scene, col_cams, "01_Door", 1,
             [(1, cam0), (40, cam0), (110, (-0.62, -0.05, 0.15 + dz)), (190, (-0.98, 0.14, 0.17 + dz)), (230, (-0.98, 0.14, 0.17 + dz))],
             [(1, tgt0), (40, tgt0), (110, (-0.30, -0.30, 0.11 + dz)), (190, (0.40, -0.30, 0.11)), (230, (0.80, -0.28, 0.10))],
             lens=30.0, fstop=11.0, lens_keys=[(1, 30), (40, 30), (190, 24), (230, 24)], seed=1, pullback=1.0, lens_scale=1.0, shake=0.0004)
    add_shot(scene, col_cams, "02_GateReveal", 231,
             [(231, (0.05, -0.55, 0.10)), (300, (0.40, -0.30, 0.11)), (380, (0.98, -0.29, 0.11)), (470, (1.45, -0.10, 0.12))],
             [(231, (0.85, -0.28, 0.11)), (300, (0.95, -0.25, 0.10)), (380, (1.25, -0.10, 0.09)), (470, (1.85, 0.38, 0.08))],
             lens=26.0, fstop=6.0, seed=2, **S)
    add_shot(scene, col_cams, "03_Arrive", 471,
             [(471, (2.55, 1.00, 0.13)), (560, (2.35, 0.95, 0.13))],
             [(471, (1.80, 0.33, 0.08)), (560, (1.90, 0.42, 0.08))],
             lens=28.0, fstop=5.0, seed=3, **S)
    add_shot(scene, col_cams, "04_PoolWide", 561,
             [(561, (1.05, -1.15, 0.42)), (650, (1.12, -0.25, 0.40)), (740, (1.25, 0.42, 0.36))],
             [(561, (2.15, -0.5, 0.06)), (740, (2.2, -0.55, 0.06))],
             lens=24.0, fstop=6.0, seed=4, **S)
    # this camera glides along the veranda of the bath house BEHIND its red railing (y -1.30, posts every 0.175): it looks through between the two
    # bars and the red posts pass by in the picture; it must never run in the plane of the railing itself (red flashes)
    add_shot(scene, col_cams, "05_BatherCloseup", 741,
             [(741, (1.80, -1.41, 0.090)), (800, (2.10, -1.41, 0.090)), (860, (2.45, -1.41, 0.090))],
             [(741, (2.0, -0.55, 0.045)), (860, (2.35, -0.45, 0.045))],
             lens=30.0, fstop=4.5, seed=5, **S)
    add_shot(scene, col_cams, "06_HeroesWatch", 861,
             [(861, (1.50, 0.95, 0.14)), (900, (1.58, 0.98, 0.15)), (960, (1.72, 1.02, 0.16))],
             [(861, (1.95, 0.45, 0.08)), (960, (2.1, 0.5, 0.08))],
             lens=28.0, fstop=5.0, seed=6, **S)
    add_shot(scene, col_cams, "07_WalkToGarden", 961,
             [(961, (1.35, 0.95, 0.12)), (1030, (1.45, 1.20, 0.13)), (1060, (1.5, 1.25, 0.13))],
             [(961, (2.10, 0.70, 0.08)), (1060, (2.25, 1.05, 0.10))],
             lens=28.0, fstop=5.0, seed=7, **S)
    add_shot(scene, col_cams, "08_MeetBig", 1061,
             [(1061, (1.55, 0.62, 0.14)), (1139, (1.60, 0.70, 0.15))],
             [(1061, (2.3, 1.05, 0.12)), (1139, (2.3, 1.08, 0.12))],
             lens=32.0, fstop=4.5, seed=8, **S)
    # ---- fly-over (heroes are dressed in the meantime) ----
    F = dict(pullback=1.0, lens_scale=1.0, shake=0.0010)
    add_shot(scene, col_cams, "09_FlyGate", 1140,
             [(1140, (-0.95, -1.40, 0.30)), (1200, (0.0, -0.80, 0.42)), (1260, (0.85, -0.35, 0.50)), (1330, (1.6, 0.0, 0.62))],
             [(1140, (1.0, -0.25, 0.26)), (1260, (1.8, -0.1, 0.12)), (1330, (2.2, -0.45, 0.08))],
             lens=22.0, fstop=8.0, seed=9, **F)
    add_shot(scene, col_cams, "10_FlyPool", 1331,
             [(1331, (1.45, -1.25, 0.14)), (1430, (2.15, -1.32, 0.15)), (1530, (2.95, -1.05, 0.17)), (1560, (3.05, -0.85, 0.18))],
             [(1331, (2.2, -0.5, 0.05)), (1560, (2.3, -0.4, 0.05))],
             lens=24.0, fstop=6.0, seed=10, **F)
    add_shot(scene, col_cams, "11_FlyRyokan", 1561,
             [(1561, (2.95, -0.30, 0.20)), (1650, (2.45, 0.45, 0.32)), (1740, (2.05, 1.05, 0.55)), (1800, (2.1, 1.25, 0.95))],
             [(1561, (3.40, 0.10, 0.30)), (1650, (3.40, 0.15, 0.45)), (1740, (3.60, 0.0, 0.70)), (1800, (3.60, -0.2, 0.85))],
             lens=26.0, fstop=8.0, seed=11, **F)
    add_shot(scene, col_cams, "12_FlyPanorama", 1801,
             [(1801, (2.1, 1.25, 0.95)), (1870, (1.0, 2.7, 1.35)), (1940, (-0.4, 1.2, 1.8)), (2000, (0.5, 0.3, 1.35))],
             [(1801, (3.4, -0.3, 0.7)), (1900, (3.4, -0.2, 0.4)), (2000, (2.6, 1.1, 0.12))],
             lens=20.0, fstop=10.0, seed=12, **F)
    add_shot(scene, col_cams, "13_BonsaiReveal", 2001,
             [(2001, (1.7, 0.4, 0.55)), (2090, (1.55, 0.9, 0.36)), (2159, (1.30, 1.00, 0.28))],
             [(2001, (2.75, 1.22, 0.35)), (2159, (2.78, 1.22, 0.40))],
             lens=24.0, fstop=6.0, seed=13, **F)
    add_shot(scene, col_cams, "14_SmallArrives", 2160,
             [(2160, (1.30, 0.10, 0.12)), (2250, (1.36, 0.24, 0.13)), (2330, (1.40, 0.38, 0.14))],   # south of the fence, clear of the stone lantern
             [(2160, (0.95, -0.35, 0.05)), (2250, (1.10, 0.15, 0.05)), (2330, (1.25, 0.95, 0.07))],
             lens=28.0, fstop=5.0, seed=14, **S)
    add_shot(scene, col_cams, "15_Tripod", 2331,
             [(2331, (0.98, 0.72, 0.14)), (2420, (0.99, 0.78, 0.17)), (2479, (1.00, 0.84, 0.20))],
             [(2331, (1.32, 1.15, 0.14)), (2479, (1.34, 1.18, 0.16))],
             lens=34.0, fstop=4.5, seed=15, **S)
    add_shot(scene, col_cams, "15b_PawRaise", 2480,
             [(2480, (1.42, 1.02, 0.24)), (2520, (1.42, 1.02, 0.24))],
             [(2480, (1.12, 1.20, 0.08)), (2520, (1.12, 1.20, 0.08))],
             lens=42.0, fstop=4.5, seed=15, **S)
    add_shot(scene, col_cams, "16_GroupWide", 2521,
             [(2521, (1.05, 0.45, 0.20)), (2610, (1.08, 0.55, 0.20)), (2680, (1.10, 0.62, 0.20))],
             [(2521, (2.3, 1.1, 0.13)), (2680, (2.3, 1.18, 0.14))],
             lens=26.0, fstop=6.0, seed=16, pullback=1.0, lens_scale=0.95, shake=0.0010)
    add_shot(scene, col_cams, "17_LensLED", 2681,
             # lowered to the tripod's height: the lens / LED (z 0.185) are in the middle of the frame, not the wall behind
             [(2681, (1.58, 1.08, 0.225)), (2780, (1.55, 1.09, 0.22)), (2860, (1.52, 1.10, 0.215))],
             [(2681, (1.30, 1.19, 0.188)), (2860, (1.30, 1.19, 0.188))],
             lens=40.0, fstop=3.5, seed=17, pullback=1.0, lens_scale=1.0, shake=0.0006)
    add_shot(scene, col_cams, "18_Cheer", CHEER,
             [(CHEER, (1.15, 0.55, 0.18)), (3100, (1.18, 0.62, 0.18)), (3140, (1.20, 0.66, 0.18))],
             [(CHEER, (2.3, 1.15, 0.14)), (3140, (2.3, 1.15, 0.15))],
             lens=28.0, fstop=6.0, seed=18, **S)
    add_shot(scene, col_cams, "19_LookAtPhoto", 3141,
             [(3141, (2.1, 0.75, 0.12)), (3240, (2.05, 0.72, 0.13)), (3300, (2.0, 0.70, 0.14))],
             [(3141, (1.55, 1.15, 0.14)), (3300, (1.58, 1.15, 0.15))],
             lens=32.0, fstop=5.0, seed=19, **S)
    cam_end = (1.9, -0.25, 0.30)
    sky_tgt = (cam_end[0] + SKY_DIR[0] * 3.0, cam_end[1] + SKY_DIR[1] * 3.0, cam_end[2] + SKY_DIR[2] * 3.0)
    add_shot(scene, col_cams, "20_RiseToSky", 3301,
             [(3301, (1.15, 0.90, 0.25)), (3400, (1.5, 0.30, 0.28)), (3480, (1.8, -0.15, 0.30)), (3600, cam_end)],
             [(3301, (1.7, 1.2, 0.14)), (3400, (2.1, 0.0, 0.14)), (3470, (2.2, -0.2, 0.35)), (3600, sky_tgt)],
             lens=26.0, fstop=8.0, lens_keys=[(3301, 26.0), (3600, SKY_LENS)], seed=20, pullback=1.0, lens_scale=1.0, shake=0.0004)
    add_cam_marker(scene, FLASH, photo_cam, "S02_Photo")
    scene.camera = min(scene.timeline_markers, key=lambda m: m.frame).camera
    flush_interp()
    scene.frame_set(1)
    return scene


def _yuzu_bm():
    bm = bmesh.new()
    ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.0075)
    for v in ret["verts"]:
        v.co.z *= 0.85
    return bm


def _wave_mesh(n_ang=40, n_rad=14, crests=3.0):
    """Unit-radius disc, height 1 at the crests: a packet of `crests` circular crests under a smooth envelope
    (a ring wave as seen after a splash).  The height is >= 0 (the mesh floats just on the water plane)."""
    bm = bmesh.new()
    rows = []
    for j in range(n_rad + 1):
        r = j / float(n_rad)
        env = math.sin(math.pi * r) ** 1.2 * (1.0 - 0.45 * r)
        h = env * 0.5 * (1.0 + math.cos(2 * math.pi * crests * (r - 0.55)))
        rows.append([bm.verts.new((r * math.cos(2 * math.pi * k / n_ang), r * math.sin(2 * math.pi * k / n_ang), h)) for k in range(n_ang)])
    for j in range(n_rad):
        for k in range(n_ang):
            bm.faces.new([rows[j][k], rows[j][(k + 1) % n_ang], rows[j + 1][(k + 1) % n_ang], rows[j + 1][k]])
    return bm


def _ripples(col, name, xy, sc, f0, f1, seed=0, kind=0):
    """Water waves after a bather moves.  Physics-flavoured but cheap (no simulation, no extra geometry in the water):
    each movement launches a ring wave (a crest mesh floating on the water that only shows its sloped flanks):
      * a SMALL movement: one weak crest, short range, dies within ~1.5 s (damping);
      * a BIG movement: a packet of crests with larger amplitude, it runs much further and lasts ~4 s, the energy
        spreading over the growing circle (amplitude ~ 1/sqrt(r)).
    Emission times are random per animal (doze = rare, watcher = often), nothing pulses in sync."""
    from core.materials import get_water_wave_material
    rnd = random.Random(1000 + seed * 7)
    R0 = 0.045 * sc
    gap = {0: (80, 220), 1: (220, 440), 2: (100, 260), 3: (120, 320), 4: (70, 200)}[kind % 5]
    ev, e = [], f0 + rnd.randint(0, 220)
    while e < f1 - 20:
        big = rnd.random() < 0.22
        ev.append((e, big))
        e += rnd.randint(*gap) + (60 if big else 0)
    rings = []
    for k in range(2):
        ring = _finish(col, _wave_mesh(), f"Wave_{name}_{k}", [get_water_wave_material()])
        ring.location = (xy[0], xy[1], WATER_Z + 0.0004)
        ring.visible_shadow = False
        ring.scale = (R0, R0, 0.0001)
        ring.color = (1.0, 1.0, 1.0, 0.0)
        ring.keyframe_insert("scale", frame=timing.T(f0))
        ring.keyframe_insert("color", frame=timing.T(f0))
        rings.append(ring)
    for n, (e, big) in enumerate(ev):
        ring = rings[n % 2]
        m = rnd.uniform(1.0, 1.5) if big else rnd.uniform(0.3, 0.6)         # strength of the movement
        D = 100 if big else 38                                              # life of the wave (frames)
        reach = (3.4 if big else 1.7) * m ** 0.3                            # final radius / start radius
        for i in range(0, 6):
            u = i / 5.0
            fr = e + int(D * u)
            if fr > f1:
                break
            r = R0 * (1.0 + (reach - 1.0) * (1 - (1 - u) ** 1.8))           # fast start, slows down
            amp = 0.0075 * sc * m * (1.0 / math.sqrt(r / R0)) * math.exp(-u * (2.6 if big else 3.4))
            al = min(1.0, u * 10.0) * (1.0 - u) ** (0.8 if big else 1.4)
            ring.scale = (r, r, max(amp, 0.00005))
            ring.keyframe_insert("scale", frame=timing.T(fr))
            ring.color = (1.0, 1.0, 1.0, al)
            ring.keyframe_insert("color", frame=timing.T(fr))
        ring.scale = (R0, R0, 0.0001)
        ring.color = (1.0, 1.0, 1.0, 0.0)
        if e + D + 1 <= f1:
            ring.keyframe_insert("scale", frame=timing.T(e + D + 1))
            ring.keyframe_insert("color", frame=timing.T(e + D + 1))
