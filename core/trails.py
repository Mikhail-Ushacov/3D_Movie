"""Tracks in the snow.  A ribbon mesh follows the rider's poses on the ground (nothing while airborne).  Every vertex stores the
frame at which the rider passed it ("born"); the material compares that with an animated Value node (= current frame), so the
track appears exactly behind the rider."""
import math
import bpy
import bmesh
from mathutils import Vector
from . import timing
from .compat import _fcurves_of, srgb_to_linear


def _trail_material(name, last_frame, tint=(0.50, 0.58, 0.72)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    mix = nodes.new('ShaderNodeMixShader')
    transp = nodes.new('ShaderNodeBsdfTransparent')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    attr = nodes.new('ShaderNodeAttribute')
    attr.attribute_type = 'GEOMETRY'
    attr.attribute_name = "born"
    cur = nodes.new('ShaderNodeValue')
    cur.label = "current frame"
    vis = nodes.new('ShaderNodeMath')            # born <= current frame
    vis.operation = 'LESS_THAN'
    vis.inputs[1].default_value = 0.0
    uv = nodes.new('ShaderNodeTexCoord')
    sep = nodes.new('ShaderNodeSeparateXYZ')
    edge = nodes.new('ShaderNodeMath')           # soft ribbon edges: 1 - |2v - 1|
    edge.operation = 'PINGPONG'
    edge.inputs[1].default_value = 0.5
    edge2 = nodes.new('ShaderNodeMath')
    edge2.operation = 'MULTIPLY'
    edge2.inputs[1].default_value = 2.6
    edge3 = nodes.new('ShaderNodeMath')
    edge3.operation = 'MINIMUM'
    edge3.inputs[1].default_value = 1.0
    fac = nodes.new('ShaderNodeMath')
    fac.operation = 'MULTIPLY'
    fac.inputs[1].default_value = 0.85
    fac2 = nodes.new('ShaderNodeMath')
    fac2.operation = 'MULTIPLY'
    links.new(attr.outputs['Fac'], vis.inputs[0])
    links.new(cur.outputs['Value'], vis.inputs[1])
    links.new(uv.outputs['UV'], sep.inputs['Vector'])
    links.new(sep.outputs['Y'], edge.inputs[0])
    links.new(edge.outputs['Value'], edge2.inputs[0])
    links.new(edge2.outputs['Value'], edge3.inputs[0])
    links.new(edge3.outputs['Value'], fac.inputs[0])
    links.new(fac.outputs['Value'], fac2.inputs[0])
    links.new(vis.outputs['Value'], fac2.inputs[1])
    links.new(fac2.outputs['Value'], mix.inputs['Fac'])
    links.new(transp.outputs['BSDF'], mix.inputs[1])
    links.new(bsdf.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], out.inputs['Surface'])
    bsdf.inputs["Base Color"].default_value = srgb_to_linear(tint)
    bsdf.inputs['Roughness'].default_value = 0.85
    # the Value node follows the frame number (linear keys)
    prev = bpy.context.preferences.edit.keyframe_new_interpolation_type
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
    except Exception:
        pass
    for f in (1, int(last_frame)):
        cur.outputs[0].default_value = float(f)
        cur.outputs[0].keyframe_insert("default_value", frame=f)
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = prev
    except Exception:
        pass
    for fc in _fcurves_of(nt):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    try:
        mat.surface_render_method = 'DITHERED'
    except Exception:
        pass
    return mat


def build_trails(col, name, poses, ground, lanes, f_from, f_to, last_frame, lift=0.0035, air_clear=0.03, sub=3):
    """poses: {scene_frame: (Vector pos, ...)} from animate_rider(poses=...).  lanes: [(lateral_offset, width)] (BU).
    Returns the ribbon object (one mesh for all lanes)."""
    frames = sorted(f for f in poses if f_from <= f <= f_to)
    pts = [(f, Vector(poses[f][0])) for f in frames]
    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()
    born = bm.verts.layers.float.new("born")
    for off, width in lanes:
        prev = None                       # last (left, right) vertex pair
        for (fa, pa), (fb, pb) in zip(pts[:-1], pts[1:]):
            if fb - fa > 6:
                prev = None
                continue
            d = pb - pa
            d.z = 0.0
            if d.length < 1e-5:
                continue
            d.normalize()
            side = Vector((d.y, -d.x, 0.0))
            for k in range(sub):
                t = (k + 1) / float(sub)
                p = pa.lerp(pb, t)
                fr = fa + (fb - fa) * t
                gz = ground.z(p.x, p.y, default=None)
                on_ground = gz is not None and (pa.lerp(pb, t).z - gz) < air_clear
                if not on_ground:
                    prev = None
                    continue
                c = p + side * off
                gz = ground.z(c.x, c.y, default=gz)
                lo = Vector((c.x - side.x * width / 2, c.y - side.y * width / 2, 0.0))
                hi = Vector((c.x + side.x * width / 2, c.y + side.y * width / 2, 0.0))
                lo.z = ground.z(lo.x, lo.y, default=gz) + lift
                hi.z = ground.z(hi.x, hi.y, default=gz) + lift
                v0, v1 = bm.verts.new(lo), bm.verts.new(hi)
                v0[born] = v1[born] = float(fr)
                if prev is not None:
                    f = bm.faces.new([prev[0], prev[1], v1, v0])
                    for li, uvv in zip(f.loops, ((0, 0), (0, 1), (1, 1), (1, 0))):
                        li[uv].uv = uvv
                prev = (v0, v1)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    me.materials.append(_trail_material("Mat_" + name, last_frame))
    obj.visible_shadow = False
    return obj
