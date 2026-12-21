"""Where is the sound inside a file?  Prints duration and the loud segments (start s, length s, peak dB re file peak),
to pick `trim=(start, length)` for core/cue_sheet.py without listening.

    py -3 tools/sound_segments.py sfx/21_review_2026/05 sfx/19_audit_missing/10 [--thr -18] [--gap 0.25] [--max 14]
"""
import os, sys, argparse
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mixlib as ml


def segments(x, thr_db=-18.0, gap=0.25, win=0.02):
    m = np.abs(x).max(axis=1)
    n = int(win * ml.SR)
    k = len(m) // n
    e = m[:k * n].reshape(k, n).max(axis=1)
    pk = e.max() + 1e-9
    on = e > pk * 10 ** (thr_db / 20.0)
    segs, i = [], 0
    while i < k:
        if on[i]:
            j = i
            last = i
            while j < k and (j - last) * win < gap:
                if on[j]:
                    last = j
                j += 1
            seg = e[i:last + 1]
            segs.append((i * win, (last - i + 1) * win, 20 * np.log10(seg.max() / pk + 1e-9)))
            i = last + 1
        else:
            i += 1
    return segs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("specs", nargs="+")
    ap.add_argument("--thr", type=float, default=-18.0)
    ap.add_argument("--gap", type=float, default=0.25)
    ap.add_argument("--max", type=int, default=14)
    a = ap.parse_args()
    for s in a.specs:
        x = ml.load(s)
        sg = segments(x, a.thr, a.gap)
        rms = 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)
        print(f"{s}  {os.path.basename(ml.resolve(s))[:50]}  {len(x) / ml.SR:.1f}s  rms {rms:.0f} dB  peak {20 * np.log10(np.abs(x).max() + 1e-9):.0f} dB")
        print("   " + "  ".join(f"[{t:.1f}+{d:.1f}s {p:.0f}]" for t, d, p in sg[:a.max]) + (f"  ... (+{len(sg) - a.max})" if len(sg) > a.max else ""))
