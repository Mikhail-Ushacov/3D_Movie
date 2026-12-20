"""Close-up of the hero poncho in each rebuilt scene of film.blend (run on a COPY).
  blender -b film_copy.blend --python tools/poncho_check.py -- OUTDIR [frame] [WxH]
Writes OUTDIR/<scene prefix>_poncho.png and prints the poncho material name per scene."""
import sys, os, bpy, mathutils
args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]; os.makedirs(out, exist_ok=True)
frame = int(args[1]) if len(args) > 1 else 200
res = tuple(int(v) for v in args[2].split("x")) if len(args) > 2 else (960, 720)
for sc in bpy.data.scenes:
    pon = [o for o in sc.objects if o.name.startswith("Mohair_Poncho_")]
    if not pon:
        continue
    o = pon[0]
    mats = [m.name for m in o.data.materials if m]
    psys = [(m.name, m.particle_system.settings.name, m.particle_system.settings.count, m.particle_system.settings.hair_length)
            for m in o.modifiers if m.type == 'PARTICLE_SYSTEM']
    print("SCENE", sc.name, o.name, "mats", mats, "hair", psys)
    sc.frame_start = sc.frame_end = sc.frame_current = frame
    bpy.context.window.scene = sc
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg)
    pts = [oe.matrix_world @ mathutils.Vector(c) for c in oe.bound_box]
    c = sum(pts, mathutils.Vector()) / 8
    cd = bpy.data.cameras.new("chk"); cd.lens = 70; cd.clip_start = 0.002
    co = bpy.data.objects.new("chk", cd); sc.collection.objects.link(co)
    cp = c + mathutils.Vector((-0.07, -0.10, 0.07))
    co.location = cp
    co.rotation_euler = (c - cp).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = co
    for m in list(sc.timeline_markers):
        sc.timeline_markers.remove(m)
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.eevee.taa_render_samples = 32
    sc.render.use_motion_blur = False
    sc.render.image_settings.file_format = 'PNG'
    sc.render.use_file_extension = True
    sc.render.filepath = os.path.join(out, f"{sc.name[:2]}_poncho_#####")
    bpy.ops.render.render(animation=True, scene=sc.name)
    print("RENDERED", sc.name)
