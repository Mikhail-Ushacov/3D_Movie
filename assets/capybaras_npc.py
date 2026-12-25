import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector

from core.compat import (
    srgb_to_linear,
    set_bsdf,
    get_mat_tree,
    make_packed_image,
    smoothstep,
    dist_to_segment_3d,
    finalize_mesh,
    assign_normalized_weights,
    create_armature,
    bind_mesh_to_rig,
    add_hair_system,
    set_active_scene,
)


def _smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - 0.25 * h * h * k


def _smax(a, b, k):
    return -_smin(-a, -b, k)


def _sd_ellip(pts, c, r):
    q = (pts - c[None, :]) / r[None, :]
    k0 = np.linalg.norm(q, axis=1) + 1e-9
    k1 = np.linalg.norm(q / r[None, :], axis=1) + 1e-9
    return (k0 * (k0 - 1.0)) / k1


def _sd_cap(pts, a, b, r):
    d, _ = dist_to_segment_3d(pts, a, b)
    return d - r


def _real_capy_pool_sdf(pts):
    """Realistic barrel-bodied bathing capybara (~10.5cm long, chest & head above water)."""
    d_body = _sd_ellip(pts, np.array([0.0, 0.012, 0.022], dtype=np.float32),
                       np.array([0.026, 0.036, 0.024], dtype=np.float32))
    d_head = _sd_cap(pts,
                     np.array([0.0, -0.018, 0.036], dtype=np.float32),
                     np.array([0.0, -0.044, 0.038], dtype=np.float32),
                     0.0155)
    # Blocky realistic capybara flat snout top & front plane
    d_snout = _sd_ellip(pts, np.array([0.0, -0.040, 0.038], dtype=np.float32),
                        np.array([0.0135, 0.017, 0.014], dtype=np.float32))
    d_head = _smin(d_head, d_snout, 0.006)
    d_head = _smax(d_head, -pts[:, 1] - 0.056, 0.003)
    d_all = _smin(d_body, d_head, 0.009)

    d_earL = _sd_ellip(pts, np.array([0.013, -0.018, 0.053], dtype=np.float32),
                       np.array([0.0035, 0.0035, 0.0055], dtype=np.float32))
    d_earR = _sd_ellip(pts, np.array([-0.013, -0.018, 0.053], dtype=np.float32),
                       np.array([0.0035, 0.0035, 0.0055], dtype=np.float32))
    d_all = _smin(d_all, np.minimum(d_earL, d_earR), 0.0025)
    d_all = _smax(d_all, -pts[:, 2] + 0.001, 0.003)
    return d_all


def _real_capy_sitting_sdf(pts):
    """Wise realistic sitting Big Capybara (~17cm tall sitting upright under bonsai)."""
    d_rump = _sd_ellip(pts, np.array([0.0, 0.014, 0.046], dtype=np.float32),
                       np.array([0.052, 0.055, 0.048], dtype=np.float32))
    d_chest = _sd_ellip(pts, np.array([0.0, -0.008, 0.088], dtype=np.float32),
                        np.array([0.046, 0.044, 0.046], dtype=np.float32))
    d_torso = _smin(d_rump, d_chest, 0.018)

    d_cranium = _sd_ellip(pts, np.array([0.0, -0.016, 0.138], dtype=np.float32),
                          np.array([0.032, 0.033, 0.028], dtype=np.float32))
    d_muzzle = _sd_cap(pts,
                       np.array([0.0, -0.022, 0.138], dtype=np.float32),
                       np.array([0.0, -0.068, 0.132], dtype=np.float32),
                       0.024)
    d_head = _smin(d_cranium, d_muzzle, 0.010)
    d_head = _smax(d_head, -pts[:, 1] - 0.088, 0.005)
    d_all = _smin(d_torso, d_head, 0.014)

    d_earL = _sd_ellip(pts, np.array([0.025, -0.014, 0.165], dtype=np.float32),
                       np.array([0.006, 0.006, 0.010], dtype=np.float32))
    d_earR = _sd_ellip(pts, np.array([-0.025, -0.014, 0.165], dtype=np.float32),
                       np.array([0.006, 0.006, 0.010], dtype=np.float32))
    d_all = _smin(d_all, np.minimum(d_earL, d_earR), 0.004)

    d_armL = _sd_cap(pts, np.array([0.038, -0.016, 0.095], dtype=np.float32),
                     np.array([0.030, -0.044, 0.036], dtype=np.float32), 0.011)
    d_armR = _sd_cap(pts, np.array([-0.038, -0.016, 0.095], dtype=np.float32),
                     np.array([-0.030, -0.044, 0.036], dtype=np.float32), 0.011)
    d_all = _smin(d_all, np.minimum(d_armL, d_armR), 0.008)

    d_footL = _sd_cap(pts, np.array([0.036, -0.015, 0.012], dtype=np.float32),
                      np.array([0.034, -0.055, 0.010], dtype=np.float32), 0.012)
    d_footR = _sd_cap(pts, np.array([-0.036, -0.015, 0.012], dtype=np.float32),
                      np.array([-0.034, -0.055, 0.010], dtype=np.float32), 0.012)
    d_all = _smin(d_all, np.minimum(d_footL, d_footR), 0.006)

    d_all = _smax(d_all, -pts[:, 2] + 0.001, 0.004)
    return d_all


def _shrinkwrap_sdf(bm, sdf_fn, init_scale, init_offset, iters=34):
    bm.verts.ensure_lookup_table()
    n_v = len(bm.verts)
    nbr_idx = np.zeros((n_v, 4), dtype=np.int32)
    nbr_mask = np.zeros((n_v, 4), dtype=np.float32)
    for vi, v in enumerate(bm.verts):
        links = [e.other_vert(v).index for e in v.link_edges]
        for j, ni in enumerate(links[:4]):
            nbr_idx[vi, j] = ni
            nbr_mask[vi, j] = 1.0
    nbr_count = np.maximum(nbr_mask.sum(axis=1, keepdims=True), 1.0)

    u_arr = np.array([v.co.normalized()[:] for v in bm.verts], dtype=np.float32)
    pts = u_arr * np.array(init_scale, dtype=np.float32)[None, :] + np.array(init_offset, dtype=np.float32)[None, :]
    eps = 0.0005

    for it in range(iters):
        d0 = sdf_fn(pts)
        gx = sdf_fn(pts + np.array([[eps, 0.0, 0.0]], dtype=np.float32))
        gy = sdf_fn(pts + np.array([[0.0, eps, 0.0]], dtype=np.float32))
        gz = sdf_fn(pts + np.array([[0.0, 0.0, eps]], dtype=np.float32))
        g = np.stack([gx - d0, gy - d0, gz - d0], axis=1) / eps
        g /= (np.linalg.norm(g, axis=1, keepdims=True) + 1e-8)

        step = np.clip(d0, -0.004, 0.004) * 0.78
        pts = pts - step[:, None] * g

        if 2 <= it <= iters - 4:
            avg_nbr = (pts[nbr_idx] * nbr_mask[:, :, None]).sum(axis=1) / nbr_count
            delta = avg_nbr - pts
            dot_n = (delta * g).sum(axis=1, keepdims=True)
            pts = pts + 0.36 * (delta - dot_n * g)

    pts[:, 2] = np.maximum(pts[:, 2], 0.0)
    return pts


