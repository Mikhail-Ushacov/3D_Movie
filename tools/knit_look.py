"""Look-dev close-ups of the hero capybara + poncho and pigeon + hat (compare the knit textures).
  blender -b --python tools/knit_look.py -- OUTDIR [--res 1280x960] [--samples 48]
Renders: capy_poncho_q / capy_poncho_top / pigeon_hat_q."""
import os, sys, math
import bpy, bmesh, mathutils
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]; os.makedirs(out, exist_ok=True)
opts = {}
i = 1
while i < len(argv):
    if argv[i].startswith("--"):
        opts[argv[i][2:]] = argv[i + 1]; i += 2
    else:
        i += 1
from core.compat import clear_all_data, make_collection, build_sky_world, configure_scene_base
from assets.heroes import HeroAssetLibrary, attach_hat_to_pigeon, attach_poncho_to_capybara
tmp = clear_all_data()
lib = HeroAssetLibrary(build_scene=tmp)
sc = bpy.data.scenes.new("look"); bpy.context.window.scene = sc
world = build_sky_world("W", horizon_srgb=(0.88, 0.94, 1.0), zenith_srgb=(0.55, 0.72, 1.0), strength=1.0)
configure_scene_base(sc, frame_end=10, world=world, glow=False, motion_blur=False)
col = make_collection("c", sc.collection)
gm = bpy.data.meshes.new("floor"); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=1.0); bm.to_mesh(gm); bm.free()
gb = bpy.data.objects.new("floor", gm); col.objects.link(gb)
fm = bpy.data.materials.new("floor"); fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.8, 0.8, 0.82, 1); gm.materials.append(fm)
sun = bpy.data.lights.new("sun", 'SUN'); sun.energy = 3.5; sun.angle = math.radians(3.0)
so = bpy.data.objects.new("sun", sun); so.rotation_euler = (math.radians(50), 0, math.radians(-30)); col.objects.link(so)

rig_p, _ = lib.spawn_pigeon(sc, col, "L", location=(0.0, 0.0, 0.0), rot_z=0.0)
rig_h, _ = lib.spawn_hat(sc, col, "L")
attach_hat_to_pigeon(rig_h, rig_p, influence=1.0)
rig_c, _ = lib.spawn_capybara(sc, col, "L", location=(0.25, 0.0, 0.0), rot_z=0.0)
rig_o, _ = lib.spawn_poncho(sc, col, "L")
attach_poncho_to_capybara(rig_o, rig_c, influence=1.0)
bpy.context.view_layer.update()

res = tuple(int(v) for v in opts.get("res", "1280x960").split("x"))
sc.render.resolution_x, sc.render.resolution_y = res
sc.eevee.taa_render_samples = int(opts.get("samples", "48"))


def shot(name, target, offset, lens=85):
    tgt = mathutils.Vector(target)
    cp = tgt + mathutils.Vector(offset)
    cd = bpy.data.cameras.new("c"); cd.lens = lens; cd.clip_start = 0.002
    co = bpy.data.objects.new("c_" + name, cd); col.objects.link(co); co.location = cp
    co.rotation_euler = (tgt - cp).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = co
    sc.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    print("RENDERED", sc.render.filepath)


def world_center(rig):
    pts = []
    for ch in rig.children:
        for c in ch.bound_box:
            pts.append(ch.matrix_world @ mathutils.Vector(c))
    return sum(pts, mathutils.Vector()) / len(pts)


hc = world_center(rig_h)
oc = world_center(rig_o)
print("hat center", hc, "poncho center", oc)
shot("pigeon_hat_q", hc, (-0.07, -0.10, 0.05))
shot("capy_poncho_q", oc, (-0.09, -0.13, 0.08))
shot("capy_poncho_top", oc, (0.0, -0.05, 0.16))
shot("capy_poncho_far", oc + mathutils.Vector((0, 0, 0.02)), (-0.16, -0.22, 0.10), lens=70)
