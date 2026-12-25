"""Winter-resort props for scenes 3-6: fairy-tale gingerbread house, chalets, lift stations/towers, sled,
snow vehicles, ski gear, Christmas-market stalls, cafe veranda items."""
import math
import random
import bpy
import bmesh
from mathutils import Vector

from core.compat import finalize_mesh, kf_obj, set_key_interp
from core.materials import (
    get_snow_material, get_wood_material, get_matte_material, get_emissive_material, get_glass_material,
)
from core import timing
from assets.props_shared import _box_to_bm, add_upturned_roof_to_bm, build_chinese_lantern
from assets.props_extra import _finish, _cyl, _sphere, add_point_glow
from assets.people import _limb


# ------------------------------------------------------------------ shared building blocks
def _prism_roof(bm, cx, cy, z0, half_w, half_l, rise, thick, mat_top, mat_under=None):
    """Watertight gable roof (ridge along Y).  Cross-section is a closed 'inverted V' band of the given thickness,
    extruded along Y: no gaps at the ridge, overhang included in half_w / half_l.  Returns ridge z."""
    mat_under = mat_top if mat_under is None else mat_under
    ys = (cy - half_l, cy + half_l)
    t = thick
    # outer profile (x, z) : eave-left outer, ridge outer, eave-right outer, eave-right inner, ridge inner, eave-left inner
    prof = [(-half_w, z0), (0.0, z0 + rise), (half_w, z0), (half_w, z0 - t), (0.0, z0 + rise - t * 1.35), (-half_w, z0 - t)]
    rings = []
    for y in ys:
        rings.append([bm.verts.new((cx + x, y, z)) for x, z in prof])
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new([rings[0][i], rings[0][j], rings[1][j], rings[1][i]])
        f.material_index = mat_top if i in (0, 1) else mat_under
    bm.faces.new(rings[0][::-1]).material_index = mat_under
    bm.faces.new(rings[1]).material_index = mat_under
    return z0 + rise


def _icing_eave(bm, x, y0, y1, z_top, z_low, mat, rng, thick=0.011, n_drips=8):
    """Smooth royal icing over a straight roof edge along Y: a closed rounded band from z_top down to z_low with soft drips."""
    span = y1 - y0
    drips = [(y0 + span * (k + 0.5 + rng.uniform(-0.12, 0.12)) / n_drips, rng.uniform(0.012, 0.030), span / n_drips * rng.uniform(0.30, 0.38))
             for k in range(n_drips)]
    ny, m = 144, 16
    rings = []
    for i in range(ny + 1):
        u = i / ny
        y = y0 + span * u
        end = math.sqrt(max(0.0, 1.0 - max(0.0, 1.0 - min(u, 1.0 - u) * span / 0.012) ** 2))          # rounded ends
        end = max(0.05, end)
        zl = z_low - sum(L * math.exp(-abs((y - yc) / w) ** 2.6) for yc, L, w in drips) * end
        zc, hh = (z_top + zl) / 2.0, (z_top - zl) / 2.0
        ring = []
        for j in range(m):
            a = 2 * math.pi * j / m
            ca, sa = math.cos(a), math.sin(a)
            ring.append(bm.verts.new((x + thick * end * math.copysign(abs(ca) ** 0.7, ca), y, zc + hh * math.copysign(abs(sa) ** 0.8, sa))))
        rings.append(ring)
    faces = [bm.faces.new([a[j], a[(j + 1) % m], b[(j + 1) % m], b[j]]) for a, b in zip(rings, rings[1:]) for j in range(m)]
    faces += [bm.faces.new(rings[0][::-1]), bm.faces.new(rings[-1])]
    for f in faces:
        f.material_index = mat
        f.smooth = True


def _gumdrop(bm, p, r, mat, sq=0.75):
    ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    for v in ret["verts"]:
        v.co.z *= sq
        v.co += Vector(p)
        for f in v.link_faces:
            f.material_index = mat


