"""Headless: build film, then render check frames.  Usage:
blender -b --python tools/render_check.py -- OUTDIR SCENE:FRAME[,FRAME...] ...
"""
import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
os.chdir(root)
args = sys.argv[sys.argv.index("--") + 1:]
outdir = args[0]
os.makedirs(outdir, exist_ok=True)
import runpy
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
for spec in args[1:]:
    sname, frames = spec.split(":")
    sc = next(s for s in bpy.data.scenes if s.name.startswith(sname))
    bpy.context.window.scene = sc if bpy.context.window else None
    sc.render.resolution_x, sc.render.resolution_y = 640, 360
    sc.render.resolution_percentage = 100
    if sc.render.engine == 'CYCLES':
        sc.cycles.samples = 16
    for fr in frames.split(","):
        sc.frame_set(int(fr))
        sc.render.filepath = os.path.join(outdir, f"{sc.name[:2]}_{int(fr):05d}.png")
        bpy.ops.render.render(write_still=True, scene=sc.name)
        print("RENDERED", sc.render.filepath)
