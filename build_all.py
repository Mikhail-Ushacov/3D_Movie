import os
import sys
import time
import bpy

# ------------------------------------------------------------------------------
# 1. Project folder discovery
# ------------------------------------------------------------------------------
script_dir = None
try:
    for t in bpy.data.texts:
        if t.filepath:
            cand = os.path.dirname(bpy.path.abspath(t.filepath))
            if os.path.exists(os.path.join(cand, "core")):
                script_dir = cand
                break
except Exception:
    pass
if not script_dir:
    try:
        cand = os.path.dirname(os.path.abspath(__file__))
        if os.path.exists(os.path.join(cand, "core")):
            script_dir = cand
    except Exception:
        pass
if not script_dir:
    cwd = os.getcwd()
    if os.path.exists(os.path.join(cwd, "core")):
        script_dir = cwd
    elif os.path.exists(os.path.join(cwd, "winter_film", "core")):
        script_dir = os.path.join(cwd, "winter_film")
if not script_dir or not os.path.exists(os.path.join(script_dir, "core")):
    fallback = r"C:\Users\Owner\Desktop\ssv\winter_film"
    if os.path.exists(os.path.join(fallback, "core")):
        script_dir = fallback
    else:
        raise RuntimeError("Folder 'winter_film' with 'core' not found. Open build_all.py from the project folder.")
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)
for mod_name in list(sys.modules.keys()):
    if mod_name.startswith(("core", "assets", "scenes")):
        del sys.modules[mod_name]

# ------------------------------------------------------------------------------
# 2. Imports
# ------------------------------------------------------------------------------
from core import timing
from core.compat import clear_all_data, set_active_scene
from core.materials import reset_material_cache
from assets.heroes import HeroAssetLibrary
from scenes.scene_01_city import build_scene_01
from scenes.scene_02_onsen import build_scene_02
from scenes.scene_03_cablecar import build_scene_03
from scenes.scene_04_sledding import build_scene_04
from scenes.scene_05_ski import build_scene_05
from scenes.scene_06_market_cafe import build_scene_06
from scenes.master_movie import build_master_film_scene, enable_live_scene_auto_switch

BUILDERS = [
    ("01_China_Street", build_scene_01),
    ("02_Onsen_Courtyard", build_scene_02),
    ("03_CableCar", build_scene_03),
    ("04_Sledding", build_scene_04),
    ("05_SkiDescent", build_scene_05),
    ("06_Market_Cafe", build_scene_06),
]


def build_entire_winter_film(only=None):
    """only: optional set of scene numbers (1..6) for quick iteration, e.g. WF_SCENES=1,3"""
    if only is None:
        env = os.environ.get("WF_SCENES", "").strip()
        only = {int(x) for x in env.split(",") if x.strip()} or None
    t0 = time.time()
    print("=" * 78)
    print(f"Winter short film  |  {timing.TOTAL_FRAMES} frames @ {timing.FPS} fps = "
          f"{timing.TOTAL_FRAMES / timing.FPS / 60:.2f} min")
    print(f"Project Root: {script_dir}")
    print("=" * 78)

    temp_scene = clear_all_data()
    reset_material_cache()
    timing.reset_events()

    print("[1] Building shared hero library (Capybara, Pigeon, Hat, Poncho)...")
    hero_lib = HeroAssetLibrary(build_scene=temp_scene)

    built = []
    for i, (name, fn) in enumerate(BUILDERS, start=1):
        if only and i not in only:
            continue
        print(f"[{i + 1}] Building {name}  ({timing.SCENE_FRAMES[name]} frames / {timing.SCENE_FRAMES[name] // timing.FPS} s)...")
        sc_built = fn(hero_lib)
        built.append(sc_built)
        try:
            from core import clip_tune
            clip_tune.tune_scene(sc_built)
        except Exception as exc:
            print("[clip_tune]", repr(exc))
        try:
            from core import fur_cull
            fur_cull.cull_scene(sc_built)
        except Exception as exc:
            print("[fur_cull]", repr(exc))
        try:
            from core import wf_state
            wf_state.store_events(sc_built, timing.EVENTS)
        except Exception as exc:
            print("[wf_state events]", repr(exc))

    print("[8] Assembling master movie + audio...")
    master = build_master_film_scene()
    enable_live_scene_auto_switch()
    set_active_scene(master)
    try:
        from core import wf_state
        wf_state.record(master, script_dir, None if not only else
                        {"shared", "audio", "master"} | {n for i, (n, _) in enumerate(BUILDERS, 1) if i in only})
    except Exception as exc:
        print("[wf_state hashes]", repr(exc))

    if temp_scene and temp_scene.name in bpy.data.scenes and built:
        bpy.context.window.scene = built[0]
        bpy.context.view_layer.update()
        bpy.data.scenes.remove(temp_scene)
    if built and bpy.context.window:
        bpy.context.window.scene = built[0]

    # hide every rig bone display in all scenes (the meshes keep deforming)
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

    print("=" * 78)
    print(f"SUCCESS in {time.time() - t0:.1f} s")
    for sc in bpy.data.scenes:
        print(f"  - {sc.name}: frames {sc.frame_start}..{sc.frame_end} ({sc.frame_end / 24:.1f} s), "
              f"{len(sc.timeline_markers)} camera markers")
    print("=" * 78)


if __name__ == "__main__":
    build_entire_winter_film()
