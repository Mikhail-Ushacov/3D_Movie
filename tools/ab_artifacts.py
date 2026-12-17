"""A/B test of render settings on single frames (find the source of ray-tracing / glass / bloom artifacts).
blender -b film.blend --python tools/ab_artifacts.py -- OUTDIR VARIANT[,VARIANT...] SCENE:FRAME[,FRAME...]
variants: base | noRT (ray tracing off) | noGlare | simpleGlass | noRT+noGlare+simpleGlass ...  (joined with +)"""
import sys, os, bpy
args = sys.argv[sys.argv.index("--") + 1:]
out, variants, spec = args[0], args[1].split(","), args[2]
os.makedirs(out, exist_ok=True)
pre, frames = spec.split(":")
sc = next(s for s in bpy.data.scenes if s.name.startswith(pre))
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100


def apply(v):
    ev = sc.eevee
    for part in v.split("+"):
        if part == "noRT":
            ev.use_raytracing = False
        elif part == "noGlare":
            if hasattr(sc, "compositing_node_group"):
                sc.compositing_node_group = None
            else:
                sc.use_nodes = False
        elif part == "simpleGlass":
            for m in bpy.data.materials:
                if "Glass" in m.name and m.use_nodes:
                    b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                    if b:
                        b.inputs['Transmission Weight'].default_value = 0.0
                        b.inputs['Alpha'].default_value = 0.35
                        b.inputs['Roughness'].default_value = 0.25
                    try:
                        m.surface_render_method = 'BLENDED'
                    except Exception:
                        pass
                    try:
                        m.use_transparency_overlap = False
                    except Exception:
                        pass
        elif part == "dim":
            for m in bpy.data.materials:
                if m.name.startswith("Mat_ShopWin") and m.use_nodes:
                    for n in m.node_tree.nodes:
                        if n.type == 'EMISSION':
                            n.inputs['Strength'].default_value = 1.2
                        if n.type == 'BSDF_PRINCIPLED':
                            n.inputs['Emission Strength'].default_value = 1.2


for fr in frames.split(","):
    for v in variants:
        saved = (sc.eevee.use_raytracing, getattr(sc, "compositing_node_group", None))
        apply(v)
        sc.eevee.taa_render_samples = 64
        sc.frame_start = sc.frame_end = sc.frame_current = int(fr)
        sc.render.image_settings.file_format = 'PNG'
        sc.render.use_overwrite = True
        sc.render.filepath = os.path.join(out, f"{v.replace('+', '_')}_#####")
        import time
        t0 = time.time()
        bpy.ops.render.render(animation=True, scene=sc.name)
        print("RENDERED", v, fr, "%.1fs" % (time.time() - t0))
        sc.eevee.use_raytracing = saved[0]
        if hasattr(sc, "compositing_node_group"):
            sc.compositing_node_group = saved[1]
