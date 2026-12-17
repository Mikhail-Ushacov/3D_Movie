"""Extra set dressing + 'life' animators used by all five scenes."""
import math
import random
import bpy
import bmesh
from mathutils import Vector

from core.compat import finalize_mesh, kf_obj, set_key_interp
from core.materials import (
    get_snow_material, get_wood_material, get_matte_material,
    get_emissive_material, get_glass_material,
)
from core.camera import _hermite_eval
from core import timing
from assets.props_shared import _box_to_bm


# ------------------------------------------------------------------ helpers
def _finish(col, bm, name, mats, loc=(0, 0, 0), rot=0.0, scale=1.0, smooth=False):
    obj, _ = finalize_mesh(bm, name + "_Mesh", name, col, smooth=smooth)
    bm.free()
    obj.location = loc
    obj.rotation_euler = (0.0, 0.0, rot)
    if scale != 1.0:
        obj.scale = (scale, scale, scale)
    for m in mats:
        obj.data.materials.append(m)
    return obj


def _cyl(bm, center, r1, r2, depth, mat, segs=14, axis='z'):
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    for v in ret["verts"]:
        p = v.co.copy()
        if axis == 'x':
            p = Vector((p.z, p.x, p.y))
        elif axis == 'y':
            p = Vector((p.x, p.z, p.y))
        v.co = p + Vector(center)
        for f in v.link_faces:
            f.material_index = mat
    return ret["verts"]


def _sphere(bm, center, radii, mat, sub=2):
    ret = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    for v in ret["verts"]:
        v.co = Vector((v.co.x * radii[0] + center[0], v.co.y * radii[1] + center[1], v.co.z * radii[2] + center[2]))
        for f in v.link_faces:
            f.material_index = mat
    return ret["verts"]


def story_range():
    """(first, last) story frame of the active scene - for scene-long loops."""
    return 1 - timing.offset(), timing.total() - timing.offset()


# ------------------------------------------------------------------ vehicles
def build_car(col, name, loc, rot_z=0.0, body_srgb=(0.2, 0.35, 0.6), scale=1.6, van=False):
    """Parked/driving car (~0.46 m long at scale 1).  Faces -Y.  Returns dict(root, wheels)."""
    root = bpy.data.objects.new(name + "_Root", None)
    root.location = loc
    root.rotation_euler = (0, 0, rot_z)
    root.scale = (scale, scale, scale)
    col.objects.link(root)

    bm = bmesh.new()
    _box_to_bm(bm, (0, 0, 0.046), (0.17, 0.44, 0.050), 0)               # lower body
    _box_to_bm(bm, (0, -0.16 if not van else 0.0, 0.072), (0.168, 0.12 if not van else 0.44, 0.026), 0)
    if van:
        _box_to_bm(bm, (0, 0.03, 0.105), (0.162, 0.34, 0.062), 0)
        _box_to_bm(bm, (0, -0.145, 0.100), (0.150, 0.016, 0.048), 1)    # windshield
        _box_to_bm(bm, (0, 0.03, 0.140), (0.164, 0.346, 0.010), 2)      # snow roof
    else:
        _box_to_bm(bm, (0, 0.05, 0.100), (0.150, 0.20, 0.052), 0)       # cabin
        _box_to_bm(bm, (0, -0.052, 0.100), (0.144, 0.014, 0.040), 1)    # windshield
        _box_to_bm(bm, (0, 0.152, 0.100), (0.144, 0.014, 0.040), 1)     # rear window
        for sx in (-0.0765, 0.0765):
            _box_to_bm(bm, (sx, 0.05, 0.102), (0.006, 0.16, 0.034), 1)  # side windows
        _box_to_bm(bm, (0, 0.05, 0.130), (0.154, 0.204, 0.010), 2)      # snow roof
        _box_to_bm(bm, (0, -0.16, 0.0875), (0.174, 0.122, 0.008), 2)    # snow hood
    for sx in (-0.058, 0.058):
        _box_to_bm(bm, (sx, -0.221, 0.054), (0.036, 0.008, 0.018), 3)   # headlights
        _box_to_bm(bm, (sx, 0.221, 0.056), (0.034, 0.008, 0.016), 4)    # tail lights
    body = _finish(col, bm, name + "_Body", [
        get_matte_material(name + "_Paint", body_srgb, rough=0.22, bump_str=0.01, coat=0.7),
        get_glass_material(name + "_Glass", (0.2, 0.25, 0.3), rough=0.08, trans=0.6, alpha=0.6),
        get_snow_material(),
        get_emissive_material("Mat_Car_Head", (1.0, 0.94, 0.76), strength=9.0),
        get_emissive_material("Mat_Car_Tail", (1.0, 0.08, 0.06), strength=4.0),
    ])
    body.parent = root
    wheels = []
    tire = get_matte_material("Mat_Car_Tire", (0.05, 0.05, 0.055), rough=0.85)
    for i, (wx, wy) in enumerate(((0.09, -0.145), (-0.09, -0.145), (0.09, 0.145), (-0.09, 0.145))):
        bm = bmesh.new()
        _cyl(bm, (0, 0, 0), 0.030, 0.030, 0.022, 0, 16, axis='x')
        w = _finish(col, bm, f"{name}_Wheel{i}", [tire], loc=(wx, wy, 0.030), smooth=True)
        w.parent = root
        wheels.append(w)
    return {"root": root, "wheels": wheels, "body": body}


