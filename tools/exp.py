import sys, os, bpy
args = sys.argv[sys.argv.index("--") + 1:]
out, fr, wf, sf, ff, hide = args[0], int(args[1]), float(args[2]), float(args[3]), float(args[4]), args[5]
sc = next(s for s in bpy.data.scenes if s.name.startswith("02"))
for n in sc.world.node_tree.nodes:
    if n.type == 'BACKGROUND':
        n.inputs['Strength'].default_value *= wf
for o in sc.objects:
    if o.type == 'LIGHT':
        if o.data.type == 'SUN': o.data.energy *= sf
        elif o.data.type == 'AREA': o.data.energy *= ff
    if hide == "steam" and "Steam" in o.name or hide == "steam" and "Smoke" in o.name:
        o.hide_render = True
sc.render.resolution_x, sc.render.resolution_y = 640, 360
sc.eevee.taa_render_samples = 24
sc.frame_set(fr)
sc.render.filepath = out
bpy.ops.render.render(write_still=True, scene=sc.name)
