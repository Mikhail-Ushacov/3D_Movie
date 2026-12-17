"""blender -b --python tools/capy_probe.py -- OUTDIR   : renders the realistic NPC capybaras close up."""
import os, sys, math, bpy, mathutils
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
out = sys.argv[sys.argv.index("--") + 1]; os.makedirs(out, exist_ok=True)
from core.compat import clear_all_data, make_collection, build_sky_world, configure_scene_base
from core import timing
import assets.capybaras_npc as cn
tmp = clear_all_data()
sc = bpy.data.scenes.new("probe"); bpy.context.window.scene = sc
timing.begin_scene("02_Onsen_Courtyard")
world = build_sky_world("W", horizon_srgb=(0.88, 0.94, 1.0), zenith_srgb=(0.66, 0.82, 1.0), strength=1.3)
configure_scene_base(sc, frame_end=10, world=world, glow=False)
col = make_collection("c", sc.collection)
gb = bpy.data.objects.new("floor", bpy.data.meshes.new("floor"))
import bmesh
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=2.0); bm.to_mesh(gb.data); bm.free()
col.objects.link(gb)
sun = bpy.data.lights.new("sun", 'SUN'); sun.energy = 4
so = bpy.data.objects.new("sun", sun); so.rotation_euler = (math.radians(50), 0, math.radians(30)); col.objects.link(so)
names = sys.argv[sys.argv.index("--") + 2:] or ["pool", "big"]
objs = []
if "pool" in names:
    objs.append(("pool", cn.create_realistic_pool_capybara(sc, col, "P1", (0, 0, 0.0), rot_z=0.0, with_yuzu=True), (0.0, -0.20, 0.07), (0, 0, 0.035)))
if "big" in names:
    r, o = cn.create_big_capybara_sitting(sc, col, "B1", (0.5, 0, 0), rot_z=0.0)
    objs.append(("big", o, (0.5, -0.42, 0.14), (0.5, 0, 0.085)))
if "loaf" in names and hasattr(cn, "create_realistic_loaf_capybara"):
    r = cn.create_realistic_loaf_capybara(sc, col, "L1", (-0.5, 0, 0), rot_z=0.0)
    objs.append(("loaf", r, (-0.5, -0.30, 0.09), (-0.5, 0, 0.03)))
for pose, base_x in (("sit", 1.0), ("loaf", -1.0), ("stand", 2.0), ("bath", -2.0)):
    if pose in names:
        r, o = cn.create_realistic_capybara(sc, col, "R_" + pose, (base_x, 0, 0), rot_z=0.0, pose=pose)
        objs.append((pose, o, (base_x - 0.06, -0.20, 0.07 if pose != "sit" else 0.09), (base_x, 0, 0.032 if pose != "sit" else 0.045)))
        objs.append((pose + "_side", o, (base_x - 0.20, -0.02, 0.05), (base_x, 0.0, 0.03)))
for nm, ob, cp, tp in objs:
    cd = bpy.data.cameras.new("c"); cd.lens = 50; cd.clip_start = 0.002
    co = bpy.data.objects.new("c", cd); col.objects.link(co); co.location = cp
    co.rotation_euler = (mathutils.Vector(tp) - mathutils.Vector(cp)).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = co
    sc.render.resolution_x, sc.render.resolution_y = 800, 600
    sc.eevee.taa_render_samples = 24
    sc.frame_set(1)
    sc.render.filepath = os.path.join(out, f"{nm}.png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    print("RENDERED", sc.render.filepath)
