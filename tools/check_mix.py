"""Objective check of the rendered soundtrack (render/audio/final) - what an ear would complain about, in numbers.

    py -3 tools/check_mix.py 5            # one scene (run the scenes in parallel), no argument = all

  * steps: is every footstep audible over music + ambience (dB in 1-6 kHz), and does its attack sit on the contact frame;
  * clicks: single-sample jumps in the final mix that no neighbouring signal explains;
  * loudest effects: moments where the sfx bus is far above music + ambience;  * holes: seconds that are almost silent"""
import os
import sys
import json
import numpy as np
import soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mixlib as ml  # noqa: E402

FIN = os.path.join(ml.ROOT, "render", "audio", "final")


def lv(x):
    return 10 * np.log10(np.mean(x ** 2) + 1e-12)


def check(sc, log):
    st = {k: sf.read(os.path.join(FIN, "stems", f"scene{sc:02d}_{k}.wav"), dtype="float32")[0] for k in ("music", "amb", "sfx")}
    bed, sfx = st["music"] + st["amb"], st["sfx"]
    hb, hs = ml.filt(bed, hp=1000, lp=6000).mean(1), ml.filt(sfx, hp=1000, lp=6000).mean(1)
    base = ml.START[sc] / ml.FPS
    names = {}
    for r in log:
        if r[0] == "step" and r[1] == sc:
            i = int((r[3] - base) * ml.SR)
            if i < 5000 or i + 12000 > len(hs):
                continue
            snr = lv(hs[i:i + 6000]) - lv(hb[i:i + 6000])
            names.setdefault(r[2], []).append(snr)
    print(f"== scene {sc}: steps over the bed, dB (10 % / median / 90 %):")
    for k, v in names.items():
        print(f"   {k:<36} n={len(v):4d}  {np.percentile(v, 10):6.1f} {np.median(v):6.1f} {np.percentile(v, 90):6.1f}")
    fin = [n for n, s, a, b in ml.CLIPS if s == sc]
    for n in fin:
        x = sf.read(os.path.join(FIN, n + ".wav"), dtype="float32")[0]
        m = x.mean(1)
        d2 = np.abs(np.diff(m, 2))
        k = 480
        q = d2[: len(d2) // k * k].reshape(-1, k)
        mx, md = q.max(1), np.median(q, 1) + 2e-5
        nb = np.maximum(np.roll(md, 1), np.roll(md, -1))
        bad = np.where((mx > 45 * np.maximum(md, nb)) & (mx > 0.02))[0]
        sec = np.array([lv(m[i:i + ml.SR]) for i in range(0, len(m) - ml.SR, ml.SR)])
        print(f"   {n}: {len(m) / ml.SR:.3f}s peak {np.abs(x).max():.3f} at-ceiling {np.mean(np.abs(x) > 0.998 * np.abs(x).max()):.1e} "
              f"clicks at frames {[int(b * k / ml.SR * 24) + 1 for b in bad][:12]}  quiet s {[int(i) for i in np.where(sec < -48)[0]]}")
        print("   level every 5 s:", [int(np.round(sec[i:i + 5].mean())) for i in range(0, len(sec), 5)])
    h = ml.SR // 4
    n = len(sfx) // h
    r = np.array([lv(sfx[i * h:(i + 1) * h]) - max(lv(bed[i * h:(i + 1) * h]), -45) for i in range(n)])
    top = []
    for i in np.argsort(-r):
        if all(abs(i - j) > 6 for j in top):
            top.append(i)
        if len(top) == 9:
            break
    print("   loudest effects:")
    for i in sorted(top):
        t = i * 0.25
        near = [f"{x[2].split('/', 1)[-1]}@{(x[3] - base) * 24 + 1:.0f}" for x in log if x[0] == "sfx" and x[1] == sc and x[3] - base <= t + .25 and x[4] - base >= t and x[4] - x[3] < 12]
        print(f"     f{int(t * 24) + 1:5d}  +{r[i]:.0f} dB  {near[-5:]}")


if __name__ == "__main__":
    log = json.load(open(os.path.join(FIN, "cue_log.json")))
    for s in ([int(a) for a in sys.argv[1:]] or range(1, 7)):
        check(s, log)
