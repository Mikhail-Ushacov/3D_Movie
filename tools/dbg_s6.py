import sys, os, bpy, runpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
sc = next(s for s in bpy.data.scenes if s.name.startswith("06"))
bpy.context.window.scene = sc
for rn in ("Rig_Pigeon_S06", "Rig_Capybara_S06"):
    rig = bpy.data.objects[rn]
    for f in (1980, 2040, 2100):
        sc.frame_set(f)
        pb = rig.pose.bones["head"]
        h = rig.matrix_world @ pb.head
        t = rig.matrix_world @ pb.tail
        # the facing direction = bone local -Y axis / +Y; print both axes in world space
        m = rig.matrix_world.to_3x3() @ pb.matrix.to_3x3()
        print("DBG", rn[4:10], f, "fwd(z)", tuple(round(v, 2) for v in m.col[2]), "up(y)", tuple(round(v, 2) for v in m.col[1]))