def get_candy_cane_material():
    """Hard-candy cane: smooth glossy white sugar with a spiral red band and thin red pinstripes (driven by the tube's UVs:
    u = angle around the tube, v = length along it in metres)."""
    from core.compat import srgb_to_linear, set_bsdf, get_mat_tree
    from core.materials import _cached

    def _build():
        mat = bpy.data.materials.new("Mat_Candy_Cane_Spiral")
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        uv = nodes.new('ShaderNodeUVMap')
        sep = nodes.new('ShaderNodeSeparateXYZ')
        mu = nodes.new('ShaderNodeMath'); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = 3.0          # 3 spiral bands round the tube
        mv = nodes.new('ShaderNodeMath'); mv.operation = 'MULTIPLY'; mv.inputs[1].default_value = 1.0 / 0.024  # one wrap per 2.4 cm
        add = nodes.new('ShaderNodeMath'); add.operation = 'ADD'
        fr = nodes.new('ShaderNodeMath'); fr.operation = 'FRACT'
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.interpolation = 'CONSTANT'
        W = tuple(srgb_to_linear((0.97, 0.95, 0.93)))
        R = tuple(srgb_to_linear((0.82, 0.06, 0.08)))
        W = W[:3] + (1.0,); R = R[:3] + (1.0,)
        stops = [(0.00, R), (0.34, W), (0.52, R), (0.54, W), (0.62, R), (0.64, W), (0.72, R), (0.735, W)]
        els = ramp.color_ramp.elements
        els[0].position, els[0].color = stops[0]
        els[1].position, els[1].color = stops[1]
        for pos, col in stops[2:]:
            e = els.new(pos); e.color = col
        set_bsdf(bsdf, 'Roughness', 0.18)
        set_bsdf(bsdf, 'Coat Weight', 0.5)
        set_bsdf(bsdf, 'Specular IOR Level', 0.5)
        links.new(uv.outputs['UV'], sep.inputs['Vector'])
        links.new(sep.outputs['X'], mu.inputs[0])
        links.new(sep.outputs['Y'], mv.inputs[0])
        links.new(mu.outputs['Value'], add.inputs[0])
        links.new(mv.outputs['Value'], add.inputs[1])
        links.new(add.outputs['Value'], fr.inputs[0])
        links.new(fr.outputs['Value'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached("Mat_Candy_Cane_Spiral", _build)


def _candy_cane_smooth(bm, base, h, r, mat, hook_dir=1.0, hook_r=None, arc_deg=195.0, ns=14, seg_len=0.0015, uv_scale=1.0):
    """One continuous smooth tube: straight shaft of height h, then a round J-hook (centre-line radius hook_r, arc_deg) curling
    towards +x*hook_dir, tip pointing down - like a real candy cane.  UVs: u = angle round the tube (0..1), v = length (m)
    * uv_scale (big canes: 0.0016 / r keeps the stripe pattern of the mug cane)."""
    hook_r = hook_r if hook_r is not None else 3.4 * r
    uvl = bm.loops.layers.uv.verify() if hasattr(bm.loops.layers.uv, "verify") else bm.loops.layers.uv.new("UVMap")
    path = []                                   # (x, z) along the centre line, plus tangent
    n_shaft = max(2, int(h / seg_len))
    for i in range(n_shaft + 1):
        path.append((0.0, h * i / n_shaft, 0.0, 1.0))
    arc = math.radians(arc_deg)
    n_arc = max(8, int(arc * hook_r / seg_len))
    for i in range(1, n_arc + 1):
        a = arc * i / n_arc
        path.append((hook_r * (1.0 - math.cos(a)), h + hook_r * math.sin(a), math.sin(a), math.cos(a)))
    rings, vlen, prev = [], [], None
    acc = 0.0
    for (x, z, tx, tz) in path:
        if prev is not None:
            acc += math.hypot(x - prev[0], z - prev[1])
        prev = (x, z)
        nx, nz = tz, -tx                        # in-plane normal (right of the tangent)
        ring = []
        for k in range(ns):
            ph = 2 * math.pi * k / ns
            c, s_ = math.cos(ph) * r, math.sin(ph) * r
            ring.append(bm.verts.new((base[0] + hook_dir * (x + c * nx), base[1] + s_, base[2] + z + c * nz)))
        rings.append(ring); vlen.append(acc * uv_scale)
    for i in range(len(rings) - 1):
        for k in range(ns):
            k2 = (k + 1) % ns
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            f.material_index = mat
            f.smooth = True
            for lp, (u, v) in zip(f.loops, ((k / ns, vlen[i]), ((k + 1) / ns, vlen[i]), ((k + 1) / ns, vlen[i + 1]), (k / ns, vlen[i + 1]))):
                lp[uvl].uv = (u, v)
    # rounded end caps
    for ring, up in ((rings[0], False), (rings[-1], True)):
        c = Vector((sum(v.co.x for v in ring) / ns, sum(v.co.y for v in ring) / ns, sum(v.co.z for v in ring) / ns))
        cv = bm.verts.new(c)
        for k in range(ns):
            k2 = (k + 1) % ns
            f = bm.faces.new((cv, ring[k], ring[k2]) if up else (cv, ring[k2], ring[k]))
            f.material_index = mat
            for lp in f.loops:
                lp[uvl].uv = (0.0, 0.0)


# ------------------------------------------------------------------ fairy-tale gingerbread house
def build_gingerbread_house(col, name, loc, rot_z=0.0, scale=1.0, seed=1):
    """Storybook gingerbread cottage (~0.45 wide): biscuit walls with icing seams, crooked candy-tiled roof with icing drips,
    sugar windows, candy-cane posts, gumdrops, lollipop trees, chocolate door, chimney with marshmallow cap."""
    rng = random.Random(seed)
    bm = bmesh.new()
    # materials: 0 biscuit, 1 icing white, 2 red candy, 3 green candy, 4 window glow, 5 chocolate, 6 roof tile A, 7 roof tile B,
    #            8 yellow candy, 9 blue candy, 10 snow, 11 candy cane
    W, D, H = 0.46, 0.36, 0.20
    _box_to_bm(bm, (0, 0, H / 2), (W, D, H), 0)
    _box_to_bm(bm, (0, 0, 0.012), (W + 0.04, D + 0.04, 0.024), 1)                              # icing base
    # solid gable body: triangular prism closing both gable ends under the roof
    gv = [[bm.verts.new((sx, y, z)) for (sx, z) in ((-W / 2, H - 0.004), (W / 2, H - 0.004), (0.0, H + 0.19))] for y in (-D / 2, D / 2)]
    bm.faces.new(gv[0][::-1]).material_index = 0
    bm.faces.new(gv[1]).material_index = 0
    for i in range(3):
        j = (i + 1) % 3
        bm.faces.new([gv[0][i], gv[0][j], gv[1][j], gv[1][i]]).material_index = 0
    # roof: ridge along Y, watertight
    z_r = _prism_roof(bm, 0.0, 0.0, H - 0.005, W / 2 + 0.05, D / 2 + 0.06, 0.20, 0.030, 6, 0)
    # white icing along the ridge and eaves
    _box_to_bm(bm, (0, 0, z_r + 0.004), (0.020, D + 0.14, 0.020), 1)
    # roof candy tiles: oriented flat shingles on both slopes (biscuit shows between them)
    half_w = W / 2 + 0.05
    rise = 0.20
    z0 = H - 0.005
    sl = math.hypot(half_w, rise)
    rows, cols = 7, 11
    span = D + 0.12
    for side in (-1, 1):
        t_ = Vector((-side * half_w, 0.0, rise)).normalized()          # up the slope
        n_ = Vector((side * rise, 0.0, half_w)).normalized()           # outward normal
        y_ = Vector((0.0, 1.0, 0.0))
        for row in range(rows):
            u = (row + 0.5) / rows
            base = Vector((side * half_w * (1 - u), 0.0, z0 + rise * u)) + n_ * 0.003
            for k in range(cols):
                yk = -span / 2 + span * (k + (0.5 if row % 2 else 0.0) + 0.5) / cols
                if abs(yk) > span / 2 - 0.012:
                    continue
                ret = bmesh.ops.create_cube(bm, size=1.0)
                for v in ret["verts"]:
                    lx, ly, lz = v.co.x * (span / cols * 0.86), v.co.y * (sl / rows * 0.82), v.co.z * 0.007
                    v.co = base + y_ * (yk + lx) + t_ * ly + n_ * lz
                    for f in v.link_faces:
                        f.material_index = (7, 2, 3, 8, 9, 1)[(row * 2 + k) % 6]
    # icing along the eaves: one smooth piece per side with soft wide drips.  (Separate small faceted drips stuck into the roof edge
    # glittered and flickered in the moving shots.)  It wraps the whole edge of the roof, so no other surface shows through it.
    for sx in (-1, 1):
        _icing_eave(bm, sx * half_w, -D / 2 - 0.064, D / 2 + 0.064, H + 0.004, H - 0.044, 1, rng)
    # snow cap on the ridge (thin, sits ON the roof)
    for k in range(6):
        y = -D / 2 + (D) * (k + 0.5) / 6.0
        _sphere(bm, (rng.uniform(-0.03, 0.03), y, z_r + 0.014), (0.032, 0.036, 0.016), 10, 1)
    # front: chocolate door with candy frame, round sugar windows, pretzel
    fy = -D / 2
    _box_to_bm(bm, (0.0, fy - 0.003, 0.070), (0.080, 0.008, 0.130), 1)
    _box_to_bm(bm, (0.0, fy - 0.006, 0.066), (0.060, 0.008, 0.115), 5)
    _gumdrop(bm, (0.020, fy - 0.014, 0.065), 0.006, 8, 0.8)
    for sx in (-0.15, 0.15):
        _box_to_bm(bm, (sx, fy - 0.003, 0.120), (0.082, 0.008, 0.082), 1)
        _box_to_bm(bm, (sx, fy - 0.006, 0.120), (0.066, 0.008, 0.066), 4)
        _box_to_bm(bm, (sx, fy - 0.011, 0.120), (0.066, 0.004, 0.008), 1)
        _box_to_bm(bm, (sx, fy - 0.011, 0.120), (0.008, 0.004, 0.066), 1)
    for sy in (-0.09, 0.09):
        for sgn in (-1, 1):
            _box_to_bm(bm, (sgn * (W / 2 + 0.003), sy, 0.115), (0.008, 0.070, 0.070), 4)
            _box_to_bm(bm, (sgn * (W / 2 + 0.001), sy, 0.115), (0.006, 0.082, 0.082), 1)
    # icing lines at the corners and under the roof
    for sx in (-1, 1):
        for sy in (-1, 1):
            _limb(bm, (sx * W / 2, sy * D / 2, 0.02), (sx * W / 2, sy * D / 2, H), 0.006, 0.006, 1, segs=6)
    # candy-cane corner posts + peppermint discs on the gable
    for sx in (-1, 1):
        _candy_cane_smooth(bm, (sx * (W / 2 + 0.03), fy - 0.03, 0.0), 0.15, 0.0065, 11, hook_dir=-sx, ns=16,
                           seg_len=0.005, uv_scale=0.0016 / 0.0065)
    for cz, cx in ((H + 0.075, 0.0), (H + 0.03, -0.09), (H + 0.03, 0.09)):
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.020, radius2=0.020, depth=0.006)
        for v in ret["verts"]:
            v.co = Vector((v.co.x + cx * 0.0 + (0.0 if cx == 0.0 else 0.0), fy - 0.065 - v.co.z, v.co.y + cz + 0.0))
            v.co.x += cx * 0.0
            for f in v.link_faces:
                f.material_index = 2 if cz > H + 0.05 else 1
    # chimney with marshmallow cap + chocolate bricks
    _box_to_bm(bm, (0.15, 0.08, H + 0.13), (0.050, 0.050, 0.14), 5)
    _sphere(bm, (0.15, 0.08, H + 0.215), (0.036, 0.036, 0.020), 1, 1)
    # gumdrop path + garden, lollipop trees, candy-cane fence
    for k in range(7):
        _gumdrop(bm, (0.0 + 0.025 * math.sin(k * 1.4), fy - 0.06 - k * 0.045, 0.006), 0.014, (2, 3, 8, 9, 1)[k % 5], 0.45)
    for (px, py, col_i) in ((-0.30, -0.10, 2), (0.30, -0.12, 9), (-0.27, 0.15, 8), (0.28, 0.14, 3)):
        _limb(bm, (px, py, 0.0), (px, py, 0.075), 0.004, 0.004, 1, segs=5)
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.026, radius2=0.026, depth=0.008)
        for v in ret["verts"]:
            v.co = Vector((px + v.co.x, py - v.co.z, 0.098 + v.co.y))
            for f in v.link_faces:
                f.material_index = col_i
    for k in range(9):
        x = -0.31 + k * 0.077
        _candy_cane_smooth(bm, (x, -0.31, 0.0), 0.05, 0.0035, 11, hook_dir=1.0 if k < 4 else -1.0, ns=12,
                           seg_len=0.0035, uv_scale=0.0016 / 0.0035)
    # sugar-snow drifts around the foundation
    for k in range(10):
        a = 2 * math.pi * k / 10
        _sphere(bm, (math.cos(a) * 0.29, math.sin(a) * 0.23, 0.006), (0.07, 0.06, 0.020), 10, 1)
    mats = [get_matte_material("Mat_GB_Biscuit", (0.50, 0.26, 0.10), rough=0.85, bump_str=0.5, noise_scale=300.0),
            get_matte_material("Mat_GB_Icing", (0.97, 0.96, 0.94), rough=0.65),
            get_matte_material("Mat_Candy_Red", (0.85, 0.09, 0.09), rough=0.28, coat=0.5),
            get_matte_material("Mat_Candy_Green", (0.14, 0.62, 0.25), rough=0.28, coat=0.5),
            get_emissive_material("Mat_GB_WindowGlow", (1.0, 0.76, 0.34), strength=7.0),
            get_matte_material("Mat_GB_Chocolate", (0.20, 0.09, 0.05), rough=0.5, coat=0.3),
            get_matte_material("Mat_GB_RoofTileA", (0.62, 0.30, 0.15), rough=0.55, coat=0.2),
            get_matte_material("Mat_Candy_Pink", (0.95, 0.45, 0.62), rough=0.28, coat=0.5),
            get_matte_material("Mat_Candy_Yellow", (0.98, 0.82, 0.18), rough=0.28, coat=0.5),
            get_matte_material("Mat_Candy_Blue", (0.20, 0.45, 0.92), rough=0.28, coat=0.5),
            get_snow_material(),
            get_candy_cane_material()]
    obj = _finish(col, bm, name, mats, loc=loc, rot=rot_z, scale=scale, smooth=False)
    add_point_glow(col, name + "_Glow", (loc[0], loc[1] - 0.20 * scale, loc[2] + 0.12 * scale), 0.9 * scale, (1.0, 0.7, 0.35), 0.03)
    return obj


