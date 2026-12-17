"""Sound score of the film: which real file plays where.  Only real recordings from sounds/ are used
(music/, songs/, ambience/, sfx/) - nothing is synthesized and files named *generated* are refused.

All frames are SCENE frames (frame 1 = first frame of the scene's clip, 24 fps).  Specs look like
"sfx/09_sled_ski/06": folder inside sounds/ + the number prefix of the file (or a name start for songs/).
gain/volumes are in dB relative to the normalised level of each file (music -20 LUFS, ambience -30 dBFS rms,
sfx peak -6 dBFS).  Executed by tools/mix_soundtrack.py through apply(mix, cues).
"""
import math
import numpy as np

SN = "sfx/09_sled_ski/"
TR = "sfx/14_transitions/"
FS = "sfx/02_footsteps/"
MF = "ambience/03_mountain_forest/"


def _cam(markers):
    """[(frame, name)] -> function frame -> 'c' | 'p' | 'x' (which hero the camera follows)"""
    ms = sorted(markers)

    def who(f):
        nm = "x"
        for fr, name in ms:
            if fr > f:
                break
            nm = name
        low = nm.lower()
        if "_c" in low[-3:] or "capy" in low:
            return "c"
        if "_p" in low[-3:] or "pigeon" in low:
            return "p"
        return "x"

    def kind(f):
        nm = ""
        for fr, name in ms:
            if fr > f:
                break
            nm = name.lower()
        return nm
    return who, kind


# ====================================================================================== scene 1
def scene1(m):
    S = 1
    m.music_item(S, "music/01_china_street/01", at=1, to=2160 + 96, fi=3.0, fo=6.0, lufs=-20,
                 auto=[(1, -7), (950, -7), (1250, 0), (1440, -3), (1850, -3), (2020, 0)])
    m.amb_item(S, "ambience/01_city_night/01", 1, 2290, gain=-4, fi=2.0, fo=4.5)
    m.amb_item(S, "ambience/01_city_night/02", 1, 2160, gain=-12, fi=3.0, fo=0.2, lp=5000)
    m.amb_item(S, "ambience/01_city_night/05", 1, 1250, gain=-8, fi=3.0, fo=5.0)       # passers-by in the prologue
    m.amb_item(S, MF + "07", 1, 2160, gain=-13, fi=3.0, fo=0.2, lp=2500)                  # a breath of wind

    # traffic: ten passes (events car_pass), centred in the 110-frame window, alternating direction
    cars = [122, 262, 312, 472, 1067, 1287, 1313, 1652, 1717, 2022]
    for i, f in enumerate(cars):
        d = 1 if i % 2 == 0 else -1
        m.sfx_item(S, ["sfx/03_city_transport/02"], f, center=f + 55, gain=-7 - 2 * (i % 3), sweep=(-0.85 * d, 0.85 * d),
                   vary=0.05, hp=120, fo=0.25)
    m.sfx_item(S, "sfx/03_city_transport/11", 560, center=650, gain=-13, sweep=(0.9, -0.9), lp=6000, fo=1.0)   # bus
    m.sfx_item(S, "sfx/04_vehicles/02", 400, gain=-21, lp=2200, pan=-0.5)                                   # distant horns
    m.sfx_item(S, "sfx/04_vehicles/01", 985, gain=-22, lp=2200, pan=0.4)
    m.sfx_item(S, "sfx/16_birds_animals/09", 36, gain=-14, pan=-0.3, lp=7000)                                # pigeons flutter (opening crane)
    m.sfx_item(S, "sfx/05_doors/21", 410, gain=-19, pan=-0.6)                                               # shop bell
    m.sfx_item(S, "sfx/05_doors/22", 1105, gain=-19, pan=0.55)

    # pedestrians on both pavements (events steps)
    ped = [(12, 696, -0.55), (202, 938, 0.5), (352, 930, -0.4), (552, 1288, 0.6), (902, 1480, -0.5),
           (1402, 2033, 0.45), (1572, 2256, -0.6)]
    for i, (a, b, pan) in enumerate(ped):
        m.sfx_item(S, FS + ("04" if i % 2 else "01"), a, loop_to=b, pan=pan, gain=-23, lp=3500, fi=1.5, fo=2.0, norm="rms")

    # the taxi: arrives (backtimed so it stops at 1847), idles, heroes walk, door, they board
    m.sfx_item(S, "sfx/03_city_transport/07", 1500, ends=1847, gain=-5, lp=7000, fi=0.6, fo=0.4, duck=(-4, 3.0))
    m.sfx_item(S, "sfx/04_vehicles/09", 1840, loop_to=2160 + 62, gain=-17, lp=450, hp=40, fi=1.5, fo=1.0, norm="rms")
    m.sfx_item(S, FS + "01", 1843, loop_to=1983, gain=-10, fi=0.3, fo=0.5)
    m.sfx_item(S, "sfx/04_vehicles/05", 1852, gain=-6, duck=(-3, 1.0))                                      # taxi door / getting in
    m.sfx_item(S, "sfx/03_city_transport/05", 2040, gain=-4, duck=(-4, 1.5))                                 # door slam


