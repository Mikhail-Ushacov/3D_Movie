"""Build the film soundtrack from the real files in sounds/ and put it into the MP4 files of render/render 27.12.

    py -3 tools/mix_soundtrack.py                 # mix, write WAV/MP3 + stems, replace the audio in the MP4 clips
    py -3 tools/mix_soundtrack.py --no-mux        # only the audio files (render/audio/final/)
    py -3 tools/mix_soundtrack.py --scenes 5,6    # only these scenes' clips are exported / muxed

Needs render/audio/motion_cues.json (blender -b film.blend --python tools/probe_motion_cues.py).
Geometry of steps / cars / cameras: tools/audio_geometry.py.
The cue sheet is core/cue_sheet.py.  Videos with the old sound are kept in render/_backup_27.12_old_sound/.
"""
import os
import sys
import json
import shutil
import argparse
import subprocess
import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import mixlib as ml  # noqa: E402


VIDEO_DIR = os.path.join(ROOT, "render", "render 27.12")
BACKUP_DIR = os.path.join(ROOT, "render", "_backup_27.12_old_sound")


def write_wav(path, x):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, np.clip(x, -1, 1), ml.SR, subtype="PCM_16")


def one_scene(sc):
    """worker: the raw buses of one scene (a scene may ring 14 s into its neighbours)"""
    cues = json.load(open(os.path.join(ROOT, "render", "audio", "motion_cues.json"), encoding="utf-8"))
    from core import cue_sheet
    m = ml.Mix(seed=11 + sc)
    cue_sheet.apply(m, cues, only=sc)
    a = max(0, int((ml.gt(sc, 1) - 14) * ml.SR))
    b = min(m.n, int((ml.gt(sc, ml.LEN[sc]) + 14) * ml.SR))
    for k in ("music", "amb", "sfx"):
        x = getattr(m, k)
        assert not x[:a:97].any() and not x[b::97].any(), f"scene {sc}: {k} runs too far into another scene"
    return a, [getattr(m, k)[a:b].copy() for k in ("music", "amb", "sfx")], m.duck, m.duck_amb, m.used, m.log, m.steps, m.rides


