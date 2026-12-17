"""Runs inside Blender (started by render_film.py):
1. renders every scene to PNG frames (resumable),
2. replaces the scene strips of 00_Master_Film by the rendered image sequences (same cross-fades,
   the sound strips stay) and encodes MPEG-4 / H.264 + AAC."""
import os
import sys
import shutil
import time
import argparse
import bpy

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
from core import timing  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--quality", default="final")
ap.add_argument("--scenes", default="")
ap.add_argument("--out", required=True)
ap.add_argument("--frames", required=True)
ap.add_argument("--range", default="")
ap.add_argument("--no-resume", action="store_true")
ap.add_argument("--assemble-only", action="store_true")
ap.add_argument("--no-assemble", action="store_true", help="only render frames (parallel workers; render_film.py assembles once)")
ap.add_argument("--part", type=int, default=0, help="worker index 0..parts-1: renders only its share of the frames")
ap.add_argument("--parts", type=int, default=1)
ap.add_argument("--step", type=int, default=1, help="render every n-th frame (preview); the assembly shows each twice, ...")
a = ap.parse_args(argv)

# fast = the quick look: no ray tracing, 8 samples, no motion blur / volumetrics / bloom, half resolution
PRESET = {"preview": dict(pct=50, samples=16), "final": dict(pct=100, samples=64),
          "fast": dict(pct=50, samples=8, fast=True)}[a.quality]
only = {int(x) for x in a.scenes.split(",") if x.strip()}
STEP = max(1, a.step)


def set_quality(sc):
    r = sc.render
    r.resolution_x, r.resolution_y = 1920, 1080
    r.resolution_percentage = PRESET["pct"]
    r.fps = timing.FPS
    for attr in ("taa_render_samples",):
        try:
            setattr(sc.eevee, attr, PRESET["samples"])
        except Exception:
            pass
    try:
        r.film_transparent = False
    except Exception:
        pass
    if PRESET.get("fast"):
        ev = sc.eevee
        for attr, val in (("use_raytracing", False), ("shadow_ray_count", 1), ("shadow_step_count", 4),
                          ("volumetric_samples", 12), ("volumetric_tile_size", '8'), ("use_volumetric_shadows", False),
                          ("taa_samples", 4)):
            try:
                setattr(ev, attr, val)
            except Exception:
                pass
        r.use_motion_blur = False
        try:                                        # bloom (compositor Glare) off
            if hasattr(sc, "compositing_node_group"):
                sc.compositing_node_group = None
            else:
                sc.use_nodes = False
        except Exception:
            pass
        r.image_settings.compression = 10           # PNG: encode fast


