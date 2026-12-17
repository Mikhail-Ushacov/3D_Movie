import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector
from .compat import finalize_mesh, kf_obj, set_key_interp, rec_interp_path
from .materials import get_snow_material, get_snowflake_material, create_animated_steam_material
from . import timing


# ------------------------------------------------------------------------------
# Falling snow: Geometry-Nodes point cloud.  Flake position is a *pure function of
# scene time* (no keyframes, no cache), so it never jumps, loops invisibly and
# renders identically from any frame.  The flake volume is wrapped around the
# ACTIVE CAMERA, so every shot is always full of snow, with real parallax.
# ------------------------------------------------------------------------------

def _gn_node(nodes, idname, **props):
    n = nodes.new(idname)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def _build_snow_group(name, box, wind, ahead, material, flake_radius_default=0.0025):
    tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    tree.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    tree.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nd, ln = tree.nodes, tree.links

    def math_(op, a=None, b=None, c=None, clamp=False):
        m = nd.new('ShaderNodeMath')
        m.operation = op
        m.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = float(v)
            else:
                ln.new(v, m.inputs[i])
        return m.outputs[0]

    def vec_(op, a=None, b=None, c=None, scale=None):
        m = nd.new('ShaderNodeVectorMath')
        m.operation = op
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                m.inputs[i].default_value = tuple(v)
            else:
                ln.new(v, m.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)):
                m.inputs['Scale'].default_value = float(scale)
            else:
                ln.new(scale, m.inputs['Scale'])
        return m.outputs['Vector'] if op not in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else m.outputs['Value']

    gin = nd.new('NodeGroupInput')
    gout = nd.new('NodeGroupOutput')
    pos = nd.new('GeometryNodeInputPosition').outputs['Position']
    tsec = nd.new('GeometryNodeInputSceneTime').outputs['Seconds']

    def attr(nm):
        a = nd.new('GeometryNodeInputNamedAttribute')
        a.data_type = 'FLOAT'
        a.inputs['Name'].default_value = nm
        return a.outputs['Attribute']

    spd, ph, sz = attr('spd'), attr('ph'), attr('sz')

    # --- horizontal sway + wind + fall ---
    freq_x = math_('ADD', math_('MULTIPLY', ph, 1.3), 0.7)
    arg_x = math_('ADD', math_('MULTIPLY', tsec, freq_x), math_('MULTIPLY', ph, 6.283))
    sway_x = math_('MULTIPLY', math_('SINE', arg_x), 0.030)
    freq_y = math_('ADD', math_('MULTIPLY', ph, 0.9), 0.5)
    arg_y = math_('ADD', math_('MULTIPLY', tsec, freq_y), math_('MULTIPLY', ph, 9.1))
    sway_y = math_('MULTIPLY', math_('SINE', arg_y), 0.026)
    gust = math_('ADD', 1.0, math_('MULTIPLY', math_('SINE', math_('MULTIPLY', tsec, 0.35)), 0.35))
    dx = math_('ADD', sway_x, math_('MULTIPLY', math_('MULTIPLY', tsec, wind[0]), gust))
    dy = math_('ADD', sway_y, math_('MULTIPLY', tsec, wind[1]))
    dz = math_('ADD', math_('MULTIPLY', math_('MULTIPLY', spd, tsec), -1.0), math_('MULTIPLY', tsec, wind[2]))
    drift = nd.new('ShaderNodeCombineXYZ')
    ln.new(dx, drift.inputs['X']); ln.new(dy, drift.inputs['Y']); ln.new(dz, drift.inputs['Z'])

    # --- anchor = point ahead of the active camera ---
    cam = nd.new('GeometryNodeInputActiveCamera')
    info = nd.new('GeometryNodeObjectInfo')
    info.transform_space = 'ORIGINAL'
    ln.new(cam.outputs['Active Camera'], info.inputs['Object'])
    rot = nd.new('ShaderNodeVectorRotate')
    rot.rotation_type = 'EULER_XYZ'
    rot.inputs['Vector'].default_value = (0.0, 0.0, -1.0)
    ln.new(info.outputs['Rotation'], rot.inputs['Rotation'])
    ahead_v = vec_('SCALE', rot.outputs['Vector'], scale=ahead)
    anchor = vec_('ADD', info.outputs['Location'], ahead_v)

    half = (box[0] * 0.5, box[1] * 0.5, box[2] * 0.5)
    nhalf = (-half[0], -half[1], -half[2])
    rel = vec_('SUBTRACT', vec_('ADD', pos, drift.outputs['Vector']), anchor)
    wrapped = vec_('WRAP', rel, half, nhalf)
    newpos = vec_('ADD', anchor, wrapped)

    setpos = nd.new('GeometryNodeSetPosition')
    ln.new(gin.outputs[0], setpos.inputs['Geometry'])
    ln.new(newpos, setpos.inputs['Position'])
    m2p = nd.new('GeometryNodeMeshToPoints')
    ln.new(setpos.outputs['Geometry'], m2p.inputs['Mesh'])
    m2p.inputs['Radius'].default_value = 0.0005

    # --- fade flakes near the box walls (no pop-in) ---
    rel2 = vec_('SUBTRACT', pos, anchor)
    a_abs = vec_('ABSOLUTE', rel2)
    edge = vec_('SUBTRACT', half, a_abs)
    inv = (1.0 / (0.28 * half[0]), 1.0 / (0.28 * half[1]), 1.0 / (0.28 * half[2]))
    scaled = vec_('MULTIPLY', edge, inv)
    sep = nd.new('ShaderNodeSeparateXYZ')
    ln.new(scaled, sep.inputs['Vector'])
    fx_ = math_('ADD', sep.outputs['X'], 0.0, clamp=True)
    fy_ = math_('ADD', sep.outputs['Y'], 0.0, clamp=True)
    fz_ = math_('ADD', sep.outputs['Z'], 0.0, clamp=True)
    fade = math_('MULTIPLY', math_('MULTIPLY', fx_, fy_), fz_)
    s = math_('MULTIPLY', sz, fade)
    sv = nd.new('ShaderNodeCombineXYZ')
    ln.new(s, sv.inputs['X']); ln.new(s, sv.inputs['Y'])
    ln.new(math_('MULTIPLY', s, 0.8), sv.inputs['Z'])

    ico = nd.new('GeometryNodeMeshIcoSphere')
    ico.inputs['Radius'].default_value = 1.0
    ico.inputs['Subdivisions'].default_value = 1
    setmat = nd.new('GeometryNodeSetMaterial')
    ln.new(ico.outputs['Mesh'], setmat.inputs['Geometry'])
    setmat.inputs['Material'].default_value = material
    iop = nd.new('GeometryNodeInstanceOnPoints')
    ln.new(m2p.outputs['Points'], iop.inputs['Points'])
    ln.new(setmat.outputs['Geometry'], iop.inputs['Instance'])
    ln.new(sv.outputs['Vector'], iop.inputs['Scale'])
    ln.new(iop.outputs['Instances'], gout.inputs[0])
    return tree


