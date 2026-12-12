import math
from mathutils import Vector
from .compat import yaw_for_neg_y, kf_obj, kf_bone, set_key_interp
from .camera import _hermite_eval


# ------------------------------------------------------------------------------
# Path helpers
# ------------------------------------------------------------------------------
class WalkPath:
    """Smooth (Catmull-Rom) path through waypoints, parametrised by chord length."""

    def __init__(self, waypoints):
        pts = [Vector(p if len(p) == 3 else (p[0], p[1], 0.0)) for p in waypoints]
        keys, acc = [(0.0, pts[0])], 0.0
        for i in range(1, len(pts)):
            acc += max((pts[i] - pts[i - 1]).length, 1e-6)
            keys.append((acc, pts[i]))
        self.keys, self.length = keys, acc
        self.single = len(pts) == 1

    def at(self, s):
        if self.single:
            return self.keys[0][1].copy()
        return _hermite_eval(self.keys, max(0.0, min(self.length, s)))


def _trapezoid(t, a=0.16):
    """position fraction & normalised speed for accelerate / cruise / brake profile."""
    a = min(0.49, a)
    vmax = 1.0 / (1.0 - a)
    t = max(0.0, min(1.0, t))
    if t < a:
        return vmax * t * t / (2 * a), t / a
    if t > 1 - a:
        return 1 - vmax * (1 - t) ** 2 / (2 * a), (1 - t) / a
    return vmax * (t - a / 2), 1.0


def _walk(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose_fn, step=2):
    set_key_interp('BEZIER')
    path = WalkPath(waypoints)
    dur = max(1, f_end - f_start)
    frames = list(range(int(f_start), int(f_end) + 1, step))
    if frames[-1] != int(f_end):
        frames.append(int(f_end))
    last_yaw = None
    last = None
    for f in frames:
        t = (f - f_start) / dur
        frac, env = _trapezoid(t)
        s = frac * path.length
        p = path.at(s)
        ahead = path.at(min(path.length, s + 0.02))
        d = ahead - p
        if d.length < 1e-5:
            d = p - path.at(max(0.0, s - 0.02))
        yaw = yaw_for_neg_y(d.x, d.y) if d.length > 1e-6 else (last_yaw or 0.0)
        if last_yaw is not None:
            while yaw - last_yaw > math.pi:
                yaw -= 2.0 * math.pi
            while yaw - last_yaw < -math.pi:
                yaw += 2.0 * math.pi
            # limit turn rate so the body swings round instead of snapping
            yaw = last_yaw + max(-0.35, min(0.35, yaw - last_yaw))
        last_yaw = yaw
        phase = (s / stride_len) * 2.0 * math.pi
        z = (ground.z(p.x, p.y, default=p.z) + ground_off) if ground is not None else p.z
        pose_fn(rig, f, p.x, p.y, z, yaw, phase, env)
        last = (p.x, p.y, z, yaw)
    # settle: all walk bones back to neutral on the last frame
    return last


