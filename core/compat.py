
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler
from . import timing


def srgb_to_linear_channel(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def srgb_to_linear(rgb, alpha=1.0):
    return (
        srgb_to_linear_channel(rgb[0]),
        srgb_to_linear_channel(rgb[1]),
        srgb_to_linear_channel(rgb[2]),
        alpha,
    )


def set_attr(obj, name, value):
    if hasattr(obj, name):
        setattr(obj, name, value)


def enabled_input(node, name):
    for s in node.inputs:
        if s.name == name and s.enabled:
            return s
    return node.inputs[name]


def enabled_output(node, name):
    for s in node.outputs:
        if s.name == name and s.enabled:
            return s
    return node.outputs[name]


def set_bsdf(bsdf, name, value):
    if name in bsdf.inputs:
        bsdf.inputs[name].default_value = value


def get_mat_tree(mat):
    nt = getattr(mat, "node_tree", None)
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    return nt


def set_active_scene(scene, update=True):
    try:
        if bpy.context.window is not None:
            bpy.context.window.scene = scene
    except Exception:
        pass
    if update and bpy.context.view_layer is not None:
        bpy.context.view_layer.update()


def clear_all_data():
    try:
        if bpy.context.active_object is not None and bpy.context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)

    temp_scene = bpy.data.scenes.new("__Temp_Cleanup_Scene__")
    set_active_scene(temp_scene)
    for sc in list(bpy.data.scenes):
        if sc != temp_scene:
            bpy.data.scenes.remove(sc)

    for block_group in (
        bpy.data.meshes,
        bpy.data.armatures,
        bpy.data.materials,
        bpy.data.images,
        bpy.data.particles,
        bpy.data.node_groups,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.curves,
        bpy.data.worlds,
        bpy.data.actions,
    ):
        for item in list(block_group):
            if item.users == 0:
                block_group.remove(item)

    return temp_scene


def make_collection(name, parent_collection):
    col = bpy.data.collections.new(name)
    parent_collection.children.link(col)
    return col


def build_sky_world(name, horizon_srgb, zenith_srgb, strength=1.0, sun_tint_srgb=None, sky_boost=2.4):
    if name in bpy.data.worlds:
        return bpy.data.worlds[name]
    world = bpy.data.worlds.new(name)
    wt = getattr(world, "node_tree", None)
    if wt is None:
        world.use_nodes = True
        wt = world.node_tree
    wn = wt.nodes
    wl = wt.links
    wn.clear()

    out = wn.new('ShaderNodeOutputWorld')
    bg = wn.new('ShaderNodeBackground')
    tc = wn.new('ShaderNodeTexCoord')
    sep = wn.new('ShaderNodeSeparateXYZ')
    ramp = wn.new('ShaderNodeValToRGB')

    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = srgb_to_linear(horizon_srgb)
    if sun_tint_srgb is not None:
        mid = ramp.color_ramp.elements.new(0.18)
        mid.color = srgb_to_linear(sun_tint_srgb)
        ramp.color_ramp.elements[2].position = 0.65
        ramp.color_ramp.elements[2].color = srgb_to_linear(zenith_srgb)
    else:
        ramp.color_ramp.elements[1].position = 0.62
        ramp.color_ramp.elements[1].color = srgb_to_linear(zenith_srgb)

    bg.inputs['Strength'].default_value = float(strength)

    wl.new(tc.outputs['Generated'], sep.inputs['Vector'])
    wl.new(sep.outputs['Z'], ramp.inputs['Fac'])
    wl.new(ramp.outputs['Color'], bg.inputs['Color'])
    # visible sky is brighter / more saturated than the light it casts (keeps shading soft but the sky vivid)
    bg_cam = wn.new('ShaderNodeBackground')
    bg_cam.inputs['Strength'].default_value = float(strength) * float(sky_boost)
    wl.new(ramp.outputs['Color'], bg_cam.inputs['Color'])
    lp = wn.new('ShaderNodeLightPath')
    mixs = wn.new('ShaderNodeMixShader')
    wl.new(lp.outputs['Is Camera Ray'], mixs.inputs['Fac'])
    wl.new(bg.outputs['Background'], mixs.inputs[1])
    wl.new(bg_cam.outputs['Background'], mixs.inputs[2])
    wl.new(mixs.outputs['Shader'], out.inputs['Surface'])
    return world


