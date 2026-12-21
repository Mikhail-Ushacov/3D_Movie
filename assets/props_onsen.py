"""Set pieces for the (enlarged) onsen courtyard: ryokan / pavilions, irregular hot-spring pool,
New-Year decorated bonsai, tripod camera, fences, stepping stones."""
import math
import random
import bpy
import bmesh
from mathutils import Vector

from core.compat import finalize_mesh, kf_obj, set_key_interp
from core.materials import (
    get_snow_material, get_wood_material, get_matte_material, get_emissive_material, get_water_pool_material,
)
from core import timing
from assets.props_shared import _box_to_bm, add_upturned_roof_to_bm, build_chinese_lantern, build_bonsai_leafless
from assets.props_extra import _finish, _cyl, _sphere, add_point_glow
from assets.people import _limb


def _mats_ryokan(prefix=""):
    return [get_matte_material("Mat_House_Plaster", (0.86, 0.83, 0.78), rough=0.84),                      # 0 plaster
            get_matte_material("Mat_Chinese_Red", (0.62, 0.045, 0.040), rough=0.45),                       # 1 red
            get_matte_material("Mat_Slate_Tile", (0.18, 0.20, 0.24), rough=0.68),                          # 2 tiles
            get_snow_material(),                                                                           # 3 snow
            get_emissive_material("Mat_Paper_Window", (1.0, 0.78, 0.42), strength=3.4),                    # 4 shoji
            get_wood_material("Mat_Onsen_Wood", (0.30, 0.19, 0.11), (0.46, 0.30, 0.18)),                   # 5 wood
            get_matte_material("Mat_Stone_Plinth", (0.58, 0.57, 0.56), rough=0.85),                        # 6 stone
            get_matte_material("Mat_Chinese_Gold", (0.86, 0.65, 0.16), rough=0.35, metallic=0.85)]         # 7 gold


def _fill_wall_to_roof(bm, w, d, z0, roof_w, roof_d, z_base, thick, up_turn, ridge, mat_idx, nx=10, ny=6):
    """Closes the gap between the top of a wall box (w x d, top at z0) and the underside of the upturned roof above it:
    a solid block whose top follows the roof underside exactly (so walls always touch the roof)."""
    def zt(x, y):
        tx, ty = 2.0 * x / roof_w, 2.0 * y / roof_d
        return z_base - thick * 0.5 + up_turn * (abs(tx) ** 2.2) + ridge * (1.0 - min(1.0, abs(ty))) + 0.002
    xs = [-w / 2 + w * i / nx for i in range(nx + 1)]
    ys = [-d / 2 + d * j / ny for j in range(ny + 1)]
    top = [[bm.verts.new((x, y, zt(x, y))) for x in xs] for y in ys]
    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new([top[j][i], top[j][i + 1], top[j + 1][i + 1], top[j + 1][i]])
            f.material_index = mat_idx
    lo = lambda v: bm.verts.new((v.co.x, v.co.y, z0 - 0.004))
    for j, i0, i1, rev in ((0, 0, nx, False), (ny, 0, nx, True)):
        for i in range(i0, i1):
            a, b = top[j][i], top[j][i + 1]
            f = bm.faces.new([a, lo(a), lo(b), b] if not rev else [b, lo(b), lo(a), a])
            f.material_index = mat_idx
    for i, rev in ((0, True), (nx, False)):
        for j in range(ny):
            a, b = top[j][i], top[j + 1][i]
            f = bm.faces.new([a, lo(a), lo(b), b] if not rev else [b, lo(b), lo(a), a])
            f.material_index = mat_idx


def _finial_to_bm(bm, z0, mat=7):
    """Chinese ridge finial: small base disc, thin stem, smooth gold ball, tiny tip."""
    _cyl(bm, (0, 0, z0 + 0.002), 0.0085, 0.0070, 0.004, mat, segs=16)
    _cyl(bm, (0, 0, z0 + 0.0085), 0.0030, 0.0022, 0.013, mat, segs=12)
    _sphere(bm, (0, 0, z0 + 0.0215), (0.0078, 0.0078, 0.0078), mat, 3)
    _cyl(bm, (0, 0, z0 + 0.0325), 0.0022, 0.0004, 0.0080, mat, segs=10)