def animate_pigeon_walk(rig, f_start, f_end, waypoints, step_freq=1.8, stride_scale=1.0,
                        step_frames=2, ground=None, ground_off=0.0, stride_len=0.045):
    def pose(rig, f, x, y, z, yaw, phase, env):
        hop = abs(math.sin(phase)) * 0.0035 * env
        waddle = math.sin(phase) * 0.06 * env
        kf_obj(rig, f, loc=(x, y, z + hop), rot=(0.0, waddle, yaw))
        la = 0.40 * stride_scale * env
        kf_bone(rig, "leg.L", f, rot=(math.sin(phase) * la, 0.0, 0.0))
        kf_bone(rig, "leg.R", f, rot=(-math.sin(phase) * la, 0.0, 0.0))
        kf_bone(rig, "foot.L", f, rot=(-math.sin(phase) * 0.22 * env, 0.0, 0.0))
        kf_bone(rig, "foot.R", f, rot=(math.sin(phase) * 0.22 * env, 0.0, 0.0))
        # pigeon head "pecks" forward/back with each step
        kf_bone(rig, "head", f, rot=(0.05 + 0.13 * math.sin(phase + 1.2) * env, 0.0, 0.0))
        kf_bone(rig, "neck", f, rot=(0.06 * math.sin(phase + 0.6) * env, 0.0, 0.0))
        kf_bone(rig, "wing_upper.L", f, rot=(0.0, -0.06 * env - 0.05 * math.sin(phase), 0.0))
        kf_bone(rig, "wing_upper.R", f, rot=(0.0, 0.06 * env + 0.05 * math.sin(phase), 0.0))
        kf_bone(rig, "tail_base", f, rot=(0.07 * math.sin(phase * 2.0) * env, 0.0, 0.0))

    key_pigeon_root_drop(rig, f_start, 0.0)
    last = _walk(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose, step_frames)
    key_pigeon_root_drop(rig, f_end, 0.0)
    _settle_pigeon(rig, f_end + 1, last)
    return last


def _settle_pigeon(rig, f, last):
    x, y, z, yaw = last
    kf_obj(rig, f, loc=(x, y, z), rot=(0.0, 0.0, yaw))
    for b in ("leg.L", "leg.R", "foot.L", "foot.R", "head", "neck", "wing_upper.L", "wing_upper.R", "tail_base"):
        kf_bone(rig, b, f, rot=(0.0, 0.0, 0.0))


def animate_capybara_walk(rig, f_start, f_end, waypoints, step_freq=2.5, step_frames=2,
                          ground=None, ground_off=0.0, stride_len=0.034):
    def pose(rig, f, x, y, z, yaw, phase, env):
        hop = abs(math.sin(phase)) * 0.0022 * env
        roll = math.sin(phase) * 0.07 * env
        kf_obj(rig, f, loc=(x, y, z + hop), rot=(0.0, roll, yaw))
        kf_bone(rig, "foot.L", f, rot=(math.sin(phase) * 0.32 * env, 0.0, 0.0))
        kf_bone(rig, "foot.R", f, rot=(-math.sin(phase) * 0.32 * env, 0.0, 0.0))
        kf_bone(rig, "arm.L", f, rot=(-math.sin(phase) * 0.26 * env, 0.0, 0.0))
        kf_bone(rig, "arm.R", f, rot=(math.sin(phase) * 0.26 * env, 0.0, 0.0))
        kf_bone(rig, "body", f, rot=(0.03 * math.sin(phase * 2.0) * env, 0.0, 0.0))
        kf_bone(rig, "head", f, rot=(0.05 * math.sin(phase * 2.0 + 0.8) * env, 0.0, 0.0))
        kf_bone(rig, "ear.L", f, rot=(0.0, 0.14 * math.sin(phase * 2.0) * env, 0.0))
        kf_bone(rig, "ear.R", f, rot=(0.0, -0.14 * math.sin(phase * 2.0) * env, 0.0))

    last = _walk(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose, step_frames)
    x, y, z, yaw = last
    kf_obj(rig, f_end + 1, loc=(x, y, z), rot=(0.0, 0.0, yaw))
    for b in ("foot.L", "foot.R", "arm.L", "arm.R", "body", "head", "ear.L", "ear.R"):
        kf_bone(rig, b, f_end + 1, rot=(0.0, 0.0, 0.0))
    return last


# ------------------------------------------------------------------------------
# Idle (breathing, head looks, ear twitch, happy hops)
# ------------------------------------------------------------------------------
def _frames(f_start, f_end, step):
    fr = list(range(int(f_start), int(f_end) + 1, step))
    if fr[-1] != int(f_end):
        fr.append(int(f_end))
    return fr