def _setup_compositor_glow(scene, threshold=0.9, mix=-0.55, size=7):
    """Soft bloom via the compositor Glare node (API differs between 4.x and 5.x)."""
    try:
        if hasattr(scene, "compositing_node_group"):
            tree = bpy.data.node_groups.new(f"Comp_{scene.name}", 'CompositorNodeTree')
            tree.interface.new_socket("Image", in_out='INPUT', socket_type='NodeSocketColor')
            tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
            nodes, links = tree.nodes, tree.links
            rl = nodes.new('NodeGroupInput')
            glare = nodes.new('CompositorNodeGlare')
            outn = nodes.new('NodeGroupOutput')
            # Render layers via group input is not available -> use RLayers node
            nodes.remove(rl)
            rl = nodes.new('CompositorNodeRLayers')
            rl.scene = scene
            if 'Type' in glare.inputs:
                glare.inputs['Type'].default_value = 'Bloom'
            for k, v in ():
                set_attr(glare, k, v)
            if 'Threshold' in glare.inputs:
                glare.inputs['Threshold'].default_value = threshold
            if 'Size' in glare.inputs:
                glare.inputs['Size'].default_value = 0.6
            if 'Strength' in glare.inputs:
                glare.inputs['Strength'].default_value = 0.55
            links.new(rl.outputs['Image'], glare.inputs['Image'])
            links.new(glare.outputs['Image'], outn.inputs[0])
            scene.compositing_node_group = tree
        else:
            scene.use_nodes = True
            nt = scene.node_tree
            nt.nodes.clear()
            rl = nt.nodes.new('CompositorNodeRLayers')
            rl.scene = scene
            glare = nt.nodes.new('CompositorNodeGlare')
            comp = nt.nodes.new('CompositorNodeComposite')
            glare.glare_type = 'FOG_GLOW'
            glare.threshold = threshold
            glare.mix = mix
            glare.size = size
            nt.links.new(rl.outputs['Image'], glare.inputs['Image'])
            nt.links.new(glare.outputs['Image'], comp.inputs['Image'])
        return True
    except Exception as exc:
        print("[compositor glow skipped]", repr(exc))
        return False


def configure_scene_base(scene, fps=24, frame_start=1, frame_end=None, motion_blur=True, world=None,
                         fog_density=0.0, glow=True):
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = 'CENTIMETERS'

    scene.render.fps = int(fps)
    scene.frame_start = int(frame_start)
    scene.frame_end = int(frame_end if frame_end is not None else timing.total())
    scene.frame_current = int(frame_start)

    # ---- EEVEE (fast enough for 4:20 of film) ----
    for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            scene.render.engine = eng
            break
        except Exception:
            continue
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100

    ev = scene.eevee
    set_attr(ev, "taa_render_samples", 64)
    set_attr(ev, "taa_samples", 16)
    # Ray tracing off: its screen-space reflections / refraction / GI gave speckled glass, light leaks and blotchy
    # highlights.  Light probes + the soft shadows below look clean and render much faster.
    set_attr(ev, "use_raytracing", False)
    set_attr(ev, "use_shadows", True)
    set_attr(ev, "use_volumetric_shadows", True)
    # volumes (steam, chimney smoke) were ~90 % of the frame time at tile size 2 / 64 samples (50 s -> 3.4 s per
    # 1080p frame at tile 4 / 32 samples, same look - they are soft clouds)
    set_attr(ev, "volumetric_samples", 32)
    set_attr(ev, "volumetric_tile_size", '4')
    set_attr(ev, "volumetric_start", 0.01)
    set_attr(ev, "volumetric_end", 6.0)
    set_attr(ev, "shadow_ray_count", 2)
    set_attr(ev, "shadow_step_count", 8)

    if motion_blur:
        set_attr(scene.render, "use_motion_blur", True)
        set_attr(scene.render, "motion_blur_shutter", 0.4)

    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0.1
    except Exception:
        try:
            scene.view_settings.view_transform = 'AgX'
        except Exception:
            pass

    if world is not None:
        scene.world = world
        _add_world_fog(world, fog_density)

    if glow and not __import__("os").environ.get("WF_NOGLOW"):
        _setup_compositor_glow(scene)

    if bpy.context.screen is not None:
        for area in bpy.context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.clip_start = 0.001


