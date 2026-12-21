import math
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

from core.compat import (
    finalize_mesh,
    make_packed_image,
    smoothstep,
)
from core.materials import (
    get_snow_material,
    get_wood_material,
    get_matte_material,
    get_emissive_material,
    get_glass_material,
    get_image_material,
)


# ------------------------------------------------------------------------------
# Pure-NumPy 5x7 Pixel Font & Illustrated Poster Renderer (Zero PIL dependency!)
# ------------------------------------------------------------------------------

_FONT_5X7 = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    'X': ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    'Y': ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}

_FONT_EXTRA = {
    'Z': ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    'J': ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    'Q': ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    '0': ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '2': ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    '3': ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    '5': ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    '6': ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    '7': ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    '/': ["00001", "00001", "00010", "00100", "01000", "10000", "10000"],
    ':': ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
}


def _draw_text_centered(img, text, cy_norm, scale_px, color_rgb, font=None):
    H, W, _ = img.shape
    txt = text.upper()
    char_w = 6 * scale_px
    total_w = len(txt) * char_w - scale_px
    x0 = int(0.5 * (W - total_w))
    y0 = int(cy_norm * H) - int(3.5 * scale_px)
    col = np.array(color_rgb, dtype=np.float32)

    for idx, ch in enumerate(txt):
        glyph = (font or _FONT_5X7).get(ch, _FONT_5X7[' '])
        gx = x0 + idx * char_w
        for row_i, row_str in enumerate(glyph):
            py = y0 + (6 - row_i) * scale_px  # image Y=0 is bottom in Blender
            for col_i, bit in enumerate(row_str):
                if bit == '1':
                    px = gx + col_i * scale_px
                    x_a, x_b = max(0, px), min(W, px + scale_px)
                    y_a, y_b = max(0, py), min(H, py + scale_px)
                    if x_b > x_a and y_b > y_a:
                        img[y_a:y_b, x_a:x_b, :3] = col


def _draw_polygon(img, pts_norm, color_rgb):
    H, W, _ = img.shape
    pts = np.array([(px * W, py * H) for px, py in pts_norm], dtype=np.float32)
    n = len(pts)
    bx0 = max(0, int(np.floor(pts[:, 0].min())))
    bx1 = min(W - 1, int(np.ceil(pts[:, 0].max())))
    by0 = max(0, int(np.floor(pts[:, 1].min())))
    by1 = min(H - 1, int(np.ceil(pts[:, 1].max())))
    if bx1 < bx0 or by1 < by0:
        return
    xs = np.arange(bx0, bx1 + 1, dtype=np.float32)[None, :]
    ys = np.arange(by0, by1 + 1, dtype=np.float32)[:, None]
    inside = np.zeros((by1 - by0 + 1, bx1 - bx0 + 1), dtype=bool)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        cond = ((yi > ys) != (yj > ys)) & (xs < (xj - xi) * (ys - yi) / ((yj - yi) + 1e-8) + xi)
        inside ^= cond
        j = i
    img[by0:by1 + 1, bx0:bx1 + 1][inside, :3] = np.array(color_rgb, dtype=np.float32)


def _draw_circle(img, cx_n, cy_n, rx_n, ry_n, color_rgb):
    H, W, _ = img.shape
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    uu, vv = np.meshgrid(u, v)
    d = ((uu - cx_n) / rx_n) ** 2 + ((vv - cy_n) / ry_n) ** 2
    img[d <= 1.0, :3] = np.array(color_rgb, dtype=np.float32)


def _draw_rect(img, x0, y0, x1, y1, color_rgb):
    H, W, _ = img.shape
    ia, ib = max(0, int(x0 * W)), min(W, int(x1 * W))
    ja, jb = max(0, int(y0 * H)), min(H, int(y1 * H))
    img[ja:jb, ia:ib, :3] = np.array(color_rgb, dtype=np.float32)