def _create_realistic_fur_material(name, dark_srgb=(0.24, 0.145, 0.088), light_srgb=(0.45, 0.295, 0.175), wet_bottom=False):
    mat = bpy.data.materials.new(name)
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tc = nodes.new('ShaderNodeTexCoord')
    map_n = nodes.new('ShaderNodeMapping')
    noise = nodes.new('ShaderNodeTexNoise')
    ramp = nodes.new('ShaderNodeValToRGB')
    bump = nodes.new('ShaderNodeBump')

    map_n.inputs['Scale'].default_value = (1.5, 4.5, 1.5)
    noise.inputs['Scale'].default_value = 95.0
    noise.inputs['Detail'].default_value = 8.0
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = srgb_to_linear(dark_srgb)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = srgb_to_linear(light_srgb)

    bump.inputs['Strength'].default_value = 0.34
    bump.inputs['Distance'].default_value = 0.0012

    set_bsdf(bsdf, 'Roughness', 0.42 if wet_bottom else 0.84)
    set_bsdf(bsdf, 'Specular IOR Level', 0.35 if wet_bottom else 0.18)
    set_bsdf(bsdf, 'Sheen Weight', 0.65)
    set_bsdf(bsdf, 'Sheen Roughness', 0.55)
    set_bsdf(bsdf, 'Sheen Tint', srgb_to_linear((0.88, 0.72, 0.54)))

    links.new(tc.outputs['Object'], map_n.inputs['Vector'])
    links.new(map_n.outputs['Vector'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mat.use_fake_user = True
    return mat


def _add_eye_and_nostril_spheres(bm, eye_coords, eye_r, nost_coords, nost_r, mat_eye_idx, tag_layer=None, head_tag=0):
    for cx, cy, cz in eye_coords:
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=eye_r)
        for v in ret["verts"]:
            v.co += Vector((cx, cy, cz))
            if tag_layer is not None:
                v[tag_layer] = head_tag
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mat_eye_idx

    for cx, cy, cz in nost_coords:
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=nost_r)
        for v in ret["verts"]:
            v.co += Vector((cx, cy, cz))
            if tag_layer is not None:
                v[tag_layer] = head_tag
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = mat_eye_idx


def create_realistic_pool_capybara(scene, col, name, location, rot_z=0.0, with_yuzu=False, with_towel=False):
    set_active_scene(scene)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=18, use_grid_fill=True)
    bm.verts.ensure_lookup_table()
    pts = _shrinkwrap_sdf(bm, _real_capy_pool_sdf, (0.032, 0.056, 0.032), (0.0, -0.008, 0.028), iters=28)
    for i, v in enumerate(bm.verts):
        v.co = Vector(pts[i])
    for f in bm.faces:
        f.material_index = 0

    _add_eye_and_nostril_spheres(
        bm,
        eye_coords=[(0.0115, -0.029, 0.046), (-0.0115, -0.029, 0.046)],
        eye_r=0.0024,
        nost_coords=[(0.0045, -0.055, 0.042), (-0.0045, -0.055, 0.042)],
        nost_r=0.0018,
        mat_eye_idx=1,
    )

    if with_yuzu:
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.0075)
        for v in ret["verts"]:
            v.co.z *= 0.85
            v.co += Vector((0.0, -0.024, 0.056))
            for f in v.link_faces:
                f.material_index = 2
    elif with_towel:
        ret = bmesh.ops.create_cube(bm, size=1.0)
        for v in ret["verts"]:
            v.co.x *= 0.018
            v.co.y *= 0.014
            v.co.z *= 0.0045
            v.co += Vector((0.0, -0.024, 0.0545))
            for f in v.link_faces:
                f.material_index = 3

    obj, mesh = finalize_mesh(bm, name + "_Mesh", name, col, smooth=True)
    bm.free()

    obj.location = location
    obj.rotation_euler = (0.0, 0.0, rot_z)

    mat_fur = _create_realistic_fur_material("Mat_Real_Capy_Pool_Fur", wet_bottom=True)
    mat_eye = bpy.data.materials.get("Mat_Real_Capy_Eye") or _create_realistic_fur_material(
        "Mat_Real_Capy_Eye", dark_srgb=(0.02, 0.02, 0.02), light_srgb=(0.04, 0.04, 0.04), wet_bottom=True
    )
    mat_yuzu = bpy.data.materials.get("Mat_Onsen_Yuzu") or _create_realistic_fur_material(
        "Mat_Onsen_Yuzu", dark_srgb=(0.86, 0.52, 0.05), light_srgb=(0.95, 0.65, 0.12), wet_bottom=True
    )
    mat_towel = bpy.data.materials.get("Mat_Onsen_Towel") or _create_realistic_fur_material(
        "Mat_Onsen_Towel", dark_srgb=(0.85, 0.85, 0.87), light_srgb=(0.95, 0.95, 0.96), wet_bottom=False
    )
    for m in (mat_fur, mat_eye, mat_yuzu, mat_towel):
        obj.data.materials.append(m)

    vg_fur = obj.vertex_groups.new(name="VG_PoolCapyFur")
    for vi, v in enumerate(mesh.vertices):
        if v.co.z > 0.012:
            vg_fur.add([vi], 1.0, 'REPLACE')

    add_hair_system(
        obj, name="PS_PoolCapyFur", vg_density="VG_PoolCapyFur",
        material_slot_1based=1, count=700, hair_length=0.0032,
        radius_scale=0.00012, kink='NO', kink_amplitude=0.0,
        kink_frequency=1.0, roughness_random=0.0008,
        child_nbr=4, rendered_child_count=6, display_percentage=100, tip_radius=0.2, hair_step=3
    )
    return obj


def create_big_capybara_sitting(scene, col, name, location, rot_z=0.0):
    """Creates the rigged realistic ~17cm tall sitting Big Capybara under the bonsai."""
    set_active_scene(scene)
    bm = bmesh.new()
    tag_layer = bm.verts.layers.int.new("part_id")
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=22, use_grid_fill=True)
    bm.verts.ensure_lookup_table()

    pts = _shrinkwrap_sdf(bm, _real_capy_sitting_sdf, (0.062, 0.088, 0.095), (0.0, -0.012, 0.088), iters=32)
    for i, v in enumerate(bm.verts):
        v.co = Vector(pts[i])
        v[tag_layer] = 0
    for f in bm.faces:
        f.material_index = 0

    _add_eye_and_nostril_spheres(
        bm,
        eye_coords=[(0.025, -0.036, 0.150), (-0.025, -0.036, 0.150)],
        eye_r=0.0046,
        nost_coords=[(0.009, -0.086, 0.138), (-0.009, -0.086, 0.138)],
        nost_r=0.0032,
        mat_eye_idx=1,
        tag_layer=tag_layer,
        head_tag=1,
    )

    obj, mesh = finalize_mesh(bm, name + "_Mesh", name, col, smooth=True)
    verts_xyz = np.array([v.co[:] for v in bm.verts], dtype=np.float32)
    tags = np.array([v[tag_layer] for v in bm.verts], dtype=np.int32)
    bm.free()

    mat_fur = _create_realistic_fur_material("Mat_Big_Capybara_Fur", dark_srgb=(0.25, 0.155, 0.095), light_srgb=(0.48, 0.32, 0.195), wet_bottom=False)
    mat_eye = bpy.data.materials.get("Mat_Real_Capy_Eye") or _create_realistic_fur_material(
        "Mat_Real_Capy_Eye", dark_srgb=(0.02, 0.02, 0.02), light_srgb=(0.04, 0.04, 0.04), wet_bottom=True
    )
    obj.data.materials.append(mat_fur)
    obj.data.materials.append(mat_eye)

    vg_fur = obj.vertex_groups.new(name="VG_BigCapyFur")
    for vi in range(len(verts_xyz)):
        if tags[vi] == 0:
            vg_fur.add([vi], 1.0, 'REPLACE')

    bones = [
        {"name": "root",   "head": (0.0, 0.0, 0.0),          "tail": (0.0, -0.04, 0.0),    "use_deform": False},
        {"name": "pelvis", "head": (0.0, 0.012, 0.010),      "tail": (0.0, 0.004, 0.068),  "parent": "root"},
        {"name": "chest",  "head": (0.0, 0.004, 0.068),      "tail": (0.0, -0.010, 0.118), "parent": "pelvis", "connected": True},
        {"name": "head",   "head": (0.0, -0.010, 0.118),     "tail": (0.0, -0.026, 0.168), "parent": "chest",  "connected": True},
        {"name": "arm.L",  "head": (0.038, -0.016, 0.095),   "tail": (0.030, -0.048, 0.036),"parent": "chest"},
        {"name": "arm.R",  "head": (-0.038, -0.016, 0.095),  "tail": (-0.030, -0.048, 0.036),"parent": "chest"},
        {"name": "ear.L",  "head": (0.024, -0.014, 0.160),   "tail": (0.028, -0.014, 0.176),"parent": "head"},
        {"name": "ear.R",  "head": (-0.024, -0.014, 0.160),  "tail": (-0.028, -0.014, 0.176),"parent": "head"},
    ]
    rig = create_armature(f"Rig_{name}", bones, location, col, scene=scene)
    rig.rotation_euler = (0.0, 0.0, rot_z)

    x, y, z = verts_xyz[:, 0], verts_xyz[:, 1], verts_xyz[:, 2]
    d_armL, _ = dist_to_segment_3d(verts_xyz, np.array([0.038, -0.016, 0.095]), np.array([0.030, -0.048, 0.036]))
    d_armR, _ = dist_to_segment_3d(verts_xyz, np.array([-0.038, -0.016, 0.095]), np.array([-0.030, -0.048, 0.036]))
    w_armL = 0.90 * (1.0 - smoothstep(0.011, 0.022, d_armL)) * smoothstep(-0.010, -0.028, y)
    w_armR = 0.90 * (1.0 - smoothstep(0.011, 0.022, d_armR)) * smoothstep(-0.010, -0.028, y)
    w_earL = smoothstep(0.156, 0.163, z) * (1.0 - smoothstep(0.008, 0.015, np.sqrt((x - 0.025) ** 2 + (y + 0.014) ** 2)))
    w_earR = smoothstep(0.156, 0.163, z) * (1.0 - smoothstep(0.008, 0.015, np.sqrt((x + 0.025) ** 2 + (y + 0.014) ** 2)))

    limb = np.clip(w_armL + w_armR + w_earL + w_earR, 0.0, 1.0)
    rem = 1.0 - limb
    t_head = smoothstep(0.112, 0.128, z)
    t_chest = smoothstep(0.055, 0.078, z) * (1.0 - t_head)
    t_pelvis = np.maximum(0.0, 1.0 - t_head - t_chest)

    assign_normalized_weights(obj, len(verts_xyz), {
        "pelvis": rem * t_pelvis,
        "chest": rem * t_chest,
        "head": rem * t_head + (tags == 1).astype(np.float32),
        "arm.L": w_armL,
        "arm.R": w_armR,
        "ear.L": w_earL,
        "ear.R": w_earR,
    })
    bind_mesh_to_rig(obj, rig, subsurf_levels=1)

    add_hair_system(
        obj, name="PS_BigCapyFur", vg_density="VG_BigCapyFur",
        material_slot_1based=1, count=1400, hair_length=0.0048,
        radius_scale=0.00016, kink='NO', kink_amplitude=0.0,
        kink_frequency=1.0, roughness_random=0.0012,
        child_nbr=4, rendered_child_count=8, display_percentage=100, tip_radius=0.22, hair_step=3
    )
    return rig, obj

