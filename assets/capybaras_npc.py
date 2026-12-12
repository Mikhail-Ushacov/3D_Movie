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
# Realistic, cute, furry capybaras (every capybara except the plush hero).  Facing -Y, origin under the body.
# poses: 'loaf' (lying / bathing)  |  'sit' (dog-sit, forelegs straight)  |  'stand'
# ==============================================================================================
def _capy_sdf_pose(pts, pose):
    def E(c, r):
        return _sd_ellip(pts, np.array(c, dtype=np.float32), np.array(r, dtype=np.float32))

    def C(a, b, r):
        return _sd_cap(pts, np.array(a, dtype=np.float32), np.array(b, dtype=np.float32), r)
    if pose == 'sit':
        body = _smin(E((0, 0.012, 0.032), (0.0205, 0.023, 0.030)), E((0, 0.018, 0.016), (0.0225, 0.026, 0.017)), 0.012)
        hy, hz = -0.012, 0.060
        for sx in (-1, 1):
            body = _smin(body, E((sx * 0.0200, 0.018, 0.0140), (0.0105, 0.021, 0.0140)), 0.006)
            body = _smin(body, C((sx * 0.0135, -0.004, 0.040), (sx * 0.0135, -0.013, 0.0035), 0.0052), 0.006)
            body = _smin(body, E((sx * 0.0135, -0.0145, 0.0035), (0.0056, 0.0085, 0.0036)), 0.003)
    elif pose == 'stand':
        body = _smin(E((0, 0.004, 0.030), (0.0215, 0.034, 0.0215)), E((0, 0.022, 0.030), (0.0235, 0.022, 0.0225)), 0.012)
        hy, hz = -0.034, 0.036
        for sx in (-1, 1):
            body = _smin(body, C((sx * 0.0135, -0.020, 0.026), (sx * 0.0135, -0.022, 0.0), 0.0055), 0.006)
            body = _smin(body, C((sx * 0.0155, 0.026, 0.028), (sx * 0.0160, 0.031, 0.0), 0.0068), 0.006)
    else:   # loaf
        body = _smin(E((0, 0.006, 0.0185), (0.0225, 0.036, 0.0185)), E((0, 0.022, 0.019), (0.024, 0.022, 0.019)), 0.012)
        hy, hz = -0.034, 0.0285
        for sx in (-1, 1):
            body = _smin(body, E((sx * 0.0120, -0.0300, 0.0045), (0.0046, 0.0100, 0.0046)), 0.004)
    cran = E((0, hy, hz), (0.0150, 0.0170, 0.0150))
    musz = C((0, hy - 0.006, hz - 0.0030), (0, hy - 0.018, hz - 0.0040), 0.0122)
    nose = E((0, hy - 0.0225, hz - 0.0040), (0.0098, 0.0078, 0.0105))
    head = _smin(_smin(cran, musz, 0.008), nose, 0.006)
    d = _smin(body, head, 0.011)
    for sx in (-1, 1):
        d = _smin(d, E((sx * 0.0108, hy + 0.0045, hz + 0.0150), (0.0038, 0.0030, 0.0048)), 0.0025)
    return _smax(d, -pts[:, 2] + 0.0006, 0.0025)


_CAPY_POSE = {
    #        init cube scale        offset                 head (y, z)     eye pos (x,y,z)             nostril y,z
    'sit':   ((0.040, 0.050, 0.046), (0.0, 0.004, 0.040), (-0.012, 0.060), (0.0095, -0.0240, 0.0640), (-0.0470, 0.0560)),
    'stand': ((0.040, 0.075, 0.034), (0.0, -0.004, 0.026), (-0.034, 0.036), (0.0095, -0.0460, 0.0415), (-0.0585, 0.0330)),
    'loaf':  ((0.040, 0.075, 0.030), (0.0, -0.004, 0.020), (-0.034, 0.0285), (0.0095, -0.0460, 0.0345), (-0.0585, 0.0255)),
}
_TONES = [((0.27, 0.165, 0.10), (0.50, 0.34, 0.21)), ((0.31, 0.20, 0.12), (0.56, 0.40, 0.26)),
          ((0.22, 0.14, 0.09), (0.42, 0.29, 0.18)), ((0.34, 0.23, 0.14), (0.60, 0.45, 0.30))]


