"""Export the film's full soundtrack as two MP3 files (whole film length, all scenes 1-6).

    py -3 export_audio.py                      # -> render/audio/winter_film_music.mp3, winter_film_sfx.mp3
    py -3 export_audio.py --out D:/audio --bitrate 256
    py -3 export_audio.py --blend other.blend

Files:
  winter_film_music.mp3 - music + ambience beds (forest/city/onsen/market/fireplace)
  winter_film_sfx.mp3   - every sound effect placed on the picture + the synthesized wind/fill track
Both start at frame 1 and have the same length, so they line up with the video (and with each other)
in any editor.  Volumes/fades are exactly those of the master scene (core/sound_map.py).
The sound is taken from the master scene of film.blend (build it first with build_all.py /
update_scenes.py).  Runs Blender in the background; or inside Blender: blender -b film.blend --python export_audio.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

try:
    import bpy
except ImportError:
    bpy = None


def _launcher():
    import argparse
    import glob
    import subprocess
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blend", default=os.path.join(HERE, "film.blend"))
    ap.add_argument("--out", default=os.path.join(HERE, "render", "audio"))
    ap.add_argument("--bitrate", type=int, default=320, help="kbit/s (default 320)")
    ap.add_argument("--scene", type=int, default=0, help="scene number 1..6: its music and sfx as two files (with --range: one file of all sounds)")
    ap.add_argument("--range", default="", help="e.g. 3400-3600: ONE file with all sounds of these scene frames of --scene")
    a = ap.parse_args()
    exe = os.environ.get("BLENDER_EXE")
    if not (exe and os.path.exists(exe)):
        found = sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe")
                       + glob.glob("/usr/bin/blender") + glob.glob("/Applications/Blender.app/Contents/MacOS/Blender"))
        if not found:
            sys.exit("Blender not found. Set BLENDER_EXE=path\\to\\blender.exe")
        exe = found[-1]
    if not os.path.exists(a.blend):
        sys.exit(f"{a.blend} not found")
    sys.exit(subprocess.call([exe, "-b", a.blend, "--python", os.path.abspath(__file__), "--",
                              "--out", os.path.abspath(a.out), "--bitrate", str(a.bitrate),
                              "--scene", str(a.scene), "--range", a.range]))


def _group(name):
    """'music' | 'sfx' for a sound-strip name (see core/audio.build_soundtrack)"""
    return "music" if name.startswith(("Music", "Amb_")) else "sfx"


def _export():
    out, bitrate, scene_n, rng = os.path.join(HERE, "render", "audio"), 320, 0, ""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for i, v in enumerate(argv):
        if v == "--out":
            out = argv[i + 1]
        elif v == "--bitrate":
            bitrate = int(argv[i + 1])
        elif v == "--scene":
            scene_n = int(argv[i + 1])
        elif v == "--range":
            rng = argv[i + 1]
    os.makedirs(out, exist_ok=True)

    master = next((s for s in bpy.data.scenes if s.name.startswith("00_Master")), None)
    if master is None:
        sys.exit("master scene (00_Master_Film) not found in the .blend")
    bpy.context.window.scene = master
    se = master.sequence_editor
    coll = se.strips if hasattr(se, "strips") else se.sequences
    strips = [q for q in coll if q.type == 'SOUND']
    if not strips:
        sys.exit("master scene has no sound strips - run build_all.py / update_scenes.py first")
    master.frame_start = 1          # the film's own range (strips may run slightly past the last frame)
    print(f"[export_audio] {len(strips)} strips, frames 1..{master.frame_end} "
          f"({master.frame_end / master.render.fps:.1f} s)")

    if scene_n and not rng:
        # whole scene, music+ambience and sfx as separate files
        sys.path.insert(0, HERE)
        from core import timing
        sn = timing.SCENES_ORDER[scene_n - 1]
        off = timing.master_start(sn) - 1
        master.frame_start, master.frame_end = off + 1, off + timing.SCENE_FRAMES[sn]
        for grp in ("music", "sfx"):
            for q in strips:
                q.mute = (_group(q.name) != grp)
            path = os.path.join(out, f"scene{scene_n:02d}_{grp}.mp3")
            print(f"[export_audio] scene {scene_n} '{grp}' ({sum(1 for q in strips if not q.mute)} strips) -> {path}")
            bpy.ops.sound.mixdown(filepath=path, check_existing=False, container='MP3', codec='MP3',
                                  bitrate=bitrate, format='S16', mixrate=44100, accuracy=1024)
        print("[export_audio] done")
        return

    if rng and scene_n:
        # every sound (music, ambience, sfx, synth) of scene frames a-b, in ONE file starting at that frame
        sys.path.insert(0, HERE)
        from core import timing
        a, b = (int(x) for x in rng.split("-"))
        off = timing.master_start(timing.SCENES_ORDER[scene_n - 1]) - 1
        master.frame_start, master.frame_end = off + a, off + b
        for q in strips:
            q.mute = False
        for ext, cont, codec in (("mp3", "MP3", "MP3"), ("wav", "WAV", "PCM")):
            path = os.path.join(out, f"scene{scene_n:02d}_{a}-{b}_all_sounds.{ext}")
            print(f"[export_audio] scene {scene_n} frames {a}-{b} (master {off + a}-{off + b}) -> {path}")
            bpy.ops.sound.mixdown(filepath=path, check_existing=False, container=cont, codec=codec,
                                  bitrate=bitrate, format='S16', mixrate=48000, accuracy=1024)
        print("[export_audio] done")
        return

    targets = {"music": "winter_film_music.mp3", "sfx": "winter_film_sfx.mp3"}
    for grp, fn in targets.items():
        for q in strips:
            q.mute = (_group(q.name) != grp)
        path = os.path.join(out, fn)
        print(f"[export_audio] mixdown '{grp}' ({sum(1 for q in strips if not q.mute)} strips) -> {path}")
        bpy.ops.sound.mixdown(filepath=path, check_existing=False, container='MP3', codec='MP3',
                              bitrate=bitrate, format='S16', mixrate=44100, accuracy=1024)
    for q in strips:
        q.mute = False       # nothing is saved, but leave the in-memory state clean
    print("[export_audio] done")


if bpy is None:
    _launcher()
else:
    _export()