# ====================================================================================== scene 2
def scene2(m, cues):
    S = 2
    m.music_item(S, "music/02_onsen/01", at=1, to=1230, fi=4.0, fo=4.5, lufs=-20)
    m.music_item(S, "music/02_onsen/07", at=1120, to=2140, src_in=3.0, fi=5.0, fo=5.0, lufs=-21)
    m.music_item(S, "music/02_onsen/06", at=2060, to=3600 + 72, fi=5.0, fo=4.0, lufs=-19,
                 auto=[(2060, 0), (2800, 0), (2852, -28), (2874, -28), (2902, 0), (3300, 0), (3580, 3)])

    m.amb_item(S, "ambience/02_onsen_water/02", 1, 3672, gain=-6, fi=7.0, fo=4.0)
    m.amb_item(S, "ambience/02_onsen_water/01", 200, 3672, gain=-9, fi=8.0, fo=4.0)
    m.amb_item(S, "sfx/16_birds_animals/21", 1, 3672, gain=-15, fi=6.0, fo=4.0, lp=9000)
    m.amb_item(S, MF + "07", 1130, 2070, gain=-8, fi=4.0, fo=4.0, lp=3000)                   # fly-over breeze
    m.amb_item(S, "sfx/06_water_onsen/02", 561, 1100, gain=-10, fi=3.0, fo=3.0, lp=2500, pan=0.4)   # the big pool bubbling
    m.amb_item(S, "sfx/06_water_onsen/02", 2001, 3300, gain=-13, fi=3.0, fo=4.0, lp=2500, pan=0.4)
    m.amb_item(S, MF + "06", 3301, 3672, gain=-4, fi=4.0, fo=3.0)                             # rising into the steam

    # taxi drives away (event taxi_leave 60..190)
    m.sfx_item(S, "sfx/03_city_transport/09", 44, gain=-6, lp=6000)
    m.sfx_item(S, "sfx/03_city_transport/02", 90, center=170, gain=-7, sweep=(-0.4, 0.95), lp=8000, duck=(-3, 1.0))
    m.sfx_item(S, "sfx/05_doors/07", 285, gain=-8, pan=-0.2)                                  # shoji slides
    m.sfx_item(S, FS + "11", 291, loop_to=481, gain=-15, hp=200, lp=4500, fi=0.4, fo=0.7)    # wet deck steps
    m.sfx_item(S, "sfx/18_missing_for_film/09", 563, gain=-5, duck=(-5, 1.0), pan=0.3)       # splash into the water
    m.sfx_item(S, "sfx/06_water_onsen/09", 569, gain=-9, pan=0.35)
    for k, f in enumerate((741, 764, 790, 827)):
        m.sfx_item(S, "sfx/06_water_onsen/01", f, gain=-15 + (k % 2), pan=0.5 - 0.2 * k, vary=0.12)
    m.sfx_item(S, "sfx/16_birds_animals/38", 1030, gain=-13, rate=0.8, lp=2500, pan=0.2)    # capybara contented rumble
    m.sfx_item(S, FS + "01", 881, loop_to=1021, gain=-11, fi=0.3, fo=0.5)
    m.sfx_item(S, "sfx/15_impacts_foley/11", 1134, gain=-6)                                   # poncho + hat appear
    m.sfx_item(S, TR + "09", 1128, gain=-12)
    m.sfx_item(S, FS + "03", 2160, loop_to=2330, gain=-12, fi=0.3, fo=0.6)
    m.sfx_item(S, "sfx/07_camera/10", 2331, gain=-12, trim=(0.0, 2.5))                       # tripod / camera setup
    m.sfx_item(S, "sfx/16_birds_animals/08", 2545, gain=-9, pan=-0.3, trim=(0.0, 3.0))       # pigeon coo
    m.sfx_item(S, "sfx/10_cafe_kitchen/08", 2700, gain=-9)                                    # mug on the table
    # self-timer ticks accelerate until the flash
    t, dt = 2681.0, 24.0
    while t < 2866:
        m.sfx_item(S, "sfx/13_bells_chimes/30", int(t), gain=-15, vary=0.04)
        t += dt
        dt = max(6.0, dt * 0.82)
    m.sfx_item(S, "sfx/07_camera/02", 2871, gain=-2, duck=(-8, 0.5))                           # flash click
    m.sfx_item(S, "sfx/18_missing_for_film/01", 2871, gain=-9)
    m.sfx_item(S, "sfx/07_camera/08", 2873, gain=-7)
    m.sfx_item(S, "sfx/07_camera/04", 2878, gain=-11, trim=(0.0, 1.2))
    m.sfx_item(S, "sfx/16_birds_animals/38", 2901, gain=-14, rate=0.85, lp=2500, pan=-0.2)   # capybara after the photo
    m.sfx_item(S, "sfx/11_crowd_people/29", 2997, gain=-9)                                   # cheer right after the 5 s photo
    m.sfx_item(S, "sfx/11_crowd_people/02", 3006, gain=-15, pan=0.3)
    m.sfx_item(S, "sfx/13_bells_chimes/10", 3141, gain=-14)
    m.sfx_item(S, TR + "05", 3480, ends=3585, gain=-5)                                        # whoosh up into the steam
    m.sfx_item(S, TR + "07", 3500, gain=-10, duck=(-3, 0.5))