def _cute_fur_material(tone):
    name = f"Mat_RealCapy_Fur_{tone % len(_TONES)}"
    m = bpy.data.materials.get(name)
    if m is None:
        d, l = _TONES[tone % len(_TONES)]
        m = _create_realistic_fur_material(name, dark_srgb=d, light_srgb=l, wet_bottom=False)
    return m


def _eye_material():
    m = bpy.data.materials.get("Mat_RealCapy_Eye2")
    if m is None:
        m = bpy.data.materials.new("Mat_RealCapy_Eye2")
        nt = get_mat_tree(m)
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        b = nt.nodes.new('ShaderNodeBsdfPrincipled')
        b.inputs['Base Color'].default_value = (0.012, 0.008, 0.006, 1.0)
        set_bsdf(b, 'Roughness', 0.06)
        set_bsdf(b, 'Specular IOR Level', 1.0)
        nt.links.new(b.outputs['BSDF'], out.inputs['Surface'])
        m.use_fake_user = True
    return m


def _nose_material():
    m = bpy.data.materials.get("Mat_RealCapy_Nose")
    if m is None:
        m = bpy.data.materials.new("Mat_RealCapy_Nose")
        nt = get_mat_tree(m)
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        b = nt.nodes.new('ShaderNodeBsdfPrincipled')
        b.inputs['Base Color'].default_value = srgb_to_linear((0.10, 0.06, 0.05))
        set_bsdf(b, 'Roughness', 0.35)
        nt.links.new(b.outputs['BSDF'], out.inputs['Surface'])
        m.use_fake_user = True
    return m


_CAPY_TEMPLATES = {}


def _capy_template(pose, tone):
    """Mesh + weights are generated once per (pose, tone) and shared by all instances."""
    key = (pose, tone % len(_TONES))
    if key in _CAPY_TEMPLATES:
        return _CAPY_TEMPLATES[key]
    scale, off, (hy, hz), (ex, ey, ez), (ny, nz) = _CAPY_POSE[pose]
    bm = bmesh.new()
    tag = bm.verts.layers.int.new("part_id")
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=30, use_grid_fill=True)
    bm.verts.ensure_lookup_table()
    pts = _shrinkwrap_sdf(bm, lambda p: _capy_sdf_pose(p, pose), scale, off, iters=34)
    for i, v in enumerate(bm.verts):
        v.co = Vector(pts[i])
        v[tag] = 0
    for f in bm.faces:
        f.material_index = 0
    # big glossy eyes with a catch-light, dark nose and nostrils (cuteness!)
    for sx in (-1, 1):
        for (cx, cy, cz, r, mi) in ((sx * ex, ey, ez, 0.0031, 1), (sx * (ex + 0.0010), ey - 0.0013, ez + 0.0014, 0.00075, 3),
                                   (sx * 0.0036, hy - 0.0262 + 0.0, nz + 0.0005, 0.0018, 2)):
            ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r)
            for v in ret["verts"]:
                v.co += Vector((cx, cy, cz))
                v[tag] = 1
                for f in v.link_faces:
                    f.material_index = mi
    me_obj_tmp, mesh = finalize_mesh(bm, f"CapyReal_{pose}_{key[1]}_Mesh", f"CapyReal_{pose}_{key[1]}_TPL", bpy.context.scene.collection, smooth=True)
    verts_xyz = np.array([v.co[:] for v in bm.verts], dtype=np.float32)
    tags = np.array([v[tag] for v in bm.verts], dtype=np.int32)
    bm.free()
    bpy.context.scene.collection.objects.unlink(me_obj_tmp)
    bpy.data.objects.remove(me_obj_tmp)
    mesh.materials.append(_cute_fur_material(key[1]))
    mesh.materials.append(_eye_material())
    mesh.materials.append(_nose_material())
    mat_hl = bpy.data.materials.get("Mat_RealCapy_Catch")
    if mat_hl is None:
        from core.materials import get_emissive_material
        mat_hl = get_emissive_material("Mat_RealCapy_Catch", (1.0, 1.0, 1.0), strength=6.0)
    mesh.materials.append(mat_hl)
    x, y, z = verts_xyz[:, 0], verts_xyz[:, 1], verts_xyz[:, 2]
    earz = hz + 0.015
    dEL = np.sqrt((x - 0.0108) ** 2 + (y - (hy + 0.0045)) ** 2 + (z - earz) ** 2)
    dER = np.sqrt((x + 0.0108) ** 2 + (y - (hy + 0.0045)) ** 2 + (z - earz) ** 2)
    w_earL = 1.0 - smoothstep(0.004, 0.0085, dEL)
    w_earR = 1.0 - smoothstep(0.004, 0.0085, dER)
    w_arm = np.zeros_like(x)
    w_armL = np.zeros_like(x)
    w_armR = np.zeros_like(x)
    if pose == 'sit':
        w_armL = 0.95 * (1 - smoothstep(0.0, 0.0085, np.abs(x - 0.0135))) * smoothstep(0.044, 0.030, z) * smoothstep(0.004, -0.004, y)
        w_armR = 0.95 * (1 - smoothstep(0.0, 0.0085, np.abs(x + 0.0135))) * smoothstep(0.044, 0.030, z) * smoothstep(0.004, -0.004, y)
    t_head = np.clip(smoothstep(hz - 0.016, hz - 0.006, z) * smoothstep(hy + 0.016, hy + 0.004, y), 0, 1)
    if pose != 'sit':
        t_head = np.clip(smoothstep(hy + 0.014, hy + 0.003, y), 0, 1)
    limb = np.clip(w_earL + w_earR + w_armL + w_armR, 0, 1)
    rem = 1 - limb
    tpl = {"mesh": mesh, "tags": tags, "w": {
        "body": rem * (1 - t_head) * (tags == 0), "head": rem * t_head + (tags == 1).astype(np.float32) * 1.0,
        "ear.L": w_earL, "ear.R": w_earR, "arm.L": w_armL, "arm.R": w_armR}, "n": len(verts_xyz), "hy": hy, "hz": hz, "pose": pose}
    _CAPY_TEMPLATES[key] = tpl
    return tpl


