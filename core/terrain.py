"""Terrain helpers: ground sampling (so nothing floats / sinks), organic snow drifts,
fractal mountains."""
import math
import numpy as np
import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from .compat import value_noise_2d


class GroundSampler:
    """BVH over the given mesh objects (world space).  z(x, y) = top surface height."""

    def __init__(self, objs):
        verts, polys = [], []
        for o in objs:
            me = o.data
            mw = o.matrix_basis if o.parent is None else o.matrix_world
            base = len(verts)
            verts.extend([tuple(mw @ v.co) for v in me.vertices])
            for p in me.polygons:
                polys.append(tuple(base + i for i in p.vertices))
        self.tree = BVHTree.FromPolygons(verts, polys)

    def z(self, x, y, default=0.0, zmax=90.0, zmin=None):
        hit = self.tree.ray_cast(Vector((x, y, zmax)), Vector((0.0, 0.0, -1.0)))
        if hit[0] is None:
            return default
        return hit[0].z

    def normal(self, x, y):
        hit = self.tree.ray_cast(Vector((x, y, 90.0)), Vector((0.0, 0.0, -1.0)))
        return hit[1] if hit[0] is not None else Vector((0, 0, 1))


def fbm(nx, ny, seed=1, octaves=5, base=3, gain=0.5):
    """Smooth fractal noise in [-1, 1]-ish, shape (ny, nx)."""
    out = np.zeros((ny, nx), dtype=np.float32)
    amp, tot = 1.0, 0.0
    g = base
    for o in range(octaves):
        out += amp * value_noise_2d(ny, nx, g, g, seed=seed + o * 17)
        tot += amp
        amp *= gain
        g *= 2
    return out / tot


def _mesh_from_grid(name, X, Y, Z, collection, material=None, smooth=True):
    ny, nx = Z.shape
    verts = np.stack([X, Y, Z], axis=-1).reshape(-1, 3)
    faces = []
    # make sure the surface faces UP (descending axes would otherwise flip the winding)
    a0 = verts[0]; ax = verts[1] - a0; ay = verts[nx] - a0
    flip = float(np.cross(ax, ay)[2]) < 0.0
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            f = (a, a + 1, a + nx + 1, a + nx)
            faces.append(f[::-1] if flip else f)
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata(verts.tolist(), [], faces)
    me.update()
    me.polygons.foreach_set('use_smooth', [smooth] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    if material is not None:
        me.materials.append(material)
    return obj


def snow_drift(collection, name, center, length, width, height, ground_z=0.0, rot=0.0,
               seed=1, material=None, nu=34, nv=14, ground=None):
    """Organic wind-swept snow bank that is tucked into the ground at its rim.
    `ground` (GroundSampler) lets it follow uneven surfaces."""
    u = np.linspace(-1.0, 1.0, nu)
    v = np.linspace(-1.0, 1.0, nv)
    U, V = np.meshgrid(u, v)
    n = fbm(nu, nv, seed=seed, octaves=3, base=3)
    env_u = np.clip(1.0 - U ** 2, 0.0, 1.0) ** 0.75
    skew = 0.25 * np.sin(U * 2.4 + seed)
    env_v = np.clip(1.0 - (V - skew) ** 2, 0.0, 1.0) ** 1.15
    h = height * env_u * env_v * (0.78 + 0.35 * n)
    lx = U * length * 0.5
    ly = V * width * 0.5
    c, s = math.cos(rot), math.sin(rot)
    X = center[0] + lx * c - ly * s
    Y = center[1] + lx * s + ly * c
    if ground is not None:
        gz = np.array([[ground.z(X[j, i], Y[j, i], default=ground_z) for i in range(nu)] for j in range(nv)])
    else:
        gz = np.full_like(h, ground_z)
    Z = gz + h - 0.0025          # rim sinks slightly: no gap against the ground
    return _mesh_from_grid(name, X, Y, Z, collection, material)


def heightfield(collection, name, x0, x1, y0, y1, nx, ny, height_fn, material=None, smooth=True):
    xs = np.linspace(x0, x1, nx)
    ys = np.linspace(y0, y1, ny)
    X, Y = np.meshgrid(xs, ys)
    Z = height_fn(X, Y)
    return _mesh_from_grid(name, X, Y, Z, collection, material, smooth)


def mountain_range(collection, name, x0, x1, y_front, depth, peak, seed=3, material=None,
                   nx=110, ny=34, base_z=-0.02, axis='x'):
    """Ridged fractal range: a wall of peaks along x, receding in +/- y depth."""
    n_main = fbm(nx, ny, seed=seed, octaves=6, base=3)
    n_ridge = 1.0 - np.abs(fbm(nx, ny, seed=seed + 50, octaves=5, base=2))
    xs = np.linspace(x0, x1, nx)
    ys = np.linspace(y_front, y_front - depth, ny)
    X, Y = np.meshgrid(xs, ys)
    t = (np.arange(ny) / (ny - 1))[:, None]
    profile = np.sin(np.clip(t, 0, 1) * math.pi * 0.5) ** 0.8          # rises away from viewer
    edge = np.clip(np.minimum((X - x0), (x1 - X)) / (0.18 * (x1 - x0)), 0, 1)
    Z = base_z + peak * profile * (0.35 + 0.65 * np.clip(n_ridge, 0.0, 1.0) ** 1.6) * (0.65 + 0.5 * n_main) * edge
    Z = np.maximum(Z, base_z)
    if axis == 'y':          # wall runs along Y (x0..x1 are then Y limits, y_front is the X of the front edge)
        X, Y = Y, X
    return _mesh_from_grid(name, X, Y, Z, collection, material)
