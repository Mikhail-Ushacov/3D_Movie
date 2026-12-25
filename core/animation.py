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


# Soft gait (scenes 3-6 switch it on with set_smooth(True)).  The old gait tied the step length to the speed only, which
# gave a full leg cycle in 4-5 frames: aliased legs, a rattling head and snapping turns.
SMOOTH = False
CYCLE_MIN = 13.0          # frames of one full cycle (two steps) at cruise speed, never faster


def set_smooth(on=True):
    global SMOOTH
    SMOOTH = bool(on)


def _hop(phase):
    """0..1 body lift, two per cycle; soft landing in the smooth gait instead of the cusp of |sin|."""
    s = math.sin(phase)
    return s * s if SMOOTH else abs(s)


def _gauss(vals, sigma):
    r = int(3 * sigma + 0.5)
    w = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-r, r + 1)]
    tot, n = sum(w), len(vals)
    return [sum(w[k + r] * vals[max(0, min(n - 1, i + k))] for k in range(-r, r + 1)) / tot for i in range(n)]


def _walk_smooth(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose_fn, start_yaw=None, z_fn=None):
    """Every frame keyed, steady cadence, soft start / stop, the body swings round into the walking direction."""
    set_key_interp('BEZIER')
    path = WalkPath(waypoints)
    f0, f1 = int(f_start), int(f_end)
    dur = max(1, f1 - f0)
    a = min(0.45, 22.0 / dur)
    cruise = path.length / (dur * (1.0 - a))
    stride = max(stride_len, cruise * CYCLE_MIN)
    # whole number of half cycles: the walk ends with both feet under the body
    stride = path.length / (max(1, round(path.length / stride * 2.0)) / 2.0) if path.length > 1e-6 else stride
    S = []
    for f in range(f0, f1 + 1):
        frac, env = _trapezoid((f - f0) / dur, a)
        S.append((frac * path.length, _smooth(env)))
    yaws, prev = [], start_yaw
    for s, _ in S:
        lo, hi = path.at(max(0.0, s - 0.015)), path.at(min(path.length, s + 0.025))
        d = hi - lo
        yaw = yaw_for_neg_y(d.x, d.y) if d.length > 1e-6 else (prev or 0.0)
        if prev is not None:
            yaw += 2.0 * math.pi * round((prev - yaw) / (2.0 * math.pi))
        yaws.append(yaw)
        prev = yaw
    yaws = _gauss(yaws, 5.0)
    if start_yaw is not None:
        n_turn = min(dur * 0.8, 12.0 + 14.0 * abs(yaws[0] - start_yaw))
        yaws = [start_yaw + (y - start_yaw) * _smooth(i / n_turn) for i, y in enumerate(yaws)]
    zs = []
    for s, _ in S:
        p = path.at(s)
        zs.append(z_fn(p.x, p.y) if z_fn is not None else
                  (ground.z(p.x, p.y, default=p.z) + ground_off) if ground is not None else p.z)
    if z_fn is None and ground is not None:
        zs = _gauss(zs, 1.5)
    last = None
    for i, (s, env) in enumerate(S):
        p = path.at(s)
        pose_fn(rig, f0 + i, p.x, p.y, zs[i], yaws[i], (s / stride) * 2.0 * math.pi, env)
        last = (p.x, p.y, zs[i], yaws[i])
    return last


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


def _walk(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose_fn, step=2, start_yaw=None, z_fn=None):
    if SMOOTH:
        return _walk_smooth(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose_fn, start_yaw, z_fn)
    set_key_interp('BEZIER')
    path = WalkPath(waypoints)
    dur = max(1, f_end - f_start)
    frames = list(range(int(f_start), int(f_end) + 1, step))
    if frames[-1] != int(f_end):
        frames.append(int(f_end))
    lim = 0.12 if start_yaw is not None else 0.35
    last_yaw = start_yaw           # (given: the first steps turn from the previous heading instead of snapping)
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
            yaw = last_yaw + max(-lim, min(lim, yaw - last_yaw))
        last_yaw = yaw
        phase = (s / stride_len) * 2.0 * math.pi
        z = (ground.z(p.x, p.y, default=p.z) + ground_off) if ground is not None else p.z
        pose_fn(rig, f, p.x, p.y, z, yaw, phase, env)
        last = (p.x, p.y, z, yaw)
    # settle: all walk bones back to neutral on the last frame
    return last


