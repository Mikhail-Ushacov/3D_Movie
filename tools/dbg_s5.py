import sys, os, bpy, runpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
sc = next(s for s in bpy.data.scenes if s.name.startswith("05"))
bpy.context.window.scene = sc
for f in (5190, 5330, 5380, 5440, 5520, 5700, 5900):
    sc.frame_set(f)
    out = [f"f={f}"]
    for n in ("Rig_Capybara_S05", "Rig_Pigeon_S05"):
        o = bpy.data.objects[n]
        out.append(f"{n[4:10]} {tuple(round(v, 2) for v in o.matrix_world.translation)} s={o.scale[0]:.3f}")
    cam = sc.camera
    mk = [m for m in sc.timeline_markers if m.frame <= f]
    c = max(mk, key=lambda m: m.frame).camera if mk else None
    out.append(f"cam {c.name if c else None} {tuple(round(v, 2) for v in c.matrix_world.translation) if c else ''}")
    print("DBG", " | ".join(out))