# ==============================================================================================
# Photo-real capybaras.  Facing -Y, origin on the ground under the body.
# poses: 'stand' | 'sit' (dog-sit) | 'loaf' (resting on the belly, head up) | 'bath' (sitting in water, head up)
# Geometry: assets/capy_shape.py (anatomical signed-distance shapes measured from photos -> surface-nets mesh).
# Fur: one particle system of coarse guard hair that LIES along the body (the 'FurFlow' UV map carries the groomed
# direction, see _capy_template), dark roots -> golden tips, over a dark under-coat shader; whiskers on the muzzle.
# Parents are moderate, interpolated children fill in: cheap in EEVEE (a few seconds per frame for several animals).
# ==============================================================================================
# (under-coat dark, mid, golden tip) per tone, sRGB
_TONES = [((0.20, 0.095, 0.040), (0.62, 0.34, 0.13), (0.86, 0.58, 0.27)),
          ((0.23, 0.115, 0.050), (0.62, 0.35, 0.15), (0.84, 0.57, 0.27)),
          ((0.17, 0.080, 0.035), (0.50, 0.26, 0.10), (0.72, 0.45, 0.19)),
          ((0.24, 0.135, 0.070), (0.62, 0.38, 0.19), (0.85, 0.63, 0.36))]
# warmer / browner, like the reference photos (rusty red-brown, not yellow)
_TONES = [(d, (m[0] * 0.92, m[1] * 0.84, m[2] * 0.78), (tp[0] * 0.94, tp[1] * 0.85, tp[2] * 0.78)) for d, m, tp in _TONES]
# Part of the names of the coat materials / node group: raise it with every change of the coat.  Materials are looked up by name, and an
# update_scenes.py run kept the outdated coat of the .blend (a coarse noise under shells of another pattern) for that reason.
COAT_V = "v3"
_GEOM = {}
import os as _os
FUR_LEN_MM = float(_os.environ.get('CAPY_FUR_LEN', '12'))      # guard-hair length on the body (model mm)
FUR_LIFT_DEG = float(_os.environ.get('CAPY_FUR_LIFT', '4'))
FUR_ROOT_R = float(_os.environ.get('CAPY_FUR_R', '0.00005'))
SHELLS = _os.environ.get('CAPY_SHELLS', '1') == '1'
PARTICLE_COAT = _os.environ.get('CAPY_PARTICLE_COAT', '0') == '1'
# fur shells / whiskers are RENDER-only by default (the viewport keeps the shader coat and plays at full speed);
# set CAPY_VIEWPORT_FUR=1 before running update_scenes.py to see them in the viewport too (slow: ~1 fps)
VIEWPORT_FUR = _os.environ.get('CAPY_VIEWPORT_FUR', '0') == '1'


def _geom(pose):
    g = _GEOM.get(pose)
    if g is None:
        from assets import capy_shape
        g = capy_shape.build_geometry(pose)
        _GEOM[pose] = g
    return g


def _math(N, L, op, a, b=None, clamp=False):
    n = N.new('ShaderNodeMath')
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = float(v)
        else:
            L.new(v, n.inputs[i])
    return n.outputs[0]


def _mix(N, L, a, b, fac):
    mx = N.new('ShaderNodeMix')
    mx.data_type = 'RGBA'
    for sock, v in ((mx.inputs['Factor'], fac), (mx.inputs['A'], a), (mx.inputs['B'], b)):
        if isinstance(v, (tuple, list)):
            sock.default_value = v
        elif isinstance(v, (int, float)):
            sock.default_value = float(v)
        else:
            L.new(v, sock)
    return mx.outputs['Result']


def _attr_vec(N, name):
    a = N.new('ShaderNodeAttribute')
    a.attribute_type = 'GEOMETRY'
    a.attribute_name = name
    return a.outputs['Vector']