def _pchip(pts, f):
    """Monotone cubic through [(frame, Vector)]: never overshoots, holds still on dwell keys."""
    n = len(pts)
    if f <= pts[0][0]:
        return pts[0][1].copy()
    if f >= pts[-1][0]:
        return pts[-1][1].copy()
    i = 0
    while i < n - 2 and f > pts[i + 1][0]:
        i += 1
    f0, p0 = pts[i]
    f1, p1 = pts[i + 1]
    dt = float(f1 - f0)

    def tang(k):
        if k <= 0 or k >= n - 1:
            return Vector((0.0, 0.0, 0.0))
        fa, pa = pts[k - 1]
        fb, pb = pts[k]
        fc, pc = pts[k + 1]
        out = []
        for ax in range(3):
            s0 = (pb[ax] - pa[ax]) / max(1.0, fb - fa)
            s1 = (pc[ax] - pb[ax]) / max(1.0, fc - fb)
            out.append(0.0 if s0 * s1 <= 0 else 2 * s0 * s1 / (s0 + s1))
        return Vector(out)
    m0, m1 = tang(i), tang(i + 1)
    u = (f - f0) / dt
    u2, u3 = u * u, u * u * u
    return p0 * (2 * u3 - 3 * u2 + 1) + m0 * ((u3 - 2 * u2 + u) * dt) + p1 * (-2 * u3 + 3 * u2) + m1 * ((u3 - u2) * dt)


def drive_vehicle(car, waypoints, scale=1.6, wheel_radius=0.030, step=2, yaw0=None, hide_outside=False):
    """Animate a car along [(story_frame, (x,y,z))...].  Monotone interpolation (no creeping backwards on
    dwell keys), heading from the direction of travel (held while standing still, so the car never spins),
    wheels roll exactly with the distance travelled."""
    set_key_interp('BEZIER')
    pts = [(f, Vector(p)) for f, p in waypoints]
    f0, f1 = pts[0][0], pts[-1][0]
    frames = list(range(f0, f1 + 1, step))
    if frames[-1] != f1:
        frames.append(f1)
    P = [_pchip(pts, f) for f in frames]
    yaws = []
    for k, f in enumerate(frames):
        a = P[max(0, k - 1)]
        b = P[min(len(frames) - 1, k + 1)]
        v = b - a
        yaws.append(math.atan2(v.x, -v.y) if math.hypot(v.x, v.y) > 4e-4 * max(1, frames[min(len(frames) - 1, k + 1)] - frames[max(0, k - 1)]) else None)
    first = next((y for y in yaws if y is not None), 0.0)
    prev = first if yaw0 is None else yaw0
    out_yaw = []
    for y in yaws:
        if y is not None:
            while y - prev > math.pi:
                y -= 2 * math.pi
            while y - prev < -math.pi:
                y += 2 * math.pi
            prev = y
        out_yaw.append(prev)
    roll = 0.0
    last = None
    for k, f in enumerate(frames):
        p = P[k]
        if last is not None:
            roll += (p - last).length / (wheel_radius * scale)
        last = p
        kf_obj(car["root"], f, loc=tuple(p), rot=(0, 0, out_yaw[k]))
        for w in car["wheels"]:
            kf_obj(w, f, rot=(-roll, 0, 0))
    if hide_outside:
        # the car exists only while it drives (otherwise it would stand around in the middle of the road)
        full = tuple(car["root"].scale)
        tiny = (0.0001,) * 3
        kf_obj(car["root"], f0 - 3, scale=tiny)
        kf_obj(car["root"], f0 - 2, scale=full)
        kf_obj(car["root"], f1 + 1, scale=full)
        kf_obj(car["root"], f1 + 2, scale=tiny)


