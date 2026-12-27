"""Offline material presets built solely from documented Blender procedural nodes.

Dimensions are in metres. Linear colours are deliberately subdued. No textures
are downloaded or hidden inside the source; all noise is generated on render.
"""
from __future__ import annotations

import math
import bpy

PRESETS = {
    # noise colours (linear RGB), large mottling / fine microstructure cycles per metre,
    # roughness, bump depth metres. Two-stage noise avoids uniform slabs.
    "concrete": ((.075,.072,.064),(.23,.218,.193),1.9,190,.83,.0025),
    "asphalt": ((.017,.018,.018),(.055,.058,.056),2.2,260,.92,.0016),
    "plaster_warm": ((.27,.224,.16),(.44,.397,.318),1.4,110,.84,.0018),
    "plaster_grey": ((.12,.131,.132),(.24,.254,.252),1.7,100,.87,.0019),
    "paint_taupe": ((.18,.15,.12),(.225,.19,.15),3.0,170,.62,.00045),
    "stone": ((.08,.085,.081),(.235,.242,.226),2.5,160,.8,.003),
    "ground": ((.018,.032,.012),(.055,.085,.027),1.2,32,.98,.0045),
    "wood": ((.035,.019,.009),(.14,.082,.038),4.6,110,.54,.0009),
    "brick_red": ((.097,.033,.019),(.27,.105,.052),2.0,145,.81,.0025),
    "brick_brown": ((.055,.031,.018),(.155,.084,.042),2.0,150,.86,.0025),
    "roof_tile": ((.045,.025,.02),(.123,.045,.03),1.7,155,.78,.002),
    "roof_slate": ((.033,.036,.038),(.091,.095,.098),2.1,170,.75,.0015),
    "metal": ((.035,.039,.043),(.12,.133,.137),2.6,260,.4,.0002),
    "painted_metal": ((.025,.032,.033),(.052,.064,.066),2.3,260,.47,.00022),
    "window_dark": ((.018,.025,.028),(.03,.036,.038),1,30,.19,.00006),
    "window_warm": ((.08,.045,.018),(.22,.12,.038),.8,20,.32,.00006),
    "road_paint": ((.33,.32,.27),(.65,.63,.54),3.2,240,.79,.0006),
}
DIRECTIONAL = frozenset({"brick_red","brick_brown","wood","roof_tile","roof_slate"})
FACADE = frozenset({"brick_red","brick_brown","plaster_warm","plaster_grey"})
ROOFS = frozenset({"roof_tile","roof_slate","metal"})

def _node(nodes, kind, name, xy):
    n = nodes.new(kind); n.name = name; n.label = name; n.location = xy
    return n

def _rgba(rgb): return (*rgb,1)

def _ramp(nodes, name, lo, hi, xy):
    n = _node(nodes, "ShaderNodeValToRGB", name, xy)
    n.color_ramp.elements[0].position=.16; n.color_ramp.elements[0].color=_rgba(lo)
    n.color_ramp.elements[1].position=.84; n.color_ramp.elements[1].color=_rgba(hi)
    return n

def _noise(nodes, links, vector, name, freq, detail, xy):
    n=_node(nodes,"ShaderNodeTexNoise",name,xy)
    n.inputs["Scale"].default_value=freq
    n.inputs["Detail"].default_value=detail
    n.inputs["Roughness"].default_value=.65
    links.new(vector,n.inputs["Vector"])
    return n