def _add_world_fog(world, density):
    """Light atmospheric haze (volume scatter) so the miniature has depth."""
    if density <= 0.0:
        return
    wt = world.node_tree
    if wt is None or any(n.bl_idname == 'ShaderNodeVolumeScatter' for n in wt.nodes):
        return
    out = next((n for n in wt.nodes if n.bl_idname == 'ShaderNodeOutputWorld'), None)
    if out is None:
        return
    vol = wt.nodes.new('ShaderNodeVolumeScatter')
    vol.inputs['Density'].default_value = float(density)
    vol.inputs['Anisotropy'].default_value = 0.35
    vol.inputs['Color'].default_value = (0.92, 0.95, 1.0, 1.0)
    wt.links.new(vol.outputs['Volume'], out.inputs['Volume'])


def make_packed_image(name, rgba_hw4, colorspace='sRGB'):
    h, w, _ = rgba_hw4.shape
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.clip(rgba_hw4, 0.0, 1.0).astype(np.float32).ravel())
    img.pack()
    img.use_fake_user = True
    return img


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-12), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smoothstep_scalar(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0 + 1e-12)))
    return t * t * (3.0 - 2.0 * t)


def value_noise_2d(h, w, gh, gw, seed=1):
    rng = np.random.default_rng(seed)
    grid = rng.normal(0.0, 1.0, size=(gh + 1, gw + 1)).astype(np.float32)
    ys = np.linspace(0.0, float(gh) - 1e-3, h, dtype=np.float64)
    xs = np.linspace(0.0, float(gw) - 1e-3, w, dtype=np.float64)
    iy = np.clip(ys.astype(np.int32), 0, gh - 1)
    ix = np.clip(xs.astype(np.int32), 0, gw - 1)
    fy = (ys - iy).astype(np.float32)[:, None]
    fx = (xs - ix).astype(np.float32)[None, :]
    sy = fy * fy * (3.0 - 2.0 * fy)
    sx = fx * fx * (3.0 - 2.0 * fx)
    n00 = grid[iy[:, None], ix[None, :]]
    n10 = grid[iy[:, None], ix[None, :] + 1]
    n01 = grid[iy[:, None] + 1, ix[None, :]]
    n11 = grid[iy[:, None] + 1, ix[None, :] + 1]
    return (n00 * (1.0 - sx) + n10 * sx) * (1.0 - sy) + (n01 * (1.0 - sx) + n11 * sx) * sy


def dist_to_segment_3d(pts, a, b):
    ab = b - a
    ap = pts - a
    denom = float(np.dot(ab, ab)) + 1e-12
    t = np.clip(np.dot(ap, ab) / denom, 0.0, 1.0)
    closest = a + t[:, None] * ab[None, :]
    d = np.linalg.norm(pts - closest, axis=1)
    return d, t


def yaw_for_neg_y(dx, dy):
    """Return Z Euler angle so local -Y forward points toward (dx, dy)."""
    return math.atan2(dx, -dy)


