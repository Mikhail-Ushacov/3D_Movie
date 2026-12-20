"""Scene 4 gondola probe (no render): hero cabin along the scene, camera vs cabins / towers / terminal (closest point on the real mesh).
blender -b film.blend --python tools/probe_s4_gondola.py
"""
import bpy
from mathutils import Vector

sc = next(s for s in bpy.data.scenes if s.name.startswith("04"))
bpy.context.window.scene = sc
hero = next((o for o in sc.objects if o.name.startswith("S04_Cabin") and o.type == 'MESH' and "Door" not in o.name), None)
cabs = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith("S04_Cab") and "Door" not in o.name and o is not hero and o.name[7:].split(".")[0].isdigit()]
print("PROBE cabins:", len(cabs) + (1 if hero else 0))
structs = [o for o in sc.objects if o.type == 'MESH' and o.name.startswith(("S04_Gondola_Tower", "S04_Gondola_Terminal", "S04_Gondola_Cables", "S04_Gondola_Station", "S04_Gondola_BullWheel"))]


def cam_at(f):
    mk = [m for m in sc.timeline_markers if m.frame <= f and m.camera is not None]
    return max(mk, key=lambda m: m.frame).camera if mk else None


for f in range(1, 2881, 6):
    sc.frame_set(f)
    cam = cam_at(f)
    if cam is None:
        continue
    cp = cam.matrix_world.translation
    for o in cabs + ([hero] if hero else []):
        d = (o.matrix_world.translation + Vector((0, 0, 0.12)) - cp).length
        if d < 0.30 and not (o is hero and cam.name.find("15_") >= 0):
            print(f"PROBE near-cabin f={f} cam={cam.name} cab={o.name} d={d:.2f}")
    for o in structs:
        ok, loc, nrm, idx = o.closest_point_on_mesh(o.matrix_world.inverted() @ cp)
        if ok:
            d = (o.matrix_world @ loc - cp).length
            if d < 0.08:
                print(f"PROBE near-struct f={f} cam={cam.name} obj={o.name} d={d:.3f}")
for f in (1, 2200, 2360, 2400, 2430, 2500, 2640, 2700, 2880):
    sc.frame_set(f)
    if hero:
        t = hero.matrix_world.translation
        print(f"PROBE hero f={f} pos=({t.x:.3f},{t.y:.3f},{t.z:.3f}) yaw={hero.rotation_euler.z:.3f}")
