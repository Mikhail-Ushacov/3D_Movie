"""Camera plan of scene 1 as plain data (no bpy) - used by scene_01_city.py and by tools/crowd_check.py.

Twelve long shots instead of twenty short ones: neighbouring short shots are merged into continuous spline moves,
the remaining cuts are motivated (new place / new subject).  All frames are story frames.
"""
from core.continuity import TAXI_SCALE, door_closeup

TAXI_STOP = (-0.78, -0.35, 0.0)


def _tl(lx, ly, lz, T=TAXI_SCALE):
    return (TAXI_STOP[0] + lx * T, TAXI_STOP[1] + ly * T, TAXI_STOP[2] + lz * T)


_cam_end, _tgt_end = door_closeup(TAXI_STOP, TAXI_SCALE)

SHOTS = [
    # 1. the street wakes up: one long glide down the right pavement (was 3 shots)
    dict(f0=-1151, f1=-840,
         cam=[(-1151, (1.30, 11.5, 0.30)), (-1000, (1.28, 9.0, 0.24)), (-840, (1.25, 6.4, 0.14))],
         tgt=[(-1151, (0.0, 4.5, 0.25)), (-1000, (-0.6, 3.2, 0.22)), (-840, (0.0, 3.4, 0.55))],
         lens=[(-1151, 24), (-1000, 26), (-840, 22)], fstop=6.0),
    # 2a. a SHORT glide past the shops (was a 207-frame drift where the lamp posts kept sweeping through the frame)
    dict(f0=-839, f1=-750,
         cam=[(-839, (1.20, 3.2, 0.14)), (-815, (1.20, 2.6, 0.26)), (-790, (1.22, 1.9, 0.30)), (-750, (1.22, 1.0, 0.30))],
         tgt=[(-839, (-1.55, 1.4, 0.30)), (-790, (-1.55, 0.8, 0.28)), (-750, (-1.55, 0.2, 0.26))],
         lens=[(-839, 34), (-750, 36)], fstop=6.0),
    # 2b. cut: low on the centre line of the road, looking up the street while traffic whooshes past, slow push-in
    dict(f0=-749, f1=-632,
         cam=[(-749, (0.0, -3.9, 0.09)), (-632, (0.0, -3.1, 0.13))],
         tgt=[(-749, (0.0, 5.0, 0.20)), (-632, (-0.25, 3.5, 0.22))],
         lens=[(-749, 28), (-632, 32)], fstop=8.0),
    # 3. across the road from the left pavement
    dict(f0=-631, f1=-528,
         # (camera moved back from x=-1.25,y=-1.6: the lamp post (-1.02,-1.75) stood right in the line of sight)
         cam=[(-631, (-1.36, -2.2, 0.13)), (-528, (-1.36, -2.8, 0.13))],
         tgt=[(-631, (1.65, -1.7, 0.30)), (-528, (1.65, -2.2, 0.30))],
         lens=[(-631, 34), (-528, 34)], fstop=6.0),
    # 4. high crane swoops down to the heroes (was 4 shots, one of them only 32 frames long)
    dict(f0=-527, f1=-190,
         cam=[(-527, (0.80, 9.5, 1.50)), (-470, (0.40, 7.5, 1.10)), (-423, (-0.45, 5.6, 0.55)), (-370, (-1.08, 4.5, 0.16)),
              (-320, (-1.08, 3.8, 0.16)), (-270, (-0.50, 1.9, 0.32)), (-230, (-0.45, 1.3, 0.36)), (-190, (-0.75, 0.7, 0.26))],
         tgt=[(-527, (0.0, 3.0, 0.25)), (-470, (0.0, 2.6, 0.25)), (-423, (-0.8, 1.8, 0.22)), (-370, (-1.35, 1.0, 0.18)),
              (-320, (-1.35, 0.6, 0.18)), (-270, (-1.2, -0.5, 0.12)), (-190, (-1.2, -0.5, 0.10))],
         lens=[(-527, 26), (-320, 32), (-270, 28), (-190, 30)], fstop=6.0,
         fstop_keys=[(-527, 6.0), (-320, 6.0), (-250, 5.0), (-190, 5.0)]),
    # 5. close-up on the heroes
    dict(f0=-189, f1=-90,
         cam=[(-189, (-0.85, -0.05, 0.10)), (-90, (-0.90, -0.15, 0.09))],
         tgt=[(-189, (-1.22, -0.50, 0.07)), (-90, (-1.22, -0.50, 0.07))],
         lens=[(-189, 42), (-90, 42)], fstop=4.0),
    # 6. the billboard (seen from the FRONT, over the heroes' shoulders) -> pan down to the heroes (was 2 shots)
    dict(f0=-89, f1=110,
         cam=[(-89, (-0.62, 0.05, 0.10)), (-20, (-0.66, 0.08, 0.10)), (30, (-0.78, 0.10, 0.10)), (110, (-0.90, 0.10, 0.10))],
         tgt=[(-89, (-1.17, -1.08, 0.42)), (-20, (-1.17, -0.95, 0.32)), (30, (-1.20, -0.62, 0.15)), (110, (-1.22, -0.50, 0.08))],
         lens=[(-89, 26), (-20, 28), (30, 34), (110, 36)], fstop=6.0, fstop_keys=[(-89, 6.0), (110, 4.5)]),
    # 7. the heroes look down the street
    dict(f0=111, f1=260,
         cam=[(111, (-1.28, 0.90, 0.10)), (260, (-1.30, 0.70, 0.10))],
         tgt=[(111, (-0.2, -3.5, 0.12)), (260, (-0.2, -4.0, 0.12))],
         lens=[(111, 28), (260, 28)], fstop=6.0),
    # 8. slow half-orbit round the heroes (was 2 shots)
    dict(f0=261, f1=520,
         cam=[(261, (-0.95, -0.02, 0.10)), (330, (-0.80, -0.30, 0.10)), (400, (-0.74, -0.62, 0.09)),
              (460, (-0.88, -0.92, 0.08)), (520, (-1.10, -0.80, 0.08))],
         tgt=[(261, (-1.19, -0.60, 0.15)), (330, (-1.20, -0.55, 0.12)), (400, (-1.21, -0.50, 0.09)), (520, (-1.21, -0.50, 0.09))],
         lens=[(261, 26), (330, 28), (400, 34), (460, 40), (520, 44)], fstop=5.0, fstop_keys=[(261, 5.0), (520, 4.0)]),
    # 9. walk south along the left pavement towards the taxi (was 2)
    dict(f0=521, f1=760,
         cam=[(521, (-1.30, 1.6, 0.16)), (580, (-1.22, 1.25, 0.17)), (640, (-1.15, 0.90, 0.18)), (700, (-1.22, 0.45, 0.18)),
              (760, (-1.28, 0.15, 0.18))],
         tgt=[(521, (-0.5, 2.0, 0.14)), (640, (-0.6, 1.1, 0.14)), (700, (-0.7, 0.3, 0.14)), (760, (-0.78, -0.28, 0.12))],
         lens=[(521, 30), (760, 28)], fstop=6.0, fstop_keys=[(521, 6.0), (760, 5.0)]),
    # 10. boarding the taxi
    dict(f0=761, f1=855,
         cam=[(761, (-1.35, -0.70, 0.17)), (855, (-1.32, -0.62, 0.20))],
         tgt=[(761, (-0.93, -0.20, 0.10)), (855, (-0.85, -0.22, 0.13))],
         lens=[(761, 30), (855, 30)], fstop=4.5),
    # 11. the door closes, push in on the handle (match cut to scene 2)
    dict(f0=856, f1=1008,
         # (starts on the pavement, x=-1.30: the old start x=-1.52 was INSIDE the shop wall behind it)
         cam=[(856, _tl(-0.335, -0.10, 0.11)), (1008, _cam_end)],
         tgt=[(856, _tl(-0.10, 0.06, 0.09)), (1008, _tgt_end)],
         lens=[(856, 30), (1008, 30)], fstop=11.0, seed=5, shake=0.0004, clamp=False),
]