def clear_props_near(objs, pts, r):
    """Hide (scale ~0) every object whose XY position is closer than r to any of the XY points (r: number or fn(obj)).
    Returns how many objects were hidden."""
    import numpy as np
    if not pts or not objs:
        return 0
    P = np.array([(float(x), float(y)) for x, y in pts])
    n = 0
    for o in objs:
        loc = o.matrix_world.translation
        rad = r(o) if callable(r) else r
        d2 = ((P[:, 0] - loc.x) ** 2 + (P[:, 1] - loc.y) ** 2).min()
        if d2 < rad * rad:
            o.scale = (0.0001,) * 3
            n += 1
    return n


def push_props_aside(objs, pts, r, dir_fn, ground, max_d=9.0, step=0.05):
    """Like clear_props_near, but MOVES the objects out of the way instead of hiding them: each object closer than r to
    one of the XY points slides along dir_fn(obj) -> (dx, dy) (unit vector) in small steps until it is clear of every
    point, and is put back on the ground.  Objects that find no free spot within max_d are hidden (scale ~0).
    Returns (moved: [(name, distance)], hidden: [names])."""
    import numpy as np
    if not pts or not objs:
        return [], []
    P = np.array([(float(x), float(y)) for x, y in pts])
    moved, hidden = [], []
    for o in objs:
        loc = o.matrix_world.translation
        rad = r(o) if callable(r) else r
        clear = lambda x, y: ((P[:, 0] - x) ** 2 + (P[:, 1] - y) ** 2).min() >= rad * rad
        if clear(loc.x, loc.y):
            continue
        d = dir_fn(o)
        dx, dy = float(d[0]), float(d[1])
        k, ok = 1, False
        while k * step <= max_d:
            x, y = loc.x + dx * k * step, loc.y + dy * k * step
            if clear(x, y):
                ok = True
                break
            k += 1
        if ok:
            z = ground.z(x, y, default=loc.z) - 0.01
            o.location = (x, y, z)
            moved.append((o.name, round(k * step, 2)))
        else:
            o.scale = (0.0001,) * 3
            hidden.append(o.name)
    return moved, hidden


# ------------------------------------------------------------------ street props
def build_snowman(col, name, loc, rot=0.0, scale=1.0):
    bm = bmesh.new()
    _sphere(bm, (0, 0, 0.026), (0.030, 0.030, 0.026), 0)
    _sphere(bm, (0, 0, 0.066), (0.022, 0.022, 0.021), 0)
    _sphere(bm, (0, 0, 0.098), (0.016, 0.016, 0.015), 0)
    _cyl(bm, (0, -0.020, 0.098), 0.003, 0.0005, 0.016, 1, 8, axis='y')
    for sx in (-0.006, 0.006):
        _sphere(bm, (sx, -0.014, 0.103), (0.0017, 0.0017, 0.0017), 2, 1)
    for k in range(3):
        _sphere(bm, (0, -0.0205, 0.070 - k * 0.0065), (0.0017, 0.0017, 0.0017), 2, 1)
    _cyl(bm, (0, 0, 0.113), 0.011, 0.011, 0.002, 2, 12)
    _cyl(bm, (0, 0, 0.121), 0.008, 0.008, 0.015, 2, 12)
    _cyl(bm, (0, 0, 0.0835), 0.0175, 0.0175, 0.006, 3, 12)               # scarf
    return _finish(col, bm, name, [get_snow_material(),
                                  get_matte_material("Mat_Carrot", (0.95, 0.42, 0.08), rough=0.6),
                                  get_matte_material("Mat_Coal", (0.03, 0.03, 0.035), rough=0.9),
                                  get_matte_material("Mat_Scarf_Red", (0.80, 0.10, 0.10), rough=0.9, bump_str=0.2)],
                   loc, rot, scale, smooth=True)