def animate_pigeon_walk(rig, f_start, f_end, waypoints, step_freq=1.8, stride_scale=1.0,
                        step_frames=2, ground=None, ground_off=0.0, stride_len=0.045, start_yaw=None, head_fn=None, z_fn=None):
    """head_fn(frame) -> head yaw: glances are part of the walk (separate head keys would fight with the walk's own)."""
    def pose(rig, f, x, y, z, yaw, phase, env):
        hop = _hop(phase) * 0.0035 * env
        waddle = math.sin(phase) * 0.06 * env
        hy = head_fn(f) if head_fn else 0.0
        kf_obj(rig, f, loc=(x, y, z + hop), rot=(0.0, waddle, yaw))
        la = 0.40 * stride_scale * env
        kf_bone(rig, "leg.L", f, rot=(math.sin(phase) * la, 0.0, 0.0))
        kf_bone(rig, "leg.R", f, rot=(-math.sin(phase) * la, 0.0, 0.0))
        kf_bone(rig, "foot.L", f, rot=(-math.sin(phase) * 0.22 * env, 0.0, 0.0))
        kf_bone(rig, "foot.R", f, rot=(math.sin(phase) * 0.22 * env, 0.0, 0.0))
        # pigeon head "pecks" forward/back with each step
        if SMOOTH:
            kf_bone(rig, "head", f, rot=(0.05 * env + 0.09 * math.sin(phase + 1.2) * env, 0.0, hy))
            kf_bone(rig, "neck", f, rot=(0.05 * math.sin(phase + 0.6) * env, 0.0, 0.0))
            w = (0.06 + 0.05 * math.sin(phase)) * env
            kf_bone(rig, "wing_upper.L", f, rot=(0.0, -w, 0.0))
            kf_bone(rig, "wing_upper.R", f, rot=(0.0, w, 0.0))
            kf_bone(rig, "tail_base", f, rot=(0.05 * math.sin(phase + 0.4) * env, 0.0, 0.0))
            return
        kf_bone(rig, "head", f, rot=(0.05 + 0.13 * math.sin(phase + 1.2) * env, 0.0, hy))
        kf_bone(rig, "neck", f, rot=(0.06 * math.sin(phase + 0.6) * env, 0.0, 0.0))
        kf_bone(rig, "wing_upper.L", f, rot=(0.0, -0.06 * env - 0.05 * math.sin(phase), 0.0))
        kf_bone(rig, "wing_upper.R", f, rot=(0.0, 0.06 * env + 0.05 * math.sin(phase), 0.0))
        kf_bone(rig, "tail_base", f, rot=(0.07 * math.sin(phase * 2.0) * env, 0.0, 0.0))

    key_pigeon_root_drop(rig, f_start, 0.0)
    last = _walk(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose, step_frames, start_yaw, z_fn)
    key_pigeon_root_drop(rig, f_end, 0.0)
    _settle_pigeon(rig, f_end + 1, last)
    return last


def _settle_pigeon(rig, f, last):
    x, y, z, yaw = last
    kf_obj(rig, f, loc=(x, y, z), rot=(0.0, 0.0, yaw))
    for b in ("leg.L", "leg.R", "foot.L", "foot.R", "head", "neck", "wing_upper.L", "wing_upper.R", "tail_base"):
        kf_bone(rig, b, f, rot=(0.0, 0.0, 0.0))


def animate_capybara_walk(rig, f_start, f_end, waypoints, step_freq=2.5, step_frames=2,
                          ground=None, ground_off=0.0, stride_len=0.034, start_yaw=None, head_fn=None, z_fn=None):
    def pose(rig, f, x, y, z, yaw, phase, env):
        hop = _hop(phase) * 0.0022 * env
        hy = head_fn(f) if head_fn else 0.0
        roll = math.sin(phase) * 0.07 * env
        kf_obj(rig, f, loc=(x, y, z + hop), rot=(0.0, roll, yaw))
        kf_bone(rig, "foot.L", f, rot=(math.sin(phase) * 0.32 * env, 0.0, 0.0))
        kf_bone(rig, "foot.R", f, rot=(-math.sin(phase) * 0.32 * env, 0.0, 0.0))
        kf_bone(rig, "arm.L", f, rot=(-math.sin(phase) * 0.26 * env, 0.0, 0.0))
        kf_bone(rig, "arm.R", f, rot=(math.sin(phase) * 0.26 * env, 0.0, 0.0))
        if SMOOTH:
            kf_bone(rig, "body", f, rot=(0.025 * math.sin(phase + 0.5) * env, 0.0, 0.0))
            kf_bone(rig, "head", f, rot=(0.045 * math.sin(phase + 1.3) * env, 0.0, hy))
            kf_bone(rig, "ear.L", f, rot=(0.0, 0.12 * math.sin(phase + 0.8) * env, 0.0))
            kf_bone(rig, "ear.R", f, rot=(0.0, -0.12 * math.sin(phase + 0.8) * env, 0.0))
            return
        kf_bone(rig, "body", f, rot=(0.03 * math.sin(phase * 2.0) * env, 0.0, 0.0))
        kf_bone(rig, "head", f, rot=(0.05 * math.sin(phase * 2.0 + 0.8) * env, 0.0, hy))
        kf_bone(rig, "ear.L", f, rot=(0.0, 0.14 * math.sin(phase * 2.0) * env, 0.0))
        kf_bone(rig, "ear.R", f, rot=(0.0, -0.14 * math.sin(phase * 2.0) * env, 0.0))

    last = _walk(rig, f_start, f_end, waypoints, stride_len, ground, ground_off, pose, step_frames, start_yaw, z_fn)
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
        hop = (_hop(sec * 5.2) * 0.004 * env) if excited_flap else 0.0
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
        hop = (_hop(sec * 6.2) * 0.003 * env) if happy_hop else 0.0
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