def _fur_pattern(N, L):
    """Procedural hair pattern shared by the coat and the shells: single hairs / locks / tufts / patches (fractal noises
    stretched along the hair direction: along the back, swept down on flanks and rump, down on the legs).
    The pattern is anchored to the skin: it reads the REST position / normal stored in the mesh (build_capy_mesh).  Texture
    coordinates 'Object' / 'Normal' are those of the deformed body: the coat swam over it with every step, breath and head turn."""
    rest_p, rest_n = _attr_vec(N, 'RestPos'), _attr_vec(N, 'RestNrm')
    fa = N.new('ShaderNodeAttribute')
    fa.attribute_type = 'GEOMETRY'
    fa.attribute_name = 'Flow'
    leg_w = fa.outputs['Alpha']                                    # 1 on the legs (hair runs down)
    nrm = N.new('ShaderNodeSeparateXYZ')
    L.new(rest_n, nrm.inputs['Vector'])
    flank_w = ramp_f(N, L, _math(N, L, 'ABSOLUTE', nrm.outputs['X']), 0.30, 0.80)   # flanks / rump: hair sweeps down

    def oriented(scale, detail, k, tilt_deg=0.0, axis='Y'):
        """noise whose features are k times longer along the streak axis (rotated by tilt about X first)"""
        src = rest_p
        if tilt_deg:
            r = N.new('ShaderNodeMapping')
            r.inputs['Rotation'].default_value = (math.radians(tilt_deg), 0.0, 0.0)
            L.new(src, r.inputs['Vector'])
            src = r.outputs['Vector']
        mp = N.new('ShaderNodeMapping')
        sc = [scale, scale, scale]
        sc[{'X': 0, 'Y': 1, 'Z': 2}[axis]] = scale / k
        mp.inputs['Scale'].default_value = tuple(sc)
        L.new(src, mp.inputs['Vector'])
        nz = N.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 1.0
        nz.inputs['Detail'].default_value = detail
        nz.inputs['Roughness'].default_value = 0.6
        L.new(mp.outputs['Vector'], nz.inputs['Vector'])
        return nz.outputs['Fac']

    def fur_noise(scale, detail, k):
        back = oriented(scale, detail, k)                           # along the back (head -> tail)
        flank = oriented(scale, detail, k, tilt_deg=38.0)           # sweeping back and down
        leg = oriented(scale, detail, k, axis='Z')                  # down the legs
        return _mix(N, L, _mix(N, L, back, flank, flank_w), leg, leg_w)

    def noise(vec, scale, detail, rough=0.6):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (scale, scale, scale)
        L.new(vec, mp.inputs['Vector'])
        nz = N.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 1.0
        nz.inputs['Detail'].default_value = detail
        nz.inputs['Roughness'].default_value = rough
        L.new(mp.outputs['Vector'], nz.inputs['Vector'])
        return nz.outputs['Fac']

    def ramp(fac, a, b, pa=0.0, pb=1.0):
        r = N.new('ShaderNodeValToRGB')
        r.color_ramp.elements[0].position, r.color_ramp.elements[0].color = pa, a
        r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = pb, b
        L.new(fac, r.inputs['Fac'])
        return r.outputs['Color']

    hair = fur_noise(4500.0, 0.0, 22.0)            # single hairs: thin needles along the flow
    hair2 = fur_noise(1700.0, 1.0, 12.0)           # thicker locks
    clump = fur_noise(420.0, 2.0, 6.0)             # tufts
    patch = noise(rest_p, 55.0, 3.0)  # big irregular patches (sun-bleached / darker)
    hs = ramp(hair, (0, 0, 0, 1), (1, 1, 1, 1), 0.25, 0.75)           # sharpen the hairs
    h_val = _math(N, L, 'ADD', _math(N, L, 'MULTIPLY', hs, 0.5), _math(N, L, 'MULTIPLY', hair2, 0.5))
    return ramp, noise, hair, hair2, clump, patch, h_val, hs


def ramp_f(N, L, fac, a, b):
    """clamped smoothstep-like 0..1 ramp of a float socket between a and b"""
    r = N.new('ShaderNodeMapRange')
    r.clamp = True
    r.interpolation_type = 'SMOOTHSTEP'
    r.inputs['From Min'].default_value = a
    r.inputs['From Max'].default_value = b
    L.new(fac, r.inputs['Value'])
    return r.outputs['Result']


