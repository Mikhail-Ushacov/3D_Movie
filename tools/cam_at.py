"""blender -b film.blend --python tools/cam_at.py -- OUT.png SCENEPREFIX FRAME cx cy cz tx ty tz LENS [WxH]
Renders one still from a temporary free camera (for inspecting props)."""
import sys, bpy, mathutils
a = sys.argv[sys.argv.index("--") + 1:]
out, pre, fr = a[0], a[1], int(a[2])
c = [float(v) for v in a[3:9]]; lens = float(a[9])
res = tuple(int(v) for v in a[10].split("x")) if len(a) > 10 else (960, 540)
sc = next(s for s in bpy.data.scenes if s.name.startswith(pre))
cd = bpy.data.cameras.new("tmpcam"); cd.lens = lens; cd.clip_start = 0.003; cd.clip_end = 400
co = bpy.data.objects.new("tmpcam", cd); sc.collection.objects.link(co)
co.location = c[:3]
d = mathutils.Vector(c[3:6]) - mathutils.Vector(c[:3])
co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
sc.camera = co
for m in list(sc.timeline_markers): sc.timeline_markers.remove(m)
sc.render.resolution_x, sc.render.resolution_y = res
sc.render.resolution_percentage = 100
sc.eevee.taa_render_samples = 24
sc.frame_set(fr)
sc.render.filepath = out
bpy.ops.render.render(write_still=True, scene=sc.name)