def build_trash_bin(col, name, loc, rot=0.0):
    bm = bmesh.new()
    _cyl(bm, (0, 0, 0.028), 0.016, 0.014, 0.056, 0, 12)
    _cyl(bm, (0, 0, 0.058), 0.017, 0.017, 0.004, 1, 12)
    _cyl(bm, (0, 0, 0.0625), 0.014, 0.014, 0.006, 2, 12)
    return _finish(col, bm, name, [get_matte_material("Mat_Bin_Green", (0.12, 0.34, 0.24), rough=0.5, metallic=0.4),
                                  get_matte_material("Mat_Bin_Lid", (0.08, 0.09, 0.1), rough=0.6),
                                  get_snow_material()], loc, rot)


def build_planter_spruce(col, name, loc, height=0.2):
    """Potted spruce with a few warm fairy lights."""
    from assets.props_shared import build_pine_tree
    bm = bmesh.new()
    _box_to_bm(bm, (0, 0, 0.016), (0.052, 0.052, 0.032), 0)
    _box_to_bm(bm, (0, 0, 0.034), (0.046, 0.046, 0.006), 1)
    pot = _finish(col, bm, name + "_Pot", [get_matte_material("Mat_Pot_Red", (0.58, 0.14, 0.10), rough=0.6),
                                           get_snow_material()], loc)
    tree = build_pine_tree(col, name + "_Tree", (loc[0], loc[1], loc[2] + 0.03), height=height)
    return pot, tree


def build_stone_lantern(col, name, loc, scale=1.0, glow_srgb=(1.0, 0.72, 0.38)):
    bm = bmesh.new()
    _cyl(bm, (0, 0, 0.006), 0.026, 0.028, 0.012, 0, 8)
    _cyl(bm, (0, 0, 0.040), 0.009, 0.010, 0.056, 0, 8)
    _cyl(bm, (0, 0, 0.074), 0.024, 0.020, 0.010, 0, 8)
    _box_to_bm(bm, (0, 0, 0.092), (0.024, 0.024, 0.026), 1)               # firebox glow
    _cyl(bm, (0, 0, 0.114), 0.034, 0.004, 0.018, 0, 8)                    # roof
    _cyl(bm, (0, 0, 0.126), 0.026, 0.002, 0.012, 2, 8)                    # snow on roof
    _sphere(bm, (0, 0, 0.1345), (0.006, 0.006, 0.006), 0, 1)
    return _finish(col, bm, name, [get_matte_material("Mat_StoneLantern", (0.42, 0.43, 0.45), rough=0.92, bump_str=0.3),
                                  get_emissive_material("Mat_LanternGlow", glow_srgb, strength=6.0),
                                  get_snow_material()], loc, 0.0, scale)


def build_bamboo_cluster(col, name, loc, n=7, height=0.34, seed=5):
    """Returns list of stalk objects (each origin at base) so they can sway."""
    rng = random.Random(seed)
    stalks = []
    mat_b = get_matte_material("Mat_Bamboo", (0.36, 0.52, 0.22), rough=0.55, bump_str=0.1)
    mat_s = get_snow_material()
    for i in range(n):
        h = height * rng.uniform(0.75, 1.15)
        bm = bmesh.new()
        segs = 6
        for k in range(segs):
            _cyl(bm, (0, 0, (k + 0.5) * h / segs), 0.0034, 0.0034, h / segs * 0.94, 0, 8)
            _cyl(bm, (0, 0, (k + 1) * h / segs), 0.0042, 0.0042, 0.0016, 0, 8)
        _sphere(bm, (0, 0, h), (0.006, 0.006, 0.0028), 1, 1)             # snow tip
        o = _finish(col, bm, f"{name}_{i}", [mat_b, mat_s],
                    loc=(loc[0] + rng.uniform(-0.04, 0.04), loc[1] + rng.uniform(-0.04, 0.04), loc[2]),
                    smooth=True)
        o["sway_phase"] = rng.uniform(0, 6.28)
        stalks.append(o)
    return stalks