def finalize_mesh(bm, mesh_name, obj_name, collection, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.verts.index_update()

    mesh = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(mesh)
    mesh.polygons.foreach_set('use_smooth', [bool(smooth)] * len(mesh.polygons))
    mesh.update()

    obj = bpy.data.objects.new(obj_name, mesh)
    collection.objects.link(obj)
    if bpy.context.view_layer is not None:
        bpy.context.view_layer.update()
    return obj, mesh


def assign_normalized_weights(obj, n_verts, bone_weights_dict):
    bone_names = list(bone_weights_dict.keys())
    mat = np.zeros((n_verts, len(bone_names)), dtype=np.float32)
    for col_idx, bname in enumerate(bone_names):
        mat[:, col_idx] = np.maximum(bone_weights_dict[bname], 0.0)

    sums = mat.sum(axis=1)
    zero_mask = sums < 1e-6
    if np.any(zero_mask):
        mat[zero_mask, 0] = 1.0
        sums = mat.sum(axis=1)
    mat /= sums[:, None]

    for col_idx, bname in enumerate(bone_names):
        vg = obj.vertex_groups.new(name=bname)
        col = mat[:, col_idx]
        idxs = np.nonzero(col > 1e-4)[0]
        for vi in idxs:
            vg.add([int(vi)], float(col[vi]), 'REPLACE')


def create_armature(rig_name, bones_spec, location, collection, scene=None):
    if scene is not None:
        set_active_scene(scene)

    arm_data = bpy.data.armatures.new(rig_name + "_Data")
    arm_data.display_type = 'OCTAHEDRAL'

    arm_obj = bpy.data.objects.new(rig_name, arm_data)
    arm_obj.location = location
    arm_obj.show_in_front = False
    arm_obj.hide_render = True
    collection.objects.link(arm_obj)

    view_layer = bpy.context.view_layer
    view_layer.update()

    for o in list(view_layer.objects):
        if o is not None:
            try:
                o.select_set(False)
            except RuntimeError:
                pass

    arm_obj.select_set(True)
    view_layer.objects.active = arm_obj
    view_layer.update()

    override_kwargs = {
        "active_object": arm_obj,
        "object": arm_obj,
        "selected_objects": [arm_obj],
        "selected_editable_objects": [arm_obj],
    }
    if bpy.context.window is not None and bpy.context.window.screen is not None:
        override_kwargs["window"] = bpy.context.window
        override_kwargs["screen"] = bpy.context.window.screen
        for area in bpy.context.window.screen.areas:
            if area.type == 'VIEW_3D':
                override_kwargs["area"] = area
                for region in area.regions:
                    if region.type == 'WINDOW':
                        override_kwargs["region"] = region
                        break
                break

    with bpy.context.temp_override(**override_kwargs):
        bpy.ops.object.mode_set(mode='EDIT')
        ebones = arm_data.edit_bones
        created = {}
        for b in bones_spec:
            eb = ebones.new(b["name"])
            eb.head = Vector(b["head"])
            eb.tail = Vector(b["tail"])
            eb.use_deform = b.get("use_deform", True)
            if "roll" in b:
                eb.roll = b["roll"]
            created[b["name"]] = eb

        for b in bones_spec:
            if b.get("parent"):
                eb = created[b["name"]]
                eb.parent = created[b["parent"]]
                if b.get("connected", False):
                    eb.use_connect = True

        bpy.ops.object.mode_set(mode='OBJECT')

    ctrl_col = arm_data.collections.new("Control")
    def_col = arm_data.collections.new("Deform")
    for b in bones_spec:
        bone_obj = arm_data.bones[b["name"]]
        if b.get("use_deform", True):
            def_col.assign(bone_obj)
        else:
            ctrl_col.assign(bone_obj)

    return arm_obj


def bind_mesh_to_rig(mesh_obj, rig_obj, subsurf_levels=1):
    mesh_obj.parent = rig_obj
    mesh_obj.location = (0.0, 0.0, 0.0)

    arm_mod = mesh_obj.modifiers.new("Armature", 'ARMATURE')
    arm_mod.object = rig_obj
    arm_mod.use_vertex_groups = True

    if subsurf_levels > 0:
        sub = mesh_obj.modifiers.new("Subdivision", 'SUBSURF')
        sub.levels = subsurf_levels
        sub.render_levels = subsurf_levels
        sub.uv_smooth = 'PRESERVE_BOUNDARIES'


def add_hair_system(
    obj,
    name,
    vg_density,
    material_slot_1based,
    count,
    hair_length,
    radius_scale,
    kink='CURL',
    kink_amplitude=0.001,
    kink_frequency=2.0,
    roughness_random=0.0015,
    child_nbr=4,
    rendered_child_count=10,
    display_percentage=100,
    tip_radius=0.2,
    hair_step=4,
):
    mod = obj.modifiers.new(name=name, type='PARTICLE_SYSTEM')
    psys = mod.particle_system
    pset = psys.settings

    pset.type = 'HAIR'
    set_attr(pset, "use_modifier_stack", True)
    set_attr(pset, "emit_from", 'FACE')
    set_attr(pset, "distribution", 'RAND')
    set_attr(pset, "use_even_distribution", True)
    set_attr(pset, "use_emit_random", True)
    set_attr(pset, "count", int(count))
    set_attr(pset, "hair_length", float(hair_length))
    set_attr(pset, "hair_step", int(hair_step))
    set_attr(pset, "render_type", 'PATH')
    set_attr(pset, "material", int(material_slot_1based))
    set_attr(pset, "display_percentage", int(display_percentage))
    set_attr(pset, "child_type", 'INTERPOLATED')
    set_attr(pset, "child_nbr", int(child_nbr))
    set_attr(pset, "rendered_child_count", int(rendered_child_count))
    set_attr(pset, "kink", kink)
    set_attr(pset, "kink_amplitude", float(kink_amplitude))
    set_attr(pset, "kink_frequency", float(kink_frequency))
    set_attr(pset, "roughness_random", float(roughness_random))
    set_attr(pset, "roughness_endpoint", float(roughness_random * 0.85))
    set_attr(pset, "radius_scale", float(radius_scale))
    set_attr(pset, "root_radius", 1.0)
    set_attr(pset, "tip_radius", float(tip_radius))
    set_attr(pset, "shape", 0.0)

    psys.vertex_group_density = vg_density
    return psys


def set_child_of_bone(
    child_obj,
    target_rig,
    target_bone,
    fit_loc,
    fit_rot_euler,
    fit_scale=(1.0, 1.0, 1.0),
    influence=1.0,
    name="ChildOf_Bone",
):
    """Attach child_obj to target_rig's bone with exact local fit transform."""
    con = child_obj.constraints.new(type='CHILD_OF')
    con.name = name
    con.target = target_rig
    if target_bone:
        con.subtarget = target_bone
        m_bone_rest = target_rig.data.bones[target_bone].matrix_local.copy()
    else:
        m_bone_rest = Matrix.Identity(4)

    m_fit = (
        Matrix.Translation(Vector(fit_loc))
        @ Euler(fit_rot_euler, 'XYZ').to_matrix().to_4x4()
        @ Matrix.Diagonal((fit_scale[0], fit_scale[1], fit_scale[2], 1.0))
    )
    con.inverse_matrix = m_bone_rest.inverted() @ m_fit
    con.influence = float(influence)

    if influence >= 0.999:
        child_obj.location = (0.0, 0.0, 0.0)
        child_obj.rotation_euler = (0.0, 0.0, 0.0)
        child_obj.scale = (1.0, 1.0, 1.0)

    return con


# ---- keyframe helpers -------------------------------------------------------
# Blender 5.x ignores preferences.edit.keyframe_new_interpolation_type in scripts, so we
# remember the wanted interpolation for every non-Bezier key and apply it to the F-curves
# in flush_interp() (called at the end of every scene build).
_cur_interp = 'BEZIER'
_leaked = False            # True: the mode was only left behind by kf_constraint(), nobody asked for it
_interp_records = []


def set_key_interp(mode='BEZIER'):
    global _cur_interp, _leaked
    _cur_interp = mode
    _leaked = False
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = mode
    except Exception:
        pass


def _rec(owner, data_path, frame):
    if _cur_interp != 'BEZIER':
        _interp_records.append((owner, data_path, int(frame), _cur_interp))


def rec_interp_path(idblock, data_path, scene_frame):
    """Record the current interpolation intent for a key inserted by hand."""
    _rec(idblock, data_path, scene_frame)


def _fcurves_of(idblock):
    ad = getattr(idblock, "animation_data", None)
    if ad is None or ad.action is None:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    slot = getattr(ad, "action_slot", None)
    for layer in act.layers:
        for strip in layer.strips:
            try:
                cb = strip.channelbag(slot) if slot is not None else None
            except Exception:
                cb = None
            if cb is not None:
                out.extend(cb.fcurves)
    return out


def remove_fcurves(idblock, pred):
    """Delete every fcurve of idblock whose data_path satisfies pred (legacy and layered actions).
    Used to drop stale sequencer keys (strip volume / color_multiply) before the master is rebuilt."""
    ad = getattr(idblock, "animation_data", None)
    if ad is None or ad.action is None:
        return 0
    act = ad.action
    n = 0
    if hasattr(act, "fcurves"):
        for fc in [f for f in act.fcurves if pred(f.data_path)]:
            act.fcurves.remove(fc)
            n += 1
        return n
    slot = getattr(ad, "action_slot", None)
    for layer in act.layers:
        for strip in layer.strips:
            try:
                cb = strip.channelbag(slot) if slot is not None else None
            except Exception:
                cb = None
            if cb is None:
                continue
            for fc in [f for f in cb.fcurves if pred(f.data_path)]:
                cb.fcurves.remove(fc)
                n += 1
    return n


def flush_interp():
    groups = {}
    for owner, path, frame, interp in _interp_records:
        groups.setdefault((owner.name_full if hasattr(owner, "name_full") else id(owner), path), (owner, {}))[1][frame] = interp
    n = 0
    for (_, path), (owner, frames) in groups.items():
        for fc in _fcurves_of(owner):
            if fc.data_path != path:
                continue
            for kp in fc.keyframe_points:
                it = frames.get(int(round(kp.co.x)))
                if it is not None:
                    kp.interpolation = it
                    n += 1
    _interp_records.clear()
    return n


def unwrap_yaw(prev, yaw):
    """Return yaw + k*2pi closest to prev (stops 360-degree spins between keyframes)."""
    import math as _m
    if prev is None:
        return yaw
    while yaw - prev > _m.pi:
        yaw -= 2 * _m.pi
    while yaw - prev < -_m.pi:
        yaw += 2 * _m.pi
    return yaw


def kf_obj(obj, frame, loc=None, rot=None, scale=None, interp=None):
    if interp is not None:
        set_key_interp(interp)
    f = timing.T(frame)
    if loc is not None:
        obj.location = loc
        obj.keyframe_insert(data_path="location", frame=f)
        _rec(obj, "location", f)
    if rot is not None:
        obj.rotation_euler = rot
        obj.keyframe_insert(data_path="rotation_euler", frame=f)
        _rec(obj, "rotation_euler", f)
    if scale is not None:
        obj.scale = scale
        obj.keyframe_insert(data_path="scale", frame=f)
        _rec(obj, "scale", f)


def kf_bone(rig, bone_name, frame, loc=None, rot=None, scale=None, interp=None):
    if interp is not None:
        set_key_interp(interp)
    pb = rig.pose.bones[bone_name]
    if pb.rotation_mode != 'XYZ':
        pb.rotation_mode = 'XYZ'
    f = timing.T(frame)
    base = f'pose.bones["{bone_name}"].'
    # the CONSTANT of a constraint switch must not turn the poses keyed after it into steps (jerky heads / ears)
    rec = (lambda *a: None) if _leaked else _rec
    if loc is not None:
        pb.location = loc
        pb.keyframe_insert(data_path="location", frame=f)
        rec(rig, base + "location", f)
    if rot is not None:
        pb.rotation_euler = rot
        pb.keyframe_insert(data_path="rotation_euler", frame=f)
        rec(rig, base + "rotation_euler", f)
    if scale is not None:
        pb.scale = scale
        pb.keyframe_insert(data_path="scale", frame=f)
        rec(rig, base + "scale", f)


def kf_constraint(obj, con_name, frame, influence, interp='CONSTANT'):
    global _leaked
    set_key_interp(interp)
    _leaked = interp == 'CONSTANT'
    con = obj.constraints[con_name]
    con.influence = float(influence)
    f = timing.T(frame)
    con.keyframe_insert(data_path="influence", frame=f)
    _rec(obj, f'constraints["{con_name}"].influence', f)


def add_cam_marker(scene, frame, cam_obj, name=None):
    m_name = name or f"Cam_{cam_obj.name}_{int(frame)}"
    m = scene.timeline_markers.new(m_name, frame=timing.T(frame))
    m.camera = cam_obj
    return m


def _legacy_create_tracked_camera(name, collection, target_obj=None, lens=35.0, fstop=4.0):
    cam_data = bpy.data.cameras.new(name + "_Data")
    cam_data.lens = float(lens)
    cam_data.clip_start = 0.002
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

def create_tracked_camera(name, collection, target_obj=None, lens=35.0, fstop=4.0):
    """Wrapper: legacy f-stops (3.5-5.6) are far too shallow for a diorama-scale set,
    so they are scaled to a sensible, only gently blurry depth of field."""
    from .camera import create_tracked_camera as _make
    return _make(name, collection, target_obj=target_obj, lens=lens, fstop=max(13.0, float(fstop) * 3.0))
