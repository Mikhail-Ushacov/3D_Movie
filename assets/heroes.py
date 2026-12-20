
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

from core.compat import (
    srgb_to_linear,
    set_attr,
    enabled_input,
    enabled_output,
    set_bsdf,
    get_mat_tree,
    make_packed_image,
    smoothstep,
    value_noise_2d,
    dist_to_segment_3d,
    finalize_mesh,
    assign_normalized_weights,
    create_armature,
    bind_mesh_to_rig,
    add_hair_system,
    set_child_of_bone,
    set_active_scene,
)


# ------------------------------------------------------------------------------
# Cube-Atlas UV Helpers
# ------------------------------------------------------------------------------

def _cube_face_from_point(mx, my, mz):
    ax, ay, az = abs(mx), abs(my), abs(mz)
    if ax >= ay and ax >= az:
        return 0 if mx >= 0 else 1
    elif ay >= ax and ay >= az:
        return 2 if my >= 0 else 3
    else:
        return 4 if mz >= 0 else 5


def _cube_point_to_st(face_id, cx, cy, cz):
    if face_id == 0:
        return cy, cz
    elif face_id == 1:
        return -cy, cz
    elif face_id == 2:
        return -cx, cz
    elif face_id == 3:
        return cx, cz
    elif face_id == 4:
        return cx, cy
    else:
        return cx, -cy


def _atlas_uv_from_st(face_id, s, t, cols=3, rows=2, pad_u=0.018, pad_v=0.022):
    tc = face_id % cols
    tr = face_id // cols
    tw = 1.0 / cols
    th = 1.0 / rows
    u_min = tc * tw + pad_u
    v_min = tr * th + pad_v
    u_span = tw - 2.0 * pad_u
    v_span = th - 2.0 * pad_v
    u = u_min + 0.5 * (s + 1.0) * u_span
    v = v_min + 0.5 * (t + 1.0) * v_span
    return u, v


def _add_transformed_cubesphere(bm, cuts, transform_fn, mat_idx, part_id, tag_layer, mirror_u=False):
    temp = bmesh.new()
    bmesh.ops.create_cube(temp, size=2.0)
    bmesh.ops.subdivide_edges(temp, edges=temp.edges[:], cuts=cuts, use_grid_fill=True)
    temp.verts.ensure_lookup_table()
    temp.faces.ensure_lookup_table()

    vert_map = {}
    uv_coords = {}
    for tv in temp.verts:
        u_dir = tv.co.normalized()
        pos, u_uv, v_uv = transform_fn(u_dir, tv.co)
        nv = bm.verts.new(pos)
        nv[tag_layer] = part_id
        vert_map[tv] = nv
        uv_coords[nv] = (1.0 - u_uv if mirror_u else u_uv, v_uv)

    uv_layer = bm.loops.layers.uv.verify()
    new_faces = []
    for tf in temp.faces:
        verts = [vert_map[tv] for tv in tf.verts]
        nf = bm.faces.new(verts)
        nf.material_index = mat_idx
        for loop in nf.loops:
            loop[uv_layer].uv = uv_coords[loop.vert]
        new_faces.append(nf)

    temp.free()
    return list(vert_map.values()), new_faces


# ------------------------------------------------------------------------------
# 1. Capybara SDF & Texture
# ------------------------------------------------------------------------------

def _sdf_smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - 0.25 * h * h * k


def _sdf_smax(a, b, k):
    return -_sdf_smin(-a, -b, k)


def _sd_ellipsoid(pts, center, radii):
    q = (pts - center[None, :]) / radii[None, :]
    k0 = np.linalg.norm(q, axis=1) + 1e-9
    k1 = np.linalg.norm(q / radii[None, :], axis=1) + 1e-9
    return (k0 * (k0 - 1.0)) / k1


def _sd_capsule(pts, a, b, r):
    d, _ = dist_to_segment_3d(pts, a, b)
    return d - r


def _capybara_sdf(pts):
    d_torso = _sd_ellipsoid(pts, np.array([0.0, 0.0045, 0.0155], dtype=np.float32),
                            np.array([0.0190, 0.0205, 0.0180], dtype=np.float32))
    d_belly = _sd_ellipsoid(pts, np.array([0.0, -0.0045, 0.0120], dtype=np.float32),
                            np.array([0.0185, 0.0182, 0.0130], dtype=np.float32))
    d_body = _sdf_smin(d_torso, d_belly, 0.0070)

    d_cranium = _sd_ellipsoid(pts, np.array([0.0, -0.0015, 0.0365], dtype=np.float32),
                              np.array([0.0168, 0.0172, 0.0134], dtype=np.float32))
    d_muzzle = _sd_capsule(pts,
                           np.array([0.0, -0.0035, 0.0362], dtype=np.float32),
                           np.array([0.0, -0.0195, 0.0318], dtype=np.float32),
                           0.0114)
    d_head = _sdf_smin(d_cranium, d_muzzle, 0.0060)
    d_nose_plane = -pts[:, 1] - 0.0285
    d_head = _sdf_smax(d_head, d_nose_plane, 0.0040)
    d_bh = _sdf_smin(d_body, d_head, 0.0068)

    d_ear_L = _sd_ellipsoid(pts, np.array([0.0098, -0.0005, 0.0474], dtype=np.float32),
                            np.array([0.0030, 0.0024, 0.0046], dtype=np.float32))
    d_ear_R = _sd_ellipsoid(pts, np.array([-0.0098, -0.0005, 0.0474], dtype=np.float32),
                            np.array([0.0030, 0.0024, 0.0046], dtype=np.float32))
    d_bh = _sdf_smin(d_bh, np.minimum(d_ear_L, d_ear_R), 0.0024)

    d_arm_L = _sd_capsule(pts,
                          np.array([0.0150, -0.0045, 0.0245], dtype=np.float32),
                          np.array([0.0124, -0.0185, 0.0185], dtype=np.float32),
                          0.0043)
    d_arm_R = _sd_capsule(pts,
                          np.array([-0.0150, -0.0045, 0.0245], dtype=np.float32),
                          np.array([-0.0124, -0.0185, 0.0185], dtype=np.float32),
                          0.0043)
    d_arms = np.minimum(d_arm_L, d_arm_R)
    d_all = _sdf_smin(d_bh, d_arms, 0.0036)

    d_thigh_L = _sd_capsule(pts,
                            np.array([0.0144, 0.0010, 0.0102], dtype=np.float32),
                            np.array([0.0136, -0.0155, 0.0054], dtype=np.float32),
                            0.0062)
    d_thigh_R = _sd_capsule(pts,
                            np.array([-0.0144, 0.0010, 0.0102], dtype=np.float32),
                            np.array([-0.0136, -0.0155, 0.0054], dtype=np.float32),
                            0.0062)
    d_foot_L = _sd_capsule(pts,
                           np.array([0.0136, -0.0155, 0.0044], dtype=np.float32),
                           np.array([0.0132, -0.0242, 0.0040], dtype=np.float32),
                           0.0042)
    d_foot_R = _sd_capsule(pts,
                           np.array([-0.0136, -0.0155, 0.0044], dtype=np.float32),
                           np.array([-0.0132, -0.0242, 0.0040], dtype=np.float32),
                           0.0042)
    d_legs = _sdf_smin(np.minimum(d_thigh_L, d_thigh_R), np.minimum(d_foot_L, d_foot_R), 0.0028)
    d_all = _sdf_smin(d_all, d_legs, 0.0038)

    d_snout_pad = _sd_ellipsoid(pts, np.array([0.0, -0.0258, 0.0314], dtype=np.float32),
                                np.array([0.0066, 0.0040, 0.0050], dtype=np.float32))
    d_all = _sdf_smin(d_all, d_snout_pad, 0.0018)

    d_ystm = _sd_capsule(pts, np.array([0.0, -0.0294, 0.0289], dtype=np.float32),
                         np.array([0.0, -0.0294, 0.0318], dtype=np.float32), 0.00052)
    d_yl = _sd_capsule(pts, np.array([0.0, -0.0294, 0.0318], dtype=np.float32),
                       np.array([-0.0020, -0.0290, 0.0336], dtype=np.float32), 0.00052)
    d_yr = _sd_capsule(pts, np.array([0.0, -0.0294, 0.0318], dtype=np.float32),
                       np.array([0.0020, -0.0290, 0.0336], dtype=np.float32), 0.00052)
    d_y = np.minimum(d_ystm, np.minimum(d_yl, d_yr))
    d_all = _sdf_smax(d_all, -d_y, 0.00050)

    d_cleft_L = _sd_capsule(pts, np.array([0.0132, -0.0286, 0.0022], dtype=np.float32),
                            np.array([0.0132, -0.0286, 0.0052], dtype=np.float32), 0.00035)
    d_cleft_R = _sd_capsule(pts, np.array([-0.0132, -0.0286, 0.0022], dtype=np.float32),
                            np.array([-0.0132, -0.0286, 0.0052], dtype=np.float32), 0.00035)
    d_all = _sdf_smax(d_all, -np.minimum(d_cleft_L, d_cleft_R), 0.00060)

    d_floor = -pts[:, 2] + 0.0002
    d_all = _sdf_smax(d_all, d_floor, 0.0025)

    c_arms = np.exp(-((np.abs(d_arms - d_bh) / 0.0015) ** 2)) * (d_arms < 0.0022)
    c_legs = np.exp(-((np.abs(d_legs - d_bh) / 0.0016) ** 2)) * (d_legs < 0.0025)
    c_y = np.exp(-((d_y / 0.00088) ** 2))
    c_cleft = np.exp(-((np.minimum(d_cleft_L, d_cleft_R) / 0.00075) ** 2))
    crease = np.clip(np.maximum.reduce([0.22 * c_arms, 0.20 * c_legs, 0.85 * c_y, 0.35 * c_cleft]), 0.0, 1.0)
    return d_all, crease


def _capybara_sdf_grad(pts):
    eps = 0.00025
    d0, _ = _capybara_sdf(pts)
    gx, _ = _capybara_sdf(pts + np.array([[eps, 0.0, 0.0]], dtype=np.float32))
    gy, _ = _capybara_sdf(pts + np.array([[0.0, eps, 0.0]], dtype=np.float32))
    gz, _ = _capybara_sdf(pts + np.array([[0.0, 0.0, eps]], dtype=np.float32))
    g = np.stack([gx - d0, gy - d0, gz - d0], axis=1) / eps
    norm = np.linalg.norm(g, axis=1, keepdims=True) + 1e-8
    return d0, g / norm


def _shrinkwrap_relaxed_capybara(bm):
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
    pts = np.stack([
        u_arr[:, 0] * 0.030,
        u_arr[:, 1] * 0.034 - 0.002,
        0.025 + u_arr[:, 2] * 0.030,
    ], axis=1).astype(np.float32)

    for it in range(42):
        d, g = _capybara_sdf_grad(pts)
        step = np.clip(d, -0.0022, 0.0022) * 0.78
        pts = pts - step[:, None] * g
        if 2 <= it <= 36:
            avg_nbr = (pts[nbr_idx] * nbr_mask[:, :, None]).sum(axis=1) / nbr_count
            delta = avg_nbr - pts
            _, g_rel = _capybara_sdf_grad(pts)
            dot_n = (delta * g_rel).sum(axis=1, keepdims=True)
            pts = pts + 0.42 * (delta - dot_n * g_rel)

    pts[:, 2] = np.maximum(pts[:, 2], 0.0)
    return pts


