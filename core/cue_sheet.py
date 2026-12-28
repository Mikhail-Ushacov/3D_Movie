"""Sound score of the film (rework 2026-12-20): which real file plays where.  Only real recordings from sounds/ are
used (music/, songs/Free/, ambience/, sfx/) - nothing is synthesized and files named *generated* are refused.

All frames are SCENE frames (frame 1 = first frame of the scene's clip, 24 fps).  Specs look like
"sfx/09_sled_ski/06": folder inside sounds/ + the number prefix of the file (or a name start for songs/).
gain/volumes are in dB relative to the normalised level of each file (music -20 LUFS, ambience -30 dBFS rms,
sfx peak -6 dBFS).  Executed by tools/mix_soundtrack.py through apply(mix, cues).

Rework 2026-12-28: the WORLD layer (world1..world6 at the end of the file: details of the picture that had no sound), fader rides per scene
(ambience was 9-15 dB under the music and therefore masked), fireworks(): launch + climb + bang + deep boom + crackle for each of the 97 shells.

Rework 2026-12-23 (every sound against the rendered videos of render/render 23.12)
  * footsteps: one clean recorded step for EVERY contact of the walk cycle (render/audio/footfalls.json), the surface under the
    feet picks the recording (snow, crunchy village snow, stone yard, wooden deck, cabin floor) - no walking loops any more;
  * level and pan of steps, cars, cabins, skiers, boards follow the real camera (render/audio/geometry.json, tools/audio_geometry.py);
  * whooshes and pass-bys are placed by their LOUDEST moment (peak=), hits by their onset (sync=);
  * scene 5: no music before the push-off (1306); the sound of the slide is silent while the hero is in the air;
  * sounds without a source in the picture are gone (sliding door in an open gate, cocoa pouring, the "crash" of a soft stop ...).
"""
import os
import json
import math
import numpy as np

from core import timing

FPS = 24
SN = "sfx/09_sled_ski/"
TR = "sfx/14_transitions/"
FS = "sfx/02_footsteps/"
MF = "ambience/03_mountain_forest/"
A19 = "sfx/19_audit_missing/"
BIRD = "sfx/16_birds_animals/"
BELL = "sfx/13_bells_chimes/"
CROWD = "sfx/11_crowd_people/"
GOND = "sfx/08_lift_gondola/"
FOLEY = "sfx/15_impacts_foley/"
R20 = "sfx/20_rework_2026/"            # downloaded 2026-12-20 (doors, steps, wings, shishiodoshi, fabric, snowfall ...)
R21 = "sfx/21_review_2026/"            # downloaded after the frame review (snow impacts, gasps, dove, funicular, clean slide ...)

R22 = "sfx/22_missing_2026_12_23/"      # found for the missing list of 2026-12-23 (pigeon feet, paws, ropeway door, clean ski glide, car seat ...)


R23 = "sfx/23_missing_2026_12_28/"      # marmots, wood creaks, the complete door of a ropeway cabin ...
R24 = "sfx/24_fireworks_2026_12_28/"    # real fireworks WITH bass (the old ones have nothing below 150 Hz), launches, crackle, a christmas market


# ---------------------------------------------------------------------------------------------- helpers
def _cam(markers):
    """[(frame, name)] -> (who(f): 'c' | 'p' | 'x' = which hero the camera follows, kind(f): name of the current shot)"""
    ms = sorted((int(a), b) for a, b in markers)

    def kind(f):
        nm = ""
        for fr, name in ms:
            if fr > f:
                break
            nm = name.lower()
        return nm

    def who(f):
        low = kind(f)
        if "_c" in low[-3:] or "capy" in low:
            return "c"
        if "_p" in low[-3:] or "pigeon" in low:
            return "p"
        return "x"
    return who, kind


def _evs(cues, scene, kind):
    """[(scene frame, duration)] of the animation's sound events of this kind"""
    off = timing.master_start(scene) - 1
    return sorted((int(e["frame"]) - off, e.get("dur")) for e in cues[scene]["events"] if e["kind"] == kind)


def aln(t_file, frame, trim_a=0.0):
    """start frame for a clip trimmed from `trim_a` s so that its moment `t_file` (s of the file) lands on `frame`"""
    return int(round(frame - (t_file - trim_a) * FPS))


_ck = {"capy": 0, "pigeon": 0, "flap": 0, "thump": 0}


def _next(key, n):
    _ck[key] += 1
    return (_ck[key] * 7 + 3) % n            # a fixed, well-spread walk through the pool: no two neighbours alike


# the hero's voices.  sfx/19/10 is the only real capybara (ONE call of 1.0 s, voiced from 0.7 s of the file), so the other
# "moods" borrow cute small-animal recordings (guinea pigs, a pig's snort pitched up) - audition them (REVIEW doc, section 4)
#           (spec, trim, rate, gain offset dB)
# NOT sfx/19_audit_missing/10 ("Capybara"): that is a synthetic voice SAYING the word "capybara" (removed 2026-12-28, mixlib refuses it)
_VOICE = {
    "call": [(R23 + "04", (1.2, 1.1), 0.95, -3.0), (R20 + "18", (0.05, 0.9), 0.80, -4.0), (R23 + "04", (9.3, 1.2), 0.85, -3.0),
             (A19 + "12", (12.9, 1.3), 0.90, -3.0), (R20 + "19", (3.85, 1.9), 1.00, -3.0)],
    "happy": [(R20 + "16", (2.25, 1.3), 1.00, -3.0), (R20 + "16", (3.75, 1.3), 0.95, -3.0), (R20 + "19", (6.0, 2.0), 0.90, -3.0),
              (R20 + "16", (9.05, 1.3), 0.90, -3.0), (R22 + "03", (20.15, 1.2), 0.92, -3.0)],
    "snort": [(R22 + "03", (11.8, 0.35), 0.95, -2.0), (R22 + "03", (6.45, 0.5), 0.90, -2.0), (R22 + "03", (22.0, 0.95), 1.00, -3.0),
              (R22 + "03", (26.95, 0.8), 0.92, -3.0)],
}


def capy(m, S, f, gain=-14.0, rate=1.0, pan=0.0, kind="call", **kw):
    """the capybara's voice at frame f (the first strong onset of the call lands ON f).  kind: call (excited) | happy (content
    purr) | snort.  Every call walks through a pool, so the same recording never plays twice in a row."""
    pool = _VOICE[kind]
    spec, trim, r, g = pool[_next("capy", len(pool))]
    m.sfx_item(S, spec, f, trim=trim, gain=gain + g, rate=rate * r, pan=pan, vary=0.05, fo=0.12, sync=0.12, **kw)


_COOS = [(BIRD + "08", (0.7, 1.6)), (R21 + "10", (1.0, 1.9)), (BIRD + "08", (2.6, 1.6)), (R21 + "11", (4.7, 0.8)),
         (BIRD + "08", (4.4, 1.6)), (R21 + "10", (9.4, 1.7)), (R21 + "11", (7.2, 0.8))]


def pigeon(m, S, f, gain=-14.0, pan=0.0, k=0, **kw):
    """the pigeon's coo: seven different coos (sfx/16/08 + two real dove recordings), onset on frame f"""
    spec, trim = _COOS[(k + _next("pigeon", len(_COOS))) % len(_COOS)]
    m.sfx_item(S, spec, f, trim=trim, gain=gain, pan=pan, fo=0.25, vary=0.04, sync=0.15, **kw)


_FLAPS = [(R20 + "24", (0.0, 1.2)), (R20 + "25", (0.5, 1.7)), (BIRD + "09", (0.0, 1.8)), (R20 + "24", (0.0, 1.2))]


def laugh(m, S, f, gain=0.0, pan=0.0):
    """the heroes' cute laugh: giggle + a second small giggle + a chuckle, the balance of the first versions of the film"""
    m.sfx_item(S, "sfx/18_missing_for_film/12", f, gain=gain - 9, pan=pan, sync=0.3)
    m.sfx_item(S, CROWD + "34", f + 6, gain=gain - 15, pan=pan + 0.3)
    m.sfx_item(S, CROWD + "35", f + 16, gain=gain - 17, pan=pan - 0.3)


def flap(m, S, f, gain=-15.0, pan=0.0, **kw):
    """wing beats: real pigeon recordings (sfx/20/24 short, sfx/20/25 fly-away) + the flock flutter of sfx/16/09"""
    spec, trim = _FLAPS[_next("flap", len(_FLAPS))]
    m.sfx_item(S, spec, f, trim=trim, gain=gain, pan=pan, fo=0.2, sync=0.25, **kw)


_THUMPS = [30.9, 33.7, 37.1, 39.7, 15.5, 41.1, 3.7, 19.8]      # onsets (s) of soft snow thuds in sfx/19/31


_HITS_LIGHT = [1.3, 3.5, 8.1, 10.4, 12.2, 16.3, 19.9, 5.9]         # onsets (s) of the snow impacts in sfx/21/02
_HITS_HEAVY = [5.0, 10.7, 16.6, 22.4]                                # onsets (s) of the body falls in sfx/21/03


def snow_land(m, S, f, gain=-6.0, pan=0.0, k=0, foam=True, **kw):
    """soft landing in snow: a muffled thud (19/31) + a real snow impact (21/02 light, 21/03 body fall for heavy ones)
    + a puff of loose snow"""
    t = _THUMPS[k % len(_THUMPS)]
    m.sfx_item(S, A19 + "31", f, trim=(t - 0.45, 2.0), gain=gain, pan=pan, lp=5500, fi=0.03, fo=0.5, sync=0.4, **kw)
    if gain >= -5.0:
        h = _HITS_HEAVY[_next("thump", len(_HITS_HEAVY))]
        m.sfx_item(S, R21 + "03", f, trim=(h - 0.25, 1.2), gain=gain - 2, pan=pan, lp=4800, fi=0.03, fo=0.4, sync=0.3)
    else:
        h = _HITS_LIGHT[_next("thump", len(_HITS_LIGHT))]
        m.sfx_item(S, R21 + "02", f, trim=(h - 0.2, 0.8), gain=gain - 3, pan=pan, lp=4200, fo=0.3, sync=0.3)
    if foam:
        m.sfx_item(S, SN + "07", f, gain=gain - 8, lp=3200, pan=pan, sync=0.3)


# ---------------------------------------------------------------------------------------------- perspective (2026-12-23)
# render/audio/geometry.json: distance / pan of every moving thing seen from the active camera (tools/audio_geometry.py);
# render/audio/footfalls.json: the exact frame of every step of the heroes and of the passers-by, with distance and pan
_AUD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "render", "audio")
GEO, FEET = {}, {}


def _load_geometry():
    if not GEO:
        for d, fn in ((GEO, "geometry.json"), (FEET, "footfalls.json")):
            with open(os.path.join(_AUD, fn), encoding="utf-8") as fh:
                d.update(json.load(fh))


