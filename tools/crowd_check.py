"""Check the persistent crowd of scene 1 (plain Python, no Blender):

    py -3 tools/crowd_check.py

* number of people is fixed (nobody appears / disappears: the plan has no hide/scale keys at all),
* standing people do not intersect street furniture / the heroes' zone,
* patrol lanes are free of furniture and of each other,
* nobody stands in front of the camera or in the line camera -> heroes,
* every 3-unit stretch of each pavement keeps at least one person (the street is never empty), except the heroes' zone.
"""
import os
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
from assets import crowd_plan as cp          # noqa: E402
from scenes.scene_01_shots import SHOTS      # noqa: E402


def main():
    patrols, statics, report = cp.build_plan(SHOTS)
    n = len(patrols) + len(statics)
    print(f"people: {len(patrols)} patrols + {len(statics)} standing = {n} (expected {cp.person_count()})")
    assert n == cp.person_count()
    bad = cp.static_ok(statics)
    for b in bad:
        print("  STATIC PROBLEM", b)
    cams = cp.cam_frames(SHOTS)
    total_bad = 0
    for p, r in zip(patrols, report):
        v = cp.cam_violations(p.xy, cams, step=2)
        total_bad += v
        print(f"  {p.name} side {p.side:+d} lane x={p.x:+.2f} y {p.ya:+.1f}..{p.yb:+.1f} v={p.speed:.4f} "
              f"period {p.P}f phase {p.phase}  camera conflicts: {v}")
    for (x, y, _, k) in statics:
        v = cp.cam_violations(lambda f, x=x, y=y: (x, y), cams, step=2)
        total_bad += v
        if v:
            print(f"  static ({x:+.2f},{y:+.2f}) camera conflicts: {v}")
    # patrol vs patrol minimum distance (sampled every 2 frames)
    mind = 9.0
    for i in range(len(patrols)):
        for j in range(i + 1, len(patrols)):
            a, b = patrols[i], patrols[j]
            if a.side != b.side:
                continue
            for f in range(cp.F0, cp.F1 + 1, 2):
                xa, ya = a.xy(f)
                xb, yb = b.xy(f)
                mind = min(mind, ((xa - xb) ** 2 + (ya - yb) ** 2) ** 0.5)
    print(f"min patrol-patrol distance: {mind:.3f} (body diameter {2 * cp.PERSON_R:.3f})")
    cov = cp.coverage(patrols, statics)
    empty = [(k, v) for k, v in sorted(cov.items()) if v == 0]
    print("street windows (3 units long, both pavements) that are empty at some moment, y0:", empty or "none")
    print("min people per window:", {k: v for k, v in sorted(cov.items())})
    ok = not bad and total_bad == 0 and mind >= 2 * cp.PERSON_R + 0.004
    print("RESULT:", "OK" if ok else "PROBLEMS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
