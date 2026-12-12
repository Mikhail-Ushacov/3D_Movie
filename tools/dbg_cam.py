import sys, bpy
args = sys.argv[sys.argv.index("--") + 1:]
out, pre, fr = args[0], args[1], int(args[2])
sc = next(s for s in bpy.data.scenes if s.name.startswith(pre))
for n in args[3:]:
    for o in sc.objects:
        if n in o.name: o.hide_render = True
sc.render.resolution_x, sc.render.resolution_y = 640, 360
sc.eevee.taa_render_samples = 16
sc.frame_set(fr)
cam = sc.camera
print("CAMERA", cam.name, tuple(cam.matrix_world.translation), cam.data.lens)
sc.render.filepath = out
bpy.ops.render.render(write_still=True, scene=sc.name)
