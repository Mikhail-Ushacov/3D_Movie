"""Slow day -> dusk transition of a sky world, so a daytime scene can dissolve into an evening one."""
import bpy
from .compat import srgb_to_linear
from . import timing


def animate_world_dusk(world, f0, f1, dusk_horizon, dusk_zenith, brightness=0.55):
    """Between story frames f0..f1 the sky ramp fades to the dusk colours and the background strength drops to
    `brightness` x its value (linear keys)."""
    nt = world.node_tree
    nodes, links = nt.nodes, nt.links
    ramp = next(n for n in nodes if n.bl_idname == 'ShaderNodeValToRGB')
    fac_src = ramp.inputs['Fac'].links[0].from_socket
    dusk = nodes.new('ShaderNodeValToRGB')
    els = dusk.color_ramp.elements
    els[0].position = 0.0
    els[0].color = srgb_to_linear(dusk_horizon)
    els[1].position = 0.62
    els[1].color = srgb_to_linear(dusk_zenith)
    links.new(fac_src, dusk.inputs['Fac'])
    mix = nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    links.new(ramp.outputs['Color'], mix.inputs[6])
    links.new(dusk.outputs['Color'], mix.inputs[7])
    targets = [l.to_socket for l in list(links) if l.from_node == ramp and l.from_socket == ramp.outputs['Color'] and l.to_node != mix]
    for t in targets:
        links.new(mix.outputs[2], t)
    prev = bpy.context.preferences.edit.keyframe_new_interpolation_type
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
    except Exception:
        pass
    for f, v in ((f0, 0.0), (f1, 1.0)):
        mix.inputs[0].default_value = v
        mix.inputs[0].keyframe_insert("default_value", frame=timing.T(f))
    for n in nodes:
        if n.bl_idname == 'ShaderNodeBackground':
            s0 = n.inputs['Strength'].default_value
            for f, k in ((f0, 1.0), (f1, brightness)):
                n.inputs['Strength'].default_value = s0 * k
                n.inputs['Strength'].keyframe_insert("default_value", frame=timing.T(f))
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = prev
    except Exception:
        pass
    for fc in (world.node_tree.animation_data.action.fcurves if hasattr(getattr(world.node_tree.animation_data.action, "fcurves", None), "__iter__") else []):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    return mix