def create_realistic_capybara(scene, col, name, location, rot_z=0.0, pose='loaf', scale=1.0, tone=0, hair=True, hair_count=2400,
                              child=6):
    """Cute realistic furry capybara.  Returns (rig, mesh_obj).  Bones: root, body, head, ear.L/.R, arm.L/.R (sit)."""
    set_active_scene(scene)
    tpl = _capy_template(pose, tone)
    hy, hz = tpl["hy"], tpl["hz"]
    obj = bpy.data.objects.new(name + "_Mesh", tpl["mesh"])
    col.objects.link(obj)
    bones = [
        {"name": "root", "head": (0.0, 0.0, 0.0), "tail": (0.0, -0.01, 0.0), "use_deform": False},
        {"name": "body", "head": (0.0, 0.018, 0.0), "tail": (0.0, 0.0, 0.03 if pose != 'sit' else 0.05), "parent": "root"},
        {"name": "head", "head": (0.0, hy + 0.012, hz - 0.012), "tail": (0.0, hy - 0.010, hz + 0.004), "parent": "body"},
        {"name": "ear.L", "head": (0.0108, hy + 0.0045, hz + 0.011), "tail": (0.0112, hy + 0.0045, hz + 0.021), "parent": "head"},
        {"name": "ear.R", "head": (-0.0108, hy + 0.0045, hz + 0.011), "tail": (-0.0112, hy + 0.0045, hz + 0.021), "parent": "head"},
        {"name": "arm.L", "head": (0.0135, -0.004, 0.040), "tail": (0.0135, -0.013, 0.004), "parent": "body"},
        {"name": "arm.R", "head": (-0.0135, -0.004, 0.040), "tail": (-0.0135, -0.013, 0.004), "parent": "body"},
    ]
    rig = create_armature(f"Rig_RealCapy_{name}", bones, location, col, scene=scene)
    rig.rotation_euler = (0.0, 0.0, rot_z)
    rig.scale = (scale, scale, scale)
    assign_normalized_weights(obj, tpl["n"], tpl["w"])
    bind_mesh_to_rig(obj, rig, subsurf_levels=1)
    if hair:
        vg = obj.vertex_groups.new(name="VG_RealFur")
        keep = np.nonzero((tpl["tags"] == 0))[0]
        for vi in keep:
            vg.add([int(vi)], 1.0, 'REPLACE')
        add_hair_system(obj, name="PS_RealFur", vg_density="VG_RealFur", material_slot_1based=1, count=hair_count, hair_length=0.0012,
                        radius_scale=0.00007, kink='NO', kink_amplitude=0.0, kink_frequency=1.0, roughness_random=0.0004,
                        child_nbr=3, rendered_child_count=child, display_percentage=100, tip_radius=0.05, hair_step=2)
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
            kf_bone(rig, "body", f, scale=(1.0, 1.0, 1.0 + 0.012 * math.sin(sec * 1.8 + ph)))