def _chain_to_bm(bm, x, y, z0, z1, mat, link_len=0.0095, link_w=0.0050, r=0.0010):
    """Vertical chain between z0 (bottom) and z1 (top): elliptical links alternately in the XZ and YZ planes."""
    n = max(2, int(round((z1 - z0) / (link_len * 0.78))))
    step = (z1 - z0) / n
    for k in range(n):
        zc = z0 + step * (k + 0.5)
        along_x = (k % 2 == 0)
        ring = []
        for j in range(12):
            a = 2 * math.pi * j / 12
            u, v = 0.5 * link_w * math.cos(a), 0.5 * link_len * math.sin(a)
            ring.append((u, v))
        tube = []
        for j in range(12):
            (u0, v0), (u1, v1) = ring[j], ring[(j + 1) % 12]
            tx, tz = u1 - u0, v1 - v0
            L = math.hypot(tx, tz) or 1.0
            nx_, nz_ = tz / L, -tx / L                           # in-plane normal of the loop
            row = []
            for m in range(5):
                b = 2 * math.pi * m / 5
                off_n, off_y = r * math.cos(b), r * math.sin(b)
                pu, pv = u0 + nx_ * off_n, v0 + nz_ * off_n
                if along_x:
                    row.append(bm.verts.new((x + pu, y + off_y, zc + pv)))
                else:
                    row.append(bm.verts.new((x + off_y, y + pu, zc + pv)))
            tube.append(row)
        for j in range(12):
            r0, r1 = tube[j], tube[(j + 1) % 12]
            for m in range(5):
                f = bm.faces.new([r0[m], r0[(m + 1) % 5], r1[(m + 1) % 5], r1[m]])
                f.material_index = mat


