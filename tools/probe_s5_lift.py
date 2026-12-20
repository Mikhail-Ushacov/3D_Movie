"""Scene 5: cameras vs the new top post / wheels / bottom drift (closest point on the real mesh).
blender -b film.blend --python tools/probe_s5_lift.py
"""
import bpy
sc = next(s for s in bpy.data.scenes if s.name.startswith("05"))
bpy.context.window.scene = sc
structs = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith(("Gondola_Drift", "Gondola_BullWheel", "Gondola_Station", "Gondola_Deck"))]
cabs = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith("S05_Cab") and "Door" not in o.name]
def cam_at(f):
    mk = [m for m in sc.timeline_markers if m.frame <= f and m.camera is not None]
    return max(mk, key=lambda m: m.frame).camera if mk else None
n = 0
for f in range(1, 5901, 6):
    sc.frame_set(f)
    cam = cam_at(f)
    if cam is None:
        continue
    cp = cam.matrix_world.translation
    for o in structs:
        ok, loc, nrm, idx = o.closest_point_on_mesh(o.matrix_world.inverted() @ cp)
        if ok:
            d = (o.matrix_world @ loc - cp).length
            if d < 0.10:
                print(f"PROBE5 near f={f} cam={cam.name} obj={o.name} d={d:.3f}"); n += 1
print("PROBE5 done, hits:", n)
w = bpy.data.objects.get("Gondola_BullWheel_Top")
for f in (1, 400, 800, 900, 940, 1000, 1070, 1200):
    sc.frame_set(f)
    print(f"PROBE5 wheel f={f} rot_z={w.rotation_euler.z:.3f}")
