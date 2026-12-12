import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
import runpy
os.environ["WF_SCENES"]="1"
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
sc = bpy.data.scenes["01_China_Street"]
bpy.context.window.scene = sc
sc.render.resolution_x, sc.render.resolution_y = 320,180
sc.frame_set(330)
import numpy as np
def test(tag):
    sc.render.filepath = os.path.join(r"C:/Users/Owner/AppData/Local/Temp/claude/s/016831508193/scratchpad", f"dbg_{tag}.png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    img = bpy.data.images.load(sc.render.filepath)
    a = np.array(img.pixels[:]).reshape(-1,4)
    print("TEST", tag, "mean", a[:,:3].mean().round(3), "min", a[:,:3].min().round(3))
test("with_glare")