def build_ryokan(col, name, loc, rot_z=0.0, w=1.6, d=0.7, floors=2, h1=0.30, lanterns=True):
    """Traditional house.  Local frame: facade faces -Y, ground z=0.  Returns dict(root, chimney, lantern_pts)."""
    bm = bmesh.new()
    _box_to_bm(bm, (0, 0, 0.015), (w + 0.12, d + 0.12, 0.03), 6)                       # stone plinth
    _box_to_bm(bm, (0, 0, 0.03 + h1 / 2), (w, d, h1), 0)                               # ground floor
    n_col = max(3, int(w / 0.28))
    for i in range(n_col + 1):                                                         # red columns + shoji bays on the facade
        x = -w / 2 + w * i / n_col
        _box_to_bm(bm, (x, -d / 2 - 0.012, 0.03 + h1 / 2), (0.03, 0.03, h1), 1)
        if i < n_col:
            bw = w / n_col
            _box_to_bm(bm, (x + bw / 2, -d / 2 - 0.004, 0.03 + h1 * 0.52), (bw * 0.78, 0.012, h1 * 0.66), 4)
            _box_to_bm(bm, (x + bw / 2, -d / 2 - 0.012, 0.03 + h1 * 0.52), (bw * 0.80, 0.006, 0.010), 1)
    _box_to_bm(bm, (0, -d / 2 - 0.012, 0.03 + h1 + 0.006), (w + 0.04, 0.034, 0.026), 1)  # lintel
    # engawa (porch) with railing
    _box_to_bm(bm, (0, -d / 2 - 0.13, 0.045), (w + 0.12, 0.22, 0.03), 5)
    for i in range(7):
        _box_to_bm(bm, (-w / 2 + 0.05 + (w - 0.1) * i / 6, -d / 2 - 0.235, 0.085), (0.012, 0.012, 0.07), 1)
    _box_to_bm(bm, (0, -d / 2 - 0.235, 0.122), (w - 0.04, 0.014, 0.014), 1)
    _box_to_bm(bm, (0, -d / 2 - 0.27, 0.025), (0.34, 0.10, 0.02), 6)                  # entrance step
    # lower roof
    _fill_wall_to_roof(bm, w, d, 0.03 + h1, w + 0.34, d + 0.38, 0.03 + h1 + 0.075, 0.034, 0.075, 0.07, 0)
    add_upturned_roof_to_bm(bm, 0, 0, w + 0.34, d + 0.38, 0.03 + h1 + 0.075, 0.034, 0.075, 0.07, 2, nx=14, ny=8)
    add_upturned_roof_to_bm(bm, 0, 0, w + 0.30, d + 0.34, 0.03 + h1 + 0.104, 0.024, 0.075, 0.07, 3, nx=14, ny=8)
    top = 0.03 + h1 + 0.17
    chim = None
    if floors >= 2:
        w2, d2, h2 = w * 0.62, d * 0.62, 0.22
        _box_to_bm(bm, (0, 0, top + h2 / 2 - 0.02), (w2, d2, h2), 0)
        n2 = max(2, int(w2 / 0.24))
        for i in range(n2 + 1):
            x = -w2 / 2 + w2 * i / n2
            _box_to_bm(bm, (x, -d2 / 2 - 0.01, top + h2 / 2 - 0.02), (0.026, 0.026, h2), 1)
            if i < n2:
                bw = w2 / n2
                _box_to_bm(bm, (x + bw / 2, -d2 / 2 - 0.004, top + h2 * 0.5), (bw * 0.76, 0.012, h2 * 0.58), 4)
        _fill_wall_to_roof(bm, w2, d2, top + h2 - 0.02, w2 + 0.30, d2 + 0.30, top + h2 + 0.055, 0.030, 0.07, 0.07, 0)
        add_upturned_roof_to_bm(bm, 0, 0, w2 + 0.30, d2 + 0.30, top + h2 + 0.055, 0.030, 0.07, 0.07, 2, nx=12, ny=7)
        add_upturned_roof_to_bm(bm, 0, 0, w2 + 0.26, d2 + 0.26, top + h2 + 0.082, 0.022, 0.07, 0.07, 3, nx=12, ny=7)
        # golden roof ornaments
        _finial_to_bm(bm, top + h2 + 0.146)
        _box_to_bm(bm, (w2 * 0.28, d2 * 0.1, top + h2 + 0.20), (0.04, 0.04, 0.10), 0)    # chimney
        _box_to_bm(bm, (w2 * 0.28, d2 * 0.1, top + h2 + 0.255), (0.05, 0.05, 0.012), 3)
        chim = (w2 * 0.28, d2 * 0.1, top + h2 + 0.27)
    else:
        _box_to_bm(bm, (w * 0.28, d * 0.12, top + 0.05), (0.04, 0.04, 0.10), 0)
        _box_to_bm(bm, (w * 0.28, d * 0.12, top + 0.105), (0.05, 0.05, 0.012), 3)
        chim = (w * 0.28, d * 0.12, top + 0.12)
        _finial_to_bm(bm, top + 0.013)
    lan_pts = []
    if lanterns:
        # every lantern hangs on a short gold chain from a hook plate under the lower roof's eaves: the roof
        # underside height is found by a ray cast straight up (the eaves curve up toward the corners)
        from mathutils.bvhtree import BVHTree
        bvh = BVHTree.FromBMesh(bm)
        n = max(3, int(w / 0.34))
        for i in range(n):
            lx = -w / 2 + 0.12 + (w - 0.24) * i / max(1, n - 1)
            ly = -d / 2 - 0.17
            hit = bvh.ray_cast((lx, ly, 0.03 + h1), (0.0, 0.0, 1.0), 0.5)
            z_roof = hit[0].z if hit[0] is not None else 0.03 + h1 + 0.06
            z_top = z_roof - 0.040                                    # chain length 4 cm (model units)
            lan_pts.append((lx, ly, z_top - 0.0224))                  # lantern origin: body middle, top = origin + 0.0224
            _box_to_bm(bm, (lx, ly, z_roof - 0.002), (0.016, 0.016, 0.004), 7)          # hook plate on the soffit
            _chain_to_bm(bm, lx, ly, z_top, z_roof - 0.003, 7)
    obj = _finish(col, bm, name, _mats_ryokan(), loc=loc, rot=rot_z)
    root = obj
    if lanterns:
        for i, p in enumerate(lan_pts):
            c, s = math.cos(rot_z), math.sin(rot_z)
            wp = (loc[0] + p[0] * c - p[1] * s, loc[1] + p[0] * s + p[1] * c, loc[2] + p[2])
            lan = build_chinese_lantern(col, f"{name}_Lantern{i}", wp, color_srgb=(0.95, 0.10, 0.08), scale=0.8)
    c, s = math.cos(rot_z), math.sin(rot_z)
    chim_w = (loc[0] + chim[0] * c - chim[1] * s, loc[1] + chim[0] * s + chim[1] * c, loc[2] + chim[2])
    return {"obj": root, "chimney": chim_w}


