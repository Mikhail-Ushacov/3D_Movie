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


def retime_snow(snow_objs, keys):
    """Let the falling snow follow its own clock: keys = [(frame, seconds)], linear in between (slow motion: a flatter stretch)."""
    from .compat import _fcurves_of
    for o in snow_objs:
        for m in o.modifiers:
            ng = getattr(m, "node_group", None)
            if ng is None:
                continue
            clocks = [n for n in ng.nodes if n.bl_idname == 'GeometryNodeInputSceneTime']
            if not clocks:
                continue
            val = ng.nodes.new('ShaderNodeValue')
            val.name = val.label = "Snow_Clock"
            for n in clocks:
                for l in [l for l in ng.links if l.from_node == n and l.from_socket.name == 'Seconds']:
                    ng.links.new(val.outputs[0], l.to_socket)
            for f, sec in keys:
                val.outputs[0].default_value = float(sec)
                val.outputs[0].keyframe_insert("default_value", frame=int(f))
            for fc in _fcurves_of(ng):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'


def add_camera_veil(collection, cam, name, rgb_lin, alpha_keys, dist=0.04, size=0.3):
    """A flat emissive sheet parented to a camera, `dist` in front of the lens (nearer than any surface the shot goes up to).  alpha_keys =
    [(frame, 0..1)] (linear).  It lets two shots that end / start on the same solid colour (a close-up of a wall lit differently in two
    scenes) meet on EXACTLY the same colour, so the cross-dissolve between them has no seam."""
    bm = bmesh.new()
    h = size / 2.0
    vs = [bm.verts.new(p) for p in ((-h, -h, 0.0), (h, -h, 0.0), (h, h, 0.0), (-h, h, 0.0))]
    bm.faces.new(vs)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (rgb_lin[0], rgb_lin[1], rgb_lin[2], 1.0)
    em.inputs['Strength'].default_value = 1.0
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mix = nt.nodes.new('ShaderNodeMixShader')
    info = nt.nodes.new('ShaderNodeObjectInfo')
    nt.links.new(info.outputs['Alpha'], mix.inputs['Fac'])
    nt.links.new(tr.outputs['BSDF'], mix.inputs[1])
    nt.links.new(em.outputs['Emission'], mix.inputs[2])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    for attr, val in (("surface_render_method", 'BLENDED'), ("blend_method", 'BLEND'), ("use_backface_culling", False)):
        try:
            setattr(mat, attr, val)
        except Exception:
            pass
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    obj.parent = cam
    obj.location = (0.0, 0.0, -dist)
    obj.visible_shadow = False
    for a in ("visible_glossy", "visible_transmission", "visible_volume_scatter"):
        if hasattr(obj, a):
            setattr(obj, a, False)
    for f, a in alpha_keys:
        obj.color = (1.0, 1.0, 1.0, float(a))
        obj.keyframe_insert("color", index=3, frame=timing.T(f))
    from .compat import _fcurves_of
    for fc in _fcurves_of(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    return obj


def hide_snow_in_boxes(snow_objs, box_objs, half_xy=(0.19, 0.15), z_range=(-0.02, 0.26)):
    """A closed gondola cabin keeps the snow out: every flake whose centre is inside the cabin's box (walls, glass and roof included;
    the box follows the animated cabin object, its origin = floor centre, the cabin faces +Y and never turns noticeably) is scaled to
    zero.  snow_objs: the objects returned by create_falling_snow_system.  box_objs: the cabin root objects."""
    for so in snow_objs:
        mod = next((m for m in so.modifiers if m.type == 'NODES' and m.node_group), None)
        if mod is None:
            continue
        tree = mod.node_group
        nd, ln = tree.nodes, tree.links
        iop = next(n for n in nd if n.bl_idname == 'GeometryNodeInstanceOnPoints')
        src = iop.inputs['Scale'].links[0].from_socket
        pos = nd.new('GeometryNodeInputPosition').outputs['Position']

        def math_(op, a, b=None):
            m = nd.new('ShaderNodeMath')
            m.operation = op
            for i, v in enumerate((a, b)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    m.inputs[i].default_value = float(v)
                else:
                    ln.new(v, m.inputs[i])
            return m.outputs[0]
        keep = None
        for bo in box_objs:
            info = nd.new('GeometryNodeObjectInfo')
            info.transform_space = 'ORIGINAL'
            info.inputs['Object'].default_value = bo
            d = nd.new('ShaderNodeVectorMath')
            d.operation = 'SUBTRACT'
            ln.new(pos, d.inputs[0])
            ln.new(info.outputs['Location'], d.inputs[1])
            sep = nd.new('ShaderNodeSeparateXYZ')
            ln.new(d.outputs['Vector'], sep.inputs['Vector'])
            ins = math_('LESS_THAN', math_('ABSOLUTE', sep.outputs['X']), half_xy[0])
            ins = math_('MULTIPLY', ins, math_('LESS_THAN', math_('ABSOLUTE', sep.outputs['Y']), half_xy[1]))
            ins = math_('MULTIPLY', ins, math_('GREATER_THAN', sep.outputs['Z'], z_range[0]))
            ins = math_('MULTIPLY', ins, math_('LESS_THAN', sep.outputs['Z'], z_range[1]))
            out = math_('SUBTRACT', 1.0, ins)
            keep = out if keep is None else math_('MULTIPLY', keep, out)
        if keep is None:
            continue
        sc = nd.new('ShaderNodeVectorMath')
        sc.operation = 'SCALE'
        ln.new(src, sc.inputs[0])
        ln.new(keep, sc.inputs['Scale'])
        ln.new(sc.outputs['Vector'], iop.inputs['Scale'])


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


def create_snow_spray(collection, name, poses, ground, f_from, f_to, runner_pts, last_frame, seed=11, gravity=0.9, persist=False, crawl=0.0):
    rng = random.Random(seed)
    frames = sorted(f for f in poses if f_from <= f <= f_to)
    bm = bmesh.new()
    born = bm.verts.layers.float.new("born")
    vel = bm.verts.layers.float_vector.new("vel")
    size = bm.verts.layers.float.new("size")
    life = bm.verts.layers.float.new("life")
    grow = bm.verts.layers.float.new("grow")
    tland = bm.verts.layers.float.new("tland")

    def land_time(p0, w, rest):
        tt = 0.0
        while tt < 2.5:
            tt += 0.01
            x, y = p0.x + w.x * tt, p0.y + w.y * tt
            zc = p0.z + w.z * tt - 0.5 * gravity * tt * tt
            g_ = ground.z(x, y, default=None)
            if g_ is not None and tt > 0.03 and zc <= g_ + rest:
                return tt
        return tt
    prev_h = None
    spds = []
    n_spray = n_clump = 0
    for (fa, fb) in zip(frames[:-1], frames[1:]):
        if fb - fa > 6:
            prev_h = None
            continue
        pa, pb = Vector(poses[fa][0]), Vector(poses[fb][0])
        d = pb - pa
        dt = (fb - fa) / 24.0
        v = Vector((d.x, d.y, 0.0)) / dt
        spd = v.length
        gz = ground.z(pa.x, pa.y, default=None)
        if spd < 0.03 or gz is None or pa.z - gz > 0.02:
            prev_h = None
            continue
        spds.append(spd)
        h = v.normalized()
        side = Vector((h.y, -h.x, 0.0))
        turn = 0.0
        if prev_h is not None:
            turn = min(1.0, abs(h.x * prev_h.y - h.y * prev_h.x) / max(dt, 1e-3) * 1.2)
        prev_h = h
        fast = max(0.0, min(1.0, (spd - 0.20) / 0.90))
        ang = poses[fa][1][2]
        c, sn = math.cos(ang), math.sin(ang)
        for (lx, ly, lz) in runner_pts:
            wx = pa.x + lx * c - ly * sn
            wy = pa.y + lx * sn + ly * c
            outward = 1.0 if lx > 0 else -1.0
            exp_n = 6.0 * fast ** 1.6 + 3.5 * turn * fast + crawl * (1.0 - fast)
            nn = int(exp_n) + (1 if rng.random() < exp_n - int(exp_n) else 0)
            for k in range(nn):
                vert = bm.verts.new((wx, wy, gz + 0.004))
                u = rng.random()
                vz = (0.05 + 0.22 * rng.random()) * (0.35 + 0.65 * fast)
                vs = outward * (0.02 + 0.10 * rng.random()) * (1.0 + 1.2 * turn)
                w = v * (0.25 + 0.25 * rng.random()) + side * vs
                vert[born] = float(fa + rng.random() * (fb - fa))
                vert[vel] = (w.x, w.y, vz)
                vert[size] = (0.0022 + 0.0034 * u * u) * (0.70 + 0.50 * fast)
                vert[life] = 1e5 if persist else 0.40 + 0.40 * rng.random()
                vert[grow] = 0.0 if persist else 0.9
                vert[tland] = land_time(Vector((wx, wy, gz + 0.004)), Vector(vert[vel]), 0.5 * vert[size])
                n_spray += 1
            p_cl = 0.10 + 0.45 * fast + 0.35 * turn + 0.06 * crawl * (1.0 - fast)
            if rng.random() < p_cl:
                lat = outward * (0.012 + 0.040 * rng.random()) * (1.0 + 0.8 * turn)
                vert = bm.verts.new((wx + side.x * lat, wy + side.y * lat, gz + 0.001))
                vert[born] = float(fa + rng.random() * (fb - fa))
                vert[vel] = (side.x * outward * 0.035, side.y * outward * 0.035, 0.05 + 0.05 * rng.random())
                vert[size] = 0.0018 + 0.0026 * rng.random()
                vert[life] = 1e5
                vert[grow] = 0.0
                vert[tland] = land_time(Vector((wx + side.x * lat, wy + side.y * lat, gz + 0.001)), Vector(vert[vel]), 0.5 * vert[size])
                n_clump += 1
    if spds:
        sp = sorted(spds)
        print("[spray] speed BU/s min/median/max %.2f/%.2f/%.2f, puffs %d, clumps %d" % (sp[0], sp[len(sp) // 2], sp[-1], n_spray, n_clump))
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    obj.visible_shadow = True
    tree = bpy.data.node_groups.new(name + "_GN", 'GeometryNodeTree')
    tree.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    tree.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = tree.nodes, tree.links
    gin, gout = N.new('NodeGroupInput'), N.new('NodeGroupOutput')

    def named(attr, dtype):
        n = N.new('GeometryNodeInputNamedAttribute')
        n.data_type = dtype
        n.inputs['Name'].default_value = attr
        return n.outputs['Attribute']

    def math_(op, a, b=None, clamp=False):
        n = N.new('ShaderNodeMath')
        n.operation = op
        n.use_clamp = clamp
        for i, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = float(x)
            else:
                L.new(x, n.inputs[i])
        return n.outputs['Value']

    def vmath(op, a, b=None, scale=None):
        n = N.new('ShaderNodeVectorMath')
        n.operation = op
        L.new(a, n.inputs[0])
        if b is not None:
            L.new(b, n.inputs[1])
        if scale is not None:
            if isinstance(scale, (int, float)):
                n.inputs['Scale'].default_value = float(scale)
            else:
                L.new(scale, n.inputs['Scale'])
        return n.outputs['Vector']
    st = N.new('GeometryNodeInputSceneTime')
    t = math_('DIVIDE', math_('SUBTRACT', st.outputs['Frame'], named("born", 'FLOAT')), 24.0)
    velv = named("vel", 'FLOAT_VECTOR')
    sepv = N.new('ShaderNodeSeparateXYZ')
    L.new(velv, sepv.inputs['Vector'])
    t_land = named("tland", 'FLOAT')
    tm = math_('MINIMUM', math_('MAXIMUM', t, 0.0), t_land)
    drop = math_('MULTIPLY', math_('MULTIPLY', tm, tm), -0.5 * gravity)
    sepz = N.new('ShaderNodeVectorMath')
    sepz.operation = 'MULTIPLY'
    L.new(velv, sepz.inputs[0])
    sepz.inputs[1].default_value = (1.0, 1.0, 0.0)
    cz = N.new('ShaderNodeCombineXYZ')
    L.new(drop, cz.inputs['Z'])
    horiz = vmath('SCALE', sepz.outputs['Vector'], scale=tm)
    vert_up = math_('MULTIPLY', sepv.outputs['Z'], 1.0)
    cz2 = N.new('ShaderNodeCombineXYZ')
    L.new(math_('MULTIPLY', vert_up, tm), cz2.inputs['Z'])
    off = vmath('ADD', vmath('ADD', horiz, cz.outputs['Vector']), cz2.outputs['Vector'])
    setp = N.new('GeometryNodeSetPosition')
    L.new(gin.outputs[0], setp.inputs['Geometry'])
    L.new(off, setp.inputs['Offset'])
    u = math_('DIVIDE', t, named("life", 'FLOAT'))
    alive = math_('GREATER_THAN', t, -0.0001)
    fade = math_('MULTIPLY', math_('SUBTRACT', 1.0, u), 4.0, clamp=True)
    gro = math_('ADD', 1.0, math_('MULTIPLY', math_('MINIMUM', math_('MAXIMUM', u, 0.0), 1.0), named("grow", 'FLOAT')))
    sc = math_('MULTIPLY', math_('MULTIPLY', math_('MULTIPLY', named("size", 'FLOAT'), gro), fade), alive)
    ico = N.new('GeometryNodeMeshIcoSphere')
    ico.inputs['Radius'].default_value = 1.0
    ico.inputs['Subdivisions'].default_value = 2
    smooth_n = N.new('GeometryNodeSetShadeSmooth')
    L.new(ico.outputs['Mesh'], smooth_n.inputs['Geometry'])
    setm = N.new('GeometryNodeSetMaterial')
    L.new(smooth_n.outputs['Geometry'], setm.inputs['Geometry'])
    setm.inputs['Material'].default_value = get_snow_material()
    iop = N.new('GeometryNodeInstanceOnPoints')
    L.new(setp.outputs['Geometry'], iop.inputs['Points'])
    L.new(setm.outputs['Geometry'], iop.inputs['Instance'])
    sv = N.new('ShaderNodeCombineXYZ')
    for ax, mult in (('X', 1.0), ('Y', 1.0), ('Z', 0.7)):
        L.new(math_('MULTIPLY', sc, mult), sv.inputs[ax])
    L.new(sv.outputs['Vector'], iop.inputs['Scale'])
    L.new(iop.outputs['Instances'], gout.inputs[0])
    mod = obj.modifiers.new("Spray", 'NODES')
    mod.node_group = tree
    return obj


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
