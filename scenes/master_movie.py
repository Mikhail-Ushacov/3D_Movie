import bpy
from core import timing
from core.timing import SCENES_ORDER, SCENE_FRAMES

# ------------------------------------------------------------------------------
# Master scene "00_Master_Film" : 5 scenes in the sequencer, cross-faded, with the
# complete sound-track placed from the events the scenes reported.
# ------------------------------------------------------------------------------
XFADE = 16          # frames of cross-dissolve between scenes


def build_master_film_scene():
    master_name = "00_Master_Film"
    master = bpy.data.scenes.get(master_name) or bpy.data.scenes.new(master_name)
    master.render.fps = timing.FPS
    master.frame_start = 1
    master.frame_end = timing.TOTAL_FRAMES
    master.render.resolution_x, master.render.resolution_y = 1920, 1080
    for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            master.render.engine = eng
            break
        except Exception:
            continue
    try:
        master.render.image_settings.media_type = 'VIDEO'
    except Exception:
        pass
    try:
        master.render.image_settings.file_format = 'FFMPEG'
    except Exception as exc:
        print("[ffmpeg format]", exc)
    master.render.ffmpeg.format = 'MPEG4'
    master.render.ffmpeg.codec = 'H264'
    master.render.ffmpeg.audio_codec = 'AAC'
    master.render.ffmpeg.audio_bitrate = 192

    if not master.sequence_editor:
        master.sequence_editor_create()
    se = master.sequence_editor
    coll = se.strips if hasattr(se, "strips") else se.sequences
    for s in list(coll):
        coll.remove(s)

    start = 1
    prev = None
    strips = []
    for i, sname in enumerate(SCENES_ORDER):
        sc = bpy.data.scenes.get(sname)
        n = SCENE_FRAMES[sname]
        if sc is not None:
            strip = coll.new_scene(name=f"Strip_{sname}", scene=sc, channel=1 if i % 2 == 0 else 2,
                                   frame_start=start)
            strip.scene_input = 'CAMERA'
            try:
                strip.frame_final_end = start + n
            except Exception:
                pass
            strips.append((sname, strip, start, n))
        start += n - timing.TRANSITION[sname]

    # smooth cross-dissolves in the overlaps (each scene is designed to start / end on a matching image)
    for (n0, s0, st0, len0), (n1, s1, st1, len1) in zip(strips[:-1], strips[1:]):
        x = timing.TRANSITION[n0]
        if x <= 0:
            continue
        made = False
        for kw in ({"length": x}, {"frame_end": st1 + x}):
            try:
                e = coll.new_effect(name=f"Xfade_{n0}_{n1}", type='GAMMA_CROSS', channel=3,
                                    frame_start=st1, input1=s0, input2=s1, **kw)
                made = True
                break
            except Exception as exc:
                last_exc = exc
        if not made:
            print("[xfade skipped]", n0, n1, repr(last_exc))

    # sound track
    try:
        from core.audio import build_soundtrack
        build_soundtrack(master)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print("[audio skipped]", repr(exc))

    print(f"Master '{master_name}': {master.frame_end} frames = {master.frame_end / timing.FPS / 60:.2f} min")
    return master


# ------------------------------------------------------------------------------
# Live auto-switch of the 3D viewport scene while playing
# ------------------------------------------------------------------------------
def _deferred_scene_switch(next_scene_name):
    next_sc = bpy.data.scenes.get(next_scene_name)
    if next_sc and bpy.context.window:
        bpy.context.window.scene = next_sc
        next_sc.frame_set(next_sc.frame_start)
        try:
            bpy.ops.screen.animation_play()
        except Exception:
            pass
    return None


def _on_frame_change(scene, depsgraph=None):
    if scene.name in SCENES_ORDER:
        idx = SCENES_ORDER.index(scene.name)
        if scene.frame_current >= scene.frame_end:
            next_name = SCENES_ORDER[(idx + 1) % len(SCENES_ORDER)]
            bpy.app.timers.register(lambda: _deferred_scene_switch(next_name), first_interval=0.01)


def enable_live_scene_auto_switch():
    for h in list(bpy.app.handlers.frame_change_post):
        if getattr(h, "__name__", "") == "_on_frame_change":
            bpy.app.handlers.frame_change_post.remove(h)
    bpy.app.handlers.frame_change_post.append(_on_frame_change)


def next_scene():
    cur = bpy.context.scene.name
    if cur in SCENES_ORDER:
        nxt = SCENES_ORDER[(SCENES_ORDER.index(cur) + 1) % len(SCENES_ORDER)]
        bpy.context.window.scene = bpy.data.scenes[nxt]
        bpy.data.scenes[nxt].frame_set(1)


def prev_scene():
    cur = bpy.context.scene.name
    if cur in SCENES_ORDER:
        prv = SCENES_ORDER[(SCENES_ORDER.index(cur) - 1) % len(SCENES_ORDER)]
        bpy.context.window.scene = bpy.data.scenes[prv]
        bpy.data.scenes[prv].frame_set(1)