def build():
    """all scenes, five at a time (about 1 GB of memory each)"""
    from concurrent.futures import ProcessPoolExecutor
    m = ml.Mix()
    with ProcessPoolExecutor(5) as ex:
        for a, buses, duck, duck_amb, used, log, steps, rides in ex.map(one_scene, range(1, 7)):
            for k, x in zip(("music", "amb", "sfx"), buses):
                getattr(m, k)[a:a + len(x)] += x
                m.rides[k] += rides[k]
            m.duck += duck
            m.duck_amb += duck_amb
            m.used += used
            m.log += log
            m.steps += steps
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-mux", action="store_true")
    ap.add_argument("--mux-only", action="store_true", help="put the WAVs that are already in render/audio/final into the MP4s")
    ap.add_argument("--swap", action="store_true", help="only swap the staged MP4s in (render/_mp4_new -> render/render 27.12)")
    ap.add_argument("--scenes", default="")
    ap.add_argument("--target-lufs", type=float, default=-16.0)
    a = ap.parse_args()
    only = {int(x) for x in a.scenes.split(",") if x.strip()}
    if a.mux_only:
        return stage_and_swap(only)
    if a.swap:
        return stage_and_swap(only, swap_only=True)
    m = build()
    bad = [s for s in m.used if "generated" in ml.resolve(s).lower()]
    assert not bad, bad
    print(f"[mix] {len(m.log)} cues, {len(set(m.used))} different files")
    lu0, lu1, tp = m.render(a.target_lufs)
    print(f"[mix] loudness before master {lu0:.1f} LUFS -> {lu1:.1f} LUFS, true peak {tp:.1f} dBTP")

    print(f"[mix] music makes room for the world: mean {m.carve_db.mean():.1f} dB, deepest {m.carve_db.min():.1f} dB")
    out = os.path.join(ROOT, "render", "audio", "final")
    rep = []
    # --- validator: music present everywhere, scene by scene (1 s rms of the music bus)
    mus = m.stems["music"]
    for sc in range(1, 7):
        seg = m.slice(mus, sc, 1, ml.LEN[sc])
        blk = ml.SR
        r = 20 * np.log10(np.sqrt((seg[: len(seg) // blk * blk, :].mean(axis=1).reshape(-1, blk) ** 2).mean(axis=1)) + 1e-9)
        quiet = [int(i) for i in np.where(r < -52)[0]]
        full = m.slice(m.final, sc, 1, ml.LEN[sc])
        rep.append(f"scene {sc}: {ml.LEN[sc] / ml.FPS:6.1f}s  loudness {ml.loudness_lufs(full):6.1f} LUFS  "
                   f"peak {20 * np.log10(np.abs(full).max() + 1e-9):5.1f} dBFS  music-quiet seconds: {quiet if quiet else 'none'}")
    print("\n".join(rep))

    # --- files
    for name, sc, f0, f1 in ml.CLIPS:
        if only and sc not in only:
            continue
        write_wav(os.path.join(out, name + ".wav"), m.clip_audio(m.final, name, sc, f0, f1))
    for sc in range(1, 7):
        if only and sc not in only:
            continue
        for k in ("music", "amb", "sfx"):
            write_wav(os.path.join(out, "stems", f"scene{sc:02d}_{k}.wav"), m.slice(m.stems[k], sc, 1, ml.LEN[sc]))
    if not only:
        full = os.path.join(out, "winter_film_full.wav")
        write_wav(full, m.final)
        subprocess.run([ml.ffmpeg_exe(), "-y", "-v", "error", "-i", full, "-b:a", "320k", os.path.join(out, "winter_film_full.mp3")], check=True)
    json.dump(m.log, open(os.path.join(out, "cue_log.json"), "w"), indent=0)
    print("[mix] audio written to", out)

    if a.no_mux:
        return
    stage_and_swap(only)


def picture_id(path):
    """hash of the video stream only (packets copied, nothing decoded): the same picture with another sound gives the same id"""
    r = subprocess.run([ml.ffmpeg_exe(), "-v", "error", "-i", path, "-map", "0:v:0", "-c", "copy", "-f", "md5", "-"], check=True, capture_output=True, text=True)
    return r.stdout.strip()


def stage_and_swap(only, swap_only=False):
    """New sound for the video files of the edit (VIDEO_DIR): the video stream is copied bit by bit, the names stay, so the edit project
    keeps its links.  Originals are kept once in BACKUP_DIR and are always the source of the picture.  A file that is open in another
    program cannot be replaced: it stays staged, run `--swap` after closing the program."""
    from concurrent.futures import ThreadPoolExecutor
    out = os.path.join(ROOT, "render", "audio", "final")
    new = os.path.join(ROOT, "render", "_mp4_new")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(new, exist_ok=True)

    def one(c):
        name, sc, f0, f1 = c
        vid, b, n = (os.path.join(d, name + ".mp4") for d in (VIDEO_DIR, BACKUP_DIR, new))
        if not swap_only:
            if os.path.exists(b) and picture_id(b) != picture_id(vid):     # the scene was rendered again: the new picture is the source from now on
                k = 1
                while os.path.exists(f"{b[:-4]}.old{k}.mp4"):
                    k += 1
                os.replace(b, f"{b[:-4]}.old{k}.mp4")
            if not os.path.exists(b):
                shutil.copy2(vid, b + ".part")
                os.replace(b + ".part", b)
            subprocess.run([ml.ffmpeg_exe(), "-y", "-v", "error", "-i", b, "-i", os.path.join(out, name + ".wav"), "-map", "0:v:0", "-map", "1:a:0",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-map_metadata", "0", "-movflags", "+faststart", n], check=True)
        if os.path.exists(n):
            try:
                os.replace(n, vid)
                return "replaced " + name
            except PermissionError:
                return "LOCKED (close the editor, then: py -3 tools/mix_soundtrack.py --swap) " + name
        return "nothing staged for " + name
    with ThreadPoolExecutor(3) as ex:
        for r in ex.map(one, [c for c in ml.CLIPS if not only or c[1] in only]):
            print("[mux]", r)


if __name__ == "__main__":
    main()