def pose_pigeon_seated(rig, frame, leg_angle=1.15, lean=0.10, wing_spread=0.12, drop=PIGEON_SEAT_DROP, tail_tuck=None):
    set_key_interp('BEZIER')
    key_pigeon_root_drop(rig, frame, drop * max(0.0, min(1.0, leg_angle / 1.1)))
    kf_bone(rig, "pelvis", frame, rot=(lean, 0.0, 0.0))
    if tail_tuck is not None:
        kf_bone(rig, "tail_base", frame, rot=(tail_tuck, 0.0, 0.0))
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
    # the swing stays between "basket just above the snow" and "pole trailing behind": a wider one drove the poles into the ground
    swing = 0.10 + 0.27 * push if crouch > 0.0 else 0.55 * push
    kf_bone(rig, "wing_upper.L", frame, rot=(swing, -spread, 0.0))
    kf_bone(rig, "wing_upper.R", frame, rot=(swing, spread, 0.0))


def pose_capybara_seated(rig, frame, lean=0.05, foot_tuck=0.45):
    set_key_interp('BEZIER')
    kf_bone(rig, "body", frame, rot=(lean, 0.0, 0.0))
    kf_bone(rig, "foot.L", frame, rot=(-foot_tuck, 0.0, 0.0))
    kf_bone(rig, "foot.R", frame, rot=(-foot_tuck, 0.0, 0.0))
    kf_bone(rig, "arm.L", frame, rot=(-0.22, 0.0, 0.0))
    kf_bone(rig, "arm.R", frame, rot=(-0.22, 0.0, 0.0))


def turn_in_place(rig, f0, f1, loc, yaw_a, yaw_b, step=2):
    """Smooth turn on the spot (replaces an instant change of base yaw between two idle segments)."""
    set_key_interp('BEZIER')
    for f in range(int(f0), int(f1) + 1, step):
        u = _smooth((f - f0) / float(max(1, f1 - f0)))
        kf_obj(rig, f, loc=loc, rot=(0.0, 0.0, yaw_a + (yaw_b - yaw_a) * u))


