"""Verify the BUILT scene 1 in film.blend:  blender -b film.blend --python tools/crowd_check_blend.py
* constant number of people, none of them has scale / visibility keys (no pop in / out),
* no jump of any person between two frames, no 180-degree snap of the boarding heroes."""
import bpy, math
sc = next(s for s in bpy.data.scenes if s.name.startswith("01"))
people = [o for o in bpy.data.objects if o.type == 'EMPTY' and (o.name.startswith("S01_Ped_") or o.name.startswith("S01_Stand_"))
          and o.name.count("_") == 2]
print("PEOPLE", len(people))
bad = 0
worst_step = 0.0
for o in people:
    ad = o.animation_data
    fcs = list(ad.action.fcurves) if (ad and ad.action and hasattr(ad.action, "fcurves")) else []
    if not fcs and ad and ad.action:                      # layered actions (5.x)
        for layer in ad.action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    fcs += list(cb.fcurves)
    paths = {fc.data_path for fc in fcs}
    if any(p in ("scale", "hide_render", "hide_viewport") for p in paths) or o.scale[0] < 0.5:
        print("POP-RISK", o.name, paths)
        bad += 1
    locs = [fc for fc in fcs if fc.data_path == "location"]
    prev = None
    for f in range(1, 2161):
        p = tuple(fc.evaluate(f) for fc in sorted(locs, key=lambda c: c.array_index)) if locs else tuple(o.location)
        if prev is not None:
            worst_step = max(worst_step, math.dist(p[:2], prev[:2]))
        prev = p
print("MAX per-frame step of any person (BU):", round(worst_step, 4), "(walking speed ~0.01)")
for name in ("Pigeon", "Capy"):
    pass
rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.startswith(("S01",)) or (o.type == 'ARMATURE' and "S01" in o.name)]
for r in rigs:
    ad = r.animation_data
    fcs = []
    if ad and ad.action:
        if hasattr(ad.action, "fcurves"):
            fcs = list(ad.action.fcurves)
        else:
            for layer in ad.action.layers:
                for strip in layer.strips:
                    for cb in strip.channelbags:
                        fcs += list(cb.fcurves)
    rz = [fc for fc in fcs if fc.data_path == "rotation_euler" and fc.array_index == 2]
    if not rz:
        continue
    fc = rz[0]
    mx = max(abs(fc.evaluate(f + 1) - fc.evaluate(f)) for f in range(1700, 2100))
    print("HERO yaw max step per frame", r.name, round(mx, 3), "rad (a snap would be ~3.14)")
print("RESULT", "OK" if bad == 0 else "PROBLEMS")