# ------------------------------------------------------------------ onsen pool
def _pool_radius(th, rx, ry, seed):
    r = random.Random(seed)
    a, b, c = r.uniform(0, 6.28), r.uniform(0, 6.28), r.uniform(0, 6.28)
    k = 1.0 + 0.16 * math.sin(2 * th + a) + 0.10 * math.sin(3 * th + b) + 0.05 * math.sin(5 * th + c)
    return k


def build_onsen_pool(col, name, center, rx, ry, seed=3, water_z=0.016):
    """Large natural rock pool.  Returns dict(water, inside(x,y,margin), rim_pts)."""
    cx, cy = center
    N = 64
    outline = []
    for i in range(N):
        th = 2 * math.pi * i / N
        k = _pool_radius(th, rx, ry, seed)
        outline.append((cx + rx * k * math.cos(th), cy + ry * k * math.sin(th)))
    # water
    bm = bmesh.new()
    cv = bm.verts.new((cx, cy, water_z))
    vs = [bm.verts.new((x, y, water_z)) for x, y in outline]
    for i in range(N):
        bm.faces.new([cv, vs[(i + 1) % N], vs[i]])
    water, _ = finalize_mesh(bm, name + "_Water_Mesh", name + "_Water", col, smooth=True)
    bm.free()
    water.data.materials.append(get_water_pool_material())
    # rocks around the rim + snow caps
    rng = random.Random(seed + 10)
    bm = bmesh.new()
    rim = []
    for i in range(N * 2):
        th = 2 * math.pi * i / (N * 2) + rng.uniform(-0.02, 0.02)
        k = _pool_radius(th, rx, ry, seed) * rng.uniform(1.02, 1.10)
        px, py = cx + rx * k * math.cos(th), cy + ry * k * math.sin(th)
        rr = rng.uniform(0.028, 0.055)
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rr)
        sq = rng.uniform(0.55, 0.8)
        for v in ret["verts"]:
            v.co.z *= sq
            v.co.x *= rng.uniform(0.9, 1.2)
            v.co += Vector((px, py, rr * 0.35))
            for f in v.link_faces:
                f.material_index = 0
        if rng.random() < 0.55:
            ret2 = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rr * 0.7)
            for v in ret2["verts"]:
                v.co.z = max(0.0, v.co.z) * 0.45
                v.co += Vector((px, py, rr * 0.35 + rr * 0.45))
                for f in v.link_faces:
                    f.material_index = 1
        rim.append((px, py))
    # pool floor (hides the ground inside)
    cv2 = bm.verts.new((cx, cy, 0.001))
    vs2 = [bm.verts.new((x, y, 0.001)) for x, y in outline]
    for i in range(N):
        bm.faces.new([cv2, vs2[(i + 1) % N], vs2[i]]).material_index = 2
    rocks = _finish(col, bm, name + "_Rocks", [get_matte_material("Mat_Onsen_Rock", (0.34, 0.33, 0.35), rough=0.88, bump_str=0.22),
                                              get_snow_material(),
                                              get_matte_material("Mat_Pool_Floor", (0.16, 0.30, 0.34), rough=0.9)], smooth=False)

    def inside(x, y, margin=0.0):
        dx, dy = x - cx, y - cy
        th = math.atan2(dy / ry, dx / rx)
        k = _pool_radius(th, rx, ry, seed)
        return (dx / (rx * k)) ** 2 + (dy / (ry * k)) ** 2 < (1.0 - margin) ** 2
    return {"water": water, "inside": inside, "rim": rim, "center": center, "rx": rx, "ry": ry}