def create_falling_snow_system(
    collection,
    name_prefix,
    bounds_min=None,        # kept for API compatibility (volume now follows the camera)
    bounds_max=None,
    frame_start=1,
    frame_end=960,
    num_layers=3,
    flakes_per_layer=650,
    flake_radius=0.0025,
    fall_speed=0.22,
    seed=42,
    wind=(0.02, 0.0, 0.0),
    density=1.0,
):
    """Three depth layers (near big soft flakes / mid / far dust) of camera-following snow."""
    rng = np.random.default_rng(seed)
    mat = get_snowflake_material()
    # (box, count, radius mult, speed mult, ahead)
    layers = [
        ((0.7, 0.7, 0.55), 420, 1.05, 1.15, 0.30),
        ((1.5, 1.5, 1.10), 4200, 1.00, 1.00, 0.70),
        ((3.2, 3.2, 2.20), 11000, 0.62, 0.85, 1.60),
    ][:max(1, num_layers)]
    created = []
    for i, (box, count, rmul, smul, ahead) in enumerate(layers):
        n = int(count * density)
        co = np.empty((n, 3), dtype=np.float32)
        co[:, 0] = rng.uniform(-box[0] / 2, box[0] / 2, n)
        co[:, 1] = rng.uniform(-box[1] / 2, box[1] / 2, n)
        co[:, 2] = rng.uniform(-box[2] / 2, box[2] / 2, n)
        mesh = bpy.data.meshes.new(f"{name_prefix}_Snow{i}_Mesh")
        mesh.vertices.add(n)
        mesh.vertices.foreach_set('co', co.ravel())
        for nm, arr in (
            ('spd', fall_speed * smul * rng.uniform(0.7, 1.3, n)),
            ('ph', rng.uniform(0.0, 1.0, n)),
            ('sz', flake_radius * rmul * rng.uniform(0.55, 1.35, n)),
        ):
            a = mesh.attributes.new(name=nm, type='FLOAT', domain='POINT')
            a.data.foreach_set('value', arr.astype(np.float32))
        mesh.update()
        obj = bpy.data.objects.new(f"{name_prefix}_Snow{i}", mesh)
        collection.objects.link(obj)
        grp = _build_snow_group(f"GN_{name_prefix}_Snow{i}", box, wind, ahead, mat)
        mod = obj.modifiers.new("SnowFall", 'NODES')
        mod.node_group = grp
        obj.visible_shadow = False
        for a in ("visible_glossy", "visible_transmission", "visible_volume_scatter"):
            if hasattr(obj, a):
                setattr(obj, a, False)
        created.append(obj)
    return created