def build_cat(col, name, loc, rot=0.0, scale=1.0, srgb=(0.78, 0.5, 0.25)):
    """Sitting cat; returns object (tail tip is part of the mesh)."""
    bm = bmesh.new()
    _sphere(bm, (0, 0.004, 0.016), (0.015, 0.019, 0.017), 0)
    _sphere(bm, (0, -0.014, 0.036), (0.012, 0.012, 0.011), 0)
    for sx in (-0.007, 0.007):
        _cyl(bm, (sx, -0.015, 0.0475), 0.0045, 0.0005, 0.010, 0, 4)
        _sphere(bm, (sx * 0.8, -0.024, 0.036), (0.0014, 0.0014, 0.0018), 1, 1)
    _cyl(bm, (0.014, 0.016, 0.010), 0.0035, 0.0028, 0.030, 0, 6, axis='y')
    return _finish(col, bm, name, [get_matte_material(name + "_Fur", srgb, rough=0.95, bump_str=0.3),
                                  get_matte_material("Mat_CatEye", (0.02, 0.02, 0.02), rough=0.3)],
                   loc, rot, scale, smooth=True)


def build_trail_flag(col, name, loc, srgb=(0.9, 0.15, 0.12), h=0.12):
    bm = bmesh.new()
    _cyl(bm, (0, 0, h / 2), 0.0016, 0.0016, h, 0, 6)
    ret = [bm.verts.new(p) for p in ((0, 0, h), (0.030, 0.003, h - 0.012), (0, 0, h - 0.024))]
    f = bm.faces.new(ret)
    f.material_index = 1
    return _finish(col, bm, name, [get_matte_material("Mat_Pole", (0.15, 0.15, 0.18), rough=0.6),
                                  get_matte_material(name + "_Cloth", srgb, rough=0.7)], loc)


def build_fire_bowl(col, name, loc, scale=1.0):
    """Terrace fire bowl: iron bowl + glowing coals + flame cones (flicker with animate_flicker)."""
    bm = bmesh.new()
    _cyl(bm, (0, 0, 0.012), 0.030, 0.016, 0.024, 0, 14)
    _cyl(bm, (0, 0, 0.0035), 0.012, 0.016, 0.006, 0, 12)
    _cyl(bm, (0, 0, 0.026), 0.026, 0.026, 0.004, 1, 14)
    _cyl(bm, (0, 0, 0.040), 0.014, 0.0005, 0.030, 2, 8)
    _cyl(bm, (0.008, 0.004, 0.036), 0.008, 0.0005, 0.022, 2, 8)
    _cyl(bm, (-0.008, -0.004, 0.034), 0.007, 0.0005, 0.018, 2, 8)
    return _finish(col, bm, name, [get_matte_material("Mat_Bowl_Iron", (0.08, 0.08, 0.09), rough=0.5, metallic=0.8),
                                  get_emissive_material("Mat_Coals", (1.0, 0.25, 0.05), strength=4.0),
                                  get_emissive_material("Mat_Flame", (1.0, 0.55, 0.12), strength=9.0)],
                   loc, 0.0, scale, smooth=True)


# ------------------------------------------------------------------ birds
def build_flying_bird(col, name, srgb=(0.2, 0.22, 0.28), scale=1.0):
    """Returns dict(root, wingL, wingR).  Faces -Y."""
    root = bpy.data.objects.new(name + "_Root", None)
    root.scale = (scale, scale, scale)
    col.objects.link(root)
    bm = bmesh.new()
    _sphere(bm, (0, 0, 0), (0.007, 0.016, 0.007), 0, 1)
    _sphere(bm, (0, -0.016, 0.003), (0.005, 0.006, 0.005), 0, 1)
    _cyl(bm, (0, -0.0225, 0.003), 0.0016, 0.0002, 0.006, 1, 5, axis='y')
    _box_to_bm(bm, (0, 0.022, 0.0), (0.008, 0.012, 0.0015), 0)
    body = _finish(col, bm, name + "_Body", [get_matte_material(name + "_M", srgb, rough=0.8, bump_str=0.2),
                                             get_matte_material("Mat_Beak", (0.95, 0.65, 0.2), rough=0.5)], smooth=True)
    body.parent = root
    wings = []
    for side in (-1, 1):
        bm = bmesh.new()
        _box_to_bm(bm, (side * 0.018, 0.0, 0.0), (0.036, 0.016, 0.0012), 0)
        w = _finish(col, bm, f"{name}_Wing{side}", [get_matte_material(name + "_M", srgb, rough=0.8)])
        w.parent = root
        wings.append(w)
    return {"root": root, "wingL": wings[0], "wingR": wings[1]}


