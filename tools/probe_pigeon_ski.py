"""Measures how high the pigeon's lowest mesh point is above its rig origin for several pose_pigeon_ski settings."""
import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
from core.compat import clear_all_data, make_collection
from assets.heroes import HeroAssetLibrary
from core.animation import pose_pigeon_ski
tmp = clear_all_data()
lib = HeroAssetLibrary(build_scene=tmp)
sc = bpy.data.scenes.new("probe"); col = make_collection("c", sc.collection)
bpy.context.window.scene = sc
rig, mesh = lib.spawn_pigeon(sc, col, "P", location=(0, 0, 0))
def low(f):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    z = min((ev.matrix_world @ v.co).z for v in me.vertices)
    ev.to_mesh_clear()
    return z
f = 1
for crouch in (0.0, 0.4, 0.55, 0.65):
    for drop in (0.0, 0.012, -0.010, -0.020):
        pose_pigeon_ski(rig, f, crouch=crouch, lean=0.3, push=0.0, spread=0.18, drop=drop)
        print("PROBE crouch=%.2f drop=%.3f lowest_z=%.4f" % (crouch, drop, low(f)))
        f += 1
