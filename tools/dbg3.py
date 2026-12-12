import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
import runpy
os.environ["WF_SCENES"]="1"
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
sc = bpy.data.scenes["01_China_Street"]
bpy.context.window.scene = sc
for f in (1, 100, 330, 500, 700, 900, 1100):
    sc.frame_set(f)
    for n in ("Rig_Pigeon_S01","Rig_Capybara_S01"):
        o = bpy.data.objects[n]
        print("POS", f, n, [round(v,3) for v in o.matrix_world.translation], "hide", o.hide_viewport, o.hide_render)
