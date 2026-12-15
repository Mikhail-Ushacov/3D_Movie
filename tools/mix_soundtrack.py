"""Build the film soundtrack from the real files in sounds/ and put it into render/*.mkv.

    py -3 tools/mix_soundtrack.py                 # mix, write WAV/MP3 + stems, replace the audio in the MKV clips
    py -3 tools/mix_soundtrack.py --no-mux        # only the audio files (render/audio/final/)
    py -3 tools/mix_soundtrack.py --scenes 5,6    # only these scenes' clips are exported / muxed

Needs render/audio/motion_cues.json (blender -b film.blend --python tools/probe_motion_cues.py).
The cue sheet is core/cue_sheet.py.  Original MKVs are kept in render/_mkv_orig_audio/.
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


def write_wav(path, x):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, np.clip(x, -1, 1), ml.SR, subtype="PCM_16")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-mux", action="store_true")
    ap.add_argument("--swap", action="store_true", help="only swap the staged MKVs in (render/_mkv_new -> render)")
    ap.add_argument("--scenes", default="")
    ap.add_argument("--target-lufs", type=float, default=-16.0)
    a = ap.parse_args()
    only = {int(x) for x in a.scenes.split(",") if x.strip()}
    if a.swap:
        return stage_and_swap(only, swap_only=True)
    cues = json.load(open(os.path.join(ROOT, "render", "audio", "motion_cues.json"), encoding="utf-8"))
    from core import cue_sheet
    m = ml.Mix()
    cue_sheet.apply(m, cues)
    bad = [s for s in m.used if "generated" in ml.resolve(s).lower()]
    assert not bad, bad
    print(f"[mix] {len(m.log)} cues, {len(set(m.used))} different files")
    lu0, lu1, tp = m.render(a.target_lufs)
    print(f"[mix] loudness before master {lu0:.1f} LUFS -> {lu1:.1f} LUFS, true peak {tp:.1f} dBTP")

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
        write_wav(os.path.join(out, name + ".wav"), m.slice(m.final, sc, f0, f1))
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


def stage_and_swap(only, swap_only=False):
    """new MKVs (original video stream copied, new sound) are staged in render/_mkv_new/; then swapped in
    place of render/*.mkv (originals kept in render/_mkv_orig_audio/).  A clip that is open in another
    program (FilmCraft) cannot be replaced: it stays staged, run `--swap` after closing the program."""
    out = os.path.join(ROOT, "render", "audio", "final")
    bak = os.path.join(ROOT, "render", "_mkv_orig_audio")
    new = os.path.join(ROOT, "render", "_mkv_new")
    os.makedirs(bak, exist_ok=True)
    os.makedirs(new, exist_ok=True)
    pending = []
    for name, sc, f0, f1 in ml.CLIPS:
        if only and sc not in only:
            continue
        mkv = os.path.join(ROOT, "render", name + ".mkv")
        b = os.path.join(bak, name + ".mkv")
        n = os.path.join(new, name + ".mkv")
        if not os.path.exists(b):
            if not os.path.exists(mkv):
                print("[mux] missing", mkv)
                continue
            shutil.copy2(mkv, b)
        if not swap_only:
            subprocess.run([ml.ffmpeg_exe(), "-y", "-v", "error", "-i", b, "-i", os.path.join(out, name + ".wav"),
                            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", n],
                           check=True)
            print("[mux] staged", name)
        if os.path.exists(n):
            try:
                os.replace(n, mkv)
                print("[swap] replaced", name)
            except PermissionError:
                pending.append(name)
    if pending:
        print("[swap] LOCKED (close FilmCraft, then run: py -3 tools/mix_soundtrack.py --swap):", ", ".join(pending))


if __name__ == "__main__":
    main()