# ------------------------------------------------------------------ chalets / huts
def build_chalet(col, name, loc, rot_z=0.0, w=0.60, d=0.40, h=0.22, scale=1.0, sign=None, seed=1, mat_wall=(0.40, 0.24, 0.13), fdn=0.08, base_mat=6, drop=0.0, sign_extra=False):
    """Alpine timber chalet with overhanging gable roof (watertight), glowing windows, balcony, chimney."""
    bm = bmesh.new()
    _box_to_bm(bm, (0, 0, h / 2), (w, d, h), 0)
    _box_to_bm(bm, (0, 0, (0.02 - fdn) / 2), (w + 0.04, d + 0.04, 0.02 + fdn), base_mat)
    z_r = _prism_roof(bm, 0.0, 0.0, h, w / 2 + 0.07, d / 2 + 0.07, 0.17, 0.026, 1, 1)
    _prism_roof(bm, 0.0, 0.0, h + 0.014, w / 2 + 0.06, d / 2 + 0.06, 0.17, 0.020, 2, 2)    # snow blanket
    fy = -d / 2
    for sx in (-w * 0.28, w * 0.28):
        _box_to_bm(bm, (sx, fy - 0.003, h * 0.55), (0.085, 0.008, 0.085), 4)
        _box_to_bm(bm, (sx, fy - 0.001, h * 0.55), (0.100, 0.006, 0.100), 3)
    _box_to_bm(bm, (0, fy - 0.003, h * 0.38), (0.075, 0.008, 0.130), 5)
    # gable triangles (closes the open ends between the wall top and the roof underside)
    hw_, rise_, t_ = w / 2 + 0.07, 0.17, 0.026

    def _zi(x):
        return (h - t_) + (rise_ - 0.35 * t_) * (1 - abs(x) / hw_)
    for yy, dy in ((-d / 2, 0.0), (d / 2, 0.0)):
        for flip in (False, True):
            off = -0.0008 if (flip == (yy < 0)) else 0.0008
            pts_g = [(-w / 2, h - 0.002), (w / 2, h - 0.002), (w / 2, _zi(w / 2) + 0.004), (0, _zi(0) + 0.004), (-w / 2, _zi(w / 2) + 0.004)]
            vs_g = [bm.verts.new((x, yy + (off if flip else 0.0), z)) for x, z in pts_g]
            fg = bm.faces.new(vs_g[::-1] if flip else vs_g)
            fg.material_index = 0
    # porch: solid base from the ground to the door sill, posts stand on it and reach the roof underside
    _box_to_bm(bm, (0, fy - 0.07, h * 0.11 - drop / 2), (w * 0.9, 0.14, h * 0.22 + drop), 3)
    for sx in (-w * 0.42, w * 0.42):
        zt = _zi(sx) + 0.006
        _box_to_bm(bm, (sx, fy - 0.058, (h * 0.22 + zt) / 2), (0.014, 0.014, zt - h * 0.22), 3)
    for sy in (-d * 0.25, d * 0.25):
        _box_to_bm(bm, (w / 2 + 0.003, sy, h * 0.55), (0.008, 0.075, 0.085), 4)
    ch_x = w * 0.28
    ch_bot = h + rise_ * (1 - ch_x / hw_) - 0.03
    ch_top = z_r + 0.055
    _box_to_bm(bm, (ch_x, d * 0.12, (ch_bot + ch_top) / 2), (0.045, 0.045, ch_top - ch_bot), 6)
    _box_to_bm(bm, (ch_x, d * 0.12, ch_top + 0.006), (0.055, 0.055, 0.012), 2)
    # log ends on the corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box_to_bm(bm, (sx * w / 2, sy * d / 2, (h - 0.002) / 2), (0.020, 0.020, h - 0.002), 3)
    mats = [get_wood_material(f"Mat_Chalet_Wall_{int(mat_wall[0]*100)}", mat_wall, tuple(min(1.0, c * 1.4) for c in mat_wall), grain_scale=40.0),
            get_matte_material("Mat_Chalet_Roof", (0.22, 0.14, 0.10), rough=0.7, bump_str=0.3),
            get_snow_material(),
            get_wood_material("Mat_Chalet_Trim", (0.30, 0.18, 0.10), (0.46, 0.30, 0.18)),
            get_emissive_material("Mat_Chalet_Window", (1.0, 0.78, 0.35), strength=6.5),
            get_matte_material("Mat_Chalet_Door", (0.55, 0.12, 0.10), rough=0.5),
            get_matte_material("Mat_Chimney_Stone", (0.42, 0.40, 0.38), rough=0.88)]
    obj = _finish(col, bm, name, mats, loc=loc, rot=rot_z, scale=scale)
    if sign:
        from assets.props_shared import paint_sign_texture
        from core.materials import get_image_material
        simg = paint_sign_texture(f"Tex_Sign_{name}", (0.45, 0.10, 0.08), (0.98, 0.92, 0.7), sign, scale_px=6, extra=sign_extra)
        bs = bmesh.new()
        uv = bs.loops.layers.uv.verify()
        sw, sh = 0.17, 0.045
        vs = [bs.verts.new(p) for p in ((-sw, 0, 0), (sw, 0, 0), (sw, 0, 2 * sh), (-sw, 0, 2 * sh))]
        f = bs.faces.new(vs[::-1])
        for li, uvv in zip(f.loops, ((0, 1), (1, 1), (1, 0), (0, 0))):
            li[uv].uv = uvv
        so = _finish(col, bs, name + "_Sign", [get_image_material(f"Mat_Sign_{name}", simg, rough=0.4, emit_strength=1.0)])
        so.parent = obj
        so.location = (0.0, -d / 2 - 0.152, h * 0.78)
    add_point_glow(col, name + "_Glow", (loc[0], loc[1], loc[2] + h * 0.5), 1.0 * scale, (1.0, 0.7, 0.35), 0.03)
    return obj


def build_lift_station(col, name, loc, rot_z=0.0, scale=1.0, wheel=True):
    """Chairlift station: platform, roofed shelter, bull-wheel.  Local: lift line along +Y, loading side faces +X."""
    bm = bmesh.new()
    for sx in (-0.33, 0.33):
        for sy in (-0.18, 0.18):
            _box_to_bm(bm, (sx, sy, 0.21), (0.024, 0.024, 0.48), 1)
    z_r = _prism_roof(bm, 0.0, 0.0, 0.46, 0.44, 0.27, 0.07, 0.020, 2, 1)
    _box_to_bm(bm, (0, 0, 0.455), (0.80, 0.50, 0.020), 1)
    if wheel:
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.10, radius2=0.10, depth=0.03)
        for v in ret["verts"]:
            v.co = Vector((v.co.x, v.co.z, v.co.y + 0.34))
            for f in v.link_faces:
                f.material_index = 3
    mats = [get_wood_material("Mat_Resort_Wood", (0.38, 0.24, 0.14), (0.54, 0.36, 0.22)),
            get_matte_material("Mat_Lift_Tower", (0.20, 0.22, 0.26), rough=0.38, metallic=0.85),
            get_snow_material(),
            get_matte_material("Mat_Lift_Wheel", (0.62, 0.10, 0.08), rough=0.4, metallic=0.5)]
    return _finish(col, bm, name, mats, loc=loc, rot=rot_z, scale=scale)


def build_lift_tower(col, name, loc, height, masts=(-0.20, 0.56), sheaves=(0.0, 0.36), scale=1.0):
    """Lattice H-tower: two masts outside both cable lines, a cross-beam just above the cables and sheave blocks."""
    bm = bmesh.new()
    for mx in masts:
        for sx in (-0.02, 0.02):
            for sy in (-0.02, 0.02):
                _limb(bm, (mx + sx * 2.0, sy * 2.0, 0.0), (mx + sx * 0.8, sy * 0.8, height), 0.005, 0.0035, 0, segs=5)
        for k in range(1, 7):
            z = height * k / 7.0
            sc = 2.0 - 1.2 * k / 7.0
            for a, b in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
                _limb(bm, (mx + a[0] * 0.02 * sc, a[1] * 0.02 * sc, z), (mx + b[0] * 0.02 * sc, b[1] * 0.02 * sc, z), 0.0025, 0.0025, 0, segs=4)
    _box_to_bm(bm, ((masts[0] + masts[1]) / 2, 0, height + 0.006), (masts[1] - masts[0] + 0.08, 0.026, 0.020), 0)
    for sx in sheaves:
        _box_to_bm(bm, (sx, 0, height - 0.016), (0.034, 0.050, 0.020), 1)
    mats = [get_matte_material("Mat_Lift_Tower", (0.20, 0.22, 0.26), rough=0.38, metallic=0.85),
            get_matte_material("Mat_Lift_Wheel", (0.62, 0.10, 0.08), rough=0.4, metallic=0.5)]
    return _finish(col, bm, name, mats, loc=loc, scale=scale)


# ------------------------------------------------------------------ sled (new, solid, one piece)
def build_wooden_sled(col, name, loc=(0, 0, 0), rot_z=0.0, scale=1.0, rope=True, push_handle=None):
    """Classic sled ~0.22 long x 0.10 wide.  Faces -Y; origin on the snow under the seat centre.
    Two curled steel runners, 4 posts per runner, 7 seat slats, cross braces, pull rope with handle."""
    bm = bmesh.new()
    L, Wd = 0.22, 0.10
    seat_z = 0.036
    for sx in (-Wd / 2 + 0.005, Wd / 2 - 0.005):
        # runner: curled front (toward -Y), straight back
        pts = []
        n = 14
        for k in range(n + 1):
            t = k / n                      # 0 = rear, 1 = front tip
            y = L * 0.5 - t * L
            z = 0.004
            if t > 0.78:                   # curl up
                u = (t - 0.78) / 0.22
                z = 0.004 + 0.034 * u * u
            pts.append((sx, y, z))
        for a, b in zip(pts[:-1], pts[1:]):
            _limb(bm, a, b, 0.0036, 0.0036, 0, segs=6)
        # curl ball tip
        _sphere(bm, pts[-1], (0.0045, 0.0045, 0.0045), 0, 1)
        # posts joining runner -> seat rail
        for py in (-0.07, -0.02, 0.04, 0.09):
            tpos = (L * 0.5 - py) / L
            z0 = 0.004
            _limb(bm, (sx, py, z0), (sx, py, seat_z - 0.004), 0.0032, 0.0032, 0, segs=6)
        _box_to_bm(bm, (sx, 0.0, seat_z - 0.005), (0.008, L * 0.88, 0.008), 1)         # side rail
    # seat slats
    for k in range(7):
        y = -0.085 + k * 0.0295
        _box_to_bm(bm, (0, y, seat_z + 0.001), (Wd + 0.012, 0.022, 0.007), 1)
    # front bow (steering bar) and cross braces
    _box_to_bm(bm, (0, -0.088, seat_z - 0.013), (Wd, 0.007, 0.007), 0)
    _box_to_bm(bm, (0, 0.082, seat_z - 0.013), (Wd, 0.007, 0.007), 0)
    if push_handle is None:
        push_handle = not rope
    # pull rope
    if rope:
        prev = (0.0, -0.100, seat_z - 0.010)
        for k in range(1, 9):
            t = k / 8
            p = (0.0, -0.100 - 0.07 * t, seat_z - 0.010 + 0.014 * math.sin(t * math.pi) - 0.012 * t)
            _limb(bm, prev, p, 0.0016, 0.0016, 2, segs=4)
            prev = p
        _sphere(bm, prev, (0.005, 0.005, 0.005), 2, 1)
    if push_handle:                         # wooden push handle at the back instead of a rope
        for sx in (-0.040, 0.040):
            _limb(bm, (sx, 0.100, seat_z), (sx, 0.112, seat_z + 0.060), 0.0028, 0.0028, 1, segs=6)
        _limb(bm, (-0.040, 0.112, seat_z + 0.060), (0.040, 0.112, seat_z + 0.060), 0.0030, 0.0030, 1, segs=6)
    mats = [get_matte_material("Mat_Sled_Steel", (0.62, 0.64, 0.68), rough=0.28, metallic=0.9),
            get_wood_material("Mat_Sled_Wood", (0.55, 0.30, 0.13), (0.72, 0.44, 0.22)),
            get_matte_material("Mat_Sled_Rope", (0.85, 0.12, 0.10), rough=0.8, bump_str=0.4)]
    return _finish(col, bm, name, mats, loc=loc, rot=rot_z, scale=scale, smooth=True)