def animate_pigeon_idle(rig, f_start, f_end, base_loc, base_yaw, head_pitch=0.0, head_yaw_amp=0.18,
                        excited_flap=False, step_frames=4, ground=None, ground_off=0.0):
    set_key_interp('BEZIER')
    key_pigeon_root_drop(rig, f_start, 0.0)
    key_pigeon_root_drop(rig, f_end, 0.0)
    z0 = (ground.z(base_loc[0], base_loc[1], default=base_loc[2]) + ground_off) if ground is not None else base_loc[2]
    for f in _frames(f_start, f_end, step_frames):
        t = (f - f_start) / max(1, f_end - f_start)
        sec = (f - f_start) / 24.0
        env = min(1.0, t * 6.0) * min(1.0, (1.0 - t) * 6.0)
        hop = (abs(math.sin(sec * 5.2)) * 0.004 * env) if excited_flap else 0.0
        kf_obj(rig, f, loc=(base_loc[0], base_loc[1], z0 + hop), rot=(0.0, 0.0, base_yaw))
        kf_bone(rig, "chest", f, rot=(0.03 * math.sin(sec * 2.2), 0.0, 0.0))
        # looks around in little darts (smooth sum of two waves)
        look = math.sin(sec * 1.4) * 0.7 + math.sin(sec * 3.1 + 1.0) * 0.3
        kf_bone(rig, "head", f, rot=(head_pitch + 0.06 * math.sin(sec * 2.8), 0.0, head_yaw_amp * look))
        if excited_flap:
            flap = 0.28 * (0.5 + 0.5 * math.sin(sec * 7.0)) * env
            kf_bone(rig, "wing_upper.L", f, rot=(0.0, -flap, 0.0))
            kf_bone(rig, "wing_upper.R", f, rot=(0.0, flap, 0.0))
            kf_bone(rig, "tail_base", f, rot=(0.14 * math.sin(sec * 6.0), 0.0, 0.0))
        else:
            kf_bone(rig, "wing_upper.L", f, rot=(0.0, -0.02 * math.sin(sec * 2.0), 0.0))
            kf_bone(rig, "wing_upper.R", f, rot=(0.0, 0.02 * math.sin(sec * 2.0), 0.0))


def animate_capybara_idle(rig, f_start, f_end, base_loc, base_yaw, head_pitch=0.0, happy_hop=False,
                          step_frames=4, ground=None, ground_off=0.0):
    set_key_interp('BEZIER')
    z0 = (ground.z(base_loc[0], base_loc[1], default=base_loc[2]) + ground_off) if ground is not None else base_loc[2]
    for f in _frames(f_start, f_end, step_frames):
        t = (f - f_start) / max(1, f_end - f_start)
        sec = (f - f_start) / 24.0
        env = min(1.0, t * 6.0) * min(1.0, (1.0 - t) * 6.0)
        hop = (abs(math.sin(sec * 6.2)) * 0.003 * env) if happy_hop else 0.0
        kf_obj(rig, f, loc=(base_loc[0], base_loc[1], z0 + hop), rot=(0.0, 0.0, base_yaw))
        breath = 1.0 + 0.012 * math.sin(sec * 2.2 * math.pi * 0.5)
        kf_bone(rig, "body", f, rot=(0.03 * math.sin(sec * 2.5), 0.0, 0.0), scale=(1.0, 1.0, breath))
        kf_bone(rig, "head", f, rot=(head_pitch + 0.05 * math.sin(sec * 2.1), 0.0, 0.14 * math.sin(sec * 1.1)))
        twitch = 0.18 * math.sin(sec * 4.5) * (0.5 + 0.5 * math.sin(sec * 0.7))
        kf_bone(rig, "ear.L", f, rot=(0.0, twitch, 0.0))
        kf_bone(rig, "ear.R", f, rot=(0.0, -twitch, 0.0))


PIGEON_SEAT_DROP = 0.035      # world units (~3.5 cm): seated pigeon sits lower than before


