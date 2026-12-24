"""Read-only probe: raw walk curves of the heroes (root position, foot / leg swing) for per-footfall sound sync.

    WF_FEET_OUT=out.json blender -b <COPY of film.blend> --python tools/probe_footfalls.py

Writes {scene: {rig: {"f": [...], "x","y","z","yaw": [...], "<bone>": [...swing angle...]}}}, one value per frame.
tools/footfalls.py turns the curves into footfall frames.  Nothing in the .blend is changed or saved.
"""
import bpy, os, sys, json
sys.path.insert(0, os.environ.get("WF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.compat import _fcurves_of  # noqa: E402

BONES = ("foot.L", "foot.R", "leg.L", "leg.R")
out = {}
for sc in bpy.data.scenes:
    if sc.name.startswith("00_"):
        continue
    d = out[sc.name] = {}
    for o in sc.objects:
        if o.type != 'ARMATURE' or not o.animation_data or not o.animation_data.action:
            continue
        fcs = list(_fcurves_of(o))
        bones = sorted({c.data_path.split('"')[1] for c in fcs if c.data_path.startswith("pose.bones")})
        r = {"bones": bones}
        fr = range(sc.frame_start, sc.frame_end + 1)
        for c in fcs:
            key = None
            if c.data_path == "location":
                key = "xyz"[c.array_index]
            elif c.data_path == "rotation_euler" and c.array_index == 2:
                key = "yaw"
            elif c.data_path.startswith("pose.bones") and "rotation" in c.data_path:
                b = c.data_path.split('"')[1]
                if (b in BONES or "leg" in b.lower() or "foot" in b.lower()) and c.array_index == 0:
                    key = b
            if key:
                r[key] = [round(c.evaluate(f), 5) for f in fr]
        d[o.name] = r
json.dump(out, open(os.environ["WF_FEET_OUT"], "w"))
print("[feet]", {s: {k: [b for b in v if b not in ("bones",)] for k, v in d.items() if len(v) > 1} for s, d in out.items()})