# ====================================================================================== scene 3
def scene3(m):
    S = 3
    m.music_item(S, "music/03_cablecar/09", at=1, to=2424, fi=3.0, fo=5.0, lufs=-21)
    m.amb_item(S, MF + "01", 1, 700, gain=-1, fi=2.0, fo=6.0)
    m.amb_item(S, MF + "05", 1, 2472, gain=-11, fi=4.0, fo=4.0)
    m.amb_item(S, MF + "09", 230, 2472, gain=-5, fi=8.0, fo=4.0)
    m.amb_item(S, "sfx/11_crowd_people/32", 701, 2060, gain=-23, fi=6.0, fo=6.0, lp=2500, pan=0.35)    # the resort far below
    m.amb_item(S, "sfx/11_crowd_people/48", 1100, 2100, gain=-27, fi=5.0, fo=6.0, lp=2000, pan=-0.4)
    m.amb_item(S, "sfx/08_lift_gondola/01", 400, 2200, gain=-17, fi=8.0, fo=8.0, lp=320)           # lift machinery hum

    m.sfx_item(S, FS + "01", 151, loop_to=241, gain=-12, fi=0.3, fo=0.5)
    m.sfx_item(S, "sfx/15_impacts_foley/10", 335, gain=-9, trim=(0.0, 1.4))                    # hopping onto the seat
    m.sfx_item(S, "sfx/05_doors/20", 345, gain=-6)                                              # safety bar
    m.sfx_item(S, "sfx/08_lift_gondola/08", 352, gain=-13)
    for k, f in enumerate((560, 790, 1020, 1250, 1480, 1730, 1960, 2160)):                    # tower sheaves
        m.sfx_item(S, "sfx/08_lift_gondola/08", f, gain=-13, hp=150, vary=0.06, pan=0.15 * (1 if k % 2 else -1))
        m.sfx_item(S, "sfx/08_lift_gondola/09", f, center=f, gain=-18, lp=3000)
    for k, f in enumerate((760, 905, 1190, 1325, 1565, 1810, 1940)):                         # skiers & boarders below
        d = 1 if k % 2 else -1
        m.sfx_item(S, [SN + "03", SN + "05", TR + "18"], f, center=f, gain=-19, lp=3800, sweep=(-0.6 * d, 0.6 * d), vary=0.08)
    m.sfx_item(S, "sfx/13_bells_chimes/01", 1101, gain=-17, pan=0.3)                           # gingerbread house
    m.sfx_item(S, "sfx/08_lift_gondola/11", 2001, gain=-13, lp=5000)                             # top station
    m.sfx_item(S, TR + "23", 2200, ends=2392, gain=-6)                                         # rise into the snowfall
    m.sfx_item(S, "sfx/01_snow_wind/05", 2260, center=2330, gain=-9)