def build_wood_deck(col, name, center, size, z=0.02, rot=0.0):
    bm = bmesh.new()
    sx, sy = size
    n = int(sx / 0.05)
    for i in range(n):
        _box_to_bm(bm, (-sx / 2 + (i + 0.5) * sx / n, 0, 0), (sx / n - 0.004, sy, 0.014), 0)
    for sy_ in (-sy * 0.35, sy * 0.35):
        _box_to_bm(bm, (0, sy_, -0.012), (sx, 0.02, 0.012), 0)
    return _finish(col, bm, name, [get_wood_material("Mat_Onsen_Wood", (0.30, 0.19, 0.11), (0.46, 0.30, 0.18))],
                   loc=(center[0], center[1], z), rot=rot)


def build_wood_fence(col, name, p0, p1, h=0.10, z=0.0):
    a, b = Vector(p0), Vector(p1)
    ln = (b - a).length
    n = max(2, int(ln / 0.07))
    bm = bmesh.new()
    d = (b - a).normalized()
    for i in range(n + 1):
        p = a + d * (ln * i / n)
        _box_to_bm(bm, (p.x, p.y, z + h / 2), (0.022, 0.022, h), 0)
    ang = math.atan2(d.y, d.x)
    for zz in (0.35, 0.75):
        mid = (a + b) / 2
        o = _box_to_bm(bm, (mid.x, mid.y, z + h * zz), (ln, 0.012, 0.012), 0)
        for v in o:
            q = v.co - Vector((mid.x, mid.y, 0))
            v.co.x = mid.x + q.x * math.cos(ang) - q.y * math.sin(ang)
            v.co.y = mid.y + q.x * math.sin(ang) + q.y * math.cos(ang)
    return _finish(col, bm, name, [get_wood_material("Mat_Fence_Wood", (0.34, 0.22, 0.12), (0.5, 0.34, 0.2))])


def build_stepping_stones(col, name, pts, ground, rng=None, r=0.05):
    rng = rng or random.Random(5)
    bm = bmesh.new()
    for p in pts:
        z = ground.z(p[0], p[1], default=0.0)
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=9, radius1=r * rng.uniform(0.9, 1.3),
                                    radius2=r * rng.uniform(0.7, 1.0), depth=0.014)
        for v in ret["verts"]:
            v.co += Vector((p[0], p[1], z + 0.004))
    return _finish(col, bm, name, [get_matte_material("Mat_Stepping_Stone", (0.50, 0.49, 0.50), rough=0.85, bump_str=0.2)], smooth=False)


