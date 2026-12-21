"""Sound score of the film (rework 2026-12-20): which real file plays where.  Only real recordings from sounds/ are
used (music/, songs/Free/, ambience/, sfx/) - nothing is synthesized and files named *generated* are refused.

All frames are SCENE frames (frame 1 = first frame of the scene's clip, 24 fps).  Specs look like
"sfx/09_sled_ski/06": folder inside sounds/ + the number prefix of the file (or a name start for songs/).
gain/volumes are in dB relative to the normalised level of each file (music -20 LUFS, ambience -30 dBFS rms,
sfx peak -6 dBFS).  Executed by tools/mix_soundtrack.py through apply(mix, cues).

What changed against the 2026-12-19 version
  * music: every file without a licence is gone (songs/Free/ only: CC0 / public domain / "no credit" files);
  * every timing that the animation defines (cars, taxi, towers, jumps, gear, doors, fireworks, ...) is read from
    render/audio/motion_cues.json (tools/probe_motion_cues.py) instead of being typed in;
  * new real recordings sfx/19_audit_missing/: skis/snowboard/poles/bindings, sled on snow, capybara, furin,
    bamboo, snowmobiles, gondola/chair, oohs, snow from the trees, hail on the glass, flags;
  * the heroes have voices (capybara snort, pigeon coo / wing flap) at the emotional points;
  * bridges between the scenes, "inhale -> hit" dynamics (ambience ducks before the big moments), small rooms
    (reverb) for far-away sounds;  levels follow the camera: the hero in the shot is louder.
"""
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
_VOICE = {
    "call": [(A19 + "10", (0.65, 1.5), 1.00, 0.0), (A19 + "10", (0.65, 1.5), 0.86, -1.0), (R20 + "18", (0.05, 0.9), 0.80, -4.0),
             (A19 + "12", (12.9, 1.3), 0.90, -3.0), (R20 + "19", (3.85, 1.9), 1.00, -3.0)],
    "happy": [(R20 + "16", (2.25, 1.3), 1.00, -3.0), (R20 + "16", (3.75, 1.3), 0.95, -3.0), (R20 + "19", (6.0, 2.0), 0.90, -3.0),
              (A19 + "10", (0.65, 1.5), 0.78, -1.0)],
    "snort": [(R21 + "12", (0.0, 0.5), 1.30, -2.0), (R21 + "13", (0.15, 1.1), 1.35, -2.0), (R21 + "12", (0.65, 0.6), 1.20, -2.0),
              (A19 + "10", (0.65, 1.0), 1.12, 0.0)],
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
    m.sfx_item(S, A19 + "31", f - 11, trim=(t - 0.45, 2.0), gain=gain, pan=pan, lp=5500, fo=0.5, **kw)
    if gain >= -5.0:
        h = _HITS_HEAVY[_next("thump", len(_HITS_HEAVY))]
        m.sfx_item(S, R21 + "03", f, trim=(h - 0.25, 1.2), gain=gain - 2, pan=pan, lp=4800, fo=0.4, sync=0.3)
    else:
        h = _HITS_LIGHT[_next("thump", len(_HITS_LIGHT))]
        m.sfx_item(S, R21 + "02", f, trim=(h - 0.2, 0.8), gain=gain - 3, pan=pan, lp=4200, fo=0.3, sync=0.3)
    if foam:
        m.sfx_item(S, SN + "07", f, gain=gain - 6, lp=3200, pan=pan)


def _speed_keys(who, tag, speeds, f0, f1, on=0.0, mid=-4.0, off=-10.0, rng_db=10.0, dip=None):
    """gain keys for a slide bed: +speed (relative to the 85th percentile), +which hero the camera follows, -dip in slow motion"""
    fr = np.array([a for a, _ in speeds], float)
    vv = np.array([b for _, b in speeds], float)
    vref = float(np.percentile(vv, 85)) or 1.0
    keys = []
    for f in range(f0, f1 + 1, 30):
        v = float(np.interp(f, fr, vv))
        sp = float(np.clip(20 * math.log10(max(v, 1e-3) / vref), -rng_db, 0.0))
        w = who(f)
        k = on if w == tag else (mid if w == "x" else off)
        d = 0.0
        if dip:
            a, b, depth = dip
            d = -depth * math.sin(math.pi * min(1.0, max(0.0, (f - a) / float(b - a)))) ** 2
        keys.append((f, k + sp + d))
    return keys


# ====================================================================================== scene 1
def scene1(m, cues):
    S = 1
    sc = "01_China_Street"
    m.music_item(S, "music/01_china_street/01", at=1, to=2160 + 96, fi=3.0, fo=6.0, lufs=-20,
                 auto=[(1, -4.5), (950, -4.5), (1250, 0), (1440, -3), (1850, -3), (2020, 0)])   # prologue was 3 dB below every other scene
    m.amb_item(S, "ambience/01_city_night/01", 1, 2290, gain=-4, fi=2.0, fo=4.5)
    m.amb_item(S, "ambience/01_city_night/02", 1, 2160, gain=-12, fi=3.0, fo=0.2, lp=5000)
    m.amb_item(S, "ambience/01_city_night/05", 1, 1250, gain=-8, fi=3.0, fo=5.0)       # passers-by in the prologue
    m.amb_item(S, MF + "07", 1, 2160, gain=-13, fi=3.0, fo=0.2, lp=2500)                  # a breath of wind
    # murmur of the pairs chatting at the shop windows (lows and highs cut: you feel it, you do not hear words)
    m.amb_item(S, "ambience/01_city_night/04", 420, 1760, gain=-15, fi=6.0, fo=6.0, hp=250, lp=2800, pan=-0.25)

    # opening: one soft chime, the pigeons lift off in the crane shot
    m.sfx_item(S, BELL + "10", 5, gain=-19, pan=0.2, verb=("yard", -10))
    m.sfx_item(S, BIRD + "09", 36, gain=-14, pan=-0.3, lp=7000)
    flap(m, S, 842, gain=-23, pan=0.5, lp=6500)
    flap(m, S, 1498, gain=-23, pan=-0.5, lp=6500)

    # traffic: every pass of the animation (events car_pass), centred in its window, alternating direction
    cars = [f for f, _ in _evs(cues, sc, "car_pass")]
    for i, f in enumerate(cars):
        d = 1 if i % 2 == 0 else -1
        if i % 3 == 2:       # ten passes of ONE 3.8 s clip were the most repetitive thing in the film: every third pass is another recording
            m.sfx_item(S, "sfx/03_city_transport/01", f, trim=(0.3, 7.0), center=f + 55, gain=-9, sweep=(-0.85 * d, 0.85 * d),
                       vary=0.06, hp=120, fo=0.8, fi=0.5)
        else:
            m.sfx_item(S, ["sfx/03_city_transport/02"], f, center=f + 55, gain=-7 - 2 * (i % 3), sweep=(-0.85 * d, 0.85 * d),
                       vary=0.14, hp=120, lp=(9000, 6500)[i % 2], fo=0.25)
    m.sfx_item(S, "sfx/03_city_transport/11", 560, center=650, gain=-13, sweep=(0.9, -0.9), lp=6000, fo=1.0)   # bus
    m.sfx_item(S, "sfx/04_vehicles/02", 400, gain=-21, lp=2200, pan=-0.5)                                   # distant horns
    m.sfx_item(S, "sfx/04_vehicles/01", 985, gain=-22, lp=2200, pan=0.4)
    m.sfx_item(S, "sfx/05_doors/21", 410, gain=-19, pan=-0.6)                                               # shop bells
    m.sfx_item(S, "sfx/05_doors/22", 1105, gain=-19, pan=0.55)
    # street details: a swinging lantern creaks, pairs laugh behind the windows
    for k, (f, pan) in enumerate(((300, -0.5), (980, 0.55), (1620, -0.35))):
        m.sfx_item(S, FOLEY + "10", f, trim=(0.0, 1.2), gain=-27, lp=3000, pan=pan, fo=0.3)
    m.sfx_item(S, CROWD + "31", 690, trim=(0.0, 2.2), gain=-27, lp=3500, pan=0.5, fo=0.5)
    m.sfx_item(S, CROWD + "21", 1090, trim=(0.0, 2.5), gain=-27, lp=3500, pan=-0.5, fo=0.5)
    m.sfx_item(S, CROWD + "36", 1250, gain=-28, lp=3500, pan=0.35)

    # pedestrians on both pavements (events steps)
    ped = [(12, 696, -0.55), (202, 938, 0.5), (352, 930, -0.4), (552, 1288, 0.6), (902, 1480, -0.5),
           (1402, 2033, 0.45), (1572, 2256, -0.6)]
    for i, (a, b, pan) in enumerate(ped):
        m.sfx_item(S, FS + ("04" if i % 2 else "01"), a, loop_to=b, pan=pan, gain=-23, lp=3500, fi=1.5, fo=2.0, norm="rms")

    # the taxi: arrives (back-timed so that it stops on the end of the event), idles, the heroes walk, door, they board
    arr, dur = _evs(cues, sc, "taxi_arrive")[0]
    stop = arr + dur
    m.sfx_item(S, "sfx/03_city_transport/07", stop - 340, ends=stop, gain=-5, lp=7000, fi=0.6, fo=0.4, duck=(-4, 3.0))
    m.sfx_item(S, "sfx/04_vehicles/09", stop - 7, loop_to=2160 + 62, gain=-17, lp=450, hp=40, fi=1.5, fo=1.0, norm="rms")
    st, sd = _evs(cues, sc, "steps")[0]
    m.sfx_item(S, FS + "01", st, loop_to=st + sd, gain=-10, fi=0.3, fo=0.5)
    do = _evs(cues, sc, "door_open")[0][0]
    dc = _evs(cues, sc, "door_close")[0][0]
    m.sfx_item(S, R20 + "01", do, gain=-7, duck=(-3, 1.0), sync=0.3)                                        # the taxi door opens (real car door)
    m.sfx_item(S, "sfx/04_vehicles/05", do + 6, gain=-11, sync=0.3)                                         # ... and they climb in (onset on the frame)
    m.sfx_item(S, R20 + "02", dc, gain=-5, duck=(-4, 1.5), sync=0.3)                                        # door shut (real, 0.4 s)
    m.sfx_item(S, "sfx/03_city_transport/05", dc, gain=-10, sync=0.3)                                       # ... plus the weight of the slam
    # the heroes' first voices: the capybara snorts, the pigeon coos before they board
    capy(m, S, do + 14, gain=-17, rate=1.05, pan=-0.3, kind="snort")
    pigeon(m, S, do + 70, gain=-19, pan=0.3, k=0)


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
    m.amb_item(S, BIRD + "21", 1, 3672, gain=-21, fi=6.0, fo=4.0, lp=7000)                 # (summer forest birds: just a trace)
    m.amb_item(S, R20 + "31", 1, 3672, gain=-13, fi=6.0, fo=4.0, lp=9000, pan=0.15)          # winter birds: chickadees
    m.amb_item(S, MF + "07", 1130, 2070, gain=-8, fi=4.0, fo=4.0, lp=3000)                   # fly-over breeze
    m.amb_item(S, "sfx/06_water_onsen/02", 561, 1100, gain=-10, fi=3.0, fo=3.0, lp=2500, pan=0.4)   # the big pool bubbling
    m.amb_item(S, "sfx/06_water_onsen/02", 2001, 3300, gain=-13, fi=3.0, fo=4.0, lp=2500, pan=0.4)
    m.amb_item(S, MF + "06", 3301, 3672, gain=-4, fi=4.0, fo=3.0)                             # rising into the steam
    # the garden: water dripping into the stone basin (tsukubai), bamboo knocks (shishi-odoshi stand-in), wind chimes
    m.amb_item(S, A19 + "14", 1061, 3300, gain=-13, fi=6.0, fo=6.0, lp=5500, pan=-0.45)

    # ---- the taxi drives away (events taxi_leave), the heroes enter the courtyard
    tl, td = _evs(cues, sc, "taxi_leave")[0]
    m.sfx_item(S, "sfx/03_city_transport/09", tl - 16, gain=-6, lp=6000)
    m.sfx_item(S, "sfx/03_city_transport/02", tl + 30, center=tl + 110, gain=-7, sweep=(-0.4, 0.95), lp=8000, duck=(-3, 1.0))
    sj = _evs(cues, sc, "shoji")[0][0]
    m.sfx_item(S, "sfx/05_doors/07", sj, gain=-8, pan=-0.2, sync=0.3)                        # shoji slides
    sw, sd = _evs(cues, sc, "steps_wet")[0]
    m.sfx_item(S, FS + "11", sw, loop_to=sw + sd, gain=-15, hp=200, lp=4500, fi=0.4, fo=0.7)    # wet deck steps
    sp = _evs(cues, sc, "splash")[0][0]
    m.sfx_item(S, "sfx/18_missing_for_film/09", sp, gain=-5, duck=(-5, 1.0), pan=0.3)       # splash into the water
    m.sfx_item(S, "sfx/06_water_onsen/09", sp + 6, gain=-9, pan=0.35)
    for k, f in enumerate((612, 648, 688, 712)):                                             # the wide pool shot (561-740): bathers stir, soft drips
        m.sfx_item(S, "sfx/06_water_onsen/01", f, gain=-24 + (k % 2), pan=-0.5 + 0.3 * k, vary=0.12, lp=5000)
    capy(m, S, 655, gain=-25, rate=0.9, pan=0.4, kind="happy")
    for k, f in enumerate((741, 764, 790, 827)):
        m.sfx_item(S, "sfx/06_water_onsen/01", f, gain=-15 + (k % 2), pan=0.5 - 0.2 * k, vary=0.12)
    # heroes watch the bathers, meet the big capybara (events capy)
    capy(m, S, 905, gain=-19, rate=0.95, pan=-0.2, kind="happy")
    pigeon(m, S, 935, gain=-20, pan=0.25, k=1)
    cp = [f for f, _ in _evs(cues, sc, "capy")]
    capy(m, S, cp[0], gain=-12, rate=0.9, pan=0.2, lp=5000)                                  # the big one greets them
    m.sfx_item(S, FS + "01", 881, loop_to=1021, gain=-11, fi=0.3, fo=0.5)
    cw = _evs(cues, sc, "cloth_whoosh")[0][0]
    m.sfx_item(S, FOLEY + "11", cw, gain=-6)                                                 # poncho + hat appear
    m.sfx_item(S, TR + "09", cw - 6, gain=-12)

    # ---- the fly-over 1140-2140 (was 42 s without a single sound effect)
    m.sfx_item(S, TR + "09", 1128, gain=-14, verb=("yard", -10))
    flap(m, S, 1150, gain=-17, pan=-0.4)
    flap(m, S, 1585, gain=-19, pan=0.5)
    flap(m, S, 1990, gain=-19, pan=-0.3)
    for k, (f, g, r, pan) in enumerate(((1350, -21, 1.0, 0.4), (1405, -24, 1.25, -0.2), (1440, -22, 0.95, 0.3), (1495, -23, 1.1, -0.4))):
        m.sfx_item(S, "sfx/06_water_onsen/11" if k % 2 == 0 else "sfx/06_water_onsen/10", f, gain=g, rate=r, pan=pan, lp=6000, fo=0.3)
    m.amb_item(S, A19 + "11", 1331, 1590, gain=-3, fi=3.0, fo=3.0, lp=3800, pan=0.15)        # a group of small animals fussing in the pool
    capy(m, S, 1372, gain=-19, rate=0.9, pan=0.35, kind="happy")
    capy(m, S, 1462, gain=-21, rate=1.1, pan=-0.3, kind="snort")
    capy(m, S, 1528, gain=-22, rate=1.0, pan=0.1, kind="happy")
    flap(m, S, 1235, gain=-24, pan=0.4)                                                      # the fly-over (1140-1330) was silent between the flaps
    flap(m, S, 1290, gain=-25, pan=-0.4)
    m.sfx_item(S, BIRD + "11", 1655, gain=-16, pan=0.4, lp=6500)                              # the cat on the roof
    m.sfx_item(S, BIRD + "36", 1762, gain=-18, pan=-0.3, lp=6500)
    m.amb_item(S, "ambience/05_fireplace/02", 1561, 2140, gain=-15, fi=5.0, fo=5.0, lp=3500, pan=0.2)   # the lanterns crackle softly
    # shishi-odoshi stand-in: a bamboo knock every ~13 s through the garden scenes
    rng = np.random.default_rng(21)
    for f in range(1190, 3500, 318):
        f = int(f + rng.integers(-40, 40))
        if 2640 < f < 2960:
            continue                                                                         # the self-timer is ticking: no knocks
        if (f // 3) % 2:      # the real shishiodoshi of Kyoto (click at 1.1 s of the cut): every second knock
            tc = (23.3, 52.0)[(f // 7) % 2]
            m.sfx_item(S, R20 + "23", f, trim=(tc, 2.4), gain=-12, pan=-0.4, fo=0.5, verb=("yard", -9), sync=0.5)
        else:
            m.sfx_item(S, A19 + "15", f, trim=(0.0, 1.5), gain=-17, pan=-0.4, vary=0.04, fo=0.3, verb=("yard", -9), sync=0.3)
    # wind chimes (furin) now and then
    for f, g, pan in ((1710, -22, 0.4), (2110, -23, -0.4), (2455, -22, 0.35), (3050, -23, -0.3)):
        m.sfx_item(S, A19 + "13", f, trim=(0.0, 3.0), gain=g, pan=pan, fo=1.0, verb=("yard", -10))
    m.sfx_item(S, A19 + "16", 1935, gain=-25, pan=0.2, fo=1.0)
    m.sfx_item(S, A19 + "16", 3225, gain=-25, pan=-0.2, fo=1.0)

    # ---- the little pigeon arrives, the tripod, the group photo
    m.sfx_item(S, FS + "03", 2160, loop_to=2330, gain=-12, fi=0.3, fo=0.6)
    m.sfx_item(S, R20 + "26", 2160, loop_to=2330, trim=(8.0, 40.0), gain=-18, lp=5000, fi=0.4, fo=0.8, norm="rms")   # over the stepping stones
    m.sfx_item(S, "sfx/07_camera/10", 2331, gain=-12, trim=(0.0, 2.5))                       # tripod / camera setup
    pc = _evs(cues, sc, "pigeon_coo")[0][0]
    pigeon(m, S, pc, gain=-10, pan=-0.3, k=3)                                                # pigeon coo (the first onset on the event frame)
    m.sfx_item(S, "sfx/10_cafe_kitchen/08", _evs(cues, sc, "cup_clink")[0][0], gain=-9)     # mug on the table
    # self-timer ticks accelerate until the flash
    sh = _evs(cues, sc, "shutter")[0][0]
    m.sfx_item(S, "sfx/07_camera/10", 2500, gain=-13, trim=(0.0, 1.0), sync=0.3)                 # the paw presses the timer button
    m.sfx_item(S, "sfx/07_camera/05", 2503, gain=-17, sync=0.3)
    t, gap = 2640, 28
    while t < sh - 2:                                                                          # beep = every LED blink of the animation
        m.sfx_item(S, BELL + "30", t, gain=-15, vary=0.04, sync=0.3)
        t += gap
        gap = max(6, gap - 4)
    m.duck_window(S, sh - 12, sh + 4, -9, amb=True)                                         # everybody holds their breath
    m.sfx_item(S, "sfx/07_camera/02", sh, gain=-2, duck=(-8, 0.5))                           # flash click
    m.sfx_item(S, "sfx/18_missing_for_film/01", sh, gain=-9)
    m.sfx_item(S, "sfx/07_camera/08", sh + 2, gain=-7)
    m.sfx_item(S, "sfx/07_camera/04", sh + 7, gain=-11, trim=(0.0, 1.2))
    capy(m, S, cp[1], gain=-11, rate=1.08, pan=-0.2, kind="happy")                           # the capybara is pleased
    flap(m, S, cp[1] + 14, gain=-17, pan=0.3)
    pigeon(m, S, cp[1] + 40, gain=-16, pan=0.25, k=2)
    m.sfx_item(S, CROWD + "29", sh + 126, gain=-9)                                           # cheer right after the 5 s photo
    m.sfx_item(S, CROWD + "02", sh + 135, gain=-15, pan=0.3)
    m.sfx_item(S, CROWD + "42", sh + 170, gain=-25, lp=6000, pan=-0.2)
    m.sfx_item(S, BELL + "10", 3141, gain=-14, verb=("yard", -9))
    m.sfx_item(S, A19 + "16", 3152, gain=-22, pan=0.1, fo=1.0)

    # ---- rise into the steam: a swell that carries over into the cable-car scene
    m.sfx_item(S, BELL + "32", 3305, gain=-23, pan=0.2, verb=("valley", -8))                 # the rise starts: a first shimmer (the 3241-3360 span was bare)
    m.sfx_item(S, TR + "05", 3480, ends=3585, gain=-5)                                        # whoosh up into the steam
    m.sfx_item(S, TR + "07", 3500, gain=-10, duck=(-3, 0.5))
    m.sfx_item(S, BELL + "32", 3425, gain=-21, verb=("valley", -8))                            # glitter while the world falls away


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
    m.amb_item(S, CROWD + "48", 1100, 2100, gain=-27, fi=5.0, fo=6.0, lp=2000, pan=-0.4)
    m.amb_item(S, GOND + "01", 400, 2200, gain=-17, fi=8.0, fo=8.0, lp=320)                # lift machinery hum
    m.amb_item(S, A19 + "22", 422, 2330, gain=-12, fi=5.0, fo=6.0, lp=5000)                # the chair rolling on the cable (to the end of the shot)

    # ---- 1-335: down out of the clouds onto the base: two parked snowmobiles, one drives off, the groomer crawls
    m.amb_item(S, A19 + "20", 1, 360, gain=-17, fi=3.0, fo=5.0, lp=900, pan=-0.5)           # the groomer
    m.sfx_item(S, A19 + "17", 46, trim=(41.0, 24.0), gain=-23, lp=4500, hp=80, sweep=(-0.7, 0.8), fi=1.0, fo=1.5)

    # ---- boarding: hop on the seat, the bar closes, the first voices
    m.sfx_item(S, FOLEY + "10", 335, gain=-9, trim=(0.0, 1.4))                                # hopping onto the seat
    capy(m, S, 338, gain=-15, rate=1.0, pan=-0.2)
    m.sfx_item(S, "sfx/05_doors/20", bar, gain=-6)                                             # safety bar
    m.sfx_item(S, GOND + "08", bar + 7, gain=-13)
    pigeon(m, S, 372, gain=-19, pan=0.3, k=0)
    # ---- the ride: sheaves + chair on every tower (positions evaluated from the animation)
    for k, f in enumerate(towers):
        pan = 0.15 * (1 if k % 2 else -1)
        m.sfx_item(S, A19 + "23", f, trim=(6.5, 4.0), center=f, gain=-15, pan=pan, lp=6500)
        m.sfx_item(S, GOND + "08", f, gain=-14, hp=150, vary=0.06, pan=pan)
        m.sfx_item(S, GOND + "09", f, center=f, gain=-19, lp=3000)
    for k, f in enumerate((760, 905, 1190, 1325, 1565, 1810, 1940)):                          # skiers & boarders below
        d = 1 if k % 2 else -1
        m.sfx_item(S, [SN + "03", SN + "05", TR + "18"], f, center=f, gain=-19, lp=3800, sweep=(-0.6 * d, 0.6 * d), vary=0.08)
    m.sfx_item(S, A19 + "01", 1000, trim=(0.0, 2.6), gain=-24, lp=4500, sweep=(-0.5, 0.5))
    m.sfx_item(S, A19 + "01", 1760, trim=(0.0, 2.6), gain=-25, lp=4500, sweep=(0.5, -0.5))
    for f, pan in ((1215, 0.4), (1535, -0.4), (1885, 0.3)):                                     # kids whooping far below
        m.sfx_item(S, CROWD + "49", f, trim=(0.0, 2.4), gain=-27, lp=3500, pan=pan, fo=0.5, verb=("valley", -7))
    m.sfx_item(S, BELL + "01", 1101, gain=-17, pan=0.3)                                         # gingerbread house
    m.sfx_item(S, BELL + "28", 1388, trim=(0.0, 10.0), gain=-26, lp=3500, fo=3.0, verb=("valley", -8))   # the valley bell as they look back
    # ---- top station: terminal noise, door, a station chime
    m.amb_item(S, A19 + "24", 1990, 2424, gain=-10, fi=4.0, fo=4.0, lp=3500)
    m.sfx_item(S, R21 + "08", 2001, trim=(23.8, 9.0), gain=-15, lp=5000, fi=1.0, fo=3.0, pan=-0.2)   # the real chairlift: the terminal wheels draw near (no door: the shot is an aerial view)
    m.sfx_item(S, GOND + "04", 2035, gain=-24, pan=-0.3, lp=5000)
    # ---- bridge into the sledding scene: wind rises into the snowfall
    m.sfx_item(S, TR + "23", 2200, ends=2392, gain=-6)
    m.sfx_item(S, "sfx/01_snow_wind/05", 2260, center=2330, gain=-9)


# ====================================================================================== scene 4
def scene4(m, cues):
    S = 4
    sc = "04_Sledding"
    c4 = cues[sc]
    air = [(int(a), int(b)) for a, b, h in c4["air"]]
    land = (_evs(cues, sc, "land") or [(362, 10)])[0][0]
    stop = (_evs(cues, sc, "sled_stop") or [(2230, 60)])[0][0]
    lau = (_evs(cues, sc, "laughter") or [(2300, 40)])[0][0]
    g_open = (_evs(cues, sc, "gondola_open") or [(2492, 48)])[0][0]
    g_close = (_evs(cues, sc, "gondola_close") or [(2602, 48)])[0][0]
    big = air[-1]
    m.music_item(S, "music/04_sledding/03", at=1, to=655, fi=2.0, fo=3.0, lufs=-20)
    m.music_item(S, "music/04_sledding/01", at=600, to=stop + 3, src_in=8.0, fi=3.0, fo=0.12, lufs=-20,
                 auto=[(600, 0), (big[0] - 30, 0), (big[0] - 8, -13), (big[1] + 28, -13), (big[1] + 45, 0)])
    m.music_item(S, "music/04_sledding/05", at=stop + 60, to=2880 + 72, fi=3.5, fo=5.0, lufs=-20)

    m.amb_item(S, MF + "02", 1, 760, gain=-3, fi=2.0, fo=5.0)                                  # the summit plateau
    m.amb_item(S, R20 + "32", 1, 420, gain=-10, fi=2.0, fo=5.0, lp=9000, hp=500)                 # the hiss of snowfall in the clouds (the first 5 s had no effects at all)
    m.sfx_item(S, "sfx/01_snow_wind/05", 20, center=130, gain=-12, lp=3500)
    m.amb_item(S, BELL + "02", 1, 620, gain=-23, fi=3.0, fo=4.0, lp=6000)                      # shop bells
    m.amb_item(S, CROWD + "33", 1, 600, gain=-21, fi=3.0, fo=4.0, lp=3500, pan=-0.4)
    m.amb_item(S, MF + "03", 1, 2952, gain=-4, fi=3.0, fo=4.0)
    # the valley far below (bell + dogs) while the track runs to the snow bank
    m.amb_item(S, BELL + "23", 1750, 2330, gain=-11, fi=6.0, fo=6.0, lp=3500, pan=0.25)

    # ---- the summit: steps, the sled comes out of the rack and flops onto the snow, dragged to the start
    st, sd = _evs(cues, sc, "steps")[0]
    m.sfx_item(S, R20 + "10", st, loop_to=st + sd, trim=(2.0, 12.0), gain=-13, fi=0.3, fo=0.5, norm="rms")   # real walking in snow
    m.sfx_item(S, FOLEY + "10", land - 28, gain=-10, trim=(0.0, 1.5))                          # sled slides out of the rack
    snow_land(m, S, land, gain=-6, k=6)                                                        # ... and flops onto the snow
    m.sfx_item(S, A19 + "08", land + 42, loop_to=500, trim=(0.0, 10.5), gain=-10, hp=200, lp=4500, fi=0.3, fo=0.6, norm="rms")   # dragged to the start
    capy(m, S, 462, gain=-16, rate=1.1, pan=-0.2)                                              # ready!
    pigeon(m, S, 490, gain=-19, pan=0.3, k=1)
    m.sfx_item(S, FS + "02", 600, loop_to=692, gain=-10, rate=1.2, fi=0.2, fo=0.3)             # the push-off run
    capy(m, S, 614, gain=-14, rate=1.15, pan=-0.2)
    # ---- the long run: runners on snow (real recording) + body + wind; level follows speed
    base = [(690, -19), (780, -9), (1000, -8), (1460, -8), (1761, -7), (1990, -8), (2180, -10), (2230, -15)]
    # the level also follows the CAMERA DISTANCE (frame review: the drone / big-air / bank shots show the sled as a tiny dot):
    who4, kind4 = _cam(c4["markers"])

    def dist4(f):
        k = kind4(f)
        return -10.0 if "drone" in k else -6.0 if ("bigair" in k or "bank" in k) else -4.0 if "sidetele" in k else -2.0 if "overshoulder" in k else 0.0
    cuts = [int(a) for a, _ in c4["markers"] if 690 < int(a) < 2230]
    fk = sorted(set(list(range(690, 2231, 30)) + cuts + [a - 1 for a in cuts] + [2230]))
    spd = [(f, float(np.interp(f, [a for a, _ in base], [v for _, v in base])) + dist4(f)) for f in fk]
    m.sfx_item(S, A19 + "09", 690, loop_to=stop + 6, gain=-9, hp=300, lp=6000, fi=1.5, fo=0.3, norm="rms", xfade=1.0, auto=spd)
    m.sfx_item(S, A19 + "08", 690, loop_to=stop + 6, trim=(0.0, 10.5), gain=-17, lp=1500, fi=1.5, fo=0.3, norm="rms", xfade=0.8, auto=spd)
    m.sfx_item(S, "sfx/01_snow_wind/01", 700, loop_to=stop + 6, gain=-14, fi=2.5, fo=0.3, norm="rms", auto=spd)
    # kickers (frames measured from the animation): take-off, air, landing in the snow
    for k, (a, b) in enumerate(air):
        if k == len(air) - 1:
            m.duck_window(S, a - 24, a + 4, -10, amb=True)                                     # inhale ...
            m.sfx_item(S, TR + "25", a - 70, ends=b, gain=-8, duck=(-6, 1.0))                   # big air: whoosh -> hit on landing
            snow_land(m, S, b, gain=-3, k=0, foam=True)
            m.sfx_item(S, FOLEY + "03", b, gain=-14)
            capy(m, S, a + 8, gain=-15, rate=1.25, pan=-0.2)                                    # "wheee"
            pigeon(m, S, b + 14, gain=-17, pan=0.3, k=2)
            m.sfx_item(S, CROWD + "22", b + 8, gain=-26, lp=4500, verb=("valley", -8))          # the village below applauds
        elif k == 1:
            m.sfx_item(S, TR + "13", a - 4, gain=-9)                                           # spin jump
            snow_land(m, S, b, gain=-6, k=2)
        else:
            m.sfx_item(S, SN + "05", a - 6, gain=-9)
            snow_land(m, S, b, gain=-7, k=1)
    # carving swooshes on the bends
    last = -999
    for f, sgn, a in c4["carves"]:
        if any(x - 40 <= f <= y + 40 for x, y in air) or f - last < 60:
            continue
        last = f
        m.sfx_item(S, [TR + "01", TR + "02", TR + "03", TR + "18", TR + "22"], f, center=f, gain=-17,
                   sweep=(-0.4 * sgn, 0.4 * sgn), lp=7000, vary=0.07)
    # the last stretch: flags, snow falls from the branches, the valley below
    m.sfx_item(S, A19 + "34", 1905, trim=(0.0, 4.0), gain=-21, pan=-0.4, lp=7000, fo=1.0)
    m.sfx_item(S, A19 + "35", 1930, trim=(2.0, 5.0), gain=-22, pan=0.4, lp=6000, fo=1.0)
    for f, (a, ln), pan in ((1962, (25.0, 2.2), 0.5), (2062, (23.1, 1.8), -0.5), (2148, (36.7, 1.8), 0.3)):
        m.sfx_item(S, A19 + "30", f, trim=(a, ln), gain=-16, pan=pan, lp=6500, fo=0.5)
    # ---- the crash into the snow bank and the laughter
    m.sfx_item(S, A19 + "31", stop - 12, trim=(_THUMPS[0] - 0.5, 2.2), gain=-3, lp=5500)
    m.sfx_item(S, FOLEY + "06", stop - 1, gain=-14, lp=600)                                     # the body of the hit
    m.sfx_item(S, R21 + "03", stop, trim=(4.8, 1.3), gain=-7, lp=5000, fo=0.4, sync=0.3)         # a real body falling into hard snow
    m.sfx_item(S, SN + "07", stop + 1, gain=-10, lp=3200)
    m.sfx_item(S, SN + "08", stop + 6, gain=-15, lp=3000)
    m.sfx_item(S, "sfx/18_missing_for_film/12", lau, gain=-9, sync=0.3)                         # heroes giggle (onset on the event)
    capy(m, S, lau + 12, gain=-14, rate=1.1, pan=-0.2)
    pigeon(m, S, lau + 34, gain=-16, pan=0.3, k=0)
    m.sfx_item(S, CROWD + "34", lau + 6, gain=-15, pan=0.3)
    m.sfx_item(S, CROWD + "35", lau + 16, gain=-17, pan=-0.3)
    m.sfx_item(S, A19 + "08", 2330, loop_to=2446, trim=(0.0, 10.5), gain=-12, hp=250, lp=3500, fi=0.3, fo=0.5, norm="rms")   # pushing the sled to the rack
    st2, sd2 = _evs(cues, sc, "steps")[1]
    m.sfx_item(S, FS + "01", st2, loop_to=st2 + sd2, gain=-12, fi=0.3, fo=0.6)
    m.sfx_item(S, FOLEY + "01", st2 + 140, gain=-11)                                            # sled leaned on the rack
    # ---- the cabin: arrives and brakes, the doors, leaves
    m.sfx_item(S, A19 + "25", aln(34.5, g_open - 6, 28.0), trim=(28.0, 12.5), gain=-12, fi=0.4, fo=1.2)   # pulls up, stops (clunk at 34.5 s)
    m.amb_item(S, GOND + "02", 2400, 2952, gain=-20, fi=5.0, fo=4.0, lp=250)                  # lower gondola station
    m.amb_item(S, A19 + "24", 2420, 2700, gain=-17, fi=4.0, fo=5.0, lp=2500, pan=-0.3)
    m.sfx_item(S, GOND + "06", g_open, gain=-6, sync=0.3)                                       # cabin door opens
    m.sfx_item(S, R20 + "06", g_open, gain=-12, sync=0.3)                                       # ... (real sliding door under it)
    m.sfx_item(S, R21 + "14", g_open + 4, trim=(0.9, 2.4), gain=-17, sync=0.2, fo=0.5)
    m.sfx_item(S, GOND + "11", g_close, gain=-7, sync=0.3)                                      # ...and closes
    m.sfx_item(S, R20 + "07", g_close + 1, trim=(2.6, 1.0), gain=-12, sync=0.3)                 # ... the real door thunk
    m.sfx_item(S, GOND + "05", g_close + 1, gain=-10, sync=0.3)
    m.sfx_item(S, GOND + "04", g_close + 14, gain=-24, pan=0.3, lp=5000)                       # station signal
    m.sfx_item(S, GOND + "03", g_close + 38, gain=-10, lp=6000)                                # cabin leaves the station
    m.sfx_item(S, R20 + "34", g_close + 30, trim=(9.5, 12.0), gain=-15, lp=6000, fi=1.0, fo=4.0, pan=0.1)   # the real cable car pulling away
    m.sfx_item(S, GOND + "09", g_close + 63, gain=-15, lp=4000)
    m.sfx_item(S, GOND + "08", g_close + 98, gain=-17)
    # ---- bridge: the cabin interior of the next scene already fades in under the last seconds
    m.amb_item(S, "sfx/01_snow_wind/11", 2700, 2952, gain=-14, fi=5.0, fo=0.2)


# ====================================================================================== scene 5
def scene5(m, cues):
    S = 5
    sc = "05_SkiDescent"
    c5 = cues[sc]
    who, kind = _cam(c5["markers"])
    # ---- fixed moments of the story (frames of the animation)
    ARCH_LIP, ARCH_X, ARCH_LAND, SLOW_A, SLOW_B = 4633, 4700, 4767, 4620, 4780   # capybara: take-off / landing; pigeon: kicker 4667 .. landing 4735
    F_STOP, G_P, G_C, F_END, F_J0, F_G, F_Gp = 930, 5090, 5170, 5400, 5414, 5500, 5532
    RUN_END = F_END + 10
    # ---- music: CC0 "Journey With No Name" up the mountain; "Carol of the Bells" (US Air Force Band, public domain) for the
    #      descent - its quiet run-up (130-139 s of the file) is the breath before the arch and the "drop" (141 s) lands in the
    #      flight over the arch; the music slows down with the slow motion;  "Silent Night" (piano, public domain) for the dusk
    m.music_item(S, "songs/Free/FREE_04", at=1, to=1500, src_in=0.0, fi=4.0, fo=8.0, lufs=-21)
    m.music_item(S, "songs/Free/FREE_05", at=1262, to=5320, slow=(SLOW_A, SLOW_B, 0.55), fi=6.0, fo=5.0, lufs=-19, gain=1.0,
                 auto=[(1262, -4), (1500, 0), (4560, 0), (4650, 2.0), (5100, 1.0), (5230, 0)])
    m.music_item(S, "songs/Free/FREE_02", at=5125, to=6050, fi=7.0, fo=5.0, lufs=-21, gain=0.0,
                 auto=[(5125, -3), (5260, 0)])   # comes in under the last chord of the carol, rings on into the market

    # ---- ambience
    m.amb_item(S, GOND + "02", 1, 345, gain=-8, fi=2.0, fo=3.5, lp=700)                       # inside the cabin
    m.amb_item(S, "sfx/01_snow_wind/11", 1, 345, gain=-8, fi=2.0, fo=3.5)
    m.amb_item(S, MF + "04", 290, 1010, gain=-3, fi=3.5, fo=3.5)                              # blizzard along the lift
    m.amb_item(S, R21 + "07", 60, 900, gain=-9, fi=6.0, fo=5.0, lp=3000)                        # a real cable car riding the rope
    m.amb_item(S, GOND + "02", 345, 940, gain=-19, fi=3.0, fo=4.0, lp=400)
    m.amb_item(S, "sfx/01_snow_wind/08", 120, 900, gain=-14, fi=6.0, fo=4.0, lp=1800)           # gusts pressing on the cabin
    m.amb_item(S, A19 + "32", 1, 920, gain=-11, fi=6.0, fo=4.0, hp=1200, lp=9000)               # ice grains tick on the glass
    m.amb_item(S, MF + "02", 940, 1380, gain=-2, fi=3.0, fo=5.0)                              # summit gale
    m.amb_item(S, "sfx/01_snow_wind/12", 960, 1300, gain=-10, fi=3.0, fo=4.0)
    m.amb_item(S, "sfx/01_snow_wind/01", 1300, RUN_END, gain=-9, fi=4.0, fo=4.0)
    m.amb_item(S, MF + "05", 1300, 4750, gain=-9, fi=6.0, fo=6.0)
    m.amb_item(S, MF + "08", 4600, 6000, gain=-8, fi=7.0, fo=3.0)                            # dusk, forest hum, birds
    m.amb_item(S, CROWD + "50", 5550, 6000, gain=-28, fi=6.0, fo=3.0, lp=2500)                # village below
    m.amb_item(S, GOND + "01", 5640, 6000, gain=-24, fi=6.0, fo=3.0, lp=220)                  # the lamps' transformer hum

    # ---- the gondola ride 1-930: sheaves + the chair pass at every tower (positions evaluated from the animation)
    tw = [int(f) for f, _, _ in c5.get("towers_cab", []) if f > 20] or [37, 166, 289, 409, 529, 649, 772]
    for k, f in enumerate(tw):
        pan = 0.2 * (1 if k % 2 else -1)
        m.sfx_item(S, GOND + "08", f, gain=-11, hp=140, vary=0.06, pan=pan)
        m.sfx_item(S, GOND + "09", f, center=f, gain=-17, lp=3500)
        m.sfx_item(S, A19 + "23", f, trim=(6.5, 4.0), center=f, gain=-18, lp=2800, pan=pan)
        m.sfx_item(S, FOLEY + "10", f + 20, trim=(0.0, 1.4), gain=-24, lp=2800, pan=-pan)      # the cabin sways and creaks
    m.sfx_item(S, "sfx/05_doors/09", 470, trim=(0.0, 2.2), gain=-27, lp=2500)
    m.sfx_item(S, A19 + "25", 80, trim=(2.0, 28.0), gain=-24, norm="rms", fi=3.0, fo=2.0, lp=3500)   # the cabin rolls on the cable
    m.sfx_item(S, A19 + "25", aln(34.5, F_STOP, 28.0), trim=(28.0, 12.5), gain=-10, fi=0.4, fo=1.2)   # it brakes into the summit station
    m.duck_window(S, F_STOP - 30, F_STOP + 10, -7, amb=True)
    m.sfx_item(S, GOND + "06", F_STOP - 6, gain=-7)                                             # the doors slide open
    m.sfx_item(S, GOND + "11", F_STOP + 2, gain=-12)
    m.sfx_item(S, GOND + "11", F_STOP + 122, gain=-13, lp=5000)                                # ... and close behind them
    # ---- summit: steps to the rack, take the gear, carry it, put it down, bindings, poles, push-off
    st, sd = _evs(cues, sc, "steps")[0]
    m.sfx_item(S, FS + "03", st, loop_to=st + sd, gain=-16, fi=0.3, fo=0.6)
    m.sfx_item(S, R20 + "09", st, loop_to=st + sd, gain=-13, fi=0.3, fo=0.6, norm="rms", hp=150)   # real mountain boots in snow
    capy(m, S, st + 4, gain=-16, rate=1.0, pan=-0.25)                                           # stepping out into the cold
    pigeon(m, S, st + 30, gain=-18, pan=0.3, k=1)
    lands = [f for f, _ in _evs(cues, sc, "land") if f < 1300]
    takes = [f for f in lands if f < 1170]
    puts = [f for f in lands if f >= 1170]
    for i, f in enumerate(takes):
        m.sfx_item(S, FOLEY + "18", f, gain=-16, pan=-0.2 if i == 0 else 0.2, lp=6000, sync=0.3)   # gear off the rack (metal clink)
        m.sfx_item(S, FOLEY + "01", f + 2, gain=-19, pan=-0.2 if i == 0 else 0.2, sync=0.3)
    m.sfx_item(S, FS + "03", takes[-1] + 6 if takes else 1150, loop_to=puts[0] if puts else 1185, gain=-13, fi=0.3, fo=0.6)   # carrying it
    for i, f in enumerate(puts):
        snow_land(m, S, f, gain=-12, pan=-0.2 if i == 0 else 0.2, k=6 + i, foam=False)           # laid on the snow
        m.sfx_item(S, FOLEY + "19", f + 1, gain=-18, sync=0.3)
    binds = [f for f, _ in _evs(cues, sc, "bindings")]
    for i, f in enumerate(binds):
        m.sfx_item(S, A19 + "06", f, trim=(0.0, 2.2) if i == 0 else (5.2, 2.2), gain=-10 - 2 * i, pan=-0.25 if i == 0 else 0.25, lp=8000, sync=0.3)
    m.sfx_item(S, "sfx/05_doors/20", (binds[0] if binds else 1197) + 4, gain=-18, sync=0.3)
    m.sfx_item(S, A19 + "07", 1262, trim=(4.9, 1.6), gain=-16, pan=0.3)                         # the pigeon taps its poles
    m.sfx_item(S, A19 + "07", 1284, trim=(9.2, 1.4), gain=-16, pan=0.3)
    m.sfx_item(S, SN + "03", 1296, gain=-12, duck=(-3, 0.5))                                    # push off
    capy(m, S, 1306, gain=-12, rate=1.12, pan=-0.25)
    pigeon(m, S, 1316, gain=-15, pan=0.3, k=2)

    # ---- the descent: board/ski hiss from real recordings, follows the shot, the speed and the slow motion
    kc = _speed_keys(who, "c", c5["capy"]["speed"], 1300, RUN_END, dip=(SLOW_A, SLOW_B, 8.0))
    kp = _speed_keys(who, "p", c5["pigeon"]["speed"], 1300, RUN_END, dip=(SLOW_A, SLOW_B, 8.0))
    kc = [(1300, -26), (1360, kc[2][1])] + kc[3:] + [(RUN_END, -10), (RUN_END + 14, -26)]
    kp = [(1300, -26), (1360, kp[2][1])] + kp[3:] + [(RUN_END, -10), (RUN_END + 14, -26)]
    m.sfx_item(S, R21 + "01", 1330, loop_to=RUN_END + 14, gain=-6, hp=250, lp=7500, fi=2.0, fo=0.8,
               norm="rms", xfade=1.2, auto=kc)                                                  # the snowboard: CLEAN 12 s slide loop (frame review)
    m.sfx_item(S, A19 + "05", 1330, loop_to=RUN_END + 14, trim=(55.0, 54.0), gain=-13, hp=250, lp=7000, fi=2.0, fo=0.8,
               norm="rms", xfade=1.4, auto=kc)                                                  # ... with the long recording (variety) under it
    m.sfx_item(S, A19 + "04", 1330, loop_to=RUN_END + 14, trim=(0.0, 64.0), gain=-7, hp=450, lp=7500, fi=2.0, fo=0.8,
               norm="rms", xfade=1.4, auto=kp)                                                  # the skis (pigeon)
    m.sfx_item(S, A19 + "05", 1330, loop_to=RUN_END + 14, trim=(55.0, 54.0), gain=-18, lp=1100, fi=2.0, fo=0.8,
               norm="rms", xfade=1.4, auto=kc)                                                  # body of the board
    # edge carving: skis' scrapes (19/02) + a swish; louder for the hero in the shot
    chunks = [(0.4, 1.3), (2.2, 1.3), (3.4, 1.3), (5.1, 1.5), (6.6, 1.1)]
    pool = [TR + "01", TR + "02", TR + "03", TR + "18", TR + "22", TR + "06"]
    n_carve = 0
    for hero, tag, side in (("capy", "c", -0.25), ("pigeon", "p", 0.25)):
        last = -999
        for f, sgn, a in c5[hero]["carves"]:
            if f < 1330 or f > RUN_END or f - last < 55 or SLOW_A - 40 <= f <= SLOW_B:
                continue
            last = f
            on = who(f) == tag
            pan = (side - 0.45 * sgn, side + 0.45 * sgn)
            m.sfx_item(S, pool, f, center=f, gain=-14 if on else -24, sweep=pan, lp=7500 if on else 4500, vary=0.08)
            ch = chunks[n_carve % len(chunks)]
            n_carve += 1
            m.sfx_item(S, A19 + "02", f - 8, trim=ch, gain=-12 if on else -22, sweep=pan, lp=8000 if on else 4500, vary=0.06, fo=0.25)
    # jumps (frames measured from the animation); the big kicker is scored by hand below
    nj = 0
    for hero, tag in (("capy", "c"), ("pigeon", "p")):
        for a, b, h in c5[hero]["air"]:
            if SLOW_A - 40 <= a <= SLOW_B or a > 4400:
                continue
            on = who(a) == tag
            off = 0 if on else -9
            pan = -0.2 if tag == "c" else 0.2
            m.sfx_item(S, TR + "17", a - 5, gain=-11 + off, pan=pan)
            snow_land(m, S, b, gain=-6 + off, pan=pan, k=nj + 3)
            if on and tag == "c":
                capy(m, S, a + 4, gain=-16, rate=1.2, pan=-0.2)
            elif on:
                pigeon(m, S, a + 4, gain=-17, pan=0.2, k=nj)
            nj += 1
    # ---- the arch (slow motion): the pigeon spins in the tunnel, the capybara flips over its roof (lip 4633, apex 4700, landing 4767)
    m.duck_window(S, ARCH_LIP - 60, ARCH_LIP + 70, -9, amb=True)                                # the wind drops away: time slows
    m.sfx_item(S, FOLEY + "02", ARCH_LIP - 110, gain=-13)                                      # heart beats ...
    m.sfx_item(S, FOLEY + "02", ARCH_LIP - 52, gain=-11, rate=1.1)
    m.sfx_item(S, TR + "04", ARCH_LIP - 90, ends=ARCH_LIP, gain=-9)
    m.sfx_item(S, TR + "25", ARCH_LIP - 50, ends=ARCH_LIP + 4, gain=-7)
    m.sfx_item(S, TR + "17", ARCH_LIP - 4, gain=-9, rate=0.85, pan=-0.2)
    m.sfx_item(S, TR + "13", ARCH_LIP + 16, gain=-9, rate=0.7)
    m.sfx_item(S, TR + "14", ARCH_X - 10, center=ARCH_X + 14, gain=-11, sweep=(-0.4, 0.4), rate=0.7)
    m.sfx_item(S, TR + "13", ARCH_X - 6, gain=-15, rate=0.6, pan=0.15)                          # the pigeon slips through the groove
    capy(m, S, ARCH_LIP + 18, gain=-14, rate=0.8, pan=-0.2)                                    # a long slow "wooo"
    snow_land(m, S, 4735, gain=-9, pan=0.3, k=5, foam=False)                                   # the pigeon lands first (event land 4735)
    m.sfx_item(S, FOLEY + "03", ARCH_LAND, gain=-9, duck=(-5, 1.5))
    snow_land(m, S, ARCH_LAND, gain=-3, k=0)
    # (no crowd "oooh" here: frame review - there is nobody on the slope at the arch; the awe is the heroes' own voices)
    pigeon(m, S, ARCH_LAND + 30, gain=-17, pan=0.3, k=1)

    # ---- the finish gate: the pigeon, then the capybara (flags, cheer, bell)
    for g, tag, pan, ch in ((G_P, "p", 0.3, (0.0, 4.5)), (G_C, "c", -0.3, (5.5, 4.5))):
        m.sfx_item(S, A19 + "34", g - 28, trim=(0.0, 4.0), gain=-22, pan=-pan, lp=7000, fo=1.0)
        m.sfx_item(S, CROWD + "16", g - 6, trim=ch, gain=-27, pan=pan, lp=5500, fo=1.5, verb=("valley", -8))   # only a few tiny figures at the gate
        m.sfx_item(S, BELL + "16", g + 2, gain=-20, pan=pan, verb=("yard", -10))
        m.sfx_item(S, CROWD + "45", g + 40, trim=(0.0, 4.0), gain=-31, pan=-pan, lp=5000, fo=1.0)

    # ---- arrival in the village: stop, joy hops, reunion hug, the gear thrown down, the walk into the village
    m.sfx_item(S, SN + "07", F_END - 68, gain=-8, lp=3500)
    m.sfx_item(S, SN + "08", F_END - 64, gain=-14, lp=3000)
    m.sfx_item(S, SN + "07", F_END - 54, gain=-12, pan=0.4, lp=3500)
    capy(m, S, F_J0, gain=-9, rate=1.2, pan=-0.2)
    flap(m, S, F_J0 + 4, gain=-12, pan=0.3)
    m.sfx_item(S, "sfx/18_missing_for_film/12", F_J0 + 26, gain=-15, pan=0.2)
    pigeon(m, S, F_J0 + 42, gain=-13, pan=0.3, k=0)
    m.sfx_item(S, FOLEY + "12", 5466, gain=-18, lp=5000)                                        # the hug
    m.sfx_item(S, R20 + "29", 5466, trim=(0.5, 2.2), gain=-15, lp=6000, fo=0.5, sync=0.2)         # jackets rub together (real nylon)
    m.sfx_item(S, A19 + "35", 5462, trim=(3.0, 1.6), gain=-23, lp=5000, pan=0.1)
    flap(m, S, 5470, gain=-15, pan=0.3)
    capy(m, S, 5476, gain=-11, rate=0.92, pan=-0.2, kind="happy")
    for f, side in ((F_G, -0.2), (F_Gp, 0.2)):
        snow_land(m, S, f, gain=-9, pan=side, k=2 + (f == F_Gp), foam=False)                    # the gear is thrown down
        m.sfx_item(S, FOLEY + ("18" if f == F_G else "19"), f + 1, gain=-15, pan=side)
    ws, wd = _evs(cues, sc, "steps")[1]
    m.sfx_item(S, R20 + "11", ws, loop_to=ws + wd, trim=(8.0, 30.0), gain=-12, fi=0.4, fo=0.8, norm="rms", hp=120)   # packed crunchy village snow
    m.sfx_item(S, BELL + "28", 5591, gain=-22, lp=5000, trim=(0.0, 14.0), fo=3.0, verb=("valley", -7))   # distant church bell
    m.sfx_item(S, BIRD + "24", 5668, gain=-27, lp=2500, verb=("valley", -6))                    # a dog far away
    m.sfx_item(S, BIRD + "18", 5740, trim=(0.0, 6.0), gain=-26, fo=2.0, verb=("valley", -7))    # an owl in the dusk
    m.sfx_item(S, TR + "07", 5815, gain=-14)
    m.sfx_item(S, BELL + "10", 5965, gain=-21, verb=("hall", -8))                               # bridge: one soft chime into the market


# ====================================================================================== scene 6
def scene6(m, cues):
    S = 6
    sc = "06_Market_Cafe"
    # music: market tune, then "O Holy Night" (US Air Force Band of the Golden West, public domain): its swell (202-210 s of the
    # file) is placed on the greeting, the quiet end of the piece rings out under the final chimes
    m.music_item(S, "music/06_market_cafe/07", at=1, to=640, fi=3.0, fo=7.0, lufs=-20, gain=-1)
    m.music_item(S, "songs/Free/FREE_10", at=544, to=1990, src_in=155.1, fi=8.0, fo=3.5, lufs=-20, gain=1.0,
                 auto=[(544, -2), (1000, 0), (1500, 1.0), (1826, 2.5), (1990, 0)])

    m.amb_item(S, "ambience/04_market_cafe/08", 1, 1100, gain=-6, fi=2.0, fo=5.0, lp=7500)
    m.amb_item(S, "ambience/04_market_cafe/05", 1, 700, gain=-11, fi=2.0, fo=5.0, hp=200, lp=5000)
    m.amb_item(S, R20 + "31", 1, 520, gain=-19, fi=3.0, fo=4.0, lp=8000, pan=-0.3)                  # winter birds over the market
    m.amb_item(S, "ambience/04_market_cafe/06", 91, 480, gain=-17, fi=3.0, fo=4.0, lp=4500, pan=-0.4)   # stall holders chatting
    m.amb_item(S, "ambience/05_fireplace/01", 481, 2060, gain=-19, fi=4.0, fo=3.0, lp=9000)  # cosy veranda
    m.amb_item(S, "ambience/04_market_cafe/07", 481, 1650, gain=-14, fi=5.0, fo=6.0, lp=3500)
    m.amb_item(S, "ambience/04_market_cafe/05", 1000, 1900, gain=-15, fi=6.0, fo=4.0, lp=3000, pan=-0.3)   # town watching the sky
    m.amb_item(S, MF + "07", 600, 2060, gain=-15, fi=5.0, fo=3.0, lp=3500)
    m.sfx_item(S, BELL + "22", 200, gain=-20, lp=5000, verb=("yard", -9))
    m.sfx_item(S, BELL + "22", 1020, gain=-24, lp=4500, pan=0.3, verb=("valley", -8))

    # ---- the market and the walk to the veranda
    st, sd = _evs(cues, sc, "steps")[0]
    m.sfx_item(S, FS + "01", st, loop_to=st + sd, gain=-12, fi=0.4, fo=0.8, lp=4500)
    m.sfx_item(S, "sfx/10_cafe_kitchen/12", 331, loop_to=480, gain=-23, fi=1.0, fo=1.5, lp=6000, pan=-0.6, norm="rms")
    m.sfx_item(S, "sfx/10_cafe_kitchen/02", 345, gain=-17, pan=0.4)
    m.sfx_item(S, BELL + "01", 365, gain=-17, pan=-0.2)
    m.sfx_item(S, CROWD + "05", 380, gain=-21, pan=0.5, lp=4500)
    capy(m, S, 160, gain=-18, rate=1.0, pan=-0.25)                                             # the heroes arrive at the market
    pigeon(m, S, 262, gain=-20, pan=0.3, k=2)
    sw, swd = _evs(cues, sc, "steps_wood")[0]
    m.sfx_item(S, R21 + "09", sw, loop_to=sw + 81, trim=(19.0, 18.0), gain=-12, fi=0.2, fo=0.5, norm="rms")   # up the wooden steps: real sneakers on a deck (were heels on pavement)
    m.sfx_item(S, R20 + "27", sw + 4, trim=(2.0, 4.0), gain=-21, fi=0.2, fo=0.8, lp=4500)        # old boards creak
    for f, k in ((sw + 7, "05"), (sw + 28, "06"), (sw + 50, "07"), (sw + 69, "05")):
        m.sfx_item(S, "sfx/18_missing_for_film/" + k, f, gain=-12, vary=0.08)
    cc = _evs(cues, sc, "cup_clink")[0][0]
    m.sfx_item(S, "sfx/10_cafe_kitchen/08", cc, gain=-9)                                        # mugs
    m.sfx_item(S, "sfx/10_cafe_kitchen/09", cc + 23, gain=-12, pan=0.2)
    # ---- cocoa close-ups 700-1000: pour, stir, marshmallow, kettle steam
    m.amb_item(S, "sfx/06_water_onsen/08", 690, 1010, gain=-23, fi=3.0, fo=3.0, lp=6000, pan=0.3)   # kettle on the stove, hiss of steam
    m.amb_item(S, R20 + "33", 700, 960, gain=-19, fi=3.0, fo=3.0, lp=5000, hp=300, pan=0.4)         # the milk steam wand of the cafe
    m.sfx_item(S, "sfx/06_water_onsen/17", 705, gain=-12, pan=-0.1)                              # cocoa pours into the mug
    m.sfx_item(S, "sfx/06_water_onsen/03", 712, gain=-22, pan=-0.2)
    m.sfx_item(S, "sfx/10_cafe_kitchen/05", 745, gain=-17, lp=7000, pan=0.1)                     # a spoon stirs
    m.sfx_item(S, "sfx/06_water_onsen/03", 790, gain=-22, pan=0.2)                              # the marshmallow plops in
    m.sfx_item(S, "sfx/06_water_onsen/03", 815, gain=-26, pan=0.0)
    m.sfx_item(S, "sfx/10_cafe_kitchen/14", 905, gain=-24, pan=0.4, lp=6000)                     # a cook's bell from the counter
    capy(m, S, 930, gain=-17, rate=0.95, pan=-0.2, kind="happy")                                # blissful purr over the steam
    m.sfx_item(S, BIRD + "36", 1085, gain=-24, pan=0.4, lp=6500)                                # the cat at the table

    # ---- fireworks: whistle ahead of the burst, bang slightly after the flash (light is faster than sound)
    rng = np.random.default_rng(5)
    bangs = ["sfx/12_fireworks/04", "sfx/12_fireworks/05", "sfx/12_fireworks/11", "sfx/12_fireworks/03",
             "sfx/12_fireworks/07", "sfx/12_fireworks/09"]
    fw = sorted(int(e["frame"] - 16908) for e in cues[sc]["events"] if e["kind"] == "firework")
    for i, f in enumerate(fw):
        pan = float(rng.uniform(-0.75, 0.75))
        if i % 2 == 0:
            m.sfx_item(S, "sfx/12_fireworks/02", f - 26, ends=f + 2, trim=(0.0, 1.3), gain=-19, pan=pan, fo=0.15, lp=9000)
        m.sfx_item(S, bangs, f, delay=float(rng.uniform(0.18, 0.5)), trim=(0.0, 1.8), gain=-12.5 + float(rng.uniform(-2, 1.5)),
                   pan=pan, lp=float(rng.uniform(6500, 13000)), fo=0.7, vary=0.05, duck=(-2.5, 0.4), verb=("valley", -14))
    # the audience reacts to the biggest volleys: "ooooh", a ripple of applause
    big, last = [], -999
    for f in fw:
        if sum(1 for g in fw if f <= g <= f + 30) >= 2 and f - last > 120 and f < 1800:     # 5 reactions through the show (was 2)
            big.append(f)
            last = f
    ooh = [(6.0, 2.4), (11.3, 2.0), (14.5, 2.0), (2.3, 2.0), (8.6, 2.0), (21.7, 2.0)]
    aah = [(R21 + "04", (5.3, 1.8), -22), (A19 + "26", None, -23), (R21 + "06", (0.0, 1.3), -25), (R21 + "04", (12.6, 2.4), -22),
           (A19 + "26", None, -23), (R21 + "05", (0.5, 1.9), -25)]     # real gasps of a crowd (21/04, 21/06) + wonder (21/05) + the oohs (19/26)
    for i, f in enumerate(big[:7]):
        pan = float(rng.uniform(-0.5, 0.5))
        sp, tr, g = aah[i % len(aah)]
        m.sfx_item(S, sp, f + 14, trim=tr or ooh[i % len(ooh)], gain=g, pan=pan, lp=5500, fo=0.7, verb=("valley", -8))
        if i % 2 == 1:
            m.sfx_item(S, CROWD + "24", f + 70, trim=(0.0, 4.0), gain=-29, pan=-pan, lp=5500, fo=1.2)
    m.sfx_item(S, CROWD + "38", 1290, gain=-14, pan=-0.2, trim=(0.0, 8.0), fo=2.0)
    fc = _evs(cues, sc, "firecracker")[0][0]
    m.sfx_item(S, "sfx/12_fireworks/10", fc - 2, gain=-12, trim=(0.0, 5.0), fo=1.0)             # party poppers
    m.sfx_item(S, "sfx/18_missing_for_film/01", fc + 2, gain=-12)
    m.sfx_item(S, "sfx/12_fireworks/01", fc + 30, gain=-12, trim=(0.0, 2.6), fo=0.8, pan=0.3)
    # ---- the greeting (crowd_aah / bells events): inhale, then bells + crowd; the chimes ring out
    gr = _evs(cues, sc, "crowd_aah")[0][0]
    m.duck_window(S, gr - 40, gr - 4, -7, amb=True)                                             # a held breath before the greeting
    m.sfx_item(S, BELL + "13", gr - 4, gain=-8)
    m.sfx_item(S, BELL + "12", gr, gain=-9)
    m.sfx_item(S, BELL + "32", gr + 3, gain=-14, verb=("hall", -9))
    m.sfx_item(S, CROWD + "22", gr + 2, gain=-9, fo=1.2)
    m.sfx_item(S, A19 + "16", gr + 6, gain=-19, pan=-0.2, fo=1.0)
    m.sfx_item(S, A19 + "13", gr + 18, trim=(0.0, 3.0), gain=-22, pan=0.2, fo=1.0)
    m.sfx_item(S, BELL + "01", gr + 15, gain=-15, pan=-0.2)
    capy(m, S, gr + 24, gain=-12, rate=1.05, pan=-0.2)
    flap(m, S, gr + 30, gain=-14, pan=0.3)
    pigeon(m, S, gr + 52, gain=-14, pan=0.3, k=1)
    fn = _evs(cues, sc, "final_note")[0][0]
    m.sfx_item(S, BELL + "11", fn, gain=-12, verb=("hall", -8))
    m.sfx_item(S, BELL + "10", fn + 60, gain=-17, verb=("hall", -7), fo=1.5)


def apply(m, cues):
    for k in _ck:
        _ck[k] = 0                      # the pools start from the same place on every run (deterministic mix)
    scene1(m, cues)
    scene2(m, cues)
    scene3(m, cues)
    scene4(m, cues)
    scene5(m, cues)
    scene6(m, cues)
