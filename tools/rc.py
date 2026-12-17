"""Render check frames from the saved film.blend (no rebuild).
blender -b film.blend --python tools/rc.py -- OUTDIR [WxH] SCENEPREFIX:frame,frame ...
"""
import sys, os, bpy
args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]; os.makedirs(out, exist_ok=True)
res = (640, 360)
rest = args[1:]
if rest and "x" in rest[0] and ":" not in rest[0]:
    res = tuple(int(v) for v in rest[0].split("x")); rest = rest[1:]
for spec in rest:
    pre, frames = spec.split(":")
    sc = next(s for s in bpy.data.scenes if s.name.startswith(pre))
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    try:
        sc.eevee.taa_render_samples = 24
    except Exception:
        pass
    for fr in frames.split(","):
        # animation render of ONE frame: in background mode Scene.frame_set() does not evaluate a scene that is not the
        # context scene (camera markers / animation would stay at frame 1), the animation renderer always does
        sc.frame_start = sc.frame_end = sc.frame_current = int(fr)
        sc.render.image_settings.file_format = 'PNG'
        sc.render.use_file_extension = True
        sc.render.use_overwrite = True
        sc.render.filepath = os.path.join(out, f"{sc.name[:2]}_#####")
        bpy.ops.render.render(animation=True, scene=sc.name)
        print("RENDERED", sc.render.filepath, fr)