def _cute_fur_material(tone):
    """The whole coat as a shader (no hair particles): streaks of coarse guard hair STRETCHED ALONG THE GROOMED
    DIRECTION (attribute 'Flow'), three scales (single hairs, clumps, patches), bump relief, dark under-coat showing
    between the clumps, sun-bleached golden tips on the up-facing parts, rusty red-brown flanks, backlit sheen.
    Zone colours (dark muzzle / feet / ears, buff underside, black nostrils and eyelids) as before."""
    name = f"Mat_RealCapy_Fur_{COAT_V}_{tone % len(_TONES)}"
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    dark, mid, tip = _TONES[tone % len(_TONES)]
    m = bpy.data.materials.new(name)
    nt = get_mat_tree(m)
    N, L = nt.nodes, nt.links
    N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')

    def vmath(op, a, b=None, c=None):
        n = N.new('ShaderNodeVectorMath')
        n.operation = op
        for k, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[k].default_value = (v, v, v) if k < 2 or op == 'SCALE' else v
            else:
                L.new(v, n.inputs[k])
        return n

    ramp, noise, hair, hair2, clump, patch, h_val, hs = _fur_pattern(N, L)
    # relief: hairs + locks + tufts
    height = _math(N, L, 'ADD', _math(N, L, 'ADD', _math(N, L, 'MULTIPLY', h_val, 0.55), _math(N, L, 'MULTIPLY', clump, 0.35)),
                   _math(N, L, 'MULTIPLY', patch, 0.1))
    # colour: under-coat between hairs -> rusty mid -> golden tip; bleached where it faces the sky
    d_, m_, t_ = srgb_to_linear(dark), srgb_to_linear(mid), srgb_to_linear(tip)
    gb0 = _math(N, L, 'ADD', _math(N, L, 'MULTIPLY', h_val, 0.65), _math(N, L, 'MULTIPLY', clump, 0.35))
    gb = _math(N, L, 'ADD', _math(N, L, 'MULTIPLY', gb0, 0.8), 0.1)           # compressed: fine, not blotchy
    r1 = N.new('ShaderNodeValToRGB')
    el = r1.color_ramp.elements
    el[0].position, el[0].color = 0.22, tuple(a_ + (b_ - a_) * 0.40 for a_, b_ in zip(d_, m_))     # (soft contrast: no dark speckles on the face)
    el[1].position, el[1].color = 0.78, t_
    e2 = el.new(0.46)
    e2.color = m_
    L.new(gb, r1.inputs['Fac'])
    col = r1.outputs['Color']
    sep_n = N.new('ShaderNodeSeparateXYZ')
    L.new(_attr_vec(N, 'RestNrm'), sep_n.inputs['Vector'])       # (rest pose: the bleached parts stay where they are when it moves)
    up = ramp(sep_n.outputs['Z'], (0, 0, 0, 1), (1, 1, 1, 1), 0.15, 0.95)       # 0 sideways .. 1 up
    bleach = _math(N, L, 'MULTIPLY', up,
                   ramp(patch, (0.25, 0.25, 0.25, 1), (1, 1, 1, 1), 0.25, 0.75))
    bleach = _math(N, L, 'MULTIPLY', bleach, 0.4)
    col = _mix(N, L, col, srgb_to_linear((min(1, tip[0] * 1.08 + 0.04), min(1, tip[1] * 1.12 + 0.07), min(1, tip[2] * 1.15 + 0.08))),
               _math(N, L, 'MULTIPLY', bleach, _math(N, L, 'ADD', 0.35, _math(N, L, 'MULTIPLY', gb, 0.65))))
    attr = N.new('ShaderNodeAttribute')
    attr.attribute_type = 'GEOMETRY'
    attr.attribute_name = 'Zone'
    sep = N.new('ShaderNodeSeparateColor')
    L.new(attr.outputs['Color'], sep.inputs['Color'])
    col = _mix(N, L, col, srgb_to_linear((0.60, 0.40, 0.22)), _math(N, L, 'MULTIPLY', sep.outputs['Green'], 0.45))      # buff underside
    col = _mix(N, L, col, srgb_to_linear((0.17, 0.08, 0.035)), _math(N, L, 'MULTIPLY', sep.outputs['Blue'], 0.30))      # dorsal darker roots
    skin = N.new('ShaderNodeValToRGB')
    skin.color_ramp.elements[0].position, skin.color_ramp.elements[0].color = 0.25, srgb_to_linear((0.13, 0.095, 0.075))
    skin.color_ramp.elements[1].position, skin.color_ramp.elements[1].color = 0.75, srgb_to_linear((0.22, 0.15, 0.11))
    L.new(hair, skin.inputs['Fac'])
    col = _mix(N, L, col, skin.outputs['Color'], sep.outputs['Red'])
    col = _mix(N, L, col, srgb_to_linear((0.012, 0.010, 0.010)), attr.outputs['Alpha'])
    L.new(col, bsdf.inputs['Base Color'])
    bump = N.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.7
    bump.inputs['Distance'].default_value = 0.0004
    L.new(_math(N, L, 'MULTIPLY', height, _math(N, L, 'SUBTRACT', 1.0, _math(N, L, 'MULTIPLY', sep.outputs['Red'], 0.6))),
          bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    L.new(_math(N, L, 'SUBTRACT', 0.62, _math(N, L, 'MULTIPLY', attr.outputs['Alpha'], 0.3)), bsdf.inputs['Roughness'])
    set_bsdf(bsdf, 'Specular IOR Level', 0.3)
    L.new(_math(N, L, 'MULTIPLY', _math(N, L, 'SUBTRACT', 1.0, sep.outputs['Red']), 0.35), bsdf.inputs['Sheen Weight'])
    set_bsdf(bsdf, 'Sheen Roughness', 0.35)
    set_bsdf(bsdf, 'Sheen Tint', srgb_to_linear((1.0, 0.80, 0.52)))
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    m.use_fake_user = True
    return m


N_SHELLS = 4
SHELL_MM = (0.8, 1.6, 2.5, 3.5)               # offset of the fuzz layers above the skin (model mm)


def _shell_material(tone, k):
    """Fuzz layer k (1..N_SHELLS): hairs of the coat pattern, dithered-transparent; the higher the layer the fewer,
    thinner hairs reach it (-> a soft fur silhouette and depth with no hair particles).  Cheap: no simulation."""
    name = f"Mat_RealCapy_Shell_{COAT_V}_{tone % len(_TONES)}_{k}"
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    dark, mid, tip = _TONES[tone % len(_TONES)]
    m = bpy.data.materials.new(name)
    nt = get_mat_tree(m)
    N, L = nt.nodes, nt.links
    N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    ramp, noise, hair, hair2, clump, patch, h_val, hs = _fur_pattern(N, L)
    u = k / float(N_SHELLS + 1)                                   # 0 .. 1 up the hair
    attr = N.new('ShaderNodeAttribute')
    attr.attribute_type = 'GEOMETRY'
    attr.attribute_name = 'Zone'
    sep = N.new('ShaderNodeSeparateColor')
    L.new(attr.outputs['Color'], sep.inputs['Color'])
    # which hairs get this far: the long ones (random locks), fewer and fewer up the layers
    reach = _math(N, L, 'ADD', _math(N, L, 'MULTIPLY', h_val, 0.55), _math(N, L, 'MULTIPLY', clump, 0.45))
    thr = 0.30 + 0.42 * u
    sharp = ramp_f(N, L, reach, thr, thr + 0.14)
    bare = _math(N, L, 'SUBTRACT', 1.0, ramp_f(N, L, sep.outputs['Red'], 0.55, 0.85))         # no fuzz on bare skin / ears
    L.new(_math(N, L, 'MULTIPLY', _math(N, L, 'MULTIPLY', sharp, bare), 0.95), bsdf.inputs['Alpha'])
    d_, m_, t_ = srgb_to_linear(dark), srgb_to_linear(mid), srgb_to_linear(tip)
    c = _mix(N, L, m_, t_, _math(N, L, 'ADD', u * 0.30, _math(N, L, 'MULTIPLY', h_val, 0.25)))     # sun-bleached tips
    c = _mix(N, L, c, d_, _math(N, L, 'MULTIPLY', ramp_f(N, L, patch, 0.50, 0.80), 0.20))         # darker patches
    # the fuzz takes the tone of the skin below it (dark muzzle, feet): bright hairs over dark skin read as speckles
    c = _mix(N, L, c, srgb_to_linear((0.22, 0.14, 0.09)), _math(N, L, 'MULTIPLY', sep.outputs['Red'], 0.92))
    L.new(c, bsdf.inputs['Base Color'])
    set_bsdf(bsdf, 'Roughness', 0.55)
    set_bsdf(bsdf, 'Specular IOR Level', 0.3)
    set_bsdf(bsdf, 'Sheen Weight', 0.35)
    set_bsdf(bsdf, 'Sheen Roughness', 0.35)
    set_bsdf(bsdf, 'Sheen Tint', srgb_to_linear((1.0, 0.70, 0.40)))
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    try:
        m.surface_render_method = 'DITHERED'
    except Exception:
        pass
    m.use_fake_user = True
    return m


def _shell_nodes(S):
    """Geometry Nodes: the body (material 0) copied N_SHELLS times, pushed out along the normals, one material each."""
    name = f"CapyFurShells_{COAT_V}_{S * 1e6:.0f}"
    g = bpy.data.node_groups.get(name)
    if g is not None:
        return g
    g = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    g.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    g.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = g.nodes, g.links
    gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
    join = N.new('GeometryNodeJoinGeometry')
    L.new(gi.outputs[0], join.inputs[0])
    mi = N.new('GeometryNodeInputMaterialIndex')
    not_body = N.new('ShaderNodeMath')
    not_body.operation = 'GREATER_THAN'
    not_body.inputs[1].default_value = 0.5
    L.new(mi.outputs[0], not_body.inputs[0])
    normal = N.new('GeometryNodeInputNormal')
    slen = N.new('GeometryNodeInputNamedAttribute')
    slen.data_type = 'FLOAT'
    slen.inputs['Name'].default_value = 'ShellLen'
    for k in range(1, N_SHELLS + 1):
        dele = N.new('GeometryNodeDeleteGeometry')                 # keep only the fur skin (not the eyes)
        dele.domain = 'FACE'
        L.new(gi.outputs[0], dele.inputs['Geometry'])
        L.new(not_body.outputs[0], dele.inputs['Selection'])
        sc = N.new('ShaderNodeVectorMath')
        sc.operation = 'SCALE'
        L.new(normal.outputs[0], sc.inputs[0])
        mul = N.new('ShaderNodeMath')
        mul.operation = 'MULTIPLY'
        L.new(slen.outputs[0], mul.inputs[0])
        mul.inputs[1].default_value = SHELL_MM[k - 1] * S
        L.new(mul.outputs[0], sc.inputs['Scale'])
        sp = N.new('GeometryNodeSetPosition')
        L.new(dele.outputs[0], sp.inputs['Geometry'])
        L.new(sc.outputs[0], sp.inputs['Offset'])
        sm = N.new('GeometryNodeSetMaterialIndex')
        L.new(sp.outputs[0], sm.inputs['Geometry'])
        sm.inputs['Material Index'].default_value = 3 + k           # slots 4.. (after fur, eye, hair, whisker)
        L.new(sm.outputs[0], join.inputs[0])
    L.new(join.outputs[0], go.inputs[0])
    return g


def _hair_material(tone):
    """Guard hairs: dark root -> warm brown -> golden tip (banded agouti hair), per-strand brightness variation."""
    name = f"Mat_RealCapy_Hair_{tone % len(_TONES)}"
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    dark, mid, tip = _TONES[tone % len(_TONES)]
    m = bpy.data.materials.new(name)
    nt = get_mat_tree(m)
    N, L = nt.nodes, nt.links
    N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    hi = N.new('ShaderNodeHairInfo')
    ramp = N.new('ShaderNodeValToRGB')
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, srgb_to_linear(dark)
    el[1].position, el[1].color = 1.0, srgb_to_linear(tip)
    e2 = el.new(0.55)
    e2.color = srgb_to_linear(mid)
    L.new(hi.outputs['Intercept'], ramp.inputs['Fac'])
    # per strand: brightness 0.7 .. 1.25
    br = _math(N, L, 'MULTIPLY_ADD', _math(N, L, 'POWER', hi.outputs['Random'], 1.6), 0.85)
    br.node.inputs[2].default_value = 0.50
    hsv = N.new('ShaderNodeHueSaturation')
    L.new(ramp.outputs['Color'], hsv.inputs['Color'])
    L.new(br, hsv.inputs['Value'])
    L.new(hsv.outputs['Color'], bsdf.inputs['Base Color'])
    set_bsdf(bsdf, 'Roughness', 0.42)
    set_bsdf(bsdf, 'Specular IOR Level', 0.45)
    set_bsdf(bsdf, 'Coat Weight', 0.0)
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    m.use_fake_user = True
    return m


def _whisker_material():
    m = bpy.data.materials.get("Mat_RealCapy_Whisker")
    if m is None:
        m = bpy.data.materials.new("Mat_RealCapy_Whisker")
        nt = get_mat_tree(m)
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        b = nt.nodes.new('ShaderNodeBsdfPrincipled')
        b.inputs['Base Color'].default_value = (0.004, 0.003, 0.0025, 1.0)
        set_bsdf(b, 'Roughness', 0.3)
        nt.links.new(b.outputs['BSDF'], out.inputs['Surface'])
        m.use_fake_user = True
    return m


def _eye_material():
    m = bpy.data.materials.get("Mat_RealCapy_Eye4")
    if m is None:
        m = bpy.data.materials.new("Mat_RealCapy_Eye4")
        nt = get_mat_tree(m)
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        b = nt.nodes.new('ShaderNodeBsdfPrincipled')
        b.inputs['Base Color'].default_value = (0.018, 0.008, 0.003, 1.0)     # very dark brown
        set_bsdf(b, 'Roughness', 0.22)
        set_bsdf(b, 'Specular IOR Level', 0.5)
        nt.links.new(b.outputs['BSDF'], out.inputs['Surface'])
        m.use_fake_user = True
    return m


_CAPY_TEMPLATES = {}
SLOT_FUR, SLOT_EYE, SLOT_HAIR, SLOT_WHISKER = 0, 1, 2, 3


def _capy_template(pose, tone):
    """Mesh is built once per (pose, tone) and shared by all instances."""
    from assets import capy_shape as cs
    key = (pose, tone % len(_TONES))
    if key in _CAPY_TEMPLATES:
        return _CAPY_TEMPLATES[key]
    g = _geom(pose)
    mesh, n_body = build_capy_mesh(g, cs.SCALE, f"CapyReal_{pose}_{key[1]}_Mesh", key[1])
    tpl = {"mesh": mesh, "n_body": n_body, "n": len(mesh.vertices), "pose": pose}
    _CAPY_TEMPLATES[key] = tpl
    return tpl


def add_rest_attributes(mesh):
    """rest position / normal per vertex: the coordinates of the coat pattern (they do not change when the rig deforms the mesh)"""
    n = len(mesh.vertices)
    for name, src in (("RestPos", mesh.vertices), ("RestNrm", mesh.vertex_normals)):
        buf = np.empty(n * 3, np.float32)
        src.foreach_get('co' if name == "RestPos" else 'vector', buf)
        at = mesh.attributes.get(name) or mesh.attributes.new(name, 'FLOAT_VECTOR', 'POINT')
        at.data.foreach_set('vector', buf)


def build_capy_mesh(g, S, mesh_name, tone):
    """Body (zone colours + 'FurFlow' UV) + almond eyes, from capy_shape geometry `g` at S metres per model mm.
    Returns (mesh, n_body_verts); the eye vertices follow the body ones."""
    verts = g["verts"] * S
    bm = bmesh.new()
    zl = bm.verts.layers.float_color.new("Zone")
    fl = bm.verts.layers.float_color.new("Flow")
    sl = bm.verts.layers.float.new("ShellLen")
    bv = [bm.verts.new(tuple(map(float, v))) for v in verts]
    legs = np.clip(np.maximum.reduce(list(g["limbs"].values())), 0.0, 1.0)       # Flow.alpha: legs (hair runs down)
    # fuzz length: longest on the back / rump (the wispy halo of the photos), short on the face, ears and legs
    th = np.clip(g["t_head"], 0.0, 1.0)
    shell_len = np.clip((0.55 + 0.55 * g["zones"][:, 2]) * (1.0 - 0.55 * th) * (1.0 - 0.5 * legs)
                        * (1.0 - 0.85 * g["zones"][:, 0]) * (1.0 - 0.9 * g["zones"][:, 3]), 0.05, 1.2)
    for v, z, lg, s_ in zip(bv, g["zones"], legs, shell_len):
        v[zl] = tuple(map(float, z))
        v[fl] = (0.5, 0.5, 0.5, float(lg))
        v[sl] = float(s_)
    for q in g["quads"]:
        try:
            bm.faces.new([bv[int(i)] for i in q])
        except ValueError:
            pass
    bm.verts.index_update()
    bm.normal_update()
    # 'FurFlow' UV map: on every face -V points along the groomed hair direction.  Particle hair with a
    # tangent velocity (tangent_phase 0 -> -V tangent) then lies along the coat everywhere, from one system.
    uvl = bm.loops.layers.uv.new("FurFlow")
    flow = g["flow"]
    for f in bm.faces:
        f.material_index = SLOT_FUR
        ids = [v.index for v in f.verts]
        fd = flow[ids].mean(0)
        nn = np.array(f.normal[:], np.float32)
        fd = fd - (fd @ nn) * nn
        fd /= (np.linalg.norm(fd) + 1e-9)
        bd = np.cross(nn, fd)
        c = np.array(f.calc_center_median()[:], np.float32)
        for lp in f.loops:
            dp = np.array(lp.vert.co[:], np.float32) - c
            lp[uvl].uv = (float(dp @ bd) * 200.0 + 0.5, float(-(dp @ fd)) * 200.0 + 0.5)
    n_body = len(bv)
    # almond eyes (glossy, set into the dark eyelid ring of the zone map)
    R = g["shape"].head.R
    for ep in g["eyes"]:
        ret = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1.0)
        for v in ret["verts"]:
            loc = np.array([v.co.x * 0.8, v.co.y * 2.1, v.co.z * 0.65], np.float32) @ R.T * g["shape"].head.s
            v.co = Vector(((ep + loc) * S).tolist())
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.material_index = SLOT_EYE
    mesh = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    mesh.update()
    add_rest_attributes(mesh)
    mesh.materials.append(_cute_fur_material(tone))
    mesh.materials.append(_eye_material())
    mesh.materials.append(_hair_material(tone))
    mesh.materials.append(_whisker_material())
    for k in range(1, N_SHELLS + 1):
        mesh.materials.append(_shell_material(tone, k))
    return mesh, n_body


