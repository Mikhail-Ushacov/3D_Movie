"""Cinematic camera helpers: spline paths, easing, subtle hand-held shake, DoF keys."""
import math
import random
import bpy
from mathutils import Vector
from .compat import kf_obj, set_key_interp
from . import timing


def _hermite_eval(keys, f):
    """keys: list of (frame, Vector). Catmull-Rom style cubic Hermite, zero end tangents."""
    n = len(keys)
    if n == 1:
        return keys[0][1].copy()
    if f <= keys[0][0]:
        return keys[0][1].copy()
    if f >= keys[-1][0]:
        return keys[-1][1].copy()
    i = 0
    while i < n - 2 and f > keys[i + 1][0]:
        i += 1
    f0, p0 = keys[i]
    f1, p1 = keys[i + 1]
    dt = float(f1 - f0)

    def tangent(j):
        if j <= 0 or j >= n - 1:
            return Vector((0.0, 0.0, 0.0))
        fa, pa = keys[j - 1]
        fb, pb = keys[j + 1]
        return (pb - pa) / max(1.0, float(fb - fa))

    m0, m1 = tangent(i), tangent(i + 1)
    u = (f - f0) / dt
    u2, u3 = u * u, u * u * u
    h00 = 2 * u3 - 3 * u2 + 1
    h10 = u3 - 2 * u2 + u
    h01 = -2 * u3 + 3 * u2
    h11 = u3 - u2
    return p0 * h00 + m0 * (h10 * dt) + p1 * h01 + m1 * (h11 * dt)


class _Shake:
    def __init__(self, seed, amp, speed=1.0):
        r = random.Random(seed)
        self.amp = amp
        self.terms = [(r.uniform(0.6, 1.6) * speed, r.uniform(0, 6.28), r.uniform(0.6, 1.0)) for _ in range(9)]

    def __call__(self, f):
        out = []
        for ax in range(3):
            v = 0.0
            for k in range(3):
                w, ph, a = self.terms[ax * 3 + k]
                v += a * math.sin(f * w * (0.045 + 0.06 * k) + ph)
            out.append(v * self.amp / 1.8)
        return Vector(out)


PULLBACK = 1.30        # cameras sit further from their target ...
LENS_SCALE = 0.78      # ... and use a wider lens (never below LENS_MIN)
LENS_MIN = 14.0


def animate_camera_sequence(cam, target_empty, cam_keys, target_keys, lens_keys=None,
                            shake=0.0, step=2, seed=0, fstop_keys=None,
                            pullback=None, lens_scale=None, ground=None, min_clear=0.03, clamp=None):
    """cam_keys / target_keys: [(story_frame, (x,y,z))].  Samples a smooth spline every
    `step` frames (+ optional hand-held shake) so the track-to camera never jerks."""
    set_key_interp('BEZIER')
    ck = [(f, Vector(p)) for f, p in cam_keys]
    tk = [(f, Vector(p)) for f, p in target_keys]
    f0 = min(ck[0][0], tk[0][0])
    f1 = max(ck[-1][0], tk[-1][0])
    sh_c = _Shake(seed * 2 + 1, shake)
    sh_t = _Shake(seed * 2 + 2, shake * 0.45, speed=0.8)
    frames = list(range(int(f0), int(f1) + 1, step))
    if frames[-1] != f1:
        frames.append(int(f1))
    pullback = PULLBACK if pullback is None else pullback
    lens_scale = LENS_SCALE if lens_scale is None else lens_scale
    for f in frames:
        pc = _hermite_eval(ck, f)
        pt = _hermite_eval(tk, f)
        if pullback != 1.0:
            pc = pt + (pc - pt) * pullback
        if ground is not None:
            gz = ground.z(pc.x, pc.y, default=None)
            if gz is not None and pc.z < gz + min_clear:
                pc.z = gz + min_clear
        if clamp:
            for ax, (lo, hi) in clamp.items():
                i = "xyz".index(ax)
                pc[i] = max(lo, min(hi, pc[i]))
        if shake > 0:
            # keep first/last frame calm so cuts are clean
            fade = min(1.0, (f - f0) / 12.0, (f1 - f) / 12.0)
            pc = pc + sh_c(f) * max(0.0, fade)
            pt = pt + sh_t(f) * max(0.0, fade)
        kf_obj(cam, f, loc=tuple(pc))
        if target_empty is not None:
            kf_obj(target_empty, f, loc=tuple(pt))
    if lens_keys:
        lk = [(f, Vector((l, 0, 0))) for f, l in lens_keys]
        for f in frames:
            cam.data.lens = max(LENS_MIN, float(_hermite_eval(lk, f).x) * lens_scale)
            cam.data.keyframe_insert(data_path="lens", frame=timing.T(f))
    if fstop_keys:
        fk = [(f, Vector((v, 0, 0))) for f, v in fstop_keys]
        for f in frames[::2]:
            cam.data.dof.aperture_fstop = float(_hermite_eval(fk, f).x)
            cam.data.dof.keyframe_insert(data_path="aperture_fstop", frame=timing.T(f))


def create_tracked_camera(name, collection, target_obj=None, lens=35.0, fstop=11.0):
    cam_data = bpy.data.cameras.new(name + "_Data")
    cam_data.lens = float(lens)
    cam_data.clip_start = 0.004
    cam_data.clip_end = 400.0
    cam_data.dof.use_dof = (target_obj is not None)
    if target_obj is not None:
        cam_data.dof.focus_object = target_obj
        cam_data.dof.aperture_fstop = float(fstop)
    cam_obj = bpy.data.objects.new(name, cam_data)
    collection.objects.link(cam_obj)
    if target_obj is not None:
        con = cam_obj.constraints.new(type='TRACK_TO')
        con.target = target_obj
        con.track_axis = 'TRACK_NEGATIVE_Z'
        con.up_axis = 'UP_Y'
    return cam_obj


def add_shot(scene, col, tag, f0, cam_keys, target_keys, lens=30.0, fstop=6.0, lens_keys=None,
             shake=0.0010, seed=0, name=None, marker=True, **kw):
    """One camera shot: creates target + tracked camera, animates the spline path and drops a camera marker at
    story frame f0 (the first frame of the shot).  Returns the camera object."""
    from .compat import add_cam_marker, create_tracked_camera as _ctc
    t = bpy.data.objects.new(f"{scene.name[:3]}Target_{tag}", None)
    col.objects.link(t)
    cam = _ctc(f"{scene.name[:3]}Cam_{tag}", col, target_obj=t, lens=lens, fstop=fstop)
    if lens_keys is None:
        lens_keys = [(cam_keys[0][0], lens), (cam_keys[-1][0], lens)]
    animate_camera_sequence(cam, t, cam_keys, target_keys, lens_keys=lens_keys, shake=shake, seed=seed, **kw)
    if marker:
        add_cam_marker(scene, f0, cam, name or f"{scene.name[:3]}{tag}")
    return cam