def paint_ski_billboard_texture():
    """Creates a clean illustrated ski-trip poster matching the reference image."""
    if "Tex_Ski_Billboard" in bpy.data.images:
        return bpy.data.images["Tex_Ski_Billboard"]

    W, H = 768, 960
    img = np.ones((H, W, 4), dtype=np.float32)
    u = (np.arange(W) + 0.5) / W
    v = (np.arange(H) + 0.5) / H
    uu, vv = np.meshgrid(u, v)

    # Soft pale winter blue sky gradient
    sky_bot = np.array([0.84, 0.92, 0.98], dtype=np.float32)
    sky_top = np.array([0.96, 0.98, 1.00], dtype=np.float32)
    t_sky = np.clip((vv - 0.35) / 0.65, 0.0, 1.0)[:, :, None]
    img[:, :, :3] = sky_bot[None, None, :] * (1.0 - t_sky) + sky_top[None, None, :] * t_sky

    # Fluffy white clouds along sides
    for cx, cy, r in ((0.14, 0.63, 0.11), (0.23, 0.58, 0.09), (0.86, 0.64, 0.12), (0.76, 0.59, 0.08)):
        _draw_circle(img, cx, cy, r, r * 0.85, (0.98, 0.99, 1.0))

    # Distant icy mountains (bright snow side + soft cool blue shadow facet)
    _draw_polygon(img, [(0.02, 0.30), (0.28, 0.62), (0.50, 0.30)], (0.95, 0.98, 1.0))
    _draw_polygon(img, [(0.28, 0.62), (0.50, 0.30), (0.31, 0.30)], (0.78, 0.88, 0.98))
    _draw_polygon(img, [(0.26, 0.30), (0.53, 0.66), (0.85, 0.28)], (0.96, 0.99, 1.0))
    _draw_polygon(img, [(0.53, 0.66), (0.85, 0.28), (0.56, 0.28)], (0.74, 0.85, 0.97))

    # Dark teal-blue pine silhouettes on slopes
    for px, py, sc in (
        (0.08, 0.38, 1.0), (0.14, 0.40, 1.2), (0.21, 0.41, 0.9), (0.28, 0.42, 1.1),
        (0.65, 0.41, 1.0), (0.72, 0.43, 1.25), (0.80, 0.42, 1.15), (0.89, 0.40, 1.05),
    ):
        for tier in range(3):
            ty = py + tier * 0.030 * sc
            tw = (0.040 - tier * 0.008) * sc
            th = 0.045 * sc
            _draw_polygon(img, [(px - tw, ty), (px, ty + th), (px + tw, ty)], (0.09, 0.36, 0.50))

    # Foreground crisp white ski slope
    _draw_polygon(img, [(0.0, 0.0), (0.0, 0.44), (0.42, 0.28), (0.98, 0.43), (1.0, 0.0)], (0.98, 0.99, 1.0))
    _draw_polygon(img, [(0.0, 0.0), (0.0, 0.35), (0.36, 0.08), (0.18, 0.0)], (0.84, 0.91, 0.98))

    # Cable line + 2 bright red cable cars
    x_c0, y_c0 = 0.02, 0.66
    x_c1, y_c1 = 0.98, 0.42
    dist_line = np.abs((y_c1 - y_c0) * uu - (x_c1 - x_c0) * vv + x_c1 * y_c0 - y_c1 * x_c0) / math.hypot(x_c1 - x_c0, y_c1 - y_c0)
    img[dist_line < 0.0032, :3] = np.array([0.12, 0.16, 0.22], dtype=np.float32)

    for gx, gy in ((0.24, 0.56), (0.64, 0.46)):
        _draw_rect(img, gx - 0.003, gy + 0.02, gx + 0.003, gy + 0.045, (0.15, 0.18, 0.22))
        _draw_rect(img, gx - 0.065, gy - 0.032, gx + 0.065, gy + 0.026, (0.86, 0.16, 0.14))
        _draw_rect(img, gx - 0.052, gy - 0.004, gx - 0.015, gy + 0.020, (0.86, 0.95, 1.0))
        _draw_rect(img, gx - 0.008, gy - 0.004, gx + 0.015, gy + 0.020, (0.86, 0.95, 1.0))
        _draw_rect(img, gx + 0.022, gy - 0.004, gx + 0.052, gy + 0.020, (0.86, 0.95, 1.0))

    # Stylized red-jacket skier on red skis (lower-left foreground)
    _draw_polygon(img, [(0.08, 0.19), (0.39, 0.11), (0.40, 0.125), (0.09, 0.205)], (0.88, 0.16, 0.14))
    _draw_polygon(img, [(0.13, 0.16), (0.44, 0.08), (0.45, 0.095), (0.14, 0.175)], (0.88, 0.16, 0.14))
    _draw_polygon(img, [(0.16, 0.29), (0.28, 0.28), (0.25, 0.18), (0.19, 0.19)], (0.11, 0.16, 0.30))  # blue pants
    _draw_polygon(img, [(0.13, 0.31), (0.26, 0.42), (0.33, 0.38), (0.23, 0.28)], (0.94, 0.24, 0.20))  # red jacket
    _draw_circle(img, 0.28, 0.45, 0.042, 0.038, (0.95, 0.72, 0.58))  # face
    _draw_circle(img, 0.275, 0.465, 0.044, 0.025, (0.11, 0.16, 0.30))  # helmet
    _draw_rect(img, 0.27, 0.442, 0.32, 0.460, (0.78, 0.93, 1.0))  # goggles
    _draw_rect(img, 0.12, 0.33, 0.38, 0.342, (0.55, 0.62, 0.70))  # ski poles

    # Poster typography matching reference
    _draw_text_centered(img, "SNOW RESORT", 0.93, 3, (0.12, 0.18, 0.25))
    _draw_text_centered(img, "THE BEST", 0.85, 5, (0.12, 0.18, 0.25))
    _draw_text_centered(img, "WINTER", 0.77, 10, (0.94, 0.32, 0.28))
    _draw_text_centered(img, "SKI TRIP", 0.67, 8, (0.11, 0.20, 0.30))
    _draw_text_centered(img, "SKITRIP.CN", 0.06, 3, (0.16, 0.20, 0.26))

    # Thin cream border
    border = (uu < 0.03) | (uu > 0.97) | (vv < 0.025) | (vv > 0.975)
    img[border, :3] = np.array([0.96, 0.95, 0.93], dtype=np.float32)

    return make_packed_image("Tex_Ski_Billboard", img, colorspace='sRGB')


def paint_sign_texture(name, bg_srgb, fg_srgb, lines, scale_px=5, extra=False):
    if name in bpy.data.images:
        return bpy.data.images[name]
    W, H = 512, 256
    img = np.ones((H, W, 4), dtype=np.float32)
    img[:, :, :3] = np.array(bg_srgb, dtype=np.float32)
    n = len(lines)
    for idx, line in enumerate(lines):
        cy = (idx + 0.5) / n
        _draw_text_centered(img, line, 1.0 - cy, scale_px, fg_srgb, font=(dict(_FONT_5X7, **_FONT_EXTRA) if extra else None))
    return make_packed_image(name, img, colorspace='sRGB')


