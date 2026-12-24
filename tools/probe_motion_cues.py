"""Read-only probe: dump timing cues for the soundtrack from film.blend.

    blender -b film.blend --python tools/probe_motion_cues.py

Writes render/audio/motion_cues.json : camera markers, scene events, rider air/carve frames,
tower passes of lift / gondola.  Nothing in the .blend is changed or saved.
"""
import bpy, os, sys, json, math
import numpy as np

ROOT = os.environ.get("WF_ROOT") or os.path.dirname(os.path.abspath(bpy.data.filepath))   # WF_ROOT: probe a copy of film.blend kept elsewhere
sys.path.insert(0, ROOT)
from core.compat import _fcurves_of  # noqa: E402


def series(obj, f0, f1, step=2):
    fc = {(c.data_path, c.array_index): c for c in _fcurves_of(obj)}
    def ev(path, i, f, default=0.0):
        c = fc.get((path, i))
        return c.evaluate(f) if c else default
    fr = np.arange(f0, f1 + 1, step)
    loc = np.array([[ev("location", i, f, obj.location[i]) for i in range(3)] for f in fr])
    yaw = np.array([ev("rotation_euler", 2, f, obj.rotation_euler[2]) for f in fr])
    return fr, loc, np.unwrap(yaw)


def evaluated(sc, obj, f0, f1, step):
    """world position of obj at each frame (frame_set on the scene, which must be the window scene in background mode)"""
    bpy.context.window.scene = sc
    fr = np.arange(f0, f1 + 1, step)
    pts = []
    for f in fr:
        sc.frame_set(int(f))
        pts.append(tuple(obj.matrix_world.translation))
    return fr, np.array(pts)


def tower_list(sc):
    """(name, world position) of the lift towers; matrix_world is zero until the scene is evaluated once"""
    bpy.context.window.scene = sc
    sc.frame_set(sc.frame_start)
    return [(o.name, tuple(o.matrix_world.translation)) for o in sc.objects
            if "Tower" in o.name and o.type == 'MESH' and "Master" not in o.name]


def ground_bvh(obj):
    from mathutils.bvhtree import BVHTree
    me = obj.data
    mw = obj.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    return BVHTree.FromPolygons(verts, polys)


def height_above(bvh, loc):
    from mathutils import Vector
    h = []
    for p in loc:
        hit = bvh.ray_cast(Vector((p[0], p[1], p[2] + 3.0)), Vector((0, 0, -1)), 8.0)
        h.append(p[2] - hit[0].z if hit[0] is not None else np.nan)
    h = np.array(h)
    return np.where(np.isnan(h), np.nanmedian(h), h)


def air_and_carves(fr, loc, yaw, bvh, thr=0.04):
    h = height_above(bvh, loc)
    h = h - np.percentile(h, 25)          # rig origin is not exactly at the ground
    air = h > thr
    airs, i, n = [], 0, len(fr)
    while i < n:
        if air[i]:
            j = i
            while j + 1 < n and air[j + 1]:
                j += 1
            if fr[j] - fr[i] >= 6:
                airs.append((int(fr[i]), int(fr[j]), float(h[i:j + 1].max())))
            i = j + 1
        else:
            i += 1
    dy = np.gradient(yaw, fr)
    a = np.convolve(np.abs(dy), np.ones(5) / 5, mode="same")
    carves = []
    thr2 = max(0.004, np.percentile(a, 70))
    for i in range(2, n - 2):
        if a[i] > thr2 and a[i] >= a[i - 1] and a[i] >= a[i + 1] and (not carves or fr[i] - carves[-1][0] > 40):
            carves.append((int(fr[i]), float(np.sign(dy[i])), float(a[i])))
    sp = np.linalg.norm(np.diff(loc[:, :2], axis=0), axis=1) / np.diff(fr)
    speed = [(int(fr[i]), float(sp[i])) for i in range(0, len(sp), 15)]
    return airs, carves, speed


def tower_passes(fr, loc, towers, thr=0.9):
    out = []
    for name, p in towers:
        d = np.linalg.norm(loc[:, :2] - np.array(p[:2]), axis=1)
        i = int(np.argmin(d))
        if d[i] < thr and 0 < i < len(fr) - 1:
            out.append((int(fr[i]), name, float(d[i])))
    return sorted(out)


cues = {}
for sc in bpy.data.scenes:
    if sc.name.startswith("00_"):
        continue
    d = {"frames": [sc.frame_start, sc.frame_end],
         "markers": sorted((m.frame, m.name) for m in sc.timeline_markers)}
    ev = sc.get("wf_events")
    d["events"] = json.loads(ev) if isinstance(ev, str) else (list(ev) if ev else [])
    cues[sc.name] = d

# ---- scene 4: sled
sc = bpy.data.scenes["04_Sledding"]
sled = sc.objects["S04_Hero_Sled"]
fr, loc, yaw = series(sled, 600, 2050, 2)
a, c, s = air_and_carves(fr, loc, yaw, ground_bvh(sc.objects["Run_Slope"]))
cues["04_Sledding"].update(air=a, carves=c, speed=s)

# ---- scene 5: riders (rigs keyed directly) + gondola passing towers
sc = bpy.data.scenes["05_SkiDescent"]
bvh5 = ground_bvh(sc.objects["Mountain"])
for who, nm in (("capy", "Rig_Capybara_S05"), ("pigeon", "Rig_Pigeon_S05")):
    o = sc.objects[nm]
    fr, loc, yaw = series(o, 1300, 5220, 2)
    a, c, s = air_and_carves(fr, loc, yaw, bvh5)
    cues["05_SkiDescent"][who] = dict(air=a, carves=c, speed=s,
                                      z0=float(loc[0, 2]), z1=float(loc[-1, 2]))
towers = tower_list(sc)
cab = sc.objects["S05_Cab0"]
fr, loc = evaluated(sc, cab, 1, 945, 3)       # the cabin is not keyed on the object: evaluate the frames
cues["05_SkiDescent"]["towers_cab"] = tower_passes(fr, loc, towers, 3.2)
cues["05_SkiDescent"]["n_towers"] = len(towers)

# ---- scene 3: the rider chair passes towers
sc = bpy.data.scenes["03_CableCar"]
towers = tower_list(sc)
rig = sc.objects["Rig_Pigeon_S03"]
try:
    fr, loc = evaluated(sc, rig, 346, 2200, 3)
    cues["03_CableCar"]["towers_ride"] = tower_passes(fr, loc, towers, 3.2)
    cues["03_CableCar"]["n_towers"] = len(towers)
except Exception as e:
    print("S3 tower probe failed:", e)

out = os.path.join(ROOT, "render", "audio", "motion_cues.json")
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(cues, open(out, "w"), indent=1, default=str)
print("[probe] wrote", out)
