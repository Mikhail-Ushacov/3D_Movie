"""Stylised toy-like people (drivers, skiers, snowboarders, sledders, shoppers).

Scale 1.0 == ~0.09 world units tall (a little bigger than the capybara hero).  Everything faces -Y.
build_person() returns a dict: root (empty), body, arm_L / arm_R (pivots at the shoulders so they can
be keyed), head_pivot, gear (optional) and `h` (standing height).
"""
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

from core.compat import kf_obj, set_key_interp, finalize_mesh
from core.materials import get_matte_material
from assets.props_extra import _finish, _sphere
from assets.props_shared import _box_to_bm


def _limb(bm, p0, p1, r0, r1, mat, segs=8):
    """Frustum from p0 to p1 (radius r0 at p0, r1 at p1)."""
    a, b = Vector(p0), Vector(p1)
    d = b - a
    ln = d.length
    if ln < 1e-7:
        return
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=ln)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    mid = (a + b) * 0.5
    for v in ret["verts"]:
        v.co = q @ v.co + mid
        for f in v.link_faces:
            f.material_index = mat


HUMAN_SCALE = 2.0      # a grown-up is ~0.18 BU tall (capybara hero ~0.05, pigeon ~0.11)

PALETTE = [
    ((0.85, 0.18, 0.14), (0.10, 0.20, 0.60)), ((0.15, 0.45, 0.80), (0.95, 0.80, 0.15)),
    ((0.95, 0.55, 0.10), (0.15, 0.15, 0.20)), ((0.20, 0.62, 0.38), (0.90, 0.25, 0.30)),
    ((0.62, 0.20, 0.62), (0.95, 0.90, 0.85)), ((0.92, 0.84, 0.18), (0.18, 0.28, 0.55)),
    ((0.90, 0.30, 0.50), (0.25, 0.25, 0.30)), ((0.25, 0.70, 0.78), (0.85, 0.15, 0.15)),
]
SKINS = [(0.95, 0.75, 0.62), (0.80, 0.58, 0.42), (0.62, 0.42, 0.30), (0.98, 0.82, 0.70)]