# ------------------------------------------------------------------------------
def create_steam_volume_box(
    collection,
    name,
    location,
    size_xyz,
    frame_start=1,
    frame_end=960,
    density=2.5,
    rise_speed=0.28,
    profile='fade_down',
    smoke=False,
):
    """Volumetric rising steam box using an animated Mapping node (spans the whole scene)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size_xyz[0]
        v.co.y *= size_xyz[1]
        v.co.z *= size_xyz[2]
    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.location = location
    obj.display_type = 'WIRE'

    mat, map_node = create_animated_steam_material(name=f"Mat_{name}", density=density, profile=profile, smoke=smoke)
    obj.data.materials.append(mat)

    set_key_interp('LINEAR')
    total = timing.total()
    dur_sec = (total - 1) / 24.0
    sock = map_node.inputs['Location']
    sock.default_value = (0.0, 0.0, 0.0)
    sock.keyframe_insert(data_path="default_value", frame=1)
    rec_interp_path(map_node.id_data, sock.path_from_id('default_value'), 1)
    sock.default_value = (0.12 * dur_sec / 40.0, -0.08 * dur_sec / 40.0, -rise_speed * dur_sec)
    sock.keyframe_insert(data_path="default_value", frame=total)
    rec_interp_path(map_node.id_data, sock.path_from_id('default_value'), total)
    return obj


def create_sled_spray_plumes(collection, sled_empty, frame_start_run, frame_end_run, seed=7):
    """Animated snow-powder puff clusters kicked out behind the sled runners."""
    rng = random.Random(seed)
    snow_mat = get_snow_material()
    puffs = []
    for side in (-1.0, 1.0):
        bm = bmesh.new()
        for k in range(26):
            ang = rng.uniform(-0.5, 0.5)
            dist = 0.015 + k * 0.012
            px = side * (0.036 + dist * 0.35 + rng.uniform(-0.008, 0.010))
            py = 0.065 + dist
            pz = 0.006 + dist * 0.30 + rng.uniform(-0.003, 0.012)
            r = 0.0026 + 0.0034 * (1.0 - k / 30.0)
            ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
            for v in ret["verts"]:
                v.co += Vector((px + math.sin(ang) * 0.003, py, pz))
        tag = 'L' if side > 0 else 'R'
        obj, _ = finalize_mesh(bm, f"Sled_Spray_{tag}_Mesh", f"Sled_Spray_{tag}", collection, smooth=True)
        bm.free()
        obj.data.materials.append(snow_mat)
        obj.parent = sled_empty
        obj.visible_shadow = False

        set_key_interp('BEZIER')
        kf_obj(obj, -400, scale=(0.001, 0.001, 0.001))
        kf_obj(obj, frame_start_run - 1, scale=(0.001, 0.001, 0.001))
        for f in range(frame_start_run, frame_end_run + 1, 4):
            sec = (f - frame_start_run) / 24.0
            sx = 0.85 + 0.35 * abs(math.sin(sec * 11.0 + side))
            sy = 0.90 + 0.45 * abs(math.cos(sec * 9.0))
            sz = 0.80 + 0.45 * abs(math.sin(sec * 13.0))
            kf_obj(obj, f, loc=(0.0, 0.0, 0.0), scale=(sx, sy, sz))
        kf_obj(obj, frame_end_run + 12, scale=(0.001, 0.001, 0.001))
        puffs.append(obj)
    return puffs


# ------------------------------------------------------------------------------ fireworks
def create_firework_burst(collection, name, center, f0, color, radius=1.2, kind="sphere", n=130, seed=1, life=84, flash=True):
    """One firework: n tiny glowing sparks that fly out (shape-key 'Burst'), droop under gravity (shape-key 'Droop') and fade.
    The mesh keeps a constant spark size.  `f0` = story frame of the explosion."""
    rng = np.random.default_rng(seed)
    sp_r = 0.012 * max(0.6, radius)
    if kind == "ring":
        a = np.linspace(0, 2 * math.pi, n, endpoint=False)
        tilt = rng.uniform(0.2, 1.2)
        dirs = np.stack([np.cos(a), np.sin(a) * math.cos(tilt), np.sin(a) * math.sin(tilt)], axis=1)
    elif kind == "willow":
        v = rng.normal(size=(n, 3)); v /= np.linalg.norm(v, axis=1)[:, None]
        dirs = v * rng.uniform(0.85, 1.0, (n, 1))
    elif kind == "heart":
        t = np.linspace(0, 2 * math.pi, n, endpoint=False)
        hx = 16 * np.sin(t) ** 3
        hz = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
        dirs = np.stack([hx / 17.0, np.zeros_like(t), hz / 17.0], axis=1)
    else:
        v = rng.normal(size=(n, 3)); v /= np.linalg.norm(v, axis=1)[:, None]
        dirs = v * rng.choice([0.7, 1.0], size=(n, 1), p=[0.3, 0.7])
    base_oct = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    faces_oct = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    verts, faces = [], []
    for i in range(n):
        o = len(verts)
        verts.extend([tuple(np.array(b) * sp_r) for b in base_oct])
        faces.extend([tuple(o + k for k in f) for f in faces_oct])
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    obj.location = center
    collection.objects.link(obj)
    obj.visible_shadow = False
    sk0 = obj.shape_key_add(name="Basis")
    burst = obj.shape_key_add(name="Burst")
    droop = obj.shape_key_add(name="Droop")
    for i in range(n):
        d = dirs[i] * radius
        for j in range(6):
            idx = i * 6 + j
            burst.data[idx].co = Vector(verts[idx]) + Vector(d)
            droop.data[idx].co = Vector(verts[idx]) + Vector(d) + Vector((0, 0, -0.35 * radius - 0.25 * radius * float(dirs[i][2] < 0)))
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (color[0], color[1], color[2], 1.0)
    em.inputs['Strength'].default_value = 0.0
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    obj.data.materials.append(mat)
    set_key_interp('BEZIER')
    T = timing.T
    kb = obj.data.shape_keys.key_blocks
    kb["Burst"].value = 0.0
    kb["Burst"].keyframe_insert("value", frame=T(f0 - 2))
    kb["Burst"].value = 1.0
    kb["Burst"].keyframe_insert("value", frame=T(f0 + 26))
    kb["Droop"].value = 0.0
    kb["Droop"].keyframe_insert("value", frame=T(f0 + 8))
    kb["Droop"].value = 1.0
    kb["Droop"].keyframe_insert("value", frame=T(f0 + life))
    sock = em.inputs['Strength']
    for fr, val in ((f0 - 3, 0.0), (f0 - 1, 0.0), (f0 + 2, 14.0), (f0 + life * 0.45, 7.0), (f0 + life, 0.0)):
        sock.default_value = val
        sock.keyframe_insert("default_value", frame=T(fr))
    # hide before / after (scale 0) so a spark never lingers at the centre
    for fr, sc in ((f0 - 4, 0.0001), (f0 - 2, 1.0), (f0 + life + 1, 1.0), (f0 + life + 2, 0.0001)):
        obj.scale = (sc, sc, sc)
        obj.keyframe_insert("scale", frame=T(fr))
    if flash:
        ld = bpy.data.lights.new(name + "_Light", 'POINT')
        ld.color = color
        ld.shadow_soft_size = 0.2
        lo = bpy.data.objects.new(name + "_Light", ld)
        lo.location = center
        collection.objects.link(lo)
        for fr, e in ((f0 - 2, 0.0), (f0 + 1, 2200.0 * radius), (f0 + 24, 500.0 * radius), (f0 + life * 0.8, 0.0)):
            ld.energy = e
            ld.keyframe_insert("energy", frame=T(fr))
    return obj
