"""Finds cameras / characters that pass through scenery.
  blender -b --python tools/clip_check.py -- [SCENE_NUMBERS e.g. 1,2,3]  [--no-build]
Builds the film (WF_SCENES honoured), then walks every camera shot (every frame) and every hero / person root and reports
frame ranges where the point is closer than CAM_CLEAR to a building-like mesh, or underneath the terrain."""
import os, sys, re, runpy
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
os.chdir(root)
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
sel = [a for a in args if not a.startswith("--")]
if sel and not os.environ.get("WF_SCENES"):
    os.environ["WF_SCENES"] = sel[0]
if "--no-build" not in args:
    runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")

CAM_CLEAR = float(os.environ.get("CAM_CLEAR", "0.03"))
HERO_CLEAR = float(os.environ.get("HERO_CLEAR", "0.012"))
TERRAIN = re.compile(r"(Slope|Mountain|Terrain|Ground|Sidewalk_Snow|Plain|Deck_|Platform)", re.I)
SOLID = re.compile(r"(Shop|Chalet|Ryokan|House|Station|Stall|Wall|Veranda|Cafe|Lodge|Hut|Fence|Pavilion|Tower|Backdrop|BD_|Gate|Table|Counter|Kiosk|Arch|Rack|Pine|Tree|Car|Taxi|Billboard)", re.I)


def fc_eval(obj, path, idx, f, default):
    ad = obj.animation_data
    if ad and ad.action:
        try:
            from core.compat import _fcurves_of
            for fc in _fcurves_of(obj):
                if fc.data_path == path and fc.array_index == idx:
                    return fc.evaluate(f)
        except Exception:
            pass
    return default


def build_bvh(objs):
    verts, polys = [], []
    for o in objs:
        me = o.data
        mw = o.matrix_world
        base = len(verts)
        verts.extend([tuple(mw @ v.co) for v in me.vertices])
        for p in me.polygons:
            polys.append(tuple(base + i for i in p.vertices))
    return BVHTree.FromPolygons(verts, polys) if polys else None


def ranges(fr):
    out, a, b = [], None, None
    for f in fr:
        if a is None:
            a = b = f
        elif f - b <= 3:
            b = f
        else:
            out.append((a, b)); a = b = f
    if a is not None:
        out.append((a, b))
    return out


total = 0
for sc in bpy.data.scenes:
    if sc.name.startswith("00_"):
        continue
    bpy.context.window.scene = sc
    bpy.context.view_layer.update()
    allm = [o for o in sc.objects if o.type == 'MESH' and o.data and len(o.data.polygons) and o.scale[0] > 0.01]
    terr = [o for o in allm if TERRAIN.search(o.name)]
    solid = [o for o in allm if SOLID.search(o.name) and not TERRAIN.search(o.name)]
    btree, bterr = build_bvh(solid), build_bvh(terr)
    print(f"\n=== {sc.name}: {len(solid)} solid meshes, {len(terr)} terrain meshes")
    # cameras: every frame of every shot
    marks = sorted(sc.timeline_markers, key=lambda m: m.frame)
    for i, m in enumerate(marks):
        cam = m.camera
        if cam is None:
            continue
        f1 = (marks[i + 1].frame - 1) if i + 1 < len(marks) else sc.frame_end
        bad = {}
        under = []
        for f in range(m.frame, f1 + 1):
            p = Vector((fc_eval(cam, "location", 0, f, cam.location.x), fc_eval(cam, "location", 1, f, cam.location.y),
                        fc_eval(cam, "location", 2, f, cam.location.z)))
            if btree:
                hit = btree.find_nearest(p)
                if hit and hit[0] is not None and hit[3] < CAM_CLEAR:
                    # which object? nearest by bbox test
                    bad.setdefault(round(hit[3], 3), []).append(f)
            if bterr:
                down = bterr.ray_cast(p, Vector((0, 0, -1)))
                up = bterr.ray_cast(p, Vector((0, 0, 1)))
                if (down[0] is None and up[0] is not None) or (down[0] is not None and down[3] < CAM_CLEAR * 0.7):
                    under.append(f)
        fr = sorted(f for v in bad.values() for f in v)
        if fr:
            total += 1
            print(f"  CAM {cam.name:34s} near-solid frames {[(a, b) for a, b in ranges(fr)][:6]}")
        if under:
            total += 1
            print(f"  CAM {cam.name:34s} UNDER/IN ground frames {ranges(under)[:6]}")
    # characters
    chars = [o for o in sc.objects if (o.name.startswith(("Rig_Capybara", "Rig_Pigeon", "Rig_CapyNPC")) or (o.type == 'EMPTY' and re.search(r"(Walker|Crowd|Plaza|Shopper|Guest|Rider|NPC|Pax|Pass)", o.name) and o.parent is None))]
    for o in chars:
        if o.animation_data is None and not re.search(r"(Crowd|Plaza|Shopper|Guest|Walker)", o.name):
            continue
        fr = []
        for f in range(sc.frame_start, sc.frame_end + 1, 4):
            if any(c.type == 'CHILD_OF' and c.influence > 0.01 for c in o.constraints):
                continue
            p = Vector((fc_eval(o, "location", 0, f, o.location.x), fc_eval(o, "location", 1, f, o.location.y),
                        fc_eval(o, "location", 2, f, o.location.z))) + Vector((0, 0, 0.03))
            if btree:
                hit = btree.find_nearest(p)
                if hit and hit[0] is not None and hit[3] < HERO_CLEAR:
                    fr.append(f)
        if fr:
            total += 1
            print(f"  CHAR {o.name:30s} inside/touching solid at frames {ranges(fr)[:6]}")
print(f"\nclip_check: {total} problem group(s)")
