"""Parts of the gondola line shared by scenes 4 and 5: driven bull wheels on a post, heavy lattice towers, snow drifts round their feet and the
snow-drift terminal (a big drift with a tunnel mouth the cabins drive out of)."""
import math
import numpy as np
import bmesh
from mathutils import Vector

from core.compat import finalize_mesh, kf_obj, set_key_interp
from core.materials import get_matte_material, get_snow_material
from assets.people import _limb
from assets.props_shared import _box_to_bm
from assets.props_extra import _finish, _cyl


def _mats():
    return [get_matte_material("Mat_Lift_Tower", (0.20, 0.22, 0.26), rough=0.38, metallic=0.85),      # 0 steel
            get_matte_material("Mat_Lift_Wheel", (0.62, 0.10, 0.08), rough=0.4, metallic=0.5),         # 1 red
            get_matte_material("Mat_Lift_Footing", (0.50, 0.50, 0.53), rough=0.9)]                      # 2 concrete


def _ring(bm, ri, ro, z0, z1, segs, mat):
    """flat annulus (rim of the wheel)"""
    for k in range(segs):
        a0, a1 = 2 * math.pi * k / segs, 2 * math.pi * (k + 1) / segs
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        vi = [bm.verts.new((ri * c, ri * s, z)) for z in (z0, z1) for c, s in ((c0, s0), (c1, s1))]   # 0:i0 z0, 1:i1 z0, 2:i0 z1, 3:i1 z1
        vo = [bm.verts.new((ro * c, ro * s, z)) for z in (z0, z1) for c, s in ((c0, s0), (c1, s1))]
        for f in ([vo[2], vo[3], vi[3], vi[2]],       # top
                  [vi[0], vi[1], vo[1], vo[0]],       # bottom
                  [vo[0], vo[1], vo[3], vo[2]],       # outer wall
                  [vi[2], vi[3], vi[1], vi[0]]):      # inner wall
            fc = bm.faces.new(f)
            fc.material_index = mat


def build_lift_wheel(col, name, cx, cy, z_cable, R, ground_z, post_r=0.045, plate_r=0.10, plate_h=0.03):
    """Horizontal bull wheel (red rim, steel spokes and hub) on a steel post.  The wheel's origin is its centre, so animating rotation_euler.z spins it.
    Returns (wheel, post)."""
    zw = z_cable - 0.017                      # rim top touches the underside of the cable
    Ro = R - 0.02
    bm = bmesh.new()
    _ring(bm, Ro - 0.04, Ro, -0.016, 0.016, 40, 1)
    for k in range(6):
        a = math.pi * k / 3.0
        _limb(bm, (0, 0, 0), ((Ro - 0.035) * math.cos(a), (Ro - 0.035) * math.sin(a), 0.0), 0.010, 0.008, 0, segs=6)
    _cyl(bm, (0, 0, 0), 0.050, 0.050, 0.060, 0, segs=18)
    mats = _mats()
    wheel = _finish(col, bm, name, mats, loc=(cx, cy, zw))
    bm = bmesh.new()
    top = zw - 0.03
    _cyl(bm, (0, 0, (top + ground_z) / 2), post_r, post_r, top - ground_z, 0, segs=14)
    _cyl(bm, (0, 0, ground_z + plate_h / 2), plate_r, plate_r, plate_h, 2, segs=20)
    _cyl(bm, (0, 0, ground_z + plate_h + 0.02), post_r * 1.45, post_r * 1.2, 0.04, 0, segs=14)
    _cyl(bm, (0, 0, top - 0.03), post_r * 1.5, post_r * 1.5, 0.05, 0, segs=14)
    post = _finish(col, bm, name + "_Post", mats, loc=(cx, cy, 0.0))
    return wheel, post


def spin_wheel(wheel, frames, dist_fn, R, restore='BEZIER'):
    """the wheel turns with the cable: angle = distance travelled by the cable / R (clockwise seen from above)"""
    set_key_interp('LINEAR')
    for f in frames:
        kf_obj(wheel, f, rot=(0.0, 0.0, -dist_fn(f) / R))
    set_key_interp(restore)


