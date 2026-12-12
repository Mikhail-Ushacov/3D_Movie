"""blender -b --python tools/build_and_save.py  -> builds everything and writes film.blend"""
import os, sys, runpy, bpy
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root); os.chdir(root)
runpy.run_path(os.path.join(root, "build_all.py"), run_name="__main__")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(root, "film.blend"))
print("SAVED film.blend")
