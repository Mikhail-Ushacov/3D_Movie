"""Per-camera near-clip tuning, run at build time (after a scene and its camera animation exist).

Why: the depth buffer separates two surfaces only if they are further apart than about  d^2 / (near * 2^24)  (d = distance to the
camera).  With near = 0.004 that is ~1.5 mm at 10 units and ~5 mm at 18 units, so facade windows, snow-bank rims, poster quads
and other thin layers flicker or vanish in wide shots.  Raising near fixes all of them at once, but near must stay below the
closest surface the lens can see or that surface is cut away (close-ups).

So per shot: cast 9 rays through the frustum (centre, corners, edge middles) on every 2nd frame against the static geometry,
take the smallest hit distance `fwd_min`, and set  near = clamp(SAFETY * fwd_min, NEAR_MIN, NEAR_MAX)  on that shot's camera.

Disable with env WF_NO_CLIPTUNE=1.  Also provides Rig / shots / is_animated, shared with tools/qa_scan.py.
"""
import os

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NEAR_MIN = 0.004
NEAR_MAX = 0.06
SAFETY = 0.4


def scene_depsgraph(sc):
    try:
        for w in bpy.context.window_manager.windows:
            if w.scene != sc:
                w.scene = sc
    except Exception:
        pass
    dg = sc.view_layers[0].depsgraph
    dg.update()
    return dg


def is_animated(o):
    p = o
    while p is not None:
        ad = p.animation_data
        if ad and (ad.action or len(ad.drivers)):
            return True
        if any(c.type in ('CHILD_OF', 'FOLLOW_PATH', 'COPY_LOCATION', 'ARMATURE') for c in p.constraints):
            return True
        if any(m.type == 'ARMATURE' for m in getattr(p, "modifiers", [])):
            return True
        p = p.parent
    return False


def fcurve_map(idb):
    out = {}
    ad = getattr(idb, "animation_data", None)
    if ad is None or ad.action is None:
        return out
    act = ad.action
    fcs = list(act.fcurves) if hasattr(act, "fcurves") else []
    if not fcs:
        from .compat import _fcurves_of
        fcs = _fcurves_of(idb)
    for fc in fcs:
        out[(fc.data_path, fc.array_index)] = fc
    return out


class Rig:

    def __init__(self, cam):
        self.cam = cam
        tgt = None
        for c in cam.constraints:
            if c.type == 'TRACK_TO' and c.target:
                tgt = c.target
        self.tgt = tgt
        self.cm = fcurve_map(cam)
        self.tm = fcurve_map(tgt) if tgt else {}
        self.lm = fcurve_map(cam.data)
        self.near = cam.data.clip_start

    def loc(self, f, which="cam"):
        o, m = (self.cam, self.cm) if which == "cam" else (self.tgt, self.tm)
        return Vector([m[("location", i)].evaluate(f) if ("location", i) in m else o.location[i] for i in range(3)])

    def lens(self, f):
        fc = self.lm.get(("lens", 0))
        return fc.evaluate(f) if fc else self.cam.data.lens

    def basis(self, f):
        p = self.loc(f)
        t = self.loc(f, "tgt") if self.tgt else p + Vector((0, 1, 0))
        fw = t - p
        fw = fw.normalized() if fw.length > 1e-9 else Vector((0, 1, 0))
        up = Vector((0, 0, 1))
        rt = fw.cross(up)
        rt = rt.normalized() if rt.length > 1e-6 else Vector((1, 0, 0))
        u2 = rt.cross(fw)
        th = (self.cam.data.sensor_width * 0.5) / max(1e-3, self.lens(f))
        return p, fw, rt, u2, th, th * 9 / 16


def shots(sc):
    marks = sorted(sc.timeline_markers, key=lambda m: m.frame)
    out = []
    for i, m in enumerate(marks):
        if m.camera is None:
            continue
        f1 = (marks[i + 1].frame - 1) if i + 1 < len(marks) else sc.frame_end
        out.append((m.camera, m.frame, f1))
    return out


def static_tree(sc):
    verts, polys, owner, base = [], [], [], 0
    dg = scene_depsgraph(sc)
    for o in sc.objects:
        if o.type != 'MESH' or o.hide_render or not o.data or not len(o.data.polygons) or is_animated(o):
            continue
        if o.display_type in ('BOUNDS', 'WIRE'):
            continue
        me = o.data
        nv, npoly = len(me.vertices), len(me.polygons)
        co = np.empty(nv * 3, np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(o.evaluated_get(dg).matrix_world, dtype=np.float64)
        verts.append(co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])
        ls = np.empty(npoly, np.int32)
        lt = np.empty(npoly, np.int32)
        me.polygons.foreach_get("loop_start", ls)
        me.polygons.foreach_get("loop_total", lt)
        vi = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", vi)
        for s, t in zip(ls.tolist(), lt.tolist()):
            polys.append(tuple((vi[s:s + t] + base).tolist()))
        owner.extend([o.name] * npoly)
        base += nv
    if not polys:
        return None, []
    return BVHTree.FromPolygons(np.concatenate(verts).tolist(), polys), owner


def forward_min(tree, rig, f0, f1, step=2):
    best = 1e9
    for f in range(f0, f1 + 1, step):
        p, fw, rt, u2, th, tv = rig.basis(f)
        for sx, sy in ((0, 0), (-.9, -.9), (.9, -.9), (-.9, .9), (.9, .9), (0, -.9), (0, .9), (-.9, 0), (.9, 0)):
            d = (fw + rt * th * sx + u2 * tv * sy).normalized()
            h = tree.ray_cast(p, d, 200.0)
            if h[0] is not None and h[3] < best:
                best = h[3]
    return best


def tune_scene(sc, verbose=True):
    if os.environ.get("WF_NO_CLIPTUNE"):
        return {}
    tree, _ = static_tree(sc)
    if tree is None:
        return {}
    out = {}
    for cam, f0, f1 in shots(sc):
        fm = forward_min(tree, Rig(cam), f0, f1)
        near = min(NEAR_MAX, max(NEAR_MIN, SAFETY * fm))
        if "wf_near" in cam.data:                      # shots that go right up to an ANIMATED surface (the tree only holds static meshes)
            near = float(cam.data["wf_near"])
        cam.data.clip_start = near
        out[cam.name] = (round(fm, 4), round(near, 4))
    if verbose:
        vals = sorted(v[1] for v in out.values())
        print(f"[clip_tune] {sc.name}: {len(out)} cameras, near clip min/median/max = "
              f"{vals[0]:.4f}/{vals[len(vals) // 2]:.4f}/{vals[-1]:.4f}")
    return out
