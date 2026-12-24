"""Last polish of a hero's body language: every bone rotation curve is resampled and low-pass filtered, so a pose that is
keyed abruptly (an air trick, a glance, the seam between two animation helpers) flows into the next one.

The object curves (position / heading of the body) are only touched in the windows given by the scene: the rest of
them carries contacts (skis on the snow, seats, steps) that must stay exact."""
import numpy as np
from .compat import _fcurves_of

# strength in frames; anything not listed: DEFAULT
SIGMA = {"leg": 1.1, "foot": 1.1, "root": 0.0, "head": 2.6, "neck": 2.6, "ear": 2.6}
DEFAULT = 2.0


def _kernel(sigma):
    r = max(1, int(3 * sigma + 0.5))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    return k / k.sum(), r


def _filtered(v, sigma):
    k, r = _kernel(sigma)
    return np.convolve(np.pad(v, r, mode='edge'), k, mode='valid')


def _write(fc, frames, vals, step):
    """replace the keys of fc by one key every `step` frames"""
    idx = np.arange(0, len(frames), step)
    if idx[-1] != len(frames) - 1:
        idx = np.append(idx, len(frames) - 1)
    pts = fc.keyframe_points
    n0, n1 = len(pts), len(idx)
    if n1 > n0:
        pts.add(n1 - n0)
    else:
        for _ in range(n0 - n1):
            pts.remove(pts[len(pts) - 1], fast=True)
    co = np.empty(n1 * 2, dtype=np.float32)
    co[0::2], co[1::2] = frames[idx], vals[idx]
    pts.foreach_set("co", co)
    for kp in pts:
        kp.interpolation = 'BEZIER'
        kp.handle_left_type = kp.handle_right_type = 'AUTO_CLAMPED'
    fc.update()


def soften_rig(rig, f_end, f_start=1, yaw_windows=(), step=2):
    """Call after flush_interp().  yaw_windows: [(f0, f1, sigma)] where the heading of the rig object is smoothed too."""
    frames = np.arange(int(f_start), int(f_end) + 1)
    n = 0
    for fc in _fcurves_of(rig):
        path = fc.data_path
        if path.startswith('pose.bones["') and path.endswith("rotation_euler"):
            bone = path.split('"')[1]
            sigma = next((s for k, s in SIGMA.items() if bone.startswith(k)), DEFAULT)
            v = np.array([fc.evaluate(f) for f in frames], dtype=np.float64)
            if sigma <= 0.0 or np.ptp(v) < 1e-5:
                continue
            _write(fc, frames, _filtered(v, sigma), step)
            n += 1
        elif path == "rotation_euler" and yaw_windows:
            for f0, f1, sigma in yaw_windows:
                w = np.arange(int(f0), int(f1) + 1)
                v = np.array([fc.evaluate(f) for f in w], dtype=np.float64)
                s = _filtered(v, sigma)
                ramp = np.clip(np.minimum(w - f0, f1 - w) / max(1.0, 2.0 * sigma), 0.0, 1.0)
                out = v + (s - v) * ramp
                for f, val in zip(w, out):
                    fc.keyframe_points.insert(float(f), float(val), options={'FAST'}).interpolation = 'BEZIER'
                fc.update()
    return n


def clear_bone_keys(rig, bones, f0, f1):
    """Remove the rotation keys of `bones` in [f0, f1] before another pose is keyed there: two helpers keying the same bone on
    different frames make it jump back and forth."""
    want = {f'pose.bones["{b}"].rotation_euler' for b in bones}
    for fc in _fcurves_of(rig):
        if fc.data_path in want:
            pts = fc.keyframe_points
            for i in reversed(range(len(pts))):
                if f0 <= pts[i].co.x <= f1:
                    pts.remove(pts[i], fast=True)
            fc.update()
