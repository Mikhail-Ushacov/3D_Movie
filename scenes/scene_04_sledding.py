"""Scene 4 - the sled shop and the long sled run (rebuilt).  100 s, story frame == scene frame.

 1-250     out of the clouds (S3 ended in white) onto the summit plateau with the Christmas sled shop
 160-480   the heroes walk to the shop; ONLY THE PIGEON pulls a sled out of the rack and drags it to the start
 480-700   the capybara sits down, the pigeon holds the sled, pushes it, runs after it and hops on (no floating)
 700-2050  the long run: serpentine track, berms, three kickers (hop / spin / big air), forest, village in the valley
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
    kf_obj, kf_bone, kf_constraint, set_key_interp, flush_interp, unwrap_yaw,
)
from core.materials import get_snow_material, get_wood_material, get_matte_material, get_emissive_material
from core.animation import pose_pigeon_seated, pose_capybara_seated, key_pigeon_root_drop
from core import animation
from core.animation import turn_in_place
from core.camera import add_shot, _hermite_eval
from core.continuity import (CAB_CLOSE_CAM, CAB_CLOSE_TGT, CAB_CLOSE_LENS, CAB_CLOSE_FSTOP, CAB_VEIL_RGB, CAB_WIDE_CAM, CAB_CRUISE, CAB_CLIMB_H)
from core.choreo import Actor
from core.soften import soften_rig, clear_bone_keys
from core.fx import create_falling_snow_system, create_steam_volume_box, create_snow_spray, hide_snow_in_boxes, add_camera_veil
from core.trails import build_snow_track
from core.terrain import GroundSampler, heightfield, fbm, snow_drift
from core import timing
from assets.heroes import attach_hat_to_pigeon, attach_poncho_to_capybara
from assets.props_shared import build_pine_tree, build_garland_string, _box_to_bm
from assets.props_extra import (
    build_trail_flag, build_snowman, build_flying_bird, fly_bird, add_point_glow, story_range, _finish, clear_props_near,
)
from assets.props_winter import (
    build_chalet, build_wooden_sled, build_xmas_tree, build_light_string, build_tinsel, build_trail_sign,
    build_gondola_cabin, animate_gondola_doors, build_lift_tower,
)
from assets.people import random_person
from assets.riders import animate_rider, RiderPath, make_speed_fn, sample_path, _at
from assets.lift import CableLoop
from assets.lift_parts import build_lift_wheel, spin_wheel, build_heavy_tower, build_drift

SCENE = "04_Sledding"
TOP_Z = 6.0

# centre line of the run (x, y), from the launch spot down to the bank in the valley
TRACK = [(0.0, -0.7), (0.0, -3.0), (0.6, -5.5), (2.0, -8.0), (2.8, -10.5), (1.6, -13.0), (-0.6, -15.0), (-2.4, -17.5), (-3.0, -20.5),
         (-2.0, -23.0), (0.0, -25.0), (1.8, -27.5), (2.2, -30.5), (1.0, -33.5), (0.0, -36.5), (0.0, -39.5)]
_PATH, _CUM = sample_path(TRACK, step=0.03)
TRACK_L = _CUM[-1]
KICK_S = (10.5, 21.0, 31.0)               # arc-length of the kicker lips
KICK_LA = (1.3, 1.2, 1.6)
KICK_TAN = (0.17, 0.42, 0.60)
KICK_TANL = (0.50, 0.55, 0.62)


PROFILE = [(12.0, TOP_Z), (-1.0, TOP_Z), (-3.5, 5.7), (-8.0, 4.7), (-12.0, 4.0), (-16.0, 3.1), (-21.0, 2.2), (-25.0, 1.5), (-29.0, 0.95),
           (-34.0, 0.35), (-40.0, 0.0), (-60.0, 0.0)]
PADS = [(-2.1, 0.5, 1.1, 0.9), (-1.0, 3.5, 0.6, 0.6), (1.8, 1.8, 0.7, 0.6), (-3.2, -1.2, 0.6, 0.5),
        (2.45, -41.3, 1.45, 1.25), (0.6, -41.9, 0.9, 0.7)]           # flat pads under the gondola deck and the sled rack


_PZ_TABLE = []


def _profile_z(y):
    if not _PZ_TABLE:
        ys = np.array([p[0] for p in PROFILE][::-1], dtype=float)
        zs = np.array([p[1] for p in PROFILE][::-1], dtype=float)
        yy = np.linspace(-62, 14, 3000)
        zz = np.interp(yy, ys, zs)
        k = 90
        ker = np.ones(k) / k
        zz = np.convolve(np.pad(zz, (k // 2, k // 2), mode='edge'), ker, mode='valid')[:len(yy)]
        _PZ_TABLE.extend((yy, zz))
    return np.interp(y, _PZ_TABLE[0], _PZ_TABLE[1])


def _hill_slope(y):
    return float((_profile_z(y + 0.6) - _profile_z(y - 0.6)) / 1.2)


_KY = [float(_at(_PATH, _CUM, s_)[0].y) for s_ in KICK_S]
KICK_H = tuple(la * (_hill_slope(y) + tn) / 1.7 for la, tn, y in zip(KICK_LA, KICK_TAN, _KY))
KICK_LD = tuple(1.8 * hk / max(0.12, tl - _hill_slope(y)) for hk, tl, y in zip(KICK_H, KICK_TANL, _KY))


def _kicker_y():
    return [float(_at(_PATH, _CUM, s)[0].y) for s in KICK_S]


STATION_X = 2.35
GONDOLA_X = 5.5
STAT_Y = -41.3                  # the hero cabin stands here (on the up line, inside the terminal)
DOWN_DX = 0.60                  # the down line runs this far east of the up line (as in scene 5)
CAB_DROP = 0.43                 # cable -> cabin floor
BOT_Y = STAT_Y - 0.9            # the up line starts here (the bull wheel of the bottom terminal sits just south of it)
TOP_Y = 10.4                    # ... and ends here, near the edge of the plateau: the top station is out of frame
# plan of the up line: straight north through the station, a bend east round the end of the run, then straight north up the whole slope
LINE_RAW = [(STATION_X, BOT_Y), (STATION_X, -38.6), (GONDOLA_X, -32.4), (GONDOLA_X, TOP_Y)]
LINE_CUTS = (1.4, 1.8)          # corner rounding (distance from the corner at which the curve starts)


def _rounded_line(pts, cuts, step=0.05):
    out = [np.array(pts[0], dtype=float)]
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = (np.array(q, dtype=float) for q in (pts[i - 1], pts[i], pts[i + 1]))
        u0, u1 = p0 - p1, p2 - p1
        l0, l1 = np.linalg.norm(u0), np.linalg.norm(u1)
        u0, u1 = u0 / l0, u1 / l1
        c = min(cuts[i - 1], 0.45 * l0, 0.45 * l1)
        a, b = p1 + u0 * c, p1 + u1 * c
        for k in range(13):
            t = k / 12.0
            out.append((1 - t) ** 2 * a + 2 * t * (1 - t) * p1 + t * t * b)
    out.append(np.array(pts[-1], dtype=float))
    arr = np.array(out)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(arr, axis=0).T))])
    aa = np.arange(0.0, cum[-1], step)
    aa = np.append(aa, cum[-1])
    return np.interp(aa, cum, arr[:, 0]), np.interp(aa, cum, arr[:, 1]), aa


LINE_X, LINE_Y, LINE_A = _rounded_line(LINE_RAW, LINE_CUTS)
PLAN_L = float(LINE_A[-1])


def _quint(t):
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)


def line_clr(a):
    """nominal cable height above the snow at plan distance a from the bottom wheel: 0.44 at the station, ~1.5 half way, ~3 at the top - the cable climbs
    much more steeply than the slope (a short ease-in at the station).  setup_line_heights() lifts it where the hills would reach the cabins."""
    c0 = CAB_DROP + 0.012
    k = (3.0 - c0) / (PLAN_L - 0.9 - 1.5)
    d = max(0.0, a - 0.9)
    if d < 3.0:
        t = d / 3.0
        return c0 + k * 3.0 * (t ** 3 - t ** 4 / 2.0)
    return c0 + k * (1.5 + d - 3.0)


LINE_Z = np.array([float(_profile_z(y)) + line_clr(a) for a, y in zip(LINE_A, LINE_Y)])


def _pchip(x, y, xi):
    """monotone cubic Hermite interpolation (no overshoot between the knots)"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    m = np.zeros(len(x))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    k = np.clip(np.searchsorted(x, xi) - 1, 0, len(x) - 2)
    t = (xi - x[k]) / h[k]
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * y[k] + (t ** 3 - 2 * t ** 2 + t) * h[k] * m[k]
            + (-2 * t ** 3 + 3 * t ** 2) * y[k + 1] + (t ** 3 - t ** 2) * h[k] * m[k + 1])


def setup_line_heights(ground):
    """Cable height along the line.  The real terrain beside the run is hilly (the bowl round the plateau rises to the summit east of the shop), so the
    cable is a smooth curve through the tops of the towers, each tower as high as the snow under its neighbourhood demands, and the clearance grows along
    the line (cabin floor above the snow: 0.3 at the station end -> ~1.7 half way -> ~3 at the summit): the line climbs much more steeply than the slope.
    Must be called once the terrain exists, before anything uses lift_cable()."""
    global LINE_Z
    st = 0.25
    aa = np.arange(0.0, PLAN_L + 1e-6, st)
    xs, ys = np.interp(aa, LINE_A, LINE_X), np.interp(aa, LINE_A, LINE_Y)
    zt = np.array([float(_profile_z(y)) + line_clr(a) for a, y in zip(aa, ys)])
    env = np.array([max(ground.z(x + dx, y + dy, default=0.0) for dx in (-0.25, 0.0, 0.3, 0.6, 0.8) for dy in (-0.25, 0.0, 0.25))
                    for x, y in zip(xs, ys)])
    fl = 0.30 + 2.7 * np.clip((aa - 2.6) / (PLAN_L - 2.6), 0.0, 1.0)
    raw = np.where(aa < 2.6, -9.0, env + CAB_DROP + fl + 0.05)
    ka = np.array([0.0, 1.6, 2.6, 4.0] + list(TOWER_A_BUILD))
    # knot height = the highest snow demand until the next knot (and never lower than the knot before): the curve through the knots climbs
    # monotonically, so between two knots it stays above the lower one -> it clears the snow everywhere
    kz = [zt[0], float(np.interp(1.6, aa, zt))]
    for k in range(2, len(ka)):
        hi = ka[k + 1] if k + 1 < len(ka) else PLAN_L + 1.0
        kz.append(max(kz[-1], float(raw[(aa >= ka[k] - 0.3) & (aa <= hi)].max())))
    kz = np.array(kz)
    z = _pchip(ka, kz, aa)
    assert (z[aa >= 2.6] >= raw[aa >= 2.6] - 1e-6).all(), "cable below the snow"
    LINE_Z = np.interp(LINE_A, aa, z)
    print(f"[S04] gondola line: cable z {LINE_Z[0]:.2f} .. {LINE_Z[-1]:.2f}; tower tops {np.round(kz[2:], 1).tolist()}; floor-to-snow min {float((z - CAB_DROP - env)[aa > 2.6].min()):.2f}")