# ------------------------------------------------------------------ skis / board / poles for the heroes
def _glide_shape(bm, x0, y_tip, y_tail, half_w, waist, thick, tip_rise, tail_rise, mat_of, n=56, blunt=2.4, z0=0.0006):
    """Smooth ski / board body along Y (tip at y_tip < y_tail): rounded ends, side-cut, tip and tail curving up out of the snow and a
    soft rounded cross-section.  mat_of(y, on_top) -> material index."""
    L, prof = y_tail - y_tip, 20
    rings = []
    for i in range(n + 1):
        t = 0.5 - 0.5 * math.cos(math.pi * i / n)                                # denser towards the ends
        y = y_tip + L * t
        e = abs(2.0 * t - 1.0)
        cut = 1.0 - (1.0 - waist) * (1.0 - min(1.0, e / 0.72) ** 2)              # narrow under the boots, wide at the shoulders
        end = max(0.0, 1.0 - max(0.0, (e - 0.72) / 0.28) ** blunt) ** (1.0 / blunt)   # rounded nose and tail
        w = max(half_w * cut * end, half_w * 0.05)
        up_a, up_b = max(0.0, (0.24 - t) / 0.24), max(0.0, (t - 0.84) / 0.16)
        zc = z0 + tip_rise * up_a ** 2 + tail_rise * up_b ** 2
        th = thick * (1.0 - 0.45 * e ** 2)
        ring = []
        for k in range(prof):
            a = 2.0 * math.pi * k / prof
            ca, sa = math.cos(a), math.sin(a)
            px = math.copysign(abs(ca) ** 0.55, ca) * w
            pz = math.copysign(abs(sa) ** 0.75, sa) * th * 0.5
            ring.append(bm.verts.new((x0 + px, y, zc + th * 0.5 + pz)))
        rings.append((y, ring))
    for (ya, ra), (yb, rb) in zip(rings, rings[1:]):
        for k in range(prof):
            f = bm.faces.new((ra[k], ra[(k + 1) % prof], rb[(k + 1) % prof], rb[k]))
            f.material_index = mat_of(0.5 * (ya + yb), 1 <= k <= prof // 2 - 2)
            f.smooth = True
    for ring, rev in ((rings[0][1], False), (rings[-1][1], True)):
        f = bm.faces.new(ring[::-1] if rev else ring)
        f.material_index = mat_of(y_tip if not rev else y_tail, False)
        f.smooth = True


def _pebble(bm, c, r, mat, p=0.55, nu=20, nv=12):
    """smooth rounded block (super-ellipsoid): soft edges, no facets"""
    pw = lambda v, e: math.copysign(abs(v) ** e, v)
    rows = []
    for j in range(1, nv):
        b = -math.pi / 2 + math.pi * j / nv
        rows.append([bm.verts.new((c[0] + r[0] * pw(math.cos(b), p) * pw(math.cos(2 * math.pi * i / nu), p),
                                   c[1] + r[1] * pw(math.cos(b), p) * pw(math.sin(2 * math.pi * i / nu), p),
                                   c[2] + r[2] * pw(math.sin(b), p))) for i in range(nu)])
    lo, hi = bm.verts.new((c[0], c[1], c[2] - r[2])), bm.verts.new((c[0], c[1], c[2] + r[2]))
    fs = [bm.faces.new((a[i], a[(i + 1) % nu], b[(i + 1) % nu], b[i])) for a, b in zip(rows, rows[1:]) for i in range(nu)]
    fs += [bm.faces.new((lo, rows[0][(i + 1) % nu], rows[0][i])) for i in range(nu)] + [bm.faces.new((hi, rows[-1][i], rows[-1][(i + 1) % nu])) for i in range(nu)]
    for f in fs:
        f.material_index = mat
        f.smooth = True


SKI_BOOT_Y = -0.018          # the bindings sit under the feet of the pigeon in its riding stance (they used to be 2.5 cm of the set behind them)


def build_ski_pair(col, name, scale=1.0, srgb=(0.9, 0.2, 0.1)):
    """Two slim carving skis facing -Y: side-cut, tips curving up, glossy top with a white tip and tail, low rounded bindings."""
    bm = bmesh.new()
    white = lambda y: -0.088 < y < -0.079 or -0.076 < y < -0.073 or 0.066 < y < 0.075
    for sx in (-0.012, 0.012):
        _glide_shape(bm, sx, -0.116, 0.091, 0.0062, 0.74, 0.0044, 0.0125, 0.0035, lambda y, top: 2 if (top and white(y)) else 0)
        _pebble(bm, (sx, SKI_BOOT_Y, 0.0072), (0.0060, 0.0170, 0.0036), 1)                 # plate the foot stands on
        _pebble(bm, (sx, SKI_BOOT_Y - 0.0155, 0.0098), (0.0056, 0.0040, 0.0040), 1)       # toe piece
        _pebble(bm, (sx, SKI_BOOT_Y + 0.0145, 0.0102), (0.0050, 0.0042, 0.0046), 1)       # heel piece
        _pebble(bm, (sx, SKI_BOOT_Y + 0.0155, 0.0145), (0.0026, 0.0030, 0.0014), 2)       # release lever
    return _finish(col, bm, name, [get_matte_material(name + "_SkiGloss", srgb, rough=0.22, bump_str=0.0, coat=0.6),
                                   get_matte_material("Mat_Ski_Binding_Soft", (0.09, 0.09, 0.11), rough=0.42, bump_str=0.0),
                                   get_matte_material("Mat_Ski_White", (0.94, 0.95, 0.97), rough=0.25, bump_str=0.0, coat=0.5)], scale=scale, smooth=True)


def build_snowboard_capy(col, name, scale=1.0):
    """Snowboard in capybara style: a smooth freestyle board (side-cut, nose and tail curving up) in capybara brown with a cream belly
    stripe; the nose is the head of the animal: rounded muzzle, nostrils, sleepy eyes, round ears."""
    bm = bmesh.new()
    _glide_shape(bm, 0.0, -0.100, 0.092, 0.0185, 0.82, 0.0048, 0.0085, 0.0085, lambda y, top: 0 if top else 1, blunt=2.2)
    # belly stripe: a thin inlay with tapered ends that follows the deck
    n, rows = 40, []
    for i in range(n + 1):
        t = i / n
        y = -0.062 + 0.134 * t
        w = 0.0062 * max(0.0, 1.0 - abs(2 * t - 1) ** 3.0) ** 0.5 + 0.0002
        tt = (y + 0.100) / 0.192
        e = abs(2 * tt - 1)
        z = 0.0006 + 0.0085 * max(0.0, (0.24 - tt) / 0.24) ** 2 + 0.0085 * max(0.0, (tt - 0.84) / 0.16) ** 2 + 0.0048 * (1 - 0.45 * e * e) + 0.00025
        rows.append([bm.verts.new((sx * w, y, z)) for sx in (-1, 1)])
    for a, b in zip(rows, rows[1:]):
        f = bm.faces.new((a[0], a[1], b[1], b[0]))
        f.material_index = 3
        f.smooth = True
    for sy in (-0.030, 0.030):                                                      # bindings: pad, high-back, strap
        _pebble(bm, (0, sy, 0.0072), (0.0125, 0.0072, 0.0030), 1)
        _pebble(bm, (0.0108, sy, 0.0112), (0.0022, 0.0060, 0.0050), 1)
        _pebble(bm, (-0.0100, sy, 0.0098), (0.0024, 0.0052, 0.0030), 3)
    # the head on the nose
    _pebble(bm, (0, -0.088, 0.0128), (0.0150, 0.0170, 0.0068), 0, p=0.82, nu=32, nv=20)      # skull
    _pebble(bm, (0, -0.1035, 0.0130), (0.0118, 0.0110, 0.0060), 0, p=0.70, nu=32, nv=20)    # blunt muzzle
    _pebble(bm, (0, -0.1105, 0.0154), (0.0070, 0.0046, 0.0034), 4, p=0.80, nu=24, nv=14)    # dark nose
    for sx in (-1, 1):
        _pebble(bm, (sx * 0.0030, -0.1146, 0.0160), (0.0011, 0.0008, 0.0013), 1, p=1.0, nu=12, nv=8)       # nostrils
        _pebble(bm, (sx * 0.0112, -0.0945, 0.0170), (0.0017, 0.0025, 0.0019), 1, p=1.0, nu=16, nv=10)      # eyes
        _pebble(bm, (sx * 0.0117, -0.0957, 0.0181), (0.0006, 0.0007, 0.0006), 3, p=1.0, nu=8, nv=6)        # glint
        _pebble(bm, (sx * 0.0112, -0.0785, 0.0192), (0.0042, 0.0028, 0.0046), 0, p=1.0, nu=20, nv=12)      # ears
        _pebble(bm, (sx * 0.0114, -0.0803, 0.0194), (0.0027, 0.0016, 0.0031), 2, p=1.0, nu=16, nv=10)
    return _finish(col, bm, name, [get_matte_material("Mat_CapyBoard_Fur", (0.52, 0.31, 0.16), rough=0.38, bump_str=0.0, coat=0.35),
                                   get_matte_material("Mat_CapyBoard_Black", (0.05, 0.04, 0.04), rough=0.35, bump_str=0.0),
                                   get_matte_material("Mat_CapyBoard_EarIn", (0.80, 0.55, 0.45), rough=0.6, bump_str=0.0),
                                   get_matte_material("Mat_CapyBoard_Belly", (0.93, 0.85, 0.65), rough=0.4, bump_str=0.0, coat=0.3),
                                   get_matte_material("Mat_CapyBoard_Nose", (0.20, 0.12, 0.08), rough=0.45, bump_str=0.0)], scale=scale, smooth=True)


def build_ski_pole(col, name, scale=1.0):
    bm = bmesh.new()
    _limb(bm, (0, 0, 0), (0, 0, 0.08), 0.0022, 0.0022, 0, segs=8)
    _limb(bm, (0, 0, 0.006), (0, 0, 0.012), 0.0068, 0.0030, 1, segs=10)
    _limb(bm, (0, 0, 0.068), (0, 0, 0.084), 0.0034, 0.0040, 2, segs=8)
    return _finish(col, bm, name, [get_matte_material("Mat_Pole", (0.15, 0.15, 0.18), rough=0.4, metallic=0.7),
                                   get_matte_material("Mat_Pole_Basket", (0.8, 0.1, 0.1), rough=0.6),
                                   get_matte_material("Mat_Pole_Grip", (0.1, 0.1, 0.1), rough=0.8)], scale=scale)


# ------------------------------------------------------------------ vehicles
def build_snowmobile(col, name, loc=(0, 0, 0), rot_z=0.0, scale=1.0, srgb=(0.9, 0.35, 0.08)):
    bm = bmesh.new()
    _box_to_bm(bm, (0, 0.0, 0.030), (0.052, 0.140, 0.030), 0)
    _box_to_bm(bm, (0, -0.060, 0.048), (0.048, 0.060, 0.030), 0)
    _box_to_bm(bm, (0, 0.050, 0.055), (0.040, 0.080, 0.016), 1)
    _box_to_bm(bm, (0, -0.035, 0.078), (0.050, 0.006, 0.040), 2)
    _limb(bm, (-0.025, -0.020, 0.062), (0.025, -0.020, 0.066), 0.003, 0.003, 1, segs=5)
    for sx in (-0.030, 0.030):
        _box_to_bm(bm, (sx, -0.075, 0.006), (0.012, 0.070, 0.006), 1)
        _box_to_bm(bm, (sx, -0.112, 0.014), (0.012, 0.012, 0.012), 1)
    _box_to_bm(bm, (0, 0.045, 0.012), (0.060, 0.130, 0.020), 1)
    _box_to_bm(bm, (0, -0.075, 0.065), (0.018, 0.014, 0.012), 3)
    return _finish(col, bm, name, [get_matte_material(name + "_Paint", srgb, rough=0.3, coat=0.5),
                                   get_matte_material("Mat_Snowmobile_Dark", (0.08, 0.08, 0.1), rough=0.6),
                                   get_glass_material("Mat_Taxi_Glass", (0.20, 0.24, 0.28), rough=0.06, trans=0.65, alpha=0.55),
                                   get_emissive_material("Mat_Car_Head", (1.0, 0.94, 0.76), strength=9.0)], loc=loc, rot=rot_z, scale=scale)


def build_groomer(col, name, loc=(0, 0, 0), rot_z=0.0, scale=1.0):
    """Piste-basher (snow cat): cab, blade, two tracks."""
    bm = bmesh.new()
    _box_to_bm(bm, (0, 0.0, 0.062), (0.130, 0.20, 0.050), 0)
    _box_to_bm(bm, (0, 0.02, 0.105), (0.100, 0.100, 0.050), 0)
    _box_to_bm(bm, (0, -0.032, 0.108), (0.094, 0.004, 0.040), 2)
    _box_to_bm(bm, (0, -0.145, 0.040), (0.220, 0.016, 0.060), 3)
    for sx in (-0.062, 0.062):
        _box_to_bm(bm, (sx, 0.0, 0.028), (0.034, 0.22, 0.050), 1)
        for k in range(9):
            _box_to_bm(bm, (sx, -0.095 + k * 0.024, 0.003), (0.042, 0.010, 0.008), 1)
    _box_to_bm(bm, (0, 0.02, 0.135), (0.094, 0.094, 0.010), 4)
    _box_to_bm(bm, (0, -0.02, 0.145), (0.060, 0.016, 0.012), 5)
    return _finish(col, bm, name, [get_matte_material("Mat_Groomer_Red", (0.78, 0.10, 0.08), rough=0.35, coat=0.4),
                                   get_matte_material("Mat_Snowmobile_Dark", (0.08, 0.08, 0.1), rough=0.6),
                                   get_glass_material("Mat_Taxi_Glass", (0.20, 0.24, 0.28), rough=0.06, trans=0.65, alpha=0.55),
                                   get_matte_material("Mat_Groomer_Blade", (0.9, 0.7, 0.1), rough=0.4, metallic=0.4),
                                   get_snow_material(),
                                   get_emissive_material("Mat_Beacon", (1.0, 0.55, 0.05), strength=14.0)], loc=loc, rot=rot_z, scale=scale)


def build_trail_sign(col, name, loc, rot_z=0.0, colour=(0.1, 0.35, 0.9), scale=1.0):
    bm = bmesh.new()
    _limb(bm, (0, 0, 0), (0, 0, 0.10), 0.003, 0.003, 0, segs=5)
    _box_to_bm(bm, (0, -0.004, 0.092), (0.050, 0.006, 0.026), 1)
    _box_to_bm(bm, (0, -0.0075, 0.092), (0.030, 0.003, 0.010), 2)
    return _finish(col, bm, name, [get_matte_material("Mat_Pole", (0.15, 0.15, 0.18), rough=0.4, metallic=0.7),
                                   get_matte_material(name + "_Col", colour, rough=0.5),
                                   get_matte_material("Mat_White", (0.95, 0.95, 0.95), rough=0.6)], loc=loc, rot=rot_z, scale=scale)


# ------------------------------------------------------------------ Christmas market
def build_market_stall(col, name, loc, rot_z=0.0, scale=1.0, kind="sweets", seed=1):
    bm = bmesh.new()
    W, D, H = 0.34, 0.22, 0.20
    ROOF = [(0.18, 0.40, 0.22), (0.55, 0.12, 0.10), (0.14, 0.22, 0.42), (0.36, 0.24, 0.14), (0.30, 0.32, 0.36)]
    WOOD = [((0.38, 0.22, 0.12), (0.55, 0.34, 0.20)), ((0.26, 0.15, 0.08), (0.42, 0.26, 0.14)),
            ((0.58, 0.42, 0.24), (0.74, 0.58, 0.36)), ((0.40, 0.38, 0.34), (0.55, 0.52, 0.47))]
    AWN = [((0.82, 0.10, 0.10), (0.95, 0.95, 0.95)), ((0.12, 0.50, 0.28), (0.96, 0.93, 0.82)),
           ((0.14, 0.30, 0.62), (0.95, 0.95, 0.95)), ((0.95, 0.72, 0.16), (0.45, 0.22, 0.10)),
           ((0.55, 0.12, 0.42), (0.96, 0.86, 0.60))]
    COUNTER = [(0.55, 0.12, 0.10), (0.14, 0.36, 0.22), (0.12, 0.22, 0.44), (0.42, 0.26, 0.12), (0.30, 0.30, 0.34)]
    SIGN = [(0.82, 0.10, 0.10), (0.14, 0.40, 0.24), (0.14, 0.30, 0.62), (0.96, 0.92, 0.80)]
    ri = seed % 5
    wi = (seed * 3) % 4
    ai = (seed * 2) % 5
    ci = (seed * 2 + 1) % 5
    si = (seed + 1) % 4
    gable = ("window", "boards", "plain")[seed % 3]
    shelves = (0.090, 0.150) if seed % 2 == 0 else (0.125,)
    round_sign = (seed % 3 == 2)
    side_windows = (seed % 2 == 0)
    snow_ridge = (seed % 3 == 1)
    left_kind = (seed * 7) % 5
    right_kind = (seed * 3 + 1) % 4
    wood_d, wood_l = WOOD[wi]
    awn_a, awn_b = AWN[ai]

    for sx in (-W / 2, W / 2):
        for sy in (-D / 2, D / 2):
            _box_to_bm(bm, (sx, sy, H / 2), (0.014, 0.014, H), 0)
    _box_to_bm(bm, (0, D / 2, H / 2), (W, 0.010, H), 0)                         # back wall
    for sx in (-W / 2, W / 2):
        _box_to_bm(bm, (sx, 0, H / 2), (0.010, D, H), 0)
        if side_windows:
            _box_to_bm(bm, (sx + math.copysign(0.0075, sx), 0, 0.120), (0.004, 0.072, 0.066), 10)
            _box_to_bm(bm, (sx + math.copysign(0.0095, sx), 0, 0.120), (0.002, 0.056, 0.052), 9)
        else:
            for z in (0.045, 0.095, 0.145):
                _box_to_bm(bm, (sx + math.copysign(0.0035, sx), 0, z), (0.003, D - 0.02, 0.003), 10)
    def _gable(yc, mat):
        pts = [(-W / 2, H - 0.004), (W / 2, H - 0.004), (0.0, H + 0.067)]
        vb = [bm.verts.new((x, yc - 0.005, z)) for x, z in pts]
        va = [bm.verts.new((x, yc + 0.005, z)) for x, z in pts]
        bm.faces.new(vb).material_index = mat
        bm.faces.new(va[::-1]).material_index = mat
        for i in range(3):
            j = (i + 1) % 3
            bm.faces.new([vb[i], vb[j], va[j], va[i]]).material_index = mat
    _gable(-D / 2, 0)
    _gable(D / 2, 0)
    for yf in (-D / 2 - 0.006, D / 2 + 0.006):
        if gable == "window":
            _cyl(bm, (0, yf, H + 0.03), 0.018, 0.018, 0.004, 9, 14, axis='y')
            for t in range(10):
                a_ = 2 * math.pi * t / 10
                _sphere(bm, (0.024 * math.cos(a_), yf, H + 0.03 + 0.024 * math.sin(a_)), (0.0045, 0.0045, 0.0045), 5, 1)
        elif gable == "boards":
            _box_to_bm(bm, (0, yf, H + 0.03), (0.012, 0.006, 0.05), 10)
            _box_to_bm(bm, (0, yf, H + 0.035), (0.09, 0.006, 0.012), 10)
    _box_to_bm(bm, (0, D / 2 - 0.012, 0.118), (W - 0.05, 0.003, 0.12), 9)
    for z in shelves:
        _box_to_bm(bm, (0, D / 2 - 0.040, z), (W - 0.03, 0.070, 0.005), 0)
        for k in range(5):
            x = -W / 2 + 0.05 + k * (W - 0.10) / 4
            if z < 0.12:
                _cyl(bm, (x, D / 2 - 0.040, z + 0.0100), 0.0075, 0.0075, 0.015, (5, 6, 8, 13, 3)[k], 10)
            else:
                _box_to_bm(bm, (x, D / 2 - 0.040, z + 0.0095), (0.016, 0.016, 0.014), (4, 12, 5, 12, 6)[k])
    _box_to_bm(bm, (0, -D / 2 + 0.02, 0.072), (W + 0.02, 0.045, 0.060), 1)      # counter front
    _box_to_bm(bm, (0, -D / 2 + 0.02, 0.033), (W, 0.045, 0.018), 10)
    _box_to_bm(bm, (0, -D / 2 + 0.03, 0.104), (W + 0.03, 0.075, 0.010), 0)      # counter top
    for sx in (-0.10, 0.0, 0.10):
        _box_to_bm(bm, (sx, -D / 2 + 0.02 - 0.0235, 0.072), (0.030, 0.002, 0.040), 4)
    _box_to_bm(bm, (0, 0, 0.012), (W + 0.04, D + 0.04, 0.024), 0)               # floor
    z_r = _prism_roof(bm, 0.0, 0.0, H, W / 2 + 0.03, D / 2 + 0.05, 0.075, 0.012, 2, 2)
    _prism_roof(bm, 0.0, 0.0, H + 0.008, W / 2 + 0.025, D / 2 + 0.045, 0.075, 0.012, 7, 7)
    if snow_ridge:
        for yy in (-0.07, 0.0, 0.07):
            _sphere(bm, (0, yy, H + 0.081), (0.035, 0.045, 0.012), 2, 1)
    if round_sign:
        _cyl(bm, (0, -D / 2 - 0.08, 0.185), 0.05, 0.05, 0.006, 14, 16, axis='y')
        _sphere(bm, (0, -D / 2 - 0.085, 0.185), (0.008, 0.003, 0.008), 11, 1)
        chain_x, chain_top, chain_bot = 0.04, 0.2429, 0.215
    else:
        _box_to_bm(bm, (0, -D / 2 - 0.08, 0.19), (0.13, 0.006, 0.026), 14)
        _sphere(bm, (0, -D / 2 - 0.085, 0.19), (0.008, 0.003, 0.008), 11, 1)
        chain_x, chain_top, chain_bot = 0.06, 0.238, 0.203
    for sx in (-chain_x, chain_x):
        _limb(bm, (sx, -D / 2 - 0.05, chain_top), (sx, -D / 2 - 0.08, chain_bot), 0.0013, 0.0013, 10, segs=4)
    n = 8
    for k in range(n):
        x0 = -W / 2 - 0.02 + (W + 0.04) * k / n
        cx = x0 + (W + 0.04) / n / 2
        _box_to_bm(bm, (cx, -D / 2 - 0.015, H - 0.012), ((W + 0.04) / n * 0.98, 0.075, 0.006), 3 if k % 2 == 0 else 4)
        _box_to_bm(bm, (cx, -D / 2 - 0.0225, H - 0.018), ((W + 0.04) / n * 0.90, 0.004, 0.012), 3 if k % 2 == 0 else 4)
    GZ = 0.109
    for k in range(7):
        x = -W / 2 + 0.035 + k * (W - 0.07) / 6
        yg = -D / 2 + 0.03
        if kind == "sweets":
            if k in (1, 5):
                _candy_cane_smooth(bm, (x, yg, GZ), 0.022, 0.0024, 15, ns=10, seg_len=0.003, uv_scale=0.0016 / 0.0024)
            else:
                _gumdrop(bm, (x, yg, GZ + 0.011 * 0.8), 0.011, (3, 5, 6, 8, 4)[k % 5], 0.8)
        elif kind == "wine":
            _cyl(bm, (x, yg, GZ + 0.011), 0.008, 0.007, 0.022, 5 if k % 2 else 13, 8)
            _cyl(bm, (x, yg, GZ + 0.024), 0.0035, 0.0035, 0.004, 11, 8)
        elif kind == "toys":
            _box_to_bm(bm, (x, yg, GZ + 0.008), (0.018, 0.018, 0.016), 12)
            _box_to_bm(bm, (x, yg, GZ + 0.017), (0.019, 0.004, 0.002), 3)
        else:
            _sphere(bm, (x, yg, GZ + 0.011), (0.011, 0.011, 0.011), (3, 5, 6, 8)[k % 4], 1)
    lx, ly = -0.22, -D / 2 - 0.035
    if left_kind == 0:
        _barrel(bm, (lx, ly, 0.0), 0.024, 0.027, 0.05)
    elif left_kind == 1:
        _barrel(bm, (lx, ly - 0.027, 0.0), 0.022, 0.025, 0.046)
        _barrel(bm, (lx, ly + 0.027, 0.0), 0.022, 0.025, 0.046)
    elif left_kind == 2:
        _box_to_bm(bm, (lx, ly, 0.02), (0.068, 0.060, 0.040), 0)
        _box_to_bm(bm, (lx, ly, 0.062), (0.062, 0.054, 0.040), 12)
        _box_to_bm(bm, (lx, ly - 0.031, 0.02), (0.068, 0.004, 0.040), 10)
    elif left_kind == 3:
        for gx, gy, gz, gs in ((lx - 0.015, ly, 0.015, 0.030), (lx + 0.015, ly + 0.010, 0.013, 0.026), (lx, ly - 0.005, 0.042, 0.024)):
            _box_to_bm(bm, (gx, gy, gz), (gs, gs, gs), 12)
            _box_to_bm(bm, (gx, gy, gz + gs / 2 + 0.001), (gs + 0.002, 0.004, 0.002), 3)
    else:
        _cyl(bm, (lx - 0.005, ly, 0.022), 0.030, 0.026, 0.044, 0, 14)
        _sphere(bm, (lx - 0.005, ly, 0.046), (0.028, 0.028, 0.012), 2, 1)
    rx = 0.22
    if right_kind == 0:
        for (x_, z_) in ((rx - 0.0105, 0.0105), (rx + 0.0105, 0.0105), (rx, 0.0287), (rx + 0.021, 0.0287), (rx + 0.0105, 0.0469)):
            _cyl(bm, (x_, 0.0, z_), 0.0105, 0.0105, 0.06, 0, 8, axis='y')
    elif right_kind == 1:
        _box_to_bm(bm, (rx - 0.01, -0.03, 0.025), (0.07, 0.06, 0.05), 0)
        for ax_, ay_ in ((-0.018, -0.012), (0.018, -0.012), (-0.018, 0.012), (0.018, 0.012)):
            _sphere(bm, (rx - 0.01 + ax_, -0.03 + ay_, 0.061), (0.011, 0.011, 0.011), 3, 1)
    elif right_kind == 2:
        for row in range(4):
            for c in range(3):
                _cyl(bm, (rx, -0.02 + c * 0.02 + (row % 2) * 0.01, 0.010 + row * 0.0173), 0.010, 0.010, 0.065, 0, 8, axis='x')
    else:
        _cyl(bm, (rx - 0.01, 0.04, 0.02), 0.030, 0.026, 0.040, 0, 14)
        _cyl(bm, (rx - 0.01, 0.04, 0.040 + 0.045), 0.036, 0.004, 0.090, 5, 12)
    mats = [get_wood_material(f"Mat_Stall_Wood_{wi}", wood_d, wood_l),
            get_matte_material(f"Mat_Stall_Counter_{ci}", COUNTER[ci], rough=0.6),
            get_snow_material(),
            get_matte_material(f"Mat_Stall_AwnA_{ai}", awn_a, rough=0.55),
            get_matte_material(f"Mat_Stall_AwnB_{ai}", awn_b, rough=0.6),
            get_matte_material("Mat_Candy_Green", (0.14, 0.62, 0.25), rough=0.28, coat=0.5),
            get_matte_material("Mat_Candy_Pink", (0.95, 0.45, 0.62), rough=0.28, coat=0.5),
            get_matte_material(f"Mat_Stall_Roof_{ri}", ROOF[ri], rough=0.7),
            get_matte_material("Mat_Candy_Yellow", (0.98, 0.82, 0.18), rough=0.28, coat=0.5),
            get_emissive_material("Mat_Stall_Glow", (1.0, 0.70, 0.36), strength=3.0),
            get_matte_material("Mat_Stall_Trim", (0.12, 0.07, 0.04), rough=0.6),
            get_matte_material("Mat_Stall_Gold", (0.85, 0.62, 0.18), rough=0.3, metallic=0.9),
            get_matte_material("Mat_Stall_Kraft", (0.62, 0.42, 0.22), rough=0.8),
            get_matte_material("Mat_Stall_Amber", (0.80, 0.42, 0.10), rough=0.2, coat=0.5),
            get_matte_material(f"Mat_Stall_Sign_{si}", SIGN[si], rough=0.6),
            get_candy_cane_material()]
    obj = _finish(col, bm, name, mats, loc=loc, rot=rot_z, scale=scale)
    return obj


def _barrel(bm, base, r_bot, r_top, h):
    bx, by, bz = base
    _cyl(bm, (bx, by, bz + h / 2), r_bot, r_top, h, 0, 14)
    for z in (bz + 0.010, bz + h - 0.010):
        _cyl(bm, (bx, by, z), r_top + 0.0015, r_top + 0.0015, 0.004, 10, 14)


def build_market_filler(col, name, loc, kind="crates", seed=1):
    if kind == "snowman":
        from assets.props_extra import build_snowman
        return build_snowman(col, name, loc, rot=math.radians(seed * 37), scale=0.9)
    bm = bmesh.new()
    if kind == "crates":
        _box_to_bm(bm, (0, 0, 0.060), (0.20, 0.16, 0.12), 0)
        for z in (0.036, 0.084):
            _box_to_bm(bm, (0, -0.081, z), (0.20, 0.004, 0.006), 10)
        _box_to_bm(bm, (0.0, 0.0, 0.145), (0.17, 0.13, 0.05), 0)
        for k, (ax_, ay_) in enumerate(((-0.05, 0.0), (0.04, 0.02), (0.0, -0.03))):
            _sphere(bm, (ax_, ay_, 0.186), (0.016, 0.016, 0.016), 3 if k % 2 == 0 else 5, 1)
    elif kind == "firewood":
        for row, cnt in enumerate((3, 2, 1)):
            for c in range(cnt):
                y_ = (c - (cnt - 1) / 2) * 0.036
                _cyl(bm, (0.0, y_, 0.018 + row * 0.0312), 0.018, 0.018, 0.20, 0, 10, axis='x')
    elif kind == "cocoa":
        _barrel(bm, (0.0, 0.0, 0.0), 0.06, 0.065, 0.13)
        for k, (cx, cy) in enumerate(((-0.03, -0.03), (0.03, -0.03), (0.0, 0.03))):
            _cyl(bm, (cx, cy, 0.13 + 0.02), 0.014, 0.012, 0.04, 4 if k % 2 == 0 else 7, 10)
    mats = [get_wood_material("Mat_Filler_Wood", (0.38, 0.22, 0.12), (0.55, 0.34, 0.2)),
            get_matte_material("Mat_Filler_Red", (0.82, 0.10, 0.10), rough=0.55),
            get_snow_material(),
            get_matte_material("Mat_Stall_Red", (0.82, 0.10, 0.10), rough=0.55),
            get_matte_material("Mat_Candy_Green", (0.14, 0.62, 0.25), rough=0.28, coat=0.5),
            get_matte_material("Mat_Candy_Green2", (0.14, 0.62, 0.25), rough=0.28, coat=0.5),
            get_matte_material("Mat_Stall_Trim", (0.12, 0.07, 0.04), rough=0.6),
            get_matte_material("Mat_Filler_Cup", (0.96, 0.95, 0.92), rough=0.5),
            get_matte_material("Mat_Filler_Dark", (0.12, 0.07, 0.04), rough=0.6)]
    return _finish(col, bm, name, mats, loc=loc, rot=0.0, scale=1.0)


def build_light_string(col, name, p0, p1, sag=0.03, n=14, colors=None, strength=8.0):
    """Sagging wire with glowing bulbs (colours cycle)."""
    colors = colors or [(1.0, 0.78, 0.30), (0.95, 0.25, 0.18), (0.20, 0.85, 0.45), (0.25, 0.65, 1.0)]
    a, b = Vector(p0), Vector(p1)
    bm = bmesh.new()
    prev = None
    for i in range(17):
        t = i / 16
        c = a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t)))
        if prev is not None:
            _limb(bm, prev, c, 0.0012, 0.0012, 0, segs=4)
        prev = c
    for k in range(n):
        t = (k + 0.5) / n
        c = a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t) + 0.004))
        _sphere(bm, tuple(c), (0.0048, 0.0048, 0.0058), 1 + k % len(colors), 1)
    mats = [get_matte_material("Mat_Wire_Black", (0.05, 0.05, 0.06), rough=0.7)] + [
        get_emissive_material(f"Mat_Bulb_{i}", c, strength=strength) for i, c in enumerate(colors)]
    return _finish(col, bm, name, mats, smooth=True)


