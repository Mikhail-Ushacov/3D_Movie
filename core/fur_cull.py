"""Switches fur shells off (keyframed show_render) on the frames where they cannot be seen.

A body keeps its shells on a frame when a ray from the camera reaches one of its vertices inside the picture.
Only fully opaque, non-deforming geometry blocks a ray, so anything doubtful leaves the shells on.  The body mesh
is never hidden: its shadows and reflections stay.

Run after the cameras are final (near clip included).  Disable with env WF_NO_FURCULL=1.
"""
import os

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .clip_tune import is_animated, scene_depsgraph, shots
from .compat import _fcurves_of

SAMPLES = 400       # points tried on each body; fewer can miss a small visible part
STEP = 2            # visibility is checked on every STEP-th frame
PAD = 2             # each result also covers PAD frames either side; below STEP // 2 leaves frames uncovered
MARGIN = 0.03       # beyond the picture edge, in half-pictures (about 29 px sideways at 1920x1080)
CLEAR_NODES = {'ShaderNodeBsdfTransparent', 'ShaderNodeBsdfGlass', 'ShaderNodeBsdfRefraction', 'ShaderNodeHoldout',
               'ShaderNodeGroup'}


def _shell_mods(obj):
    return [m for m in obj.modifiers if m.type == 'NODES' and m.name.startswith("FurShells")]


def _opaque(mat):
    if mat is None:
        return True
    if getattr(mat, "surface_render_method", 'DITHERED') == 'BLENDED':
        return False
    if not mat.use_nodes:
        return mat.diffuse_color[3] >= 1.0
    for n in mat.node_tree.nodes:
        if n.bl_idname in CLEAR_NODES:
            return False
        if n.bl_idname == 'ShaderNodeOutputMaterial' and n.inputs['Volume'].is_linked:
            return False
        if n.bl_idname == 'ShaderNodeBsdfPrincipled':
            a, t = n.inputs['Alpha'], n.inputs['Transmission Weight']
            if a.is_linked or a.default_value < 1.0 or t.is_linked or t.default_value > 0.0:
                return False
    return True


def _rendered(scene):
    out = {}

    def walk(col):
        if col.hide_render:
            return
        for o in col.objects:
            out[o.name] = o
        for c in col.children:
            walk(c)

    walk(scene.collection)
    return list(out.values())


