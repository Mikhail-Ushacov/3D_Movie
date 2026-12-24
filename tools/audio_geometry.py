"""Sound perspective: distance and left/right position of every hero, vehicle, cabin, sled and rocket seen from the ACTIVE camera.

    py -3 tools/audio_geometry.py feet.json cam.json near.json     # from tools/probe_footfalls.py, probe_camera_audio.py, probe_near_audio.py

Writes render/audio/geometry.json  {scene: {object: [[frame, distance BU, pan -1..1], ...]}}  (every 2nd frame) and adds
[distance, pan] to every step of render/audio/footfalls.json.  Used by core/cue_sheet.py: the level of a car, a cabin or a
footstep follows its real distance to the camera (cuts included), its pan follows the picture."""
import os
import sys
import json
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "render", "audio")


def view(cam, p):
    """distance and pan of the points p (n,3) for the camera rows (x y z aimx aimy aimz lens)"""
    c, a = cam[:, :3], cam[:, 3:6]
    fw = a - c
    fw /= np.linalg.norm(fw, axis=1)[:, None] + 1e-9
    r = np.cross(fw, [0.0, 0.0, 1.0])
    r /= np.linalg.norm(r, axis=1)[:, None] + 1e-9
    u = p - c
    d = np.linalg.norm(u, axis=1)
    return d, np.clip((u * r).sum(1) / (d + 1e-9) * 1.25, -0.9, 0.9)


if __name__ == "__main__":
    feet, cams, near = (json.load(open(a)) for a in sys.argv[1:4])
    steps = json.load(open(os.path.join(OUT, "footfalls.json")))
    geo = {}
    for sc, c in cams.items():
        cam = np.array([r[:7] for r in c["cam"]], float)
        fr = c["f0"] + c["step"] * np.arange(len(cam))
        geo[sc] = {}
        items = {n: np.array(q, float) for n, q in c["src"].items()}
        for n, r in feet.get(sc, {}).items():
            if "x" in r:
                P = np.stack([np.array(r[k], float) for k in "xyz"], 1)
                nm = "photographer" if "Photographer" in n else "pigeon" if "Pigeon" in n else "capy" if "Capybara" in n else n
                items[nm] = P[np.minimum(fr - 1, len(P) - 1)]
        for n, q in items.items():
            k = min(len(q), len(cam))
            d, p = view(cam[:k], q[:k, :3])
            geo[sc][n] = [[int(a), round(float(b), 3), round(float(e), 2)] for a, b, e in zip(fr, d, p)]
        for n, q in near.get(sc, {}).items():                       # sampled every 4th frame -> every 2nd
            if n in geo[sc]:
                continue
            P = np.array(q["pos"], float)
            P = np.stack([np.interp(np.arange(len(cam)), 2 * np.arange(len(P)), P[:, i]) for i in range(3)], 1)
            d, p = view(cam, P)
            geo[sc][n] = [[int(a), round(float(b), 3), round(float(e), 2)] for a, b, e in zip(fr, d, p)]
            if "dense" in q:                                       # passers-by: the body hop |sin| touches zero at every contact
                D = np.array(q["dense"], float)
                z, v = D[:, 2], np.hypot(np.gradient(D[:, 0]), np.gradient(D[:, 1]))
                st = [[float(i + 1), 1.0, round(float(v[i]), 4)] for i in range(2, len(z) - 2)
                      if z[i] <= z[i - 1] and z[i] < z[i + 1] and v[i] > 0.0008 and max(z[i - 2:i + 3]) - z[i] > 0.0004]
                steps.setdefault(sc, {})[n] = st
        for who, st in steps.get(sc, {}).items():
            g = geo[sc][who]
            for s in st:
                i = int(np.clip((s[0] - c["f0"]) // c["step"], 0, len(g) - 1))
                s[3:] = g[i][1:]
    json.dump(geo, open(os.path.join(OUT, "geometry.json"), "w"), separators=(",", ":"))
    json.dump(steps, open(os.path.join(OUT, "footfalls.json"), "w"), separators=(",", ":"))
    print({k: len(v) for k, v in geo.items()})