def build_tinsel(col, name, p0, p1, sag=0.03, colour=(0.9, 0.75, 0.2)):
    a, b = Vector(p0), Vector(p1)
    bm = bmesh.new()
    prev = None
    rng = random.Random(3)
    for i in range(25):
        t = i / 24
        c = a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t)))
        _sphere(bm, tuple(c + Vector((rng.uniform(-0.002, 0.002), rng.uniform(-0.002, 0.002), 0))), (0.0045, 0.0045, 0.0045), 0, 1)
    return _finish(col, bm, name, [get_matte_material(name + "_Tinsel", colour, rough=0.25, metallic=0.9)], smooth=True)


def build_xmas_tree(col, name, loc, height=0.5, seed=1, with_lights=True):
    """Decorated spruce: green cones, gold star, baubles, tinsel spirals, warm light dots."""
    rng = random.Random(seed)
    tr = min(0.0085, height * 0.065)
    small = height < 0.2
    placed = []
    sr = min(0.016, height * 0.12)
    bm = bmesh.new()
    _limb(bm, (0, 0, 0), (0, 0, height * 0.2), height * 0.020, height * 0.015, 0, segs=7)
    tiers = 5
    for i in range(tiers):
        t = i / tiers
        zb = height * (0.12 + 0.16 * i)
        rb = height * 0.30 * (1 - 0.62 * t)
        hc = height * 0.28
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=rb, radius2=0.004, depth=hc)
        for v in ret["verts"]:
            v.co += Vector((0, 0, zb + hc / 2))
            for f in v.link_faces:
                f.material_index = 1
        for k in range(7):
            a = rng.uniform(0, 6.28)
            rr = rb * rng.uniform(0.5, 0.85)
            z = zb + hc * (1 - rr / rb) * 0.9 + 0.01
            rbb = min(tr, rb * 0.22) if small else tr
            pc = (math.cos(a) * rr, math.sin(a) * rr, z)
            if small and any(sum((u - v) ** 2 for u, v in zip(pc, q)) ** 0.5 < rbb + rq + 0.002 for q, rq in placed):
                continue
            placed.append((pc, rbb))
            _sphere(bm, pc, (rbb,) * 3, 2 + (k + i) % 4, 1)
    _sphere(bm, (0, 0, height + 0.012), (sr, sr, sr), 6, 1)
    mats = [get_wood_material("Mat_Pine_Trunk", (0.20, 0.13, 0.08), (0.30, 0.20, 0.13)),
            get_matte_material("Mat_Pine_Foliage", (0.07, 0.26, 0.14), rough=0.86, bump_str=0.25),
            get_matte_material("Mat_Bauble_R", (0.85, 0.08, 0.08), rough=0.15, metallic=0.5),
            get_matte_material("Mat_Bauble_G", (0.9, 0.7, 0.15), rough=0.15, metallic=0.9),
            get_matte_material("Mat_Bauble_B", (0.15, 0.35, 0.85), rough=0.15, metallic=0.5),
            get_matte_material("Mat_Bauble_S", (0.85, 0.87, 0.9), rough=0.15, metallic=0.9),
            get_emissive_material("Mat_Star", (1.0, 0.85, 0.35), strength=12.0)]
    obj = _finish(col, bm, name, mats, loc=loc, smooth=True)
    if with_lights:
        bm = bmesh.new()
        lr = min(0.0035, height * 0.02) if small else 0.0035
        for k in range(36):
            t = rng.random()
            a = rng.uniform(0, 6.28)
            z = height * (0.18 + 0.75 * t)
            rr = height * 0.30 * (1 - 0.62 * ((z / height) - 0.1)) * 0.8
            pc = (math.cos(a) * rr, math.sin(a) * rr, z)
            if small and any(sum((u - v) ** 2 for u, v in zip(pc, q)) ** 0.5 < lr + rq + 0.001 for q, rq in placed):
                continue
            placed.append((pc, lr))
            _sphere(bm, (loc[0] + pc[0], loc[1] + pc[1], loc[2] + pc[2]), (lr,) * 3, 0, 1)
        _finish(col, bm, name + "_Lights", [get_emissive_material("Mat_TreeLight", (1.0, 0.85, 0.5), strength=14.0)], smooth=True)
        add_point_glow(col, name + "_Glow", (loc[0], loc[1], loc[2] + height * 0.5), 2.2 * height, (1.0, 0.7, 0.4), 0.05)
    return obj