def _add_weights(obj, groups, levels=16):
    """groups: {name: float array (n_verts)}.  Batches vertices by quantised weight (fast)."""
    for name, w in groups.items():
        vg = obj.vertex_groups.new(name=name)
        q = np.round(np.clip(w, 0.0, 1.0) * levels).astype(np.int32)
        for lv in range(1, levels + 1):
            idx = np.nonzero(q == lv)[0]
            if len(idx):
                vg.add(idx.tolist(), lv / levels, 'REPLACE')


def _hair_settings(name, n_parents, child, length, lift, mat_slot, clump=float(_os.environ.get('CAPY_CLUMP', '0.35')), rough=0.04, root_r=0.00007, tip=0.1,
                   direction=None):
    """Legacy particle hair.  'Advanced' hair: the strand vector is normal*normal_factor + tangent*tangent_factor
    (tangent = -V of the active UV map 'FurFlow' = the groomed direction) [+ object_align_factor], length = 4x it."""
    st = bpy.data.particles.get(name)
    if st is not None:
        return st
    st = bpy.data.particles.new(name)
    st.type = 'HAIR'
    st.use_advanced_hair = True
    st.emit_from = 'FACE'
    st.distribution = 'RAND'
    st.use_even_distribution = True
    st.count = int(max(1, n_parents))
    st.hair_step = 3
    st.render_step = 3
    st.display_step = 2
    st.use_modifier_stack = True
    k = length / 4.0
    st.normal_factor = k * math.sin(lift)
    if direction is None:
        st.tangent_factor = k * math.cos(lift)
        st.tangent_phase = 0.0
    else:
        st.object_align_factor = tuple(float(c) * k * math.cos(lift) for c in direction)
    st.factor_random = 0.0
    st.material = mat_slot + 1
    st.child_type = 'INTERPOLATED' if child > 0 else 'NONE'
    st.child_percent = max(1, min(child, 3))
    st.rendered_child_count = max(1, child)
    st.clump_factor = clump
    st.clump_shape = float(_os.environ.get('CAPY_CLSH', '0.3'))
    st.roughness_1 = rough * length
    st.roughness_1_size = 1.0
    st.roughness_endpoint = 0.015 * length
    st.roughness_2 = 0.03 * length
    st.roughness_2_size = 2.0
    st.roughness_2_threshold = 0.6
    st.roughness_end_shape = 1.0
    st.child_length = 1.0
    st.child_length_threshold = 0.3           # some children shorter -> uneven, natural coat
    st.root_radius = 1.0
    st.tip_radius = tip
    st.radius_scale = root_r
    st.shape = -0.15
    st.display_percentage = 100
    st.use_fake_user = True
    return st