# ------------------------------------------------------------------ New-Year bonsai
def build_bonsai_full(col, name, loc, seed=5):
    """Full, voluminous pine-style bonsai: ceramic pot, nebari roots, curved trunk, recursive branches and
    layered needle pads with snow caps.  Returns (object, list of branch-tip points in local coordinates)."""
    rng = random.Random(seed)
    bm = bmesh.new()
    tips = []

    def tube(pts, r0, r1, mat=1, segs=7):
        prev = None
        n = len(pts)
        for i, p in enumerate(pts):
            t = i / max(1, n - 1)
            r = r0 + (r1 - r0) * t
            tan = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            ref = Vector((1, 0, 0)) if abs(tan.x) < 0.8 else Vector((0, 1, 0))
            tx = tan.cross(ref).normalized()
            ty = tan.cross(tx).normalized()
            ring = [bm.verts.new(p + (tx * math.cos(2 * math.pi * k / segs) + ty * math.sin(2 * math.pi * k / segs)) * r)
                    for k in range(segs)]
            if prev:
                for k in range(segs):
                    f = bm.faces.new([prev[k], prev[(k + 1) % segs], ring[(k + 1) % segs], ring[k]])
                    f.material_index = mat
            prev = ring

    # pot (glazed ceramic with rim) + soil/snow
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.080, radius2=0.108, depth=0.050)
    for v in ret["verts"]:
        v.co.z += 0.025
        for f in v.link_faces:
            f.material_index = 0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.112, radius2=0.112, depth=0.008)
    for v in ret["verts"]:
        v.co.z += 0.050
        for f in v.link_faces:
            f.material_index = 0
    ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.100)
    for v in ret["verts"]:
        v.co.z = 0.052 + max(0.0, v.co.z) * 0.22
        for f in v.link_faces:
            f.material_index = 2
    # nebari: surface roots
    for k in range(6):
        a = k * 1.05 + rng.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0.0))
        tube([Vector((0, 0, 0.075)) + d * 0.004, Vector((0, 0, 0.060)) + d * 0.030, Vector((0, 0, 0.052)) + d * 0.060],
             0.011, 0.004, mat=1, segs=6)
    # trunk: S-curve
    trunk = [Vector((0.0, 0.0, 0.052)), Vector((-0.012, 0.006, 0.100)), Vector((0.014, 0.004, 0.150)),
             Vector((0.006, -0.010, 0.200)), Vector((-0.012, -0.004, 0.250))]
    tube(trunk, 0.016, 0.0085)
    pads = []

    def branch(start, direction, length, r, depth):
        pts = [start]
        d = direction.normalized()
        steps = 4
        for i in range(steps):
            d = (d + Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(-0.05, 0.12)))).normalized()
            pts.append(pts[-1] + d * length / steps)
        tube(pts, r, r * 0.45, segs=6)
        if depth == 0:
            tips.append(pts[-1].copy())
            pads.append((pts[-1].copy(), rng.uniform(0.038, 0.052)))
            return
        for j in range(2 + (1 if depth == 2 else 0)):
            k = rng.randint(2, 4)
            a = rng.uniform(0, 6.28)
            side = Vector((math.cos(a), math.sin(a), rng.uniform(0.1, 0.5)))
            branch(pts[k], (d + side * 0.9).normalized(), length * 0.62, r * 0.55, depth - 1)
        tips_here = pts[-1].copy()
        pads.append((tips_here, rng.uniform(0.030, 0.042)))

    for i, (zi, ang, ln) in enumerate(((0.110, 0.3, 0.115), (0.150, 2.6, 0.125), (0.185, 4.9, 0.115),
                                       (0.215, 1.5, 0.100), (0.240, 3.9, 0.090))):
        origin = trunk[min(4, int(zi / 0.052))] if False else Vector((0.0, 0.0, zi))
        branch(origin, Vector((math.cos(ang), math.sin(ang), 0.18)), ln, 0.0065, 2 if i < 3 else 1)
    pads.append((Vector((-0.012, -0.004, 0.268)), 0.040))
    tips.append(Vector((-0.012, -0.004, 0.268)))
    for c, r in pads:             # needle pads: flat ellipsoids, dark green underside, snow cap
        _sphere(bm, tuple(c), (r * 1.25, r * 1.25, r * 0.62), 3, 2)
        _sphere(bm, (c.x, c.y, c.z + r * 0.34), (r * 1.0, r * 1.0, r * 0.34), 2, 2)
    mats = [get_matte_material("Mat_Bonsai_Pot", (0.16, 0.30, 0.42), rough=0.35),
            get_matte_material("Mat_Bonsai_Bark", (0.22, 0.14, 0.09), rough=0.9, bump_str=0.5),
            get_matte_material("Mat_Bonsai_Snow", (0.96, 0.98, 1.0), rough=0.8),
            get_matte_material("Mat_Bonsai_Needles", (0.07, 0.24, 0.12), rough=0.8, bump_str=0.5)]
    obj = _finish(col, bm, name, mats, smooth=True)
    obj.location = loc
    return obj, tips