def build_cocoa_cup(col, name, loc, rot_z=0.0, srgb=(0.86, 0.30, 0.22)):
    bm = bmesh.new()
    NSEG = 24
    prof = [(0.0185, 0.0), (0.0245, 0.036), (0.0225, 0.036), (0.0170, 0.003)]
    rings = []
    for r, z in prof:
        rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / NSEG), r * math.sin(2 * math.pi * k / NSEG), z))
                      for k in range(NSEG)])
    for i in range(len(rings) - 1):
        ra, rb = rings[i], rings[i + 1]
        for k in range(NSEG):
            k2 = (k + 1) % NSEG
            bm.faces.new((ra[k], ra[k2], rb[k2], rb[k])).material_index = 0
    cb = bm.verts.new((0.0, 0.0, 0.0))
    cf = bm.verts.new((0.0, 0.0, 0.003))
    for k in range(NSEG):
        k2 = (k + 1) % NSEG
        bm.faces.new((cb, rings[0][k2], rings[0][k])).material_index = 0
        bm.faces.new((cf, rings[3][k], rings[3][k2])).material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    _cyl(bm, (0.0, 0.0, 0.0300), 0.0213, 0.0213, 0.0010, 1, NSEG)
    P = [(0.0225, 0.0290), (0.0400, 0.0300), (0.0400, 0.0085), (0.0190, 0.0095)]
    def bez(t):
        a_, b_, c_, d_ = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        return (a_ * P[0][0] + b_ * P[1][0] + c_ * P[2][0] + d_ * P[3][0],
                a_ * P[0][1] + b_ * P[1][1] + c_ * P[2][1] + d_ * P[3][1])
    TR, NP, NS = 0.0019, 32, 12
    rings = []
    for i in range(NP + 1):
        t = i / NP
        x, z = bez(t)
        x2, z2 = bez(min(1.0, t + 1e-3))
        x1, z1 = bez(max(0.0, t - 1e-3))
        tx, tz = x2 - x1, z2 - z1
        ln = math.hypot(tx, tz)
        tx, tz = tx / ln, tz / ln
        nx, nz = -tz, tx
        ring = []
        for k in range(NS):
            ph = 2 * math.pi * k / NS
            ring.append(bm.verts.new((x + TR * math.cos(ph) * nx, TR * math.sin(ph), z + TR * math.cos(ph) * nz)))
        rings.append(ring)
    hfaces = []
    for i in range(NP):
        for k in range(NS):
            k2 = (k + 1) % NS
            hfaces.append(bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k])))
    for f in hfaces:
        f.material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=hfaces)
    for (mx, my) in ((0.006, 0.004), (-0.008, 0.002), (0.0, -0.010), (-0.003, 0.010), (0.010, -0.006)):
        _sphere(bm, (mx, my, 0.0325), (0.0058, 0.0058, 0.0050), 2, 1)
    _candy_cane_smooth(bm, (-0.012, 0.0, 0.030), 0.026, 0.0016, 4, hook_dir=-1.0)
    mats = [get_matte_material(name + "_Ceramic", srgb, rough=0.2, coat=0.6),
            get_matte_material("Mat_Cocoa", (0.16, 0.07, 0.04), rough=0.3),
            get_matte_material("Mat_Marshmallow", (0.98, 0.95, 0.92), rough=0.7, bump_str=0.3),
            get_matte_material("Mat_Candy_Red", (0.85, 0.09, 0.09), rough=0.28, coat=0.5),
            get_candy_cane_material()]
    obj = _finish(col, bm, name, mats, loc=loc, rot=rot_z, smooth=True)
    return obj, (loc[0], loc[1], loc[2] + 0.04)