def build_heavy_tower(col, name, cx, cy, yaw, zl, zr, z_top, half=0.85, sheaves=(-0.30, 0.30)):
    """Heavy lattice H-tower, perpendicular to the line (yaw): two tapered four-legged masts at +-half of the line centre (cx, cy), the left one standing on
    zl, the right one on zr (world heights), a box-truss cross-beam at z_top and a red sheave block over each cable."""
    bm = bmesh.new()
    z_m = z_top + 0.15                            # masts run up to the top chord of the cross-beam (the cables pass UNDER it, between the masts)
    for sgn, zb in ((-1.0, zl), (1.0, zr)):
        mx = sgn * half
        H = z_m - zb
        bs = 0.10 + 0.045 * min(H, 3.2)          # half spread of the legs at the foot
        ts = 0.055                                # ... and under the beam
        r0, r1 = 0.014 + 0.004 * min(H, 3.2), 0.010
        legs = [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]
        for sx, sy in legs:
            _limb(bm, (mx + sx * bs, sy * bs, zb), (mx + sx * ts, sy * ts, z_m), r0, r1, 0, segs=7)
        n = max(3, int(H / 0.38))
        levels = [zb + H * (k + 0.5) / (n + 0.5) for k in range(n + 1)] + [z_m]
        levels = [zb] + levels
        for k, z in enumerate(levels):
            t = (z - zb) / H
            s = bs + (ts - bs) * t
            ring = [(mx + a * s, b * s, z) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if k:
                for i in range(4):
                    _limb(bm, ring[i], ring[(i + 1) % 4], 0.007, 0.007, 0, segs=5)
            if k:
                zp = levels[k - 1]
                tp = (zp - zb) / H
                sp = bs + (ts - bs) * tp
                ringp = [(mx + a * sp, b * sp, zp) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                for i in range(4):          # X braces on every face
                    j = (i + 1) % 4
                    _limb(bm, ringp[i], ring[j], 0.0055, 0.0055, 0, segs=4)
                    _limb(bm, ringp[j], ring[i], 0.0055, 0.0055, 0, segs=4)
        fw = 2 * bs + 0.14                    # concrete footing
        _box_to_bm(bm, (mx, 0.0, zb + 0.04), (fw, fw, 0.16), 2)
    # cross-beam: two chords and a zigzag between them
    x0, x1 = -half - 0.14, half + 0.14
    _box_to_bm(bm, (0.0, 0.0, z_top + 0.150), (x1 - x0, 0.085, 0.040), 0)        # top chord
    _box_to_bm(bm, (0.0, 0.0, z_top + 0.022), (x1 - x0, 0.065, 0.030), 0)        # bottom chord (just above the cables)
    nz = 12
    for k in range(nz):
        xa = x0 + (x1 - x0) * k / nz
        xb = x0 + (x1 - x0) * (k + 1) / nz
        if k % 2 == 0:
            _limb(bm, (xa, 0, z_top + 0.022), (xb, 0, z_top + 0.150), 0.006, 0.006, 0, segs=4)
        else:
            _limb(bm, (xa, 0, z_top + 0.150), (xb, 0, z_top + 0.022), 0.006, 0.006, 0, segs=4)
    for sx in sheaves:
        _box_to_bm(bm, (sx, 0, z_top - 0.012), (0.060, 0.090, 0.036), 1)             # sheave block on the cable
        _box_to_bm(bm, (sx, 0, z_top + 0.011), (0.020, 0.030, 0.016), 0)              # its hanger
    return _finish(col, bm, name, _mats(), loc=(cx, cy, 0.0), rot=yaw)


def build_drift(col, name, ground, cx, cy, r=0.55, h=0.32, seed=1, ry=None, rings=7, segs=30):
    """low snow mound round the foot of a mast; its rim is sunk into the snow"""
    ry = ry or r
    rnd = np.random.RandomState(seed)
    ph = rnd.uniform(0, 6.28, 3)
    bm = bmesh.new()
    rows = []
    for k in range(rings + 1):
        t = k / float(rings)
        row = []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            wob = 1.0 + 0.16 * math.sin(2 * a + ph[0]) + 0.09 * math.sin(3 * a + ph[1])
            x, y = cx + r * wob * t * math.cos(a), cy + ry * wob * t * math.sin(a)
            hh = h * (0.5 + 0.5 * math.cos(math.pi * t)) ** 1.3 * (1.0 + 0.18 * math.sin(a * 2 + ph[2]))
            z = ground.z(x, y, default=0.0) + hh - (0.03 if k == rings else 0.0)
            row.append(bm.verts.new((x, y, z)))
        rows.append(row)
    for k in range(rings):
        for j in range(segs):
            jn = (j + 1) % segs
            bm.faces.new([rows[k][j], rows[k][jn], rows[k + 1][jn], rows[k + 1][j]])
    obj, _ = finalize_mesh(bm, name, name, col, smooth=True)
    bm.free()
    obj.data.materials.append(get_snow_material())
    return obj


def build_terminal_drift(col, name, ground, cx, ax, y_back, y_mouth, back, h_top, arch_x, arch_top_abs, side_h=0.38, seed=3):
    """The bottom terminal as an enormous snow drift: a ridge (full height h_top above the snow between y_back and y_mouth, sloping away on the other
    sides) whose north end is cut off in a vertical face with an arched tunnel mouth (half-width arch_x, top at the absolute height arch_top_abs).
    Cabins drive in and out through the mouth.  Returns (drift, face)."""
    rnd = np.random.RandomState(seed)
    ph = rnd.uniform(0, 6.28, 4)
    step = 0.08
    xs = np.arange(cx - ax, cx + ax + 1e-6, step)
    ys = np.arange(y_back - back, y_mouth + 1e-6, step)
    ys[-1] = y_mouth

    def hgt(x, y):
        t = abs(x - cx) / ax
        gx = math.cos(0.5 * math.pi * min(1.0, t)) ** 2
        gy = 1.0 if y >= y_back else math.cos(0.5 * math.pi * min(1.0, (y_back - y) / back)) ** 2
        g = gx * gy
        if g <= 1e-6:
            return 0.0
        n = 1.0 + 0.07 * math.sin(1.7 * x + ph[0]) * math.cos(1.3 * y + ph[1]) + 0.05 * math.sin(3.1 * x + 2.2 * y + ph[2])
        return h_top * g * n

    bm = bmesh.new()
    grid = []
    for y in ys:
        row = []
        for x in xs:
            h = hgt(x, y)
            row.append(bm.verts.new((x, y, ground.z(x, y, default=0.0) + h - (0.04 if h <= 1e-6 else 0.0))))
        grid.append(row)
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            bm.faces.new([grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]])
    drift, _ = finalize_mesh(bm, name, name, col, smooth=True)
    bm.free()
    drift.data.materials.append(get_snow_material())
    # the vertical face with the tunnel mouth
    bm = bmesh.new()
    xm = list(xs)
    for i in range(len(xm) - 1):
        xa, xb = xm[i], xm[i + 1]
        quad = []
        for x in (xa, xb):
            zg = ground.z(x, y_mouth, default=0.0)
            top = zg + hgt(x, y_mouth)
            u = (x - cx) / arch_x
            if abs(u) < 1.0:
                bot = zg + side_h + (arch_top_abs - zg - side_h) * math.sqrt(max(0.0, 1.0 - u * u))
            else:
                bot = zg - 0.04
            quad.append((x, y_mouth, bot, top))
        (xa, _, ba, ta), (xb, _, bb, tb) = quad
        if ta - ba < 1e-4 and tb - bb < 1e-4:
            continue
        bm.faces.new([bm.verts.new((xa, y_mouth, ba)), bm.verts.new((xb, y_mouth, bb)), bm.verts.new((xb, y_mouth, tb)), bm.verts.new((xa, y_mouth, ta))])
    face, _ = finalize_mesh(bm, name + "_Face", name + "_Face", col, smooth=False)
    bm.free()
    face.data.materials.append(get_snow_material())
    return drift, face