def build_ny_bonsai(col, name, loc, scale=2.0):
    """Leafless bonsai covered with Chinese New Year decorations (red lanterns, gold ingots, coins, ribbons, fairy lights)."""
    b, _tips = build_bonsai_full(col, name, loc)
    b.scale = (scale, scale, scale)
    _tips = sorted(_tips, key=lambda v: -v.z)
    pts = [(t.x, t.y, t.z - 0.012) for t in _tips[:6]] + [(t.x, t.y, t.z - 0.012) for t in _tips[6:] if abs(t.x) + abs(t.y) > 0.06][:6]
    rng = random.Random(8)
    lan_mat_cache = {}
    lights = []
    for i, p in enumerate(pts):
        wp = (loc[0] + p[0] * scale, loc[1] + p[1] * scale, loc[2] + p[2] * scale - 0.035 * scale * 0.5)
        lan = build_chinese_lantern(col, f"{name}_RedLantern{i}", wp, color_srgb=((0.95, 0.08, 0.06) if i % 3 else (0.98, 0.55, 0.08)),
                                    scale=0.30 * scale)
        lights.append(lan)
    bm = bmesh.new()
    for i, p in enumerate(pts):
        wp = Vector((loc[0] + p[0] * scale + 0.012 * scale, loc[1] + p[1] * scale - 0.014 * scale, loc[2] + p[2] * scale))
        kind = i % 3
        if kind == 0:     # gold ingot (yuanbao): flattened sphere + bumps
            _sphere(bm, tuple(wp + Vector((0, 0, -0.01 * scale))), (0.011 * scale, 0.007 * scale, 0.005 * scale), 0, 1)
            _sphere(bm, tuple(wp + Vector((0, 0, -0.005 * scale))), (0.005 * scale, 0.005 * scale, 0.006 * scale), 0, 1)
        elif kind == 1:   # red envelope
            _box_to_bm(bm, tuple(wp + Vector((0.0, 0.0, -0.02 * scale))), (0.012 * scale, 0.002 * scale, 0.020 * scale), 1)
            _box_to_bm(bm, tuple(wp + Vector((0.0, -0.001, -0.014 * scale))), (0.006 * scale, 0.002 * scale, 0.006 * scale), 0)
        else:             # coin string
            for k in range(4):
                _cyl(bm, tuple(wp + Vector((0.0, 0.0, -(0.012 + 0.009 * k) * scale))), 0.004 * scale, 0.004 * scale, 0.0012 * scale, 0, 10, axis='y')
    # tassels under lanterns
    for i, p in enumerate(pts):
        wp = Vector((loc[0] + p[0] * scale, loc[1] + p[1] * scale, loc[2] + p[2] * scale - 0.09 * scale * 0.4))
        _limb(bm, tuple(wp), tuple(wp + Vector((0, 0, -0.03 * scale))), 0.0015 * scale, 0.0035 * scale, 1, segs=5)
    deco = _finish(col, bm, name + "_Deco", [get_matte_material("Mat_NY_Gold", (0.95, 0.72, 0.14), rough=0.3, metallic=0.9),
                                            get_matte_material("Mat_NY_Red", (0.75, 0.03, 0.04), rough=0.5)])
    # warm fairy lights wound around the branches
    bm = bmesh.new()
    rng = random.Random(4)
    for i in range(46):
        t = rng.random()
        p = rng.choice(pts)
        q = rng.choice(pts)
        wp = Vector(p).lerp(Vector(q), t) + Vector((rng.uniform(-0.01, 0.01), rng.uniform(-0.01, 0.01), 0))
        _sphere(bm, (loc[0] + wp.x * scale, loc[1] + wp.y * scale, loc[2] + wp.z * scale), (0.0032 * scale,) * 3, 0, 1)
    fl = _finish(col, bm, name + "_FairyLights", [get_emissive_material("Mat_NY_FairyLight", (1.0, 0.82, 0.40), strength=10.0)], smooth=True)
    add_point_glow(col, name + "_Glow", (loc[0], loc[1], loc[2] + 0.22 * scale), 14.0 * scale, (1.0, 0.62, 0.34), 0.04, flicker=0.04, seed=11)
    return b