# ------------------------------------------------------------------ gondola cabin (closed)
def build_gondola_cabin(col, name, rgb=(0.80, 0.10, 0.10), tight=False, doorway=False):
    """Closed 4-seat gondola cabin 0.34 x 0.26 x 0.24.  Origin = floor centre (top of floor).  Hanger goes up to z=0.43.
    Bench along the back wall (-Y), big glass at the front (+Y) and the sides.  Returns (root_obj, door_obj).
    tight=True: every part touches its neighbours (sill / header rails between the posts, the glass runs from sill to header and into the
    posts, the bench sits on the floor and against the back wall, the door panels fit between the posts and under the header)."""
    bm = bmesh.new()
    W, D, H = 0.34, 0.26, 0.24
    # materials: 0 paint, 1 steel, 2 wood bench, 3 glass, 4 warm light, 5 dark trim
    _box_to_bm(bm, (0, 0, -0.006), (W, D, 0.012), 5)                                   # floor
    for sx in (-W / 2 + 0.008, W / 2 - 0.008):
        for sy in (-D / 2 + 0.008, D / 2 - 0.008):
            _box_to_bm(bm, (sx, sy, H / 2), (0.016, 0.016, H), 0)                      # corner posts
    for sx in (-W / 2, W / 2):                                                         # lower side walls
        if not doorway:
            _box_to_bm(bm, (sx, 0, 0.035), (0.008, D, 0.07), 0)
        else:
            for ya, yb in ((-D / 2, -0.060), (0.060, D / 2)):
                _box_to_bm(bm, (sx, (ya + yb) / 2, 0.035), (0.008, yb - ya, 0.07), 0)
    _box_to_bm(bm, (0, -D / 2, 0.06), (W, 0.008, 0.12), 0)                             # back wall lower part
    _box_to_bm(bm, (0, D / 2, 0.035), (W, 0.008, 0.07), 0)                             # front wall lower part
    _prism_roof(bm, 0.0, 0.0, H, W / 2 + 0.03, D / 2 + 0.03, 0.035, 0.012, 0, 5)
    _box_to_bm(bm, (0, 0, H + 0.016), (0.08, 0.05, 0.020), 1)
    _box_to_bm(bm, (0, 0, 0.335), (0.012, 0.012, 0.19), 1)                            # hanger
    _box_to_bm(bm, (0, 0, 0.43), (0.05, 0.025, 0.018), 1)
    _box_to_bm(bm, (0, -0.03, H + 0.03), (0.016, 0.016, 0.014), 1)
    if tight:
        # bench: a solid block standing on the floor, its back cushion against the back wall (inner face at -D/2 + 0.004)
        _box_to_bm(bm, (0, -D / 2 + 0.004 + 0.0425, 0.025), (W - 0.04, 0.085, 0.050), 2)
        _box_to_bm(bm, (0, -D / 2 + 0.004 + 0.007, 0.090), (W - 0.04, 0.014, 0.080), 2)
        # rails: sill on top of the lower walls, header under the roof, between / into the posts
        for sy in (-D / 2 + 0.008, D / 2 - 0.008):
            _box_to_bm(bm, (0, sy, 0.0725), (W - 0.016, 0.016, 0.005), 0)                  # front / back sill
            _box_to_bm(bm, (0, sy, H - 0.008), (W - 0.016, 0.016, 0.016), 0)               # front / back header
        for sx in (-W / 2 + 0.008, W / 2 - 0.008):
            if not doorway:
                _box_to_bm(bm, (sx, 0, 0.0725), (0.016, D - 0.016, 0.005), 0)              # side sills
            else:                                                                           # sills stop at the doorway (|y| < 0.06)
                for ya, yb in ((-(D - 0.016) / 2, -0.060), (0.060, (D - 0.016) / 2)):
                    _box_to_bm(bm, (sx, (ya + yb) / 2, 0.0725), (0.016, yb - ya, 0.005), 0)
            _box_to_bm(bm, (sx, 0, H - 0.008), (0.016, D - 0.016, 0.016), 0)               # side headers
        # glass: from the sill to the header (overlapping both) and between the posts
        _box_to_bm(bm, (0, D / 2 - 0.008, 0.1525), (W - 0.016, 0.004, H - 0.016 - 0.0725 + 0.006), 3)
        for sx in (-W / 2 + 0.008, W / 2 - 0.008):
            if not doorway:
                _box_to_bm(bm, (sx, 0, 0.1525), (0.004, D - 0.016, H - 0.016 - 0.0725 + 0.006), 3)
            else:
                for ya, yb in ((-(D - 0.016) / 2, -0.060), (0.060, (D - 0.016) / 2)):
                    _box_to_bm(bm, (sx, (ya + yb) / 2, 0.1525), (0.004, yb - ya, H - 0.016 - 0.0725 + 0.006), 3)
        _box_to_bm(bm, (0, 0, H - 0.002), (W - 0.06, 0.012, 0.004), 4)                      # strip light touching the roof
    else:
        # bench + cushion
        _box_to_bm(bm, (0, -D / 2 + 0.050, 0.030), (W - 0.04, 0.085, 0.040), 2)
        _box_to_bm(bm, (0, -D / 2 + 0.014, 0.090), (W - 0.04, 0.014, 0.080), 2)
        # glass: front, sides, back upper
        _box_to_bm(bm, (0, D / 2 - 0.002, 0.155), (W - 0.03, 0.004, 0.155), 3)
        for sx in (-W / 2 + 0.002, W / 2 - 0.002):
            if not doorway:
                _box_to_bm(bm, (sx, 0, 0.155), (0.004, D - 0.03, 0.155), 3)
            else:
                for ya, yb in ((-(D - 0.03) / 2, -0.060), (0.060, (D - 0.03) / 2)):
                    _box_to_bm(bm, (sx, (ya + yb) / 2, 0.155), (0.004, yb - ya, 0.155), 3)
        # inside strip light
        _box_to_bm(bm, (0, 0, H - 0.004), (W - 0.06, 0.012, 0.004), 4)
    mats = [get_matte_material(name + "_Paint", rgb, rough=0.35, coat=0.5),
            get_matte_material("Mat_Lift_Metal", (0.18, 0.20, 0.24), rough=0.35, metallic=0.85),
            get_wood_material("Mat_Gondola_Bench", (0.45, 0.28, 0.16), (0.62, 0.40, 0.24)),
            get_glass_material("Mat_Gondola_Glass", (0.80, 0.90, 0.96), rough=0.04, trans=0.9, alpha=0.18),
            get_emissive_material("Mat_Gondola_Light", (1.0, 0.85, 0.6), strength=4.0),
            get_matte_material("Mat_Gondola_Trim", (0.95, 0.95, 0.95), rough=0.5)]
    obj = _finish(col, bm, name, mats, smooth=False)
    # sliding doors on both side walls (parented; GONDOLA_DOORS[name] = [(panel, closed_y, open_y)])
    doors = []
    pw, ph, pz0 = (0.112, 0.21, 0.117) if tight else (0.12, 0.20, 0.115)
    yc_ = 0.058 if tight else 0.06
    if doorway:
        pw, ph, pz0 = 0.06, 0.22, 0.11
        yc_ = 0.03
    for sx in (-1, 1):
        for sy in (-1, 1):
            dbm = bmesh.new()
            _box_to_bm(dbm, (0, 0, ph / 2 - 0.004), (0.006, pw, 0.008), 0)
            _box_to_bm(dbm, (0, 0, -ph / 2 + 0.004), (0.006, pw, 0.008), 0)
            _box_to_bm(dbm, (0, -pw / 2 + 0.004, 0), (0.006, 0.008, ph), 0)
            _box_to_bm(dbm, (0, pw / 2 - 0.004, 0), (0.006, 0.008, ph), 0)
            _box_to_bm(dbm, (0, 0, 0), (0.003, pw - 0.012, ph - 0.012), 1)
            panel = _finish(col, dbm, f"{name}_Door_{'L' if sx < 0 else 'R'}{'B' if sy < 0 else 'F'}",
                            [get_matte_material(name + "_Paint", rgb, rough=0.35, coat=0.5),
                             get_glass_material("Mat_Gondola_Glass", (0.80, 0.90, 0.96), rough=0.04, trans=0.9, alpha=0.18)], smooth=False)
            panel.parent = obj
            panel.location = (sx * (W / 2 + 0.007), sy * yc_, pz0)
            doors.append((panel, sx * (W / 2 + 0.007), sy * yc_, sy * 0.118, pz0))
    GONDOLA_DOORS[obj.name] = doors
    return obj