def key_pigeon_root_drop(rig, frame, dz):
    """Lower the whole pigeon by dz world units via the root bone (converted to bone-local axes)."""
    set_key_interp('BEZIER')
    pb = rig.pose.bones["root"]
    m = pb.bone.matrix_local.to_3x3()
    local = m.inverted() @ Vector((0.0, 0.0, -float(dz)))
    kf_bone(rig, "root", frame, loc=tuple(local))


def pose_pigeon_seated(rig, frame, leg_angle=1.15, lean=0.10, wing_spread=0.12, drop=PIGEON_SEAT_DROP):
    set_key_interp('BEZIER')
    key_pigeon_root_drop(rig, frame, drop * max(0.0, min(1.0, leg_angle / 1.1)))
    kf_bone(rig, "pelvis", frame, rot=(lean, 0.0, 0.0))
    kf_bone(rig, "leg.L", frame, rot=(-leg_angle, 0.0, 0.0))
    kf_bone(rig, "leg.R", frame, rot=(-leg_angle, 0.0, 0.0))
    kf_bone(rig, "foot.L", frame, rot=(0.45, 0.0, 0.0))
    kf_bone(rig, "foot.R", frame, rot=(0.45, 0.0, 0.0))
    kf_bone(rig, "wing_upper.L", frame, rot=(0.0, -wing_spread, 0.0))
    kf_bone(rig, "wing_upper.R", frame, rot=(0.0, wing_spread, 0.0))


def pose_pigeon_ski(rig, frame, crouch=0.40, lean=0.28, push=0.0, spread=0.16, drop=-0.0187):
    """Pigeon STANDING on skis: legs extended (slight knee bend), body leaning forward, wings holding the poles.
    push = pole swing (-1 back .. +1 forward).  The default drop was measured (tools/probe_pigeon_ski.py): the lowest
    point of the feet then rests on the bindings (z ~ +0.009 above the rig origin = the snow); the crouch lowers
    the feet's reach by ~3.6 mm per unit."""
    set_key_interp('BEZIER')
    key_pigeon_root_drop(rig, frame, drop - 0.0036 * crouch)
    kf_bone(rig, "pelvis", frame, rot=(lean * 0.6, 0.0, 0.0))
    kf_bone(rig, "leg.L", frame, rot=(-crouch * 0.55, 0.0, 0.0))
    kf_bone(rig, "leg.R", frame, rot=(-crouch * 0.55, 0.0, 0.0))
    kf_bone(rig, "foot.L", frame, rot=(crouch * 0.45, 0.0, 0.0))
    kf_bone(rig, "foot.R", frame, rot=(crouch * 0.45, 0.0, 0.0))
    kf_bone(rig, "wing_upper.L", frame, rot=(0.55 * push, -spread, 0.0))
    kf_bone(rig, "wing_upper.R", frame, rot=(0.55 * push, spread, 0.0))


def pose_capybara_seated(rig, frame, lean=0.05, foot_tuck=0.45):
    set_key_interp('BEZIER')
    kf_bone(rig, "body", frame, rot=(lean, 0.0, 0.0))
    kf_bone(rig, "foot.L", frame, rot=(-foot_tuck, 0.0, 0.0))
    kf_bone(rig, "foot.R", frame, rot=(-foot_tuck, 0.0, 0.0))
    kf_bone(rig, "arm.L", frame, rot=(-0.22, 0.0, 0.0))
    kf_bone(rig, "arm.R", frame, rot=(-0.22, 0.0, 0.0))



# camera animation now lives in core/camera.py (spline path + shake); keep old import path working
from .camera import animate_camera_sequence as _animate_camera_sequence  # noqa: E402


def animate_camera_sequence(cam, target_empty, cam_keys, target_keys, lens_keys=None, **kw):
    return _animate_camera_sequence(cam, target_empty, cam_keys, target_keys, lens_keys, **kw)
