"""Render the whole film to MP4.  Usage (normal Python 3, not inside Blender):

    py -3 render_film.py                       # final quality, all scenes -> render/winter_film.mp4
    py -3 render_film.py --quality draft       # review cut: 640x360, no ray tracing/shadows, JPEG -> render/winter_film_draft.mp4
    py -3 render_film.py --quality preview     # check (half resolution, 16 samples)
    py -3 render_film.py --quality fast --workers 2            # QUICK LOOK: half res, 8 samples, no ray tracing / motion blur / bloom
    py -3 render_film.py --quality fast --workers 2 --step 2   # same, every 2nd frame (12 fps look) - twice as fast again
    py -3 render_film.py --scenes 4,5          # (re)render only these scenes' frames, then assemble
    py -3 render_film.py --scenes 5 --range 1480-1520   # only these frames of scene 5 (overwritten)
    py -3 render_film.py --assemble-only       # frames are already rendered, only build the MP4
    py -3 render_film.py --no-resume           # delete old frames first
    py -3 render_film.py --blend other.blend --out D:/films/winter.mp4

Frames go to render/frames/<scene>/ as PNG (final) or render/frames_<quality>/<scene>/ (preview / fast, so a
quick look never mixes with - or skips - final frames); the MP4 is render/winter_film[_<quality>].mp4.
--workers N renders N slices of each scene in parallel Blender processes (2 is the sweet spot on one GPU: ~1.35x;
3 gives no more).  A stopped render continues where it stopped
(existing frames are skipped).  The sound is taken from the master scene of the .blend
(build it first with build_all.py / update_scenes.py).
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def find_blender():
    env = os.environ.get("BLENDER_EXE")
    if env and os.path.exists(env):
        return env
    pats = [r"C:\Program Files\Blender Foundation\Blender *\blender.exe",
            r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe",
            "/Applications/Blender.app/Contents/MacOS/Blender", "/usr/bin/blender", "/usr/local/bin/blender"]
    found = []
    for p in pats:
        found += glob.glob(p)
    if not found:
        sys.exit("Blender not found. Set BLENDER_EXE=path\\to\\blender.exe")
    return sorted(found)[-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quality", choices=["draft", "preview", "final", "fast"], default="final")
    ap.add_argument("--scenes", default="", help="e.g. 1,4,6 (default: all)")
    ap.add_argument("--blend", default=os.path.join(HERE, "film.blend"))
    ap.add_argument("--out", default="")
    ap.add_argument("--range", default="", help="frames of the chosen scene(s), e.g. 1480-1520 (re-renders and overwrites them)")
    ap.add_argument("--workers", type=int, default=1, help="parallel Blender processes per scene (default 1; 2 is best on one GPU)")
    ap.add_argument("--step", type=int, default=1, help="render every n-th frame (preview look at 24/n fps)")
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--assemble-only", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(a.blend):
        sys.exit(f"{a.blend} not found - run build_all.py inside Blender and save film.blend first")
    sub = "frames" if a.quality == "final" else f"frames_{a.quality}"
    out = a.out or os.path.join(HERE, "render", "winter_film.mp4" if a.quality == "final" else f"winter_film_{a.quality}.mp4")
    frames_dir = os.path.join(HERE, "render", sub)
    ext = "jpg" if a.quality == "draft" else "png"
    base = [find_blender(), "-b", a.blend, "--python", os.path.join(HERE, "tools", "render_worker.py"), "--",
            "--quality", a.quality, "--out", os.path.abspath(out), "--frames", frames_dir, "--step", str(max(1, a.step))]
    if a.range:
        base += ["--range", a.range]
    names = [int(x) for x in a.scenes.split(",") if x.strip()] or list(range(1, 7))

    if a.workers <= 1 or a.assemble_only:
        cmd = base + ["--scenes", a.scenes]
        if a.no_resume:
            cmd.append("--no-resume")
        if a.assemble_only:
            cmd.append("--assemble-only")
        print(" ".join(cmd))
        sys.exit(subprocess.call(cmd))

    # parallel: N workers per scene (each renders its slice of the frames), then ONE assembly
    sys.path.insert(0, HERE)
    from core import timing
    t0 = time.time()
    for n in names:
        d = os.path.join(frames_dir, timing.SCENES_ORDER[n - 1])
        if a.no_resume and not a.range and os.path.isdir(d):
            shutil.rmtree(d)
        procs = []
        for k in range(a.workers):
            cmd = base + ["--scenes", str(n), "--no-assemble", "--part", str(k), "--parts", str(a.workers)]
            print(" ".join(cmd))
            procs.append(subprocess.Popen(cmd))
        rc = [p.wait() for p in procs]
        if any(rc):
            sys.exit(f"a worker failed for scene {n}: {rc}")
        print(f"[render_film] scene {n} done, {time.time() - t0:.0f}s since start")
    if len(names) < 6 and not a.range:
        full = all(os.path.isdir(os.path.join(frames_dir, s)) and
                   len([f for f in os.listdir(os.path.join(frames_dir, s)) if f.endswith(ext)]) >=
                   len(range(1, timing.SCENE_FRAMES[s] + 1, max(1, a.step))) for s in timing.SCENES_ORDER)
        if not full:
            print("[render_film] partial render finished; MP4 not assembled (other scenes missing frames)")
            return
    if a.range:
        print("[render_film] --range given: frames rendered, MP4 not assembled (use --assemble-only later)")
        return
    sys.exit(subprocess.call(base + ["--assemble-only", "--scenes", ""]))


if __name__ == "__main__":
    main()
