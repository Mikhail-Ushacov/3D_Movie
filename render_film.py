"""Render the whole film to MP4.  Usage (normal Python 3, not inside Blender):

    py -3 render_film.py                       # final quality, all scenes -> render/winter_film.mp4
    py -3 render_film.py --quality draft       # review cut: 640x360, no ray tracing/shadows, JPEG -> render/winter_film_draft.mp4
    py -3 render_film.py --quality preview     # check (half resolution, 16 samples)
    py -3 render_film.py --quality fast --workers 2            # QUICK LOOK: half res, 8 samples, no ray tracing / motion blur / bloom
    py -3 render_film.py --quality fast --workers 2 --step 2   # same, every 2nd frame (12 fps look) - twice as fast again
    py -3 render_film.py --scenes 4,5          # (re)render only these scenes' frames, then assemble
    py -3 render_film.py --scenes 5 --range 1480-1520   # only these frames of scene 5 (overwritten)
    py -3 render_film.py --assemble-only       # frames are already rendered, only build the MP4
    py -3 render_film.py --check --scenes 3,4   # only report the ready / missing / damaged frames, render nothing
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
import struct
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


def frame_state(path, size):
    """'ok', 'empty' (placeholder of an interrupted render) or 'broken' (cut off / wrong resolution)"""
    try:
        n = os.path.getsize(path)
        if n == 0:
            return "empty"
        with open(path, "rb") as f:
            head = f.read(24)
            f.seek(max(0, n - 12))
            tail = f.read()
    except FileNotFoundError:
        return "missing"
    if path.endswith(".jpg"):
        return "ok" if head[:2] == b"\xff\xd8" and tail.rstrip(b"\0")[-2:] == b"\xff\xd9" else "broken"
    good = head[:8] == b"\x89PNG\r\n\x1a\n" and tail[4:8] == b"IEND" and struct.unpack(">II", head[16:24]) == size
    return "ok" if good else "broken"


def runs(nums, step):
    """[1, 2, 3, 7] -> '1-3, 7'"""
    out = []
    for n in nums:
        if out and n - out[-1][1] == step:
            out[-1][1] = n
        else:
            out.append([n, n])
    txt = [f"{a}-{b}" if a != b else str(a) for a, b in out]
    return ", ".join(txt[:8]) + (f" ... ({len(txt)} gaps)" if len(txt) > 8 else "")


def check_frames(names, frames_dir, ext, size, step, blend, fix, frange=""):
    """Look at the frames that are already on the disk before anything is rendered.  Blender skips every existing file, also the empty or cut-off
    one of an interrupted render, so those are removed here (fix=True) and get rendered again.  Returns {scene number: frames still to render}."""
    sys.path.insert(0, HERE)
    from core import timing
    todo = {}
    t_blend = os.path.getmtime(blend) if os.path.exists(blend) else 0
    print("[check] frames on the disk:", frames_dir)
    for n in names:
        sc = timing.SCENES_ORDER[n - 1]
        d = os.path.join(frames_dir, sc)
        lo, hi = 1, timing.SCENE_FRAMES[sc]
        if frange:
            x, _, y = frange.partition("-")
            lo, hi = max(1, int(x)), min(hi, int(y or x))
        want = [f for f in range(1, hi + 1, step) if f >= lo]
        miss, bad, old = [], [], []
        for f in want:
            p = os.path.join(d, f"f_{f:04d}.{ext}")
            st = frame_state(p, size)
            if st in ("empty", "broken") and time.time() - os.path.getmtime(p) < 120:
                print(f"[check] {p} was written just now, waiting: is another render running?")
                while st in ("empty", "broken") and time.time() - os.path.getmtime(p) < 120:
                    time.sleep(3)
                    st = frame_state(p, size)
                    if st == "missing":
                        break
            if st == "missing":
                miss.append(f)
            elif st != "ok":
                bad.append(f)
                if fix:
                    os.remove(p)
            elif os.path.getmtime(p) < t_blend:
                old.append(f)
        todo[n] = sorted(miss + bad)
        print(f"[check] scene {n} {sc}: ready {len(want) - len(todo[n])}/{len(want)}, to render {len(todo[n])}" +
              (f": {runs(todo[n], step)}" if todo[n] else ""))
        if bad:
            print(f"[check]    damaged frames {'removed, will be rendered again' if fix else 'found'}: {runs(bad, step)}")
        if old:
            print(f"[check]    WARNING: {len(old)} ready frames are OLDER than {os.path.basename(blend)} and may show the previous version: {runs(old, step)}\n"
                  f"[check]    they are kept; to render them again: --scenes {n} --range FIRST-LAST")
    return todo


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
    ap.add_argument("--check", action="store_true", help="only report which frames are ready, missing or damaged; nothing is changed or rendered")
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

    size = (1920, 1080) if a.quality == "final" else (960, 540)
    redo = a.range or a.no_resume                                # these render everything again: nothing on the disk is skipped
    if a.check or not (redo or a.assemble_only):
        todo = check_frames(names, frames_dir, ext, size, max(1, a.step), a.blend, fix=not a.check, frange=a.range)
        if a.check:
            return
        done = [n for n in names if not todo[n]]
        names = [n for n in names if todo[n]]
        if done:
            print("[check] complete, not rendered again: scenes", ",".join(map(str, done)))
        if not names:
            others = [n for n in range(1, 7) if n not in done]
            left = check_frames(others, frames_dir, ext, size, max(1, a.step), a.blend, fix=False) if others else {}
            if any(left.values()):
                print("[render_film] nothing to render; MP4 not assembled (other scenes missing frames)")
                return
            a.assemble_only = True
        elif done:
            a.scenes = ",".join(map(str, names))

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