GONDOLA_DOORS = {}


def animate_gondola_doors(cab, keys, side=None):
    """keys = [(story_frame, open 0..1)].  side: None (both), -1 (left wall, -X) or +1 (right wall, +X)."""
    from core.compat import kf_obj
    for panel, x, yc, yo, z in GONDOLA_DOORS[cab.name]:
        if side is not None and (x < 0) != (side < 0):
            continue
        for f, o in keys:
            kf_obj(panel, f, loc=(x, yc + (yo - yc) * o, z))


def hang_lantern(col, name, attach, drop, color_srgb=(0.9, 0.12, 0.08), scale=0.5):
    """Chinese lantern hanging on a thin cord from `attach` (x, y, z: a point ON a wire / roof / beam).  The lantern's centre
    is `drop` below the attach point; the cord runs from the attach point to the lantern's top cap."""
    ax, ay, az = attach
    lan = build_chinese_lantern(col, name, (ax, ay, az - drop), color_srgb=color_srgb, scale=scale)
    top = az - drop + 0.039 * scale
    bm = bmesh.new()
    _limb(bm, (ax, ay, az), (ax, ay, top), 0.0010, 0.0010, 0, segs=4)
    _finish(col, bm, name + "_Cord", [get_matte_material("Mat_Wire_Black", (0.05, 0.05, 0.06), rough=0.7)])
    return lan


def point_on_string(p0, p1, sag, t):
    """Position on the parabola that build_light_string / build_tinsel draw between p0 and p1."""
    a, b = Vector(p0), Vector(p1)
    c = a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t)))
    return (c.x, c.y, c.z)
