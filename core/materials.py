
import bpy
from .compat import srgb_to_linear, set_bsdf, get_mat_tree, enabled_input, enabled_output


_MAT_CACHE = {}


def reset_material_cache():
    _MAT_CACHE.clear()


def _cached(name, builder_fn):
    if name in _MAT_CACHE:
        mat = _MAT_CACHE[name]
        try:
            _ = mat.name
            return mat
        except ReferenceError:
            pass
    if name in bpy.data.materials:
        _MAT_CACHE[name] = bpy.data.materials[name]
        return _MAT_CACHE[name]
    mat = builder_fn()
    mat.use_fake_user = True
    _MAT_CACHE[name] = mat
    return mat


def get_snow_material(name="Mat_Snow_Diorama"):
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        tc = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        vor = nodes.new('ShaderNodeTexVoronoi')
        mix_h = nodes.new('ShaderNodeMix')
        bump = nodes.new('ShaderNodeBump')
        ramp_r = nodes.new('ShaderNodeValToRGB')

        noise.inputs['Scale'].default_value = 35.0
        noise.inputs['Detail'].default_value = 6.0
        vor.inputs['Scale'].default_value = 520.0

        mix_h.data_type = 'FLOAT'
        enabled_input(mix_h, 'Factor').default_value = 0.25

        bump.inputs['Strength'].default_value = 0.16
        bump.inputs['Distance'].default_value = 0.002

        ramp_r.color_ramp.elements[0].position = 0.12
        ramp_r.color_ramp.elements[0].color = (0.18, 0.18, 0.18, 1.0)
        ramp_r.color_ramp.elements[1].position = 0.35
        ramp_r.color_ramp.elements[1].color = (0.64, 0.64, 0.64, 1.0)

        set_bsdf(bsdf, 'Base Color', srgb_to_linear((0.91, 0.935, 0.97)))
        set_bsdf(bsdf, 'Specular IOR Level', 0.32)
        set_bsdf(bsdf, 'Subsurface Weight', 0.22)
        set_bsdf(bsdf, 'Subsurface Scale', 0.008)
        set_bsdf(bsdf, 'Subsurface Radius', (0.65, 0.85, 1.0))
        set_bsdf(bsdf, 'Sheen Weight', 0.18)

        links.new(tc.outputs['Object'], noise.inputs['Vector'])
        links.new(tc.outputs['Object'], vor.inputs['Vector'])
        links.new(noise.outputs['Fac'], enabled_input(mix_h, 'A'))
        links.new(vor.outputs['Distance'], enabled_input(mix_h, 'B'))
        links.new(enabled_output(mix_h, 'Result'), bump.inputs['Height'])
        links.new(vor.outputs['Distance'], ramp_r.inputs['Fac'])
        links.new(ramp_r.outputs['Color'], bsdf.inputs['Roughness'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_asphalt_material(name="Mat_Road_Asphalt"):
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        tc = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        ramp_c = nodes.new('ShaderNodeValToRGB')
        ramp_r = nodes.new('ShaderNodeValToRGB')
        bump = nodes.new('ShaderNodeBump')

        noise.inputs['Scale'].default_value = 180.0
        noise.inputs['Detail'].default_value = 8.0
        ramp_c.color_ramp.elements[0].color = srgb_to_linear((0.09, 0.10, 0.12))
        ramp_c.color_ramp.elements[1].color = srgb_to_linear((0.18, 0.19, 0.22))
        ramp_r.color_ramp.elements[0].color = (0.45, 0.45, 0.45, 1.0)
        ramp_r.color_ramp.elements[1].color = (0.78, 0.78, 0.78, 1.0)
        bump.inputs['Strength'].default_value = 0.18
        bump.inputs['Distance'].default_value = 0.001

        links.new(tc.outputs['Object'], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], ramp_c.inputs['Fac'])
        links.new(noise.outputs['Fac'], ramp_r.inputs['Fac'])
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(ramp_c.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(ramp_r.outputs['Color'], bsdf.inputs['Roughness'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_wood_material(name, srgb_dark, srgb_light, grain_scale=35.0, rough=0.72, bump_str=0.14):
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        tc = nodes.new('ShaderNodeTexCoord')
        map_n = nodes.new('ShaderNodeMapping')
        noise = nodes.new('ShaderNodeTexNoise')
        ramp = nodes.new('ShaderNodeValToRGB')
        bump = nodes.new('ShaderNodeBump')

        map_n.inputs['Scale'].default_value = (1.0, 7.0, 1.0)
        noise.inputs['Scale'].default_value = grain_scale
        noise.inputs['Detail'].default_value = 6.0
        noise.inputs['Distortion'].default_value = 1.6

        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = srgb_to_linear(srgb_dark)
        ramp.color_ramp.elements[1].position = 0.78
        ramp.color_ramp.elements[1].color = srgb_to_linear(srgb_light)

        bump.inputs['Strength'].default_value = bump_str
        bump.inputs['Distance'].default_value = 0.0012
        set_bsdf(bsdf, 'Roughness', rough)
        set_bsdf(bsdf, 'Specular IOR Level', 0.22)

        links.new(tc.outputs['Object'], map_n.inputs['Vector'])
        links.new(map_n.outputs['Vector'], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_matte_material(name, srgb, rough=0.80, bump_str=0.08, noise_scale=120.0, metallic=0.0, coat=0.0):
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        tc = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        bump = nodes.new('ShaderNodeBump')

        noise.inputs['Scale'].default_value = noise_scale
        noise.inputs['Detail'].default_value = 5.0
        bump.inputs['Strength'].default_value = bump_str
        bump.inputs['Distance'].default_value = 0.0008

        set_bsdf(bsdf, 'Base Color', srgb_to_linear(srgb))
        set_bsdf(bsdf, 'Roughness', rough)
        set_bsdf(bsdf, 'Metallic', metallic)
        set_bsdf(bsdf, 'Specular IOR Level', 0.25 if metallic == 0 else 0.5)
        set_bsdf(bsdf, 'Coat Weight', coat)

        links.new(tc.outputs['Object'], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_emissive_material(name, srgb, strength=6.0):
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        col = srgb_to_linear(srgb)
        set_bsdf(bsdf, 'Base Color', col)
        set_bsdf(bsdf, 'Roughness', 0.35)
        set_bsdf(bsdf, 'Emission Color', col)
        set_bsdf(bsdf, 'Emission Strength', float(strength))
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_glass_material(name="Mat_Glass_Clear", tint_srgb=(0.82, 0.90, 0.96), rough=0.08, trans=0.85, alpha=0.38):
    """Shader "glass": a tinted, slightly glossy, alpha-BLENDED surface.  No Transmission / refraction / dithered alpha -
    those gave grainy, speckled windows (ray-tracing noise) on cars and the taxi.  `trans` is kept for the old signature.
    The settings are (re)applied on every call, so a material that already exists in the .blend is converted too."""
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    mat = _cached(name, _build)
    bsdf = next((n for n in get_mat_tree(mat).nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled'), None)
    if bsdf is not None:
        set_bsdf(bsdf, 'Base Color', srgb_to_linear(tint_srgb))
        set_bsdf(bsdf, 'Roughness', max(0.12, rough))
        set_bsdf(bsdf, 'Transmission Weight', 0.0)
        set_bsdf(bsdf, 'Alpha', min(0.9, alpha * 0.8))
    for attr, val in (("surface_render_method", 'BLENDED'), ("blend_method", 'BLEND'), ("use_transparency_overlap", False),
                      ("show_transparent_back", False)):
        try:
            setattr(mat, attr, val)
        except Exception:
            pass
    return mat


def get_water_pool_material(name="Mat_Onsen_Water_v4", center=(2.03, -0.5, 0.05), proxy_r=2.2):
    """Onsen water.  Cheap but convincing mirror: the reflected view ray looks up a baked panorama of the courtyard
    (assets/baked/onsen_water_env.png, made by tools/bake_water_env.py) with a sphere-proxy parallax correction, so the
    houses, lanterns, trees and sky are really mirrored in the water for ONE texture read per pixel (no ray tracing, no
    planar-probe pass).  The normal is two layers of drifting noise ripples (animated Mapping nodes) which also bend
    the reflection.  A Fresnel-boosted mix gives the glassy look at grazing angles."""
    def _build():
        import os
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        tc = nodes.new('ShaderNodeTexCoord')
        maps = [nodes.new('ShaderNodeMapping') for _ in range(2)]
        noises = [nodes.new('ShaderNodeTexNoise') for _ in range(2)]
        add = nodes.new('ShaderNodeMath')
        bump = nodes.new('ShaderNodeBump')
        geo = nodes.new('ShaderNodeNewGeometry')
        lw = nodes.new('ShaderNodeLayerWeight')
        fmath = nodes.new('ShaderNodeMath')
        mix = nodes.new('ShaderNodeMixShader')
        em = nodes.new('ShaderNodeEmission')

        for nz, sc, det in zip(noises, (46.0, 110.0), (2.0, 1.0)):
            nz.inputs['Scale'].default_value = sc
            nz.inputs['Detail'].default_value = det
            nz.inputs['Roughness'].default_value = 0.45
        add.operation = 'ADD'
        bump.inputs['Strength'].default_value = 0.30
        bump.inputs['Distance'].default_value = 0.0016

        set_bsdf(bsdf, 'Base Color', srgb_to_linear((0.07, 0.42, 0.50)))
        set_bsdf(bsdf, 'Roughness', 0.03)
        set_bsdf(bsdf, 'IOR', 1.333)
        set_bsdf(bsdf, 'Specular IOR Level', 0.35)
        set_bsdf(bsdf, 'Emission Color', srgb_to_linear((0.10, 0.50, 0.58)))
        set_bsdf(bsdf, 'Emission Strength', 0.16)

        for mp, nz in zip(maps, noises):
            links.new(tc.outputs['Object'], mp.inputs['Vector'])
            links.new(mp.outputs['Vector'], nz.inputs['Vector'])
        links.new(noises[0].outputs['Fac'], add.inputs[0])
        links.new(noises[1].outputs['Fac'], add.inputs[1])
        links.new(add.outputs['Value'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

        # ---- reflection vector with a sphere proxy (parallax-corrected lookup of the baked panorama) ----
        def vm(op, a=None, b=None, scale=None):
            n = nodes.new('ShaderNodeVectorMath')
            n.operation = op
            if scale is not None:
                n.inputs['Scale'].default_value = scale
            for k, v in enumerate((a, b)):
                if v is None:
                    continue
                if isinstance(v, tuple):
                    n.inputs[k].default_value = v
                else:
                    links.new(v, n.inputs[k])
            return n

        def sm(op, a=None, b=None):
            n = nodes.new('ShaderNodeMath')
            n.operation = op
            for k, v in enumerate((a, b)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[k].default_value = float(v)
                else:
                    links.new(v, n.inputs[k])
            return n
        minus_i = vm('SCALE', geo.outputs['Incoming'], scale=-1.0)
        refl = vm('REFLECT', minus_i.outputs['Vector'], bump.outputs['Normal'])
        oc = vm('SUBTRACT', geo.outputs['Position'], tuple(center))
        b_ = vm('DOT_PRODUCT', oc.outputs['Vector'], refl.outputs['Vector'])
        c_ = sm('SUBTRACT', vm('DOT_PRODUCT', oc.outputs['Vector'], oc.outputs['Vector']).outputs['Value'], proxy_r * proxy_r)
        disc = sm('SUBTRACT', sm('MULTIPLY', b_.outputs['Value'], b_.outputs['Value']).outputs['Value'], c_.outputs['Value'])
        disc_c = sm('MAXIMUM', disc.outputs['Value'], 0.0)
        tt = sm('ADD', sm('MULTIPLY', b_.outputs['Value'], -1.0).outputs['Value'], sm('SQRT', disc_c.outputs['Value']).outputs['Value'])
        step = vm('SCALE', refl.outputs['Vector'])
        links.new(tt.outputs['Value'], step.inputs['Scale'])
        dirv = vm('ADD', oc.outputs['Vector'], step.outputs['Vector'])

        path = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'assets', 'baked', 'onsen_water_env.png'))
        if os.path.exists(path):
            env = nodes.new('ShaderNodeTexEnvironment')
            env.image = bpy.data.images.load(path, check_existing=True)
            try:
                env.image.pack()
            except Exception:
                pass
            env.interpolation = 'Linear'
            links.new(dirv.outputs['Vector'], env.inputs['Vector'])
            links.new(env.outputs['Color'], em.inputs['Color'])
        else:
            em.inputs['Color'].default_value = (0.75, 0.86, 0.95, 1.0)
        em.inputs['Strength'].default_value = 0.9

        # Fresnel-boosted reflectance: 0.06 + 1.8 * Fresnel(1.33), clamped
        lw.inputs['Blend'].default_value = 0.5
        fres = nodes.new('ShaderNodeFresnel')
        fres.inputs['IOR'].default_value = 1.333
        links.new(bump.outputs['Normal'], fres.inputs['Normal'])
        boost = sm('MULTIPLY', fres.outputs['Fac'], 3.0)
        fm = sm('ADD', boost.outputs['Value'], 0.06)
        fm.use_clamp = True
        links.new(fm.outputs['Value'], mix.inputs['Fac'])
        links.new(bsdf.outputs['BSDF'], mix.inputs[1])
        links.new(em.outputs['Emission'], mix.inputs[2])
        links.new(mix.outputs['Shader'], out.inputs['Surface'])

        # two ripple layers drift in different directions (gentle wind on the water)
        from . import timing
        total = timing.total()
        dur = (total - 1) / 24.0
        for mp, vec in zip(maps, ((0.012, 0.008, 0.0), (-0.009, 0.011, 0.0))):
            sock = mp.inputs['Location']
            sock.default_value = (0.0, 0.0, 0.0)
            sock.keyframe_insert(data_path="default_value", frame=1)
            sock.default_value = (vec[0] * dur, vec[1] * dur, 0.0)
            sock.keyframe_insert(data_path="default_value", frame=total)
        return mat
    return _cached(name, _build)


def get_water_wave_material(name="Mat_Water_Wave_v2"):
    """Material of the wave-crest meshes lying on the pool: invisible where the surface is flat, a faint glossy
    sheen only on the sloped flanks of the crest (so it reads as a real bump in the water, not as a white overlay).
    Visibility fades with the object colour alpha (decay of the wave)."""
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        glossy = nodes.new('ShaderNodeBsdfGlossy')
        trans = nodes.new('ShaderNodeBsdfTransparent')
        mix = nodes.new('ShaderNodeMixShader')
        geo = nodes.new('ShaderNodeNewGeometry')
        sep = nodes.new('ShaderNodeSeparateXYZ')
        gain = nodes.new('ShaderNodeMath')
        oi = nodes.new('ShaderNodeObjectInfo')
        mul = nodes.new('ShaderNodeMath')
        glossy.inputs['Color'].default_value = (0.45, 0.72, 0.80, 1.0)      # teal-tinted, never white
        glossy.inputs['Roughness'].default_value = 0.10
        # slope = |N.xy| (0 on the flat water, grows on the flanks of a crest)
        sq = []
        for ax in ('X', 'Y'):
            m = nodes.new('ShaderNodeMath')
            m.operation = 'MULTIPLY'
            links.new(sep.outputs[ax], m.inputs[0])
            links.new(sep.outputs[ax], m.inputs[1])
            sq.append(m)
        ssum = nodes.new('ShaderNodeMath')
        ssum.operation = 'ADD'
        links.new(sq[0].outputs['Value'], ssum.inputs[0])
        links.new(sq[1].outputs['Value'], ssum.inputs[1])
        slope = nodes.new('ShaderNodeMath')
        slope.operation = 'SQRT'
        links.new(ssum.outputs['Value'], slope.inputs[0])
        gain.operation = 'MULTIPLY'
        gain.inputs[1].default_value = 5.0
        mul.operation = 'MULTIPLY'
        mul.use_clamp = True
        links.new(geo.outputs['Normal'], sep.inputs['Vector'])
        links.new(slope.outputs['Value'], gain.inputs[0])
        links.new(gain.outputs['Value'], mul.inputs[0])
        links.new(oi.outputs['Alpha'], mul.inputs[1])
        links.new(mul.outputs['Value'], mix.inputs['Fac'])
        links.new(trans.outputs['BSDF'], mix.inputs[1])
        links.new(glossy.outputs['BSDF'], mix.inputs[2])
        links.new(mix.outputs['Shader'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_image_material(name, image, rough=0.55, emit_strength=0.0):
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        tc = nodes.new('ShaderNodeTexCoord')
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = image

        set_bsdf(bsdf, 'Roughness', rough)
        set_bsdf(bsdf, 'Specular IOR Level', 0.25)
        links.new(tc.outputs['UV'], tex.inputs['Vector'])
        links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        if emit_strength > 0.0:
            set_bsdf(bsdf, 'Emission Strength', emit_strength)
            links.new(tex.outputs['Color'], bsdf.inputs['Emission Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def create_animated_steam_material(name="Mat_Steam_Volume", density=2.8, profile='fade_down', smoke=False):
    """Creates a per-instance steam volume material with animated Mapping Z offset."""
    mat = bpy.data.materials.new(name)
    nt = get_mat_tree(mat)
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    vol = nodes.new('ShaderNodeVolumePrincipled')
    tc = nodes.new('ShaderNodeTexCoord')
    map_n = nodes.new('ShaderNodeMapping')
    noise = nodes.new('ShaderNodeTexNoise')
    ramp = nodes.new('ShaderNodeValToRGB')
    sep = nodes.new('ShaderNodeSeparateXYZ')
    math_fade = nodes.new('ShaderNodeMapRange')
    math_mul = nodes.new('ShaderNodeMath')
    math_mul2 = nodes.new('ShaderNodeMath')

    noise.inputs['Scale'].default_value = 18.0
    noise.inputs['Detail'].default_value = 3.0
    ramp.color_ramp.elements[0].position = 0.44
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    math_fade.inputs['From Min'].default_value = 0.0
    math_fade.inputs['From Max'].default_value = 1.0
    math_fade.inputs['To Min'].default_value = 1.0
    math_fade.inputs['To Max'].default_value = 0.0

    math_mul.operation = 'MULTIPLY'
    math_mul2.operation = 'MULTIPLY'
    math_mul2.inputs[1].default_value = float(density)

    set_bsdf(vol, 'Color', srgb_to_linear((0.95, 0.97, 1.0)))
    set_bsdf(vol, 'Anisotropy', 0.25)
    if smoke:
        # chimney smoke: grey (absorbs light), so it reads against the bright snow / sky instead of vanishing like steam
        set_bsdf(vol, 'Color', srgb_to_linear((0.62, 0.63, 0.67)))
        set_bsdf(vol, 'Absorption Color', srgb_to_linear((0.30, 0.31, 0.34)))

    links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    if profile in ('cold_lid', 'plume'):
        # hot-spring steam: nearly invisible near the water (clear view of the bathers), thickening with height (cold
        # air above), soft top; the sides fade radially so the cloud stays within the pool outline
        def mr(val, lo, hi, o0, o1):
            n = nodes.new('ShaderNodeMapRange')
            n.interpolation_type = 'SMOOTHSTEP'
            n.clamp = True
            n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = lo, hi
            n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = o0, o1
            links.new(val, n.inputs['Value'])
            return n

        def mth(op, a_, b_=None):
            n = nodes.new('ShaderNodeMath')
            n.operation = op
            for k, v in enumerate((a_, b_)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[k].default_value = float(v)
                else:
                    links.new(v, n.inputs[k])
            return n
        if profile == 'plume':
            # chimney smoke: starts right at the chimney mouth, dissolves toward the top, soft round sides
            up = mr(sep.outputs['Z'], 0.0, 0.10, 0.0, 1.0)
            top = mr(sep.outputs['Z'], 0.30, 1.0, 1.0, 0.0)
            r_lo = 0.10
        else:
            up = mr(sep.outputs['Z'], 0.18, 0.80, 0.0, 1.0)
            top = mr(sep.outputs['Z'], 0.82, 1.0, 1.0, 0.0)
            r_lo = 0.45
        dx = mth('SUBTRACT', sep.outputs['X'], 0.5)
        dy = mth('SUBTRACT', sep.outputs['Y'], 0.5)
        r2 = mth('ADD', mth('MULTIPLY', dx.outputs['Value'], dx.outputs['Value']).outputs['Value'],
                 mth('MULTIPLY', dy.outputs['Value'], dy.outputs['Value']).outputs['Value'])
        rad = mr(mth('MULTIPLY', mth('SQRT', r2.outputs['Value']).outputs['Value'], 2.0).outputs['Value'], r_lo, 1.0, 1.0, 0.0)
        prof = mth('MULTIPLY', mth('MULTIPLY', up.outputs['Result'], top.outputs['Result']).outputs['Value'], rad.outputs['Result'])
        math_fade = prof
        fade_out = prof.outputs['Value']
    else:
        links.new(sep.outputs['Z'], math_fade.inputs['Value'])
        fade_out = math_fade.outputs['Result']
    links.new(tc.outputs['Generated'], map_n.inputs['Vector'])
    links.new(map_n.outputs['Vector'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], math_mul.inputs[0])
    links.new(fade_out, math_mul.inputs[1])
    links.new(math_mul.outputs['Value'], math_mul2.inputs[0])
    links.new(math_mul2.outputs['Value'], vol.inputs['Density'])
    links.new(vol.outputs['Volume'], out.inputs['Volume'])

    return mat, map_n

def get_snowflake_material(name="Mat_Snowflake"):
    """Soft, slightly glowing flake: reads as bright bokeh against dark backgrounds
    and still stays visible over white snow."""
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        em = nodes.new('ShaderNodeEmission')
        tr = nodes.new('ShaderNodeBsdfTranslucent')
        mix = nodes.new('ShaderNodeMixShader')
        em.inputs['Color'].default_value = (0.94, 0.97, 1.0, 1.0)
        em.inputs['Strength'].default_value = 1.35
        tr.inputs['Color'].default_value = (0.9, 0.95, 1.0, 1.0)
        mix.inputs['Fac'].default_value = 0.55
        links.new(em.outputs['Emission'], mix.inputs[1])
        links.new(tr.outputs['BSDF'], mix.inputs[2])
        links.new(mix.outputs['Shader'], out.inputs['Surface'])
        for attr in ("use_backface_culling",):
            if hasattr(mat, attr):
                setattr(mat, attr, False)
        return mat
    return _cached(name, _build)


def get_mountain_material(name="Mat_Mountain_Snow_Rock"):
    """Snow on gentle slopes, blue-grey rock on steep faces (by world normal), hazy at distance."""
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        geo = nodes.new('ShaderNodeNewGeometry')
        sep = nodes.new('ShaderNodeSeparateXYZ')
        tc = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        add = nodes.new('ShaderNodeMath')
        ramp = nodes.new('ShaderNodeValToRGB')
        noise.inputs['Scale'].default_value = 9.0
        noise.inputs['Detail'].default_value = 8.0
        add.operation = 'ADD'
        ramp.color_ramp.elements[0].position = 0.50
        ramp.color_ramp.elements[0].color = srgb_to_linear((0.52, 0.58, 0.70))
        ramp.color_ramp.elements[1].position = 0.70
        ramp.color_ramp.elements[1].color = srgb_to_linear((0.93, 0.95, 0.99))
        set_bsdf(bsdf, 'Roughness', 0.9)
        links.new(geo.outputs['Normal'], sep.inputs['Vector'])
        links.new(tc.outputs['Object'], noise.inputs['Vector'])
        links.new(sep.outputs['Z'], add.inputs[0])
        links.new(noise.outputs['Fac'], add.inputs[1])
        add.inputs[1].default_value = 0.0
        # slope + a bit of noise so the snow line is irregular
        sub = nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'; sub.inputs[1].default_value = 0.5
        mul = nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 0.22
        links.new(noise.outputs['Fac'], sub.inputs[0])
        links.new(sub.outputs[0], mul.inputs[0])
        links.new(mul.outputs[0], add.inputs[1])
        links.new(add.outputs[0], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)