def fly_bird(bird, waypoints, flap_hz=7.0, step=2):
    """waypoints [(story_frame,(x,y,z))]; yaw & bank follow the path, wings flap."""
    set_key_interp('BEZIER')
    pts = [(f, Vector(p)) for f, p in waypoints]
    f0, f1 = pts[0][0], pts[-1][0]
    prev_yaw = 0.0
    frames = list(range(f0, f1 + 1, step))
    for f in frames:
        p = _hermite_eval(pts, f)
        pn = _hermite_eval(pts, min(f + 2, f1))
        pp = _hermite_eval(pts, max(f - 2, f0))
        d = pn - p
        yaw = math.atan2(d.x, -d.y) if d.length > 1e-6 else prev_yaw
        while yaw - prev_yaw > math.pi: yaw -= 2 * math.pi
        while yaw - prev_yaw < -math.pi: yaw += 2 * math.pi
        turn = (yaw - prev_yaw)
        prev_yaw = yaw
        pitch = math.atan2(d.z, max(1e-6, math.hypot(d.x, d.y))) * 0.8
        kf_obj(bird["root"], f, loc=tuple(p), rot=(pitch, max(-0.6, min(0.6, -turn * 8)), yaw))
        a = math.sin((f - f0) / 24.0 * flap_hz * 2 * math.pi) * 0.75
        kf_obj(bird["wingL"], f, rot=(0, -a, 0))
        kf_obj(bird["wingR"], f, rot=(0, a, 0))
    # hide before / after
    kf_obj(bird["root"], f0 - 1, scale=(0.0001,) * 3)
    kf_obj(bird["root"], f0, scale=(1.0,) * 3)
    kf_obj(bird["root"], f1, scale=(1.0,) * 3)
    kf_obj(bird["root"], f1 + 1, scale=(0.0001,) * 3)


def hide_until(obj, f_show, f_hide=None):
    """Hidden before f_show (and after f_hide).  Boolean props are always stepped."""
    first, _ = story_range()
    for f, hidden in ((first, True), (f_show, False)) + (((f_hide, True),) if f_hide is not None else ()):
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_render", frame=timing.T(f))
        obj.keyframe_insert("hide_viewport", frame=timing.T(f))


# ------------------------------------------------------------------ ambient animators
def animate_sway(obj, amp_deg=3.0, period_s=4.0, phase=0.0, axis=0, step=6, second_axis_ratio=0.5):
    """Endless gentle sway (bamboo, lanterns, banners) over the whole scene."""
    set_key_interp('BEZIER')
    first, last = story_range()
    base = tuple(obj.rotation_euler)
    for f in range(first, last + 1, step):
        t = (f - first) / 24.0
        a = math.radians(amp_deg) * math.sin(2 * math.pi * t / period_s + phase)
        b = math.radians(amp_deg) * second_axis_ratio * math.sin(2 * math.pi * t / (period_s * 1.37) + phase * 1.7)
        rot = list(base)
        rot[axis] += a
        rot[(axis + 1) % 2] += b
        kf_obj(obj, f, rot=tuple(rot))


def animate_flicker(light_obj, base=None, amp=0.18, seed=1, step=3):
    """Candle / fire flicker on a light's energy over the whole scene."""
    rng = random.Random(seed)
    base = light_obj.data.energy if base is None else base
    first, last = story_range()
    v = 0.0
    for f in range(first, last + 1, step):
        v = 0.55 * v + 0.45 * rng.uniform(-1, 1)
        light_obj.data.energy = base * (1.0 + amp * v)
        light_obj.data.keyframe_insert("energy", frame=timing.T(f))


