"""Close-ups that follow an object: blender -b --python tools/shot_follow.py -- OUT "SCENEPREFIX:OBJECT:frame:dx,dy,dz:lens" ...
(the camera sits at object position + offset and looks at the object + (0,0,0.06)); also renders the scene's own camera
frames given as "SCENEPREFIX:cam:frame"."""
import sys, os, bpy, runpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]; os.makedirs(out, exist_ok=True)
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
for i, spec in enumerate(args[1:]):
    parts = spec.split(":")
    pre, objn, fr = parts[:3]
    off, lens = (parts[3], parts[4]) if len(parts) >= 5 else ("0,0,0", "35")
    sc = next(s for s in bpy.data.scenes if s.name.startswith(pre))
    bpy.context.window.scene = sc
    sc.render.resolution_x, sc.render.resolution_y = 800, 450
    if objn == "cam":
        sc.frame_set(int(fr))
        sc.render.filepath = os.path.join(out, f"cam_{sc.name[:2]}_{int(fr)}.png")
        bpy.ops.render.render(write_still=True, scene=sc.name)
        continue
    sc.frame_set(int(fr))
    ob = bpy.data.objects[objn]
    p = ob.matrix_world.translation.copy()
    dx, dy, dz = [float(v) for v in off.split(",")]
    cd = bpy.data.cameras.new("fcam"); cd.lens = float(lens); cd.clip_start = 0.003
    co = bpy.data.objects.new("fcam", cd); sc.collection.objects.link(co)
    co.location = (p.x + dx, p.y + dy, p.z + dz)
    tgt = bpy.data.objects.new("ft", None); sc.collection.objects.link(tgt)
    tgt.location = (p.x, p.y, p.z + 0.06)
    con = co.constraints.new('TRACK_TO'); con.target = tgt
    con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'
    sc.camera = co
    for m in list(sc.timeline_markers): sc.timeline_markers.remove(m)
    sc.render.filepath = os.path.join(out, f"f{i}_{objn}_{int(fr)}.png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    print("RENDERED", sc.render.filepath)
    bpy.data.objects.remove(co); bpy.data.objects.remove(tgt)