def _add_groomed_fur(obj, g, pose, n_body, n_total, hair_count, child, length_scale=1.0, S=None, root_r=None):
    """Coat: one particle system whose strands follow the FurFlow UV tangent; length / density per vertex group.
    S: metres per model mm of the mesh (default: the NPC scale); root_r: strand root radius (default FUR_ROOT_R)."""
    S0 = __import__("assets.capy_shape", fromlist=["SCALE"]).SCALE
    S = S0 if S is None else S
    tag = "" if S == S0 else f"_s{S * 1e6:.0f}"
    root_r = FUR_ROOT_R if root_r is None else root_r
    sh = g["shape"]
    ql = sh.head.to_local(g["verts"])
    zr = g["zones"][:, 0]
    # longest guard hairs along the back (the fuzzy halo of the photos), shorter on flanks, short on head / legs
    legs = np.clip(np.maximum.reduce(list(g["limbs"].values())), 0.0, 1.0)
    lng = (np.clip(1.0 - 0.6 * zr, 0.25, 1.0) * (0.78 + 0.22 * g["zones"][:, 2])
           * np.where(g["t_head"] > 0.5, 0.55, 1.0) * (1.0 - 0.5 * legs))
    full = np.zeros(n_total, np.float32)
    full[:n_body] = lng
    dn = np.zeros(n_total, np.float32)
    dn[:n_body] = g["density"] * (1.0 - 0.55 * zr * (g["t_head"] > 0.5))      # short sparse hair on the dark muzzle
    if PARTICLE_COAT:          # (off: the coat is the shader of _cute_fur_material, no hair particles)
        _add_weights(obj, {"VG_FurLen": full, "VG_FurDens": dn}, levels=12)
        st = _hair_settings(f"PS_CapyFur_{hair_count}_{child}_{FUR_LEN_MM:g}_{FUR_LIFT_DEG:g}{tag}", hair_count, child,
                            FUR_LEN_MM * S * length_scale, math.radians(FUR_LIFT_DEG), SLOT_HAIR, root_r=root_r)
        mod = obj.modifiers.new(name="Fur", type='PARTICLE_SYSTEM')
        ps = mod.particle_system
        ps.settings = st
        ps.vertex_group_density = "VG_FurDens"
        ps.vertex_group_length = "VG_FurLen"
    # whiskers: a few long dark bristles on each side of the muzzle, sweeping out, back and down
    for s, nm in ((1, "L"), (-1, "R")):
        wm = np.zeros(n_total, np.float32)
        side = (ql[:, 0] * s > 4.0) & (ql[:, 1] < -14.0) & (ql[:, 1] > -24.0) & (ql[:, 2] > -10.0) & (ql[:, 2] < 0.0)
        if not side.any():
            continue
        wm[:n_body] = side.astype(np.float32)
        _add_weights(obj, {f"VG_Whisk{nm}": wm}, levels=2)
        dw = np.array([s * 0.75, 0.35, -0.25], np.float32) @ sh.head.R.T
        dw /= np.linalg.norm(dw)
        st = _hair_settings(f"PS_CapyWhisker_{pose}_{nm}{tag}", 9, 0, 9.0 * S, math.radians(5), SLOT_WHISKER,
                            clump=0.0, rough=0.06, root_r=root_r * 0.45, tip=0.05, direction=dw)
        mod = obj.modifiers.new(name=f"Whisk{nm}", type='PARTICLE_SYSTEM')
        mod.show_viewport = VIEWPORT_FUR          # hair particles on a skinned mesh = ~5 ms / capybara / frame in the viewport
        mod.particle_system.settings = st
        mod.particle_system.vertex_group_density = f"VG_Whisk{nm}"


def create_realistic_capybara(scene, col, name, location, rot_z=0.0, pose='loaf', scale=1.0, tone=0, hair=True,
                              hair_count=6000, child=6):
    """Photo-real capybara.  Returns (rig, mesh_obj).  Bones: root, body, head, ear.L/.R (+ unweighted arm.L/.R).
    hair_count = parent strands over the whole body; child = interpolated children per parent."""
    from assets import capy_shape as cs
    set_active_scene(scene)
    tpl = _capy_template(pose, tone)
    g = _geom(pose)
    S = cs.SCALE
    obj = bpy.data.objects.new(name + "_Mesh", tpl["mesh"])
    col.objects.link(obj)
    sh = g["shape"]
    pv = g["pivot"] * S
    hc = g["head_center"] * S
    ears = {}
    for sgn, nm in ((1, "ear.L"), (-1, "ear.R")):
        ears[nm] = sh.head.to_world(np.array([[sgn * cs.EAR_L[0], cs.EAR_L[1], cs.EAR_L[2] - 2.5]], np.float32))[0] * S

    def tup(v):
        return tuple(float(c) for c in v)
    bones = [
        {"name": "root", "head": (0.0, 0.0, 0.0), "tail": (0.0, -0.01, 0.0), "use_deform": False},
        {"name": "body", "head": (0.0, 0.016, 0.0), "tail": (0.0, 0.0, 0.03 if pose != 'sit' else 0.05), "parent": "root"},
        {"name": "head", "head": tup(pv), "tail": tup(hc), "parent": "body"},
        {"name": "ear.L", "head": tup(ears["ear.L"]), "tail": tup(ears["ear.L"] + np.array([0, 0, 0.008])), "parent": "head"},
        {"name": "ear.R", "head": tup(ears["ear.R"]), "tail": tup(ears["ear.R"] + np.array([0, 0, 0.008])), "parent": "head"},
        {"name": "arm.L", "head": (0.012, -0.012, 0.04), "tail": (0.012, -0.02, 0.004), "parent": "body", "use_deform": False},
        {"name": "arm.R", "head": (-0.012, -0.012, 0.04), "tail": (-0.012, -0.02, 0.004), "parent": "body", "use_deform": False},
    ]
    legs_rig = (pose == 'stand')            # the standing animal gets real leg bones (walk cycle): arm.L/R = forelegs,
    if legs_rig:                            # foot.L/R = hind legs, pivoting at the shoulder / hip
        bones = [bn for bn in bones if not bn["name"].startswith("arm.")]
        for nm, (a_, b_) in (("arm.L", sh.front_legs[0]), ("arm.R", sh.front_legs[1]),
                             ("foot.L", sh.hind_legs[0]), ("foot.R", sh.hind_legs[1])):
            bones.append({"name": nm, "head": tup(np.array(a_, np.float32) * S), "tail": tup(np.array(b_, np.float32) * S),
                          "parent": "body"})
    rig = create_armature(f"Rig_RealCapy_{name}", bones, location, col, scene=scene)
    rig.rotation_euler = (0.0, 0.0, rot_z)
    rig.scale = (scale, scale, scale)

    n, nb = tpl["n"], tpl["n_body"]
    t_head = np.ones(n, np.float32)                 # eyes (appended after the body) follow the head
    t_head[:nb] = g["t_head"]
    wl = np.zeros(n, np.float32)
    wr = np.zeros(n, np.float32)
    wl[:nb], wr[:nb] = g["ears"]["ear.L"], g["ears"]["ear.R"]
    ear = np.clip(wl + wr, 0.0, 1.0)
    head_w = t_head * (1.0 - ear)
    groups = {"head": head_w, "ear.L": wl, "ear.R": wr}
    used = head_w + wl + wr
    if legs_rig:
        for k, w in g["limbs"].items():
            full = np.zeros(n, np.float32)
            full[:nb] = np.clip(w, 0.0, 1.0) * (1.0 - np.clip(t_head[:nb], 0, 1))
            groups[k] = full
            used = used + full
    groups["body"] = np.clip(1.0 - used, 0.0, 1.0)
    _add_weights(obj, groups)
    bind_mesh_to_rig(obj, rig, subsurf_levels=0)
    if hair and hair_count > 0:
        _add_groomed_fur(obj, g, pose, nb, n, hair_count, child)
    if SHELLS:
        mod = obj.modifiers.new(name="FurShells", type='NODES')
        mod.node_group = _shell_nodes(S)
        mod.show_viewport = VIEWPORT_FUR          # 4 extra copies of the body (+5.4 M tris in scene 2) -> 1 fps in the viewport
    return rig, obj


