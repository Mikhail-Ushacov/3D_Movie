"""Free-camera stills of scene 4 from the saved film.blend.
blender -b film.blend --python tools/s4_view.py -- OUTDIR "frame:cx,cy,cz:tx,ty,tz:lens" ...
"""
import sys, os, bpy
args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]; os.makedirs(out, exist_ok=True)
import os
sc = next(s for s in bpy.data.scenes if s.name.startswith(os.environ.get("WF_SCENE", "04")))
bpy.context.window.scene = sc
for m in list(sc.timeline_markers):
    sc.timeline_markers.remove(m)
sc.render.resolution_x, sc.render.resolution_y = 960, 540
try:
    sc.eevee.taa_render_samples = 16
except Exception:
    pass
cd = bpy.data.cameras.new("dbgcam"); cd.clip_start = 0.003; cd.clip_end = 200
co = bpy.data.objects.new("dbgcam", cd); sc.collection.objects.link(co)
tgt = bpy.data.objects.new("dbgt", None); sc.collection.objects.link(tgt)
con = co.constraints.new('TRACK_TO'); con.target = tgt; con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'
sc.camera = co
for i, spec in enumerate(args[1:]):
    fr, cp, tp, lens = spec.split(":")
    cd.lens = float(lens)
    co.location = [float(v) for v in cp.split(",")]
    tgt.location = [float(v) for v in tp.split(",")]
    sc.frame_set(int(fr))
    sc.render.filepath = os.path.join(out, f"v{i}_{int(fr)}.png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    print("RENDERED", sc.render.filepath)