def _paint_capybara_texture(face_pos_grids):
    W, H = 1024, 1024
    COLS, ROWS = 3, 2
    PAD_U, PAD_V = 0.018, 0.022

    u_grid = (np.arange(W) + 0.5) / W
    v_grid = (np.arange(H) + 0.5) / H
    uu, vv = np.meshgrid(u_grid, v_grid)

    base_rgb = np.array([0.585, 0.415, 0.355], dtype=np.float32)
    shadow_rgb = np.array([0.395, 0.255, 0.215], dtype=np.float32)
    paint_rgb = np.array([0.085, 0.075, 0.075], dtype=np.float32)

    img = np.zeros((H, W, 4), dtype=np.float32)
    img[:, :, :3] = base_rgb
    img[:, :, 3] = 1.0

    tw = 1.0 / COLS
    th = 1.0 / ROWS

    rng = np.random.default_rng(42)
    grain = rng.normal(0.0, 0.010, size=(H, W)).astype(np.float32)

    for face_id in range(6):
        tc = face_id % COLS
        tr = face_id // COLS
        u_min = tc * tw + PAD_U
        v_min = tr * th + PAD_V
        u_span = tw - 2.0 * PAD_U
        v_span = th - 2.0 * PAD_V

        mask = (
            (uu >= tc * tw) & (uu < (tc + 1) * tw) &
            (vv >= tr * th) & (vv < (tr + 1) * th)
        )
        if not np.any(mask):
            continue

        s = np.clip(2.0 * (uu[mask] - u_min) / u_span - 1.0, -1.0, 1.0)
        t = np.clip(2.0 * (vv[mask] - v_min) / v_span - 1.0, -1.0, 1.0)

        grid = face_pos_grids[face_id]
        ng = grid.shape[0] - 1
        fi = np.clip(0.5 * (s + 1.0) * ng, 0.0, ng - 1e-5)
        fj = np.clip(0.5 * (t + 1.0) * ng, 0.0, ng - 1e-5)
        i0 = fi.astype(np.int32)
        j0 = fj.astype(np.int32)
        fx = (fi - i0)[:, None]
        fy = (fj - j0)[:, None]

        pts = (
            grid[i0, j0] * (1.0 - fx) * (1.0 - fy)
            + grid[i0 + 1, j0] * fx * (1.0 - fy)
            + grid[i0, j0 + 1] * (1.0 - fx) * fy
            + grid[i0 + 1, j0 + 1] * fx * fy
        )

        _, crease = _capybara_sdf(pts)
        px, py, pz = pts[:, 0], pts[:, 1], pts[:, 2]

        col = base_rgb[None, :] * (1.0 - 0.50 * crease[:, None]) + shadow_rgb[None, :] * (0.50 * crease[:, None])

        dx_r = px + 0.0096
        dz_r = pz - 0.0402
        rx_r = dx_r * math.cos(-0.28) + dz_r * math.sin(-0.28)
        rz_r = -dx_r * math.sin(-0.28) + dz_r * math.cos(-0.28)
        d_eye_r = np.sqrt((rx_r / 0.00120) ** 2 + (rz_r / 0.00085) ** 2)
        scuff_r = np.sqrt(((px + 0.0093) / 0.00040) ** 2 + ((pz - 0.0403) / 0.00038) ** 2)
        eye_r_w = np.clip(1.0 - smoothstep(0.72, 1.15, d_eye_r), 0.0, 1.0) * (py < -0.005)
        eye_r_w *= np.where(scuff_r < 0.7, 0.38, 1.0)

        dx_l = px - 0.0098
        dz_l = pz - 0.0400
        rx_l = dx_l * math.cos(0.32) + dz_l * math.sin(0.32)
        rz_l = -dx_l * math.sin(0.32) + dz_l * math.cos(0.32)
        d_eye_l = np.sqrt((rx_l / 0.00130) ** 2 + (rz_l / 0.00088) ** 2)
        chip_l = np.sqrt(((px - 0.0093) / 0.00048) ** 2 + ((pz - 0.0397) / 0.00045) ** 2)
        eye_l_w = np.clip(1.0 - smoothstep(0.75, 1.15, d_eye_l), 0.0, 1.0) * (py < -0.005)
        eye_l_w *= np.where(chip_l < 0.8, 0.28, 1.0)

        d_forehead = np.sqrt(((px + 0.0003) / 0.00050) ** 2 + ((pz - 0.0445) / 0.00045) ** 2)
        forehead_w = 0.65 * np.clip(1.0 - smoothstep(0.55, 1.05, d_forehead), 0.0, 1.0) * (py < -0.002)

        d_crown = np.sqrt(((px - 0.0004) / 0.00075) ** 2 + ((py + 0.0010) / 0.00075) ** 2)
        crown_w = 0.85 * np.clip(1.0 - smoothstep(0.65, 1.10, d_crown), 0.0, 1.0) * (pz > 0.0468)

        paint_w = np.clip(np.maximum.reduce([eye_r_w, eye_l_w, forehead_w, crown_w]), 0.0, 1.0)
        col = col * (1.0 - paint_w[:, None]) + paint_rgb[None, :] * paint_w[:, None]

        col += grain[mask][:, None]
        img[mask, :3] = np.clip(col, 0.0, 1.0)

    return make_packed_image("Tex_Capybara_Albedo", img, colorspace='sRGB')