def where(sc, name, f):
    """(distance, pan) of an object at frame f"""
    q = GEO[sc][name]
    r = q[min(len(q) - 1, max(0, (int(round(f)) - q[0][0]) // 2))]
    return r[1], r[2]


def far(d, ref=1.0, k=14.0, lo=-18.0, hi=3.0):
    """level (dB) of a source at distance d; `ref` = distance of the nominal level"""
    return float(np.clip(-k * math.log10(max(d, 0.05) / ref), lo, hi))


def follow(sc, name, f0, f1, ref=1.0, k=14.0, lo=-18.0, hi=3.0, width=0.8):
    """(gain keys, pan keys) that keep a looped sound glued to a moving object, camera cuts included"""
    q = [r for r in GEO[sc][name] if f0 - 2 <= r[0] <= f1 + 2]
    return [(r[0], far(r[1], ref, k, lo, hi)) for r in q], [(r[0], r[2] * width) for r in q]


# clean single steps per surface: (recording, pitch) - the capybara is heavier, the pigeon light and quick
SURF = {
    "snow":   {"capy": (R20 + "09", 1.00), "pigeon": (R21 + "15", 1.18), "photographer": (R20 + "11", 0.86), "ped": (FS + "01", 1.0)},
    "crunch": {"capy": (R20 + "11", 1.00), "pigeon": (R21 + "15", 1.12), "photographer": (R20 + "11", 0.86), "ped": (FS + "01", 1.0)},
    "stone":  {"capy": (R20 + "13", 0.95), "pigeon": (FS + "14", 1.2), "photographer": (R22 + "10", 0.95), "ped": (FS + "14", 1.0)},
    "wood":   {"capy": (R21 + "09", 0.95), "pigeon": (R22 + "07", 1.00), "photographer": (R21 + "09", 0.80), "ped": (R21 + "09", 1.0)},
}


def walk(m, S, sc, who, f0, f1, surface, gain=-5.0, length=0.36, lp=None, k=14.0, maxd=99.0, every=1):
    """one real footstep for EVERY contact of the walk between the frames (never a loop, no contact is skipped: skipping made the
    rhythm limp); surface decides the recording, the camera distance the level.

    The heroes: footfalls.json holds the frames where the legs pass each other (feet TOGETHER); the foot is put down at the widest
    stride, half a step earlier.  So the sound comes PLANT of a step before that frame (checked on frames: S4 643-647, S6 235-242).
    every=2: only one foot of a very quick walk sounds: calmer, still even and on the contact."""
    PLANT = 0.42
    ped = who.startswith("S0")
    kind = "ped" if ped else who
    spec, rate = SURF[surface][kind]
    if spec == R22 + "07":                     # claws on parquet tick like a digital click: only the soft body of the step
        lp, gain = min(lp or 2600, 2600), gain - 1.0
    st = FEET[sc].get(who, [])
    for i, s in enumerate(st):
        f, amp, d, pan = s[0], s[1], s[3], s[4]
        if not f0 <= f <= f1 or d > maxd or i % every:
            continue
        near = [abs(st[j][0] - f) for j in (i - 1, i + 1) if 0 <= j < len(st)]
        gap = min(near + [8.0])                                    # frames between two steps
        at = f if ped else f - PLANT * gap
        ln = min(length if kind != "pigeon" else 0.24, max(0.13, 1.7 * gap / FPS))       # quick little steps are short, so they stay separate
        g = gain + far(d, 0.6, k, -20.0, 2.5) + 14.0 * math.log10(max(0.45, amp)) - max(0.0, 5.0 - gap) * 0.9
        m.step(S, spec, at, gain=g, pan=pan * 0.65, rate=rate, length=length if kind != "pigeon" else 0.24, cut=ln, lp=lp, surface=surface)
        if kind == "photographer" and surface == "stone":          # the heavy step + the claws of real paws on top
            m.step(S, R22 + "08", at, gain=g - 7, pan=pan * 0.65, rate=0.85, length=0.3, cut=ln, surface=surface)


def pass_by(m, S, sc, name, f, spec, gain=-12.0, ref=1.0, trim=None, rate=1.0, lp=None, hp=None, vary=0.05, span=70, k=14.0, **kw):
    """something passes the camera: the loudest moment of the recording lands on the closest frame, level = distance, pan = picture"""
    d, _ = where(sc, name, f)
    _, pans = follow(sc, name, f - span, f + span)
    m.sfx_item(S, spec, f, peak=f, trim=trim, gain=gain + far(d, ref, k), rate=rate, lp=lp, hp=hp, vary=vary, pans=pans,
               fi=0.12, fo=0.3, **kw)


def slide_keys(sc, name, f0, f1, speeds, air=(), ref=1.0, lo=-15.0, dip=None):
    """level of a slide on snow: camera distance + speed, silent while the hero is in the air"""
    fr = np.array([a for a, _ in speeds], float)
    vv = np.array([b for _, b in speeds], float)
    vref = float(np.percentile(vv, 80)) or 1.0
    keys = []
    for r in GEO[sc][name]:
        f = r[0]
        if not f0 <= f <= f1:
            continue
        sp = float(np.clip(20 * math.log10(max(float(np.interp(f, fr, vv)), 1e-4) / vref), -24.0, 1.0))
        g = far(r[1], ref, 12.0, lo, 2.0) + sp
        if any(a <= f <= b for a, b in air):
            g -= 26.0
        if dip and dip[0] <= f <= dip[1]:
            g -= dip[2]
        keys.append((f, g))
    return keys


# ====================================================================================== scene 1
def scene1(m, cues):
    S = 1
    sc = "01_China_Street"
    m.music_item(S, "music/01_china_street/01", at=1, to=2160 + 96, fi=3.0, fo=6.0, lufs=-20,
                 auto=[(1, -4.5), (950, -4.5), (1250, 0), (1440, -3), (1850, -3), (2020, 0)])
    m.amb_item(S, "ambience/01_city_night/01", 1, 2290, gain=-4, fi=2.0, fo=4.5)
    m.amb_item(S, "ambience/01_city_night/02", 1, 2160, gain=-12, fi=3.0, fo=1.5, lp=5000)
    m.amb_item(S, "ambience/01_city_night/05", 1, 1250, gain=-10, fi=3.0, fo=5.0)              # passers-by in the prologue
    m.amb_item(S, MF + "07", 1, 2160, gain=-13, fi=3.0, fo=1.5, lp=2500)                       # a breath of wind
    m.amb_item(S, "ambience/01_city_night/04", 420, 1760, gain=-15, fi=6.0, fo=6.0, hp=250, lp=2800, pan=-0.25)

    m.sfx_item(S, BELL + "10", 5, gain=-19, pan=0.2, verb=("yard", -10))
    # the flock really flies past the camera at 1025-1063 (S01_Bird2 / Bird0) - and only there
    flap(m, S, 1025, gain=-18, pan=-0.6, lp=8000)
    flap(m, S, 1058, gain=-20, pan=-0.4, lp=7000)
    m.sfx_item(S, "sfx/04_vehicles/02", 700, gain=-23, lp=2000, pan=-0.5)                      # a distant horn over the wide shot

    # ---- traffic: the loudest moment of every pass = the frame where the car is closest to the camera
    CAR = "sfx/03_city_transport/02"
    for i, (n, f) in enumerate(((0, 62), (1, 317), (3, 353), (2, 553), (4, 1019), (6, 1311), (5, 1439), (8, 1699), (7, 1745), (9, 2031))):
        pass_by(m, S, sc, f"S01_Traffic_{n}_Root", f, CAR, gain=-8.5, rate=(0.92, 1.05, 0.84, 0.98)[i % 4], hp=90, lp=(9000, 7500)[i % 2])
    # the cars of the background traffic that the frames show passing (red 128, green 308 / 608, white-pink 790)
    for f, g, r, pans in ((128, -9, 0.88, [(60, 0.05), (110, 0.45), (135, 0.85), (190, 0.9)]),
                          (308, -14, 1.0, [(250, 0.0), (312, 0.4), (340, 0.7)]),
                          (608, -9, 0.95, [(570, -0.2), (608, 0.5), (640, 0.9)]),
                          (790, -10, 0.9, [(740, -0.1), (790, -0.6), (830, -0.9)])):
        m.sfx_item(S, CAR, f, peak=f, gain=g, rate=r, pans=pans, hp=90, lp=8000, vary=0.03, fi=0.1, fo=0.3)

    # ---- every passer-by near the camera has real steps in the snow, one per contact
    for i in range(13):
        walk(m, S, sc, f"S01_Ped_{i}", 1, 2160, "snow", gain=-12, maxd=3.0, lp=6000, length=0.3)

    # ---- the taxi: passes, comes back, stops at 1847; doors 1843-1880, the heroes walk over the snow and step onto its floor
    TAXI, STOP = "S01_Beijing_Taxi_Root", 1847
    _, pans = follow(sc, TAXI, 1560, 1860)
    m.sfx_item(S, "sfx/03_city_transport/07", STOP - int(8.45 * FPS), trim=(0.0, 9.0), gain=-7, lp=7000, fi=0.8, fo=0.5, pans=pans, duck=(-3, 2.0))
    g, p = follow(sc, TAXI, 1660, 2160, ref=0.7, k=10.0, lo=-10)
    m.sfx_item(S, "sfx/04_vehicles/09", 1660, loop_to=2160 + 40, gain=-15, lp=600, hp=40, fi=2.0, fo=1.5, norm="rms", auto=g, pans=p)
    walk(m, S, sc, "capy", 1845, 1945, "snow", gain=-4)
    walk(m, S, sc, "pigeon", 1860, 1955, "snow", gain=-6)
    walk(m, S, sc, "capy", 1945.1, 1970, "wood", gain=-4, lp=2200)                             # the rubber floor of the taxi: dull
    walk(m, S, sc, "pigeon", 1955.1, 1978, "wood", gain=-7, lp=2400)
    m.sfx_item(S, R20 + "01", 1844, gain=-9, pan=0.4, sync=0.3)                                # latch, the door swings open
    m.sfx_item(S, R22 + "13", 1981, peak=1981, trim=(6.3, 1.1), gain=-17, lp=5000, pan=0.1, fi=0.05, fo=0.3)                    # they settle on the seat: capybara 1981 ...
    m.sfx_item(S, R22 + "13", 1989, peak=1989, trim=(26.8, 0.65), gain=-20, lp=4500, pan=0.1, fi=0.05, fo=0.25)                   # ... pigeon 1989
    m.sfx_item(S, R20 + "02", 2041, gain=-6, pan=0.3, sync=0.3, duck=(-3, 0.8))                # shut (real, 0.4 s)
    m.sfx_item(S, "sfx/03_city_transport/05", 2041, gain=-13, pan=0.3, sync=0.3, lp=4000)      # ... the weight of the slam
    pigeon(m, S, 990, gain=-20, pan=0.2, k=0)                                                  # hero close-ups
    capy(m, S, 1478, gain=-19, rate=1.05, pan=-0.3, kind="snort")
    pigeon(m, S, 1530, gain=-19, pan=0.3, k=0)
    capy(m, S, 2075, gain=-18, rate=1.0, pan=-0.2, kind="happy")


# ====================================================================================== scene 2
def scene2(m, cues):
    S = 2
    sc = "02_Onsen_Courtyard"
    m.music_item(S, "music/02_onsen/01", at=1, to=1230, fi=4.0, fo=4.5, lufs=-20)
    m.music_item(S, "music/02_onsen/07", at=1120, to=2140, src_in=3.0, fi=5.0, fo=5.0, lufs=-21)
    m.music_item(S, "music/02_onsen/06", at=2060, to=3600 + 72, fi=5.0, fo=4.0, lufs=-19,
                 auto=[(2060, 0), (2800, 0), (2852, -28), (2874, -28), (2902, 0), (3300, 0), (3580, 3)])

    m.amb_item(S, "ambience/02_onsen_water/02", 1, 3672, gain=-6, fi=7.0, fo=4.0)
    m.amb_item(S, "ambience/02_onsen_water/01", 200, 3672, gain=-9, fi=8.0, fo=4.0)
    m.amb_item(S, R20 + "31", 1, 3672, gain=-13, fi=6.0, fo=4.0, lp=9000, pan=0.15)          # winter birds: chickadees
    m.amb_item(S, MF + "07", 1130, 2070, gain=-8, fi=4.0, fo=4.0, lp=3000)                   # fly-over breeze
    m.amb_item(S, "sfx/06_water_onsen/02", 471, 1100, gain=-10, fi=3.0, fo=3.0, lp=2500, pan=0.3)   # the big pool bubbling
    m.amb_item(S, "sfx/06_water_onsen/02", 1240, 1660, gain=-10, fi=2.5, fo=3.0, lp=3000)          # the fly-over right above the pool
    m.amb_item(S, "sfx/06_water_onsen/02", 2001, 3300, gain=-13, fi=3.0, fo=4.0, lp=2500, pan=0.4)
    m.amb_item(S, MF + "06", 3301, 3672, gain=-4, fi=4.0, fo=3.0)                             # rising into the steam
    m.amb_item(S, A19 + "14", 1061, 3300, gain=-13, fi=6.0, fo=6.0, lp=5500, pan=-0.45)       # water into the stone basin

    # ---- the taxi stands with a running engine, pulls away at 60 and is gone by ~230
    TAXI = "S02_Beijing_Taxi_Root"
    g, p = follow(sc, TAXI, 1, 240, ref=0.5, k=14.0, lo=-30)
    m.sfx_item(S, "sfx/04_vehicles/09", 1, loop_to=240, gain=-11, lp=900, hp=40, fi=0.8, fo=1.2, norm="rms", auto=g, pans=p)
    m.sfx_item(S, "sfx/03_city_transport/09", 58, gain=-10, lp=5000, sync=0.3, pans=p)         # the engine picks up
    m.sfx_item(S, "sfx/03_city_transport/02", 120, trim=(0.95, 2.8), rate=0.8, gain=-13, lp=6000, fi=0.6, fo=1.2, pans=p)   # tyres on the wet road
    # ---- through the gate: snow outside, the stone yard inside (the gate is open: no sliding door)
    walk(m, S, sc, "pigeon", 300, 322, "snow", gain=-8, every=2)
    walk(m, S, sc, "capy", 308, 330, "snow", gain=-6, every=2)
    walk(m, S, sc, "pigeon", 322.1, 470, "stone", gain=-11, every=2)
    walk(m, S, sc, "capy", 330.1, 475, "stone", gain=-7, every=2)
    # the pool: ripples of the bathers closest to the camera
    for k, (f, g, pan) in enumerate(((566, -21, 0.2), (623, -22, 0.1), (655, -21, -0.15), (700, -23, -0.3), (745, -16, -0.6), (767, -15, -0.2),
                                     (800, -17, 0.0), (853, -16, 0.15), (1290, -18, 0.6), (1306, -18, 0.2), (1373, -17, -0.5), (1421, -16, -0.2),
                                     (1487, -16, 0.1), (1583, -17, -0.1), (1609, -18, 0.3), (3490, -20, 0.4), (3531, -21, 0.5), (3579, -20, 0.2))):
        m.sfx_item(S, ("sfx/06_water_onsen/01", "sfx/06_water_onsen/11", "sfx/06_water_onsen/01", "sfx/06_water_onsen/10")[k % 4], f, gain=g,
                   pan=pan, vary=0.12, lp=5000, fo=0.3, sync=0.3)
    flap(m, S, 703, gain=-21, pan=-0.7)                                                       # the flock over the pool
    flap(m, S, 722, gain=-22, pan=-0.6)
    capy(m, S, 655, gain=-25, rate=0.9, pan=0.4, kind="happy")
    # heroes watch the bathers, meet the big capybara
    walk(m, S, sc, "capy", 890, 1015, "stone", gain=-7)
    walk(m, S, sc, "pigeon", 890, 1000, "stone", gain=-11)
    cp = [f for f, _ in _evs(cues, sc, "capy")]
    capy(m, S, cp[0], gain=-12, rate=0.9, pan=0.2, lp=5000)                                  # the big one greets them
    pigeon(m, S, cp[0] + 40, gain=-19, pan=0.25, k=1)
    m.sfx_item(S, FOLEY + "11", 1138, peak=1138, gain=-8)                                    # poncho + hat appear on the cut 1140
    m.sfx_item(S, TR + "09", 1138, peak=1140, gain=-14)

    # ---- the fly-over 1140-2140
    flap(m, S, 1152, gain=-19, pan=-0.4)
    m.amb_item(S, A19 + "11", 1331, 1620, gain=-6, fi=3.0, fo=3.0, lp=3800, pan=0.15)        # small voices of the bathers
    capy(m, S, 1372, gain=-19, rate=0.9, pan=-0.35, kind="happy")
    capy(m, S, 1462, gain=-21, rate=1.1, pan=-0.1, kind="snort")
    capy(m, S, 1590, gain=-20, rate=1.0, pan=0.1, kind="happy")
    capy(m, S, 1693, gain=-19, rate=0.85, pan=-0.5, kind="happy")                            # past the big capybara
    rng = np.random.default_rng(21)                                                          # bamboo knocks of the garden
    for f in range(1190, 3500, 318):
        f = int(f + rng.integers(-40, 40))
        if 2640 < f < 2960:
            continue
        if (f // 3) % 2:
            tc = (23.3, 52.0)[(f // 7) % 2]
            m.sfx_item(S, R20 + "23", f, trim=(tc, 2.4), gain=-14, pan=-0.4, fo=0.5, verb=("yard", -9), sync=0.5)
        else:
            m.sfx_item(S, A19 + "15", f, trim=(0.0, 1.5), gain=-19, pan=-0.4, vary=0.04, fo=0.3, verb=("yard", -9), sync=0.3)
    for f, g, pan in ((1710, -23, 0.4), (2110, -24, -0.4), (3050, -24, -0.3)):
        m.sfx_item(S, A19 + "13", f, trim=(0.0, 3.0), gain=g, pan=pan, fo=1.0, verb=("yard", -10))

    # ---- the photographer (big capybara) walks past the lens, the tripod, the group photo
    walk(m, S, sc, "photographer", 2160, 2320, "stone", gain=-7, length=0.42)
    m.sfx_item(S, R20 + "30", 2240, peak=2228, trim=(1.5, 3.5), gain=-22, lp=6000, pan=0.4, fi=0.4, fo=0.8)   # fur / poncho brushes past the lens
    m.sfx_item(S, "sfx/07_camera/10", 2335, gain=-15, trim=(0.0, 1.0), sync=0.3)              # the camera on its tripod focuses
    walk(m, S, sc, "capy", 2488, 2535, "stone", gain=-12)
    walk(m, S, sc, "pigeon", 2488, 2535, "stone", gain=-14)
    pigeon(m, S, _evs(cues, sc, "pigeon_coo")[0][0], gain=-12, pan=-0.3, k=3)
    sh = _evs(cues, sc, "shutter")[0][0]
    m.sfx_item(S, "sfx/07_camera/05", 2503, gain=-13, sync=0.3)                               # the paw presses the button
    t, gap = 2640, 28
    while t < sh - 2:                                                                         # beep = every LED blink of the animation
        m.sfx_item(S, BELL + "30", t, gain=-15, sync=0.3)
        t += gap
        gap = max(6, gap - 4)
    m.duck_window(S, sh - 12, sh + 4, -9, amb=True)
    m.sfx_item(S, "sfx/07_camera/02", sh, gain=-3, duck=(-8, 0.5), sync=0.3)                  # flash click
    m.sfx_item(S, "sfx/07_camera/08", sh + 1, gain=-10, sync=0.3)
    capy(m, S, cp[1], gain=-12, rate=1.08, pan=-0.2, kind="happy")
    pigeon(m, S, cp[1] + 40, gain=-16, pan=0.25, k=2)
    # the cheer of the group (2997): capybaras and the pigeon, no human crowd in the picture
    for k, (df, r, pan) in enumerate(((3, 1.1, -0.35), (14, 0.85, 0.3), (27, 1.2, 0.05), (45, 0.95, -0.5), (62, 1.05, 0.45))):
        capy(m, S, 2997 + df, gain=-13 - k, rate=r, pan=pan, kind=("happy", "call", "happy", "call", "happy")[k])
    m.sfx_item(S, A19 + "11", 3000, loop_to=3130, gain=-19, norm="rms", fi=0.4, fo=1.5, lp=6000)
    flap(m, S, 3003, gain=-14, pan=0.3)
    walk(m, S, sc, "pigeon", 3150, 3222, "stone", gain=-10)
    walk(m, S, sc, "capy", 3150, 3230, "stone", gain=-9)
    m.sfx_item(S, BELL + "10", 3141, gain=-17, verb=("yard", -9))

    # ---- rise into the steam
    m.sfx_item(S, BELL + "32", 3305, gain=-23, pan=0.2, verb=("valley", -8))
    m.sfx_item(S, TR + "05", 3560, peak=3560, gain=-7)
    m.sfx_item(S, BELL + "32", 3425, gain=-22, verb=("valley", -8))


# ====================================================================================== scene 3
def scene3(m, cues):
    S = 3
    sc = "03_CableCar"
    towers = [int(f) for f, _, _ in cues[sc].get("towers_ride", [])] or [625, 832, 1045, 1258, 1471, 1684, 1888, 2104]
    bar = (_evs(cues, sc, "bar_close") or [(345, None)])[0][0]
    m.music_item(S, "music/03_cablecar/09", at=1, to=2424, fi=3.0, fo=5.0, lufs=-21)
    m.amb_item(S, MF + "01", 1, 700, gain=-1, fi=2.0, fo=6.0)
    m.amb_item(S, MF + "05", 1, 2472, gain=-11, fi=4.0, fo=4.0)
    m.amb_item(S, MF + "09", 230, 2472, gain=-5, fi=8.0, fo=4.0)
    m.amb_item(S, CROWD + "32", 701, 2060, gain=-23, fi=6.0, fo=6.0, lp=2500, pan=0.35)    # the resort far below
    m.amb_item(S, GOND + "01", 200, 2200, gain=-17, fi=6.0, fo=8.0, lp=320)                # lift machinery hum
    m.amb_item(S, A19 + "22", 350, 2330, gain=-12, fi=4.0, fo=6.0, lp=5000)                # the chair rolling on the cable
    g, p = follow(sc, "S03_Groomer", 1, 700, ref=2.5, lo=-16)
    m.sfx_item(S, A19 + "20", 1, loop_to=700, gain=-22, norm="rms", fi=2.0, fo=6.0, lp=900, auto=g, pans=p)   # the groomer crawls
    # the snowmobile drives 700-1500 (parked before): the approach / pass of the recording on its closest frame
    pass_by(m, S, sc, "S03_Snowmobile_Run", 760, A19 + "17", gain=-14, ref=2.0, trim=(38.0, 24.0), lp=4500, hp=80, vary=0.0, span=400)

    # ---- boarding: the wooden deck, hop on the seat (capybara lands 296, pigeon 330), the bar
    walk(m, S, sc, "capy", 160, 245, "wood", gain=4)
    walk(m, S, sc, "pigeon", 160, 245, "wood", gain=4)
    m.sfx_item(S, FOLEY + "12", 296, peak=296, gain=-18, lp=3000, pan=-0.2)
    m.sfx_item(S, R22 + "13", 296, peak=297, trim=(26.8, 0.65), gain=-15, lp=4500, pan=-0.2, fi=0.05, fo=0.25)                   # onto the padded seat
    m.sfx_item(S, FOLEY + "10", 299, peak=300, trim=(0.4, 1.1), gain=-17, lp=5000, pan=-0.1)  # the chair creaks under the capybara
    flap(m, S, 312, gain=-17, pan=0.2)                                                        # the pigeon flutters up
    m.sfx_item(S, FOLEY + "12", 330, peak=330, gain=-20, rate=1.25, lp=4500, pan=0.2)
    m.sfx_item(S, "sfx/05_doors/20", bar, gain=-7, sync=0.3)                                   # safety bar
    m.sfx_item(S, GOND + "08", bar + 1, gain=-16, sync=0.3)
    capy(m, S, 372, gain=-16, rate=1.0, pan=-0.2)
    pigeon(m, S, 402, gain=-19, pan=0.3, k=0)
    # ---- the ride: sheaves + chair on every tower
    for k, f in enumerate(towers):
        pan = 0.15 * (1 if k % 2 else -1)
        m.sfx_item(S, A19 + "23", f, trim=(6.5, 4.0), peak=f, gain=-11, pan=pan, lp=6500, fi=0.5, fo=0.8)
        m.sfx_item(S, GOND + "08", f, gain=-13, hp=150, vary=0.06, pan=pan, sync=0.3)
    # chairs of the other rope brush past the camera
    for n, f in ((9, 1429), (8, 1517), (7, 1611), (6, 1697), (19, 1811), (5, 1907)):
        pass_by(m, S, sc, f"S03_Chair{n}_Root", f, GOND + "09", gain=-15, ref=0.4, lp=3500, vary=0.08)
    # skiers, boarders and sleds that really pass under / beside the camera
    ski = [A19 + "01", A19 + "02", SN + "03"]
    trims = {ski[0]: (0.0, 2.2), ski[1]: (0.15, 1.1), ski[2]: (0.2, 2.2)}
    for i, (n, f) in enumerate((("ski0", 416), ("ski1", 483), ("ski4", 653), ("board5", 691), ("sled3_Sled", 815), ("ski7", 917), ("board8", 1097),
                                ("ski11", 1171), ("sled10_Sled", 1235), ("ski17", 1401), ("ski20", 1555), ("board21", 1701), ("ski15", 1727),
                                ("sled14_Sled", 1803), ("board24", 1869), ("ski25", 1901), ("sled26_Sled", 1997), ("ski29", 2105), ("sled30_Sled", 2149))):
        sp = ski[i % 3]
        pass_by(m, S, sc, "S03_" + n, f, sp, gain=-11, ref=0.5, trim=trims[sp], lp=6500, hp=200, vary=0.08)
    m.sfx_item(S, BELL + "01", 1101, gain=-18, pan=0.3)                                         # gingerbread house
    m.sfx_item(S, BELL + "28", 1388, trim=(0.0, 10.0), gain=-26, lp=3500, fo=3.0, verb=("valley", -8))   # the valley bell as they look back
    # ---- top station (an aerial view)
    m.amb_item(S, A19 + "24", 1990, 2424, gain=-12, fi=4.0, fo=4.0, lp=3500)
    m.sfx_item(S, TR + "23", 2360, peak=2360, gain=-9)                                          # wind rises into the snowfall of scene 4
    m.sfx_item(S, "sfx/01_snow_wind/05", 2260, center=2330, gain=-11, fi=1.0, fo=1.0)


# ====================================================================================== scene 4
def scene4(m, cues):
    S = 4
    sc = "04_Sledding"
    c4 = cues[sc]
    SLED = "S04_Hero_Sled"
    # measured on the sled itself: lip / landing of the three kickers, and the soft stop
    AIR = [(1072, 1098), (1381, 1415), (1635, 1682)]
    STOP = 2051
    C_DECK, P_DECK = 2327, 2388                                 # first step on the planks of the station
    CAB_PASS = (2623, 2749)                                     # cabins coming down pass the hero cabin
    m.music_item(S, "music/04_sledding/03", at=1, to=655, fi=2.0, fo=3.0, lufs=-20)
    m.music_item(S, "music/04_sledding/01", at=600, to=STOP + 50, src_in=8.0, fi=3.0, fo=4.5, lufs=-20,
                 auto=[(600, 0), (AIR[2][0] - 30, 0), (AIR[2][0] - 8, -13), (AIR[2][1] - 2, -13), (AIR[2][1] + 12, 0)])
    m.music_item(S, "music/04_sledding/05", at=STOP + 10, to=2880, fi=4.0, fo=4.5, lufs=-20)   # ends with the scene: scene 5 starts without music

    m.amb_item(S, MF + "02", 1, 760, gain=-3, fi=2.0, fo=5.0)
    m.amb_item(S, R20 + "32", 1, 420, gain=-10, fi=2.0, fo=5.0, lp=9000, hp=500)                 # the hiss of snowfall
    m.sfx_item(S, "sfx/01_snow_wind/05", 20, center=130, gain=-13, lp=3500, fi=1.0, fo=1.0)
    m.amb_item(S, CROWD + "33", 1, 600, gain=-22, fi=3.0, fo=4.0, lp=3500, pan=-0.4)
    m.amb_item(S, MF + "03", 1, 2952, gain=-4, fi=3.0, fo=4.0)
    m.amb_item(S, BELL + "23", 1750, 2150, gain=-12, fi=6.0, fo=6.0, lp=3500, pan=0.25)        # the valley bells
    flap(m, S, 421, gain=-16, pan=-0.15)                                                       # the flock passes right over the lens

    # ---- the summit: steps, the sled out of the rack (328-362), flop, dragged (366-410 and 428-498)
    walk(m, S, sc, "capy", 170, 545, "crunch", gain=-3)
    walk(m, S, sc, "pigeon", 160, 505, "crunch", gain=-5)
    m.sfx_item(S, FOLEY + "10", 340, peak=344, trim=(0.4, 1.1), gain=-16, lp=5000, fo=0.3)      # wood slides out of the rack
    snow_land(m, S, 362, gain=-9, k=6, foam=False)
    m.sfx_item(S, FOLEY + "01", 362, gain=-17, lp=3000, sync=0.3)
    for a, b in ((368, 411), (427, 500)):
        g, p = follow(sc, SLED, a, b, ref=0.6)
        m.sfx_item(S, A19 + "08", a, loop_to=b, trim=(0.3, 1.5), xfade=0.4, gain=-9, hp=180, lp=5000, fi=0.25, fo=0.35, norm="rms", auto=g, pans=p)
    m.sfx_item(S, FOLEY + "10", 570, peak=572, trim=(0.4, 1.1), gain=-15, lp=4500)              # the capybara sits down on the wooden sled (572)
    m.sfx_item(S, FOLEY + "12", 571, peak=571, gain=-17, lp=3000)
    capy(m, S, 584, gain=-15, rate=1.1, pan=-0.2)                                               # ready!
    walk(m, S, sc, "pigeon", 600, 716, "crunch", gain=-3)                                       # the push-off run
    flap(m, S, 694, gain=-14, pan=-0.2)                                                        # jumps (690) ...
    m.sfx_item(S, FOLEY + "01", 718, gain=-15, lp=3500, sync=0.3)                              # ... and lands on the wood (718)
    pigeon(m, S, 735, gain=-17, pan=0.2, k=1)
    # ---- the run: runners on snow; level = speed + camera distance, silent in the air
    sp = [(a, b) for a, b in c4["speed"]]
    keys = slide_keys(sc, SLED, 628, STOP + 8, sp, air=AIR, ref=0.8, lo=-13)
    _, p = follow(sc, SLED, 628, STOP + 8, width=0.5)
    m.sfx_item(S, R22 + "22", 628, loop_to=STOP + 6, trim=(0.3, 16.5), gain=-7, hp=150, lp=6500, fi=0.8, fo=0.5, norm="rms", xfade=2.0, auto=keys, pans=p)
    m.sfx_item(S, A19 + "09", 628, loop_to=STOP + 6, trim=(0.5, 8.3), gain=-13, hp=250, lp=6500, fi=0.8, fo=0.5, norm="rms", xfade=1.0, auto=keys, pans=p)
    m.sfx_item(S, A19 + "08", 628, loop_to=STOP + 6, trim=(0.0, 10.5), gain=-15, lp=1500, fi=0.8, fo=0.5, norm="rms", xfade=0.8, auto=keys, pans=p)
    m.sfx_item(S, "sfx/01_snow_wind/01", 700, loop_to=STOP + 6, gain=-15, fi=2.5, fo=2.0, norm="rms",
               auto=[(700, -8), (900, -3), (1030, 0), (1850, 0), (1960, -3), (2020, -9), (STOP, -22)])      # head wind: dies with the speed
    for k, (a, b) in enumerate(AIR):
        d, _ = where(sc, SLED, b)
        g = far(d, 1.0, 10.0)
        if k == 2:
            m.duck_window(S, a - 20, a + 6, -8, amb=True)                                      # inhale ...
            m.sfx_item(S, TR + "25", b, trim=(0.0, 3.35), peak=b - 1, gain=-14, duck=(-3, 0.4))  # the hit of the whoosh = the landing
            m.sfx_item(S, TR + "17", a, peak=a + 5, gain=-11)
            snow_land(m, S, b, gain=-4 + g, k=0)
            capy(m, S, a + 6, gain=-14, rate=1.25, pan=-0.2)                                    # "wheee"
            pigeon(m, S, b + 16, gain=-16, pan=0.3, k=2)
        else:
            m.sfx_item(S, TR + ("13" if k == 1 else "17"), a, peak=a + (12 if k == 1 else 5), gain=-11 + g)
            snow_land(m, S, b, gain=-6 + g, k=1 + k)
        m.sfx_item(S, FOLEY + "01", b, gain=-17 + g, lp=1800, sync=0.3)                         # the wooden body of the sled
    last = -999
    for f, sgn, a in c4["carves"]:
        if any(x - 40 <= f <= y + 40 for x, y in AIR) or f - last < 60 or f > 1960:
            continue
        last = f
        d, pan = where(sc, SLED, f)
        m.sfx_item(S, A19 + "02", f, peak=f, trim=[(0.4, 1.3), (2.2, 1.0), (3.4, 1.0)][int(f) % 3], gain=-15 + far(d, 0.8, 12),
                   pan=pan * 0.5, lp=6500, hp=200, vary=0.06, fi=0.05, fo=0.25)
    pass_by(m, S, sc, "S04_NPCSled2", 1337, SN + "03", gain=-14, ref=0.6, lp=5500)
    pass_by(m, S, sc, "S04_NPCski0", 1457, A19 + "01", gain=-13, ref=0.6, trim=(0.0, 2.2), lp=7000)
    # ---- NOT a crash: the sled glides to a soft stop (2051), the snow creaks under the runners
    m.sfx_item(S, A19 + "02", STOP - 16, peak=STOP - 13, trim=(3.4, 1.0), rate=0.8, gain=-21, lp=3500, fi=0.2, fo=0.4)
    m.sfx_item(S, FOLEY + "10", STOP + 2, peak=STOP + 5, trim=(0.4, 1.1), gain=-20, lp=3500, fo=0.3)
    # hop off: capybara lands 2097, pigeon 2111
    flap(m, S, 2088, gain=-15, pan=0.3)
    for f, g, sf, r in ((2097, -3, R20 + "11", 0.9), (2100, -8, R20 + "11", 1.0), (2111.5, -7, R21 + "15", 1.15)):
        m.step(S, sf, f, gain=g, rate=r, pan=-0.15 if f < 2110 else 0.2, surface="crunch")
    laugh(m, S, 2118)                                                                          # both stand in the snow: the cute laugh (the user loves it: keep)
    pigeon(m, S, 2166, gain=-17, pan=-0.1, k=0)
    # the sled is pushed back to the rack (2174-2300), then the wooden station deck
    g, p = follow(sc, SLED, 2174, 2302, ref=0.9)
    m.sfx_item(S, A19 + "08", 2175, loop_to=2300, trim=(0.3, 1.5), xfade=0.4, gain=-11, hp=200, lp=4500, fi=0.4, fo=0.5, norm="rms", auto=g, pans=p)
    m.sfx_item(S, FOLEY + "01", 2300, gain=-18, lp=4000, sync=0.3)
    walk(m, S, sc, "capy", 2150, C_DECK, "crunch", gain=-3)
    walk(m, S, sc, "pigeon", 2130, P_DECK, "crunch", gain=-5)
    walk(m, S, sc, "capy", C_DECK + 0.1, 2400, "wood", gain=3)
    walk(m, S, sc, "pigeon", P_DECK + 0.1, 2440, "wood", gain=7)
    # ---- the cabin: brakes 2250-2370, doors 2382-2406, they hop in (land 2454 / 2492), doors 2492-2520, leaves 2530
    m.sfx_item(S, A19 + "25", aln(34.7, 2370, 29.0), trim=(29.0, 9.0), gain=-13, fi=1.0, fo=2.0)
    m.amb_item(S, GOND + "02", 2250, 2952, gain=-22, fi=4.0, fo=4.0, lp=240)
    m.amb_item(S, A19 + "24", 2310, 2590, gain=-17, fi=4.0, fo=5.0, lp=2500, pan=-0.3)
    m.sfx_item(S, R22 + "25", 2380, trim=(0.0, 0.9), gain=-9, fo=0.3, sync=0.3)                  # the real latch of a ropeway cabin
    m.sfx_item(S, R20 + "06", 2382, trim=(0.15, 1.2), gain=-9, fo=0.3, sync=0.3)                 # doors slide open
    m.sfx_item(S, GOND + "06", 2383, trim=(0.0, 1.0), gain=-14, fo=0.3, sync=0.3)
    for f, g, r in ((2454, -5, 0.85), (2492, -10, 1.15)):                                        # they land in the cabin (jumps 2442 / 2480)
        m.step(S, R21 + "09", f, gain=g, rate=r, lp=2600, surface="cabin")
    m.sfx_item(S, R23 + "11", 2519, trim=(0.2, 2.1), peak=2519, gain=-7, fi=0.1, fo=0.3)          # a ropeway cabin door slides shut and latches (one real recording)
    m.sfx_item(S, GOND + "11", 2519, trim=(0.45, 1.2), peak=2519, gain=-17)
    m.sfx_item(S, R20 + "34", 2530, trim=(8.5, 14.0), gain=-14, lp=6000, fi=1.0, fo=4.0, pan=0.1)   # the real cable car pulling away
    for f in CAB_PASS:                                                                       # cabins coming down pass by
        m.sfx_item(S, GOND + "09", f, peak=f, gain=-16, lp=3500, vary=0.05)
    m.amb_item(S, "sfx/01_snow_wind/11", 2590, 2952, gain=-14, fi=5.0, fo=2.0)


# ====================================================================================== scene 5
def scene5(m, cues):
    S = 5
    sc = "05_SkiDescent"
    c5 = cues[sc]
    who, kind = _cam(c5["markers"])
    # ---- fixed moments of the picture (animation curves + frames of the scene of 2026-12-24)
    GO = 1306                                             # the capybara pushes off, the pigeon follows at 1314
    AIR_C = [(2686, 2718), (3073, 3113), (4416, 4541)]     # capybara: take-off, landing (the last one: over the arch)
    AIR_P = [(2647, 2673), (4451, 4511)]                   # pigeon (the last one: through the arch)
    LIP, LAND = AIR_C[2]
    G_P, G_C, STOP_C, STOP_P = 4795, 4845, 5030, 5040
    P_SNOW, C_SNOW = 1028, 1052                           # from the planks of the platform on to the snow
    SLOW_M = (4395, 4560, 0.605)                          # the tempo of the music dips with the slow motion and is back on the landing
    # ---- MUSIC STARTS WITH THE DESCENT.  "Carol of the Bells" (US Air Force Band, public domain): its first note (1.37 s of the file)
    #      sounds on the push-off, the quiet bars lie under the slow flight over the arch
    #      (the music slows down with the picture: `slow`) and the big "drop" (141.0 s) falls on the landing, where time runs normally again
    a0 = GO - 2
    m.music_item(S, "songs/Free/FREE_05", at=a0, to=4965, src_in=1.30, slow=SLOW_M, cuts=[(87.44, 92.70)], fi=0.05, fo=1.5, lufs=-19, gain=1.0,
                 auto=[(a0, 11), (a0 + 105, 10), (a0 + 140, 5), (1660, 4), (1735, 0), (1850, 0), (1880, 7), (2040, 7), (2110, 0), (2400, 0), (2430, 7), (2540, 7), (2590, 0),
                       (3215, 0), (3250, 7), (3345, 7), (3395, 0), (4215, 0), (4240, 6), (4455, 5), (4500, -1.5), (4795, -1.5), (4965, -1.5)])      # the climax was 7 LU above the film
    m.music_item(S, "songs/Free/FREE_02", at=4827, to=6000 + 48, fi=2.5, fo=4.0, lufs=-21)      # after the finish: "Silent Night" for the dusk

    # ---- ambience
    m.amb_item(S, GOND + "01", 1, 345, gain=-11, fi=1.0, fo=3.5, lp=500)                       # inside the cabin (08/02 is clipped: not used any more)
    m.amb_item(S, "sfx/01_snow_wind/11", 1, 345, gain=-3, fi=1.0, fo=3.5)
    m.amb_item(S, MF + "04", 290, 1010, gain=2, fi=3.5, fo=3.5)                              # blizzard along the lift
    m.amb_item(S, R21 + "07", 1, 925, gain=-5, fi=2.0, fo=1.5, lp=3000)                         # a real cable car riding the rope, stops at 925
    m.amb_item(S, "sfx/01_snow_wind/08", 120, 900, gain=-14, fi=6.0, fo=4.0, lp=1800)
    m.amb_item(S, A19 + "32", 1, 920, gain=-11, fi=6.0, fo=4.0, hp=1200, lp=9000)               # ice grains tick on the glass
    m.amb_item(S, MF + "02", 930, 1400, gain=2, fi=1.5, fo=4.0)                              # summit gale
    m.amb_item(S, "sfx/01_snow_wind/12", 960, 1300, gain=-11, fi=3.0, fo=3.0)
    m.amb_item(S, "sfx/01_snow_wind/01", GO, STOP_P, gain=-9, fi=3.0, fo=4.0)
    m.amb_item(S, MF + "05", GO, 4600, gain=-9, fi=6.0, fo=6.0)
    m.amb_item(S, MF + "08", 4450, 6000, gain=-8, fi=7.0, fo=3.0)                            # dusk, forest hum, birds
    m.amb_item(S, CROWD + "50", 5550, 6000, gain=-28, fi=6.0, fo=3.0, lp=2500)                # village below

    # ---- the gondola 1-925: towers, the cabins that pass on the other rope, the stop
    tw = [int(f) for f, _, _ in c5.get("towers_cab", []) if f > 20] or [37, 166, 289, 409, 529, 649, 772]
    for k, f in enumerate(tw):
        pan = 0.2 * (1 if k % 2 else -1)
        m.sfx_item(S, GOND + "08", f, gain=-13, hp=140, vary=0.06, pan=pan, sync=0.3)
        m.sfx_item(S, A19 + "23", f, trim=(6.5, 4.0), peak=f, gain=-18, lp=3000, pan=pan, fi=0.5, fo=0.8)
        m.sfx_item(S, FOLEY + "10", f + 14, peak=f + 14, trim=(0.4, 1.1), gain=-24, lp=2800, pan=-pan)    # the cabin sways and creaks
    for n, f in ((9, 19), (7, 215), (6, 307), (5, 407), (4, 509), (3, 607), (2, 705), (1, 781)):
        pass_by(m, S, sc, f"S05_Cab{n}", f, GOND + "09", gain=-18, ref=0.7, lp=3000, vary=0.06)
    m.sfx_item(S, A19 + "25", aln(34.7, 922, 28.0), trim=(28.0, 9.5), gain=-12, fi=1.0, fo=1.5)   # brakes, stops
    m.sfx_item(S, R22 + "25", 922, trim=(0.0, 0.9), gain=-10, fo=0.3, sync=0.3)                   # the real latch of a ropeway cabin
    m.sfx_item(S, R20 + "06", 924, trim=(0.15, 1.2), gain=-8, fo=0.3, sync=0.3)                 # doors open 924-942
    m.sfx_item(S, GOND + "06", 925, trim=(0.0, 0.9), gain=-14, fo=0.3, sync=0.3)
    m.sfx_item(S, GOND + "06", 1040, trim=(0.0, 1.1), gain=-24, lp=5000, fo=0.3, sync=0.3)      # ... and close behind them 1040-1064
    m.sfx_item(S, GOND + "11", 1064, trim=(0.45, 1.2), peak=1064, gain=-20, lp=5000)
    m.sfx_item(S, R22 + "25", 1064, trim=(0.0, 0.7), gain=-18, rate=0.92, lp=6000, fo=0.3, sync=0.3)
    # ---- summit: wooden platform, then snow
    walk(m, S, sc, "pigeon", 945, P_SNOW, "wood", gain=-5)
    walk(m, S, sc, "capy", 963, C_SNOW, "wood", gain=-3)
    walk(m, S, sc, "pigeon", P_SNOW + 0.1, 1100, "snow", gain=-4)
    walk(m, S, sc, "capy", C_SNOW + 0.1, 1120, "snow", gain=-2)
    capy(m, S, 985, gain=-17, rate=1.0, pan=-0.1)
    pigeon(m, S, 1100, gain=-18, pan=0.3, k=1)
    # ---- the gear: board 1139, skis 1153 off the rack; laid on the snow 1193 / 1207; bindings 1207 / 1221
    for i, (tk, pt, bd) in enumerate(((1139, 1193, 1207), (1153, 1207, 1221))):
        pan = -0.2 if i == 0 else 0.2
        m.sfx_item(S, FOLEY + "01", tk, gain=-17, lp=4500, pan=pan, rate=1.0 + 0.2 * i, sync=0.3)
        m.sfx_item(S, R20 + "29", tk + 3, trim=(1.3, 0.5), gain=-22, pan=pan, fo=0.2, sync=0.2)    # sleeve
        snow_land(m, S, pt, gain=-13, pan=pan, k=6 + i, foam=False)
        m.sfx_item(S, A19 + "06", bd, peak=bd, trim=(0.4, 1.6) if i == 0 else (8.0, 1.6), gain=-11 - 2 * i, pan=pan, lp=8000)
    # they slide up to the edge (1211-1296), a pole tap, a breath of silence, GO
    for tag, a, b, ga in (("capy", 1217, 1288, -13), ("pigeon", 1231, 1298, -15)):
        g, p = follow(sc, tag, a, b, ref=1.2)
        m.sfx_item(S, R21 + "01", a, loop_to=b, gain=ga, hp=250, lp=5000, fi=0.8, fo=0.9, norm="rms", auto=g, pans=p)
    m.sfx_item(S, A19 + "07", 1290, trim=(4.9, 1.0), gain=-17, pan=0.3, sync=0.3, fo=0.2)
    m.sfx_item(S, A19 + "02", GO + 2, peak=GO + 4, trim=(0.4, 1.3), gain=-9, pan=-0.15, fi=0.05, fo=0.3)   # push off
    m.sfx_item(S, A19 + "02", GO + 10, peak=GO + 13, trim=(2.2, 1.0), gain=-12, pan=0.2, fi=0.05, fo=0.3)
    capy(m, S, GO + 26, gain=-13, rate=1.12, pan=-0.2)
    pigeon(m, S, GO + 52, gain=-16, pan=0.3, k=2)

    # ---- the descent: board / skis; level = camera distance + speed, silent in the air, slow motion pulls it down
    SLOW = (LIP, LAND - 2, 6.0)
    kc = slide_keys(sc, "capy", GO, STOP_C + 4, c5["capy"]["speed"], air=AIR_C, ref=1.3, lo=-17, dip=SLOW)
    kp = slide_keys(sc, "pigeon", GO, STOP_P + 4, c5["pigeon"]["speed"], air=AIR_P, ref=1.3, lo=-17, dip=SLOW)
    _, pc = follow(sc, "capy", GO, STOP_C + 4, width=0.55)
    _, pp = follow(sc, "pigeon", GO, STOP_P + 4, width=0.55)
    m.sfx_item(S, R21 + "01", GO, loop_to=STOP_C + 4, gain=-8, hp=220, lp=7500, fi=0.6, fo=0.4, norm="rms", xfade=1.2, auto=kc, pans=pc)
    m.sfx_item(S, R21 + "01", GO, loop_to=STOP_C + 4, rate=0.7, gain=-15, lp=900, fi=0.6, fo=0.4, norm="rms", xfade=1.2, auto=kc, pans=pc)   # weight of the board
    m.sfx_item(S, R22 + "21", GO + 8, loop_to=STOP_P + 4, trim=(68.0, 60.0), gain=-11.5, hp=350, lp=8000, fi=0.6, fo=0.4, norm="rms", xfade=1.4, auto=kp, pans=pp)
    chunks = [(0.4, 1.3), (2.2, 1.0), (3.4, 1.0), (5.1, 1.0)]
    n_carve = 0
    for hero, air in (("capy", AIR_C), ("pigeon", AIR_P)):
        last = -999
        for f, sgn, a in c5[hero]["carves"]:
            if f < GO + 40 or f - last < 50 or any(x - 12 <= f <= y + 12 for x, y in air):
                continue
            last = f
            d, pan = where(sc, hero, f)
            m.sfx_item(S, A19 + "02", f, peak=f, trim=chunks[n_carve % 4], gain=-10 + far(d, 1.3, 14, -18), pan=pan * 0.6, lp=8000 if d < 3 else 4500,
                       hp=150, vary=0.06, fi=0.05, fo=0.25)
            n_carve += 1
    pass_by(m, S, sc, "S05_NPC10", 1357, A19 + "01", gain=-15, ref=0.6, trim=(0.0, 2.2), lp=6500)
    pass_by(m, S, sc, "S05_NPC0", 2143, A19 + "01", gain=-13, ref=0.5, trim=(0.0, 2.2), lp=7000)
    pass_by(m, S, sc, "S05_NPC0", 2689, SN + "03", gain=-15, ref=0.4, trim=(0.2, 2.2), lp=6000)
    # jumps: whoosh on the take-off, thud on the landing frame
    for k, (hero, (a, b)) in enumerate((("pigeon", AIR_P[0]), ("capy", AIR_C[0]), ("capy", AIR_C[1]))):
        d, pan = where(sc, hero, b)
        g = far(d, 1.4, 10, -9)
        m.sfx_item(S, TR + "17", a, peak=a + 5, gain=-12 + g, pan=pan * 0.5)
        snow_land(m, S, b, gain=(-6 if hero == "capy" else -9) + g, pan=pan * 0.5, k=k + 3)
        if hero == "capy":
            capy(m, S, a + 5, gain=-16, rate=1.2, pan=-0.2)
        else:
            flap(m, S, a + 4, gain=-15, pan=0.2)
    # ---- the arch: the capybara flies over it (4416-4541), the pigeon through it (4451-4511)
    m.duck_window(S, LIP - 40, LIP + 50, -4, amb=True)
    m.sfx_item(S, TR + "17", LIP, peak=LIP + 4, gain=-9, rate=0.85, pan=-0.2)
    m.sfx_item(S, TR + "13", 4478, peak=4478, gain=-11, rate=0.8)                              # the flip, apex 4478
    m.sfx_item(S, TR + "14", 4478, peak=4481, gain=-15, rate=0.8, sweep=(-0.4, 0.4), lp=5000, fo=0.8)   # the pigeon slips through the tunnel
    capy(m, S, LIP + 14, gain=-14, rate=0.85, pan=-0.2)
    snow_land(m, S, AIR_P[1][1], gain=-11, pan=0.3, k=5, foam=False)
    m.sfx_item(S, FOLEY + "03", LAND, trim=(0.0, 2.5), gain=-14, fo=1.0, sync=0.3)
    snow_land(m, S, LAND, gain=-4, k=0)
    pigeon(m, S, LAND + 34, gain=-17, pan=0.3, k=1)

    # ---- the finish gate: pigeon 4795, capybara 4845
    for g, pan, ch in ((G_P, 0.3, (0.0, 4.5)), (G_C, -0.3, (5.5, 4.5))):
        m.sfx_item(S, A19 + "34", g - 20, trim=(0.0, 4.0), gain=-22, pan=-pan, lp=7000, fi=0.4, fo=1.0)
        m.sfx_item(S, CROWD + "16", g + 2, trim=ch, gain=-26, pan=pan, lp=5500, fi=0.3, fo=1.5, verb=("valley", -8))
        m.sfx_item(S, BELL + "16", g, gain=-20, pan=pan, verb=("yard", -10), sync=0.3)

    # ---- arrival: braking scrapes in the middle of the ~80 frame braking, joy hops (no hug in the picture), the gear
    for f, pan, g in ((STOP_C - 46, -0.2, -12), (STOP_P - 46, 0.25, -14)):
        m.sfx_item(S, A19 + "02", f, peak=f, trim=(3.4, 1.0), gain=g, pan=pan, lp=6000, fi=0.05, fo=0.5)
    capy(m, S, 5046, gain=-13, rate=1.2, pan=-0.2)
    flap(m, S, 5054, gain=-22, pan=0.3)                                                         # only a light flutter of the wings
    pigeon(m, S, 5076, gain=-15, pan=0.3, k=0)
    capy(m, S, 5120, gain=-13, rate=0.92, pan=-0.2, kind="happy")
    for i, f in enumerate((5152, 5216)):                                                        # bindings open, they jump off (5158 / 5222) and land in the snow 15 frames later
        pan = -0.2 + 0.4 * i
        m.sfx_item(S, A19 + "06", f, peak=f, trim=(0.4, 1.4) if i == 0 else (8.0, 1.4), gain=-18, pan=pan, lp=7000)
        snow_land(m, S, f + 21, gain=-14, pan=pan, k=2 + i, foam=False)
    flap(m, S, 5224, gain=-17, pan=0.2)
    m.sfx_item(S, A19 + "07", 5300, trim=(4.9, 1.0), gain=-22, pan=0.2, sync=0.3, fo=0.2)           # the poles are laid on the skis
    for i, f in enumerate((5320, 5328)):                                                        # ... and the gear is picked up
        m.sfx_item(S, FOLEY + "01", f, gain=-23, pan=-0.2 + 0.4 * i, lp=3500, rate=1.1, sync=0.3)
        m.sfx_item(S, R20 + "29", f + 2, trim=(3.0, 0.8), gain=-24, pan=-0.2 + 0.4 * i, lp=6000, fo=0.2)
    snow_land(m, S, 5350, gain=-15, pan=-0.2, k=6, foam=False)                                  # the board stands upright on its tail (5352) ...
    m.sfx_item(S, A19 + "07", 5358, trim=(4.9, 1.0), gain=-23, pan=0.2, rate=0.9, sync=0.3, fo=0.2)   # ... the skis and poles clack together (5360)
    walk(m, S, sc, "capy", 5440, 5745, "crunch", gain=3)                                        # the walk into the village
    walk(m, S, sc, "pigeon", 5440, 5745, "crunch", gain=0)
    m.sfx_item(S, BELL + "28", 5470, gain=-23, lp=5000, trim=(0.0, 14.0), fo=3.0, verb=("valley", -7))   # distant church bell
    m.sfx_item(S, BELL + "10", 5965, gain=-22, verb=("hall", -8))


# ====================================================================================== scene 6
def scene6(m, cues):
    S = 6
    sc = "06_Market_Cafe"
    m.music_item(S, "music/06_market_cafe/07", at=1, to=690, fi=3.0, fo=6.0, lufs=-20, gain=-1)
    m.music_item(S, "songs/Free/FREE_10", at=544, to=1990, src_in=155.1, fi=5.0, fo=1.2, lufs=-20, gain=1.0,
                 auto=[(544, -2), (1000, 0), (1500, 1.0), (1826, 2.5), (1862, 3), (1900, 10), (1940, 12), (1990, 15)])     # the coda of the recording is very soft:
    #                                                                                 lifted, so the music carries the last fireworks to the end

    m.amb_item(S, "ambience/04_market_cafe/08", 1, 1100, gain=-6, fi=2.0, fo=5.0, lp=7500)
    m.amb_item(S, "ambience/04_market_cafe/05", 1, 700, gain=-11, fi=2.0, fo=5.0, hp=200, lp=5000)
    m.amb_item(S, "ambience/04_market_cafe/06", 91, 480, gain=-17, fi=3.0, fo=4.0, lp=4500, pan=-0.4)
    m.amb_item(S, "ambience/05_fireplace/04", 481, 1990, gain=-21, fi=4.0, fo=2.0, lp=6000)
    m.amb_item(S, "ambience/04_market_cafe/07", 481, 1650, gain=-14, fi=5.0, fo=6.0, lp=3500)
    m.amb_item(S, "ambience/04_market_cafe/05", 1000, 1900, gain=-15, fi=6.0, fo=4.0, lp=3000, pan=-0.3)
    m.amb_item(S, MF + "07", 600, 1990, gain=-15, fi=5.0, fo=2.0, lp=3500)
    m.sfx_item(S, BELL + "22", 200, gain=-22, lp=5000, verb=("yard", -9))

    C_WOOD, P_WOOD = 436, 446                                    # first wooden step of the veranda
    # ---- the market: snow, then the wooden steps and the boards of the veranda
    walk(m, S, sc, "capy", 91, C_WOOD, "crunch", gain=-3)
    walk(m, S, sc, "pigeon", 91, P_WOOD, "snow", gain=-6)
    walk(m, S, sc, "capy", C_WOOD + 0.1, 598, "wood", gain=3)
    walk(m, S, sc, "pigeon", P_WOOD + 0.1, 598, "wood", gain=6)
    m.sfx_item(S, R20 + "27", C_WOOD + 8, trim=(2.0, 3.0), gain=-23, fi=0.3, fo=0.8, lp=3500)            # the old boards creak
    m.sfx_item(S, "sfx/10_cafe_kitchen/12", 331, loop_to=480, gain=-25, fi=1.0, fo=1.5, lp=6000, pan=-0.6, norm="rms")
    capy(m, S, 160, gain=-19, rate=1.0, pan=-0.25)
    pigeon(m, S, 262, gain=-20, pan=0.3, k=2)
    # onto the chairs: capybara seated 617, pigeon 620
    m.sfx_item(S, FOLEY + "12", 618, peak=618, gain=-16, lp=3500, pan=-0.2)
    m.sfx_item(S, FOLEY + "10", 619, peak=621, trim=(0.4, 1.1), gain=-18, lp=4500, pan=-0.2)
    flap(m, S, 604, gain=-18, pan=0.2)
    m.sfx_item(S, FOLEY + "12", 620.5, peak=620.5, gain=-21, rate=1.25, lp=4500, pan=0.2)
    # ---- the mugs are full and steaming: only the warm room, a purr (no pouring, no stirring in the picture)
    m.amb_item(S, "sfx/06_water_onsen/08", 690, 1010, gain=-24, fi=3.0, fo=3.0, lp=5000, pan=0.3)   # hiss of steam
    m.sfx_item(S, "sfx/10_cafe_kitchen/08", 660, gain=-25, lp=5000, pan=0.5, sync=0.3)              # crockery at a table further away
    capy(m, S, 930, gain=-17, rate=0.95, pan=-0.2, kind="happy")

    rng = np.random.default_rng(66)
    byf = fireworks(m, S, sc)
    big, last = [], -999
    for f, _ in byf:
        if sum(1 for g, _ in byf if f <= g <= f + 30) >= 2 and f - last > 120 and f < 1800:
            big.append(f)
            last = f
    aah = [(R21 + "04", (5.3, 1.8), -22), (A19 + "26", (6.0, 2.4), -23), (R21 + "06", (0.0, 1.3), -25), (R21 + "04", (12.6, 2.4), -22),
           (A19 + "26", (14.5, 2.0), -23), (R21 + "05", (0.5, 1.9), -25)]
    for i, f in enumerate(big[:6]):
        sp, tr, g = aah[i % len(aah)]
        m.sfx_item(S, sp, f + 12, trim=tr, gain=g + 4, pan=float(rng.uniform(-0.5, 0.5)), lp=6500, fi=0.05, fo=0.7, verb=("valley", -10))
        if i % 2:
            m.sfx_item(S, CROWD + "24", f + 44, trim=(0.0, 3.5), gain=-24, pan=float(rng.uniform(-0.5, 0.5)), lp=6000, fi=0.3, fo=1.2)      # ... and claps
    # ---- the greeting 1830: a held breath, then bells + crowd
    gr = _evs(cues, sc, "crowd_aah")[0][0]
    m.duck_window(S, gr - 24, gr - 3, -5, amb=True)
    m.sfx_item(S, BELL + "13", gr, gain=-9, sync=0.3)
    m.sfx_item(S, BELL + "12", gr, gain=-10, sync=0.3)
    m.sfx_item(S, BELL + "32", gr + 3, gain=-15, verb=("hall", -9))
    m.sfx_item(S, CROWD + "22", gr + 4, gain=-11, fi=0.1, fo=1.2)
    m.sfx_item(S, CROWD + "11", 1910, gain=-17, fi=0.2, fo=1.0, lp=8000, pan=-0.25)              # the terrace cheers at the second and third salvo
    capy(m, S, gr + 24, gain=-13, rate=1.05, pan=-0.2)
    flap(m, S, gr + 30, gain=-15, pan=0.3)
    pigeon(m, S, gr + 52, gain=-14, pan=0.3, k=1)
    fn = _evs(cues, sc, "final_note")[0][0]
    m.sfx_item(S, BELL + "11", fn, gain=-14, verb=("hall", -8), sync=0.3)
    m.sfx_item(S, BELL + "10", fn + 60, gain=-17, verb=("hall", -7), fo=1.5)


# ====================================================================================== fireworks of scene 6
def fireworks(m, S, sc):
    """Every one of the 97 shells of the show (core/firework_show.json, made by tools/firework_show.py) is built like a real one:
    mortar thump on the launch (burst - 26 frames) -> hiss or whistle of the climb -> bang on the burst -> deep boom under it -> crackle / glitter of
    its kind.  Pan = the rocket in the picture, level = its distance + the intensity of the show; dense salvos share the headroom, so they get
    fuller, not just louder.  Returns [(frame, index)] sorted by frame."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "firework_show.json"), encoding="utf-8") as fh:
        show = sorted(json.load(fh), key=lambda e: (e["f"], e["i"]))
    rng = np.random.default_rng(5)
    OLD = "sfx/12_fireworks/"
    #        (file, trim, rate): clean single bangs
    BANG = {"peony": [(R24 + "01", (0.0, 4.5), 1.0), (R24 + "06", (1.10, 1.25), 1.0), (OLD + "05", (0.255, 0.85), 0.9), (R24 + "13", (4.75, 1.3), 1.0)],
            "chrysanthemum": [(R24 + "02", (0.0, 2.0), 0.95), (R24 + "03", (0.0, 1.0), 0.9), (R24 + "01", (0.0, 4.0), 1.12), (OLD + "03", (0.035, 1.8), 1.0)],
            "willow": [(R24 + "01", (0.0, 5.5), 0.82), (R24 + "06", (1.10, 1.25), 0.84), (R24 + "13", (9.33, 1.5), 0.92)],
            "crackle": [(R24 + "02", (0.0, 2.0), 1.05), (R24 + "05", (1.82, 1.4), 1.0), (R24 + "03", (0.0, 1.0), 1.0)]}
    EVEN = {R24 + "03": 4.0, R24 + "06": 2.0, R24 + "05": 2.0, OLD + "03": -5.0, OLD + "05": -2.0}      # the same loudness for every bang
    CRACK = [(R24 + "11", (0.2, 1.4)), (R24 + "10", (1.2, 1.4)), (OLD + "07", (2.95, 1.6)), (R24 + "12", (38.0, 2.6)), (OLD + "09", (1.75, 1.6))]
    CLIMB = [(R24 + "09", (0.15, 1.05), -8, None), (R24 + "06", (0.0, 1.10), -14, 9000), (R24 + "09", (3.52, 1.0), -8, None),
             (OLD + "02", (0.0, 1.1), -15, 8000), (R24 + "09", (0.15, 1.05), -9, None)]
    nk = {k: 0 for k in BANG}
    last_boom, nc, nw = -99, 0, 0
    for j, e in enumerate(show):
        f, kind, I = e["f"], e["kind"], e["I"]
        name = f"FW_{e['i']}_Rocket"
        pan = where(sc, name, f)[1] * 0.85 if name in GEO[sc] else float(rng.uniform(-0.6, 0.6))
        dens = sum(1 for q in show if abs(q["f"] - f) <= 12)
        g = -2.0 + 2.0 * I + (1.0 if e["big"] else 0.0) - 9.0 * math.log10(-e["c"][1] / 11.5) - 6.5 * math.log10(dens) + float(rng.uniform(-1.0, 1.0))
        g += 3.5 if 1650 <= f <= 1800 or f == 1251 else 0.0             # the build-up to the greeting: the music is at its loudest here
        # launch + climb.  In the salvos every second shell is enough: more hiss would only be noise
        if dens <= 6 or j % 2 == 0:
            m.sfx_item(S, R24 + "05", f - 26, trim=(0.0, 0.45), gain=g - 7, lp=1100, rate=float(rng.uniform(0.8, 1.0)), pan=pan * 0.6, fo=0.2, sync=0.3, verb=("valley", -12))
            sp, tr, dg, lp = CLIMB[nw % len(CLIMB)]
            nw += 1
            m.sfx_item(S, sp, f - 26, ends=f + 1, trim=tr, gain=g + dg, lp=lp, hp=250, rate=float(rng.uniform(0.95, 1.08)), sweep=(pan * 0.6, pan), fi=0.03, fo=0.12)
        # the bang on the frame of the flash (+1)
        pool = BANG[kind]
        sp, tr, r = pool[nk[kind] % len(pool)]
        nk[kind] += 1
        m.sfx_item(S, sp, f + 1, trim=tr, gain=g + EVEN.get(sp, 0.0), rate=r, vary=0.05, pan=pan, lp=float(rng.uniform(10000, 15000)), fo=min(0.9, tr[1] * 0.5), sync=0.3, verb=("valley", -15))
        # the boom you feel in the chest: one per volley
        if f - last_boom >= 5:
            m.sfx_item(S, R24 + "04", f + 1, trim=((0.33, 0.9), (2.57, 0.9))[j % 2], gain=g + 6.5 * math.log10(dens) - 3.0 - (3.0 if dens > 6 else 0.0), hp=32, lp=170,
                       rate=float(rng.uniform(0.9, 1.15)), fo=0.35, sync=0.3)
            last_boom = f
        # what the sparks do
        if kind == "crackle" or (kind == "willow" and j % 2 == 0):
            sp, tr = CRACK[nc % len(CRACK)]
            nc += 1
            m.sfx_item(S, sp, f + (9 if kind == "crackle" else 18), trim=tr, gain=g - (7 if kind == "crackle" else 13), hp=700, lp=12000, pan=pan, vary=0.06, fi=0.08, fo=0.7)
    # the sky is full: a real, very deep finale under the last volleys (its densest seconds lie under the greeting), a second one from the salvo of 1905
    m.sfx_item(S, R24 + "07", 1758, trim=(14.6, 9.8), gain=-13, fi=1.5, fo=0.4, hp=35, lp=6000)
    m.sfx_item(S, R24 + "08", 1900, trim=(12.0, 3.9), gain=-15, fi=0.6, fo=0.4, hp=60, lp=7000)
    return [(e["f"], e["i"]) for e in show]


# ====================================================================================== the world layer (2026-12-28)
# Things that are in the picture (or just outside it) and had no sound.  Rules against mud: every detail is short and has its own place (pan) and
# band (hp / lp); beds are cut below ~150 Hz; two details never start together; the faders (`ride`) lift the world, the music is carved around it.
def world1(m, cues):
    S, sc = 1, "01_China_Street"
    m.ride("amb", S, [(1, -1.5), (2160, -1.5)])
    m.ride("sfx", S, [(1, 2.5), (1640, 2.5), (1720, 1.0), (2160, 1.0)])
    m.ride("music", S, [(1, -1.0), (1250, -0.5), (2160, -0.5)])
    m.amb_item(S, R20 + "32", 1, 2160, gain=-19, fi=2.0, fo=2.0, hp=2500, lp=10000)                # snowflakes, a very fine hiss
    for f, k, g, pan in ((215, "21", -19, -0.55), (598, "22", -21, 0.45), (1118, "22", -19, 0.55), (1392, "21", -23, -0.3)):     # shop doors along the pavement
        m.sfx_item(S, "sfx/05_doors/" + k, f, gain=g, pan=pan, lp=6500, sync=0.3, verb=("yard", -11))
    for f, tr, k, g, pan in ((172, (0.0, 2.2), "31", -25, -0.5), (700, (0.0, 2.5), "21", -25, 0.5), (1262, None, "36", -25, 0.4)):    # pairs at the shop windows
        m.sfx_item(S, CROWD + k, f, trim=tr, gain=g, lp=3800, hp=200, pan=pan, fi=0.05, fo=0.4, verb=("yard", -10))
    for f, pan in ((282, -0.4), (660, 0.4), (912, 0.5), (1335, -0.45), (1620, -0.35)):               # lanterns on the ropes creak in the wind
        m.sfx_item(S, FOLEY + "10", f, trim=(0.4, 1.1), gain=-24, lp=3500, hp=250, pan=pan, vary=0.12, fi=0.05, fo=0.3)
    flap(m, S, 292, gain=-20, pan=0.3, lp=7000)                                                    # the first birds of the flock (closest 279-311)
    m.sfx_item(S, "sfx/04_vehicles/01", 1204, gain=-24, lp=1900, pan=0.5, verb=("valley", -8))    # a horn some streets away
    pass_by(m, S, sc, "S01_Beijing_Taxi_Root", 1727, "sfx/03_city_transport/02", gain=-10, rate=0.9, hp=80, lp=7000)      # the taxi rolls right past the lens
    capy(m, S, 1136, gain=-21, rate=1.1, pan=0.35, kind="snort")
    pigeon(m, S, 1642, gain=-16, pan=0.25, k=2)                                                   # the portrait of both (1621-1672)
    capy(m, S, 1658, gain=-16, pan=-0.3, kind="happy")
    m.sfx_item(S, R20 + "30", 1573, trim=(1.5, 1.4), gain=-22, hp=400, lp=7000, pan=0.25, fi=0.1, fo=0.4)       # feathers


def world2(m, cues):
    S, sc = 2, "02_Onsen_Courtyard"
    m.ride("amb", S, [(1, 0.0), (400, 1.0), (2800, 1.0), (3300, 0.5), (3600, -0.5)])
    m.ride("sfx", S, [(1, 1.0), (240, 3.0), (2500, 3.0), (2640, 1.0), (2900, 1.0), (3150, 3.0), (3600, 2.0)])
    m.ride("music", S, [(1, -1.5), (3300, -1.5), (3600, -0.5)])
    m.amb_item(S, R20 + "32", 100, 3480, gain=-19, fi=4.0, fo=4.0, hp=2500, lp=10000, pan=-0.1)
    m.amb_item(S, A19 + "11", 561, 890, gain=-13, fi=2.5, fo=2.0, hp=300, lp=4000, pan=0.1)        # the small talk of twenty bathers
    m.amb_item(S, A19 + "11", 3395, 3500, gain=-13, fi=1.0, fo=1.5, hp=300, lp=4000, pan=0.3)
    capy(m, S, 398, gain=-20, rate=1.05, pan=-0.2, kind="call")                                  # the first look into the yard
    pigeon(m, S, 430, gain=-19, pan=0.15, k=0)
    m.sfx_item(S, "sfx/06_water_onsen/09", 578, gain=-17, pan=0.35, lp=6000, sync=0.3, fo=0.5)      # a paddle in the pool
    for f, k, g, pan in ((612, "11", -17, 0.3), (640, "01", -18, -0.4), (683, "10", -20, -0.1), (724, "11", -18, -0.45), (782, "11", -15, 0.45), (822, "01", -14, -0.35),
                         (1332, "11", -15, -0.3), (1350, "01", -16, 0.35), (1398, "10", -18, 0.1), (1448, "11", -15, 0.4), (1512, "01", -15, 0.3), (1540, "11", -16, -0.4),
                         (3420, "11", -15, 0.5), (3448, "01", -15, 0.2), (3470, "11", -16, 0.6)):
        m.sfx_item(S, "sfx/06_water_onsen/" + k, f, gain=g, pan=pan, vary=0.15, hp=120, lp=6500, fo=0.3, sync=0.3)
    for f, k, g, r, pan in ((592, "happy", -21, 0.95, 0.3), (716, "snort", -21, 0.9, -0.4), (760, "happy", -17, 0.9, -0.3), (808, "snort", -16, 0.85, 0.35), (838, "happy", -19, 1.0, 0.1),
                            (1414, "happy", -17, 1.0, 0.3), (1500, "happy", -18, 0.85, 0.35), (1546, "snort", -18, 0.95, -0.2)):
        capy(m, S, f, gain=g, rate=r, pan=pan, kind=k)
    m.sfx_item(S, "sfx/18_missing_for_film/05", 770, gain=-19, lp=4500, pan=0.3, sync=0.3)          # the camera glides over the planks of the veranda
    m.sfx_item(S, "sfx/18_missing_for_film/06", 834, gain=-21, lp=4500, pan=-0.2, sync=0.3)
    flap(m, S, 861, gain=-18, pan=0.5)
    pigeon(m, S, 924, gain=-17, pan=0.2, k=1)
    capy(m, S, 978, gain=-18, rate=1.05, pan=0.1, kind="call")
    capy(m, S, 1096, gain=-15, rate=0.8, pan=0.15, kind="happy")                                 # the big one answers, deep
    m.sfx_item(S, A19 + "13", 1236, trim=(0.0, 3.0), gain=-19, pan=0.45, fo=1.0, hp=800, verb=("yard", -10))     # furin over the gate
    m.sfx_item(S, A19 + "13", 1604, trim=(0.0, 3.0), gain=-17, pan=-0.35, fo=1.0, hp=800, verb=("yard", -10))    # ... and under the eaves right at the lens
    m.sfx_item(S, FOLEY + "10", 1575, trim=(0.4, 1.1), gain=-20, lp=4000, hp=250, pan=0.3, fi=0.05, fo=0.3)          # a lantern sways past
    m.sfx_item(S, FOLEY + "10", 1652, trim=(0.4, 1.1), gain=-21, rate=1.15, lp=4000, hp=250, pan=-0.3, fi=0.05, fo=0.3)
    for f, t, pan in ((1716, 25.45, 0.45), (1884, 24.6, -0.45), (2076, 26.0, 0.2)):                   # snow slides from a roof / the big pine
        m.sfx_item(S, A19 + "30", f, trim=(t, 1.8), gain=-13, pan=pan, hp=90, lp=7000, fi=0.1, fo=0.7, sync=0.4, verb=("yard", -12))
    m.sfx_item(S, MF + "07", 1801, loop_to=2000, gain=-21, norm="rms", hp=200, lp=3500, fi=2.5, fo=3.0, pans=[(1801, -0.5), (2000, 0.5)])   # the breeze over the roofs
    capy(m, S, 2062, gain=-16, rate=0.82, pan=0.0, kind="happy")                                # the big capybara under the bonsai
    capy(m, S, 2196, gain=-13, rate=0.8, pan=0.1, kind="snort")                                 # it sniffs at the lens
    m.sfx_item(S, R20 + "30", 2224, peak=2226, trim=(1.5, 3.0), gain=-13, hp=150, lp=6500, pan=0.35, fi=0.3, fo=0.7)       # its fur fills the picture
    capy(m, S, 2372, gain=-16, rate=0.85, pan=-0.35, kind="happy")
    capy(m, S, 2398, gain=-17, rate=1.15, pan=0.05, kind="call")
    capy(m, S, 2446, gain=-18, rate=0.95, pan=-0.2, kind="snort")
    m.sfx_item(S, "sfx/07_camera/06", 2412, gain=-17, pan=0.15, sync=0.3)                         # the lens focuses
    pigeon(m, S, 2602, gain=-18, pan=-0.1, k=2)
    capy(m, S, 2626, gain=-18, rate=1.1, pan=0.15, kind="snort")
    m.sfx_item(S, "sfx/07_camera/11", 2884, gain=-15, sync=0.3)                                   # the picture comes out of the camera
    capy(m, S, 3172, gain=-16, rate=1.0, pan=0.3, kind="happy")
    pigeon(m, S, 3206, gain=-15, pan=0.3, k=0)
    capy(m, S, 3262, gain=-19, rate=0.82, pan=-0.45, kind="happy")
    flap(m, S, 3318, gain=-19, pan=0.1)


def world3(m, cues):
    S, sc = 3, "03_CableCar"
    m.ride("amb", S, [(1, -1.5), (300, 0.0), (2150, 0.5), (2400, -1.0)])
    m.ride("sfx", S, [(1, 2.0), (420, 3.0), (2200, 3.0), (2400, 0.0)])
    m.ride("music", S, [(1, -1.5), (2400, -1.5)])
    m.amb_item(S, CROWD + "32", 60, 700, gain=-19, fi=3.0, fo=4.0, hp=250, lp=3500, pan=-0.35)       # the people around the base station
    g, p = follow(sc, "S03_Groomer", 1, 1000, ref=2.5, lo=-16)
    m.sfx_item(S, A19 + "20", 400, loop_to=1000, gain=-19, norm="rms", fi=3.0, fo=5.0, hp=70, lp=1400, auto=g, pans=p)      # the groomer has an engine, not only a rumble
    for n, f in (("board2", 703), ("ski9", 1073), ("sled6_Sled", 1101), ("board12", 1225), ("ski13", 1383), ("board18", 1449), ("sled22_Sled", 1699), ("board28", 1997), ("ski31", 2139)):
        k = f % 3
        pass_by(m, S, sc, "S03_" + n, f, (A19 + "02", SN + "03", A19 + "01")[k], gain=-12, ref=0.6, trim=((0.15, 1.1), (0.2, 2.2), (0.0, 2.2))[k], lp=5500, hp=200, vary=0.1)
    for f, pan, t in ((806, 0.4, 0.0), (1150, 0.35, 0.0), (1538, -0.45, 1.0), (1878, 0.4, 0.0), (2052, -0.3, 1.0)):            # children on the slope below
        m.sfx_item(S, CROWD + "49", f, trim=(t, 2.6), gain=-22, hp=250, lp=4200, pan=pan, fi=0.05, fo=0.5, verb=("valley", -7))
    m.sfx_item(S, CROWD + "02", 1163, gain=-21, lp=6000, pan=0.4, sync=0.3)                       # the child with the sled at the gingerbread house
    m.sfx_item(S, BELL + "02", 1130, loop_to=1300, gain=-27, norm="rms", fi=1.5, fo=2.0, hp=1500, lp=8000, pan=-0.3)          # its little bells
    m.sfx_item(S, BELL + "32", 1206, gain=-24, pan=-0.2, hp=1200, verb=("yard", -10))
    for k, f in enumerate((452, 548, 642, 1412, 1476, 1538, 1604, 1668, 1762, 1846, 1938, 2062)):        # the hanging chair: joints and wood
        spec, tr = ((FOLEY + "10", (0.4, 1.1)), (R23 + "06", (0.0, 0.7)), (R23 + "12", (0.0, 0.5)))[k % 3]
        m.sfx_item(S, spec, f, trim=tr, gain=-17 if f > 1380 and f < 1700 else -20, rate=(0.8, 0.7, 0.75)[k % 3], vary=0.1, hp=200, lp=4500, pan=0.12 * (1 if k % 2 else -1), fi=0.02, fo=0.2)
    for f, t, pan in ((905, 25.45, 0.5), (1335, 24.6, -0.5), (1790, 26.0, 0.5)):                     # a branch drops its snow
        m.sfx_item(S, A19 + "30", f, trim=(t, 1.8), gain=-15, pan=pan, hp=90, lp=6500, fi=0.1, fo=0.7, sync=0.4)
    # the long portrait on the chair (1381-1700): they talk about the view
    capy(m, S, 1404, gain=-15, rate=1.0, pan=-0.2, kind="call")
    pigeon(m, S, 1456, gain=-15, pan=0.2, k=1)
    capy(m, S, 1552, gain=-16, rate=0.95, pan=-0.2, kind="happy")
    pigeon(m, S, 1630, gain=-16, pan=0.2, k=0)
    capy(m, S, 560, gain=-19, rate=1.05, pan=0.1, kind="snort")
    pigeon(m, S, 1826, gain=-19, pan=0.05, k=2)
    m.sfx_item(S, BIRD + "24", 1492, gain=-25, hp=300, lp=2600, pan=-0.4, verb=("valley", -5))      # a dog in the village
    m.sfx_item(S, BIRD + "07", 2016, trim=(0.0, 3.0), gain=-24, lp=5000, pan=0.4, fo=0.8, verb=("valley", -7))      # a raven over the slope
    flap(m, S, 2342, gain=-20, pan=0.3)                                                           # the flock under the camera
    m.sfx_item(S, "sfx/01_snow_wind/04", 2010, center=2030, gain=-17, hp=120, lp=4000, fi=0.6, fo=0.8)          # the camera is up in the wind now
    m.sfx_item(S, R21 + "08", 2110, trim=(23.8, 9.0), gain=-15, hp=120, lp=5000, fi=1.5, fo=3.0, pan=-0.4)        # the wheels of the top station


def world4(m, cues):
    S, sc = 4, "04_Sledding"
    m.ride("amb", S, [(1, 0.0), (700, 1.0), (2050, 1.5), (2560, 1.5), (2700, 0.5), (2880, -0.5)])
    m.ride("sfx", S, [(1, 2.0), (700, 1.5), (2000, 1.5), (2110, 1.0), (2880, 1.5)])
    m.ride("music", S, [(1, -1.5), (2050, -1.0), (2095, -3.0), (2200, -3.0), (2260, -1.0), (2880, -1.0)])        # a little room for the laugh
    m.amb_item(S, BELL + "02", 90, 600, gain=-21, fi=3.0, fo=3.0, hp=1500, lp=7000, pan=0.25)        # little bells of the sled shop
    m.sfx_item(S, CROWD + "49", 128, trim=(0.0, 2.4), gain=-23, hp=250, lp=4500, pan=0.45, fo=0.5, verb=("valley", -8))
    m.sfx_item(S, "sfx/05_doors/22", 268, gain=-20, pan=0.4, lp=6500, sync=0.3)
    flap(m, S, 252, gain=-17, pan=0.2)
    capy(m, S, 318, gain=-17, rate=1.05, pan=0.1, kind="call")
    pigeon(m, S, 398, gain=-17, pan=-0.2, k=0)
    pigeon(m, S, 520, gain=-17, pan=0.25, k=2)
    capy(m, S, 676, gain=-15, rate=1.15, pan=0.2, kind="call")                                   # hurry up!
    # the wooden body works on the bumps
    rng = np.random.default_rng(44)
    f, k = 770, 0
    while f < 2010:
        if not any(a - 14 <= f <= b + 14 for a, b in ((1072, 1098), (1381, 1415), (1600, 1690))):
            d, pan = where(sc, "S04_Hero_Sled", f)
            spec, tr, r = ((R23 + "06", (0.0, 0.7), 0.7), (FOLEY + "10", (0.5, 0.7), 1.1), (R23 + "12", (0.0, 0.5), 0.8), (FOLEY + "01", (0.0, 0.3), 0.8))[k % 4]
            m.sfx_item(S, spec, f, trim=tr, gain=-17 + far(d, 0.8, 12, -12) - (4 if k % 4 == 3 else 0), rate=r, vary=0.12, hp=180, lp=4200, pan=pan * 0.5, fi=0.01, fo=0.15)
            k += 1
        f += int(rng.integers(38, 74))
    for fr, who, g in ((846, "p", -16), (934, "c", -15), (1078, "c", -14), (1210, "p", -18), (1388, "p", -15), (1398, "c", -15), (1530, "c", -17), (1770, "p", -17), (1900, "c", -18)):
        if who == "c":
            capy(m, S, fr, gain=g, rate=1.15, pan=-0.15, kind="call" if fr in (1078, 1398) else "happy")
        else:
            pigeon(m, S, fr, gain=g, pan=0.2, k=fr % 3)
    for a in (1080, 1392):                                                                       # wings out in the air
        flap(m, S, a, gain=-18, pan=0.15)
    m.sfx_item(S, A19 + "34", 868, trim=(0.0, 3.0), gain=-23, hp=250, lp=7000, pan=0.5, fi=0.3, fo=1.0)               # flags along the run
    for fr, t, pan in ((1476, 25.45, 0.5), (1824, 24.6, -0.5), (1968, 26.0, 0.5)):
        m.sfx_item(S, A19 + "30", fr, trim=(t, 1.8), gain=-14, pan=pan, hp=90, lp=6500, fi=0.1, fo=0.7, sync=0.4)
    flap(m, S, 1894, gain=-21, pan=0.3)
    m.amb_item(S, A19 + "24", 1840, 2330, gain=-20, fi=5.0, fo=2.0, hp=120, lp=2200, pan=0.25)        # the station comes closer
    pass_by(m, S, sc, "S04_Cab1", 2061, GOND + "09", gain=-9, ref=2.0, lp=3500)                      # the blue cabin leaves it
    capy(m, S, 2424, gain=-18, rate=1.0, pan=0.1, kind="call")
    # inside the cabin: the same ride goes on in scene 5
    m.amb_item(S, R21 + "07", 2545, 2952, gain=-9, fi=2.5, fo=3.0, hp=80, lp=3000)
    m.sfx_item(S, A19 + "23", 2758, trim=(6.5, 4.0), peak=2758, gain=-13, hp=100, lp=4000, pan=0.3, fi=0.5, fo=0.8)      # the tower next to the window
    m.sfx_item(S, GOND + "08", 2758, gain=-16, hp=140, sync=0.3, pan=0.3)
    for fr, pan in ((2584, -0.2), (2668, 0.25), (2722, -0.2), (2796, 0.2)):
        m.sfx_item(S, FOLEY + "10", fr, trim=(0.4, 1.1), gain=-20, rate=0.9, vary=0.1, hp=200, lp=3800, pan=pan, fi=0.04, fo=0.3, verb=("cabin", -10))
    capy(m, S, 2650, gain=-16, rate=0.95, pan=-0.2, kind="happy")
    pigeon(m, S, 2700, gain=-16, pan=0.2, k=1)


def world5(m, cues):
    S, sc = 5, "05_SkiDescent"
    m.ride("amb", S, [(1, -0.5), (1290, -0.5), (1330, 4.5), (4350, 5.0), (4390, 2.5), (4545, 2.5), (4600, 5.0), (4830, 5.5), (5400, 5.0), (6000, 3.5)])
    m.ride("sfx", S, [(1, 1.0), (1300, 1.0), (1400, 2.0), (4900, 2.5), (6000, 2.5)])
    m.ride("music", S, [(1, 0.0), (1306, -1.0), (1700, -1.5), (4800, -1.5), (5000, -1.0), (6000, 0.0)])
    # ---- the cabin: two passengers with a lot to look at (the portrait 561-780)
    capy(m, S, 128, gain=-22, rate=1.0, pan=-0.1, kind="happy")
    capy(m, S, 246, gain=-18, rate=1.0, pan=-0.25, kind="call")
    pigeon(m, S, 318, gain=-18, pan=0.2, k=0)
    capy(m, S, 592, gain=-14, rate=0.95, pan=-0.35, kind="snort")
    pigeon(m, S, 634, gain=-14, pan=0.25, k=1)
    capy(m, S, 690, gain=-15, rate=1.0, pan=-0.35, kind="happy")
    m.sfx_item(S, R20 + "30", 664, trim=(1.5, 1.4), gain=-20, hp=400, lp=7000, pan=0.25, fi=0.1, fo=0.4)
    pigeon(m, S, 746, gain=-16, pan=0.25, k=2)
    for f, pan in ((92, 0.3), (238, -0.3), (352, 0.2), (474, -0.2), (588, 0.3), (716, -0.3), (846, 0.15)):
        m.sfx_item(S, FOLEY + "10", f, trim=(0.4, 1.1), gain=-20, rate=0.88, vary=0.1, hp=200, lp=3800, pan=pan, fi=0.04, fo=0.3, verb=("cabin", -10))
    # ---- the summit: the big START banner and the flags beat in the wind
    for f, k, t, g, pan in ((834, "34", (0.0, 4.0), -20, 0.5), (1006, "34", (0.0, 4.5), -18, 0.3), (1132, "35", (2.0, 5.0), -18, -0.3), (1246, "35", (7.0, 3.0), -17, 0.1)):
        m.sfx_item(S, A19 + k, f, trim=t, gain=g, pan=pan, hp=150, lp=7500, fi=0.5, fo=1.2)
    capy(m, S, 1172, gain=-17, rate=1.05, pan=0.2, kind="call")
    pigeon(m, S, 1262, gain=-17, pan=0.0, k=0)
    # ---- the descent: they shout to each other, the snow flies, the world rushes by
    for f, who, g in ((1590, "c", -17), (1742, "p", -15), (1838, "p", -18), (1968, "c", -17), (2070, "p", -16), (2296, "c", -18), (2440, "p", -15), (2560, "p", -17), (2806, "c", -16),
                      (3010, "c", -17), (3350, "c", -17), (3560, "p", -16), (3716, "p", -17), (3840, "c", -19), (4036, "p", -16), (4170, "c", -16), (4352, "c", -17), (4700, "p", -16), (4782, "p", -15)):
        if who == "c":
            capy(m, S, f, gain=g, rate=1.1, pan=-0.2, kind="call" if f % 4 else "happy")
        else:
            pigeon(m, S, f, gain=g, pan=0.2, k=f % 3)
    AIR = ((2640, 2725), (3060, 3125), (4380, 4560))
    last, n = -99, 0
    for hero in ("capy", "pigeon"):
        for f, sgn, a in cues[sc][hero]["carves"]:                                                 # the spray that every turn throws
            d, pan = where(sc, hero, f)
            if f < 1380 or f > 4960 or d > 4.5 or abs(f - last) < 40 or any(x <= f <= y for x, y in AIR):
                continue
            last = f
            m.sfx_item(S, (TR + "18", TR + "22", TR + "01")[n % 3], f, peak=f + 2, gain=-18 + far(d, 1.3, 12, -9), hp=700, lp=6500, vary=0.1, sweep=(pan * 0.5 - 0.25 * sgn, pan * 0.5 + 0.25 * sgn), fi=0.04, fo=0.2)
            n += 1
    for f, pan in ((1420, 0.6), (2255, 0.5), (3470, -0.4), (3985, -0.6), (4655, 0.5)):                  # a gust past the orange fences
        m.sfx_item(S, "sfx/01_snow_wind/04", f, peak=f, gain=-15, hp=150, lp=4500, pan=pan, vary=0.1, fi=0.4, fo=0.6)
    m.amb_item(S, A19 + "22", 1850, 2240, gain=-19, fi=4.0, fo=4.0, hp=150, lp=3500, pan=-0.4)          # the ropeway above the run
    for f, t, pan in ((2470, 25.45, 0.5), (2760, 24.6, -0.5), (3390, 26.0, 0.4)):                      # snow falls from the firs
        m.sfx_item(S, A19 + "30", f, trim=(t, 1.8), gain=-14, pan=pan, hp=90, lp=6500, fi=0.1, fo=0.7, sync=0.4)
    m.sfx_item(S, BIRD + "06", 3172, gain=-24, lp=7000, pan=0.5, sync=0.3, verb=("valley", -4))        # a hawk circles over the valley
    m.sfx_item(S, TR + "17", 4743, peak=4744, gain=-12, hp=100, pans=[(4735, -0.3), (4752, 0.4)])       # the camera dives through the finish banner
    m.sfx_item(S, A19 + "35", 4744, trim=(2.0, 1.6), gain=-15, hp=150, lp=7000, pan=0.3, fi=0.03, fo=0.7)
    # ---- the finish and the people around it
    m.amb_item(S, CROWD + "50", 4840, 5560, gain=-20, fi=4.0, fo=4.0, hp=250, lp=3500, pan=-0.25)
    for g, pan in ((4795, 0.35), (4845, -0.35)):
        m.sfx_item(S, CROWD + "45", g + 26, trim=(0.0, 4.0), gain=-23, hp=250, lp=5500, pan=pan, fi=0.4, fo=1.4, verb=("valley", -10))
    laugh(m, S, 5086, gain=-5, pan=0.1)                                                            # they made it
    pigeon(m, S, 5250, gain=-17, pan=0.25, k=2)
    capy(m, S, 5392, gain=-17, rate=1.0, pan=-0.2, kind="call")
    capy(m, S, 5520, gain=-18, rate=0.95, pan=-0.1, kind="happy")
    # ---- dusk
    m.sfx_item(S, BIRD + "24", 5652, gain=-28, hp=300, lp=2600, pan=0.45, verb=("valley", -5))
    m.sfx_item(S, BIRD + "18", 5764, trim=(24.5, 5.0), gain=-24, hp=300, lp=3000, pan=-0.45, fi=0.6, fo=1.5, verb=("valley", -8))
    m.amb_item(S, BELL + "02", 5780, 6000, gain=-22, fi=4.0, fo=2.0, hp=1500, lp=7000, pan=0.2)


def world6(m, cues):
    S, sc = 6, "06_Market_Cafe"
    m.ride("amb", S, [(1, 1.5), (480, 1.5), (700, 2.5), (1000, 2.0), (1600, 0.5), (1990, 0.5)])
    m.ride("sfx", S, [(1, 2.0), (600, 2.0), (980, 2.0), (1005, 0.0), (1990, 0.0)])
    m.ride("music", S, [(1, -1.0), (560, -1.5), (1000, -1.5), (1080, -2.5), (1600, -2.0), (1650, -3.0), (1760, -3.0), (1800, -0.5), (1900, 1.0), (1990, 2.0)])
    m.amb_item(S, R24 + "14", 1, 620, gain=-9, fi=2.0, fo=4.0, hp=180, lp=7500, pan=0.15)            # a real christmas market
    m.sfx_item(S, BELL + "01", 66, gain=-20, pan=0.35, sync=0.3, verb=("yard", -10))
    m.sfx_item(S, CROWD + "05", 104, trim=(0.0, 4.0), gain=-21, hp=250, lp=5000, pan=-0.45, fi=0.2, fo=0.8)
    for f, k, g, pan in ((148, "02", -22, 0.45), (226, "14", -21, -0.5), (296, "09", -20, 0.5), (344, "02", -18, -0.45), (372, "26", -20, -0.55), (408, "08", -20, 0.4)):    # life of the stalls
        m.sfx_item(S, "sfx/10_cafe_kitchen/" + k, f, gain=g, hp=250, lp=7500, pan=pan, sync=0.3, fo=0.2)
    m.sfx_item(S, CROWD + "03", 318, gain=-22, hp=250, lp=5000, pan=0.55, sync=0.3)
    m.sfx_item(S, "sfx/05_doors/22", 392, gain=-20, lp=6500, pan=-0.5, sync=0.3)
    capy(m, S, 236, gain=-16, rate=1.05, pan=-0.35, kind="call")
    pigeon(m, S, 306, gain=-16, pan=0.1, k=0)
    capy(m, S, 388, gain=-18, rate=1.0, pan=0.25, kind="snort")
    flap(m, S, 334, gain=-20, pan=-0.4)
    # ---- the veranda: other guests, crockery, the fire
    m.amb_item(S, "ambience/04_market_cafe/06", 500, 1620, gain=-18, fi=4.0, fo=6.0, hp=250, lp=4500, pan=0.35)
    m.sfx_item(S, "ambience/05_fireplace/04", 1290, loop_to=1450, gain=-24, norm="rms", fi=1.5, fo=2.0, hp=300, lp=8000, pan=-0.6)          # the fire basket is in the picture
    for f, k, g, pan in ((534, "06", -22, -0.45), (578, "02", -23, 0.5), (742, "07", -21, -0.55), (804, "05", -24, 0.55), (872, "09", -23, -0.5), (938, "06", -20, 0.2), (986, "02", -23, -0.4),
                         (1034, "08", -22, 0.5), (1128, "06", -23, -0.5), (1226, "33", -23, 0.5), (1330, "09", -20, 0.45), (1424, "02", -22, -0.5), (1526, "06", -23, 0.5)):
        m.sfx_item(S, "sfx/10_cafe_kitchen/" + k, f, gain=g, hp=300, lp=7000, pan=pan, sync=0.3, fo=0.2, verb=("yard", -14))
    m.sfx_item(S, "sfx/18_missing_for_film/05", 560, gain=-20, lp=4500, pan=0.1, sync=0.3)
    m.sfx_item(S, R23 + "12", 660, gain=-21, rate=0.85, lp=5000, pan=0.25)                        # the chair under the pigeon
    pigeon(m, S, 728, gain=-15, pan=0.3, k=1)                                                   # over the steaming mug
    capy(m, S, 816, gain=-15, rate=0.92, pan=-0.4, kind="happy")
    m.sfx_item(S, BELL + "32", 768, gain=-26, hp=1500, pan=0.0, verb=("yard", -10))
    pigeon(m, S, 966, gain=-17, pan=0.3, k=0)
    # the first rocket: they look up
    capy(m, S, 1030, gain=-15, rate=1.1, pan=-0.25, kind="call")
    pigeon(m, S, 1090, gain=-16, pan=0.3, k=2)
    capy(m, S, 1268, gain=-16, rate=1.05, pan=-0.25, kind="happy")
    laugh(m, S, 1462, gain=-8, pan=0.05)
    pigeon(m, S, 1572, gain=-17, pan=0.2, k=1)


_SCENES = {1: (scene1, world1), 2: (scene2, world2), 3: (scene3, world3), 4: (scene4, world4), 5: (scene5, world5), 6: (scene6, world6)}


def apply(m, cues, only=None):
    """the whole score, or one scene (tools/mix_soundtrack.py builds the scenes in parallel)"""
    _load_geometry()
    for sc, parts in _SCENES.items():
        if only and sc != only:
            continue
        for i, k in enumerate(sorted(_ck)):
            _ck[k] = sc * 3 + i             # the pools start from a fixed place in every scene (deterministic mix, neighbours differ)
        for part in parts:
            part(m, cues)
