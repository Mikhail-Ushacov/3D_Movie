"""Read-only probe for sound perspective: active camera (position, aim, lens) and moving sources, one value per 2 frames.

    WF_CAM_OUT=out.json blender -b <COPY of film.blend> --python tools/probe_camera_audio.py

Only animation curves are evaluated (no depsgraph), so it takes seconds."""
import bpy, os, sys, json, re
sys.path.insert(0, os.environ.get("WF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.compat import _fcurves_of  # noqa: E402

STEP = 2
SRC = re.compile(r"(Traffic_\d+|Taxi|Snowmobile|Groomer|Cabin$|Cab0$|Cab\d+$|Sled$|Hero_Sled|NPC|Skier|Rider|Chair|Rocket)", re.I)


def curves(o):
    try:
        return {(c.data_path, c.array_index): c for c in _fcurves_of(o)} if o.animation_data and o.animation_data.action else {}
    except Exception:
        return {}


def loc_at(o, fc, f):
    return [round((fc[("location", i)].evaluate(f) if ("location", i) in fc else o.location[i]), 4) for i in range(3)]


res = {}
for sc in bpy.data.scenes:
    if sc.name.startswith("00_"):
        continue
    fr = list(range(sc.frame_start, sc.frame_end + 1, STEP))
    ms = sorted((m.frame, m.camera) for m in sc.timeline_markers if m.camera)
    cams = {}
    for _, c in ms:
        if c.name in cams:
            continue
        tgt = next((k.target for k in c.constraints if getattr(k, "target", None) is not None), None)
        cams[c.name] = (c, curves(c), tgt, curves(tgt) if tgt else None,
                        [k.type for k in c.constraints], c.parent.name if c.parent else None)
    rows = []
    for f in fr:
        cur = ms[0][1]
        for a, c in ms:
            if a <= f:
                cur = c
        c, fc, t, ft, _, _ = cams[cur.name]
        if t is not None:
            aim = loc_at(t, ft, f)
        else:
            from mathutils import Euler, Vector
            e = Euler([fc[("rotation_euler", i)].evaluate(f) if ("rotation_euler", i) in fc else c.rotation_euler[i] for i in range(3)])
            p = loc_at(c, fc, f)
            v = e.to_matrix() @ Vector((0, 0, -1))
            aim = [round(p[i] + v[i], 4) for i in range(3)]
        lens = c.data.lens
        rows.append(loc_at(c, fc, f) + aim + [round(lens, 1)])
    d = {"step": STEP, "f0": sc.frame_start, "cam": rows, "cams": {k: (v[2].name if v[2] else None, v[4], v[5]) for k, v in cams.items()}, "src": {}}
    for o in sc.objects:
        if SRC.search(o.name) and o.parent is None:
            fc = curves(o)
            if any(k[0] == "location" for k in fc):
                d["src"][o.name] = [loc_at(o, fc, f) for f in fr]
            elif len(d.setdefault("static", {})) < 60:
                d["static"][o.name] = [round(v, 3) for v in o.location]
    res[sc.name] = d
json.dump(res, open(os.environ["WF_CAM_OUT"], "w"))
for s, d in res.items():
    print("[cam]", s, d["cams"], "\n   src", sorted(d["src"])[:70], "\n   static", sorted(d.get("static", {}))[:40])