def animate_twinkle(obj, mat_node_input, base, amp=0.5, seed=1, step=8):
    rng = random.Random(seed)
    first, last = story_range()
    for f in range(first, last + 1, step):
        mat_node_input.default_value = base * (1.0 + amp * rng.uniform(-1, 1))
        mat_node_input.keyframe_insert("default_value", frame=timing.T(f))


def add_point_glow(col, name, loc, energy, color=(1.0, 0.75, 0.45), radius=0.01, flicker=0.0, seed=1):
    ld = bpy.data.lights.new(name, 'POINT')
    ld.energy = energy
    ld.color = color
    ld.shadow_soft_size = radius
    # these are warm "spill" lights (dozens per street): with shadows on, EEVEE's shadow pool overflows
    # ("Shadow buffer full ... 2167/2048") -> missing / flickering shadows and very slow frames
    ld.use_shadow = False
    obj = bpy.data.objects.new(name, ld)
    obj.location = loc
    col.objects.link(obj)
    if flicker > 0:
        animate_flicker(obj, energy, flicker, seed)
    return obj


# ------------------------------------------------------------------ backdrop buildings
def _window_atlas(name, seed, cols=6, rows=14, lit=0.42, wall=(0.11, 0.12, 0.17), warm=(1.0, 0.72, 0.38)):
    import numpy as np
    from core.compat import make_packed_image
    rng = np.random.default_rng(seed)
    H, W = rows * 18, cols * 18
    img = np.zeros((H, W, 4), dtype=np.float32)
    img[..., :3] = wall
    img[..., 3] = 1.0
    for r in range(rows):
        for c in range(cols):
            y0, x0 = r * 18 + 4, c * 18 + 4
            if rng.random() < lit:
                k = rng.uniform(0.6, 1.0)
                col = (warm[0] * k, warm[1] * k, warm[2] * k)
            else:
                col = (0.05, 0.07, 0.12)
            img[y0:y0 + 10, x0:x0 + 10, :3] = col
    return make_packed_image(name, img)


def build_backdrop_row(col, name, x, y0, y1, side=1, heights=(0.9, 1.3), seed=1, gap=0.04, depth=0.5):
    """Row of tall buildings (window-lit facades) closing the street canyon.
    side=+1 -> row on +x side (facade faces -x); side=-1 -> mirrored."""
    from core.materials import get_image_material
    rng = random.Random(seed)
    atlases = [_window_atlas(f"{name}_Win{i}", seed * 10 + i, lit=0.30 + 0.15 * i) for i in range(3)]
    mats_img = [get_image_material(f"{name}_FacadeMat{i}", atlases[i], rough=0.8, emit_strength=0.9) for i in range(3)]
    wall_mat = get_matte_material(name + "_Wall", (0.16, 0.17, 0.22), rough=0.9)
    snow = get_snow_material()
    y = y0
    out = []
    i = 0
    while y < y1:
        w = rng.uniform(0.45, 0.8)
        h = rng.uniform(*heights)
        yc = y + w * 0.5
        bm = bmesh.new()
        uv = bm.loops.layers.uv.verify()
        _box_to_bm(bm, (side * depth * 0.5, 0, h * 0.5), (depth, w - gap, h), 0)
        _box_to_bm(bm, (side * depth * 0.5, 0, h + 0.008), (depth + 0.02, w - gap + 0.02, 0.016), 2)
        fx = -side * 0.0015
        vs = [bm.verts.new(p) for p in ((fx, -(w - gap) * 0.5, 0.01), (fx, (w - gap) * 0.5, 0.01),
                                        (fx, (w - gap) * 0.5, h), (fx, -(w - gap) * 0.5, h))]
        f = bm.faces.new(vs if side > 0 else vs[::-1])
        f.material_index = 1
        uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
        order = range(4) if side > 0 else range(3, -1, -1)
        for li, k in zip(f.loops, order):
            li[uv].uv = uvs[k]
        o = _finish(col, bm, f"{name}_{i}", [wall_mat, mats_img[i % 3], snow], loc=(x, yc, 0.0))
        out.append(o)
        y += w
        i += 1
    return out