def _smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def animate_board_walk(rig, kind, f0, a, entry, pre_seat, seat, yaw0, yaw_door, yaw_seat, step_up=0.018, seat_lean=0.10):
    """A hero gets into the car on foot - no jumping: turn to the door -> step up on to the floor (one leg lifted, the
    body leans in, a pigeon steadies itself with its wings) -> walk across the floor -> step up on to the seat while
    turning to face forward -> sit down (legs fold).  Yaw is continuous, every frame pair is keyed.
    kind: 'pigeon' | 'capy'.  a: start (curb), entry: first foothold on the floor, pre_seat: floor point in front of the
    seat, seat: seat point (x, y, z).  Returns the last frame (seat pose keyed)."""
    from .compat import unwrap_yaw
    set_key_interp('BEZIER')
    pig = (kind == 'pigeon')
    yd = unwrap_yaw(yaw0, yaw_door)
    ys = unwrap_yaw(yd, yaw_seat)
    dx = math.hypot(pre_seat[0] - entry[0], pre_seat[1] - entry[1])
    t_up = max(14, int(math.hypot(entry[0] - a[0], entry[1] - a[1]) / 0.008) // 2 * 2)
    t_turn, t_walk, t_seat, t_sit = 16, (int(dx / 0.011) // 2 * 2 if dx > 0.03 else 0), 12, 12
    seat_drop = PIGEON_SEAT_DROP if pig else 0.0

    def lerp3(p, q, u):
        return tuple(p[i] + (q[i] - p[i]) * u for i in range(3))

    def pose(f, pos, yaw, lift_l=0.0, lift_r=0.0, lean=0.0, wing=0.0, sit=0.0):
        kf_obj(rig, f, loc=pos, rot=(0.0, 0.0, yaw))
        if pig:
            key_pigeon_root_drop(rig, f, seat_drop * sit)
            kf_bone(rig, "pelvis", f, rot=(lean + 0.10 * sit, 0.0, 0.0))
            kf_bone(rig, "leg.L", f, rot=(-0.85 * lift_l - 1.15 * sit, 0.0, 0.0))
            kf_bone(rig, "leg.R", f, rot=(-0.85 * lift_r - 1.15 * sit, 0.0, 0.0))
            kf_bone(rig, "foot.L", f, rot=(0.35 * lift_l + 0.45 * sit, 0.0, 0.0))
            kf_bone(rig, "foot.R", f, rot=(0.35 * lift_r + 0.45 * sit, 0.0, 0.0))
            w = 0.06 + 0.35 * wing + 0.06 * sit
            kf_bone(rig, "wing_upper.L", f, rot=(0.0, -w, 0.0))
            kf_bone(rig, "wing_upper.R", f, rot=(0.0, w, 0.0))
            kf_bone(rig, "head", f, rot=(0.08 + 0.10 * lean, 0.0, 0.0))
        else:
            kf_bone(rig, "body", f, rot=(lean + 0.05 * sit, 0.0, 0.0))
            kf_bone(rig, "foot.L", f, rot=(-0.55 * lift_l - 0.45 * sit, 0.0, 0.0))
            kf_bone(rig, "foot.R", f, rot=(-0.55 * lift_r - 0.45 * sit, 0.0, 0.0))
            kf_bone(rig, "arm.L", f, rot=(-0.60 * lift_r - 0.22 * sit - 0.5 * wing, 0.0, 0.0))
            kf_bone(rig, "arm.R", f, rot=(-0.60 * lift_l - 0.22 * sit - 0.5 * wing, 0.0, 0.0))
            kf_bone(rig, "head", f, rot=(0.06 * lean * 4, 0.0, 0.0))

    def step_up_phase(fs, n, p0, p1, yaw_a, yaw_b, turn_from):
        for k in range(0, n + 1, 2 if n > 1 else 1):
            u = k / float(n)
            e = _smooth(u)
            pos = lerp3(p0, p1, e)
            pos = (pos[0], pos[1], pos[2] + math.sin(math.pi * u) * step_up)
            yaw = yaw_a + (yaw_b - yaw_a) * _smooth((u - turn_from) / max(0.01, 1.0 - turn_from))
            lead = math.sin(math.pi * min(1.0, u * 1.7))                    # leading leg lifts first ...
            trail = math.sin(math.pi * max(0.0, min(1.0, (u - 0.35) / 0.65)))  # ... the other one follows
            pose(fs + k, pos, yaw, lift_l=lead, lift_r=trail * 0.8, lean=0.12 * math.sin(math.pi * u), wing=math.sin(math.pi * u))

    f = f0
    # 1. turn to the door
    for k in range(0, t_turn + 1, 2):
        pose(f + k, a, yaw0 + (yd - yaw0) * _smooth(k / float(t_turn)))
    f += t_turn
    # 2. step up on to the floor
    step_up_phase(f, t_up, a, entry, yd, yd, 0.0)
    f += t_up
    # 3. walk across the floor (alternating legs)
    if t_walk:
        for k in range(0, t_walk + 1, 2):
            u = k / float(t_walk)
            ph = u * math.pi * 2.0 * max(1.0, t_walk / 12.0)
            pos = lerp3(entry, pre_seat, u)
            pose(f + k, (pos[0], pos[1], pos[2] + _hop(ph) * 0.0025), yd,
                 lift_l=max(0.0, math.sin(ph)) * 0.45, lift_r=max(0.0, -math.sin(ph)) * 0.45, lean=0.05)
        f += t_walk
    # 4. step up on to the seat, turning to face forward on the way
    step_up_phase(f, t_seat, pre_seat, seat, yd, ys, 0.3)
    f += t_seat
    # 5. sit down
    for k in range(0, t_sit + 1, 2):
        u = _smooth(k / float(t_sit))
        pose(f + k, (seat[0], seat[1], seat[2] - 0.003 * math.sin(math.pi * u)), ys, sit=u, lean=0.04 * math.sin(math.pi * u))
    f += t_sit
    if pig:
        pose_pigeon_seated(rig, f, lean=seat_lean)
    else:
        pose_capybara_seated(rig, f, lean=0.05)
    kf_obj(rig, f, loc=seat, rot=(0.0, 0.0, ys))
    return f


# camera animation now lives in core/camera.py (spline path + shake); keep old import path working
from .camera import animate_camera_sequence as _animate_camera_sequence  # noqa: E402


def animate_camera_sequence(cam, target_empty, cam_keys, target_keys, lens_keys=None, **kw):
    return _animate_camera_sequence(cam, target_empty, cam_keys, target_keys, lens_keys, **kw)