def frame_name(i):
    """file name of the rendered frame that shows scene frame i (step > 1: the nearest earlier rendered one)"""
    return "f_%04d.png" % ((i - 1) // STEP * STEP + 1)


def render_scene(name):
    sc = bpy.data.scenes.get(name)
    if sc is None:
        print("[render] scene missing:", name)
        return
    d = os.path.join(a.frames, name)
    if a.no_resume and not a.range and os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d, exist_ok=True)
    set_quality(sc)
    sc.frame_start, sc.frame_end = 1, timing.SCENE_FRAMES[name]
    if a.range:
        lo, _, hi = a.range.partition("-")
        lo = max(1, int(lo)); hi = min(sc.frame_end, int(hi or lo))
        sc.frame_start, sc.frame_end = lo, hi
    # frames on the grid 1, 1+STEP, ...  (so every rendered file name matches frame_name())
    first = 1 + -(-(sc.frame_start - 1) // STEP) * STEP
    n_grid = (sc.frame_end - first) // STEP + 1
    g0, g1 = 0, n_grid - 1
    if a.parts > 1:                                  # parallel worker: a contiguous share of the frames
        g0, g1 = n_grid * a.part // a.parts, n_grid * (a.part + 1) // a.parts - 1
    if g1 < g0:
        print(f"[render] {name}: nothing for part {a.part}/{a.parts}")
        return
    sc.frame_start, sc.frame_end = first + g0 * STEP, first + g1 * STEP
    sc.frame_step = STEP
    r = sc.render
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.filepath = os.path.join(d, "f_")
    r.use_overwrite = bool(a.range) and a.parts == 1   # range: overwrite; otherwise skip existing -> resumable
    r.use_placeholder = True
    r.use_file_extension = True
    t0 = time.time()
    nfr = len(range(sc.frame_start, sc.frame_end + 1, STEP))
    print(f"[render] {name}: frames {sc.frame_start}-{sc.frame_end} (every {STEP}) = {nfr} -> {d}")
    bpy.ops.render.render(animation=True, scene=name)
    dt = time.time() - t0
    print(f"[render] {name} done in {dt:.0f}s ({dt / max(1, nfr):.2f} s/frame)")


def assemble():
    master = bpy.data.scenes["00_Master_Film"]
    set_quality(master)
    master.frame_start, master.frame_end = 1, timing.TOTAL_FRAMES
    se = master.sequence_editor
    coll = se.strips if hasattr(se, "strips") else se.sequences
    for s in list(coll):
        if s.type in ('SCENE', 'GAMMA_CROSS', 'CROSS', 'IMAGE'):
            coll.remove(s)
    start, strips = 1, []
    for i, n in enumerate(timing.SCENES_ORDER):
        d = os.path.join(a.frames, n)
        have = set(f for f in os.listdir(d) if f.endswith(".png")) if os.path.isdir(d) else set()
        nfr = timing.SCENE_FRAMES[n]
        need = len(range(1, nfr + 1, STEP))
        if len(have) < need:
            print(f"[assemble] WARNING {n}: only {len(have)}/{need} frames rendered")
        if have:
            seq = [frame_name(k) for k in range(1, nfr + 1)]
            last_ok = sorted(have)[0]
            for k, fn in enumerate(seq):                      # a missing frame repeats the previous one
                if fn in have:
                    last_ok = fn
                else:
                    seq[k] = last_ok
            st = coll.new_image(name=f"Img_{n}", filepath=os.path.join(d, seq[0]),
                                channel=1 if i % 2 == 0 else 2, frame_start=start)
            for fn in seq[1:]:
                st.elements.append(fn)
            strips.append((n, st, start, nfr))
        start += nfr - timing.TRANSITION[n]
    from scenes.master_movie import add_transitions
    add_transitions(master, coll, strips)
    r = master.render
    try:
        r.image_settings.media_type = 'VIDEO'
    except Exception:
        pass
    r.image_settings.file_format = 'FFMPEG'
    r.ffmpeg.format = 'MPEG4'
    r.ffmpeg.codec = 'H264'
    r.ffmpeg.constant_rate_factor = 'HIGH' if a.quality == "final" else 'MEDIUM'
    r.ffmpeg.ffmpeg_preset = 'GOOD'
    r.ffmpeg.audio_codec = 'AAC'
    r.ffmpeg.audio_bitrate = 192
    r.ffmpeg.audio_mixrate = 48000
    r.ffmpeg.audio_channels = 'STEREO'
    out = a.out if a.out.lower().endswith(".mp4") else a.out + ".mp4"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r.filepath = out[:-4]
    r.use_file_extension = True
    r.use_overwrite = True
    r.use_placeholder = False
    print(f"[assemble] encoding {timing.TOTAL_FRAMES} frames -> {out}")
    bpy.ops.render.render(animation=True, scene="00_Master_Film")
    print(f"[assemble] DONE: {out}  ({timing.TOTAL_FRAMES / timing.FPS / 60:.2f} min)")


if not a.assemble_only:
    for i, n in enumerate(timing.SCENES_ORDER, start=1):
        if only and i not in only:
            continue
        render_scene(n)
if a.no_assemble:
    sys.exit(0)
if only and not a.assemble_only and len(only) < 6:
    # partial run: assemble only if every scene already has all frames
    ok = all(os.path.isdir(os.path.join(a.frames, n)) and
             len([f for f in os.listdir(os.path.join(a.frames, n)) if f.endswith(".png")]) >= len(range(1, timing.SCENE_FRAMES[n] + 1, STEP))
             for n in timing.SCENES_ORDER)
    if not ok:
        print("[render] partial render finished; MP4 not assembled (other scenes missing frames)")
        sys.exit(0)
assemble()
