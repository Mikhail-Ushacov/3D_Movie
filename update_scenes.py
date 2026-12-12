"""Quick partial update of film.blend - no full build_all.

  blender -b film.blend --python update_scenes.py -- 4,5        # rebuild scenes 4 and 5, save
  blender -b film.blend --python update_scenes.py                # auto: scenes whose .py changed
  blender -b film.blend --python update_scenes.py -- --audio-only   # only music/sfx (sound_map.py, audio.py)
  blender -b film.blend --python update_scenes.py -- --master-only  # only master_movie + audio
  options: --no-save (do not write film.blend)   --all (every scene)

Or open film.blend in Blender, open this file in the Text Editor and press Run Script
(scenes: set WF_SCENES=4,5 or edit FORCE below; it does not save - use File > Save).

Auto mode compares hashes stored in 00_Master_Film["wf_hashes"] (written by build_all.py and by this
script).  A change in a shared module of core/ or assets/ rebuilds every scene.  The sound events of
scenes that are NOT rebuilt are read back from scene["wf_events"], so the soundtrack stays complete.
"""
import os
import sys
import json
import bpy

FORCE = ""   # e.g. "4,5" when running from the Text Editor

# ---- project folder ----
root = None
try:
    root = os.path.dirname(os.path.abspath(__file__))
except NameError:
    pass
if not root or not os.path.exists(os.path.join(root, "core")):
    for t in bpy.data.texts:
        if t.filepath:
            c = os.path.dirname(bpy.path.abspath(t.filepath))
            if os.path.exists(os.path.join(c, "core")):
                root = c
                break
if not root or not os.path.exists(os.path.join(root, "core")):
    root = r"C:\Users\Owner\Desktop\ssv\winter_film"
if root not in sys.path:
    sys.path.insert(0, root)
for m in list(sys.modules):
    if m.startswith(("core", "assets", "scenes")):
        del sys.modules[m]

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
flags = {a for a in argv if a.startswith("--")}
nums = [a for a in argv if not a.startswith("--")]
spec = (nums[0] if nums else "") or FORCE or os.environ.get("WF_SCENES", "")

from core import timing, wf_state                      # noqa: E402
from core.compat import set_active_scene               # noqa: E402
from core.materials import reset_material_cache        # noqa: E402

MASTER = "00_Master_Film"
master = bpy.data.scenes.get(MASTER)
if master is None:
    sys.exit("00_Master_Film not found - run the full build_all.py first")

names = timing.SCENES_ORDER
cur = wf_state.compute(root)
old = wf_state.stored(master)
rebuild = set()
if "--all" in flags:
    rebuild = set(names)
elif spec:
    rebuild = {names[int(x) - 1] for x in spec.split(",") if x.strip()}
elif "--audio-only" in flags or "--master-only" in flags:
    pass
else:
    if cur["shared"] != old.get("shared"):
        rebuild = set(names)
    else:
        rebuild = {n for n in names if cur[n] != old.get(n)}
do_audio = bool(rebuild) or "--audio-only" in flags or "--master-only" in flags or \
    cur["audio"] != old.get("audio") or cur["master"] != old.get("master")
print(f"[update] rebuild scenes: {sorted(rebuild) or '-'}; master+audio: {do_audio}")
if not rebuild and not do_audio:
    print("[update] nothing changed")
    sys.exit(0) if bpy.app.background else None
    raise SystemExit

# ---- remove the old versions of the scenes to rebuild ----
try:
    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
except Exception:
    pass
tmp = None
if rebuild:
    tmp = bpy.data.scenes.new("__update_tmp__")
    set_active_scene(tmp)
for n in rebuild:
    sc = bpy.data.scenes.get(n)
    if sc is None:
        continue
    for col in list(sc.collection.children_recursive):
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    for o in list(sc.collection.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for col in list(sc.collection.children_recursive):
        try:
            bpy.data.collections.remove(col)
        except Exception:
            pass
    bpy.data.scenes.remove(sc)
if rebuild:
    for _ in range(3):
        bpy.data.orphans_purge(do_recursive=True)

# ---- rebuild ----
timing.reset_events()
for n in names:                                         # events of scenes that stay as they are
    if n not in rebuild and bpy.data.scenes.get(n):
        timing.EVENTS.extend(wf_state.load_events(bpy.data.scenes[n]))

if rebuild:
    from assets.heroes import HeroAssetLibrary
    from scenes.scene_01_city import build_scene_01
    from scenes.scene_02_onsen import build_scene_02
    from scenes.scene_03_cablecar import build_scene_03
    from scenes.scene_04_sledding import build_scene_04
    from scenes.scene_05_ski import build_scene_05
    from scenes.scene_06_market_cafe import build_scene_06
    fns = dict(zip(names, [build_scene_01, build_scene_02, build_scene_03,
                           build_scene_04, build_scene_05, build_scene_06]))
    reset_material_cache()
    print("[update] hero library...")
    lib = HeroAssetLibrary(build_scene=tmp)
    for n in names:
        if n in rebuild:
            print(f"[update] building {n}...")
            sc = fns[n](lib)
            wf_state.store_events(sc, timing.EVENTS)
    bpy.data.scenes.remove(tmp)
    for sc in bpy.data.scenes:
        for vl in sc.view_layers:
            for o in sc.objects:
                if o.type == 'ARMATURE':
                    o.hide_render = True
                    o.show_in_front = False
                    try:
                        o.hide_set(True, view_layer=vl)
                    except Exception:
                        pass

if do_audio:
    print("[update] master + audio...")
    from scenes.master_movie import build_master_film_scene, enable_live_scene_auto_switch
    if "--audio-only" in flags:
        from core.audio import build_soundtrack, add_preview_audio
        build_soundtrack(master)
        add_preview_audio()
    else:
        master = build_master_film_scene()
        enable_live_scene_auto_switch()
    set_active_scene(master)

keys = set(rebuild) | ({"audio", "master"} if do_audio else set())
if rebuild:
    keys.add("shared")
wf_state.record(master, root, keys if cur["shared"] == old.get("shared") or rebuild == set(names) else keys - {"shared"})
if bpy.app.background and "--no-save" not in flags and bpy.data.filepath:
    bpy.ops.wm.save_mainfile()
    print("[update] saved", bpy.data.filepath)
print("[update] done")
