import sys, os, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
import runpy
os.environ["WF_SCENES"]="4"; os.environ["WF_NOGLOW"]="1"
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
sc = bpy.data.scenes["04_Sledding"]
bpy.context.window.scene = sc
sc.render.resolution_x, sc.render.resolution_y = 320,180
sc.frame_set(20)
import numpy as np
def test(tag):
    sc.render.filepath = os.path.join(r"C:/Users/Owner/AppData/Local/Temp/claude/s/016831508193/scratchpad", f"dbg5_{tag}.png")
    bpy.ops.render.render(write_still=True, scene=sc.name)
    img = bpy.data.images.load(sc.render.filepath)
    a = np.array(img.pixels[:]).reshape(180,320,4)
    print("TEST", tag, "top-center", a[170,160,:3].round(3), "mid", a[100,160,:3].round(3))
test("base")
w = sc.world
for n in w.node_tree.nodes:
    print("NODE", n.bl_idname, n.name, [ (i.name, getattr(i,'default_value',None) if i.type not in ('SHADER',) else '') for i in n.inputs][:4])
for n in w.node_tree.nodes:
    if n.bl_idname == 'ShaderNodeBackground': n.inputs['Strength'].default_value = 20
test("strength20")
