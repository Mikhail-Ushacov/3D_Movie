"""Footfall frames of the heroes from the raw walk curves (tools/probe_footfalls.py) -> render/audio/footfalls.json

    py -3 tools/footfalls.py feet.json [render/audio/footfalls.json]

The walk cycle is  swing = sin(phase), body hop = |sin(phase)|: the body comes down (the hop has its cusp) and the weight goes on
the ground where the swing of the legs crosses zero.  That sub-frame moment is the footfall.  Output per scene and hero:
[[frame, strength 0..1 (swing amplitude of this step), speed BU/frame], ...]
"""
import sys
import json
import numpy as np


def steps_of(r):
    sw = np.array(r.get("leg.L") or r["foot.L"], float)       # pigeon: leg bones, capybara: only the feet swing
    opp = np.array(r.get("leg.R") or r["foot.R"], float)
    s = (sw - opp) / 2.0                                       # antisymmetric part = gait (a seat / crouch pose moves both alike)
    x, y = np.array(r["x"], float), np.array(r["y"], float)
    v = np.hypot(np.gradient(x), np.gradient(y))
    out = []
    amp_all = 0.33
    for i in range(1, len(s)):
        a, b = s[i - 1], s[i]
        if a == 0 and b == 0 or a * b > 0 or a == b:
            continue
        if b == 0 and i + 1 < len(s) and s[i + 1] == 0:         # end of the walk: feet settle
            continue
        t = i - 1 + a / (a - b)
        amp = max(np.abs(s[max(0, i - 8):i + 8]))
        if amp < 0.03 or v[max(0, i - 2):i + 2].max() < 0.0008:
            continue
        f = 1.0 + t
        if out and f - out[-1][0] < 1.5:
            continue
        out.append([round(float(f), 2), round(float(min(1.0, amp / amp_all)), 2), round(float(v[i]), 4)])
    return out


if __name__ == "__main__":
    d = json.load(open(sys.argv[1]))
    res = {}
    for sc, rigs in d.items():
        for nm, r in rigs.items():
            if "foot.L" not in r or "x" not in r:
                continue
            who = "photographer" if "Photographer" in nm else "pigeon" if "Pigeon" in nm else "capy"
            res.setdefault(sc, {})[who] = steps_of(r)
    if len(sys.argv) > 2:
        json.dump(res, open(sys.argv[2], "w"))
    for sc, w in res.items():
        for k, st in w.items():
            runs, cur = [], []
            for s in st:
                if cur and s[0] - cur[-1][0] > 30:
                    runs.append(cur); cur = []
                cur.append(s)
            if cur:
                runs.append(cur)
            print(sc, k, [(f"{c[0][0]:.0f}-{c[-1][0]:.0f}", len(c), "gap %.1f" % float(np.median(np.diff([q[0] for q in c]))) if len(c) > 1 else "") for c in runs])