# ====================================================================================== scene 4
def scene4(m, cues):
    S = 4
    c4 = cues["04_Sledding"]
    air = [(a, b) for a, b, h in c4["air"]]
    m.music_item(S, "music/04_sledding/03", at=1, to=655, fi=2.0, fo=3.0, lufs=-20)
    m.music_item(S, "music/04_sledding/01", at=600, to=2233, src_in=8.0, fi=3.0, fo=0.12, lufs=-20,
                 auto=[(600, 0), (1655, 0), (1669, -13), (1699, -13), (1710, 0)])
    m.music_item(S, "music/04_sledding/05", at=2290, to=2880 + 72, fi=3.5, fo=5.0, lufs=-20)

    m.amb_item(S, MF + "02", 1, 760, gain=-3, fi=2.0, fo=5.0)                                  # the summit plateau
    m.amb_item(S, "sfx/13_bells_chimes/02", 1, 620, gain=-23, fi=3.0, fo=4.0, lp=6000)         # shop bells
    m.amb_item(S, "sfx/11_crowd_people/33", 1, 600, gain=-21, fi=3.0, fo=4.0, lp=3500, pan=-0.4)
    m.amb_item(S, MF + "03", 1, 2952, gain=-4, fi=3.0, fo=4.0)
    m.amb_item(S, "sfx/08_lift_gondola/02", 2400, 2952, gain=-20, fi=5.0, fo=4.0, lp=250)     # lower gondola station

    m.sfx_item(S, FS + "01", 151, loop_to=291, gain=-12, fi=0.3, fo=0.5)
    m.sfx_item(S, "sfx/15_impacts_foley/10", 336, gain=-10, trim=(0.0, 1.5))                  # sled slides out of the rack
    m.sfx_item(S, SN + "06", 400, gain=-6)                                                      # and flops onto the snow
    m.sfx_item(S, SN + "01", 405, loop_to=500, gain=-13, hp=300, lp=4000, fi=0.3, fo=0.6, norm="rms")   # dragged to the start
    m.sfx_item(S, FS + "02", 600, loop_to=692, gain=-10, rate=1.2, fi=0.2, fo=0.3)             # the push-off run
    # the long run: runner hiss + rumble + wind, level follows speed and shot size
    spd = [(690, -19), (780, -9), (1000, -8), (1460, -8), (1761, -7), (1990, -8), (2180, -10), (2230, -15)]
    m.sfx_item(S, SN + "01", 690, loop_to=2236, gain=-9, hp=450, lp=5500, fi=1.5, fo=0.3, norm="rms", xfade=0.8, auto=spd)
    m.sfx_item(S, SN + "02", 690, loop_to=2236, gain=-15, lp=1100, fi=1.5, fo=0.3, norm="rms", xfade=0.6, auto=spd)
    m.sfx_item(S, "sfx/01_snow_wind/01", 700, loop_to=2236, gain=-14, fi=2.5, fo=0.3, norm="rms", auto=spd)
    # kickers (frames measured from the animation): take-off swoosh, air, landing thump
    for k, (a, b) in enumerate(air):
        if k == 2:
            m.sfx_item(S, TR + "25", a - 90, ends=b, gain=-8, duck=(-6, 1.0))                  # big air: whoosh -> hit on landing
            m.sfx_item(S, "sfx/15_impacts_foley/03", b, gain=-13)
        elif k == 1:
            m.sfx_item(S, TR + "13", a - 4, gain=-8)                                           # spin jump
        else:
            m.sfx_item(S, SN + "05", a - 6, gain=-8)
        m.sfx_item(S, SN + "07", b, gain=-6)
        m.sfx_item(S, SN + "06", b + 1, gain=-9)
    # carving swooshes on the bends
    last = -999
    for f, sgn, a in c4["carves"]:
        if any(x - 40 <= f <= y + 40 for x, y in air) or f - last < 60:
            continue
        last = f
        m.sfx_item(S, [TR + "01", TR + "02", TR + "03", TR + "18", TR + "22"], f, center=f, gain=-16,
                   sweep=(-0.4 * sgn, 0.4 * sgn), lp=7000, vary=0.07)
    # the crash into the snow bank (E0 = 2230)
    m.sfx_item(S, "sfx/15_impacts_foley/06", 2229, gain=-3)
    m.sfx_item(S, SN + "07", 2231, gain=-5)
    m.sfx_item(S, SN + "08", 2236, gain=-11)
    m.sfx_item(S, "sfx/18_missing_for_film/12", 2300, gain=-9)                                   # heroes giggle
    m.sfx_item(S, "sfx/11_crowd_people/34", 2306, gain=-15, pan=0.3)
    m.sfx_item(S, "sfx/11_crowd_people/35", 2316, gain=-17, pan=-0.3)
    m.sfx_item(S, SN + "01", 2330, loop_to=2446, gain=-15, hp=400, lp=3500, fi=0.3, fo=0.5, norm="rms")   # pushing the sled to the rack
    m.sfx_item(S, FS + "01", 2335, loop_to=2505, gain=-12, fi=0.3, fo=0.6)
    m.sfx_item(S, "sfx/15_impacts_foley/01", 2475, gain=-11)                                    # sled leaned on the rack
    m.sfx_item(S, "sfx/08_lift_gondola/06", 2492, gain=-6)                                      # cabin door opens
    m.sfx_item(S, "sfx/08_lift_gondola/11", 2602, gain=-7)                                      # ...and closes
    m.sfx_item(S, "sfx/08_lift_gondola/05", 2603, gain=-10)
    m.sfx_item(S, "sfx/08_lift_gondola/03", 2640, gain=-10, lp=6000)                           # cabin leaves the station
    m.sfx_item(S, "sfx/08_lift_gondola/09", 2665, gain=-15, lp=4000)
    m.sfx_item(S, "sfx/08_lift_gondola/08", 2700, gain=-17)


