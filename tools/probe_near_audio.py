"""Read-only probe: every moving object that comes near the active camera (birds, skiers, passers-by) + dense walk curves.

    SP=folder blender -b <COPY of film.blend> --python tools/probe_near_audio.py
"""
import bpy,sys,os,json
sys.path.insert(0, os.environ.get("WF_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.compat import _fcurves_of
S = os.environ["SP"]          # folder with cam.json (tools/probe_camera_audio.py); near.json is written there
cams=json.load(open(S+"/cam.json"))
out={}
for sc in bpy.data.scenes:
    if sc.name not in cams: continue
    cam=cams[sc.name]["cam"]; d={}
    for o in sc.objects:
        if o.parent or not (o.animation_data and o.animation_data.action) or o.type=="CAMERA" or "Target" in o.name: continue
        fc={c.array_index:c for c in _fcurves_of(o) if c.data_path=="location"}
        if not fc: continue
        hid=o.hide_render
        rows=[]; mn=99
        for i in range(0,len(cam),2):
            f=1+2*i; p=[fc[k].evaluate(f) if k in fc else o.location[k] for k in range(3)]
            dd=sum((p[k]-cam[i][k])**2 for k in range(3))**.5; mn=min(mn,dd); rows.append([round(v,4) for v in p])
        if mn<2.6 and not hid: d[o.name]=dict(min=mn,pos=rows)
        # walkers: dense z
        if mn<2.6 and any(k in o.name.lower() for k in("person","ped","walk","crowd","people","npc", "shopper")):
            d[o.name]["dense"]=[[round((fc[k].evaluate(f) if k in fc else o.location[k]),5) for k in range(3)] for f in range(1,sc.frame_end+1)]
    out[sc.name]=d; print("NEAR",sc.name,{k:round(v["min"],2) for k,v in d.items()})
json.dump(out,open(S+"/near.json","w"))