def build_person(col, name, pose="stand", coat=(0.85, 0.2, 0.15), hat=(0.1, 0.2, 0.6), skin=(0.95, 0.75, 0.62),
                 pants=(0.08, 0.09, 0.14), gear=None, scale=1.0, helmet=False, cap=False):
    """pose: 'stand' | 'sit' (hips at origin, legs forward) | 'crouch' (ski tuck).
    gear: None | 'ski' | 'board' | 'poles'.  Origin = feet (stand/crouch) or seat surface (sit)."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.01
    col.objects.link(root)
    mats = [get_matte_material(name + "_Coat", coat, rough=0.7, bump_str=0.2),
            get_matte_material(name + "_Skin", skin, rough=0.65),
            get_matte_material(name + "_Hat", hat, rough=0.9, bump_str=0.3),
            get_matte_material(name + "_Pants", pants, rough=0.8),
            get_matte_material("Mat_Person_Boot", (0.07, 0.06, 0.06), rough=0.6),
            get_matte_material("Mat_Person_Glove", (0.10, 0.10, 0.12), rough=0.7)]
    hip = 0.038 if pose != "sit" else 0.0
    if pose == "crouch":
        hip = 0.030
    bm = bmesh.new()
    # legs
    for sx in (-0.0055, 0.0055):
        if pose == "sit":
            _limb(bm, (sx, 0.0, 0.0), (sx, -0.026, 0.0), 0.0048, 0.0042, 3)
            _limb(bm, (sx, -0.026, 0.0), (sx, -0.028, -0.026), 0.0042, 0.0038, 3)
            _limb(bm, (sx, -0.028, -0.026), (sx, -0.034, -0.028), 0.0042, 0.0042, 4)
        elif pose == "crouch":
            _limb(bm, (sx, 0.002, hip), (sx, -0.008, 0.016), 0.0048, 0.0042, 3)
            _limb(bm, (sx, -0.008, 0.016), (sx, 0.0, 0.003), 0.0042, 0.0038, 3)
            _limb(bm, (sx, 0.0, 0.003), (sx, -0.006, 0.0), 0.0042, 0.0042, 4)
        else:
            _limb(bm, (sx, 0.0, hip), (sx, 0.0, 0.004), 0.0048, 0.0040, 3)
            _limb(bm, (sx, 0.0, 0.004), (sx, -0.005, 0.0), 0.0043, 0.0043, 4)
    lean = 0.0 if pose != "crouch" else 0.012
    # torso (puffy coat) + head
    tz0, tz1 = hip, hip + 0.029
    _limb(bm, (0, lean * 0.2, tz0), (0, -lean, tz1), 0.0108, 0.0098, 0, segs=10)
    _sphere(bm, (0, -lean, tz1 + 0.001), (0.0098, 0.0075, 0.005), 0, 1)
    hz = tz1 + 0.0105
    _sphere(bm, (0, -lean - 0.001, hz), (0.0098, 0.0095, 0.0100), 1, 2)
    # face bits (eyes) + scarf
    for sx in (-0.0035, 0.0035):
        _sphere(bm, (sx, -lean - 0.0098, hz + 0.0012), (0.0013, 0.0008, 0.0016), 5, 1)
    _limb(bm, (0, -lean, tz1 - 0.001), (0, -lean - 0.0005, tz1 + 0.003), 0.0105, 0.0095, 2, segs=10)
    if helmet:
        _sphere(bm, (0, -lean - 0.001, hz + 0.0025), (0.0108, 0.0105, 0.0085), 2, 2)
        _box_to_bm(bm, (0, -lean - 0.0098, hz + 0.0012), (0.015, 0.004, 0.0042), 5)   # goggles
    elif cap:
        _sphere(bm, (0, -lean - 0.001, hz + 0.003), (0.0104, 0.0100, 0.0070), 2, 2)
        _box_to_bm(bm, (0, -lean - 0.011, hz + 0.0045), (0.012, 0.007, 0.0014), 2)
    else:
        _sphere(bm, (0, -lean - 0.001, hz + 0.0035), (0.0106, 0.0102, 0.0072), 2, 2)
        _sphere(bm, (0, -lean - 0.001, hz + 0.0115), (0.0032, 0.0032, 0.0032), 1, 1)   # pompom (hat colour mat set below)
    body = _finish(col, bm, name + "_Body", mats, smooth=True)
    body.parent = root
    # arms: pivot at the shoulder so they can swing / hold a wheel
    arms = []
    for sx, tag in ((-1, "R"), (1, "L")):
        bm = bmesh.new()
        _limb(bm, (0, 0, 0), (0, 0, -0.016), 0.0042, 0.0036, 0, segs=6)
        _limb(bm, (0, 0, -0.016), (0, 0, -0.026), 0.0036, 0.0034, 0, segs=6)
        _sphere(bm, (0, 0, -0.0275), (0.0036, 0.0036, 0.0036), 5, 1)
        arm = _finish(col, bm, f"{name}_Arm{tag}", mats, smooth=True)
        arm.parent = root
        arm.location = (sx * 0.0125, -lean * 0.8, tz1 - 0.003)
        arms.append(arm)
    if pose == "sit":
        pass
    res = {"root": root, "body": body, "arm_L": arms[1], "arm_R": arms[0], "gear": None, "h": hz + 0.011}
    # gear
    if gear in ("ski", "board", "poles"):
        bm = bmesh.new()
        gm = [get_matte_material("Mat_Ski_Gear", (0.1, 0.1, 0.12), rough=0.4, metallic=0.3),
              get_matte_material(name + "_Board", hat, rough=0.35, metallic=0.1)]
        if gear == "board":
            _box_to_bm(bm, (0, 0, 0.0016), (0.015, 0.082, 0.003), 1)
            _box_to_bm(bm, (0, -0.040, 0.0045), (0.014, 0.004, 0.0035), 1)
            _box_to_bm(bm, (0, 0.040, 0.0045), (0.014, 0.004, 0.0035), 1)
        elif gear == "ski":
            for sx in (-0.0075, 0.0075):
                _box_to_bm(bm, (sx, -0.004, 0.0015), (0.0045, 0.10, 0.003), 0)
                _box_to_bm(bm, (sx, -0.054, 0.004), (0.0045, 0.012, 0.003), 0)
        else:
            for sx in (-0.0165, 0.0165):
                _limb(bm, (sx, -0.012, 0.0), (sx + 0.003, -0.030, 0.050), 0.0010, 0.0010, 0, segs=4)
        g = _finish(col, bm, name + "_Gear", gm)
        g.parent = root
        res["gear"] = g
    root.scale = (scale * HUMAN_SCALE,) * 3
    return res


def pose_arms(person, frame, L=(0.0, 0.0, 0.0), R=(0.0, 0.0, 0.0)):
    kf_obj(person["arm_L"], frame, rot=L)
    kf_obj(person["arm_R"], frame, rot=R)


def animate_driver(person, f0, f1, step=6, seed=1):
    """Hands on the wheel (arms forward), little head/body nods while driving."""
    set_key_interp('BEZIER')
    rnd = random.Random(seed)
    for f in range(f0, f1 + 1, step):
        sec = f / 24.0
        kf_obj(person["arm_L"], f, rot=(-1.25 + 0.04 * math.sin(sec * 1.7), 0.0, 0.18))
        kf_obj(person["arm_R"], f, rot=(-1.25 + 0.04 * math.sin(sec * 1.3 + 1), 0.0, -0.18))
        kf_obj(person["body"], f, rot=(0.02 * math.sin(sec * 0.9), 0.0, 0.10 * math.sin(sec * 0.6 + rnd.random())))


def animate_person_walk(person, ground, pts, f0, f1, step=2, speed_pts=None, bob=0.0045, hide_outside=False):
    """Walk a person along (x, y) waypoints at constant speed (arc-length), feet on the ground.
    Body bobs and rocks, arms swing opposite to each other.  Faces the direction of travel."""
    from assets.riders import sample_path, _at
    set_key_interp('BEZIER')
    path, cum = sample_path(pts, step=0.02)
    L = cum[-1]
    root = person["root"]
    sc0 = root.scale[0]
    frames = list(range(int(f0), int(f1) + 1, step))
    if frames[-1] != int(f1):
        frames.append(int(f1))
    # smooth heading: look at the path a little ahead and behind
    prev = None
    for f in frames:
        u = (f - f0) / max(1, f1 - f0)
        s = u * L
        p, _ = _at(path, cum, s)
        a, _ = _at(path, cum, max(0.0, s - 0.06))
        b, _ = _at(path, cum, min(L, s + 0.06))
        d = b - a
        yaw = math.atan2(d.x, -d.y) if d.length > 1e-6 else (prev if prev is not None else 0.0)
        if prev is not None:
            while yaw - prev > math.pi:
                yaw -= 2 * math.pi
            while yaw - prev < -math.pi:
                yaw += 2 * math.pi
        prev = yaw
        z = ground.z(p.x, p.y, default=0.0)
        ph = s / 0.055 * math.pi                     # one stride per ~0.11 BU
        kf_obj(root, f, loc=(p.x, p.y, z + abs(math.sin(ph)) * bob), rot=(0.0, 0.0, yaw))
        sw = 0.55 * math.sin(ph)
        kf_obj(person["arm_L"], f, rot=(sw, 0.0, 0.08))
        kf_obj(person["arm_R"], f, rot=(-sw, 0.0, -0.08))
        kf_obj(person["body"], f, rot=(0.0, 0.04 * math.sin(ph), 0.0))
    if hide_outside:
        kf_obj(root, f0 - 1, scale=(0.0001,) * 3)
        kf_obj(root, f0, scale=(sc0,) * 3)
        kf_obj(root, f1, scale=(sc0,) * 3)
        kf_obj(root, f1 + 1, scale=(0.0001,) * 3)
    return L


def animate_person_patrol(person, ground, patrol, f0, f1, step=2, bob=0.0045, seed=0):
    """Endless walk plan (assets.crowd_plan.Patrol): walk A -> B, stand and look at the shop, turn, walk back ...
    The person exists and is visible for the whole film (no scale pop, no hiding).  Keys every `step` frames while
    something changes, sparse (every 24 frames, idle sway) while standing still."""
    set_key_interp('BEZIER')
    root = person["root"]
    frames = list(range(int(f0), int(f1) + 1, step))
    if frames[-1] != int(f1):
        frames.append(int(f1))
    S = [patrol.state(f) for f in frames]
    sig = [(round(s[0], 4), round(s[1], 4), round(s[2], 3), round(s[4], 3)) for s in S]
    from core.compat import unwrap_yaw
    prev = None
    last_key = -10 ** 6
    for i, f in enumerate(frames):
        same_prev = i > 0 and sig[i] == sig[i - 1]
        same_next = i < len(frames) - 1 and sig[i] == sig[i + 1]
        edge = i == 0 or i == len(frames) - 1 or not (same_prev and same_next)
        if not edge and f - last_key < 24:
            continue
        last_key = f
        x, y, yaw, s, env = S[i]
        yaw = unwrap_yaw(prev, yaw)
        prev = yaw
        ph = s / 0.055 * math.pi
        z = ground.z(x, y, default=0.0)
        if env > 0.0:
            kf_obj(root, f, loc=(x, y, z + abs(math.sin(ph)) * bob * env), rot=(0.0, 0.0, yaw))
            sw = 0.55 * math.sin(ph) * env
            kf_obj(person["arm_L"], f, rot=(sw, 0.0, 0.08))
            kf_obj(person["arm_R"], f, rot=(-sw, 0.0, -0.08))
            kf_obj(person["body"], f, rot=(0.0, 0.04 * math.sin(ph) * env, 0.0))
        else:                                                    # standing: little idle sway
            sec = f / 24.0
            kf_obj(root, f, loc=(x, y, z), rot=(0.0, 0.0, yaw))
            kf_obj(person["arm_L"], f, rot=(0.05 * math.sin(sec * 0.9 + seed), 0.0, 0.08))
            kf_obj(person["arm_R"], f, rot=(0.05 * math.sin(sec * 0.8 + seed + 1.0), 0.0, -0.08))
            kf_obj(person["body"], f, rot=(0.0, 0.012 * math.sin(sec * 0.7 + seed), 0.0))


def animate_person_standing(person, f0, f1, yaw, seed=0, chat=True, step=24):
    """A person who stays where they stand: gestures (chatting) or shifts weight (looking at a window)."""
    set_key_interp('BEZIER')
    root = person["root"]
    root.rotation_euler = (0.0, 0.0, yaw)
    amp = 0.30 if chat else 0.07
    for f in range(int(f0), int(f1) + 1, step):
        sec = f / 24.0
        kf_obj(person["arm_L"], f, rot=(-0.25 * amp / 0.3 * math.sin(sec * 1.1 + seed), 0.0, 0.1 + 0.08 * amp / 0.3 * math.sin(sec * 0.7 + seed)))
        kf_obj(person["arm_R"], f, rot=(0.10 - amp * 0.4 * math.sin(sec * 1.3 + seed + 2.0), 0.0, -0.1))
        kf_obj(person["body"], f, rot=(0.0, 0.02 * math.sin(sec * 0.6 + seed), (0.07 if chat else 0.02) * math.sin(sec * 0.5 + seed)))


def person_set_hidden(person, f_show, f_hide=None):
    """Scale-pop show/hide of the whole person (root)."""
    from assets.props_extra import hide_scale
    hide_scale(person["root"], f_show, f_hide if f_hide is not None else f_show + 10 ** 6, full_scale=person["root"].scale[0])


def random_person(col, name, rng, gear=None, pose="stand", scale=1.0):
    coat, hat = rng.choice(PALETTE)
    return build_person(col, name, pose=pose, coat=coat, hat=hat, skin=rng.choice(SKINS),
                        pants=rng.choice([(0.08, 0.09, 0.14), (0.15, 0.15, 0.2), (0.25, 0.18, 0.12)]),
                        gear=gear, scale=scale, helmet=(gear in ("ski", "board") and rng.random() < 0.6),
                        cap=(rng.random() < 0.25))