def _mesh_arrays(obj, dg):
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    verts = [v.co.copy() for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return verts, polys, ev.matrix_world.copy()


def _occluders(scene, dg):
    verts, polys, moving = [], [], []
    for o in _rendered(scene):
        if o.type != 'MESH' or not o.visible_camera or _shell_mods(o):
            continue
        if not all(_opaque(s.material) for s in o.material_slots):
            continue
        if o.data.shape_keys or any(m.type in ('ARMATURE', 'NODES', 'PARTICLE_SYSTEM') for m in o.modifiers):
            continue
        animated = is_animated(o)
        if not animated and o.hide_render:
            continue
        v, p, mw = _mesh_arrays(o, dg)
        if not p:
            continue
        if animated:
            moving.append((o, BVHTree.FromPolygons(v, p)))
        else:
            base = len(verts)
            verts.extend(mw @ co for co in v)
            polys.extend(tuple(i + base for i in poly) for poly in p)
    static = BVHTree.FromPolygons(verts, polys) if polys else None
    return static, moving


class _View:
    def __init__(self, scene, cam, dg, static, moving):
        r = scene.render
        mw = cam.evaluated_get(dg).matrix_world
        proj = cam.calc_matrix_camera(dg, x=r.resolution_x, y=r.resolution_y)
        self.matrix = np.array(proj @ mw.normalized().inverted(), dtype=np.float64)
        self.forward = -(mw.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        self.near = cam.data.clip_start
        eye = mw.translation.copy()
        self.eyes = [eye]
        dof = cam.data.dof
        if dof.use_dof:
            rad = cam.data.lens * 0.001 / (2.0 * max(dof.aperture_fstop, 0.1))
            right = (mw.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized() * rad
            up = (mw.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized() * rad
            self.eyes += [eye + right, eye - right, eye + up, eye - up]
        self.static = static
        self.moving = []
        for o, tree in moving:
            ev = o.evaluated_get(dg)
            m = ev.matrix_world
            if ev.hide_render or abs(m.determinant()) < 1e-12:
                continue
            self.moving.append((tree, m.inverted()))

    def inside(self, pts):
        h = np.c_[pts, np.ones(len(pts))] @ self.matrix.T
        w = h[:, 3]
        lim = (1.0 + MARGIN) * w
        return (w > 0) & (np.abs(h[:, 0]) <= lim) & (np.abs(h[:, 1]) <= lim)

    def reaches(self, point):
        for eye in self.eyes:
            d = point - eye
            dist = d.length
            d /= dist
            start = self.near / max(d.dot(self.forward), 0.05)
            length = dist - start - 0.002
            if length <= 0:
                return True
            origin = eye + d * start
            if self.static and self.static.ray_cast(origin, d, length)[0] is not None:
                continue
            for tree, inv in self.moving:
                o_l = inv @ origin
                v_l = inv @ (origin + d * length) - o_l
                if tree.ray_cast(o_l, v_l.normalized(), v_l.length)[0] is not None:
                    break
            else:
                return True
        return False


def _samples(obj, dg, pick):
    ev = obj.evaluated_get(dg)
    co = np.empty(len(ev.data.vertices) * 3, np.float32)
    ev.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)[pick[obj.name]]
    mw = np.array(ev.matrix_world, dtype=np.float64)
    return co @ mw[:3, :3].T + mw[:3, 3]


def visibility(scene, verbose=True):
    """-> {body name: bool array over scene.frame_start..frame_end}"""
    bodies = [o for o in scene.objects if o.type == 'MESH' and _shell_mods(o)]
    if not bodies:
        return {}
    particles = [m for o in scene.objects for m in o.modifiers if m.type == 'PARTICLE_SYSTEM' and m.show_viewport]
    for m in particles:
        m.show_viewport = False
    keep = scene.frame_current
    f0, f1 = scene.frame_start, scene.frame_end
    spans = [(max(a, f0), min(b, f1)) for _c, a, b in shots(scene)] or [(f0, f1)]
    if spans[0][0] > f0:
        spans.insert(0, (f0, spans[0][0] - 1))

    scene.frame_set(f0)
    dg = scene_depsgraph(scene)
    static, moving = _occluders(scene, dg)
    rng = np.random.default_rng(1)
    pick = {o.name: rng.permutation(len(o.evaluated_get(dg).data.vertices))[:SAMPLES] for o in bodies}
    last_hit = {}
    vis = {o.name: np.zeros(f1 - f0 + 1, bool) for o in bodies}

    for a, b in spans:
        for f in sorted(set(range(a, b + 1, STEP)) | {b}):
            scene.frame_set(f)
            dg = scene_depsgraph(scene)
            view = _View(scene, scene.camera, dg, static, moving)
            lo, hi = max(a, f - PAD) - f0, min(b, f + PAD) - f0 + 1
            for o in bodies:
                pts = _samples(o, dg, pick)
                idx = np.nonzero(view.inside(pts))[0]
                if not len(idx):
                    continue
                first = last_hit.get(o.name)
                if first is not None:
                    idx = np.r_[idx[idx == first], idx[idx != first]]
                for i in idx:
                    if view.reaches(Vector(pts[i])):
                        last_hit[o.name] = i
                        vis[o.name][lo:hi] = True
                        break
    scene.frame_set(keep)
    for m in particles:
        m.show_viewport = True
    if verbose:
        total = sum(v.sum() for v in vis.values())
        print(f"[fur_cull] {scene.name}: shells on for {100.0 * total / (len(vis) * (f1 - f0 + 1)):.1f}% of body-frames "
              f"({len(vis)} bodies, {len(moving)} moving occluders)")
    return vis


def cull_scene(scene):
    """Keys show_render of the FurShells modifiers, only where the visibility changes."""
    if os.environ.get("WF_NO_FURCULL"):
        return 0
    vis = visibility(scene)
    keys = 0
    f0 = scene.frame_start
    for name, states in vis.items():
        o = scene.objects[name]
        changes = [0] + [i for i in range(1, len(states)) if states[i] != states[i - 1]]
        for m in _shell_mods(o):
            for i in changes:
                m.show_render = bool(states[i])
                m.keyframe_insert("show_render", frame=f0 + i)
                keys += 1
        for fc in _fcurves_of(o):
            if fc.data_path.endswith("show_render"):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'CONSTANT'
    if vis:
        scene.frame_set(scene.frame_current)
    return keys