def _box_to_bm(bm, center, size_xyz, mat_idx=0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    cx, cy, cz = center
    sx, sy, sz = size_xyz
    for v in ret["verts"]:
        v.co.x = v.co.x * sx + cx
        v.co.y = v.co.y * sy + cy
        v.co.z = v.co.z * sz + cz
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx
    return ret["verts"]


def build_billboard(collection, location, rot_z=0.0):
    """Builds the freestanding ski-trip billboard with posts placed cleanly OUTSIDE the poster."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Wooden backing frame (width = 0.40, height = 0.50)
    _box_to_bm(bm, (0.0, 0.008, 0.53), (0.40, 0.022, 0.50), mat_idx=1)

    # Two sturdy dark metal posts placed cleanly OUTSIDE the poster on the sides (sx = ±0.197, fitted by hand in Blender)
    for sx in (-0.197, 0.197):
        _box_to_bm(bm, (sx, 0.008, 0.395), (0.026, 0.026, 0.79), mat_idx=0)
        _box_to_bm(bm, (sx, 0.008, 0.015), (0.052, 0.052, 0.030), mat_idx=0)

    # Front UV-mapped poster plane facing -Y (completely clear of posts!)
    w, h = 0.18, 0.225
    zc = 0.53
    y_p = -0.012
    v0 = bm.verts.new((-w, y_p, zc - h))
    v1 = bm.verts.new(( w, y_p, zc - h))
    v2 = bm.verts.new(( w, y_p, zc + h))
    v3 = bm.verts.new((-w, y_p, zc + h))
    f_pos = bm.faces.new([v0, v1, v2, v3])
    f_pos.material_index = 2
    f_pos.loops[0][uv_layer].uv = (0.0, 0.0)
    f_pos.loops[1][uv_layer].uv = (1.0, 0.0)
    f_pos.loops[2][uv_layer].uv = (1.0, 1.0)
    f_pos.loops[3][uv_layer].uv = (0.0, 1.0)

    # Overhead floodlight hood (lifted above poster so it casts light without blocking)
    # (lowered onto the top edge of the poster, positions taken from the hand-fitted billboard in film.blend)
    _box_to_bm(bm, (0.0, -0.032, 0.7696), (0.34, 0.060, 0.016), mat_idx=0)
    _box_to_bm(bm, (0.0, -0.039, 0.7596), (0.30, 0.025, 0.008), mat_idx=3)

    obj, _ = finalize_mesh(bm, "Billboard_Ski_Mesh", "Billboard_Ski", collection, smooth=False)
    bm.free()
    obj.location = location
    obj.rotation_euler = (0.0, 0.0, rot_z)

    poster_img = paint_ski_billboard_texture()
    obj.data.materials.append(get_matte_material("Mat_Metal_Dark", (0.14, 0.15, 0.18), rough=0.45, metallic=0.85))
    obj.data.materials.append(get_wood_material("Mat_Billboard_Wood", (0.42, 0.29, 0.18), (0.58, 0.41, 0.26)))
    obj.data.materials.append(get_image_material("Mat_Ski_Billboard_Poster", poster_img, rough=0.38, emit_strength=0.85))
    obj.data.materials.append(get_emissive_material("Mat_Warm_Floodlight", (1.0, 0.92, 0.78), strength=9.0))
    return obj


def build_chinese_lantern(collection, name, location, color_srgb=(0.88, 0.08, 0.06), scale=1.0):
    bm = bmesh.new()
    ret = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.024 * scale)
    for v in ret["verts"]:
        rib = 1.0 + 0.07 * math.cos(8.0 * math.atan2(v.co.y, v.co.x))
        v.co.x *= rib
        v.co.y *= rib
        v.co.z *= 1.25
        for f in v.link_faces:
            f.material_index = 0
    _box_to_bm(bm, (0.0, 0.0, 0.032 * scale), (0.020 * scale, 0.020 * scale, 0.007 * scale), mat_idx=1)
    _box_to_bm(bm, (0.0, 0.0, -0.032 * scale), (0.020 * scale, 0.020 * scale, 0.007 * scale), mat_idx=1)
    _box_to_bm(bm, (0.0, 0.0, -0.048 * scale), (0.006 * scale, 0.006 * scale, 0.024 * scale), mat_idx=1)

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=True)
    bm.free()
    obj.location = location
    obj.data.materials.append(get_emissive_material(f"Mat_Lantern_{name}", color_srgb, strength=5.5))
    obj.data.materials.append(get_matte_material("Mat_Lantern_Gold", (0.85, 0.64, 0.16), rough=0.35, metallic=0.85))
    return obj


def build_garland_string(collection, name, p0, p1, sag=0.04, n_bulbs=10, colors=None):
    if colors is None:
        colors = [(1.0, 0.78, 0.30), (0.95, 0.25, 0.18), (0.20, 0.85, 0.45), (0.25, 0.65, 1.0)]
    bm = bmesh.new()
    v_p0 = Vector(p0)
    v_p1 = Vector(p1)

    # Wire segments
    n_wire = 20
    prev_ring = None
    for i in range(n_wire + 1):
        t = i / n_wire
        c = v_p0.lerp(v_p1, t) - Vector((0.0, 0.0, sag * 4.0 * t * (1.0 - t)))
        ring = [bm.verts.new(c + Vector((dx, 0.0, dz))) for dx, dz in ((-0.0015, 0), (0, 0.0015), (0.0015, 0), (0, -0.0015))]
        if prev_ring is not None:
            for k in range(4):
                kn = (k + 1) % 4
                nf = bm.faces.new([prev_ring[k], prev_ring[kn], ring[kn], ring[k]])
                nf.material_index = 0
        prev_ring = ring

    for b in range(n_bulbs):
        t = (b + 0.5) / n_bulbs
        c = v_p0.lerp(v_p1, t) - Vector((0.0, 0.0, sag * 4.0 * t * (1.0 - t) + 0.006))
        ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.0065)
        m_idx = 1 + (b % len(colors))
        for v in ret["verts"]:
            v.co += c
            for f in v.link_faces:
                f.material_index = m_idx

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=True)
    bm.free()
    obj.data.materials.append(get_matte_material("Mat_Wire_Black", (0.05, 0.05, 0.06), rough=0.7))
    for ci, col in enumerate(colors):
        obj.data.materials.append(get_emissive_material(f"Mat_Bulb_{ci}", col, strength=7.5))
    return obj


def build_beijing_taxi(collection, name_prefix="Beijing_Taxi", location=(0.0, 0.0, 0.0), rot_z=0.0):
    """
    Bright red Beijing taxi (~0.46m long) facing -Y forward.
    Returns dict: {"root", "door_RR", "wheels", "headlight_L", "headlight_R"}.
    """
    root = bpy.data.objects.new(name_prefix + "_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.04
    root.location = location
    root.rotation_euler = (0.0, 0.0, rot_z)
    collection.objects.link(root)

    # Body Shell (leave rear-right passenger opening clear!)
    bm = bmesh.new()
    # Floor pan & lower bumpers
    _box_to_bm(bm, (0.0, 0.0, 0.028), (0.190, 0.440, 0.020), mat_idx=3)  # dark underbody
    _box_to_bm(bm, (0.0, -0.222, 0.042), (0.194, 0.022, 0.032), mat_idx=0)  # front bumper
    _box_to_bm(bm, (0.0, 0.222, 0.042), (0.194, 0.022, 0.032), mat_idx=0)   # rear bumper
    # Front hood & engine bay
    _box_to_bm(bm, (0.0, -0.155, 0.062), (0.188, 0.130, 0.054), mat_idx=0)
    # Trunk
    _box_to_bm(bm, (0.0, 0.170, 0.066), (0.188, 0.100, 0.060), mat_idx=0)
    # Left full flank (solid red lower + silver pillar + windows)
    _box_to_bm(bm, (0.088, 0.010, 0.065), (0.016, 0.230, 0.058), mat_idx=0)
    _box_to_bm(bm, (0.088, 0.010, 0.118), (0.012, 0.200, 0.048), mat_idx=2)
    # Right side: front door stays closed (y from -0.095 to -0.005), rear door opening is y in [-0.002, +0.112]!
    _box_to_bm(bm, (-0.088, -0.050, 0.065), (0.016, 0.095, 0.058), mat_idx=0)
    _box_to_bm(bm, (-0.088, -0.050, 0.118), (0.012, 0.090, 0.048), mat_idx=2)
    # Silver roof & pillars + TAXI sign
    _box_to_bm(bm, (0.0, 0.018, 0.146), (0.172, 0.215, 0.014), mat_idx=1)
    _box_to_bm(bm, (0.0, -0.092, 0.118), (0.172, 0.016, 0.056), mat_idx=2)  # windshield
    _box_to_bm(bm, (0.0, 0.125, 0.118), (0.172, 0.016, 0.054), mat_idx=2)   # rear window
    # Pillars (A, B, C)
    for px in (-0.082, 0.082):
        for py in (-0.090, -0.005, 0.118):
            _box_to_bm(bm, (px, py, 0.118), (0.016, 0.016, 0.056), mat_idx=1)
    # Interior seats (dark charcoal so opening door reveals real interior)
    _box_to_bm(bm, (0.0, -0.035, 0.052), (0.150, 0.040, 0.042), mat_idx=3)
    _box_to_bm(bm, (0.0, 0.065, 0.052), (0.150, 0.040, 0.042), mat_idx=3)
    # TAXI roof light
    _box_to_bm(bm, (0.0, -0.010, 0.162), (0.072, 0.030, 0.020), mat_idx=4)
    # Headlights & Taillights
    _box_to_bm(bm, (0.065, -0.223, 0.065), (0.038, 0.010, 0.022), mat_idx=4)
    _box_to_bm(bm, (-0.065, -0.223, 0.065), (0.038, 0.010, 0.022), mat_idx=4)
    _box_to_bm(bm, (0.068, 0.223, 0.068), (0.036, 0.010, 0.020), mat_idx=5)
    _box_to_bm(bm, (-0.068, 0.223, 0.068), (0.036, 0.010, 0.020), mat_idx=5)

    body_obj, _ = finalize_mesh(bm, name_prefix + "_Body_Mesh", name_prefix + "_Body", collection, smooth=False)
    bm.free()
    body_obj.parent = root
    b_bev = body_obj.modifiers.new("Bevel", 'BEVEL')
    b_bev.width = 0.004
    b_bev.segments = 2

    mat_red = get_matte_material("Mat_Taxi_Red", (0.76, 0.045, 0.042), rough=0.18, bump_str=0.01, coat=0.75)
    mat_silver = get_matte_material("Mat_Taxi_Silver", (0.76, 0.78, 0.81), rough=0.25, bump_str=0.02, metallic=0.75)
    mat_glass = get_glass_material("Mat_Taxi_Glass", (0.20, 0.24, 0.28), rough=0.06, trans=0.65, alpha=0.55)
    mat_dark = get_matte_material("Mat_Taxi_Interior", (0.05, 0.05, 0.06), rough=0.85)
    mat_head = get_emissive_material("Mat_Taxi_Headlight", (1.0, 0.94, 0.76), strength=10.0)
    mat_tail = get_emissive_material("Mat_Taxi_Taillight", (1.0, 0.08, 0.06), strength=6.0)
    for m in (mat_red, mat_silver, mat_glass, mat_dark, mat_head, mat_tail):
        body_obj.data.materials.append(m)

    # Hinged Rear-Right Door (hinge at x=-0.090, y=0.000; extends toward +Y)
    bm_d = bmesh.new()
    _box_to_bm(bm_d, (0.0, 0.058, 0.066), (0.018, 0.116, 0.062), mat_idx=0)
    _box_to_bm(bm_d, (0.0, 0.058, 0.118), (0.014, 0.106, 0.048), mat_idx=2)
    _box_to_bm(bm_d, (0.0, 0.058, 0.140), (0.016, 0.112, 0.012), mat_idx=1)
    _box_to_bm(bm_d, (0.0, 0.112, 0.118), (0.016, 0.014, 0.052), mat_idx=1)
    _box_to_bm(bm_d, (-0.010, 0.092, 0.078), (0.008, 0.022, 0.007), mat_idx=1)  # door handle
    door_obj, _ = finalize_mesh(bm_d, name_prefix + "_DoorRR_Mesh", name_prefix + "_DoorRR", collection, smooth=False)
    bm_d.free()
    door_obj.parent = root
    door_obj.location = (-0.088, 0.000, 0.0)
    for m in (mat_red, mat_silver, mat_glass):
        door_obj.data.materials.append(m)

    # 4 Wheels
    wheels = []
    wheel_coords = [
        ("FL", (0.092, -0.145, 0.032)),
        ("FR", (-0.092, -0.145, 0.032)),
        ("RL", (0.092, 0.145, 0.032)),
        ("RR", (-0.092, 0.145, 0.032)),
    ]
    mat_tire = get_matte_material("Mat_Taxi_Tire", (0.05, 0.05, 0.055), rough=0.82)
    for wname, wpos in wheel_coords:
        bm_w = bmesh.new()
        ret = bmesh.ops.create_cone(bm_w, cap_ends=True, cap_tris=False, segments=20, radius1=0.032, radius2=0.032, depth=0.024)
        for v in ret["verts"]:
            v.co = Vector((v.co.z, v.co.x, v.co.y))
            for f in v.link_faces:
                f.material_index = 0
        ret_hub = bmesh.ops.create_cone(bm_w, cap_ends=True, cap_tris=False, segments=14, radius1=0.018, radius2=0.018, depth=0.026)
        for v in ret_hub["verts"]:
            v.co = Vector((v.co.z, v.co.x, v.co.y))
            for f in v.link_faces:
                f.material_index = 1
        wobj, _ = finalize_mesh(bm_w, f"{name_prefix}_Wheel_{wname}_Mesh", f"{name_prefix}_Wheel_{wname}", collection, smooth=True)
        bm_w.free()
        wobj.parent = root
        wobj.location = wpos
        wobj.data.materials.append(mat_tire)
        wobj.data.materials.append(mat_silver)
        wheels.append(wobj)

    return {"root": root, "door_RR": door_obj, "wheels": wheels}

def add_upturned_roof_to_bm(bm, cx, cy, sx, sy, z_base, thick, up_turn, ridge, mat_idx, nx=8, ny=6):
    """Procedurally creates a watertight curved pagoda roof slab without edge subdivision."""
    top_verts = []
    bot_verts = []
    half_x = sx * 0.5
    half_y = sy * 0.5

    for iy in range(ny + 1):
        ty = (iy / ny) * 2.0 - 1.0  # -1 .. +1
        y_rel = ty * half_y
        y_world = cy + y_rel
        r_val = ridge * (1.0 - min(1.0, abs(ty)))

        top_row = []
        bot_row = []
        for ix in range(nx + 1):
            tx = (ix / nx) * 2.0 - 1.0  # -1 .. +1
            x_rel = tx * half_x
            x_world = cx + x_rel
            u_val = up_turn * (abs(tx) ** 2.2)

            z_top = z_base + thick * 0.5 + u_val + r_val
            z_bot = z_base - thick * 0.5 + u_val + r_val

            top_row.append(bm.verts.new((x_world, y_world, z_top)))
            bot_row.append(bm.verts.new((x_world, y_world, z_bot)))
        top_verts.append(top_row)
        bot_verts.append(bot_row)

    # Top & bottom faces
    for iy in range(ny):
        for ix in range(nx):
            f_top = bm.faces.new([top_verts[iy][ix], top_verts[iy + 1][ix], top_verts[iy + 1][ix + 1], top_verts[iy][ix + 1]])
            f_top.material_index = mat_idx
            f_bot = bm.faces.new([bot_verts[iy][ix], bot_verts[iy][ix + 1], bot_verts[iy + 1][ix + 1], bot_verts[iy + 1][ix]])
            f_bot.material_index = mat_idx

    # Side skirts
    for ix in range(nx):
        f_front = bm.faces.new([bot_verts[0][ix], bot_verts[0][ix + 1], top_verts[0][ix + 1], top_verts[0][ix]])
        f_front.material_index = mat_idx
        f_back = bm.faces.new([bot_verts[ny][ix + 1], bot_verts[ny][ix], top_verts[ny][ix], top_verts[ny][ix + 1]])
        f_back.material_index = mat_idx

    for iy in range(ny):
        f_left = bm.faces.new([bot_verts[iy + 1][0], bot_verts[iy][0], top_verts[iy][0], top_verts[iy + 1][0]])
        f_left.material_index = mat_idx
        f_right = bm.faces.new([bot_verts[iy][nx], bot_verts[iy + 1][nx], top_verts[iy + 1][nx], top_verts[iy][nx]])
        f_right.material_index = mat_idx

def build_chinese_arch(collection, name="Chinese_Arch", location=(0.0, 0.0, 0.0), rot_z=0.0):
    bm = bmesh.new()
    # Two red pillars + stone bases
    for sx in (-0.12, 0.12):
        _box_to_bm(bm, (sx, 0.0, 0.016), (0.044, 0.044, 0.032), mat_idx=2)
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.016, radius2=0.014, depth=0.22)
        for v in ret["verts"]:
            v.co += Vector((sx, 0.0, 0.14))
            for f in v.link_faces:
                f.material_index = 0
    # Crossbeams (overlap the pillars so nothing floats)
    _box_to_bm(bm, (0.0, 0.0, 0.200), (0.28, 0.024, 0.020), mat_idx=0)   # lower tie beam
    _box_to_bm(bm, (0.0, 0.0, 0.232), (0.31, 0.032, 0.030), mat_idx=0)   # main beam
    _box_to_bm(bm, (0.0, 0.0, 0.258), (0.27, 0.026, 0.024), mat_idx=1)   # gold plaque, sits on main beam
    # Short posts / bracket blocks carrying the roof overhang
    for sx in (-0.12, 0.12):
        _box_to_bm(bm, (sx, 0.0, 0.262), (0.030, 0.036, 0.050), mat_idx=0)
    for sx in (-0.17, 0.17):
        _box_to_bm(bm, (sx, 0.0, 0.269), (0.028, 0.040, 0.062), mat_idx=0)

    # Curved upturned pagoda roof (underside rests on posts/plaque) + snow cap directly on top
    add_upturned_roof_to_bm(bm, cx=0.0, cy=0.0, sx=0.42, sy=0.14, z_base=0.242, thick=0.020, up_turn=0.045, ridge=0.038, mat_idx=3, nx=8, ny=6)
    add_upturned_roof_to_bm(bm, cx=0.0, cy=0.0, sx=0.40, sy=0.13, z_base=0.257, thick=0.012, up_turn=0.045, ridge=0.038, mat_idx=4, nx=8, ny=6)

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.location = location
    obj.rotation_euler = (0.0, 0.0, rot_z)
    obj.data.materials.append(get_matte_material("Mat_Chinese_Red", (0.62, 0.045, 0.040), rough=0.45))
    obj.data.materials.append(get_matte_material("Mat_Chinese_Gold", (0.86, 0.65, 0.16), rough=0.35, metallic=0.85))
    obj.data.materials.append(get_matte_material("Mat_Stone_Plinth", (0.58, 0.57, 0.56), rough=0.85))
    obj.data.materials.append(get_matte_material("Mat_Slate_Tile", (0.18, 0.20, 0.24), rough=0.68))
    obj.data.materials.append(get_snow_material())
    return obj


def build_bonsai_leafless(collection, name="Bonsai_Leafless", location=(0.0, 0.0, 0.0)):
    """Sculptural gnarled leafless winter bonsai tree in ceramic pot (~0.36m tall)."""
    bm = bmesh.new()

    # Ceramic shallow bonsai pot + snow mound
    ret_pot = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=20, radius1=0.095, radius2=0.115, depth=0.048)
    for v in ret_pot["verts"]:
        v.co += Vector((0.0, 0.0, 0.024))
        for f in v.link_faces:
            f.material_index = 0
    ret_snow = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.095)
    for v in ret_snow["verts"]:
        v.co.z = 0.044 + max(0.0, v.co.z) * 0.25
        for f in v.link_faces:
            f.material_index = 2

    def add_branch(pts, r0, r1, mat_i=1):
        segs = 8
        prev = None
        for i, p in enumerate(pts):
            t = i / max(1, len(pts) - 1)
            r = r0 * (1.0 - t) + r1 * t
            tangent = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            ref = Vector((1, 0, 0)) if abs(tangent.x) < 0.8 else Vector((0, 1, 0))
            tx = tangent.cross(ref).normalized()
            ty = tangent.cross(tx).normalized()
            ring = []
            for k in range(segs):
                th = 2.0 * math.pi * k / segs
                ring.append(bm.verts.new(p + (tx * math.cos(th) + ty * math.sin(th)) * r))
            if prev is not None:
                for k in range(segs):
                    kn = (k + 1) % segs
                    nf = bm.faces.new([prev[k], prev[kn], ring[kn], ring[k]])
                    nf.material_index = mat_i
            prev = ring

    # Gnarled main trunk
    trunk = [
        Vector((0.00, 0.00, 0.045)),
        Vector((-0.025, 0.010, 0.110)),
        Vector((0.020, -0.012, 0.185)),
        Vector((-0.015, 0.008, 0.265)),
        Vector((0.012, 0.000, 0.340)),
    ]
    add_branch(trunk, 0.028, 0.008)

    # Bare twisting branches + fine twigs
    branches = [
        ([Vector((-0.015, 0.005, 0.13)), Vector((-0.085, -0.020, 0.165)), Vector((-0.145, -0.030, 0.205))], 0.014, 0.003),
        ([Vector((0.018, -0.010, 0.19)), Vector((0.095, 0.025, 0.225)), Vector((0.155, 0.040, 0.260))], 0.013, 0.003),
        ([Vector((-0.012, 0.008, 0.26)), Vector((-0.070, 0.055, 0.305)), Vector((-0.110, 0.085, 0.345))], 0.010, 0.0025),
        ([Vector((0.012, 0.000, 0.31)), Vector((0.055, -0.045, 0.355)), Vector((0.090, -0.065, 0.385))], 0.008, 0.002),
        ([Vector((-0.085, -0.020, 0.165)), Vector((-0.115, 0.035, 0.215))], 0.006, 0.002),
        ([Vector((0.095, 0.025, 0.225)), Vector((0.110, -0.035, 0.275))], 0.006, 0.002),
    ]
    for b_pts, r0, r1 in branches:
        add_branch(b_pts, r0, r1)

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=True)
    bm.free()
    obj.location = location
    obj.data.materials.append(get_matte_material("Mat_Bonsai_Pot", (0.16, 0.22, 0.28), rough=0.38))
    obj.data.materials.append(get_wood_material("Mat_Bonsai_Bark", (0.14, 0.10, 0.08), (0.26, 0.20, 0.16), grain_scale=60.0, rough=0.88, bump_str=0.25))
    obj.data.materials.append(get_snow_material())
    return obj


def build_pine_tree(collection, name, location, height=0.36, snow_covered=True):
    bm = bmesh.new()
    # Trunk
    ret_t = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=height * 0.055, radius2=height * 0.025, depth=height * 0.32)
    for v in ret_t["verts"]:
        v.co += Vector((0.0, 0.0, height * 0.16))
        for f in v.link_faces:
            f.material_index = 0

    # Tiered boughs + snow caps
    tiers = 4
    for i in range(tiers):
        t = i / tiers
        z_bot = height * (0.18 + 0.19 * i)
        r_b = height * (0.28 * (1.0 - 0.58 * t))
        h_c = height * (0.30 * (1.0 - 0.35 * t))
        ret_c = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=r_b, radius2=0.004, depth=h_c)
        for v in ret_c["verts"]:
            v.co += Vector((0.0, 0.0, z_bot + h_c * 0.5))
            for f in v.link_faces:
                f.material_index = 1
        if snow_covered:
            ret_s = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=r_b * 0.85, radius2=0.005, depth=h_c * 0.56)
            for v in ret_s["verts"]:
                v.co += Vector((0.0, 0.0, z_bot + h_c * 0.69))
                for f in v.link_faces:
                    f.material_index = 2

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.location = location
    obj.data.materials.append(get_wood_material("Mat_Pine_Trunk", (0.20, 0.13, 0.08), (0.30, 0.20, 0.13)))
    obj.data.materials.append(get_matte_material("Mat_Pine_Foliage", (0.09, 0.26, 0.16), rough=0.86, bump_str=0.20))
    if snow_covered:
        obj.data.materials.append(get_snow_material())
    return obj


def build_gingerbread_chalet(collection, name="Gingerbread_Chalet", location=(0.0, 0.0, 0.0), rot_z=0.0):
    """Cozy ski resort gingerbread chalet with icing snow roof, candy pillars & glowing windows."""
    bm = bmesh.new()
    # Biscuit-brown walls
    _box_to_bm(bm, (0.0, 0.0, 0.14), (0.42, 0.34, 0.28), mat_idx=0)
    # Stone chimney
    _box_to_bm(bm, (0.14, 0.08, 0.36), (0.065, 0.065, 0.16), mat_idx=4)
    # Pitched roof + thick icing-snow blanket
    for side in (-1.0, 1.0):
        for mat_i, z_off, th in ((0, 0.34, 0.024), (1, 0.358, 0.022)):
            ret = bmesh.ops.create_cube(bm, size=1.0)
            for v in ret["verts"]:
                lx = v.co.x * 0.28
                ly = v.co.y * 0.42
                lz = v.co.z * th
                ang = side * math.radians(34.0)
                rx = lx * math.cos(ang) - lz * math.sin(ang) + side * 0.115
                rz = lx * math.sin(ang) + lz * math.cos(ang) + z_off
                v.co = Vector((rx, ly, rz))
                for f in v.link_faces:
                    f.material_index = mat_i

    # Candy-cane red & white corner columns
    for sx in (-0.215, 0.215):
        for sy in (-0.175, 0.175):
            for k in range(7):
                _box_to_bm(bm, (sx, sy, 0.02 + k * 0.038), (0.026, 0.026, 0.038), mat_idx=2 if k % 2 == 0 else 1)

    # Glowing warm windows & arched door trim
    _box_to_bm(bm, (0.0, -0.172, 0.095), (0.085, 0.012, 0.15), mat_idx=0)
    _box_to_bm(bm, (0.0, -0.176, 0.13), (0.038, 0.008, 0.038), mat_idx=3)
    for wx in (-0.13, 0.13):
        _box_to_bm(bm, (wx, -0.173, 0.14), (0.068, 0.010, 0.068), mat_idx=3)
        _box_to_bm(bm, (wx, -0.176, 0.14), (0.078, 0.006, 0.012), mat_idx=1)
    for wy in (-0.07, 0.07):
        _box_to_bm(bm, (-0.213, wy, 0.14), (0.010, 0.072, 0.072), mat_idx=3)
        _box_to_bm(bm, (0.213, wy, 0.14), (0.010, 0.072, 0.072), mat_idx=3)

    # Peppermint candy discs on gable
    for cx, cz in ((0.0, 0.34), (-0.09, 0.28), (0.09, 0.28)):
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.024, radius2=0.024, depth=0.012)
        for v in ret["verts"]:
            v.co = Vector((v.co.x + cx, -0.178 + v.co.z, v.co.y + cz))
            for f in v.link_faces:
                f.material_index = 2

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.location = location
    obj.rotation_euler = (0.0, 0.0, rot_z)
    obj.data.materials.append(get_wood_material("Mat_Gingerbread", (0.38, 0.18, 0.075), (0.54, 0.28, 0.12), grain_scale=45.0, rough=0.78))
    obj.data.materials.append(get_snow_material())
    obj.data.materials.append(get_matte_material("Mat_Candy_Red", (0.85, 0.09, 0.09), rough=0.28, coat=0.4))
    obj.data.materials.append(get_emissive_material("Mat_Chalet_Window", (1.0, 0.78, 0.35), strength=6.5))
    obj.data.materials.append(get_matte_material("Mat_Chimney_Stone", (0.42, 0.40, 0.38), rough=0.88))
    return obj


def build_chairlift_seat(collection, name_prefix="Chairlift", location=(0.0, 0.0, 0.0)):
    """Open 2-seat ski chairlift carrier with hinged safety bar."""
    root = bpy.data.objects.new(name_prefix + "_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.04
    root.location = location
    collection.objects.link(root)

    bm = bmesh.new()
    _box_to_bm(bm, (0.0, 0.055, 0.128), (0.016, 0.016, 0.264), mat_idx=0)
    _box_to_bm(bm, (0.0, 0.032, 0.255), (0.022, 0.064, 0.018), mat_idx=0)
    _box_to_bm(bm, (0.0, 0.0225, 0.002), (0.016, 0.065, 0.008), mat_idx=0)
    # Wooden seat slats & red backrest cushion
    for sy in (-0.030, -0.005, 0.020):
        _box_to_bm(bm, (0.0, sy, 0.008), (0.165, 0.020, 0.008), mat_idx=1)
    _box_to_bm(bm, (0.0, 0.042, 0.070), (0.165, 0.018, 0.068), mat_idx=2)

    seat_obj, _ = finalize_mesh(bm, name_prefix + "_Seat_Mesh", name_prefix + "_Seat", collection, smooth=False)
    bm.free()
    seat_obj.parent = root

    mat_metal = get_matte_material("Mat_Lift_Metal", (0.18, 0.20, 0.24), rough=0.35, metallic=0.85)
    mat_wood = get_wood_material("Mat_Lift_Wood", (0.42, 0.26, 0.14), (0.58, 0.38, 0.22))
    mat_red = get_matte_material("Mat_Lift_Red", (0.82, 0.12, 0.10), rough=0.45)
    for m in (mat_metal, mat_wood, mat_red):
        seat_obj.data.materials.append(m)

    bm_b = bmesh.new()
    _box_to_bm(bm_b, (-0.080, -0.052, 0.0), (0.008, 0.105, 0.008), mat_idx=0)
    _box_to_bm(bm_b, (0.080, -0.052, 0.0), (0.008, 0.105, 0.008), mat_idx=0)
    _box_to_bm(bm_b, (0.0, -0.102, 0.0), (0.168, 0.010, 0.010), mat_idx=0)
    bar_obj, _ = finalize_mesh(bm_b, name_prefix + "_Bar_Mesh", name_prefix + "_SafetyBar", collection, smooth=False)
    bm_b.free()
    bar_obj.parent = root
    bar_obj.location = (0.0, 0.042, 0.063)
    bar_obj.data.materials.append(mat_metal)

    return root, bar_obj


def build_wooden_sled(collection, name="Wooden_Sled", location=(0.0, 0.0, 0.0)):
    """Classic wooden sled with curved steel runners (~0.18m long x 0.095m wide)."""
    root = bpy.data.objects.new(name + "_Root", None)
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.03
    root.location = location
    collection.objects.link(root)

    bm = bmesh.new()
    # 4 top wooden deck slats (z = 0.028)
    for sx in (-0.032, -0.011, 0.011, 0.032):
        _box_to_bm(bm, (sx, 0.008, 0.028), (0.016, 0.145, 0.005), mat_idx=0)
    # Crossbars & vertical struts
    for sy in (-0.038, 0.042):
        _box_to_bm(bm, (0.0, sy, 0.022), (0.082, 0.012, 0.006), mat_idx=0)
        for sx in (-0.036, 0.036):
            _box_to_bm(bm, (sx, sy, 0.013), (0.007, 0.008, 0.018), mat_idx=1)

    # Curved steel runners along left & right edges (front curves up at -Y!)
    for sx in (-0.036, 0.036):
        pts = [
            Vector((sx, 0.075, 0.003)),
            Vector((sx, 0.020, 0.003)),
            Vector((sx, -0.045, 0.003)),
            Vector((sx, -0.072, 0.012)),
            Vector((sx, -0.088, 0.028)),
            Vector((sx, -0.078, 0.044)),
        ]
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            mid = 0.5 * (p0 + p1)
            seg_len = (p1 - p0).length
            ang = math.atan2(p1.z - p0.z, -(p1.y - p0.y))
            ret = bmesh.ops.create_cube(bm, size=1.0)
            for v in ret["verts"]:
                lx, ly, lz = v.co.x * 0.006, v.co.y * (seg_len + 0.003), v.co.z * 0.005
                ry = ly * math.cos(ang) - lz * math.sin(ang)
                rz = ly * math.sin(ang) + lz * math.cos(ang)
                v.co = Vector((lx + mid.x, ry + mid.y, rz + mid.z))
                for f in v.link_faces:
                    f.material_index = 1

    # Front wooden crossbar handle
    _box_to_bm(bm, (0.0, -0.078, 0.044), (0.078, 0.008, 0.008), mat_idx=2)

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.parent = root
    obj.data.materials.append(get_wood_material("Mat_Sled_Oak", (0.48, 0.28, 0.13), (0.68, 0.44, 0.22)))
    obj.data.materials.append(get_matte_material("Mat_Sled_Steel", (0.55, 0.58, 0.62), rough=0.25, metallic=0.90))
    obj.data.materials.append(get_matte_material("Mat_Sled_RedTrim", (0.78, 0.12, 0.10), rough=0.45))
    return root


def build_cocoa_mug(collection, name, location, ceramic_srgb=(0.86, 0.30, 0.22)):
    """Ceramic hot cocoa mug (~0.022m tall) with cocoa, whipped cream & mini marshmallows."""
    bm = bmesh.new()
    # Outer cup + hollow rim
    n_seg = 18
    r_out, r_in, h = 0.011, 0.0092, 0.022
    bot_out = [bm.verts.new((r_out * math.cos(2 * math.pi * k / n_seg), r_out * math.sin(2 * math.pi * k / n_seg), 0.0)) for k in range(n_seg)]
    top_out = [bm.verts.new((r_out * math.cos(2 * math.pi * k / n_seg), r_out * math.sin(2 * math.pi * k / n_seg), h)) for k in range(n_seg)]
    top_in = [bm.verts.new((r_in * math.cos(2 * math.pi * k / n_seg), r_in * math.sin(2 * math.pi * k / n_seg), h)) for k in range(n_seg)]
    bot_in = [bm.verts.new((r_in * math.cos(2 * math.pi * k / n_seg), r_in * math.sin(2 * math.pi * k / n_seg), 0.004)) for k in range(n_seg)]

    for k in range(n_seg):
        kn = (k + 1) % n_seg
        for q in (
            [bot_out[k], bot_out[kn], top_out[kn], top_out[k]],
            [top_out[k], top_out[kn], top_in[kn], top_in[k]],
            [top_in[k], top_in[kn], bot_in[kn], bot_in[k]],
        ):
            nf = bm.faces.new(q)
            nf.material_index = 0

    bm.faces.new(list(reversed(bot_out))).material_index = 0
    bm.faces.new(bot_in).material_index = 0

    # Side handle
    for j in range(7):
        ang = -0.5 * math.pi + math.pi * j / 6.0
        hx = r_out + 0.0055 * math.cos(ang)
        hz = 0.011 + 0.0065 * math.sin(ang)
        _box_to_bm(bm, (hx, 0.0, hz), (0.0032, 0.0032, 0.0036), mat_idx=0)

    # Hot cocoa surface + cream + 3 mini marshmallows
    ret_c = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=r_in * 0.98, radius2=r_in * 0.98, depth=0.003)
    for v in ret_c["verts"]:
        v.co += Vector((0.0, 0.0, h - 0.004))
        for f in v.link_faces:
            f.material_index = 1

    ret_w = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.0055)
    for v in ret_w["verts"]:
        v.co.z *= 0.45
        v.co += Vector((0.0, 0.0, h - 0.002))
        for f in v.link_faces:
            f.material_index = 2

    for mx, my, mz in ((0.004, 0.003, h), (-0.004, -0.002, h + 0.0005), (0.001, -0.005, h)):
        ret_m = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.0020, radius2=0.0020, depth=0.0026)
        for v in ret_m["verts"]:
            v.co += Vector((mx, my, mz))
            for f in v.link_faces:
                f.material_index = 2

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=True)
    bm.free()
    obj.location = location
    obj.data.materials.append(get_matte_material(f"Mat_Mug_{name}", ceramic_srgb, rough=0.22, coat=0.6))
    obj.data.materials.append(get_matte_material("Mat_Hot_Cocoa", (0.14, 0.06, 0.03), rough=0.14))
    obj.data.materials.append(get_matte_material("Mat_Marshmallow", (0.96, 0.94, 0.90), rough=0.82))
    return obj

def build_street_lamp(collection, name, location):
    """Ornate cast-iron street lamp post with glowing warm lantern."""
    bm = bmesh.new()
    _box_to_bm(bm, (0.0, 0.0, 0.015), (0.040, 0.040, 0.030), mat_idx=0)
    # Pole
    ret_p = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.012, radius2=0.008, depth=0.34)
    for v in ret_p["verts"]:
        v.co += Vector((0.0, 0.0, 0.185))
        for f in v.link_faces:
            f.material_index = 0
    # Lantern housing & glass
    _box_to_bm(bm, (0.0, 0.0, 0.365), (0.036, 0.036, 0.048), mat_idx=1)
    _box_to_bm(bm, (0.0, 0.0, 0.395), (0.046, 0.046, 0.016), mat_idx=0)
    # Snow cap on top
    _box_to_bm(bm, (0.0, 0.0, 0.408), (0.042, 0.042, 0.012), mat_idx=2)

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.location = location
    obj.data.materials.append(get_matte_material("Mat_Lamp_Iron", (0.12, 0.13, 0.15), rough=0.5, metallic=0.85))
    obj.data.materials.append(get_emissive_material("Mat_Lamp_Glow", (1.0, 0.88, 0.62), strength=7.0))
    obj.data.materials.append(get_snow_material())
    return obj


def build_snow_bench(collection, name, location, rot_z=0.0):
    """Cozy wooden park bench with snow cushion."""
    bm = bmesh.new()
    # Cast iron legs
    for sx in (-0.065, 0.065):
        _box_to_bm(bm, (sx, 0.0, 0.024), (0.008, 0.045, 0.048), mat_idx=0)
    # Wooden slats
    for sy in (-0.016, 0.0, 0.016):
        _box_to_bm(bm, (0.0, sy, 0.048), (0.15, 0.012, 0.006), mat_idx=1)
    # Backrest
    _box_to_bm(bm, (0.0, 0.024, 0.075), (0.15, 0.006, 0.032), mat_idx=1)
    # Snow cushion
    _box_to_bm(bm, (0.0, 0.0, 0.056), (0.14, 0.042, 0.012), mat_idx=2)

    obj, _ = finalize_mesh(bm, name + "_Mesh", name, collection, smooth=False)
    bm.free()
    obj.location = location
    obj.rotation_euler = (0.0, 0.0, rot_z)
    obj.data.materials.append(get_matte_material("Mat_Bench_Iron", (0.14, 0.15, 0.17), rough=0.6, metallic=0.8))
    obj.data.materials.append(get_wood_material("Mat_Bench_Wood", (0.42, 0.28, 0.16), (0.58, 0.38, 0.24)))
    obj.data.materials.append(get_snow_material())
    return obj