# ====================================================================================== scene 5
def scene5(m, cues):
    S = 5
    c5 = cues["05_SkiDescent"]
    who, kind = _cam(c5["markers"])
    # ---- music: ascent + summit (Journey), the big song for the descent (Carol, whole: its quiet breakdown (~122-138 s)
    #      is the run-up to the arch and the "drop" at 140 s lands on the lip at ~4646; the music slows down with the
    #      slow motion over F_X +- 80 = 4620..4780), the quiet carol for the dusk
    E = 70                                                    # the run-out behind the finish gate is longer: the arrival (F_END) is at 5400 instead of 5330
    ARCH_LIP, ARCH_X, ARCH_LAND, SLOW_A, SLOW_B = 4633, 4700, 4767, 4620, 4780   # capybara: take-off / landing; pigeon: kicker 4667 .. landing 4735
    m.music_item(S, "songs/⭐", at=1, to=1400, src_in=118.0, fi=4.0, fo=6.5, lufs=-21, gain=-1)
    m.music_item(S, "songs/Carol", at=1280, to=5330 + E, slow=(SLOW_A, SLOW_B, 0.55), fi=6.5, fo=5.0, lufs=-19, gain=1.5,
                 auto=[(1280, -4), (1500, 0), (4560, 0), (4650, 2.0), (5100, 1.0), (5300 + E, 0)])
    m.music_item(S, "songs/Silent", at=5200 + E, to=5990, fi=6.5, fo=4.5, lufs=-21, gain=-1)

    # ---- ambience
    m.amb_item(S, "sfx/08_lift_gondola/02", 1, 345, gain=-8, fi=2.0, fo=3.5, lp=700)         # inside the cabin
    m.amb_item(S, "sfx/01_snow_wind/11", 1, 345, gain=-8, fi=2.0, fo=3.5)
    m.amb_item(S, MF + "04", 290, 1010, gain=-3, fi=3.5, fo=3.5)                             # blizzard along the lift
    m.amb_item(S, "sfx/08_lift_gondola/02", 345, 940, gain=-19, fi=3.0, fo=4.0, lp=400)
    m.amb_item(S, MF + "02", 940, 1380, gain=-2, fi=3.0, fo=5.0)                             # summit gale
    m.amb_item(S, "sfx/01_snow_wind/12", 960, 1300, gain=-10, fi=3.0, fo=4.0)
    m.amb_item(S, "sfx/01_snow_wind/01", 1300, 5340 + E, gain=-9, fi=4.0, fo=4.0)
    m.amb_item(S, MF + "05", 1300, 4750, gain=-9, fi=4.0, fo=6.0)
    m.amb_item(S, MF + "08", 4600, 6000, gain=-8, fi=7.0, fo=3.0)                            # dusk, forest hum, birds
    m.amb_item(S, "sfx/11_crowd_people/50", 5480 + E, 6000, gain=-28, fi=6.0, fo=3.0, lp=2500)  # village below
    m.sfx_item(S, "sfx/13_bells_chimes/28", 5521 + E, gain=-22, lp=5000, trim=(0.0, 14.0), fo=3.0)  # distant church bell

    # ---- gondola ride: sheaves at the seven towers, stop, doors
    tw = [f for f, _, _ in c5.get("towers_cab", []) if f > 60] or [120, 250, 380, 510, 640, 770, 860]
    for k, f in enumerate(tw):
        m.sfx_item(S, "sfx/08_lift_gondola/08", f, gain=-11, hp=140, vary=0.06, pan=0.2 * (1 if k % 2 else -1))
        m.sfx_item(S, "sfx/08_lift_gondola/09", f, center=f, gain=-17, lp=3500)
    m.sfx_item(S, "sfx/08_lift_gondola/11", 930, gain=-8)
    m.sfx_item(S, "sfx/08_lift_gondola/06", 960, gain=-6)
    m.sfx_item(S, FS + "03", 950, loop_to=1075, gain=-12, fi=0.3, fo=0.6)                       # out of the doors, to the rack
    m.sfx_item(S, SN + "06", 1091, gain=-10)                                                    # taking the gear from the rack
    m.sfx_item(S, "sfx/15_impacts_foley/18", 1091, gain=-15)
    m.sfx_item(S, SN + "06", 1095, gain=-12, pan=0.3)
    m.sfx_item(S, FS + "03", 1100, loop_to=1205, gain=-13, fi=0.3, fo=0.6)                       # carrying it to the start gate
    m.sfx_item(S, SN + "06", 1200, gain=-10)                                                    # putting it down
    m.sfx_item(S, "sfx/15_impacts_foley/18", 1209, gain=-14)
    m.sfx_item(S, "sfx/05_doors/20", 1275, gain=-8)                                             # bindings
    m.sfx_item(S, "sfx/18_missing_for_film/01", 1278, gain=-10)
    m.sfx_item(S, "sfx/05_doors/20", 1289, gain=-11, pan=0.3)
    m.sfx_item(S, SN + "03", 1296, gain=-8, duck=(-3, 0.5))                                    # push off

    # ---- the descent: board/ski hiss follows the shot
    def shot_gain(f):
        k = kind(f)
        if any(s in k for s in ("drone", "wide")):
            return -7.0
        if any(s in k for s in ("static", "low")):
            return -3.0
        return 0.0
    keys = []
    for f in range(1300, 5340 + E, 40):
        keys.append((f, -9.0 + shot_gain(f) - 8.0 * math.sin(math.pi * min(1.0, max(0.0, (f - SLOW_A) / (SLOW_B - SLOW_A)))) ** 2))
    keys = [(1300, -22), (1360, keys[2][1])] + keys[3:] + [(5330 + E, -9), (5345 + E, -24)]
    m.sfx_item(S, SN + "01", 1330, loop_to=5345 + E, gain=-4, hp=500, lp=6500, fi=2.0, fo=0.5, norm="rms", xfade=0.8, auto=keys)
    m.sfx_item(S, SN + "02", 1330, loop_to=5345 + E, gain=-12, lp=1300, fi=2.0, fo=0.5, norm="rms", xfade=0.6, auto=keys)

    # carving swooshes per hero (loud when the camera is on that hero)
    pool = [TR + "01", TR + "02", TR + "03", TR + "18", TR + "22", TR + "06"]
    for hero, tag, side in (("capy", "c", -0.25), ("pigeon", "p", 0.25)):
        last = -999
        for f, sgn, a in c5[hero]["carves"]:
            if f < 1330 or f > 5330 + E or f - last < 55 or SLOW_A - 40 <= f <= SLOW_B:
                continue
            last = f
            on = who(f) == tag
            m.sfx_item(S, pool, f, center=f, gain=-12 if on else -22, sweep=(side - 0.45 * sgn, side + 0.45 * sgn),
                       lp=7500 if on else 4500, vary=0.08)
    # jumps (frames measured from the animation); the big kicker is scored by hand below
    for hero, tag in (("capy", "c"), ("pigeon", "p")):
        for a, b, h in c5[hero]["air"]:
            if SLOW_A - 40 <= a <= SLOW_B:
                continue
            on = who(a) == tag
            off = 0 if on else -9
            m.sfx_item(S, TR + "17", a - 5, gain=-9 + off, pan=-0.2 if tag == "c" else 0.2)
            m.sfx_item(S, SN + "07", b, gain=-6 + off)
            m.sfx_item(S, SN + "06", b + 1, gain=-9 + off)
    # the arch (slow motion): the pigeon spins in the tunnel, the capybara flips over its roof (lip 4633, apex 4700, landing 4767)
    m.sfx_item(S, TR + "04", ARCH_LIP - 90, ends=ARCH_LIP, gain=-9)
    m.sfx_item(S, TR + "25", ARCH_LIP - 50, ends=ARCH_LIP + 4, gain=-7)
    m.sfx_item(S, TR + "17", ARCH_LIP - 4, gain=-8, rate=0.85, pan=-0.2)
    m.sfx_item(S, TR + "13", ARCH_LIP + 16, gain=-8, rate=0.7)
    m.sfx_item(S, TR + "14", ARCH_X - 10, center=ARCH_X + 14, gain=-10, sweep=(-0.4, 0.4), rate=0.7)
    m.sfx_item(S, TR + "13", ARCH_X - 6, gain=-14, rate=0.6, pan=0.15)                          # the pigeon slips through the groove
    m.sfx_item(S, "sfx/15_impacts_foley/03", ARCH_LAND, gain=-9, duck=(-5, 1.5))
    m.sfx_item(S, SN + "07", ARCH_LAND + 1, gain=-4, rate=0.8)
    m.sfx_item(S, SN + "06", ARCH_LAND + 2, gain=-7, rate=0.8)

    # ---- arrival in the village
    m.sfx_item(S, SN + "07", 5332 + E, gain=-7)
    m.sfx_item(S, SN + "08", 5336 + E, gain=-13)
    m.sfx_item(S, SN + "07", 5346 + E, gain=-11, pan=0.4)
    m.sfx_item(S, FS + "01", 5388 + E, loop_to=5678 + E, gain=-12, fi=0.4, fo=0.8)
    m.sfx_item(S, "sfx/15_impacts_foley/18", 5430 + E, gain=-13)                                     # gear thrown down
    m.sfx_item(S, SN + "06", 5431 + E, gain=-9)
    m.sfx_item(S, "sfx/15_impacts_foley/19", 5462 + E, gain=-14)
    m.sfx_item(S, SN + "06", 5463 + E, gain=-10)
    m.sfx_item(S, TR + "07", 5815, gain=-14)


