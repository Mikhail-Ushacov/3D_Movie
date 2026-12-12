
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
    def _build():
        mat = bpy.data.materials.new(name)
        nt = get_mat_tree(mat)
        nodes, links = nt.nodes, nt.links
        nodes.clear()

        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        set_bsdf(bsdf, 'Base Color', srgb_to_linear(tint_srgb))
        set_bsdf(bsdf, 'Roughness', rough)
        set_bsdf(bsdf, 'IOR', 1.48)
        set_bsdf(bsdf, 'Transmission Weight', trans)
        set_bsdf(bsdf, 'Alpha', alpha)
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat
    return _cached(name, _build)


def get_water_pool_material(name="Mat_Hot_Spring_Water"):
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

        noise.inputs['Scale'].default_value = 38.0
        noise.inputs['Detail'].default_value = 3.0
        bump.inputs['Strength'].default_value = 0.08
        bump.inputs['Distance'].default_value = 0.002

        set_bsdf(bsdf, 'Base Color', srgb_to_linear((0.18, 0.56, 0.62)))
        set_bsdf(bsdf, 'Roughness', 0.06)
        set_bsdf(bsdf, 'IOR', 1.333)
        set_bsdf(bsdf, 'Transmission Weight', 0.72)

        links.new(tc.outputs['Object'], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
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


def create_animated_steam_material(name="Mat_Steam_Volume", density=2.8):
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

    links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    links.new(sep.outputs['Z'], math_fade.inputs['Value'])
    links.new(tc.outputs['Generated'], map_n.inputs['Vector'])
    links.new(map_n.outputs['Vector'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], math_mul.inputs[0])
    links.new(math_fade.outputs['Result'], math_mul.inputs[1])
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