# ------------------------------------------------------------------ tripod camera
def build_tripod_camera(col, name, loc, rot_z=0.0, scale=1.0):
    """Small camera on a 3-leg tripod; lens points to local -Y.  Returns dict(root, flash(light), led)."""
    root = bpy.data.objects.new(name + "_Root", None)
    root.location = loc
    root.rotation_euler = (0, 0, rot_z)
    root.scale = (scale,) * 3
    col.objects.link(root)
    bm = bmesh.new()
    top = 0.17
    for k in range(3):
        a = 2 * math.pi * k / 3 + math.pi / 2
        _limb(bm, (0, 0, top), (0.055 * math.cos(a), 0.055 * math.sin(a), 0.0), 0.0032, 0.0022, 0, segs=6)
    _cyl(bm, (0, 0, top + 0.009), 0.012, 0.012, 0.018, 0, 10)
    leg = _finish(col, bm, name + "_Legs", [get_matte_material("Mat_Tripod", (0.10, 0.10, 0.12), rough=0.4, metallic=0.6)], smooth=True)
    leg.parent = root
    bm = bmesh.new()
    _box_to_bm(bm, (0, 0, top + 0.027), (0.056, 0.034, 0.034), 0)
    _box_to_bm(bm, (0, 0, top + 0.047), (0.030, 0.026, 0.010), 0)            # prism / flash housing
    _cyl(bm, (0, -0.030, top + 0.027), 0.011, 0.013, 0.026, 1, 14, axis='y')       # lens barrel
    _cyl(bm, (0, -0.0445, top + 0.027), 0.0085, 0.0085, 0.003, 2, 14, axis='y')    # glass
    body = _finish(col, bm, name + "_Body", [get_matte_material("Mat_Camera_Body", (0.82, 0.08, 0.06), rough=0.35, metallic=0.2),
                                            get_matte_material("Mat_Camera_Lens", (0.05, 0.05, 0.06), rough=0.25, metallic=0.8),
                                            get_emissive_material("Mat_Camera_Glass", (0.25, 0.45, 0.8), strength=0.8)], smooth=True)
    body.parent = root
    bm = bmesh.new()
    _sphere(bm, (0.018, -0.017, top + 0.036), (0.0028, 0.0028, 0.0028), 0, 1)
    led = _finish(col, bm, name + "_LED", [get_emissive_material(name + "_LEDMat", (1.0, 0.1, 0.05), strength=0.0)], smooth=True)
    led.parent = root
    fl = bpy.data.lights.new(name + "_Flash", 'POINT')
    fl.energy = 0.0
    fl.color = (1.0, 0.98, 0.92)
    fl.shadow_soft_size = 0.02
    fo = bpy.data.objects.new(name + "_Flash", fl)
    fo.location = (0, -0.08, top + 0.05)
    fo.parent = root
    col.objects.link(fo)
    return {"root": root, "flash": fo, "led": led, "light": fl, "top": top, "scale": scale}