def lift_cable(s):
    """up-line cable point at fraction s (0 = bottom wheel, 1 = top wheel) of the plan length"""
    a = max(0.0, min(1.0, s)) * PLAN_L
    x = float(np.interp(a, LINE_A, LINE_X))
    y = float(np.interp(a, LINE_A, LINE_Y))
    return Vector((x, y, float(np.interp(a, LINE_A, LINE_Z))))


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
        rq = np.hypot((X - 0.6) / 1.2, (Y - 1.2) / 2.2)
        cq = np.clip((rq - 0.6) / 0.4, 0, 1)
        calm = cq * cq * (3 - 2 * cq)
        Z = Z + berm + hills + outer + front + 0.02 * bump * np.clip((d - 0.8) / 0.8, 0, 1) * calm
        for yk, hk, la, ld in zip(kys, KICK_H, KICK_LA, KICK_LD):
            t = Y - yk
            ramp = np.where(t >= 0, np.clip(1 - t / la, 0, 1) ** 1.7, np.clip(1 + t / ld, 0, 1) ** 1.8)
            Z = Z + hk * ramp * np.exp(-(d / 1.05) ** 4)
            env = np.where(t >= 0, np.clip(1 - t / (la + 0.3), 0, 1), np.clip(1 + t / (ld + 0.3), 0, 1))
            env = env * env * (3 - 2 * env)
            Z = Z + (0.42 * hk + 0.03) * env * np.exp(-((d - 1.0) / 0.20) ** 2)
        for (px, py, rx, ry) in PADS:
            dd = np.sqrt(((X - px) / rx) ** 2 + ((Y - py) / ry) ** 2)
            w = 1.0 - np.clip((dd - 1.0) / 0.7, 0, 1)
            w = w * w * (3 - 2 * w)
            Z = Z * (1 - w) + float(_profile_z(py)) * w
        Xc = GONDOLA_X
        rowZ = np.array([np.interp(Xc, X[r], Z[r]) for r in range(Z.shape[0])])
        kw = 41
        zl = np.convolve(np.pad(rowZ, kw // 2, mode='edge'), np.ones(kw) / kw, mode='valid')
        wc = 1.0 - np.clip((np.abs(X - Xc) - 1.1) / 0.6, 0, 1)
        wc = wc * wc * (3 - 2 * wc)
        wy = np.clip((Y + 39.0) / 1.0, 0, 1) * np.clip((-Y - 28.0) / 2.0, 0, 1) * np.clip((44.0 + Y) / 2.0, 0, 1)
        wl_ = wc * wy
        Z = Z * (1 - wl_) + zl[:, None] * wl_
        dxr = np.maximum(np.abs(X - 4.2) - 0.75, 0.0)
        dyr = np.maximum(np.abs(Y + 41.3) - 1.0, 0.0)
        wp = 1.0 - np.clip(np.hypot(dxr, dyr) / 0.35, 0, 1)
        wp = wp * wp * (3 - 2 * wp)
        Z = Z * (1 - wp) + 0.5 * wp
        return Z
    return fn


def build_terrain(col):
    nx, ny = 200, 900
    return heightfield(col, "Run_Slope", -13.0, 13.0, -55.0, 12.0, nx, ny, terrain_factory(nx, ny), material=get_snow_material())


def rest_z(obj, rot):
    R = Euler(tuple(rot), 'XYZ').to_matrix()
    return 0.0008 - min((R @ v.co).z for v in obj.data.vertices)


def build_shop(col, ground):
    zat = lambda x, y: ground.z(x, y, default=TOP_Z)
    shop = build_chalet(col, "Sled_Shop", (-2.1, 0.5, zat(-2.1, 0.5) - 0.003), rot_z=math.pi / 2, w=1.0, d=0.62, h=0.32, scale=1.5,
                        sign=["SLED", "SHOP"], mat_wall=(0.55, 0.22, 0.14), fdn=0.06)
    # rack with sleds leaning on the wall (index 2 is the hero sled)
    rack = []
    for k in range(6):
        y = 0.0 + k * 0.22 + (0.0 if k < 3 else 0.28)
        s = build_wooden_sled(col, f"Shop_Sled_{k}", scale=1.0, rope=False)
        s.rotation_euler = (-1.30, 0.0, -math.pi / 2)
        s.location = (-1.42, y, zat(-1.42, y) + rest_z(s, s.rotation_euler))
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


def _patch_material(name, rgb, soft=True, rough=0.9):
    from core.compat import srgb_to_linear
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = srgb_to_linear(rgb)
    bsdf.inputs['Roughness'].default_value = rough
    if not soft:
        nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    mix = nt.nodes.new('ShaderNodeMixShader')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    uv = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    pp = nt.nodes.new('ShaderNodeMath'); pp.operation = 'PINGPONG'; pp.inputs[1].default_value = 0.5
    mu = nt.nodes.new('ShaderNodeMath'); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = 2.0; mu.use_clamp = True
    ppx = nt.nodes.new('ShaderNodeMath'); ppx.operation = 'PINGPONG'; ppx.inputs[1].default_value = 0.5
    mux = nt.nodes.new('ShaderNodeMath'); mux.operation = 'MULTIPLY'; mux.inputs[1].default_value = 4.0; mux.use_clamp = True
    mn = nt.nodes.new('ShaderNodeMath'); mn.operation = 'MINIMUM'
    sm1 = nt.nodes.new('ShaderNodeMapRange'); sm1.interpolation_type = 'SMOOTHSTEP'
    nt.links.new(uv.outputs['UV'], sep.inputs['Vector'])
    nt.links.new(sep.outputs['Y'], pp.inputs[0])
    nt.links.new(pp.outputs['Value'], mu.inputs[0])
    nt.links.new(sep.outputs['X'], ppx.inputs[0])
    nt.links.new(ppx.outputs['Value'], mux.inputs[0])
    nt.links.new(mu.outputs['Value'], mn.inputs[0])
    nt.links.new(mux.outputs['Value'], mn.inputs[1])
    nt.links.new(mn.outputs['Value'], sm1.inputs['Value'])
    nt.links.new(sm1.outputs['Result'], mix.inputs['Fac'])
    nt.links.new(tr.outputs['BSDF'], mix.inputs[1])
    nt.links.new(bsdf.outputs['BSDF'], mix.inputs[2])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    try:
        mat.surface_render_method = 'DITHERED'
    except Exception:
        pass
    return mat


def build_kicker_marks(col, ground):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    for k, (sk, la, ld) in enumerate(zip(KICK_S, KICK_LA, KICK_LD)):
        half = (0.62, 0.72, 0.85)[k]
        def strip(s0, s1, h, mat, lift, rows=4, uv_soft=True):
            n = max(2, int(abs(s1 - s0) / 0.06))
            prev = None
            for i in range(n + 1):
                sa = s0 + (s1 - s0) * i / n
                p, d = _at(_PATH, _CUM, float(sa))
                rgt = Vector((d.y, -d.x, 0.0))
                row = []
                for j in range(rows + 1):
                    x = -h + 2 * h * j / rows
                    q = p + rgt * x
                    row.append(bm.verts.new((q.x, q.y, ground.z(q.x, q.y) + lift)))
                if prev:
                    for j in range(rows):
                        f = bm.faces.new([prev[j], prev[j + 1], row[j + 1], row[j]])
                        f.material_index = mat
                        for li, uvv in zip(f.loops, (((i - 1) / n, j / rows), ((i - 1) / n, (j + 1) / rows), (i / n, (j + 1) / rows), (i / n, j / rows))):
                            li[uvl].uv = uvv
                prev = row
        strip(sk - ld - 0.4, sk + la + 0.5, half * 1.15, 0, 0.0006, rows=10)
    me = bpy.data.meshes.new("Kicker_Marks_Mesh")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("Kicker_Marks", me)
    col.objects.link(obj)
    me.materials.append(_patch_material("Mat_Kicker_Pack", (0.55, 0.70, 0.95)))
    me.materials.append(_patch_material("Mat_Kicker_Lip", (0.95, 0.42, 0.06), soft=False, rough=0.6))
    me.materials.append(get_snow_material())
    obj.visible_shadow = False
    return obj


def build_flags_and_trees(col, ground, rng):
    # trail flags on both sides every ~1.4 BU
    for i, s in enumerate(np.arange(2.0, TRACK_L - 1.0, 1.4)):
        p, d = _at(_PATH, _CUM, float(s))
        rgt = Vector((d.y, -d.x, 0.0))
        for side, srgb in ((-1, (0.9, 0.15, 0.12)), (1, (0.15, 0.3, 0.9))):
            q = p + rgt * 0.95 * side
            build_trail_flag(col, f"Run_Flag_{i}_{'L' if side < 0 else 'R'}", (q.x, q.y, ground.z(q.x, q.y)), srgb=srgb)
    for k, (sk, la) in enumerate(zip(KICK_S, KICK_LA)):
        for j, sa in enumerate((sk + la, sk + 0.05)):
            p, d = _at(_PATH, _CUM, float(sa))
            rgt = Vector((d.y, -d.x, 0.0))
            for side in (-1, 1):
                q = p + rgt * 1.0 * side
                build_trail_flag(col, f"Kicker_Flag_{k}_{j}_{'L' if side < 0 else 'R'}", (q.x, q.y, ground.z(q.x, q.y)), srgb=(1.0, 0.45, 0.05), h=0.17)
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
    trees = [(o.location.x, o.location.y) for o in col.objects if o.name.startswith("S4Pine") and o.parent is None and o.location.z > -10.0]
    HALF = 0.70
    FALL_MAX = 1.6
    placed = []

    def ground_fp(x, y):
        zs = [ground.z(x - HALF + 2 * HALF * u / 4.0, y - HALF + 2 * HALF * v / 4.0, default=None) for u in range(5) for v in range(5)]
        if any(z is None for z in zs):
            return None
        return min(zs), max(zs)

    def ok_spot(x, y):
        if abs(x) < (1.5 if y < -43.5 else 3.0):
            return None
        fz = ground_fp(x, y)
        if fz is None or fz[1] - fz[0] > FALL_MAX:
            return None
        if any(math.hypot(x - tx, y - ty) < 1.1 for tx, ty in trees):
            return None
        if any(math.hypot(x - px, y - py) < 1.5 for px, py, _ in placed):
            return None
        if math.hypot(x - (STATION_X + 1.9), y + 41.3) < 2.6 or math.hypot(x - STATION_X, y + 41.3) < 2.0 or (abs(x - GONDOLA_X) < 1.1 and y > -45.0):
            return None
        return fz

    kept = moved = skipped = 0
    for i in range(16):
        x = -7.0 + 0.9 * i + rng.uniform(-0.2, 0.2)
        for row, yy in enumerate((-44.5, -46.5)):
            y = yy + rng.uniform(-0.3, 0.3)
            rot_draw = rng.choice((0, 180)) + rng.uniform(-8, 8)
            w, d, h, sc = rng.uniform(0.5, 0.8), rng.uniform(0.4, 0.55), rng.uniform(0.2, 0.32), rng.uniform(1.0, 1.5)
            mat = rng.choice(((0.40, 0.24, 0.13), (0.50, 0.30, 0.15), (0.33, 0.22, 0.16), (0.58, 0.24, 0.16)))
            if abs(x) < 1.0 and row == 0:
                continue
            spot, fz = None, ok_spot(x, y)
            if fz is not None:
                spot = (x, y, fz)
            else:
                best = None
                for dx in np.arange(-3.5, 3.51, 0.25):
                    for dy in np.arange(-3.5, 3.51, 0.25):
                        r = math.hypot(dx, dy)
                        if r > 3.5 or (best is not None and r >= best[0]):
                            continue
                        fz2 = ok_spot(x + float(dx), y + float(dy))
                        if fz2 is not None:
                            best = (r, x + float(dx), y + float(dy), fz2)
                if best is not None:
                    spot = (best[1], best[2], best[3])
                    moved += 1
            if spot is None:
                skipped += 1
                continue
            sx, sy, (lo, hi) = spot
            placed.append((sx, sy, lo))
            fall = hi - lo
            fx, fy = -math.copysign(1.0, sx), 0.35
            build_chalet(col, f"Valley_{i}_{row}", (sx, sy, 0.5 * (lo + hi) - 0.003), rot_z=math.atan2(fx, -fy) + math.radians(rot_draw % 8 - 4),
                         w=w, d=d, h=h, scale=sc, mat_wall=mat, fdn=0.10 + 0.5 * fall, base_mat=2)
            kept += 1
    print(f"[S04] valley village: {kept} houses ({moved} moved to flat ground), {skipped} dropped")


def _frame_of_s(s_fn, s, f_lo, f_hi):
    lo, hi = float(f_lo), float(f_hi)
    for _ in range(40):
        m = (lo + hi) / 2
        if s_fn(m) < s:
            lo = m
        else:
            hi = m
    return int(round((lo + hi) / 2))


TOWER_A_BUILD = list(np.arange(6.5, PLAN_L - 2.0, 5.5)) + [PLAN_L]


def build_gondola_line(col, ground, loop):
    """Cables (up line, down line, the two wheel arcs), heavy towers with snow drifts round their feet, the roofed bottom terminal and the two driven
    wheels on their posts (the bottom one in the station, the top one out of frame).  Returns (bottom wheel, top wheel)."""
    zat = lambda x, y: ground.z(x, y, default=0.0)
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
    NS = 900
    up = [lift_cable(k / float(NS)) for k in range(NS + 1)]
    sweep(up)
    sweep([p + Vector((loop.dx, 0, 0)) for p in up])
    top, bot = lift_cable(1.0), lift_cable(0.0)
    sweep([Vector((top.x + loop.R * (1 - math.cos(a)), top.y + loop.R * math.sin(a), top.z)) for a in np.linspace(0, math.pi, 14)])
    sweep([Vector((bot.x + loop.dx - loop.R * (1 - math.cos(a)), bot.y - loop.R * math.sin(a), bot.z)) for a in np.linspace(0, math.pi, 14)])
    cab_, _ = finalize_mesh(bm, "S04_Gondola_Cables", "S04_Gondola_Cables", col, smooth=True)
    bm.free()
    cab_.data.materials.append(get_matte_material("Mat_Cable", (0.07, 0.07, 0.08), rough=0.4, metallic=0.8))
    worst = 9.0
    for k in range(0, 401):
        s = k / 400.0
        if s * PLAN_L < 2.6:                                 # inside the terminal the floor is the deck
            continue
        for dx in (-0.2, 0.0, 0.2, loop.dx - 0.2, loop.dx, loop.dx + 0.2):
            p = lift_cable(s) + Vector((dx, 0, 0))
            worst = min(worst, p.z - CAB_DROP - zat(p.x, p.y))
    print(f"[S04] gondola: plan length {PLAN_L:.1f}, loop {loop.TOT:.1f}, min cabin-floor-to-snow clearance = {worst:.3f}")
    assert worst >= 0.15, f"gondola would hit the slope ({worst:.3f})"
    # heavy towers (+ one at the very top), a drift round the foot of every mast
    half = 0.85
    for k, a in enumerate(TOWER_A_BUILD):
        p = lift_cable(a / PLAN_L)
        p0, p2 = lift_cable(max(0.0, a / PLAN_L - 0.003)), lift_cable(min(1.0, a / PLAN_L + 0.003))
        hx, hy = p2.x - p0.x, p2.y - p0.y
        yaw = math.atan2(-hx, hy)
        ctr = Vector((p.x + loop.dx / 2.0, p.y, 0.0))
        ox, oy = math.cos(yaw), math.sin(yaw)
        zb = []
        for sgn in (-1.0, 1.0):
            mx, my = ctr.x + sgn * half * ox, ctr.y + sgn * half * oy
            g = min(zat(mx + dx, my + dy) for dx in (-0.25, 0.0, 0.25) for dy in (-0.25, 0.0, 0.25))
            zb.append(g - 0.10)
            build_drift(col, f"S04_Drift_{k}_{'L' if sgn < 0 else 'R'}", ground, mx, my, r=0.85 + 0.16 * min(p.z - g, 3.2), h=0.50 + 0.07 * min(p.z - g, 3.2), seed=10 * k + (1 if sgn < 0 else 2))
        sh = loop.dx / 2.0 * math.cos(yaw)
        build_heavy_tower(col, f"S04_Gondola_Tower_{k}", ctr.x, ctr.y, yaw, zb[0], zb[1], p.z + 0.02, half=half, sheaves=(-sh, sh))
    # the bottom terminal: roof, back and east wall, open on the west side (the heroes walk in to the cabin door there) and towards the mountain
    R = loop.R
    x0, x1 = bot.x - 0.70, bot.x + loop.dx + 0.43
    y_s, y_n = bot.y - R - 0.28, bot.y + 1.9
    zf = zat(bot.x + loop.dx / 2, bot.y)
    zr = bot.z + 0.52
    hh, zc = zr - zf + 0.4, (zr + zf - 0.4) / 2                 # posts: from below the snow up to the roof
    hw, zw = 0.70, zf + 0.15                                      # walls: only up to ~0.5 above the snow, the band under the roof stays open
    bm = bmesh.new()
    _box_to_bm(bm, (x1, (y_s + y_n) / 2, zw), (0.07, y_n - y_s, hw), 0)                       # east wall
    _box_to_bm(bm, ((x0 + x1) / 2, y_s, zw), (x1 - x0 + 0.07, 0.07, hw), 0)                   # back wall
    for xx in (x0, x1):
        for yy in (y_s + 0.035, y_n - 0.035):
            _box_to_bm(bm, (xx, yy, zc), (0.07, 0.07, hh), 0)                                  # corner posts
    _box_to_bm(bm, ((x0 + x1) / 2, (y_s + y_n) / 2, zr + 0.03), (x1 - x0 + 0.34, y_n - y_s + 0.30, 0.06), 1)        # roof slab
    t_wall, _ = finalize_mesh(bm, "S04_Gondola_Terminal", "S04_Gondola_Terminal", col, smooth=False)
    bm.free()
    t_wall.data.materials.append(get_matte_material("Mat_Terminal_Wall", (0.30, 0.30, 0.34), rough=0.6))
    t_wall.data.materials.append(get_snow_material())
    w_bot, _ = build_lift_wheel(col, "S04_Gondola_BullWheel_Bottom", bot.x + R, bot.y, bot.z, R, 0.0, post_r=0.040, plate_r=0.10)
    w_top, _ = build_lift_wheel(col, "S04_Gondola_BullWheel_Top", top.x + R, top.y, top.z, R, zat(top.x + R, top.y), post_r=0.07, plate_r=0.13, plate_h=0.05)
    return w_bot, w_top


def build_scene_04(hero_lib):
    animation.set_smooth(True)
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
    build_kicker_marks(col_env, ground)
    build_valley_village(col_env, ground, rng)
    # the bank at the bottom
    end = _PATH[-1]

    sun_data = bpy.data.lights.new("S04_Slope_Sun", type='SUN')
    sun_data.energy = 5.2
    sun_data.color = (1.0, 0.95, 0.88)
    sun_obj = bpy.data.objects.new("S04_Slope_Sun", sun_data)
    sun_obj.rotation_euler = (math.radians(46.0), math.radians(-24.0), math.radians(32.0))
    col_cams.objects.link(sun_obj)
    snow_objs = create_falling_snow_system(col_fx, "S04_Snow", seed=44, fall_speed=0.24, wind=(0.0, 0.16, 0.0))
    create_steam_volume_box(col_fx, "S04_Clouds", (0.0, 0.0, TOP_Z + 3.6), (18.0, 18.0, 1.6), density=9.0, rise_speed=0.02)
    create_steam_volume_box(col_fx, "S04_Shop_Smoke", (-2.1, 0.8, zat(-2.1, 0.8) + 0.75), (0.16, 0.16, 0.30), density=2.2, rise_speed=0.05)
    # ------------------------------------------------------------------ the hero sled + its run
    sled = rack[2]
    sled.name = "S04_Hero_Sled"
    sled_low = [v.co.copy() for v in sled.data.vertices][::3]

    def sit_z(x, y, rot, gf=None):
        gf = gf or zat
        R = Euler(tuple(rot), 'XYZ').to_matrix()
        need = gf(x, y)
        for cp in sled_low:
            w = R @ cp
            need = max(need, gf(x + w.x, y + w.y) - w.z)
        return need + 0.0008
    for i, r in enumerate(rack):
        if i != 2:
            pass
    F_PUSH0, F_PUSH1, F_RUN_END = 600, 690, 2050
    VP = 0.010                                              # push speed, BU / frame
    drop = lambda sf: TOP_Z - float(_profile_z(float(_at(_PATH, _CUM, sf * TRACK_L)[0].y)))
    kick_boost = lambda sf: 1.0 + 0.45 * sum(math.exp(-((sf * TRACK_L - (sk_ - 2.2)) / 1.9) ** 2) for sk_ in KICK_S)
    # steady braking (constant deceleration) over the last 9 % of the track: the sled keeps its pace almost to the end and
    # stops within a few seconds instead of crawling there for 15
    brake = lambda sf: 1.0 if sf < 0.91 else max(0.12, math.sqrt((1.0 - sf) / 0.09))
    v_rel = lambda sf: kick_boost(sf) * (0.55 + 1.0 * math.sqrt(max(0.0, drop(sf)) / 6.0)) * brake(sf)
    s_fn = make_speed_fn(F_PUSH0, F_RUN_END, TRACK_L, v_rel, push=(F_PUSH1, VP))
    run = RiderPath(TRACK, F_PUSH0, F_RUN_END, s_fn=s_fn)
    airs = []
    for k, (sk, hk) in enumerate(zip(KICK_S, KICK_H)):
        fl = _frame_of_s(s_fn, sk, F_PUSH0, F_RUN_END)
        dur = (26, 34, 48)[k]
        airs.append({'f0': fl, 'f1': fl + dur, 'h': (0.08, 0.12, 0.22)[k], 'spin': 0.0, 'yaw_swing': (0.0, 0.40, 0.50)[k], 'pitch': (0.0, 0.0, -0.25)[k], 'ball': True})
    print("[S04] kicker frames:", [(a['f0'], a['f1']) for a in airs])
    poses = {}

    # ---- stage A: pull out of the rack, drag to the start (sled keyed by hand) ----
    set_key_interp('BEZIER')
    rack_pos = Vector(sled.location)
    p_stand = Vector((-1.05, 0.55, 0.0))
    # --- heroes ---
    rig_pigeon, _ = hero_lib.spawn_pigeon(scene, col_chars, "S04", location=(0.2, 1.4, TOP_Z), rot_z=0.0)
    rig_capy, _ = hero_lib.spawn_capybara(scene, col_chars, "S04", location=(1.3, 2.4, TOP_Z), rot_z=0.0)
    rig_hat, _ = hero_lib.spawn_hat(scene, col_chars, "S04")
    rig_poncho, _ = hero_lib.spawn_poncho(scene, col_chars, "S04")
    attach_hat_to_pigeon(rig_hat, rig_pigeon, influence=1.0)
    attach_poncho_to_capybara(rig_poncho, rig_capy, influence=1.0)
    P = Actor(rig_pigeon, "pigeon", (0.2, 1.4), -math.pi * 1.2, ground)
    C = Actor(rig_capy, "capy", (1.3, 2.4), math.pi * 0.8, ground)
    P.idle(first, 150)
    C.idle(first, 150)
    GRAB = (rack_pos.x + 0.17, rack_pos.y)
    P.walk(151, 298, [GRAB])
    P.idle(299, 319, yaw=-math.pi / 2, turn_frames=17)
    C.walk(171, 300, [(0.65, 0.55)])
    C.idle(301, 404, yaw=C.face((-1.1, 0.5)))
    timing.add_event("steps", 151, dur=140)
    f_a, f_b = 328, 362
    GAP = 0.21
    flat = Vector((GRAB[0] + 0.27 - GAP, rack_pos.y, 0.0))
    flat.z = zat(flat.x, flat.y)
    kf_obj(sled, first, loc=tuple(rack_pos), rot=(-1.30, 0, -math.pi / 2))
    kf_obj(sled, f_a, loc=tuple(rack_pos), rot=(-1.30, 0, -math.pi / 2))
    sm_ = lambda x_: (lambda c_: c_ * c_ * c_ * (c_ * (6 * c_ - 15) + 10))(max(0.0, min(1.0, x_)))
    for f in range(f_a - 8, f_b + 1, 2):
        u = (f - f_a) / float(f_b - f_a)
        px = GRAB[0] + 0.27 * sm_(u)
        ph = (f - f_a) * 0.48
        kf_obj(rig_pigeon, f, loc=(px, GRAB[1], zat(px, GRAB[1])), rot=(0.0, 0.0, -math.pi / 2))
        if f >= f_a:
            kf_bone(rig_pigeon, "leg.L", f, rot=(0.35 * math.sin(ph), 0.0, 0.0))
            kf_bone(rig_pigeon, "leg.R", f, rot=(-0.35 * math.sin(ph), 0.0, 0.0))
        if f > f_a:
            er = sm_((u - 0.10) / 0.90)
            rot_ = (-1.30 * (1 - er), 0.0, -math.pi / 2)
            off = 0.17 + (GAP - 0.17) * er
            sx_ = px - off
            kf_obj(sled, f, loc=(sx_, GRAB[1], sit_z(sx_, GRAB[1], rot_)), rot=rot_)
    timing.add_event("land", f_b, dur=10)
    P.pos = (GRAB[0] + 0.27, GRAB[1], 0.0)
    P.yaw = -math.pi / 2
    launch = Vector((0.0, -0.7, zat(0.0, -0.7)))
    F_PV, F0, F1 = 412, 418, 504
    wps = [(-0.70, 0.33), (-0.42, 0.20), (-0.20, 0.05), (-0.06, -0.12), (0.0, -0.30), (0.0, -0.49)]
    yaw_t = math.atan2(wps[0][0] - P.pos[0], -(wps[0][1] - P.pos[1]))
    for f in range(f_b + 2, F_PV + 1, 2):
        u = (lambda c_: c_ * c_ * c_ * (c_ * (6 * c_ - 15) + 10))((f - f_b - 2) / float(F_PV - f_b - 2))
        kf_obj(rig_pigeon, f, loc=(P.pos[0], P.pos[1], zat(P.pos[0], P.pos[1])), rot=(0.0, 0.0, -math.pi / 2 + (yaw_t + math.pi / 2) * u))
        kf_bone(rig_pigeon, "leg.L", f, rot=(0.0, 0.0, 0.0))
        kf_bone(rig_pigeon, "leg.R", f, rot=(0.0, 0.0, 0.0))
    P.yaw = yaw_t
    last_p = P.walk(F0, F1, wps, step_frames=2)
    P.pos = (last_p[0], last_p[1], 0.0)
    P.yaw = last_p[3]
    for f in range(F1 + 6, F_PUSH0 - 8, 6):
        kf_obj(rig_pigeon, f, loc=(0.0, -0.49, zat(0.0, -0.49)), rot=(0.0, 0.0, 0.0))
    clear_bone_keys(rig_pigeon, ("wing_upper.L", "wing_upper.R"), f_a - 26, F_PUSH1 - 4)     # (the walk swings the wings too)
    for f in range(f_a - 26, F_PUSH1 - 4, 6):
        k_ = sm_((f - (f_a - 26)) / 26.0) * sm_((F_PUSH1 - 4 - f) / 24.0)
        sw = 0.02 * math.sin(f * 0.09) * k_
        back_ = -0.20 * sm_((f - f_a + 4) / 16.0) * (1 - sm_((f - f_b) / 22.0)) + 0.14 * sm_((f - f_b) / 22.0)
        kf_bone(rig_pigeon, "wing_upper.L", f, rot=(0.95 * k_ + sw, -0.10 * k_, 0.0))
        kf_bone(rig_pigeon, "wing_upper.R", f, rot=(0.95 * k_ - sw, 0.10 * k_, 0.0))
        kf_bone(rig_pigeon, "pelvis", f, rot=(back_ * k_, 0.0, 0.0))
    from core.compat import _fcurves_of
    fcs = {(fc.data_path, fc.array_index): fc for fc in _fcurves_of(rig_pigeon)}
    px_, py_, pr_ = fcs[("location", 0)], fcs[("location", 1)], fcs[("rotation_euler", 2)]
    fr_ = list(range(f_b + 2, F1 + 1, 2))
    yaw_raw = [pr_.evaluate(f) for f in fr_]
    yaw_s = []
    for i in range(len(yaw_raw)):
        lo, hi = max(0, i - 7), min(len(yaw_raw), i + 8)
        yaw_s.append(sum(yaw_raw[lo:hi]) / (hi - lo))
    for f, yw in zip(fr_, yaw_s):
        qx = px_.evaluate(f) + math.sin(yw) * GAP
        qy = py_.evaluate(f) - math.cos(yw) * GAP
        yw *= 1.0 - sm_((f - (F1 - 14)) / 14.0)
        qx = px_.evaluate(f) + math.sin(yw) * GAP
        qy = py_.evaluate(f) - math.cos(yw) * GAP
        kf_obj(sled, f, loc=(qx, qy, sit_z(qx, qy, (0.0, 0.0, yw))), rot=(0.0, 0.0, yw))
    kf_obj(sled, F1 + 4, loc=tuple(launch), rot=(0.0, 0.0, 0.0))
    kf_obj(sled, F_PUSH0, loc=tuple(launch), rot=(0.0, 0.0, 0.0))
    C.walk(404, 510, [(0.24, -0.64)])
    CAPY_L = (0.0, -0.058, 0.0425)          # far enough forward that the feet of the pigeon (they reach y = -0.010) stay clear of the poncho
    PIG_L = (0.0, 0.043, 0.0425)
    _pk = {}

    def pz(f):
        if len(_pk.get('keys', ())) != len(poses):
            _pk['keys'] = sorted(poses)
        ks = _pk['keys']
        f = min(max(float(f), ks[0]), ks[-1])
        import bisect
        j = bisect.bisect_right(ks, f)
        if j >= len(ks):
            return poses[ks[-1]]
        k0, k1 = ks[j - 1], ks[j]
        t = (f - k0) / float(max(1, k1 - k0))
        p0, p1 = poses[k0], poses[k1]
        loc = tuple(p0[0][i] + (p1[0][i] - p0[0][i]) * t for i in range(3))
        rot = tuple(p0[1][i] + (p1[1][i] - p0[1][i]) * t for i in range(3))
        return (loc, rot)

    def sled_world(f, loc):
        pp = pz(f)
        return Matrix.LocRotScale(Vector(pp[0]), Euler(pp[1], 'XYZ'), None) @ Vector(loc)
    # static pose of the sled while parked
    parked_M = Matrix.Translation(launch)
    cap_a = Vector((C.pos[0], C.pos[1], zat(C.pos[0], C.pos[1])))
    cap_b = launch + Vector(CAPY_L)
    CB0 = 514
    cap_yaw0 = C.yaw
    for f in range(CB0, CB0 + 12, 2):
        u = (f - CB0) / 10.0
        kf_obj(rig_capy, f, loc=tuple(cap_a), rot=(0, 0, cap_yaw0))
        pose_capybara_seated(rig_capy, f, lean=0.16 * sm_(u), foot_tuck=-0.10 * sm_(u))
        kf_bone(rig_capy, "arm.L", f, rot=(-0.5 * sm_(u), 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-0.5 * sm_(u), 0.0, 0.0))
    T0, T1 = CB0 + 12, CB0 + 62
    hop_ = lambda u0, u1, u: math.sin(math.pi * max(0.0, min(1.0, (u - u0) / (u1 - u0))))
    p1 = Vector((launch.x + 0.15, launch.y - 0.050, cap_a.z))
    for f in range(T0, T1 + 1, 2):
        u = (f - T0) / float(T1 - T0)
        px_ = sm_(u / 0.25)
        pm_ = sm_((u - 0.25) / 0.60)
        base = cap_a.lerp(p1, px_) if u < 0.25 else p1.lerp(cap_b, pm_)
        rise = cap_b.z - cap_a.z
        z_ = cap_a.z + rise * (0.38 * sm_((u - 0.10) / 0.28) + 0.62 * sm_((u - 0.50) / 0.30))
        z_ += 0.006 * math.sin((u - 0.38) * 20.0) * hop_(0.38, 0.52, u)
        z_ += 0.022 * hop_(0.52, 0.92, u)
        tip = -0.42 * sm_((u - 0.08) / 0.22) * (1 - sm_((u - 0.55) / 0.30))
        yaw = cap_yaw0 * (1 - sm_((u - 0.40) / 0.45))
        kf_obj(rig_capy, f, loc=(base.x, base.y, z_), rot=(tip, 0, yaw))
        pose_capybara_seated(rig_capy, f, lean=0.16 * (1 - sm_((u - 0.55) / 0.35)) + 0.04 * sm_((u - 0.55) / 0.35), foot_tuck=-0.10 + 0.55 * sm_((u - 0.55) / 0.35))
        reach = sm_(u / 0.18) * (1 - sm_((u - 0.55) / 0.30))
        kf_bone(rig_capy, "arm.L", f, rot=(-1.0 * reach - 0.22 * (1 - reach), 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-1.0 * reach - 0.22 * (1 - reach), 0.0, 0.0))
        kf_bone(rig_capy, "foot.L", f, rot=(-0.10 - 0.80 * hop_(0.12, 0.38, u) - 0.45 * sm_((u - 0.6) / 0.3), 0.0, 0.0))
        kf_bone(rig_capy, "foot.R", f, rot=(-0.10 - 0.80 * hop_(0.30, 0.56, u) - 0.45 * sm_((u - 0.6) / 0.3), 0.0, 0.0))
        kf_bone(rig_capy, "head", f, rot=(0.10 * (1 - sm_((u - 0.5) / 0.3)), 0.0, 0.0))
    for k, (dt, ln, ft) in enumerate(((4, 0.14, 0.60), (9, -0.02, 0.50), (15, 0.06, 0.45), (22, 0.04, 0.45))):
        pose_capybara_seated(rig_capy, T1 + dt, lean=ln, foot_tuck=ft)
        kf_obj(rig_capy, T1 + dt, loc=tuple(cap_b + Vector((0, 0, -0.006 if k == 0 else 0.0))), rot=(0, 0, 0))
        kf_bone(rig_capy, "arm.L", T1 + dt, rot=(-0.22, 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", T1 + dt, rot=(-0.22, 0.0, 0.0))
    # --- ride: the sled follows the path from F_PUSH0 on ---
    animate_rider(sled, ground, TRACK, F_PUSH0, F_RUN_END, s_fn=s_fn, step=3, carve=0.30, air=airs, hide_outside=False, poses=poses, clear=sled_low, roll_pts=((-0.045, -0.064, 0.0), (0.045, -0.064, 0.0)), soft=2.2)
    build_snow_track(col_fx, "S04_Track", poses, ground, [-0.045, 0.045], F_PUSH0, F_RUN_END, timing.total())
    create_snow_spray(col_fx, "S04_Sled_Spray", poses, ground, F_PUSH0, F_RUN_END, [(-0.045, 0.10, 0.0), (0.045, 0.10, 0.0)], timing.total(), persist=True)
    create_snow_spray(col_fx, "S04_Drag_Spray", poses, ground, F_PUSH0, F_PUSH1 + 20, [(-0.045, 0.10, 0.0), (0.045, 0.10, 0.0)], timing.total(), persist=True, crawl=7.0)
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
    PIG_JUMP0, PIG_JUMP1 = F_PUSH1 - 6, F_PUSH1 + 28
    def push_pos(f):
        q = run.pos(f)
        d = run.dir(f)
        d = Vector((d.x, d.y, 0.0)).normalized()
        return Vector((q.x - d.x * GAP, q.y - d.y * GAP, 0.0)), math.atan2(d.x, -d.y)
    pp0, yw0 = push_pos(F_PUSH0)
    from core.compat import _fcurves_of as _fco
    for fc in _fco(rig_pigeon):
        if fc.data_path == "location" or fc.data_path == "rotation_euler":
            kps_ = fc.keyframe_points
            for i_ in reversed(range(len(kps_))):
                if F_PUSH0 - 85 <= kps_[i_].co.x < F_PUSH0:
                    kps_.remove(kps_[i_])
            fc.update()
    set_key_interp('BEZIER')                    # (the constraint keys above leave 'CONSTANT' behind: the pigeon then ran in steps, one jump every 2nd frame)
    for f in range(F_PUSH0 - 80, F_PUSH0, 6):
        kf_obj(rig_pigeon, f, loc=(pp0.x, pp0.y, zat(pp0.x, pp0.y)), rot=(0.0, 0.0, yw0))
    dist_ = 0.0
    prev_ = push_pos(F_PUSH0)[0]
    for f in range(F_PUSH0, PIG_JUMP0 + 1, 2):
        pp_, yw_ = push_pos(f)
        dist_ += (pp_ - prev_).length
        prev_ = pp_
        ph = dist_ / 0.066 * math.pi
        env = min(1.0, (f - F_PUSH0) / 8.0)
        lift_ = 0.0135 + 0.003 * env
        kf_obj(rig_pigeon, f, loc=(pp_.x, pp_.y, zat(pp_.x, pp_.y) + lift_ + math.sin(ph) ** 2 * 0.0035 * env), rot=(0.0, math.sin(ph) * 0.06 * env, yw_))
        kf_bone(rig_pigeon, "leg.L", f, rot=(math.sin(ph) * 0.40 * env, 0.0, 0.0))
        kf_bone(rig_pigeon, "leg.R", f, rot=(-math.sin(ph) * 0.40 * env, 0.0, 0.0))
        kf_bone(rig_pigeon, "foot.L", f, rot=(-math.sin(ph) * 0.22 * env, 0.0, 0.0))
        kf_bone(rig_pigeon, "foot.R", f, rot=(math.sin(ph) * 0.22 * env, 0.0, 0.0))
    from mathutils.bvhtree import BVHTree as _BVH
    _pig_mesh = next(o for o in scene.objects if o.type == 'MESH' and o.name.startswith("Pigeon_Plush") and "S04" in o.name)
    _gi = {g.name: g.index for g in _pig_mesh.vertex_groups}
    _foot_ids = [i for i, v in enumerate(_pig_mesh.data.vertices)
                 if any(g.group in (_gi["foot.L"], _gi["leg.L"], _gi["foot.R"], _gi["leg.R"]) and g.weight > 0.5 for g in v.groups)]
    _terr = slope.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    _terr.transform(slope.matrix_world)
    _tb = _BVH.FromPolygons([v.co[:] for v in _terr.vertices], [p.vertices[:] for p in _terr.polygons])
    _dz = []
    for f in range(F_PUSH0, PIG_JUMP0 + 1, 2):
        scene.frame_set(timing.T(f))
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = _pig_mesh.evaluated_get(dg_)
        me_ = ev_.to_mesh()
        W_ = ev_.matrix_world
        gap = 9.0
        for i in _foot_ids:
            v = W_ @ me_.vertices[i].co
            h = _tb.ray_cast(Vector((v.x, v.y, v.z + 1.0)), Vector((0, 0, -1)), 3.0)
            if h[0] is not None:
                gap = min(gap, v.z - h[0].z)
        ev_.to_mesh_clear()
        _dz.append((f, gap - 0.0015 if gap < 9.0 else 0.0))
    slope.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    _sm = [min(d for _, d in _dz[max(0, i - 3):i + 4]) for i in range(len(_dz))]                 # lowest foot of the step: no foot sinks in ...
    for _ in range(3):                                                                              # ... and the correction itself is smooth (no jitter)
        _sm = [sum(_sm[max(0, i - 3):i + 4]) / len(_sm[max(0, i - 3):i + 4]) for i in range(len(_sm))]
    for f, dzf in zip([d[0] for d in _dz], _sm):
        scene.frame_set(timing.T(f))
        cur = rig_pigeon.location.copy()
        kf_obj(rig_pigeon, f, loc=(cur.x, cur.y, cur.z - dzf))
    scene.frame_set(timing.T(first))
    pa = push_pos(PIG_JUMP0)[0]
    pa.z = zat(pa.x, pa.y) + 0.0165
    ya = push_pos(PIG_JUMP0)[1]
    M_s = lambda f_: Matrix.LocRotScale(Vector(pz(f_)[0]), Euler(pz(f_)[1], 'XYZ'), None)
    pa_full = Vector((pa.x, pa.y, pa.z))
    l0 = M_s(PIG_JUMP0).inverted() @ pa_full
    PIGL = Vector(PIG_L)
    e_start = Vector((0.0, 0.0, ya))
    for f in range(PIG_JUMP0, PIG_JUMP1 + 1):
        u = (f - PIG_JUMP0) / float(PIG_JUMP1 - PIG_JUMP0)
        e_ = sm_(u)
        arc = 0.085 * math.sin(math.pi * u) ** 2.0
        sit = -0.004 * sm_((u - 0.80) / 0.20)
        loc_l = l0.lerp(PIGL, e_) + Vector((0.0, 0.0, arc + sit))
        wpos = M_s(min(f, F_RUN_END)) @ loc_l
        se = Vector(pz(min(f, F_RUN_END))[1])
        rot_ = e_start.lerp(se, sm_((u - 0.15) / 0.85))
        kf_obj(rig_pigeon, f, loc=tuple(wpos), rot=tuple(rot_))
    set_key_interp('BEZIER')
    legL0, footL0 = math.sin(ph) * 0.40 * env, -math.sin(ph) * 0.22 * env
    for f in range(PIG_JUMP0, PIG_JUMP1 + 1, 2):
        u = (f - PIG_JUMP0) / float(PIG_JUMP1 - PIG_JUMP0)
        w_ = sm_(min(1.0, u * 1.25))
        tuck = -0.30 * math.sin(math.pi * min(1.0, u * 1.1)) ** 1.5
        kf_bone(rig_pigeon, "leg.L", f, rot=(legL0 * (1 - w_) - 1.18 * w_ + tuck, 0.0, 0.0))
        kf_bone(rig_pigeon, "leg.R", f, rot=(-legL0 * (1 - w_) - 1.18 * w_ + tuck, 0.0, 0.0))
        kf_bone(rig_pigeon, "foot.L", f, rot=(footL0 * (1 - w_) + 0.45 * w_, 0.0, 0.0))
        kf_bone(rig_pigeon, "foot.R", f, rot=(-footL0 * (1 - w_) + 0.45 * w_, 0.0, 0.0))
    pose_pigeon_seated(rig_pigeon, PIG_JUMP1, leg_angle=1.18, lean=0.08, drop=0.012)
    con = rig_pigeon.constraints.new('CHILD_OF')
    con.name = "RideSled"
    con.target = sled
    con.inverse_matrix = Matrix.LocRotScale(Vector(pz(PIG_JUMP1)[0]), Euler(pz(PIG_JUMP1)[1], 'XYZ'), None).inverted()
    kf_constraint(rig_pigeon, "RideSled", first, 0.0)
    kf_constraint(rig_pigeon, "RideSled", PIG_JUMP1, 1.0)
    kf_obj(rig_pigeon, PIG_JUMP1, loc=tuple(sled_world(PIG_JUMP1, PIG_L)), rot=tuple(pz(PIG_JUMP1)[1]))
    # ride animation: wind in the feathers / ears, leaning and cheering in the air
    def _impact(f):
        v = 0.0
        for a_ in airs:
            d_ = f - a_['f1']
            if 0 <= d_ <= 30:
                v = max(v, math.exp(-d_ / 4.5) * (1.0 - math.exp(-(d_ + 0.5) / 1.1)))
        return v
    ride_f = sorted(set(range(PIG_JUMP1 + 6, F_RUN_END + 1, 6)) | {f_ for a_ in airs for f_ in range(a_['f1'] - 2, a_['f1'] + 31, 2)})
    for f in ride_f:
        sec = f / 24.0
        in_air = any(a['f0'] - 2 <= f <= a['f1'] + 4 for a in airs)
        imp = _impact(f)
        pose_pigeon_seated(rig_pigeon, f, leg_angle=1.18, lean=0.08 + 0.05 * math.sin(sec * 1.3) + 0.16 * imp, drop=0.012 + 0.010 * imp, wing_spread=0.12 + (0.55 if in_air else 0.12 * math.sin(sec * 3.0) ** 2))
        pose_capybara_seated(rig_capy, f, lean=0.04 + 0.05 * math.sin(sec * 0.9) + 0.12 * imp, foot_tuck=0.45 + (0.4 if in_air else 0.0))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.35 * math.sin(sec * 9.0), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.35 * math.sin(sec * 9.0 + 1), 0.0))
        kf_bone(rig_capy, "arm.L", f, rot=(-0.8 if in_air else -0.22, 0.0, 0.0))
        kf_bone(rig_capy, "arm.R", f, rot=(-0.8 if in_air else -0.22, 0.0, 0.0))

    # ------------------------------------------------------------------ NEW ENDING: park the sled, walk to the gondola, ride up
    E0 = F_RUN_END
    W_ = 70                                  # the walk to the station takes that much longer than it used to (calm steps)
    zs = lambda x, y: ground.z(x, y, default=0.0)
    M_end = Matrix.LocRotScale(Vector(pz(E0)[0]), Euler(pz(E0)[1], 'XYZ'), None)
    sled_end = Vector(pz(E0)[0])
    for f in range(E0 + 3, E0 + 124, 6):                           # the sled stays where it stopped (until the pigeon pushes it at FP0)
        kf_obj(sled, f, loc=tuple(sled_end), rot=tuple(pz(E0)[1]))
    def world_of(f_att, local):
        Ma = Matrix.LocRotScale(Vector(pz(f_att)[0]), Euler(pz(f_att)[1], 'XYZ'), None)
        W = M_end @ Ma.inverted() @ Matrix.Translation(Vector(local))
        return W.to_translation(), W.to_euler('XYZ')
    wc, ec = world_of(F_PUSH0, cap_b)
    wp, ep = world_of(PIG_JUMP1, tuple(sled_world(PIG_JUMP1, PIG_L)))
    STAT = Vector((STATION_X, STAT_Y, 0.0))
    STAT.z = zs(STAT.x, STAT.y) + 0.012
    # gondola deck: a solid plank platform sunk into the flat pad; the heroes walk on it (ground sampler includes it)
    bm = bmesh.new()
    _box_to_bm(bm, (0.0, 0.0, -0.010), (1.9, 2.4, 0.036), 0)
    deck = _finish(col_env, bm, "S04_Gondola_Deck", [get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22))],
                   loc=(STAT.x + 0.15, STAT.y - 0.2, STAT.z - 0.012))
    gz2 = GroundSampler([slope, deck])
    zs = lambda x, y: gz2.z(x, y, default=0.0)
    P.g = C.g = gz2
    trees = [o for o in bpy.data.objects if o.name.startswith("S4Pine_") and "Master" not in o.name and o.users_scene and o.users_scene[0] is scene]
    setup_line_heights(ground)
    cx_, cy_ = LINE_X[::5] + DOWN_DX / 2.0, LINE_Y[::5]
    cfl_ = LINE_Z[::5] - CAB_DROP
    ca_ = LINE_A[::5]
    TOWER_A = TOWER_A_BUILD
    tw_pts = [(float(np.interp(a_, LINE_A, LINE_X)) + DOWN_DX / 2.0, float(np.interp(a_, LINE_A, LINE_Y))) for a_ in TOWER_A]
    cleared = 0
    for o_ in trees:
        loc_ = o_.matrix_world.translation
        d2_ = (cx_ - loc_.x) ** 2 + (cy_ - loc_.y) ** 2
        i_ = int(d2_.argmin())
        near_tw = any(math.hypot(loc_.x - tx, loc_.y - ty) < 1.7 for tx, ty in tw_pts)
        near_st = ca_[i_] < 3.5 and d2_[i_] < 2.6 ** 2
        under = d2_[i_] < 1.15 ** 2 and cfl_[i_] < loc_.z + 1.3 * o_.scale.x + 0.25
        if near_tw or near_st or under:
            o_.scale = (0.0001,) * 3
            cleared += 1
    print(f"[S04] trees cleared (under the cabins / at the towers / at the station): {cleared}")
    def dismount(rig, f_d, w, e, to, f_land, arc=0.05, fwd=0.0):
        """hop off to the side: first up and over the edge of the sled, only then down (a plain arc cut through the deck and the runner)"""
        kf_constraint(rig, "RideSled", f_d - 1, 1.0)
        kf_constraint(rig, "RideSled", f_d, 0.0)
        set_key_interp('BEZIER')                # (the constraint keys leave 'CONSTANT' behind)
        kf_obj(rig, f_d, loc=tuple(w), rot=(0, 0, e.z))
        for k in range(0, f_land - f_d + 1, 2):
            u = k / float(f_land - f_d)
            ex, ez = sm_(u / 0.72), sm_((u - 0.42) / 0.58)
            pos = Vector((w.x + (to[0] - w.x) * ex, w.y + (to[1] - w.y) * ex, w.z + (to[2] - w.z) * ez + arc * sm_(u / 0.30) * (1.0 - ez))) + ahead * (fwd * sm_(u / 0.16) * (1.0 - ez))      # (fwd: the tail clears the handle)
            kf_obj(rig, f_d + k, loc=tuple(pos), rot=(0, 0, e.z))
    side = Vector((M_end.col[0][0], M_end.col[0][1], 0.0)).normalized()          # the sled's right
    ahead = Vector((-M_end.col[1][0], -M_end.col[1][1], 0.0)).normalized()       # its front
    cap_land = sled_end - side * 0.17
    pig_land = sled_end + side * 0.16 + Vector((0, 0.05, 0))
    cap_land.z = zs(cap_land.x, cap_land.y)
    pig_land.z = zs(pig_land.x, pig_land.y)
    dismount(rig_capy, E0 + 20, wc, ec, cap_land, E0 + 50, 0.05)
    dismount(rig_pigeon, E0 + 34, wp, ep, pig_land, E0 + 64, 0.07, 0.05)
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
    P.idle(E0 + 71, E0 + 80, head_pitch=0.10)
    C.idle(E0 + 51, E0 + 100, yaw=C.face((sled_end.x, sled_end.y)), turn_frames=28, head_pitch=0.10)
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
    PARK = RACK + Vector((0.0, 0.17, 0.0))
    dirv = (PARK - sled_end)
    dirv.z = 0.0
    L_push = dirv.length
    dirv.normalize()
    yaw_sled = math.atan2(dirv.x, -dirv.y)
    FP0, FP1 = E0 + 124, E0 + 250
    run_pts = [Vector(v.co) for v in sled.data.vertices if v.co.z < 0.03]
    def _slide(f_):
        u_ = (f_ - FP0) / float(FP1 - FP0)
        e_ = u_ * u_ * (3 - 2 * u_)
        return sled_end + dirv * (L_push * e_), u_
    def _best_pitch(q_, yaw_):
        best_ = (9e9, 0.0)
        for k_ in range(-30, 31):
            al_ = k_ * 0.01
            R_ = Euler((al_, 0.0, yaw_), 'XYZ').to_matrix()
            ws_ = [R_ @ p_ for p_ in run_pts]
            gs_ = [zs(q_.x + w_.x, q_.y + w_.y) for w_ in ws_]
            zz_ = max(g_ - w_.z for g_, w_ in zip(gs_, ws_))
            cost_ = sum(zz_ + w_.z - g_ for g_, w_ in zip(gs_, ws_)) / len(ws_)
            if cost_ < best_[0]:
                best_ = (cost_, al_)
        return best_[1]
    yaw_of = {}
    for f in range(FP0, FP1 + 1, 1):
        u = (f - FP0) / float(FP1 - FP0)
        sm = lambda x_: (lambda c_: c_ * c_ * (3 - 2 * c_))(max(0.0, min(1.0, x_)))
        yw0 = pz(E0)[1][2]
        yw0 += 2 * math.pi * round((yaw_sled - yw0) / (2 * math.pi))
        yaw_of[f] = (yw0 + (yaw_sled - yw0) * sm(u * 4.0)) * (1.0 - sm((u - 0.55) / 0.45))
    pitch_of = {}
    for f in range(FP0, FP1 + 1, 2):
        q_, _u = _slide(f)
        pitch_of[f] = _best_pitch(q_, yaw_of[f])
    fk = sorted(pitch_of)
    for i_, f in enumerate(fk):
        nb = [pitch_of[g] for g in fk[max(0, i_ - 2): i_ + 3]]
        pitch_of[f] = sum(nb) / len(nb)
    for f in range(FP0, FP1 + 1, 1):
        q, u = _slide(f)
        sm = lambda x_: (lambda c_: c_ * c_ * (3 - 2 * c_))(max(0.0, min(1.0, x_)))
        ks_ = min(fk, key=lambda g: abs(g - f))
        pitch_k = pitch_of[ks_] * (1.0 - sm((u - 0.80) / 0.20))
        kf_obj(sled, f, loc=(q.x, q.y, sit_z(q.x, q.y, (pitch_k, 0, yaw_of[f]), zs)), rot=(pitch_k, 0, yaw_of[f]))
    behind = lambda e_: sled_end + dirv * (L_push * e_) - dirv * 0.27
    pp = [behind(k / 6.0) for k in range(0, 7)]
    pb_ = pp[0] - dirv * 0.10                                  # round the back of the sled, then up to the handle
    P.walk(E0 + 81, FP0 - 1, [(pb_.x, pb_.y), (pp[0].x, pp[0].y)])
    P.walk(FP0, FP1, [(q.x, q.y) for q in pp[1:]], step_frames=2)
    kf_obj(sled, FP1 + 3, loc=(PARK.x, PARK.y, zs(PARK.x, PARK.y)), rot=(0, 0, 0))
    for f in range(FP1 + 36, last + 1, 40):
        kf_obj(sled, f, loc=(PARK.x, PARK.y, zs(PARK.x, PARK.y)), rot=(0, 0, 0))
    # the heroes walk over to the lower gondola station
    DOOR_X = STAT.x - 0.17
    C.walk(E0 + 105, E0 + 270 + W_, [(1.2, -40.6), (DOOR_X - 0.20, STAT.y - 0.02)], step_frames=2)
    P.walk(FP1 + 3, E0 + 305 + W_, [(1.4, -41.2), (DOOR_X - 0.26, STAT.y + 0.05)], step_frames=2)
    timing.add_event("steps", E0 + 105, dur=170 + W_)
    # station + cabin
    CH_X, CH_SC = STAT.x + 1.9, 1.5
    fp_ = [zs(CH_X + dx_, STAT.y + dy_) for dx_ in (-0.52, 0.0, 0.52) for dy_ in (-0.83, -0.42, 0.0, 0.42, 0.83)]
    ch_hi, ch_lo = max(fp_), min(fp_)
    build_chalet(col_env, "S04_Gondola_Station", (CH_X, STAT.y, ch_hi - 0.02), rot_z=-math.pi / 2,
                 w=1.1, d=0.7, h=0.36, scale=CH_SC, sign=["GONDOLA"], mat_wall=(0.30, 0.30, 0.34),
                 fdn=(ch_hi - ch_lo + 0.08) / CH_SC, base_mat=2, drop=(ch_hi - ch_lo + 0.08) / CH_SC)
    # ------------------------------------------------------------------ the gondola: an endless cable loop with a train of cabins; the hero cabin
    # is one of them (red): it brakes round the bull wheel, stands in the station while the heroes board and then rejoins the traffic.
    cab = build_gondola_cabin(col_chars, "S04_Cabin", (0.80, 0.10, 0.10), tight=True, doorway=True)      # the very same cabin as in scene 5 (match close-up)
    V = CAB_CRUISE                                  # = the cabin speed of scene 5 (0.9 BU/s), measured along the 3-D cable like there
    V_T = 0.7 * V                                   # the traffic (all cabins, the wheels, the hero cabin until it brakes) runs 30 % slower
    T_DEP = E0 + 410 + W_
    T_DEC0, T_STOP = E0 + 130 + W_, E0 + 250 + W_   # the hero cabin brakes from T_DEC0 and stands from T_STOP to T_DEP (the doors open at D_OPEN0)
    LOOP = CableLoop(lift_cable, DOWN_DX, n_samples=900)
    N_CAB = 14
    GAP_BEHIND = 14.0                               # the cabin behind the hero cabin keeps this distance: the hero cabin loses ~9 BU while it stands
    S_CAB = (LOOP.TOT - GAP_BEHIND) / (N_CAB - 1.0)

    def v_hero(f):
        if f < T_DEC0:
            return V_T
        if f < T_STOP:
            return V_T * 0.5 * (1.0 + math.cos(math.pi * (f - T_DEC0) / float(T_STOP - T_DEC0)))
        if f < T_DEP:
            return 0.0
        if f < T_DEP + 50:
            return V * (f - T_DEP) / 50.0
        return V
    Dh = [0.0] * (last + 4)
    for f_ in range(1, last + 4):
        Dh[f_] = Dh[f_ - 1] + v_hero(f_)
    i_ = ((STAT.y - BOT_Y) / PLAN_L) * LOOP.n
    d_stat = LOOP.cum[int(i_)] + (LOOP.cum[int(i_) + 1] - LOOP.cum[int(i_)]) * (i_ - int(i_))     # distance (3-D, along the loop) of the station
    hero_d = lambda f: d_stat + Dh[max(0, min(len(Dh) - 1, int(round(f))))] - Dh[T_STOP]
    d_free0 = hero_d(T_DEC0)
    free_d = lambda f: d_free0 + V_T * (f - T_DEC0)           # the traffic (never brakes); the hero cabin is level with it until T_DEC0

    def cab_yaw(dd):
        a_, b_ = LOOP.pose(dd - 0.03)[0], LOOP.pose(dd + 0.03)[0]
        return math.atan2(-(b_.x - a_.x), b_.y - a_.y)         # the cabin faces the direction of travel
    hero_state = {}

    def cab_state(f):
        """hero cabin: (floor-centre position, yaw)"""
        f = int(round(f))
        if f not in hero_state:
            if T_STOP <= f <= T_DEP:
                hero_state[f] = (Vector(STAT), 0.0)
            else:
                dd = hero_d(f)
                p_ = LOOP.pose(dd)[0]
                hero_state[f] = (Vector((p_.x, p_.y, p_.z - CAB_DROP)), cab_yaw(dd))
        return hero_state[f]
    cab_xyz = lambda f: cab_state(f)[0]
    set_key_interp('LINEAR')
    prev_ = None
    for f in sorted(set(list(range(first, last + 1, 2)) + [last])):
        q, yw = cab_state(f)
        yw = unwrap_yaw(prev_, yw)
        prev_ = yw
        kf_obj(cab, f, loc=tuple(q), rot=(0.0, 0.0, yw))
    cabs = [cab]
    rng_c = random.Random(4041)
    cab_cols = [(0.80, 0.10, 0.10), (0.1, 0.35, 0.8), (0.1, 0.55, 0.3), (0.9, 0.65, 0.1)]
    for j in range(1, N_CAB):
        c_ = build_gondola_cabin(col_life, f"S04_Cab{j}", cab_cols[j % 4], tight=True, doorway=True)
        cabs.append(c_)
        prev_ = None
        for f in sorted(set(list(range(first, last + 1, 3)) + [last])):
            p_ = LOOP.pose(free_d(f) + j * S_CAB)[0]
            yw = unwrap_yaw(prev_, cab_yaw(free_d(f) + j * S_CAB))
            prev_ = yw
            kf_obj(c_, f, loc=(p_.x, p_.y, p_.z - CAB_DROP),
                   rot=(0.03 * math.sin(f * 0.07 + j), 0.045 * math.sin(f * 0.043 + 1.7 * j) + 0.012, yw))
        for k_, lx_ in enumerate((-0.07, 0.07)):
            if rng_c.random() < 0.35:
                continue
            pr_ = random_person(col_life, f"S04_Pax{j}_{k_}", rng_c, pose="sit", scale=0.8)
            pr_["root"].parent = c_
            pr_["root"].location = (lx_, -0.065, 0.05)
            pr_["root"].rotation_euler = (0, 0, math.pi)
    set_key_interp('BEZIER')
    hide_snow_in_boxes(snow_objs, cabs)                 # closed cabins: no snow flies in through the glass / roof
    w_bot, w_top = build_gondola_line(col_env, ground, LOOP)
    for w_ in (w_bot, w_top):                           # the wheels turn with the cable (the traffic never stops, only the hero cabin does)
        spin_wheel(w_, sorted(set(list(range(first, last + 1, 4)) + [last])), lambda f_: V_T * f_, LOOP.R)
    D_OPEN0, D_CLOSE0 = E0 + 262 + W_, E0 + 372 + W_
    animate_gondola_doors(cab, [(first, 0.0), (D_OPEN0, 0.0), (D_OPEN0 + 24, 1.0), (D_CLOSE0, 1.0), (D_CLOSE0 + 28, 0.0), (last, 0.0)])
    timing.add_event("gondola", D_OPEN0, dur=D_CLOSE0 - D_OPEN0 + 200)
    timing.add_event("sled_stop", E0, dur=60)
    timing.add_event("laughter", E0 + 70, dur=40)
    timing.add_event("gondola_open", D_OPEN0, dur=48)
    timing.add_event("gondola_close", D_CLOSE0, dur=48)
    SEAT_P, SEAT_C = (-0.065, -0.050, 0.050), (0.065, -0.070, 0.050)
    FB_C, FB_P = D_OPEN0 + 38, D_OPEN0 + 76
    for rig, sl, fb, Ac, arc in ((rig_capy, SEAT_C, FB_C, C, 0.07), (rig_pigeon, SEAT_P, FB_P, P, 0.09)):
        a = Vector((Ac.pos[0], Ac.pos[1], Ac.pos[2]))
        pass
    TAIL_UP = 1.0
    def board(rig, Actor_, sl, f0, f1, arc, kind):
        a = Vector(Actor_.pos)
        a.z = zs(a.x, a.y)
        yx = Actor_.face((STAT.x - 0.17, STAT.y))
        ya = unwrap_yaw(yx, Actor_.yaw)             # start from the heading the hero has while waiting
        zf = STAT.z
        W_out = Vector((STAT.x - 0.26, STAT.y + 0.005, zf))
        W_door = Vector((STAT.x - 0.17, STAT.y + 0.005, zf + arc + 0.012))
        W_in = Vector((STAT.x - 0.07, STAT.y + 0.03, zf + 0.012))
        seat = Vector((STAT.x + sl[0], STAT.y + sl[1], zf + sl[2]))
        P_up = Vector((STAT.x + sl[0], STAT.y + 0.06, zf + sl[2] + 0.02))
        knots = [(0.00, a, ya), (0.28, W_out, yx), (0.50, W_door, yx), (0.66, W_in, yx), (0.80, P_up, math.pi), (1.00, seat, math.pi)]
        sm = lambda x_: x_ * x_ * (3 - 2 * x_)
        for k in range(0, f1 - f0 + 1, 2):
            u = k / float(f1 - f0)
            for (u0, p0, y0), (u1, p1, y1) in zip(knots[:-1], knots[1:]):
                if u <= u1:
                    t_ = (u - u0) / (u1 - u0)
                    break
            q = p0.lerp(p1, sm(t_) if u1 <= 0.5 else t_)
            sc_ = lambda v_: sm(max(0.0, min(1.0, v_)))
            yaw = ya + (yx - ya) * sc_(u / 0.30) + (math.pi - yx) * sc_((u - 0.50) / 0.50)      # one long turn on to the seat
            kf_obj(rig, f0 + k, loc=tuple(q), rot=(0, 0, yaw))
            if kind == 'p':
                kf_bone(rig, "tail_base", f0 + k, rot=(TAIL_UP * sm(min(1.0, u / 0.8)), 0.0, 0.0))
    C.idle(E0 + 271 + W_, FB_C - 1, yaw=C.face((STAT.x, STAT.y)), head_pitch=0.0)
    board(rig_capy, C, SEAT_C, FB_C, FB_C + 34, 0.0, 'c')
    P.idle(E0 + 306 + W_, FB_P - 1, yaw=P.face((STAT.x, STAT.y)), head_pitch=0.0)
    board(rig_pigeon, P, SEAT_P, FB_P, FB_P + 34, 0.0, 'p')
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
    N_XF = timing.TRANSITION[SCENE]                 # frames of the cross-dissolve into scene 5
    for f in range(FB_P + 40, last - N_XF - 40, 10):
        sec = f / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 * math.sin(sec * 1.4), 0.0, 0.30 * math.sin(sec * 0.6)))
        kf_bone(rig_capy, "head", f, rot=(0.05 * math.cos(sec * 1.3), 0.0, -0.25 * math.sin(sec * 0.5)))
    # the last N_XF frames are blended with the first N_XF frames of scene 5 (scene-5 frame = f - (last - N_XF)): the heroes make the same
    # head / ear movements there, so the two pictures of the dissolve line up
    for f in range(last - N_XF - 39, last + 12, 10):
        sec = (f - (last - N_XF)) / 24.0
        kf_bone(rig_pigeon, "head", f, rot=(0.06 * math.sin(sec * 1.4), 0.0, 0.30 * math.sin(sec * 0.6)))
        kf_bone(rig_capy, "head", f, rot=(0.05 * math.cos(sec * 1.3), 0.0, -0.25 * math.sin(sec * 0.5)))
        kf_bone(rig_capy, "ear.L", f, rot=(0.0, 0.2 * math.sin(sec * 3.0), 0.0))
        kf_bone(rig_capy, "ear.R", f, rot=(0.0, -0.2 * math.sin(sec * 3.0), 0.0))
    for b_ in ("ear.L", "ear.R"):
        kf_bone(rig_capy, b_, last - N_XF - 60, rot=(0.0, 0.0, 0.0))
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

    from core.compat import _fcurves_of
    _fc_cache = {}

    def fc_xy(obj, f):
        if obj not in _fc_cache:
            _fc_cache[obj] = {(c.data_path, c.array_index): c for c in _fcurves_of(obj)}
        d = _fc_cache[obj]
        return Vector((d[("location", 0)].evaluate(f), d[("location", 1)].evaluate(f)))

    def action_pt(f, up=0.07, w_sled=0.5):
        a_ = fc_xy(rig_pigeon, f)
        b_ = fc_xy(sled, f)
        w = 0.0 if f < 322 else min(1.0, (f - 322) / 12.0) * w_sled
        q = a_.lerp(b_, w)
        return (q.x, q.y, ground.z(q.x, q.y, default=0.0) + up)

    def at_sled(f, up=0.06):
        p = run.pos(max(f, F_PUSH0))
        z_ = max(ground.z(p.x, p.y), pz(f)[0][2])
        return (p.x, p.y, z_ + up)

    def gz(x, y, dz=0.0):
        return ground.z(x, y, default=0.0) + dz
    K = dict(pullback=1.0, lens_scale=1.0, ground=ground)
    add_shot(scene, col_cams, "01_Clouds", 1, [(1, (1.2, 3.8, TOP_Z + 3.7)), (120, (0.2, 3.0, TOP_Z + 1.3)), (250, (-0.2, 1.9, TOP_Z + 0.65))],
             [(1, (-1.0, 0.3, TOP_Z + 0.6)), (120, (-1.6, 0.4, TOP_Z + 0.4)), (250, (-1.7, 0.5, TOP_Z + 0.3))], lens=22, fstop=6, seed=41, name="S04_01_Clouds", **K)
    add_shot(scene, col_cams, "02_PullOut", 251, [(251, (-0.45, 1.65, gz(-0.45, 1.65, 0.45))), (360, (-0.55, 1.15, gz(-0.55, 1.15, 0.34))), (440, (-0.95, -0.30, gz(-0.95, -0.30, 0.30)))],
             [(f_, action_pt(f_)) for f_ in (251, 290, 322, 345, 362, 395, 440)], lens=34, fstop=4, seed=42, name="S04_02_PullOut", **K)
    add_shot(scene, col_cams, "03_Start", 441, [(441, (0.85, -0.10, gz(0.85, -0.10, 0.24))), (540, (0.62, -0.55, gz(0.62, -0.55, 0.20))), (600, (0.55, -0.35, gz(0.55, -0.35, 0.18)))],
             [(f_, action_pt(f_, 0.06, 0.6)) for f_ in (441, 470, 504, 540, 570, 600)], lens=34, fstop=4, seed=43, name="S04_03_Start", **K)
    a1, a2, a3 = airs
    S08, S09, S10, S11 = a2['f0'] - 45, a2['f1'] + 62, a3['f0'] - 50, a3['f1'] + 46
    def dense(offs, step=40):
        fs_ = [o_[0] for o_ in offs]
        out = []
        for f_ in list(range(fs_[0], fs_[-1], step)) + [fs_[-1]]:
            b_, s_, u_ = (float(np.interp(f_, fs_, [o_[i_] for o_ in offs])) for i_ in (1, 2, 3))
            out.append((f_, rel(f_, b_, s_, u_)))
        return out

    def aim(f0_, f1_, up=0.06, step=20, win=36):
        fr_all = list(range(f0_ - win, f1_ + win + 1))
        pts_ = []
        for f_ in fr_all:
            q_ = at_sled(max(f_, F_PUSH0), up)
            pts_.append(q_)
        out = []
        for f_ in list(range(f0_, f1_, step)) + [f1_]:
            i_ = f_ - (f0_ - win)
            lo_, hi_ = max(0, i_ - win), min(len(pts_), i_ + win + 1)
            out.append((f_, tuple(sum(p_[k_] for p_ in pts_[lo_:hi_]) / (hi_ - lo_) for k_ in range(3))))
        return out
    add_shot(scene, col_cams, "04_Push", 601, dense([(601, 0.75, 0.45, 0.14), (690, 0.15, 0.55, 0.12), (760, -0.35, 0.45, 0.14)]), aim(601, 760, 0.08),
             lens=32, fstop=4, seed=44, name="S04_04_Push", **K)
    add_shot(scene, col_cams, "05_ChaseFront", 761, dense([(761, -0.55, -0.05, 0.14), (900, -0.60, 0.10, 0.16), (1000, -0.55, -0.12, 0.13)]), aim(761, 1000, 0.07),
             lens=30, fstop=5, seed=45, name="S04_05_ChaseFront", **K)
    tele_pts = []
    for f_ in range(1001, 1251, 5):
        q_ = rel(f_, float(np.interp(f_, (1001, 1100, 1250), (-1.8, 0.0, 1.6))), float(np.interp(f_, (1001, 1100, 1250), (-1.8, -2.0, -1.8))), 0.0)
        tele_pts.append((q_[0], q_[1]))
    n_cl = 0
    for o_ in bpy.data.objects:
        if o_.name.startswith("S4Pine_") and "Master" not in o_.name and o_.users_scene and o_.users_scene[0] is scene:
            if min((o_.location.x - x_) ** 2 + (o_.location.y - y_) ** 2 for x_, y_ in tele_pts) < 0.6 ** 2:
                o_.scale = (0.0001,) * 3
                n_cl += 1
    print("[S04] trees cleared from the side-tele camera path:", n_cl)
    add_shot(scene, col_cams, "06_SideTele", 1001, dense([(1001, -1.8, -1.8, 0.4), (1100, 0.0, -2.0, 0.35), (1250, 1.6, -1.8, 0.4)]), aim(1001, 1250),
             lens=70, fstop=6, seed=46, name="S04_06_SideTele", **K)
    add_shot(scene, col_cams, "07_Drone", 1251, dense([(1251, 0.6, -0.4, 2.2), (1300, 0.4, -0.2, 2.6), (S08 - 1, -0.4, -0.2, 2.4)]), aim(1251, S08 - 1),
             lens=30, fstop=7, seed=47, name="S04_07_Drone", **K)
    add_shot(scene, col_cams, "08_SpinJump", S08, dense([(S08, -1.0, 0.9, 0.18), (a2['f0'], -0.5, 1.0, 0.24), (a2['f1'] + 30, 0.4, 1.0, 0.28), (S09 - 1, 0.7, 1.0, 0.28)], 24), aim(S08, S09 - 1, 0.08, 12, 14),
             lens=36, fstop=5, seed=48, name="S04_08_SpinJump", **K)
    add_shot(scene, col_cams, "09_OverShoulder", S09, dense([(S09, 0.85, 0.22, 0.42), ((S09 + S10) // 2, 0.90, 0.20, 0.45), (S10 - 1, 0.85, -0.12, 0.42)]),
             [(f_, rel(f_, -1.0, 0.0, 0.05)) for f_ in list(range(S09, S10 - 1, 20)) + [S10 - 1]], lens=22, fstop=8, seed=49, name="S04_09_OverShoulder", **K)
    add_shot(scene, col_cams, "10_BigAir", S10, dense([(S10, 1.9, 1.0, 0.60), (a3['f0'] + 8, 1.3, 0.2, 0.90), (S11 - 1, -1.3, 1.4, 0.55)], 24), aim(S10, S11 - 1, 0.09, 12, 14),
             lens=45, fstop=5, seed=50, name="S04_10_BigAir", **K)
    bk = lambda u_: int(round(S11 + (F_RUN_END - S11) * u_))
    bank_cam = dense([(S11, 1.2, 1.0, 0.25), (bk(0.53), 1.4, 0.9, 0.32), (bk(0.765), 1.5, 0.9, 0.35), (bk(0.88), 0.6, 1.1, 0.32)], 20)
    fin_bank = (sled_end.x - 0.9, sled_end.y + 0.6, gz(sled_end.x - 0.9, sled_end.y + 0.6, 0.25))
    bank_cam.append((F_RUN_END, fin_bank))
    bank_cam.append((E0 + 60, fin_bank))
    bank_aim = aim(S11, F_RUN_END, 0.06, 20, 30) + [(E0 + 60, (sled_end.x, sled_end.y, gz(sled_end.x, sled_end.y, 0.06)))]
    add_shot(scene, col_cams, "11_Bank", S11, bank_cam, bank_aim, lens=30, fstop=6, seed=51, name="S04_11_Bank", **K)
    add_shot(scene, col_cams, "12_Unload", E0 + 61, [(E0 + 61, (sled_end.x - 0.9, sled_end.y + 0.6, gz(sled_end.x - 0.9, sled_end.y + 0.6, 0.25))), (E0 + 224, (sled_end.x + 0.5, sled_end.y + 1.1, gz(sled_end.x + 0.5, sled_end.y + 1.1, 0.24)))],
             [(f_, (lambda q: (q.x, q.y, gz(q.x, q.y, 0.06)))(fc_xy(sled, f_).lerp(fc_xy(rig_pigeon, f_), 0.35))) for f_ in (E0 + 61, E0 + 85, E0 + 124, E0 + 165, E0 + 200, E0 + 224)], lens=32, fstop=5, seed=52, name="S04_12_Unload", **K)
    add_shot(scene, col_cams, "13_ToStation", E0 + 225, [(E0 + 225, (0.6, -39.0, gz(0.6, -39.0, 0.35))), (E0 + 330 + W_, (1.0, -39.6, gz(1.0, -39.6, 0.30)))],
             [(E0 + 225, (1.0, -41.0, gz(1.0, -41.0, 0.06))), (E0 + 330 + W_, (STAT.x - 0.5, STAT.y, gz(STAT.x - 0.5, STAT.y, 0.08)))], lens=28, fstop=6, seed=53, name="S04_13_ToStation", **K)
    cam14_ = add_shot(scene, col_cams, "14_Doors", E0 + 331 + W_, [(E0 + 331 + W_, (STAT.x - 1.1, STAT.y - 0.55, gz(STAT.x - 1.1, STAT.y - 0.55, 0.20))), (T_DEP - 10, (STAT.x - 0.95, STAT.y - 0.35, gz(STAT.x - 0.95, STAT.y - 0.35, 0.18)))],
             [(E0 + 331 + W_, (STAT.x - 0.15, STAT.y, STAT.z + 0.10)), (T_DEP - 10, (STAT.x - 0.1, STAT.y, STAT.z + 0.10))], lens=30, fstop=5, seed=54, name="S04_14_Doors", **K)
    def cab_pt(f, dx=0.0, dy=0.0, dz=0.14):
        """point in the cabin's own frame (x right, y towards the front wall, z up) -> world"""
        q, yw = cab_state(f)
        c_, s_ = math.cos(yw), math.sin(yw)
        return (q.x + dx * c_ - dy * s_, q.y + dx * s_ + dy * c_, q.z + dz)
    # 15_Depart: glides round the cabin as it leaves, settles in front of it and then pushes in on the red front wall until the whole frame
    # is red (CAB_CLOSE_*).  Scene 5 opens on exactly that frame -> seamless transition through the cabin.
    # Every key is cabin-relative and dense (a few sparse world-space keys would lag behind the moving cabin).
    T_SETTLE = T_DEP + 60
    T_PUSH0, T_PUSH1 = last - 135, last - N_XF          # the close-up is held (static in the picture) through the whole cross-dissolve
    # the shot starts EXACTLY where 14_Doors ends (same camera position and aim, expressed in the standing cabin's frame): the cut is invisible and the
    # camera then glides on from there (zero start velocity)
    q0_ = cab_state(T_DEP - 9)[0]
    d_cam_ = (-0.95, -0.35, gz(STAT.x - 0.95, STAT.y - 0.35, 0.18) - q0_.z)
    d_tgt_ = (-0.10, 0.0, STAT.z + 0.10 - q0_.z)
    cam_pre = [(T_DEP - 9, Vector(d_cam_)), (T_SETTLE, Vector(CAB_WIDE_CAM))]
    tgt_pre = [(T_DEP - 9, Vector(d_tgt_)), (T_SETTLE, Vector((0.0, -0.07, 0.14)))]
    ss_ = lambda x_: (lambda c_: c_ * c_ * (3 - 2 * c_))(max(0.0, min(1.0, x_)))
    def depart_off(pre, wide, close, f):
        if f <= T_SETTLE:
            return _hermite_eval(pre, f)
        return Vector(wide).lerp(Vector(close), ss_((f - T_PUSH0) / float(T_PUSH1 - T_PUSH0)))
    def follow(pre, wide, close, step=6):
        fs_ = sorted(set(list(range(T_DEP - 9, last, step)) + [T_SETTLE, T_PUSH0, T_PUSH1, last]))
        return [(f_, cab_pt(f_, *depart_off(pre, wide, close, f_))) for f_ in fs_]
    cam15_ = add_shot(scene, col_cams, "15_Depart", T_DEP - 9, follow(cam_pre, CAB_WIDE_CAM, CAB_CLOSE_CAM), follow(tgt_pre, (0.0, -0.07, 0.14), CAB_CLOSE_TGT),
             lens=CAB_CLOSE_LENS, fstop=CAB_CLOSE_FSTOP, seed=55, shake=0.0006, name="S04_15_Depart", **K)
    # same depth of field as 14_Doors at the cut, closing to the close-up aperture while the camera settles (no sudden change of background blur)
    fs_end_ = cam15_.data.dof.aperture_fstop
    cam15_.data.dof.aperture_fstop = cam14_.data.dof.aperture_fstop
    cam15_.data.dof.keyframe_insert("aperture_fstop", frame=T_DEP - 9)
    cam15_.data.dof.aperture_fstop = fs_end_
    cam15_.data.dof.keyframe_insert("aperture_fstop", frame=T_SETTLE)
    # the wall is lit differently in the two scenes (light salmon here, dark maroon in scene 5): a red sheet in front of the lens takes over during
    # the last part of the push-in, so the frame is the same flat red when the dissolve starts
    add_camera_veil(col_cams, cam15_, "S04_Veil", CAB_VEIL_RGB, [(T_PUSH1 - 35, 0.0), (T_PUSH1, 1.0), (last, 1.0)])
    cam15_.data["wf_near"] = 0.012                    # ends 5.6 cm from the (animated) cabin wall: the automatic near clip (static meshes only) would cut it away
    scene.camera = [o for o in col_cams.objects if o.type == 'CAMERA'][0]
    flush_interp()
    for rig in (rig_pigeon, rig_capy):
        soften_rig(rig, last)
    return scene
