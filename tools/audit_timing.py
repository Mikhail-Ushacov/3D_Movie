"""Timing audit of the soundtrack: for every animation event (render/audio/motion_cues.json) list the sound effects whose
real TRANSIENT (not the start of the clip: many files have a lead-in) lands near the event, and the lag in frames.

    py -3 tools/audit_timing.py                  # prints the table, writes render/audio/final/timing_audit.json
    py -3 tools/audit_timing.py --win 18 --kinds shoji,splash,land

Method: core/cue_sheet.py is executed against an instrumented Mix that records, for each placed sfx clip, the time
of its first strong onset (>= 35 % of the clip's peak, searched in the first 2 s) after trimming / rate / filter / loop.
lag = transient time - event time, in frames (+ = the sound is LATE).  |lag| <= 3 is in sync, > 6 needs a fix.
Also flags events with no transient at all within the window ("silent").
"""
import os
import sys
import json
import argparse
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import mixlib as ml  # noqa: E402
from core import timing  # noqa: E402

SKIP = {"firework", "car_pass", "steps", "steps_wet", "steps_wood", "sled_run", "gondola", "lift_start", "slowmo"}


class SpyMix(ml.Mix):
    def __init__(self):
        super().__init__()
        self.hits = []          # (spec, t0, t_onset, peak_db, dur)
        self._cur = None

    def pick(self, spec):
        s = super().pick(spec)
        self._cur = s
        return s

    def _put(self, bus, x, t):
        if bus is self.sfx and len(x):
            m = np.abs(x).max(axis=1)
            n = min(len(m), 2 * ml.SR)
            pk = float(m[:n].max())
            if pk > 1e-5:
                step = int(0.002 * ml.SR)
                e = np.array([m[i:i + step].max() for i in range(0, n, step)])
                k = int(np.argmax(e >= 0.35 * pk))
                self.hits.append((self._cur, float(t), float(t + k * step / ml.SR), 20 * np.log10(pk + 1e-9), len(x) / ml.SR))
        super()._put(bus, x, t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--win", type=float, default=15.0, help="search window, frames")
    ap.add_argument("--kinds", default="")
    a = ap.parse_args()
    only = {k for k in a.kinds.split(",") if k}
    cues = json.load(open(os.path.join(ROOT, "render", "audio", "motion_cues.json"), encoding="utf-8"))
    from core import cue_sheet
    m = SpyMix()
    cue_sheet.apply(m, cues)
    res = []
    for si, sc in enumerate(timing.SCENES_ORDER, 1):
        off = timing.master_start(sc) - 1
        for ev in sorted(cues[sc]["events"], key=lambda e: e["frame"]):
            k = ev["kind"]
            if (only and k not in only) or (not only and k in SKIP):
                continue
            f = int(ev["frame"]) - off
            t = ml.gt(si, f)
            near = []
            for spec, t0, ton, pk, dur in m.hits:
                lag = (ton - t) * ml.FPS
                if abs(lag) <= a.win and pk > -40:
                    near.append((round(lag, 1), spec, round(pk, 1)))
            near.sort(key=lambda r: abs(r[0]))
            res.append({"scene": si, "kind": k, "frame": f, "near": near[:5]})
    out = os.path.join(ROOT, "render", "audio", "final", "timing_audit.json")
    json.dump(res, open(out, "w"), indent=1)
    for r in res:
        best = r["near"][0] if r["near"] else None
        flag = "SILENT" if best is None else ("OK" if abs(best[0]) <= 3 else ("CHECK" if abs(best[0]) <= 6 else "FIX"))
        print(f"S{r['scene']} {r['kind']:<14} f{r['frame']:>5}  {flag:<6}", best if best else "")
        for n in r["near"][1:3]:
            print(f"{'':32}{n}")


if __name__ == "__main__":
    main()
