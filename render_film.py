"""Render the whole film to MP4.  Usage (normal Python 3, not inside Blender):

    py -3 render_film.py                       # final quality, all scenes -> render/winter_film.mp4
    py -3 render_film.py --quality preview     # fast check (half resolution, few samples)
    py -3 render_film.py --scenes 4,5          # (re)render only these scenes' frames, then assemble
    py -3 render_film.py --scenes 5 --range 1480-1520   # only these frames of scene 5 (overwritten)
    py -3 render_film.py --assemble-only       # frames are already rendered, only build the MP4
    py -3 render_film.py --no-resume           # delete old frames first
    py -3 render_film.py --blend other.blend --out D:/films/winter.mp4

Frames go to render/frames/<scene>/ as PNG.  A stopped render continues where it stopped
(existing frames are skipped).  The sound is taken from the master scene of the .blend
(build it first with build_all.py / update_scenes.py).
"""
import argparse
import glob
import os
import subprocess
import sys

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
    ap.add_argument("--quality", choices=["preview", "final"], default="final")
    ap.add_argument("--scenes", default="", help="e.g. 1,4,6 (default: all)")
    ap.add_argument("--blend", default=os.path.join(HERE, "film.blend"))
    ap.add_argument("--out", default=os.path.join(HERE, "render", "winter_film.mp4"))
    ap.add_argument("--range", default="", help="frames of the chosen scene(s), e.g. 1480-1520 (re-renders and overwrites them)")
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--assemble-only", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(a.blend):
        sys.exit(f"{a.blend} not found - run build_all.py inside Blender and save film.blend first")
    cmd = [find_blender(), "-b", a.blend, "--python", os.path.join(HERE, "tools", "render_worker.py"), "--",
           "--quality", a.quality, "--scenes", a.scenes, "--out", os.path.abspath(a.out),
           "--frames", os.path.join(HERE, "render", "frames")]
    if a.range:
        cmd += ["--range", a.range]
    if a.no_resume:
        cmd.append("--no-resume")
    if a.assemble_only:
        cmd.append("--assemble-only")
    print(" ".join(cmd))
    sys.exit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