def _create_capybara_matte_material(albedo_img):
    mat = bpy.data.materials.new("Mat_Capybara_Silicone")
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tc = nodes.new('ShaderNodeTexCoord')
    tex = nodes.new('ShaderNodeTexImage')
    noise = nodes.new('ShaderNodeTexNoise')
    bump = nodes.new('ShaderNodeBump')
    ramp_r = nodes.new('ShaderNodeValToRGB')

    tex.image = albedo_img
    noise.inputs['Scale'].default_value = 1100.0
    noise.inputs['Detail'].default_value = 6.0
    noise.inputs['Roughness'].default_value = 0.6

    ramp_r.color_ramp.elements[0].position = 0.25
    ramp_r.color_ramp.elements[0].color = (0.78, 0.78, 0.78, 1.0)
    ramp_r.color_ramp.elements[1].position = 0.78
    ramp_r.color_ramp.elements[1].color = (0.88, 0.88, 0.88, 1.0)

    bump.inputs['Strength'].default_value = 0.045
    bump.inputs['Distance'].default_value = 0.0004

    set_bsdf(bsdf, 'Specular IOR Level', 0.14)
    set_bsdf(bsdf, 'Subsurface Weight', 0.08)
    set_bsdf(bsdf, 'Subsurface Scale', 0.002)
    set_bsdf(bsdf, 'Subsurface Radius', (1.0, 0.42, 0.28))
    set_bsdf(bsdf, 'Sheen Weight', 0.0)

    links.new(tc.outputs['UV'], tex.inputs['Vector'])
    links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(tc.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp_r.inputs['Fac'])
    links.new(ramp_r.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mat.use_fake_user = True
    return mat


# ------------------------------------------------------------------------------
# 2. Pigeon Plush Surface & Materials
# ------------------------------------------------------------------------------

def _pigeon_body_surface(u):
    ux, uy, uz = u[:, 0], u[:, 1], u[:, 2]
    s = uz

    sphere_hr = np.sqrt(np.maximum(0.0, 1.0 - uz * uz))
    hr = np.sqrt(ux * ux + uy * uy) + 1e-8
    hx = ux / hr
    hy = uy / hr

    t_torso = smoothstep(0.28, -1.0, s)
    y_c = -0.020 + 0.074 * (t_torso ** 1.18)
    z_c = np.where(
        s >= 0.28,
        0.101 + 0.029 * ((s - 0.28) / 0.72),
        0.101 - 0.083 * (((0.28 - s) / 1.28) ** 0.92),
    )

    neck_pinch = 1.0 - 0.16 * np.exp(-((s - 0.24) / 0.16) ** 2)
    torso_swell = 1.0 + 0.14 * np.exp(-((s + 0.12) / 0.38) ** 2)
    rump_taper = 1.0 - 0.24 * smoothstep(-0.35, -0.95, s)

    rx = 0.0285 * sphere_hr * neck_pinch * torso_swell * rump_taper
    ry = 0.0295 * sphere_hr * neck_pinch * torso_swell * rump_taper
    tilt = math.radians(62.0) * smoothstep(0.28, -0.75, s)

    x = hx * rx
    y_local = hy * ry
    y = y_c + y_local * np.cos(tilt)
    z = z_c + y_local * np.sin(tilt)

    cos_front = -hy
    z_band = 0.114 - 0.0030 * (1.0 - cos_front)
    band_pinch = np.exp(-((z - z_band) / 0.0014) ** 2) * smoothstep(0.095, 0.108, z)
    x *= (1.0 - 0.025 * band_pinch)
    y -= (y - y_c) * 0.025 * band_pinch

    belly_drop = 0.0065 * smoothstep(0.0, -0.65, hy) * np.exp(-((s + 0.35) / 0.42) ** 2)
    z = np.maximum(0.004, z - belly_drop)

    return np.stack([x, y, z], axis=1)


def _paint_pigeon_eye_texture():
    W, H = 512, 512
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    uu, vv = np.meshgrid(u, v)

    black_rgb = np.array([0.025, 0.025, 0.032], dtype=np.float32)
    white_rgb = np.array([0.96, 0.965, 0.98], dtype=np.float32)

    img = np.zeros((H, W, 4), dtype=np.float32)
    img[:, :, :3] = white_rgb
    img[:, :, 3] = 1.0

    cx, cy = 0.54, 0.53
    rx, ry = 0.34, 0.39
    d_pupil = np.sqrt(((uu - cx) / rx) ** 2 + ((vv - cy) / ry) ** 2)
    in_pupil = d_pupil < 1.0
    edge_soft = smoothstep(0.95, 1.02, d_pupil)

    col = black_rgb[None, None, :] * (1.0 - edge_soft[:, :, None]) + white_rgb[None, None, :] * edge_soft[:, :, None]

    sx1, sy1 = 0.65, 0.68
    dx1, dy1 = (uu - sx1), (vv - sy1)
    r1 = np.sqrt(dx1 * dx1 + dy1 * dy1)
    star1 = (np.abs(dx1) * 0.6 + np.abs(dy1) * 0.6 < 0.075) & (np.minimum(np.abs(dx1), np.abs(dy1)) < 0.038)
    dot1 = r1 < 0.072
    hi1 = (dot1 | star1) & in_pupil

    sx2, sy2 = 0.38, 0.38
    r2 = np.sqrt((uu - sx2) ** 2 + (vv - sy2) ** 2)
    hi2 = (r2 < 0.040) & in_pupil

    hi = np.clip((hi1 | hi2).astype(np.float32), 0.0, 1.0)
    col = col * (1.0 - hi[:, :, None]) + white_rgb[None, None, :] * hi[:, :, None]

    img[:, :, :3] = np.clip(col, 0.0, 1.0)
    return make_packed_image("Tex_Pigeon_Eye", img, colorspace='sRGB')


def _create_plush_fabric_material(name, base_srgb=None, img=None, is_tex_placeholder=False, bump_strength=0.26, scale=480.0, sheen_w=0.25, rough=0.88):
    mat = bpy.data.materials.new(name)
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tc = nodes.new('ShaderNodeTexCoord')
    vor = nodes.new('ShaderNodeTexVoronoi')
    noise = nodes.new('ShaderNodeTexNoise')
    mix_h = nodes.new('ShaderNodeMix')
    bump = nodes.new('ShaderNodeBump')

    mix_h.data_type = 'FLOAT'
    enabled_input(mix_h, 'Factor').default_value = 0.55

    vor.inputs['Scale'].default_value = scale
    noise.inputs['Scale'].default_value = scale * 3.5
    noise.inputs['Detail'].default_value = 8.0

    bump.inputs['Strength'].default_value = bump_strength
    bump.inputs['Distance'].default_value = 0.0012

    set_bsdf(bsdf, 'Roughness', rough)
    set_bsdf(bsdf, 'Specular IOR Level', 0.14)
    set_bsdf(bsdf, 'Sheen Weight', sheen_w)
    set_bsdf(bsdf, 'Sheen Roughness', 0.55)
    set_bsdf(bsdf, 'Sheen Tint', srgb_to_linear((0.86, 0.90, 0.95)))

    if img is not None or is_tex_placeholder:
        tex = nodes.new('ShaderNodeTexImage')
        if img is not None:
            tex.image = img
        links.new(tc.outputs['UV'], tex.inputs['Vector'])
        links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    else:
        set_bsdf(bsdf, 'Base Color', srgb_to_linear(base_srgb))

    links.new(tc.outputs['Object'], vor.inputs['Vector'])
    links.new(tc.outputs['Object'], noise.inputs['Vector'])
    links.new(vor.outputs['Distance'], enabled_input(mix_h, 'A'))
    links.new(noise.outputs['Fac'], enabled_input(mix_h, 'B'))
    links.new(enabled_output(mix_h, 'Result'), bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mat.use_fake_user = True
    return mat


def _paint_pigeon_body_texture_from_mesh(bird):
    mesh = bird.data
    mesh.update()
    uv_data = mesh.uv_layers.active.data
    vg_map = {vg.name: vg.index for vg in bird.vertex_groups}

    def _grp_pts(name, min_w=0.45):
        if name not in vg_map:
            return np.zeros((0, 3), dtype=np.float32)
        idx = vg_map[name]
        out_pts = []
        for v in mesh.vertices:
            for g in v.groups:
                if g.group == idx and g.weight >= min_w:
                    out_pts.append(v.co[:])
                    break
        return np.array(out_pts, dtype=np.float32) if out_pts else np.zeros((0, 3), dtype=np.float32)

    pts_beak = _grp_pts("beak", 0.5)
    pts_legL = _grp_pts("leg.L", 0.5)
    pts_legR = _grp_pts("leg.R", 0.5)
    pts_chest = _grp_pts("chest", 0.4)
    pts_pelvis = _grp_pts("pelvis", 0.4)

    z_beak_bot = float(np.percentile(pts_beak[:, 2], 12)) if len(pts_beak) else 0.092
    z_hip = 0.5 * (float(pts_legL[:, 2].max()) + float(pts_legR[:, 2].max())) if (len(pts_legL) and len(pts_legR)) else 0.028
    leg_half_x = 0.5 * (abs(float(pts_legL[:, 0].mean())) + abs(float(pts_legR[:, 0].mean()))) if (len(pts_legL) and len(pts_legR)) else 0.013
    torso_half_w = float(np.percentile(np.abs(np.vstack([pts_chest, pts_pelvis])[:, 0]), 95)) if (len(pts_chest) and len(pts_pelvis)) else 0.032

    G = 512
    pos_grid = np.zeros((G, G, 3), dtype=np.float32)
    nrm_grid = np.zeros((G, G, 3), dtype=np.float32)
    valid_grid = np.zeros((G, G), dtype=bool)

    verts = mesh.vertices
    for poly in mesh.polygons:
        if poly.material_index != 0:
            continue
        l_idxs = poly.loop_indices
        if len(l_idxs) < 3:
            continue

        for k in range(1, len(l_idxs) - 1):
            i0, i1, i2 = l_idxs[0], l_idxs[k], l_idxs[k + 1]
            u0, v0 = uv_data[i0].uv.x, uv_data[i0].uv.y
            u1, v1 = uv_data[i1].uv.x, uv_data[i1].uv.y
            u2, v2 = uv_data[i2].uv.x, uv_data[i2].uv.y

            if min(u0, u1, u2) >= 0.49 and min(v0, v1, v2) >= 0.49:
                continue

            x0, y0 = u0 * G - 0.5, v0 * G - 0.5
            x1, y1 = u1 * G - 0.5, v1 * G - 0.5
            x2, y2 = u2 * G - 0.5, v2 * G - 0.5

            bx0 = max(0, int(np.floor(min(x0, x1, x2))) - 1)
            bx1 = min(G - 1, int(np.ceil(max(x0, x1, x2))) + 1)
            by0 = max(0, int(np.floor(min(y0, y1, y2))) - 1)
            by1 = min(G - 1, int(np.ceil(max(y0, y1, y2))) + 1)
            if bx1 < bx0 or by1 < by0:
                continue

            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-8:
                continue

            xs = np.arange(bx0, bx1 + 1, dtype=np.float32)[None, :]
            ys = np.arange(by0, by1 + 1, dtype=np.float32)[:, None]

            w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / denom
            w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / denom
            w2 = 1.0 - w0 - w1

            inside = (w0 >= -0.05) & (w1 >= -0.05) & (w2 >= -0.05)
            if not np.any(inside):
                continue

            v_i0, v_i1, v_i2 = poly.vertices[0], poly.vertices[k], poly.vertices[k + 1]
            p0 = np.array(verts[v_i0].co[:], dtype=np.float32)
            p1 = np.array(verts[v_i1].co[:], dtype=np.float32)
            p2 = np.array(verts[v_i2].co[:], dtype=np.float32)

            n0 = np.array(verts[v_i0].normal[:], dtype=np.float32)
            n1 = np.array(verts[v_i1].normal[:], dtype=np.float32)
            n2 = np.array(verts[v_i2].normal[:], dtype=np.float32)

            w_sum = (w0[inside] + w1[inside] + w2[inside])[:, None]
            pts_tri = (w0[inside][:, None] * p0 + w1[inside][:, None] * p1 + w2[inside][:, None] * p2) / w_sum
            nrm_tri = (w0[inside][:, None] * n0 + w1[inside][:, None] * n1 + w2[inside][:, None] * n2) / w_sum

            pos_grid[by0:by1 + 1, bx0:bx1 + 1][inside] = pts_tri
            nrm_grid[by0:by1 + 1, bx0:bx1 + 1][inside] = nrm_tri
            valid_grid[by0:by1 + 1, bx0:bx1 + 1][inside] = True

    for _ in range(4):
        empty = ~valid_grid
        acc_p = np.zeros_like(pos_grid)
        acc_n = np.zeros_like(nrm_grid)
        cnt = np.zeros((G, G), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sh_p = np.roll(np.roll(pos_grid, dy, axis=0), dx, axis=1)
            sh_n = np.roll(np.roll(nrm_grid, dy, axis=0), dx, axis=1)
            sh_v = np.roll(np.roll(valid_grid, dy, axis=0), dx, axis=1)
            acc_p += sh_p * sh_v[:, :, None]
            acc_n += sh_n * sh_v[:, :, None]
            cnt += sh_v.astype(np.float32)
        fill = empty & (cnt > 0.5)
        pos_grid[fill] = acc_p[fill] / cnt[fill, None]
        nrm_grid[fill] = acc_n[fill] / cnt[fill, None]
        valid_grid[fill] = True

    W, H = 2048, 2048
    gy = np.linspace(0.0, float(G) - 1.0 - 1e-3, H, dtype=np.float64)
    gx = np.linspace(0.0, float(G) - 1.0 - 1e-3, W, dtype=np.float64)
    iy = np.clip(gy.astype(np.int32), 0, G - 2)
    ix = np.clip(gx.astype(np.int32), 0, G - 2)
    fy = (gy - iy).astype(np.float32)[:, None, None]
    fx = (gx - ix).astype(np.float32)[None, :, None]

    pos_2k = (
        pos_grid[iy[:, None], ix[None, :]] * (1.0 - fx) * (1.0 - fy)
        + pos_grid[iy[:, None], ix[None, :] + 1] * fx * (1.0 - fy)
        + pos_grid[iy[:, None] + 1, ix[None, :]] * (1.0 - fx) * fy
        + pos_grid[iy[:, None] + 1, ix[None, :] + 1] * fx * fy
    )
    nrm_2k = (
        nrm_grid[iy[:, None], ix[None, :]] * (1.0 - fx) * (1.0 - fy)
        + nrm_grid[iy[:, None], ix[None, :] + 1] * fx * (1.0 - fy)
        + nrm_grid[iy[:, None] + 1, ix[None, :]] * (1.0 - fx) * fy
        + nrm_grid[iy[:, None] + 1, ix[None, :] + 1] * fx * fy
    )

    px = pos_2k[:, :, 0]
    pz = pos_2k[:, :, 2]
    ny = nrm_2k[:, :, 1]

    z_top = z_beak_bot + 0.0022
    z_bot = z_hip - 0.0135
    total_h = max(0.045, z_top - z_bot)

    t_v = (z_top - pz) / total_h
    w_max = max(0.0170, min(torso_half_w * 0.56, leg_half_x + 0.0055))

    ell = (2.0 * (np.clip(t_v, -0.1, 1.1) - 0.46) / 1.08) ** 2
    w_patch = w_max * np.sqrt(np.maximum(0.0, 1.0 - ell))

    front_mask = ny < -0.15

    d_side = (np.abs(px) - w_patch) / 0.0008
    d_top = (pz - z_top) / 0.0008
    d_bot = (z_bot - pz) / 0.0008
    d_patch = np.maximum.reduce([d_side, d_top, d_bot])

    patch_mask = (1.0 - smoothstep(-0.35, 0.35, d_patch)) * front_mask

    t_seam = 0.195 - 0.025 * np.minimum(1.5, (px / 0.014) ** 2)
    d_seam = (t_v - t_seam) / 0.014
    is_orange = smoothstep(-0.35, 0.35, d_seam)
    is_chin = 1.0 - is_orange

    seam_outer = np.exp(-(d_patch ** 2) * 2.2) * front_mask
    seam_inner = np.exp(-(d_seam ** 2) * 2.4) * patch_mask
    seam_line = np.clip(np.maximum(seam_outer, seam_inner) * 0.15, 0.0, 0.15)

    n_fine = value_noise_2d(H, W, 320, 320, seed=22)
    rng = np.random.default_rng(7)
    n_micro = rng.normal(0.0, 0.009, size=(H, W)).astype(np.float32)
    plush_var = 0.011 * n_fine + n_micro

    blue_rgb = np.array([0.095, 0.445, 0.760], dtype=np.float32)
    white_rgb = np.array([0.920, 0.924, 0.934], dtype=np.float32)
    orange_rgb = np.array([0.910, 0.455, 0.072], dtype=np.float32)
    seam_rgb = np.array([0.18, 0.16, 0.15], dtype=np.float32)

    col = np.broadcast_to(blue_rgb, (H, W, 3)).copy()
    col += plush_var[:, :, None] * 0.70

    orange_col = orange_rgb[None, None, :] + plush_var[:, :, None] * np.array([1.15, 0.95, 0.35], dtype=np.float32)[None, None, :]
    white_col = white_rgb[None, None, :] + plush_var[:, :, None] * 0.45

    patch_col = white_col * is_chin[:, :, None] + orange_col * is_orange[:, :, None]
    col = col * (1.0 - patch_mask[:, :, None]) + patch_col * patch_mask[:, :, None]
    col = col * (1.0 - seam_line[:, :, None]) + seam_rgb[None, None, :] * seam_line[:, :, None]

    u_grid = (np.arange(W) + 0.5) / W
    v_grid = (np.arange(H) + 0.5) / H
    uu, vv = np.meshgrid(u_grid, v_grid)
    m_tail_top = (uu >= 0.50) & (uu < 0.75) & (vv >= 0.50)
    m_tail_bot = (uu >= 0.75) & (vv >= 0.50)
    col[m_tail_top] = blue_rgb[None, :] + plush_var[m_tail_top][:, None] * 0.70
    col[m_tail_bot] = white_rgb[None, :] + plush_var[m_tail_bot][:, None] * 0.45

    rgba = np.ones((H, W, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(col, 0.0, 1.0)
    img = make_packed_image("Tex_Pigeon_Body", rgba, colorspace='sRGB')

    body_mat = mesh.materials[0]
    if body_mat and body_mat.node_tree:
        for node in body_mat.node_tree.nodes:
            if node.type == 'TEX_IMAGE':
                node.image = img


# ------------------------------------------------------------------------------
# 3. Knitwear Textures & Materials
# ------------------------------------------------------------------------------

def _paint_knit_texture(name, base_srgb, dark_srgb, light_srgb, n_cols, n_rows, fuzzy=False):
    W, H = 1024, 1024
    u = np.linspace(0.0, 1.0, W, endpoint=False)
    v = np.linspace(0.0, 1.0, H, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    cu = uu * n_cols
    cv = vv * n_rows
    fu = cu - np.floor(cu)
    fv = cv - np.floor(cv)

    du_left = np.abs(fu - (0.30 - 0.14 * fv))
    du_right = np.abs(fu - (0.70 + 0.14 * fv))
    d_ply = np.minimum(du_left, du_right)
    strand_h = 0.5 + 0.5 * np.cos(np.clip(d_ply / 0.28, 0.0, 1.0) * math.pi)
    row_arch = 0.72 + 0.28 * np.sin(fv * math.pi)
    twist = 0.85 + 0.15 * np.sin(2.0 * math.pi * (fv * 2.5 + fu * 2.0))
    height = np.clip(strand_h * row_arch * twist, 0.0, 1.0)

    rng = np.random.default_rng(101 if not fuzzy else 202)
    fiber_noise = rng.normal(0.0, 0.05 if not fuzzy else 0.08, size=(H, W)).astype(np.float32)

    base = np.array(base_srgb, dtype=np.float32)
    dark = np.array(dark_srgb, dtype=np.float32)
    light = np.array(light_srgb, dtype=np.float32)

    col = dark[None, None, :] * (1.0 - height[:, :, None]) + base[None, None, :] * height[:, :, None]
    highlight_w = smoothstep(0.60, 1.0, height) * 0.40
    col = col * (1.0 - highlight_w[:, :, None]) + light[None, None, :] * highlight_w[:, :, None]
    col += fiber_noise[:, :, None]

    albedo = np.ones((H, W, 4), dtype=np.float32)
    albedo[:, :, :3] = np.clip(col, 0.0, 1.0)

    disp = np.ones((H, W, 4), dtype=np.float32)
    h_val = np.clip(height + fiber_noise * 0.30, 0.0, 1.0)
    disp[:, :, :3] = h_val[:, :, None]

    img_col = make_packed_image(name + "_Albedo", albedo, colorspace='sRGB')
    img_disp = make_packed_image(name + "_Height", disp, colorspace='Non-Color')
    return img_col, img_disp


def _create_yarn_material(name, img_col, img_disp, bump_strength=0.35, sheen_w=0.90, sss_w=0.06, sheen_tint=(0.95, 0.92, 0.88)):
    mat = bpy.data.materials.new(name)
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tc = nodes.new('ShaderNodeTexCoord')
    tex_c = nodes.new('ShaderNodeTexImage')
    tex_d = nodes.new('ShaderNodeTexImage')
    bump = nodes.new('ShaderNodeBump')

    tex_c.image = img_col
    tex_d.image = img_disp

    bump.inputs['Strength'].default_value = bump_strength
    bump.inputs['Distance'].default_value = 0.0020

    set_bsdf(bsdf, 'Roughness', 0.92)
    set_bsdf(bsdf, 'Specular IOR Level', 0.14)
    set_bsdf(bsdf, 'Sheen Weight', sheen_w)
    set_bsdf(bsdf, 'Sheen Roughness', 0.58)
    set_bsdf(bsdf, 'Sheen Tint', srgb_to_linear(sheen_tint))
    set_bsdf(bsdf, 'Subsurface Weight', sss_w)
    set_bsdf(bsdf, 'Subsurface Scale', 0.003)

    links.new(tc.outputs['UV'], tex_c.inputs['Vector'])
    links.new(tc.outputs['UV'], tex_d.inputs['Vector'])
    links.new(tex_c.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(tex_d.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mat.use_fake_user = True
    return mat


def _create_pompom_wool_material():
    mat = bpy.data.materials.new("Mat_Hat_Pompom")
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    tc = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    ramp = nodes.new('ShaderNodeValToRGB')
    bump = nodes.new('ShaderNodeBump')

    noise.inputs['Scale'].default_value = 180.0
    noise.inputs['Detail'].default_value = 8.0
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = srgb_to_linear((0.36, 0.305, 0.265))
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = srgb_to_linear((0.55, 0.485, 0.435))

    bump.inputs['Strength'].default_value = 0.25
    bump.inputs['Distance'].default_value = 0.0015

    set_bsdf(bsdf, 'Roughness', 0.94)
    set_bsdf(bsdf, 'Specular IOR Level', 0.12)
    set_bsdf(bsdf, 'Sheen Weight', 0.92)
    set_bsdf(bsdf, 'Sheen Roughness', 0.62)
    set_bsdf(bsdf, 'Sheen Tint', srgb_to_linear((0.94, 0.89, 0.84)))
    set_bsdf(bsdf, 'Subsurface Weight', 0.10)
    set_bsdf(bsdf, 'Subsurface Scale', 0.003)

    links.new(tc.outputs['Object'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    mat.use_fake_user = True
    return mat


# ------------------------------------------------------------------------------
# 4. Shared Hero Library & Per-Scene Spawners
# ------------------------------------------------------------------------------

class HeroAssetLibrary:
    """
    Builds the 4 hero meshes, textures, materials, particle settings, and bone specs once,
    then spawns lightweight per-scene rigged instances sharing the heavy geometry/textures.
    """

    def __init__(self, build_scene):
        set_active_scene(build_scene)
        tmp_col = bpy.data.collections.new("__Tmp_Hero_Build__")
        build_scene.collection.children.link(tmp_col)

        self.capybara_tpl = self._build_capybara_template(tmp_col)
        self.pigeon_tpl = self._build_pigeon_template(tmp_col)
        self.hat_tpl = self._build_hat_template(tmp_col)
        self.poncho_tpl = self._build_poncho_template(tmp_col)

        for obj in list(tmp_col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(tmp_col)

    def _build_capybara_template(self, tmp_col):
        cuts = 35
        ng = cuts + 1
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=2.0)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        orig_co = {v: v.co.copy() for v in bm.verts}
        pos_arr = _shrinkwrap_relaxed_capybara(bm)
        for i, v in enumerate(bm.verts):
            v.co = Vector(pos_arr[i])

        face_pos_grids = [np.zeros((ng + 1, ng + 1, 3), dtype=np.float32) for _ in range(6)]
        for v in bm.verts:
            oc = orig_co[v]
            for fid in range(6):
                on_face = (
                    (fid == 0 and oc.x > 0.999) or
                    (fid == 1 and oc.x < -0.999) or
                    (fid == 2 and oc.y > 0.999) or
                    (fid == 3 and oc.y < -0.999) or
                    (fid == 4 and oc.z > 0.999) or
                    (fid == 5 and oc.z < -0.999)
                )
                if on_face:
                    s, t = _cube_point_to_st(fid, oc.x, oc.y, oc.z)
                    ii = int(round(0.5 * (s + 1.0) * ng))
                    jj = int(round(0.5 * (t + 1.0) * ng))
                    face_pos_grids[fid][ii, jj] = v.co[:]

        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            avg = Vector((0.0, 0.0, 0.0))
            for loop in f.loops:
                avg += orig_co[loop.vert]
            avg /= len(f.loops)
            fid = _cube_face_from_point(avg.x, avg.y, avg.z)
            for loop in f.loops:
                oc = orig_co[loop.vert]
                s, t = _cube_point_to_st(fid, oc.x, oc.y, oc.z)
                u_val, v_val = _atlas_uv_from_st(fid, s, t, cols=3, rows=2)
                loop[uv_layer].uv = (u_val, v_val)

        obj, mesh = finalize_mesh(bm, "Mesh_Hero_Capybara", "__Tmp_Capybara", tmp_col)
        verts_xyz = np.array([v.co[:] for v in bm.verts], dtype=np.float32)
        bm.free()

        tex_img = _paint_capybara_texture(face_pos_grids)
        mat = _create_capybara_matte_material(tex_img)
        mesh.materials.append(mat)
        mesh.use_fake_user = True

        bones = [
            {"name": "root",   "head": (0.0, 0.0, 0.0),          "tail": (0.0, -0.015, 0.0),    "use_deform": False},
            {"name": "body",   "head": (0.0, 0.002, 0.002),      "tail": (0.0, -0.001, 0.024),  "parent": "root"},
            {"name": "head",   "head": (0.0, -0.001, 0.024),     "tail": (0.0, -0.008, 0.048),  "parent": "body", "connected": True},
            {"name": "snout",  "head": (0.0, -0.015, 0.032),     "tail": (0.0, -0.030, 0.031),  "parent": "head"},
            {"name": "ear.L",  "head": (0.0098, -0.0005, 0.044), "tail": (0.0112, -0.0005, 0.052),"parent": "head"},
            {"name": "ear.R",  "head": (-0.0098, -0.0005, 0.044),"tail": (-0.0112, -0.0005, 0.052),"parent": "head"},
            {"name": "arm.L",  "head": (0.0150, -0.0045, 0.0245),"tail": (0.0124, -0.0185, 0.0185),"parent": "body"},
            {"name": "arm.R",  "head": (-0.0150, -0.0045, 0.0245),"tail": (-0.0124, -0.0185, 0.0185),"parent": "body"},
            {"name": "foot.L", "head": (0.0138, -0.011, 0.006),  "tail": (0.0132, -0.025, 0.0040),"parent": "body"},
            {"name": "foot.R", "head": (-0.0138, -0.011, 0.006), "tail": (-0.0132, -0.025, 0.0040),"parent": "body"},
        ]

        x, y, z = verts_xyz[:, 0], verts_xyz[:, 1], verts_xyz[:, 2]
        w_ear_L = smoothstep(0.043, 0.046, z) * (1.0 - smoothstep(0.0036, 0.0062, np.sqrt((x - 0.0098) ** 2 + (y + 0.0005) ** 2)))
        w_ear_R = smoothstep(0.043, 0.046, z) * (1.0 - smoothstep(0.0036, 0.0062, np.sqrt((x + 0.0098) ** 2 + (y + 0.0005) ** 2)))
        r_sn = np.sqrt((x / 0.0090) ** 2 + ((z - 0.0315) / 0.0060) ** 2)
        w_snout = 0.85 * (1.0 - smoothstep(0.65, 1.25, r_sn)) * smoothstep(-0.015, -0.022, y)

        d_armL, _ = dist_to_segment_3d(verts_xyz, np.array([0.0150, -0.0045, 0.0245]), np.array([0.0124, -0.0185, 0.0185]))
        d_armR, _ = dist_to_segment_3d(verts_xyz, np.array([-0.0150, -0.0045, 0.0245]), np.array([-0.0124, -0.0185, 0.0185]))
        w_arm_L = 0.90 * (1.0 - smoothstep(0.0044, 0.0076, d_armL)) * smoothstep(-0.003, -0.010, y)
        w_arm_R = 0.90 * (1.0 - smoothstep(0.0044, 0.0076, d_armR)) * smoothstep(-0.003, -0.010, y)

        d_ftL, _ = dist_to_segment_3d(verts_xyz, np.array([0.0136, -0.014, 0.0046]), np.array([0.0132, -0.0245, 0.0040]))
        d_ftR, _ = dist_to_segment_3d(verts_xyz, np.array([-0.0136, -0.014, 0.0046]), np.array([-0.0132, -0.0245, 0.0040]))
        w_foot_L = 0.92 * (1.0 - smoothstep(0.0042, 0.0074, d_ftL)) * smoothstep(-0.010, -0.016, y) * (1.0 - smoothstep(0.0072, 0.0108, z))
        w_foot_R = 0.92 * (1.0 - smoothstep(0.0042, 0.0074, d_ftR)) * smoothstep(-0.010, -0.016, y) * (1.0 - smoothstep(0.0072, 0.0108, z))

        limb_sum = np.clip(w_ear_L + w_ear_R + w_snout + w_arm_L + w_arm_R + w_foot_L + w_foot_R, 0.0, 1.0)
        rem = 1.0 - limb_sum
        head_t = smoothstep(0.021, 0.031, z)

        weights = {
            "body": rem * (1.0 - head_t),
            "head": rem * head_t,
            "snout": w_snout,
            "ear.L": w_ear_L,
            "ear.R": w_ear_R,
            "arm.L": w_arm_L,
            "arm.R": w_arm_R,
            "foot.L": w_foot_L,
            "foot.R": w_foot_R,
        }
        return {"mesh": mesh, "n_verts": len(verts_xyz), "bones": bones, "weights": weights, "extra_vgs": {}, "hairs": []}

    def _build_pigeon_template(self, tmp_col):
        bm = bmesh.new()
        tag_layer = bm.verts.layers.int.new("part_id")
        uv_layer = bm.loops.layers.uv.verify()

        PART_BODY, PART_TAIL = 1, 2
        PART_WING_L, PART_WING_R = 3, 4
        PART_BEAK, PART_EYE_L, PART_EYE_R = 5, 6, 7
        PART_LEG_L, PART_FOOT_L, PART_LEG_R, PART_FOOT_R = 8, 9, 10, 11
        PART_BAND = 12

        bmesh.ops.create_cube(bm, size=2.0)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=23, use_grid_fill=True)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        orig_co = {v: v.co.copy() for v in bm.verts}
        u_arr = np.array([v.co.normalized()[:] for v in bm.verts], dtype=np.float32)
        pos_arr = _pigeon_body_surface(u_arr)
        for i, v in enumerate(bm.verts):
            v.co = Vector(pos_arr[i])
            v[tag_layer] = PART_BODY

        tail_patch = []
        for f in bm.faces:
            avg = sum((orig_co[v] for v in f.verts), Vector()) / len(f.verts)
            if avg.z < -0.99 and -0.417 <= avg.x <= 0.417 and -0.0834 <= avg.y <= 0.0834:
                tail_patch.append(f)

        for f in bm.faces:
            f.material_index = 0
            avg = sum((orig_co[v] for v in f.verts), Vector()) / len(f.verts)
            fid = _cube_face_from_point(avg.x, avg.y, avg.z)
            for loop in f.loops:
                oc = orig_co[loop.vert]
                s, t = _cube_point_to_st(fid, oc.x, oc.y, oc.z)
                u_val, v_val = _atlas_uv_from_st(fid, s, t, cols=4, rows=2, pad_u=0.014, pad_v=0.020)
                loop[uv_layer].uv = (u_val, v_val)

        grid_verts = {}
        for f in tail_patch:
            for v in f.verts:
                oc = orig_co[v]
                ix = int(round((oc.x + 5.0 / 12.0) * 12.0))
                iy = int(round((oc.y + 1.0 / 12.0) * 12.0))
                grid_verts[(ix, iy)] = v

        perim_coords = (
            [(ix, 2) for ix in range(11)] +
            [(10, 1)] +
            [(ix, 0) for ix in range(10, -1, -1)] +
            [(0, 1)]
        )
        ring_0 = [grid_verts[c] for c in perim_coords]
        bmesh.ops.delete(bm, geom=tail_patch, context='FACES')

        def tail_point(nx, nz, t_step, cap_pillow=0.0):
            y_target = 0.052 + t_step * 0.042
            z_mid = 0.017 - 0.0110 * t_step
            half_w = 0.0160 + 0.0080 * (t_step ** 0.85)
            half_thick = 0.0065 * (1.0 - 0.30 * t_step)

            if t_step > 0.35:
                lobe_blend = float(smoothstep(0.35, 1.0, t_step))
                notch_l = math.exp(-((nx + 0.43) / 0.14) ** 2)
                notch_r = math.exp(-((nx - 0.43) / 0.14) ** 2)
                center_peak = math.exp(-((nx / 0.28) ** 2))
                outer_round = (abs(nx) ** 2.3)
                y_lobe = y_target + lobe_blend * (0.0042 * center_peak - 0.0052 * (notch_l + notch_r) - 0.0055 * outer_round)
            else:
                y_lobe = y_target

            y_lobe += cap_pillow * (1.0 - nx * nx) * (1.0 - nz * nz)
            z_val = max(0.0005, z_mid + nz * half_thick)
            return Vector((nx * half_w, y_lobe, z_val))

        tail_all_faces = []
        prev_ring = ring_0
        n_steps = 6
        n_perim = len(perim_coords)
        for step in range(1, n_steps + 1):
            t_step = step / n_steps
            curr_ring = []
            for (ix, iy) in perim_coords:
                nx = (ix - 5.0) / 5.0
                nz = float(iy - 1)
                nv = bm.verts.new(tail_point(nx, nz, t_step))
                nv[tag_layer] = PART_TAIL
                curr_ring.append(nv)

            for k in range(n_perim):
                kn = (k + 1) % n_perim
                nf = bm.faces.new([prev_ring[k], prev_ring[kn], curr_ring[kn], curr_ring[k]])
                tail_all_faces.append(nf)
            prev_ring = curr_ring

        tip_grid = {}
        for idx_k, coord in enumerate(perim_coords):
            tip_grid[coord] = prev_ring[idx_k]
        for ix in range(1, 10):
            nx = (ix - 5.0) / 5.0
            nv = bm.verts.new(tail_point(nx, 0.0, 1.0, cap_pillow=0.0020))
            nv[tag_layer] = PART_TAIL
            tip_grid[(ix, 1)] = nv

        for iy in range(2):
            for ix in range(10):
                nf = bm.faces.new([
                    tip_grid[(ix, iy)],
                    tip_grid[(ix + 1, iy)],
                    tip_grid[(ix + 1, iy + 1)],
                    tip_grid[(ix, iy + 1)],
                ])
                tail_all_faces.append(nf)

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for f in tail_all_faces:
            f.material_index = 0
            f.normal_update()
            is_bottom = f.normal.z < -0.15
            fid = 7 if is_bottom else 6
            for loop in f.loops:
                s = max(-1.0, min(1.0, loop.vert.co.x / 0.025))
                t = max(-1.0, min(1.0, (loop.vert.co.y - 0.072) / 0.025))
                u_val, v_val = _atlas_uv_from_st(fid, s, t, cols=4, rows=2, pad_u=0.014, pad_v=0.020)
                loop[uv_layer].uv = (u_val, v_val)

        bm.verts.ensure_lookup_table()
        body_pts = np.array([v.co[:] for v in bm.verts if v[tag_layer] == PART_BODY], dtype=np.float32)
        zone = body_pts[
            (body_pts[:, 1] >= -0.018) & (body_pts[:, 1] <= 0.025) &
            (body_pts[:, 2] >= 0.042) & (body_pts[:, 2] <= 0.068)
        ]
        torso_half_w = float(np.percentile(np.abs(zone[:, 0]), 95)) if len(zone) > 20 else 0.030
        shoulder_x = max(0.024, min(0.032, torso_half_w * 1.80))
        shoulder_y = -0.012
        shoulder_z = 0.07

        wing_outer_verts = set()
        wing_bone_anchors = {}
        for side, p_id in ((1.0, PART_WING_L), (-1.0, PART_WING_R)):
            temp = bmesh.new()
            bmesh.ops.create_cube(temp, size=2.0)
            bmesh.ops.subdivide_edges(temp, edges=temp.edges[:], cuts=12, use_grid_fill=True)
            temp.verts.ensure_lookup_table()
            temp.faces.ensure_lookup_table()

            rot_spread = Matrix.Rotation(-side * math.radians(9.0), 3, 'Y')
            rot_back = Matrix.Rotation(math.radians(55.0), 3, 'X')
            rot_yaw = Matrix.Rotation(side * math.radians(6.0), 3, 'Z')
            wing_rot = rot_yaw @ rot_back @ rot_spread

            shoulder = Vector((side * shoulder_x, shoulder_y, shoulder_z))
            wing_bone_anchors[side] = (
                shoulder.copy(),
                shoulder + wing_rot @ Vector((0.0, 0.003, -0.036)),
                shoulder + wing_rot @ Vector((0.0, 0.008, -0.072)),
            )

            w_map = {}
            local_x_map = {}
            for tv in temp.verts:
                ud = tv.co.normalized()
                s_len = 0.5 * (1.0 - ud.z)
                width_prof = (
                    0.0260
                    * (math.sin(math.pi * (0.12 + 0.82 * s_len)) ** 0.55)
                    * (1.0 - 0.50 * (s_len ** 2.2))
                )
                thick_prof = 0.0058 * (1.0 - 0.45 * s_len)

                lx = ud.x * thick_prof
                ly = ud.y * width_prof + 0.008 * (s_len ** 1.4)
                lz = -0.031 + 0.041 * ud.z

                if ud.x * side > 0.10 and 0.14 < s_len < 0.90:
                    ny_w = ud.y
                    g1 = math.exp(-((ny_w - 0.32) / 0.11) ** 2)
                    g2 = math.exp(-((ny_w + 0.28) / 0.11) ** 2)
                    lx -= side * 0.0012 * (g1 + g2) * math.sin(math.pi * (s_len - 0.14) / 0.76)

                lx -= side * 0.0052 * (ud.y ** 2) - side * 0.0015 * math.sin(math.pi * s_len)

                world_p = shoulder + wing_rot @ Vector((lx, ly, lz))
                nv = bm.verts.new(world_p)
                nv[tag_layer] = p_id
                w_map[tv] = nv
                lx_signed = ud.x * side
                local_x_map[nv] = lx_signed
                if lx_signed >= -0.15:
                    wing_outer_verts.add(nv)

            for tf in temp.faces:
                verts = [w_map[tv] for tv in tf.verts]
                nf = bm.faces.new(verts)
                avg_lx = sum(local_x_map[v] for v in verts) / len(verts)
                nf.material_index = 2 if avg_lx < -0.32 else 1
                for loop in nf.loops:
                    loop[uv_layer].uv = (0.5, 0.5)
            temp.free()

        def beak_fn(ud, _orig):
            s_fwd = max(0.0, -ud.y)
            bx = ud.x * 0.0062 * (1.0 - 0.42 * s_fwd)
            by = -0.0480 + ud.y * 0.0098 - 0.0018 * (s_fwd ** 2)
            bz = 0.0975 + ud.z * 0.0046 * (1.0 - 0.40 * s_fwd) - 0.0012 * s_fwd
            return Vector((bx, by, bz)), 0.5, 0.5

        _add_transformed_cubesphere(bm, cuts=7, transform_fn=beak_fn, mat_idx=3, part_id=PART_BEAK, tag_layer=tag_layer)

        for side, p_id, mirror_u in ((1.0, PART_EYE_L, False), (-1.0, PART_EYE_R, True)):
            az = math.radians(36.0)
            u_probe = np.array([[side * math.sin(az) * 0.98, -math.cos(az) * 0.98, 0.40]], dtype=np.float32)
            u_probe /= np.linalg.norm(u_probe, axis=1, keepdims=True)
            head_pt = Vector(_pigeon_body_surface(u_probe)[0])
            out_dir = Vector((side * math.sin(az), -math.cos(az), 0.16)).normalized()

            up_ref = Vector((0.0, 0.0, 1.0))
            tangent_x = up_ref.cross(out_dir).normalized()
            tangent_z = out_dir.cross(tangent_x).normalized()
            eye_center = head_pt - out_dir * 0.0005

            def make_eye_fn(ec=eye_center, tx=tangent_x, tz=tangent_z, od=out_dir):
                def _fn(ud, _orig):
                    lx = ud.x * 0.0040
                    lz = ud.z * 0.0052
                    ly = ud.y * 0.0018
                    p = ec + tx * lx + tz * lz + od * (-ly)
                    u_val = max(0.02, min(0.98, 0.5 + 0.5 * ud.x))
                    v_val = max(0.02, min(0.98, 0.5 + 0.5 * ud.z))
                    return p, u_val, v_val
                return _fn

            _add_transformed_cubesphere(
                bm, cuts=6, transform_fn=make_eye_fn(), mat_idx=4,
                part_id=p_id, tag_layer=tag_layer, mirror_u=mirror_u
            )

        def add_capsule_to_bm(p_start, p_end, r_start, r_end, n_rings, n_seg, p_id_start, p_id_end, mat_idx, split_t=0.5):
            axis = p_end - p_start
            dir_v = axis.normalized()
            ref = Vector((0.0, 0.0, 1.0)) if abs(dir_v.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            tx = dir_v.cross(ref).normalized()
            ty = dir_v.cross(tx).normalized()

            rings = []
            for j in range(1, 3):
                ang = (j / 3.0) * (math.pi * 0.5)
                rad = r_start * math.sin(ang)
                off = -dir_v * (r_start * math.cos(ang))
                ring = []
                for k in range(n_seg):
                    th = 2.0 * math.pi * k / n_seg
                    pos = p_start + off + (tx * math.cos(th) + ty * math.sin(th)) * rad
                    nv = bm.verts.new(pos)
                    nv[tag_layer] = p_id_start
                    ring.append(nv)
                rings.append(ring)

            for i in range(n_rings + 1):
                t = i / n_rings
                rad = r_start * (1.0 - t) + r_end * t
                c = p_start.lerp(p_end, t)
                pid = p_id_start if t < split_t else p_id_end
                ring = []
                for k in range(n_seg):
                    th = 2.0 * math.pi * k / n_seg
                    pos = c + (tx * math.cos(th) + ty * math.sin(th)) * rad
                    nv = bm.verts.new(pos)
                    nv[tag_layer] = pid
                    ring.append(nv)
                rings.append(ring)

            for j in range(1, 3):
                ang = (j / 3.0) * (math.pi * 0.5)
                rad = r_end * math.cos(ang)
                off = dir_v * (r_end * math.sin(ang))
                ring = []
                for k in range(n_seg):
                    th = 2.0 * math.pi * k / n_seg
                    pos = p_end + off + (tx * math.cos(th) + ty * math.sin(th)) * rad
                    nv = bm.verts.new(pos)
                    nv[tag_layer] = p_id_end
                    ring.append(nv)
                rings.append(ring)

            p_bot = bm.verts.new(p_start - dir_v * r_start)
            p_bot[tag_layer] = p_id_start
            p_top = bm.verts.new(p_end + dir_v * r_end)
            p_top[tag_layer] = p_id_end

            for r_idx in range(len(rings) - 1):
                r0, r1 = rings[r_idx], rings[r_idx + 1]
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    nf = bm.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
                    nf.material_index = mat_idx
                    for loop in nf.loops:
                        loop[uv_layer].uv = (0.5, 0.5)

            for k in range(n_seg):
                kn = (k + 1) % n_seg
                nf1 = bm.faces.new([p_bot, rings[0][kn], rings[0][k]])
                nf1.material_index = mat_idx
                for loop in nf1.loops:
                    loop[uv_layer].uv = (0.5, 0.5)
                nf2 = bm.faces.new([p_top, rings[-1][k], rings[-1][kn]])
                nf2.material_index = mat_idx
                for loop in nf2.loops:
                    loop[uv_layer].uv = (0.5, 0.5)

        for side, leg_id, foot_id in ((1.0, PART_LEG_L, PART_FOOT_L), (-1.0, PART_LEG_R, PART_FOOT_R)):
            hip = Vector((side * 0.0120, -0.0080, 0.0405))
            ankle = Vector((side * 0.0135, -0.0140, 0.0036))
            add_capsule_to_bm(hip, ankle, 0.0037, 0.0032, 6, 12, leg_id, foot_id, mat_idx=5, split_t=0.80)

            toe_root = Vector((side * 0.0135, -0.0135, 0.0027))
            toe_in_tip = Vector((side * 0.0092, -0.0265, 0.0027))
            toe_out_tip = Vector((side * 0.0200, -0.0300, 0.0027))
            add_capsule_to_bm(toe_root, toe_in_tip, 0.0028, 0.0025, 4, 12, foot_id, foot_id, mat_idx=5)
            add_capsule_to_bm(toe_root, toe_out_tip, 0.0029, 0.0026, 4, 12, foot_id, foot_id, mat_idx=5)

        n_band = 64
        n_prof = 6
        band_rings = []
        for k in range(n_band):
            th = 2.0 * math.pi * k / n_band
            hx = math.sin(th)
            hy = -math.cos(th)
            uz_b = 0.62 - 0.08 * (1.0 - math.cos(th))
            hr_u = math.sqrt(max(1e-6, 1.0 - uz_b * uz_b))
            u_probe = np.array([[hx * hr_u, hy * hr_u, uz_b]], dtype=np.float32)
            surf_pt = Vector(_pigeon_body_surface(u_probe)[0])
            out_n = Vector((hx, hy, 0.25)).normalized()
            tan_z = Vector((0.0, 0.0, 1.0))

            ring = []
            for j in range(n_prof):
                ang = 2.0 * math.pi * j / n_prof
                off_r = 0.00045 * (1.0 + math.cos(ang))
                off_z = 0.00110 * math.sin(ang)
                nv = bm.verts.new(surf_pt + out_n * off_r + tan_z * off_z)
                nv[tag_layer] = PART_BAND
                ring.append(nv)
            band_rings.append(ring)

        for k in range(n_band):
            kn = (k + 1) % n_band
            r0, r1 = band_rings[k], band_rings[kn]
            for j in range(n_prof):
                jn = (j + 1) % n_prof
                nf = bm.faces.new([r0[j], r1[j], r1[jn], r0[jn]])
                nf.material_index = 6
                for loop in nf.loops:
                    loop[uv_layer].uv = (k / n_band, j / n_prof)

        obj, mesh = finalize_mesh(bm, "Mesh_Hero_Pigeon", "__Tmp_Pigeon", tmp_col)
        verts_data = [(v.co.x, v.co.y, v.co.z, v[tag_layer], v in wing_outer_verts) for v in bm.verts]
        bm.free()

        eye_img = _paint_pigeon_eye_texture()
        mats = [
            _create_plush_fabric_material("Mat_Bird_Body_Plush", is_tex_placeholder=True, bump_strength=0.28, scale=500.0, sheen_w=0.25, rough=0.88),
            _create_plush_fabric_material("Mat_Bird_Wing_Blue", base_srgb=(0.095, 0.445, 0.760), bump_strength=0.28, scale=500.0, sheen_w=0.25, rough=0.88),
            _create_plush_fabric_material("Mat_Bird_Wing_Grey", base_srgb=(0.74, 0.75, 0.77), bump_strength=0.08, scale=520.0, sheen_w=0.35, rough=0.88),
            _create_plush_fabric_material("Mat_Bird_Beak_Black", base_srgb=(0.045, 0.045, 0.052), bump_strength=0.07, scale=650.0, sheen_w=0.35, rough=0.86),
            _create_plush_fabric_material("Mat_Bird_Eye_Patch", img=eye_img, bump_strength=0.04, scale=900.0, sheen_w=0.20, rough=0.34),
            _create_plush_fabric_material("Mat_Bird_Legs_Cream", base_srgb=(0.845, 0.785, 0.555), bump_strength=0.08, scale=520.0, sheen_w=0.35, rough=0.82),
            _create_plush_fabric_material("Mat_Bird_Headband_Elastic", base_srgb=(0.785, 0.795, 0.820), bump_strength=0.22, scale=950.0, sheen_w=0.35, rough=0.72),
        ]
        for m in mats:
            mesh.materials.append(m)
        mesh.use_fake_user = True

        w_upL, w_midL, w_tipL = wing_bone_anchors[1.0]
        w_upR, w_midR, w_tipR = wing_bone_anchors[-1.0]

        bones = [
            {"name": "root",         "head": (0.0, 0.0, 0.0),          "tail": (0.0, -0.025, 0.0),       "use_deform": False},
            {"name": "pelvis",       "head": (0.0, 0.028, 0.026),      "tail": (0.0, 0.004, 0.048),      "parent": "root"},
            {"name": "chest",        "head": (0.0, 0.004, 0.048),      "tail": (0.0, -0.012, 0.072),     "parent": "pelvis", "connected": True},
            {"name": "neck",         "head": (0.0, -0.012, 0.072),     "tail": (0.0, -0.018, 0.088),     "parent": "chest",  "connected": True},
            {"name": "head",         "head": (0.0, -0.018, 0.088),     "tail": (0.0, -0.020, 0.128),     "parent": "neck",   "connected": True},
            {"name": "beak",         "head": (0.0, -0.046, 0.0975),    "tail": (0.0, -0.060, 0.0965),    "parent": "head"},
            {"name": "eye.L",        "head": (0.016, -0.036, 0.104),   "tail": (0.021, -0.043, 0.104),   "parent": "head"},
            {"name": "eye.R",        "head": (-0.016, -0.036, 0.104),  "tail": (-0.021, -0.043, 0.104),  "parent": "head"},
            {"name": "tail_base",    "head": (0.0, 0.048, 0.018),      "tail": (0.0, 0.070, 0.011),      "parent": "pelvis"},
            {"name": "tail_tip",     "head": (0.0, 0.070, 0.011),      "tail": (0.0, 0.094, 0.005),      "parent": "tail_base", "connected": True},
            {"name": "wing_upper.L", "head": w_upL[:],                 "tail": w_midL[:],                "parent": "chest"},
            {"name": "wing_lower.L", "head": w_midL[:],                "tail": w_tipL[:],                "parent": "wing_upper.L", "connected": True},
            {"name": "wing_upper.R", "head": w_upR[:],                 "tail": w_midR[:],                "parent": "chest"},
            {"name": "wing_lower.R", "head": w_midR[:],                "tail": w_tipR[:],                "parent": "wing_upper.R", "connected": True},
            {"name": "leg.L",        "head": (0.0120, -0.0080, 0.0405), "tail": (0.0135, -0.0140, 0.0036), "parent": "pelvis"},
            {"name": "foot.L",       "head": (0.0135, -0.0140, 0.0036), "tail": (0.0148, -0.0285, 0.0027), "parent": "leg.L", "connected": True},
            {"name": "leg.R",        "head": (-0.0120, -0.0080, 0.0405),"tail": (-0.0135, -0.0140, 0.0036),"parent": "pelvis"},
            {"name": "foot.R",       "head": (-0.0135, -0.0140, 0.0036),"tail": (-0.0148, -0.0285, 0.0027),"parent": "leg.R", "connected": True},
        ]

        n_v = len(verts_data)
        w_dict = {b["name"]: np.zeros(n_v, dtype=np.float32) for b in bones if b.get("use_deform", True)}
        vg_body_fuzz = np.zeros(n_v, dtype=np.float32)
        vg_wing_fuzz = np.zeros(n_v, dtype=np.float32)

        for vi, (vx, vy, vz, pid, is_wing_out) in enumerate(verts_data):
            if pid in (PART_BODY, PART_TAIL):
                vg_body_fuzz[vi] = 1.0
            elif pid in (PART_WING_L, PART_WING_R) and is_wing_out:
                vg_wing_fuzz[vi] = 0.90

            if pid == PART_BEAK:
                w_dict["beak"][vi] = 1.0
            elif pid == PART_EYE_L:
                w_dict["eye.L"][vi] = 1.0
            elif pid == PART_EYE_R:
                w_dict["eye.R"][vi] = 1.0
            elif pid == PART_BAND:
                w_dict["head"][vi] = 1.0
            elif pid == PART_LEG_L:
                w_dict["leg.L"][vi] = 1.0
            elif pid == PART_FOOT_L:
                w_dict["foot.L"][vi] = 1.0
            elif pid == PART_LEG_R:
                w_dict["leg.R"][vi] = 1.0
            elif pid == PART_FOOT_R:
                w_dict["foot.R"][vi] = 1.0
            elif pid == PART_WING_L:
                t_w = max(0.0, min(1.0, (vy - (shoulder_y + 0.005)) / 0.048))
                w_dict["wing_upper.L"][vi] = float(1.0 - smoothstep(0.32, 0.72, t_w))
                w_dict["wing_lower.L"][vi] = float(smoothstep(0.32, 0.72, t_w))
            elif pid == PART_WING_R:
                t_w = max(0.0, min(1.0, (vy - (shoulder_y + 0.005)) / 0.048))
                w_dict["wing_upper.R"][vi] = float(1.0 - smoothstep(0.32, 0.72, t_w))
                w_dict["wing_lower.R"][vi] = float(smoothstep(0.32, 0.72, t_w))
            elif pid == PART_TAIL:
                t_tail = max(0.0, min(1.0, (vy - 0.048) / 0.046))
                w_dict["tail_base"][vi] = float(1.0 - smoothstep(0.35, 0.72, t_tail))
                w_dict["tail_tip"][vi] = float(smoothstep(0.35, 0.72, t_tail))
            else:
                t_head = float(smoothstep(0.080, 0.095, vz))
                t_neck = float(smoothstep(0.064, 0.075, vz) * (1.0 - smoothstep(0.078, 0.092, vz)))
                t_pelvis = float(smoothstep(0.005, 0.030, vy) * (1.0 - smoothstep(0.045, 0.072, vz)))
                t_chest = max(0.0, 1.0 - t_head - t_neck - t_pelvis)
                w_dict["pelvis"][vi] = t_pelvis
                w_dict["chest"][vi] = t_chest
                w_dict["neck"][vi] = t_neck
                w_dict["head"][vi] = t_head

        # Paint pigeon body texture using temporary vertex groups
        assign_normalized_weights(obj, n_v, w_dict)
        _paint_pigeon_body_texture_from_mesh(obj)

        # Build shared ParticleSettings
        ps_body = add_hair_system(
            obj, name="PS_Bird_BodyPlush", vg_density="VG_Bird_BodyFuzz",
            material_slot_1based=1, count=1200, hair_length=0.00055,
            radius_scale=0.00005, kink='NO', kink_amplitude=0.0,
            kink_frequency=1.0, roughness_random=0.00025,
            child_nbr=4, rendered_child_count=8, display_percentage=100, tip_radius=0.35, hair_step=3
        )
        ps_wing = add_hair_system(
            obj, name="PS_Bird_WingPlush", vg_density="VG_Bird_WingFuzz",
            material_slot_1based=2, count=500, hair_length=0.00055,
            radius_scale=0.00005, kink='NO', kink_amplitude=0.0,
            kink_frequency=1.0, roughness_random=0.00025,
            child_nbr=4, rendered_child_count=8, display_percentage=100, tip_radius=0.35, hair_step=3
        )
        ps_body.settings.use_fake_user = True
        ps_wing.settings.use_fake_user = True

        return {
            "mesh": mesh,
            "n_verts": n_v,
            "bones": bones,
            "weights": w_dict,
            "extra_vgs": {"VG_Bird_BodyFuzz": vg_body_fuzz, "VG_Bird_WingFuzz": vg_wing_fuzz},
            "hairs": [
                ("PS_Bird_BodyPlush", ps_body.settings, "VG_Bird_BodyFuzz"),
                ("PS_Bird_WingPlush", ps_wing.settings, "VG_Bird_WingFuzz"),
            ],
        }

    def _build_hat_template(self, tmp_col):
        bm = bmesh.new()
        tag_layer = bm.verts.layers.int.new("part_id")
        uv_layer = bm.loops.layers.uv.verify()

        PART_HAT_DOME, PART_POMPOM = 1, 2
        n_cols = 40
        profile = [
            (0.0308, 0.0018, 1.0),
            (0.0324, 0.0052, 1.0),
            (0.0328, 0.0108, 1.0),
            (0.0324, 0.0168, 1.0),
            (0.0314, 0.0230, 1.0),
            (0.0296, 0.0292, 1.0),
            (0.0270, 0.0352, 1.0),
            (0.0232, 0.0408, 1.0),
            (0.0182, 0.0452, 1.0),
            (0.0124, 0.0486, 1.0),
            (0.0064, 0.0504, 1.0),
            (0.0052, 0.0460, 0.15),
            (0.0118, 0.0432, 0.15),
            (0.0185, 0.0385, 0.15),
            (0.0238, 0.0318, 0.15),
            (0.0272, 0.0238, 0.15),
            (0.0286, 0.0150, 0.15),
            (0.0284, 0.0072, 0.15),
            (0.0282, 0.0022, 0.35),
            (0.0295, 0.0000, 0.85),
        ]
        n_prof = len(profile)

        rings = []
        outer_weight_map = {}
        for row_idx, (r_base, z_base, outer_w) in enumerate(profile):
            ring = []
            phase = (row_idx % 2) * math.pi
            for col_idx in range(n_cols):
                th = 2.0 * math.pi * col_idx / n_cols
                rib = 0.0012 * outer_w * math.cos(20.0 * th + phase * 0.25)
                wobble_r = 0.0005 * outer_w * math.sin(5.0 * th + row_idx * 0.9)
                wobble_z = 0.0005 * math.cos(7.0 * th + row_idx * 1.1)
                r = r_base + rib + wobble_r
                x = r * 0.98 * math.cos(th)
                y = r * 1.02 * math.sin(th)
                z = max(0.0, z_base + wobble_z)
                nv = bm.verts.new((x, y, z))
                nv[tag_layer] = PART_HAT_DOME
                outer_weight_map[nv] = outer_w
                ring.append(nv)
            rings.append(ring)

        for row_idx in range(n_prof):
            if row_idx == 10:
                continue
            rn = (row_idx + 1) % n_prof
            v0 = row_idx / n_prof
            v1 = (row_idx + 1) / n_prof
            for col_idx in range(n_cols):
                cn = (col_idx + 1) % n_cols
                u0 = col_idx / n_cols
                u1 = (col_idx + 1) / n_cols
                nf = bm.faces.new([rings[row_idx][col_idx], rings[row_idx][cn], rings[rn][cn], rings[rn][col_idx]])
                nf.material_index = 0
                nf.loops[0][uv_layer].uv = (u0, v0)
                nf.loops[1][uv_layer].uv = (u1, v0)
                nf.loops[2][uv_layer].uv = (u1, v1)
                nf.loops[3][uv_layer].uv = (u0, v1)

        top_out_center = bm.verts.new((0.0, 0.0, 0.0510))
        top_out_center[tag_layer] = PART_HAT_DOME
        outer_weight_map[top_out_center] = 1.0

        top_in_center = bm.verts.new((0.0, 0.0, 0.0468))
        top_in_center[tag_layer] = PART_HAT_DOME
        outer_weight_map[top_in_center] = 0.1

        for col_idx in range(n_cols):
            cn = (col_idx + 1) % n_cols
            f_out = bm.faces.new([rings[10][col_idx], rings[10][cn], top_out_center])
            f_out.material_index = 0
            for lp in f_out.loops:
                lp[uv_layer].uv = (0.5, 0.5)
            f_in = bm.faces.new([rings[11][cn], rings[11][col_idx], top_in_center])
            f_in.material_index = 0
            for lp in f_in.loops:
                lp[uv_layer].uv = (0.5, 0.5)

        def pom_fn(ud, _orig):
            r_p = 0.0128
            pos = Vector((ud.x * r_p, ud.y * r_p, 0.0615 + ud.z * r_p * 0.96))
            return pos, 0.5, 0.5

        pom_verts, _ = _add_transformed_cubesphere(bm, cuts=6, transform_fn=pom_fn, mat_idx=1, part_id=PART_POMPOM, tag_layer=tag_layer)
        for pv in pom_verts:
            outer_weight_map[pv] = 1.0

        obj, mesh = finalize_mesh(bm, "Mesh_Hero_Hat", "__Tmp_Hat", tmp_col)
        verts_data = [(v.co.x, v.co.y, v.co.z, v[tag_layer], outer_weight_map.get(v, 0.5)) for v in bm.verts]
        bm.free()

        img_col, img_disp = _paint_knit_texture(
            "Tex_Hat_Taupe",
            base_srgb=(0.480, 0.415, 0.365),
            dark_srgb=(0.355, 0.302, 0.262),
            light_srgb=(0.595, 0.528, 0.475),
            n_cols=20, n_rows=12, fuzzy=False,
        )
        mat_dome = _create_yarn_material("Mat_Hat_Wool", img_col, img_disp, bump_strength=0.35, sheen_w=0.90, sss_w=0.06, sheen_tint=(0.90, 0.85, 0.80))
        mat_pom = _create_pompom_wool_material()
        mesh.materials.append(mat_dome)
        mesh.materials.append(mat_pom)
        mesh.use_fake_user = True

        n_v = len(verts_data)
        vg_dome_fuzz = np.zeros(n_v, dtype=np.float32)
        vg_pom_fuzz = np.zeros(n_v, dtype=np.float32)
        w_dome = np.zeros(n_v, dtype=np.float32)
        w_pom = np.zeros(n_v, dtype=np.float32)

        for vi, (_, _, _, pid, ow) in enumerate(verts_data):
            if pid == PART_HAT_DOME:
                vg_dome_fuzz[vi] = float(ow)
                w_dome[vi] = 1.0
            elif pid == PART_POMPOM:
                vg_pom_fuzz[vi] = 1.0
                w_pom[vi] = 1.0

        bones = [
            {"name": "root",     "head": (0.0, 0.0, 0.0),   "tail": (0.0, -0.022, 0.0), "use_deform": False},
            {"name": "hat_dome", "head": (0.0, 0.0, 0.002), "tail": (0.0, 0.0, 0.050),  "parent": "root"},
            {"name": "pompom",   "head": (0.0, 0.0, 0.050), "tail": (0.0, 0.0, 0.078),  "parent": "hat_dome", "connected": True},
        ]

        ps_dome = add_hair_system(
            obj, name="PS_Hat_WoolFuzz", vg_density="VG_Hat_DomeFuzz",
            material_slot_1based=1, count=750, hair_length=0.0032,
            radius_scale=0.00014, kink='CURL', kink_amplitude=0.0012,
            kink_frequency=3.0, roughness_random=0.0016,
            child_nbr=4, rendered_child_count=10, display_percentage=100, tip_radius=0.25, hair_step=4
        )
        ps_pom = add_hair_system(
            obj, name="PS_Hat_Pompom", vg_density="VG_Hat_PompomFuzz",
            material_slot_1based=2, count=1150, hair_length=0.0110,
            radius_scale=0.00038, kink='CURL', kink_amplitude=0.0025,
            kink_frequency=1.8, roughness_random=0.0035,
            child_nbr=5, rendered_child_count=12, display_percentage=100, tip_radius=0.45, hair_step=5
        )
        ps_dome.settings.use_fake_user = True
        ps_pom.settings.use_fake_user = True

        return {
            "mesh": mesh,
            "n_verts": n_v,
            "bones": bones,
            "weights": {"hat_dome": w_dome, "pompom": w_pom},
            "extra_vgs": {"VG_Hat_DomeFuzz": vg_dome_fuzz, "VG_Hat_PompomFuzz": vg_pom_fuzz},
            "hairs": [
                ("PS_Hat_WoolFuzz", ps_dome.settings, "VG_Hat_DomeFuzz"),
                ("PS_Hat_Pompom", ps_pom.settings, "VG_Hat_PompomFuzz"),
            ],
        }

    def _build_poncho_template(self, tmp_col):
        bm = bmesh.new()
        uv_layer = bm.loops.layers.uv.verify()
        n_cols = 40
        profile = [
            (0.0315, 0.0022, 1.0),
            (0.0320, 0.0072, 1.0),
            (0.0315, 0.0135, 1.0),
            (0.0305, 0.0205, 1.0),
            (0.0288, 0.0272, 1.0),
            (0.0265, 0.0335, 1.0),
            (0.0235, 0.0390, 1.0),
            (0.0208, 0.0428, 1.0),
            (0.0188, 0.0442, 0.85),
            (0.0170, 0.0424, 0.55),
            (0.0185, 0.0372, 0.15),
            (0.0218, 0.0302, 0.15),
            (0.0246, 0.0222, 0.15),
            (0.0265, 0.0142, 0.15),
            (0.0274, 0.0068, 0.15),
            (0.0278, 0.0014, 0.35),
            (0.0296, 0.0000, 0.85),
        ]
        n_prof = len(profile)

        rings = []
        fuzz_weights = {}
        for row_idx, (r_base, z_base, fuzz_w) in enumerate(profile):
            ring = []
            t_height = min(1.0, z_base / 0.044)
            phase = (row_idx % 2) * math.pi
            for col_idx in range(n_cols):
                th = 2.0 * math.pi * col_idx / n_cols
                knit_bump = 0.0015 * fuzz_w * math.cos(20.0 * th + phase * 0.25)   # knitted rib relief (hat: 0.0012)
                drape = 0.0012 * ((1.0 - t_height) ** 1.4) * math.cos(6.0 * th + 0.3)
                front_fac = max(0.0, -math.sin(th))
                collar_dip = -0.0045 * (t_height ** 2) * (front_fac ** 1.8)

                r = r_base + knit_bump + drape
                x = r * 1.00 * math.cos(th)
                y = r * 1.05 * math.sin(th)
                z = max(0.0, z_base + collar_dip)

                nv = bm.verts.new((x, y, z))
                fuzz_weights[nv] = fuzz_w
                ring.append(nv)
            rings.append(ring)

        for row_idx in range(n_prof):
            rn = (row_idx + 1) % n_prof
            v0 = row_idx / n_prof
            v1 = (row_idx + 1) / n_prof
            for col_idx in range(n_cols):
                cn = (col_idx + 1) % n_cols
                u0 = col_idx / n_cols
                u1 = (col_idx + 1) / n_cols
                nf = bm.faces.new([rings[row_idx][col_idx], rings[row_idx][cn], rings[rn][cn], rings[rn][col_idx]])
                nf.material_index = 0
                nf.loops[0][uv_layer].uv = (u0, v0)
                nf.loops[1][uv_layer].uv = (u1, v0)
                nf.loops[2][uv_layer].uv = (u1, v1)
                nf.loops[3][uv_layer].uv = (u0, v1)

        obj, mesh = finalize_mesh(bm, "Mesh_Hero_Poncho", "__Tmp_Poncho", tmp_col)
        verts_data = [(v.co.x, v.co.y, v.co.z, fuzz_weights.get(v, 0.5)) for v in bm.verts]
        bm.free()

        img_col, img_disp = _paint_knit_texture(
            "Tex_Poncho_Mohair",
            base_srgb=(0.690, 0.700, 0.735),
            dark_srgb=(0.470, 0.482, 0.530),
            light_srgb=(0.820, 0.830, 0.865),
            n_cols=20, n_rows=12, fuzzy=False,      # same stitch grid / pattern as the pigeon's hat
        )
        mat_poncho = _create_yarn_material(
            "Mat_Poncho_Knit", img_col, img_disp,
            bump_strength=0.35, sheen_w=0.90, sss_w=0.06,
            sheen_tint=(0.95, 0.96, 0.99)
        )
        mesh.materials.append(mat_poncho)
        mesh.use_fake_user = True

        bones = [
            {"name": "root",   "head": (0.0, 0.0, 0.0),      "tail": (0.0, -0.025, 0.0),  "use_deform": False},
            {"name": "collar", "head": (0.0, 0.0, 0.024),    "tail": (0.0, 0.0, 0.045),   "parent": "root"},
            {"name": "hem_F",  "head": (0.0, -0.015, 0.022), "tail": (0.0, -0.032, 0.002),"parent": "collar"},
            {"name": "hem_B",  "head": (0.0, 0.015, 0.022),  "tail": (0.0, 0.032, 0.002), "parent": "collar"},
            {"name": "hem_L",  "head": (0.015, 0.0, 0.022),  "tail": (0.032, 0.0, 0.002), "parent": "collar"},
            {"name": "hem_R",  "head": (-0.015, 0.0, 0.022), "tail": (-0.032, 0.0, 0.002),"parent": "collar"},
        ]

        n_v = len(verts_data)
        w_dict = {b["name"]: np.zeros(n_v, dtype=np.float32) for b in bones if b.get("use_deform", True)}
        vg_fuzz = np.zeros(n_v, dtype=np.float32)
        for vi, (vx, vy, vz, fw) in enumerate(verts_data):
            vg_fuzz[vi] = float(fw)
            t_skirt = float(1.0 - smoothstep(0.010, 0.033, vz))
            w_dict["collar"][vi] = 1.0 - 0.85 * t_skirt
            w_dict["hem_F"][vi] = t_skirt * max(0.0, -vy) / (abs(vx) + abs(vy) + 1e-6)
            w_dict["hem_B"][vi] = t_skirt * max(0.0, vy) / (abs(vx) + abs(vy) + 1e-6)
            w_dict["hem_L"][vi] = t_skirt * max(0.0, vx) / (abs(vx) + abs(vy) + 1e-6)
            w_dict["hem_R"][vi] = t_skirt * max(0.0, -vx) / (abs(vx) + abs(vy) + 1e-6)

        ps_poncho = add_hair_system(
            obj, name="PS_Poncho_Mohair", vg_density="VG_Poncho_MohairFuzz",
            material_slot_1based=1, count=750, hair_length=0.0032,
            radius_scale=0.00014, kink='CURL', kink_amplitude=0.0012,
            kink_frequency=3.0, roughness_random=0.0016,
            child_nbr=4, rendered_child_count=10, display_percentage=100, tip_radius=0.25, hair_step=4
        )   # short wool fuzz like the hat's dome: the knitted stitches stay readable
        ps_poncho.settings.use_fake_user = True

        return {
            "mesh": mesh,
            "n_verts": n_v,
            "bones": bones,
            "weights": w_dict,
            "extra_vgs": {"VG_Poncho_MohairFuzz": vg_fuzz},
            "hairs": [("PS_Poncho_Mohair", ps_poncho.settings, "VG_Poncho_MohairFuzz")],
        }

    def _spawn_from_template(self, scene, col, tpl, rig_name, mesh_obj_name, location, rot_z=0.0, with_hair=True):
        set_active_scene(scene)
        obj = bpy.data.objects.new(mesh_obj_name, tpl["mesh"])
        col.objects.link(obj)

        for vg_name, arr in tpl["extra_vgs"].items():
            vg = obj.vertex_groups.new(name=vg_name)
            idxs = np.nonzero(arr > 1e-4)[0]
            for vi in idxs:
                vg.add([int(vi)], float(arr[vi]), 'REPLACE')

        assign_normalized_weights(obj, tpl["n_verts"], tpl["weights"])
        rig = create_armature(rig_name, tpl["bones"], location, col, scene=scene)
        rig.rotation_euler = (0.0, 0.0, float(rot_z))
        bind_mesh_to_rig(obj, rig, subsurf_levels=1)

        for hname, hsettings, vg_density in (tpl["hairs"] if with_hair else []):
            mod = obj.modifiers.new(name=hname, type='PARTICLE_SYSTEM')
            psys = mod.particle_system
            psys.settings = hsettings
            psys.vertex_group_density = vg_density

        return rig, obj

    def spawn_capybara(self, scene, col, suffix, location=(0.0, 0.0, 0.0), rot_z=0.0):
        return self._spawn_from_template(
            scene, col, self.capybara_tpl, f"Rig_Capybara_{suffix}", f"Capybara_{suffix}", location, rot_z
        )

    def spawn_capybara_npc(self, scene, col, suffix, location=(0.0, 0.0, 0.0), rot_z=0.0, scale=1.0, hair=False):
        """Cute plush capybara (same model as the hero, light-weight: no fur particles by default)."""
        rig, obj = self._spawn_from_template(
            scene, col, self.capybara_tpl, f"Rig_CapyNPC_{suffix}", f"CapyNPC_{suffix}", location, rot_z, with_hair=hair
        )
        rig.scale = (scale, scale, scale)
        return rig, obj

    def spawn_pigeon(self, scene, col, suffix, location=(0.0, 0.0, 0.0), rot_z=0.0):
        return self._spawn_from_template(
            scene, col, self.pigeon_tpl, f"Rig_Pigeon_{suffix}", f"Pigeon_Plush_{suffix}", location, rot_z
        )

    def spawn_hat(self, scene, col, suffix, location=(0.0, 0.0, 0.0), rot_z=0.0):
        return self._spawn_from_template(
            scene, col, self.hat_tpl, f"Rig_Hat_{suffix}", f"Knitted_Hat_{suffix}", location, rot_z
        )

    def spawn_poncho(self, scene, col, suffix, location=(0.0, 0.0, 0.0), rot_z=0.0):
        return self._spawn_from_template(
            scene, col, self.poncho_tpl, f"Rig_Poncho_{suffix}", f"Mohair_Poncho_{suffix}", location, rot_z
        )


def attach_hat_to_pigeon(hat_rig, pigeon_rig, influence=1.0, name="ChildOf_PigeonHead"):
    return set_child_of_bone(
        hat_rig,
        pigeon_rig,
        "head",
        fit_loc=(0.0, -0.0185, 0.1095),
        fit_rot_euler=(math.radians(11.0), 0.0, 0.0),
        fit_scale=(0.98, 0.98, 0.96),
        influence=influence,
        name=name,
    )


def attach_poncho_to_capybara(poncho_rig, capybara_rig, influence=1.0, name="ChildOf_CapyBody"):
    return set_child_of_bone(
        poncho_rig,
        capybara_rig,
        "body",
        fit_loc=(0.0, 0.0015, 0.0012),
        fit_rot_euler=(math.radians(-4.0), 0.0, 0.0),
        fit_scale=(1.02, 1.05, 0.74),
        influence=influence,
        name=name,
    )