def build_material(preset: str, metres_per_unit: float=1.0, *, namespace="ENV"):
    """Build fresh deterministic material. Reuse an existing compatible tagged material.

    Object-local coordinates are used for directional surfaces. Caller must ensure
    their world transform is unit scale (rotation + translation only); otherwise
    object-local coordinate distances are not physical. Other materials use the
    Geometry Position socket (world units). Numeric factor converts to metres.
    """
    if not isinstance(preset,str) or preset not in PRESETS: raise ValueError(f"unknown material preset: {preset!r}")
    if not math.isfinite(metres_per_unit) or not .001 <= metres_per_unit <= 1000:
        raise ValueError("metres_per_unit must be finite and in [0.001,1000]")
    key=f"{namespace}_{preset}_m{metres_per_unit:g}"
    current=bpy.data.materials.get(key)
    if current and current.get("env_preset")==preset and current.get("env_version")==1 and current.get("metres_per_unit")==metres_per_unit:
        return current
    if current: raise ValueError(f"existing incompatible material {key!r}")
    lo,hi,coarse,fine,rough,depth=PRESETS[preset]
    m=bpy.data.materials.new(key);m.use_nodes=True;m.diffuse_color=_rgba(tuple((a+b)/2 for a,b in zip(lo,hi)))
    m["env_version"]=1;m["env_preset"]=preset;m["metres_per_unit"]=metres_per_unit
    m["provenance"]="original procedural Blender nodes; no external texture files"
    nodes=m.node_tree.nodes; links=m.node_tree.links;nodes.clear()
    out=_node(nodes,"ShaderNodeOutputMaterial","Material output",(900,120))
    bs=_node(nodes,"ShaderNodeBsdfPrincipled","PBR surface",(600,120))
    links.new(bs.outputs["BSDF"],out.inputs["Surface"])
    bs.inputs["Roughness"].default_value=rough
    if preset in {"metal","roof_slate"}:
        bs.inputs["Metallic"].default_value=.84 if preset=="metal" else .05
    if preset=="window_dark":
        bs.inputs["Metallic"].default_value=.16
        bs.inputs["IOR"].default_value=1.47
    # Opaque dark reflective glazing is a lightweight exterior-only proxy; no interiors behind panes.
    coord=_node(nodes,"ShaderNodeTexCoord","Local metre axes",(-1120,180)) if preset in DIRECTIONAL else _node(nodes,"ShaderNodeNewGeometry","World metre axes",(-1120,180))
    scale=_node(nodes,"ShaderNodeVectorMath","Units to metres",(-900,180));scale.operation="SCALE"
    scale.inputs["Scale"].default_value=metres_per_unit
    links.new(coord.outputs["Object" if preset in DIRECTIONAL else "Position"],scale.inputs[0])
    vector=scale.outputs["Vector"]
    nlarge=_noise(nodes,links,vector,"Mottling per metre",coarse,2.0,(-620,340))
    nfine=_noise(nodes,links,vector,"Microstructure per metre",fine,2.0,(-620,-400))
    colors=_ramp(nodes,"Subdued material tones",lo,hi,(-360,340)); links.new(nlarge.outputs["Fac"],colors.inputs["Fac"])
    color=colors.outputs["Color"]
    # Mid-band aggregate or plaster pores must be visible at ordinary shot scale;
    # ultra-fine relief alone aliases at preview resolution.
    meso_freq={"asphalt":54,"concrete":32,"stone":22,"plaster_warm":46,"plaster_grey":46,
               "paint_taupe":47,"ground":17,"road_paint":55,"metal":75,"painted_metal":70,
               "brick_red":45,"brick_brown":45,"roof_tile":34,"roof_slate":38}.get(preset,20)
    nmid=_noise(nodes,links,vector,"Visible surface grains",meso_freq,2.0,(-620,-145))
    midtone=_ramp(nodes,"Aggregate microcolour",(.53,.51,.48),(1,1,1),(-350,-160))
    links.new(nmid.outputs["Fac"],midtone.inputs["Fac"])
    detail_mix=_node(nodes,"ShaderNodeMixRGB","Surface colour grain",(-105,220));detail_mix.blend_type="MULTIPLY"
    detail_mix.inputs[0].default_value=.67 if preset=="asphalt" else (.31 if preset in {"concrete","stone","ground","brick_red","brick_brown","road_paint"} else .12)
    links.new(color,detail_mix.inputs[1]);links.new(midtone.outputs["Color"],detail_mix.inputs[2])
    color=detail_mix.outputs["Color"]
    # Fine detail also varies roughness rather than leaving plastic flat shading.
    rr=_ramp(nodes,"Roughness variation",(max(.05,rough-.07),)*3,(min(.99,rough+.07),)*3,(-100,-400))
    links.new(nfine.outputs["Fac"],rr.inputs["Fac"]);links.new(rr.outputs["Color"],bs.inputs["Roughness"])
    bump=_node(nodes,"ShaderNodeBump","Physical micro relief",(340,-260));bump.inputs["Strength"].default_value=.7
    bump.inputs["Distance"].default_value=depth/metres_per_unit
    links.new(nfine.outputs["Fac"],bump.inputs["Height"])
    normal=bump.outputs["Normal"]
    mesobump=_node(nodes,"ShaderNodeBump","Visible relief",(120,-240))
    mesobump.inputs["Strength"].default_value=.55
    mesobump.inputs["Distance"].default_value=(depth*1.35)/metres_per_unit
    links.new(nmid.outputs["Fac"],mesobump.inputs["Height"]);links.new(normal,mesobump.inputs["Normal"])
    normal=mesobump.outputs["Normal"]

    if preset.startswith("brick_") or preset.startswith("roof_") and preset!="roof_metal":
        # X/Z projection on vertical wall (local X horizontal, Z up). Roof meshes lie in X/Y.
        proj=vector
        if preset.startswith("brick_"):
            sep=_node(nodes,"ShaderNodeSeparateXYZ","Local axes",(-870,-60));links.new(vector,sep.inputs["Vector"])
            comb=_node(nodes,"ShaderNodeCombineXYZ","Brick projection X/Z",(-670,-80))
            links.new(sep.outputs["X"],comb.inputs["X"]);links.new(sep.outputs["Z"],comb.inputs["Y"]);links.new(sep.outputs["Y"],comb.inputs["Z"]);proj=comb.outputs["Vector"]
        brick=_node(nodes,"ShaderNodeTexBrick","Real metre masonry courses",(-350,60));links.new(proj,brick.inputs["Vector"])
        brick.inputs["Scale"].default_value=1
        brick.offset=.5;brick.offset_frequency=2
        brick.inputs["Brick Width"].default_value=.215 if preset.startswith("brick_") else .28
        brick.inputs["Row Height"].default_value=.065 if preset.startswith("brick_") else .34
        brick.inputs["Mortar Size"].default_value=.004 if preset.startswith("brick_") else .003
        brick.inputs["Mortar Smooth"].default_value=.001
        brick.inputs["Color1"].default_value=_rgba(lo);brick.inputs["Color2"].default_value=_rgba(hi)
        brick.inputs["Mortar"].default_value=(.105,.09,.07,1) if preset.startswith("brick_") else (.027,.025,.024,1)
        mix=_node(nodes,"ShaderNodeMixRGB","Weathered courses",(-40,120));mix.blend_type="MULTIPLY";mix.inputs[0].default_value=.24
        links.new(brick.outputs["Color"],mix.inputs[1]);links.new(color,mix.inputs[2])
        color=mix.outputs["Color"]
        course=_node(nodes,"ShaderNodeBump","Mortar recess",(340,-30));course.invert=True
        course.inputs["Strength"].default_value=.85
        course.inputs["Distance"].default_value=(.006 if preset.startswith("brick_") else .004)/metres_per_unit
        links.new(brick.outputs["Fac"],course.inputs["Height"]);links.new(normal,course.inputs["Normal"])
        normal=course.outputs["Normal"]
    elif preset=="wood":
        warp=_node(nodes,"ShaderNodeVectorMath","Vertical grain stretch",(-870,-70));warp.operation="MULTIPLY"
        warp.inputs[1].default_value=(19,19,.65);links.new(vector,warp.inputs[0])
        grain=_noise(nodes,links,warp.outputs["Vector"],"Wood grain",2.4,2.4,(-600,10))
        gramp=_ramp(nodes,"Wood early/late growth",lo,hi,(-340,20))
        links.new(grain.outputs["Fac"],gramp.inputs["Fac"]);color=gramp.outputs["Color"]
    links.new(color,bs.inputs["Base Color"]);links.new(normal,bs.inputs["Normal"])
    if preset=="window_warm":
        # Moderate warm window luminance, not a neon effect.
        bs.inputs["Emission Color"].default_value=(.76,.49,.21,1)
        bs.inputs["Emission Strength"].default_value=.55
    return m

def unit_transform(obj, *, tolerance=1e-4):
    """Directional coordinates need orthogonal unit-length world axes."""
    mat=obj.matrix_world.to_3x3();cols=[mat.col[i] for i in range(3)]
    return all(abs(c.length-1.0)<=tolerance for c in cols) and all(abs(cols[a].dot(cols[b]))<=tolerance for a,b in ((0,1),(0,2),(1,2)))
