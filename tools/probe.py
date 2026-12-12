import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
from core.compat import clear_all_data
from assets.heroes import HeroAssetLibrary
from assets.capybaras_npc import create_big_capybara_sitting, create_realistic_pool_capybara
from core.compat import make_collection
tmp = clear_all_data()
lib = HeroAssetLibrary(build_scene=tmp)
sc = bpy.data.scenes.new("probe"); col = make_collection("c", sc.collection)
def bb(o):
    import mathutils
    pts=[o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]
    return [round(min(p[i] for p in pts),3) for i in range(3)],[round(max(p[i] for p in pts),3) for i in range(3)]
bpy.context.window.scene = sc
for nm, fn in (("capy", lib.spawn_capybara), ("pigeon", lib.spawn_pigeon), ("hat", lib.spawn_hat), ("poncho", lib.spawn_poncho)):
    rig, mesh = fn(sc, col, "P", location=(0,0,0))
    bpy.context.view_layer.update()
    print(nm, rig.name, mesh.name, "mesh bb", bb(mesh))
    if rig.type == 'ARMATURE':
        print("  bones:", [b.name for b in rig.data.bones])
        print("  bone heads:", {b.name:[round(x,3) for x in b.head_local] for b in rig.data.bones if b.name in ("root","body","pelvis","head","foot.L","chest")})
big = create_big_capybara_sitting(sc, col, "big", (0,0,0))
print("big", type(big), [ (o.name) for o in (big if isinstance(big,(tuple,list)) else [big])])
