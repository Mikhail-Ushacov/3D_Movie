"""Look-dev renders of the photo-real capybaras on a neutral ground with sun + sky.
  blender -b --python tools/capy_look.py -- OUTDIR [pose[:view] ...] [--res 960x720] [--hair N] [--child C]
views: side | q (three-quarter front) | front | close (head close-up).  Prints render seconds per image."""
import os, sys, math, time
import bpy, bmesh, mathutils
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]; os.makedirs(out, exist_ok=True)
opts = {}
rest = []
i = 1
while i < len(argv):
    if argv[i].startswith("--"):
        opts[argv[i][2:]] = argv[i + 1]; i += 2
    else:
        rest.append(argv[i]); i += 1
specs = rest or ["stand:side", "stand:q", "sit:q", "loaf:q"]
from core.compat import clear_all_data, make_collection, build_sky_world, configure_scene_base
from core import timing
import assets.capybaras_npc as cn
from assets import capy_shape as cs
clear_all_data()
sc = bpy.data.scenes.new("look"); bpy.context.window.scene = sc
timing.begin_scene("02_Onsen_Courtyard")
world = build_sky_world("W", horizon_srgb=(0.88, 0.94, 1.0), zenith_srgb=(0.55, 0.72, 1.0), strength=1.0)
configure_scene_base(sc, frame_end=10, world=world, glow=False, motion_blur=False)
col = make_collection("c", sc.collection)
gm = bpy.data.meshes.new("floor"); bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=4.0); bm.to_mesh(gm); bm.free()
gb = bpy.data.objects.new("floor", gm); col.objects.link(gb)
fm = bpy.data.materials.new("floor"); fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.22, 0.17, 1); gm.materials.append(fm)
sun = bpy.data.lights.new("sun", 'SUN'); sun.energy = 3.5; sun.angle = math.radians(2.0); sun.color = (1.0, 0.92, 0.80)
so = bpy.data.objects.new("sun", sun); so.rotation_euler = (math.radians(55), 0, math.radians(-35)); col.objects.link(so)
res = tuple(int(v) for v in opts.get("res", "960x720").split("x"))
SCL = 3.0
made = {}
for k, spec in enumerate(specs):
    pose, view = (spec.split(":") + ["side"])[:2]
    if pose not in made:
        x0 = 1.0 * len(made)
        rig, ob = cn.create_realistic_capybara(sc, col, "L_" + pose, (x0, 0, 0), rot_z=0.0, pose=pose, scale=SCL,
                                               tone=int(opts.get("tone", "0")), hair_count=int(opts.get("hair", "6000")),
                                               child=int(opts.get("child", "6")))
        made[pose] = x0
    x0 = made[pose]
    hz = {"stand": 0.045, "sit": 0.06, "loaf": 0.035, "bath": 0.04}[pose] * SCL * cs.SCALE / 0.6e-3
    tgt = mathutils.Vector((x0, 0.0, hz))
    L = 0.15 * SCL * cs.SCALE / 0.6e-3 * float(opts.get("lens", "55")) / 55.0
    if view == "side":
        cp = tgt + mathutils.Vector((-L * 1.6, 0.0, 0.0))
    elif view == "photo":                       # like the reference photo: from the side, ~25 deg toward the head
        cp = tgt + mathutils.Vector((-L * 1.45, -L * 0.68, L * 0.12))
    elif view == "front":
        cp = tgt + mathutils.Vector((0.0, -L, 0.02))
    elif view == "close":
        hc = cn._geom(pose)["head_center"] * cs.SCALE * SCL
        tgt = mathutils.Vector((x0 + hc[0], hc[1] - 0.004 * SCL, hc[2] - 0.004 * SCL))
        cp = tgt + mathutils.Vector((-0.045 * SCL, -0.05 * SCL, 0.012 * SCL))
    else:
        cp = tgt + mathutils.Vector((-0.65 * L, -0.75 * L, 0.10 * L))
    cd = bpy.data.cameras.new("c"); cd.lens = float(opts.get("lens", "55")); cd.clip_start = 0.002
    co = bpy.data.objects.new("c", cd); col.objects.link(co); co.location = cp
    co.rotation_euler = (tgt - cp).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = co
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.eevee.taa_render_samples = int(opts.get("samples", "32"))
    sc.frame_set(1)
    sc.render.filepath = os.path.join(out, f"{pose}_{view}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True, scene=sc.name)
    print("RENDERED %s %.1fs" % (sc.render.filepath, time.time() - t))
