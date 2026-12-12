"""Debug shots with a free camera.
blender -b --python tools/shot.py -- OUT "SCENEPREFIX:frame:cx,cy,cz:tx,ty,tz:lens" ...
"""
import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]; os.makedirs(out, exist_ok=True)
import runpy
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
for i, spec in enumerate(args[1:]):
    pre, fr, cp, tp, lens = spec.split(":")
    sc = next(s for s in bpy.data.scenes if s.name.startswith(pre))
    bpy.context.window.scene = sc
    cd = bpy.data.cameras.new("dbgcam"); cd.lens = float(lens); cd.clip_start = 0.003
    co = bpy.data.objects.new("dbgcam", cd); sc.collection.objects.link(co)
    co.location = [float(v) for v in cp.split(",")]
    tgt = bpy.data.objects.new("dbgt", None); sc.collection.objects.link(tgt)
    tgt.location = [float(v) for v in tp.split(",")]
    con = co.constraints.new('TRACK_TO'); con.target = tgt
    con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'
    sc.camera = co
    for m in list(sc.timeline_markers): sc.timeline_markers.remove(m)
    sc.render.resolution_x, sc.render.resolution_y = 800, 450
    sc.frame_set(int(fr))
    sc.render.filepath = os.path.join(out, f"shot{i}_{sc.name[:2]}_{int(fr)}.png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    print("RENDERED", sc.render.filepath)
    bpy.data.objects.remove(co); bpy.data.objects.remove(tgt)