# ------------------------------------------------------------------ skiers / snowboarders
def build_skier(col, name, parka_srgb=(0.85, 0.2, 0.15), hat_srgb=(0.1, 0.2, 0.6), scale=1.0, board=False):
    """Little stylised skier (root empty + pieces parented).  Faces -Y."""
    root = bpy.data.objects.new(name, None)
    col.objects.link(root)
    bm = bmesh.new()
    _cyl(bm, (0, 0, 0.040), 0.011, 0.014, 0.044, 0, 10)
    _sphere(bm, (0, 0, 0.073), (0.0105, 0.0105, 0.0105), 1, 2)
    _sphere(bm, (0, 0, 0.082), (0.0112, 0.0112, 0.007), 2, 1)
    _cyl(bm, (0.0, -0.004, 0.012), 0.0045, 0.0045, 0.024, 3, 6)
    _cyl(bm, (-0.0075, 0.0, 0.012), 0.0045, 0.0045, 0.024, 3, 6)
    _cyl(bm, (0.0075, 0.0, 0.012), 0.0045, 0.0045, 0.024, 3, 6)
    body = _finish(col, bm, name + "_Body", [get_matte_material(name + "_Parka", parka_srgb, rough=0.7, bump_str=0.2),
                                            get_matte_material("Mat_Skin_Peach", (0.95, 0.75, 0.62), rough=0.7),
                                            get_matte_material(name + "_Hat", hat_srgb, rough=0.9, bump_str=0.3),
                                            get_matte_material("Mat_Dark_Trousers", (0.08, 0.09, 0.12), rough=0.8)], smooth=True)
    body.parent = root
    bm = bmesh.new()
    if board:
        _box_to_bm(bm, (0, 0, 0.002), (0.016, 0.075, 0.003), 0)
    else:
        for sx in (-0.0075, 0.0075):
            _box_to_bm(bm, (sx, -0.004, 0.0015), (0.005, 0.09, 0.003), 0)
    gear = _finish(col, bm, name + "_Gear", [get_matte_material("Mat_Ski_Gear", (0.1, 0.1, 0.12), rough=0.4, metallic=0.3)])
    gear.parent = root
    root.scale = (scale, scale, scale)
    return root


def animate_skier_path(root, ground, waypoints, f0, f1, step=3, carve=0.35):
    """Slalom down a polyline of (x, y) with a ground sampler; banks into each turn."""
    set_key_interp('BEZIER')
    pts = [(i / (len(waypoints) - 1), Vector((p[0], p[1], 0.0))) for i, p in enumerate(waypoints)]
    prev_yaw = 0.0
    for f in range(f0, f1 + 1, step):
        t = (f - f0) / max(1, f1 - f0)
        s = t * t * (3 - 2 * t) * 0.4 + t * 0.6
        s = min(1.0, s)
        keys = [(k, v) for k, v in pts]
        p = _hermite_eval(keys, s)
        pn = _hermite_eval(keys, min(1.0, s + 0.01))
        d = pn - p
        yaw = math.atan2(d.x, -d.y) if d.length > 1e-6 else prev_yaw
        while yaw - prev_yaw > math.pi: yaw -= 2 * math.pi
        while yaw - prev_yaw < -math.pi: yaw += 2 * math.pi
        bank = max(-carve, min(carve, (yaw - prev_yaw) * 12))
        prev_yaw = yaw
        z = ground.z(p.x, p.y, default=0.0)
        kf_obj(root, f, loc=(p.x, p.y, z), rot=(0.12, bank, yaw))
    sc0 = root.scale[0]
    kf_obj(root, f0 - 1, scale=(0.0001,) * 3)
    kf_obj(root, f1 + 1, scale=(0.0001,) * 3)
    kf_obj(root, f1, scale=(sc0,) * 3)
    kf_obj(root, f0, scale=(sc0,) * 3)


def hide_scale(obj, f_show, f_hide, full_scale=1.0):
    """Scale-pop visibility (works for any object, also keyed ones)."""
    first, last = story_range()
    for f, s in ((first, 0.0001), (f_show - 1, 0.0001), (f_show, full_scale), (f_hide, full_scale), (f_hide + 1, 0.0001)):
        kf_obj(obj, f, scale=(max(s, 0.0001),) * 3)