# ====================================================================================== scene 6
def scene6(m, cues):
    S = 6
    m.music_item(S, "music/06_market_cafe/07", at=1, to=640, fi=3.0, fo=7.0, lufs=-20, gain=-1)
    m.music_item(S, "songs/O Holy", ends=2026, from_f=545, fi=8.0, fo=2.2, lufs=-20, gain=1.0,
                 auto=[(545, 0), (1000, 0.5), (1400, 1.0), (1826, 1.5), (1990, 1.5)])

    m.amb_item(S, "ambience/04_market_cafe/08", 1, 1100, gain=-6, fi=2.0, fo=5.0, lp=7500)
    m.amb_item(S, "ambience/04_market_cafe/05", 1, 700, gain=-11, fi=2.0, fo=5.0, hp=200, lp=5000)
    m.amb_item(S, "ambience/05_fireplace/01", 481, 2060, gain=-19, fi=4.0, fo=3.0, lp=9000)  # cosy veranda
    m.amb_item(S, "ambience/04_market_cafe/07", 481, 1650, gain=-14, fi=5.0, fo=6.0, lp=3500)
    m.amb_item(S, "ambience/04_market_cafe/05", 1000, 1900, gain=-15, fi=6.0, fo=4.0, lp=3000, pan=-0.3)   # town watching the sky
    m.amb_item(S, MF + "07", 600, 2060, gain=-15, fi=5.0, fo=3.0, lp=3500)
    m.sfx_item(S, "sfx/13_bells_chimes/22", 200, gain=-20, lp=5000)
    m.sfx_item(S, "sfx/13_bells_chimes/22", 1020, gain=-24, lp=4500, pan=0.3)

    m.sfx_item(S, FS + "01", 91, loop_to=481, gain=-12, fi=0.4, fo=0.8, lp=4500)
    m.sfx_item(S, "sfx/10_cafe_kitchen/12", 331, loop_to=480, gain=-23, fi=1.0, fo=1.5, lp=6000, pan=-0.6, norm="rms")
    m.sfx_item(S, "sfx/10_cafe_kitchen/02", 345, gain=-17, pan=0.4)
    m.sfx_item(S, "sfx/13_bells_chimes/01", 365, gain=-17, pan=-0.2)
    m.sfx_item(S, "sfx/11_crowd_people/05", 380, gain=-21, pan=0.5, lp=4500)
    m.sfx_item(S, FS + "05", 481, loop_to=562, gain=-13, fi=0.2, fo=0.5)                          # up the wooden steps
    for f, k in ((488, "05"), (509, "06"), (531, "07"), (550, "05")):
        m.sfx_item(S, "sfx/18_missing_for_film/" + k, f, gain=-12, vary=0.08)
    m.sfx_item(S, "sfx/10_cafe_kitchen/08", 605, gain=-9)                                          # mugs
    m.sfx_item(S, "sfx/10_cafe_kitchen/09", 628, gain=-12, pan=0.2)
    m.sfx_item(S, "sfx/06_water_onsen/03", 712, gain=-22, pan=-0.2)
    m.sfx_item(S, "sfx/06_water_onsen/03", 790, gain=-24, pan=0.2)

    # fireworks: whistle ahead of the burst, bang slightly after the flash (light is faster than sound)
    rng = np.random.default_rng(5)
    bangs = ["sfx/12_fireworks/04", "sfx/12_fireworks/05", "sfx/12_fireworks/11", "sfx/12_fireworks/03",
             "sfx/12_fireworks/07", "sfx/12_fireworks/09"]
    fw = sorted(int(e["frame"] - 16908) for e in cues["06_Market_Cafe"]["events"] if e["kind"] == "firework")
    for i, f in enumerate(fw):
        pan = float(rng.uniform(-0.75, 0.75))
        if i % 2 == 0:
            m.sfx_item(S, "sfx/12_fireworks/02", f - 26, ends=f + 2, trim=(0.0, 1.3), gain=-17, pan=pan, fo=0.15, lp=9000)
        m.sfx_item(S, bangs, f, delay=float(rng.uniform(0.18, 0.5)), trim=(0.0, 1.8), gain=-10.5 + float(rng.uniform(-2, 1.5)),
                   pan=pan, lp=float(rng.uniform(6500, 13000)), fo=0.7, vary=0.05, duck=(-2.5, 0.4))
    m.sfx_item(S, "sfx/11_crowd_people/38", 1290, gain=-14, pan=-0.2, trim=(0.0, 8.0), fo=2.0)
    m.sfx_item(S, "sfx/12_fireworks/10", 1758, gain=-12, trim=(0.0, 5.0), fo=1.0)                  # party poppers
    m.sfx_item(S, "sfx/18_missing_for_film/01", 1762, gain=-12)
    m.sfx_item(S, "sfx/12_fireworks/01", 1790, gain=-12, trim=(0.0, 2.6), fo=0.8, pan=0.3)
    # the greeting
    m.sfx_item(S, "sfx/13_bells_chimes/13", 1826, gain=-8)
    m.sfx_item(S, "sfx/13_bells_chimes/12", 1830, gain=-9)
    m.sfx_item(S, "sfx/13_bells_chimes/32", 1833, gain=-14)
    m.sfx_item(S, "sfx/11_crowd_people/22", 1832, gain=-9, fo=1.2)
    m.sfx_item(S, "sfx/13_bells_chimes/01", 1845, gain=-15, pan=-0.2)
    m.sfx_item(S, "sfx/13_bells_chimes/11", 1884, gain=-12)


def apply(m, cues):
    scene1(m)
    scene2(m, cues)
    scene3(m)
    scene4(m, cues)
    scene5(m, cues)
    scene6(m, cues)
