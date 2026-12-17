"""Bakes the reflection panorama for the onsen water (scene 2): an equirectangular image of the courtyard
(buildings, trees, mountains, sky) seen from the pool, WITHOUT bathers / steam / snow.  The water shader
(core.materials.get_water_pool_material) looks it up with the reflected view vector, so the water mirrors the
surroundings for the cost of ONE texture read per pixel (EEVEE's planar probe needs ray tracing, which the film
keeps off).  Re-run it if the courtyard layout changes:

    blender -b <copy of film.blend> --python tools/bake_water_env.py -- [out.png]

Never run it on the master film.blend (it switches the engine; nothing is saved, but better safe).
"""
import sys
import math
import bpy

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = argv[0] if argv else 'D:/ssv/winter_film/assets/baked/onsen_water_env.png'
sc = bpy.data.scenes['02_Onsen_Courtyard']
bpy.context.window.scene = sc
sc.frame_set(700)
for o in sc.objects:
    nm = o.name
    hid = any(c.name.startswith(('02_Heroes', '03_Capybaras_NPC', '05_Snow_Steam_FX')) for c in o.users_collection)
    if (hid or any(k in nm for k in ('Pool_Water', 'Ripple', 'WaterProbe', 'Steam'))):
        o.hide_render = True
        o.hide_viewport = True
cam = bpy.data.objects.new('envcam', bpy.data.cameras.new('envcam'))
sc.collection.objects.link(cam)
cam.data.type = 'PANO'
try:
    cam.data.panorama_type = 'EQUIRECTANGULAR'
except Exception:
    cam.data.cycles.panorama_type = 'EQUIRECTANGULAR'
cam.data.clip_start = 0.01
cam.data.clip_end = 200.0
cam.location = (2.03, -0.5, 0.05)
cam.rotation_euler = (math.pi / 2, 0.0, math.pi / 2)          # image centre looks to -X, like Blender's world maps
for m in list(sc.timeline_markers):
    sc.timeline_markers.remove(m)
sc.camera = cam
sc.render.engine = 'CYCLES'
sc.cycles.samples = 48
sc.cycles.device = 'CPU'
try:
    sc.cycles.use_denoising = True
except Exception:
    pass
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 2048, 1024, 100
sc.view_settings.view_transform = 'Standard'
sc.view_settings.look = 'None'
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_depth = '8'
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True, scene=sc.name)
print('ENV BAKED', OUT)
