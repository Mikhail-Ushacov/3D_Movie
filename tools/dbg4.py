import bpy
e = bpy.context.preferences.edit
print("PREF", [p for p in dir(e) if "interp" in p or "keyframe" in p])
o = bpy.data.objects.new("t", None); bpy.context.scene.collection.objects.link(o)
try:
    e.keyframe_new_interpolation_type = 'CONSTANT'; print("SET OK")
except Exception as ex: print("SET FAIL", ex)
o.location=(0,0,0); o.keyframe_insert("location", frame=1)
o.location=(1,0,0); o.keyframe_insert("location", frame=10)
ad = o.animation_data; act = ad.action
print("ACT", act, [a for a in dir(act) if not a.startswith("_")][:60])
try:
    print("fcurves", len(act.fcurves))
except Exception as ex: print("no fcurves", ex)
try:
    cb = act.layers[0].strips[0].channelbags[0]
    print("channelbag fcurves", [ (f.data_path, [k.interpolation for k in f.keyframe_points]) for f in cb.fcurves])
except Exception as ex: print("layers fail", ex)