def animate_realistic_capybara(rig, f0, f1, seed=0, step=12, look=0.35, breathe=True):
    """Calm life: breathing, slow head turns, ear flicks.  Low frequencies only (key spacing 0.5 s)."""
    import random
    from core.compat import kf_bone
    rnd = random.Random(seed)
    ph = rnd.uniform(0, 6.28)
    ph2 = rnd.uniform(0, 6.28)
    for f in range(int(f0), int(f1) + 1, step):
        sec = f / 24.0
        kf_bone(rig, "head", f, rot=(0.05 * math.sin(sec * 0.7 + ph), 0.0, look * math.sin(sec * 0.35 + ph2)))
        flick = 0.20 * max(0.0, math.sin(sec * 0.9 + ph)) ** 6
        kf_bone(rig, "ear.L", f, rot=(0.0, flick, 0.0))
        kf_bone(rig, "ear.R", f, rot=(0.0, -flick, 0.0))
        if breathe:
            kf_bone(rig, "body", f, scale=(1.0, 1.0, 1.0 + 0.010 * math.sin(sec * 1.8 + ph)))


def stone_rise(x, y, bumps):
    """Height the body rides at (x, y) over flat stones given as (x, y, radius, top)."""
    rise = 0.0
    for bx, by, br, bh in bumps:
        dist = math.hypot(x - bx, y - by)
        if dist < br + 0.14:
            rise = max(rise, bh * min(1.0, (br + 0.14 - dist) / 0.14))
    return rise


def animate_realistic_walk(rig, pts, f0, f1, yaw_end, scale, ground_z=0.0, step=3, bumps=()):
    """Walk of a standing capybara (pose 'stand' = real leg bones) along the polyline pts (x, y), eased in / out,
    lateral-sequence gait: each foreleg follows the hind leg of its side by a quarter cycle; the legs' phase follows
    the DISTANCE walked (no sliding feet), small body bob, head nodding.  Ends standing still facing yaw_end."""
    from core.compat import kf_obj, kf_bone
    segs = [(pts[i], pts[i + 1], math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])) for i in range(len(pts) - 1)]
    L = sum(s[2] for s in segs)
    cycle = 56.0 * 0.6e-3 * scale                     # distance per full gait cycle (m)
    yaw_prev = None
    for f in list(range(int(f0), int(f1), step)) + [int(f1)]:
        u = (f - f0) / float(f1 - f0)
        e = u * u * (3 - 2 * u)
        d = e * L
        acc = 0.0
        pos, hd = pts[-1], 0.0
        for a, b, ln in segs:
            if d <= acc + ln or (a, b, ln) == segs[-1]:
                s = min(1.0, max(0.0, (d - acc) / max(ln, 1e-6)))
                pos = (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
                hd = math.atan2(b[0] - a[0], -(b[1] - a[1]))
                break
            acc += ln
        if yaw_prev is not None:
            while hd - yaw_prev > math.pi:
                hd -= 2 * math.pi
            while hd - yaw_prev < -math.pi:
                hd += 2 * math.pi
        if u > 0.92:                                   # turn to the final heading while stopping
            w = (u - 0.92) / 0.08
            hd = hd + (((yaw_end - hd + math.pi) % (2 * math.pi)) - math.pi) * w
        yaw_prev = hd
        moving = 0.0 < u < 1.0
        speed = 6.0 * u * (1 - u) * 1.0 if moving else 0.0      # 0 .. 1.5 (smoothstep derivative)
        env = min(1.0, speed * 1.6)
        ph = 2 * math.pi * d / cycle
        a_leg = 0.38 * env
        bump = stone_rise(pos[0], pos[1], bumps)
        kf_obj(rig, f, loc=(pos[0], pos[1], ground_z + bump + 0.0008 * scale * abs(math.sin(ph)) * env),
               rot=(0.0, 0.025 * math.sin(ph) * env, hd))
        kf_bone(rig, "foot.L", f, rot=(a_leg * math.sin(ph), 0.0, 0.0))
        kf_bone(rig, "foot.R", f, rot=(-a_leg * math.sin(ph), 0.0, 0.0))
        kf_bone(rig, "arm.L", f, rot=(a_leg * math.sin(ph - math.pi / 2), 0.0, 0.0))
        kf_bone(rig, "arm.R", f, rot=(-a_leg * math.sin(ph - math.pi / 2), 0.0, 0.0))
        kf_bone(rig, "head", f, rot=(-0.05 * math.sin(2 * ph + 0.8) * env, 0.0, 0.0))
        kf_bone(rig, "body", f, rot=(0.012 * math.sin(2 * ph) * env, 0.0, 0.0))
        kf_bone(rig, "ear.L", f, rot=(0.0, 0.10 * math.sin(2 * ph) * env, 0.0))
        kf_bone(rig, "ear.R", f, rot=(0.0, -0.10 * math.sin(2 * ph) * env, 0.0))


def animate_bather_idle(rig, f0, f1, kind=0, seed=0, step=8):
    """Idle in the water, five characters: 0 looks around, 1 dozes (head sinks, slow breathing), 2 sniffs the air,
    3 flicks its ears, 4 watches one point and sometimes shakes its head."""
    import random
    from core.compat import kf_bone
    rnd = random.Random(seed * 17 + kind)
    ph = [rnd.uniform(0, 6.28) for _ in range(4)]
    for f in range(int(f0), int(f1) + 1, step):
        s = f / 24.0
        pitch = yaw = 0.0
        flick = 0.0
        breath = 0.010
        if kind == 0:
            yaw = 0.55 * math.sin(s * 0.33 + ph[0]) + 0.15 * math.sin(s * 1.1 + ph[1])
            pitch = 0.05 * math.sin(s * 0.5 + ph[2])
            flick = 0.12 * max(0.0, math.sin(s * 0.7 + ph[3])) ** 8
        elif kind == 1:                              # doze: head slowly sinks, then jerks up a little
            cyc = (s * 0.11 + ph[0]) % 1.0
            sink = cyc / 0.8 if cyc < 0.8 else 1.0 - (cyc - 0.8) / 0.2
            pitch = 0.30 * sink * sink
            yaw = 0.05 * math.sin(s * 0.3 + ph[1])
            breath = 0.016
        elif kind == 2:                              # sniffing: head up, little pulses
            burst = max(0.0, math.sin(s * 0.45 + ph[0])) ** 2
            pitch = -0.20 * burst + 0.04 * math.sin(s * 5.0) * burst
            yaw = 0.18 * math.sin(s * 0.5 + ph[1])
            flick = 0.08 * burst
        elif kind == 3:                              # ears
            pitch = 0.04 * math.sin(s * 0.6 + ph[0])
            yaw = 0.10 * math.sin(s * 0.25 + ph[1])
            flick = 0.30 * max(0.0, math.sin(s * 1.6 + ph[2])) ** 4
        else:                                        # watches, occasionally shakes the head
            shake = max(0.0, math.sin(s * 0.28 + ph[0]) - 0.92) * 12.0
            yaw = 0.35 * math.sin(s * 0.18 + ph[1]) + 0.35 * shake * math.sin(s * 5.5)
            pitch = 0.03 * math.sin(s * 0.4 + ph[2])
            flick = 0.15 * shake
        kf_bone(rig, "head", f, rot=(pitch, 0.0, yaw))
        kf_bone(rig, "ear.L", f, rot=(0.0, flick, 0.0))
        kf_bone(rig, "ear.R", f, rot=(0.0, -flick, 0.0))
        kf_bone(rig, "body", f, scale=(1.0, 1.0, 1.0 + breath * math.sin(s * 1.8 + ph[3])))


def head_crown(pose, back=3.0):
    """Top of the head (rig space, metres, for scale 1) and its up direction: where a hat / yuzu / towel rests."""
    from assets import capy_shape as cs
    sh = _geom(pose)["shape"]
    up = (sh.head.to_world(np.array([[0, 0, 1.0]], np.float32)) - sh.head.o)[0]
    up = up / np.linalg.norm(up)
    p = sh.head.to_world(np.array([[0, -back, 40.0]], np.float32))
    for _ in range(800):
        if sh.d_all(p)[0] <= 0:
            break
        p = p - up * 0.1
    return (p[0] * cs.SCALE), up
