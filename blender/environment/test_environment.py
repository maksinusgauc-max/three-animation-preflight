"""Run inside Blender: blender -b --factory-startup --python-exit-code 2 --python blender/environment/test_environment.py"""
import sys,json,math
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).parent))
from materials import build_material,PRESETS,DIRECTIONAL,unit_transform
from environment import validate_config,build_environment

def fail(cfg,expect):
    before=set(bpy.data.objects.keys());mc=set(bpy.data.materials.keys())
    try:build_environment(cfg)
    except ValueError as e:
        assert expect in str(e), (str(e),expect)
    else: raise AssertionError(f"accepted invalid config {cfg}")
    assert set(bpy.data.objects.keys())==before
    assert set(bpy.data.materials.keys())==mc

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)

reset()
for preset in PRESETS:
    m=build_material(preset)
    assert m.use_nodes and m["env_preset"]==preset and m["metres_per_unit"]==1
    n=m.node_tree.nodes
    assert n["PBR surface"].inputs["Base Color"].is_linked
    assert n["PBR surface"].inputs["Normal"].is_linked
    assert n["PBR surface"].inputs["Roughness"].is_linked
    assert n["Units to metres"].inputs["Scale"].default_value==1
    assert all(x.bl_idname!="ShaderNodeTexImage" for x in n)
    if preset in ("brick_red","brick_brown"):
        b=n["Real metre masonry courses"]
        assert abs(b.inputs["Brick Width"].default_value-.215)<1e-6
        assert abs(b.inputs["Row Height"].default_value-.065)<1e-6
        assert b.inputs["Scale"].default_value==1
assert len(PRESETS)==17
assert build_material("brick_red",.01).node_tree.nodes["Units to metres"].inputs["Scale"].default_value>0.00999
fail({"schema":1,"housez":[]},"unknown keys")
fail({"schema":True,"road":{}},"schema")
fail({"schema":1,"houses":[{"id":"A","location":[0,0,0],"width":1}]},"house width")
fail({"schema":1,"houses":[{"id":"A","location":[0,0,0]},{"id":"B","location":[0,0,0]}]},"overlapping")
fail({"schema":1,"road":{},"houses":[{"id":"A","location":[0,0,0]}]},"intersects road")
fail({"schema":1,"camera":{"position":[0,0,0],"target":[0,0,0]}},"equals")
fail({"schema":1,"road":{"width":float("nan")}},"finite")
fail({"schema":1,"houses":[{"id":"x/y","location":[0,0,0]}]},"invalid house id")
bpy.ops.mesh.primitive_cube_add();cube=bpy.context.object;cube.name="Existing";cube.scale=(2,1,1)
fail({"schema":1,"assign_materials":[{"object":"Existing","preset":"brick_red"}]},"unit world scale")
fail({"schema":1,"assign_materials":[{"object":"Missing","preset":"concrete"}]},"not found")
fail({"schema":1,"assign_materials":[{"object":"Existing","preset":"unknown"}]},"unknown material")
other=cube.copy();other.data=cube.data;bpy.context.collection.objects.link(other)
r=build_environment({"schema":1,"namespace":"Assign","assign_materials":[{"object":"Existing","preset":"concrete"}]})
assert r["ok"] and len(cube.data.materials)==1 and len(other.data.materials)==0
assert cube.scale.x==2
reset()
cfg=json.loads((Path(__file__).parent/"example_street.json").read_text())
r=build_environment(cfg)
assert r["ok"] and len(r["houses"])==9 and len(set(h["facade"] for h in r["houses"]))>=4
assert min(h["windows"] for h in r["houses"])>=8
assert all(h["doors"]==1 for h in r["houses"])
assert r["generated_objects"]==len(bpy.data.objects)
assert set(r["material_presets"])>=set(["concrete","asphalt","brick_red","brick_brown","plaster_warm","plaster_grey","roof_tile","roof_slate"])
assert all(unit_transform(o) for o in bpy.data.objects if o.type=="MESH")
assert abs(bpy.data.objects["STREET:road_asphalt"].dimensions.x-96)<1e-4
assert abs(bpy.data.objects["STREET:road_asphalt"].dimensions.y-6.4)<1e-4
assert bpy.context.scene.camera.name==r["camera"]
# Front centre of Red left opening: physical front glazing hit, not a solid wall.
# Red bays round(8.2/2.5)=3, first centre = -8.2/(3+.3).
xx=-14-8.2/3.3+.15;yy=8.8-6.6/2;zz=1.5
hit,_,_,_,ob,_=bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector((xx,yy-.6,zz)),Vector((0,1,0)),distance=1)
assert hit and "window_0_pane" in ob.name,(hit,ob.name if ob else None)
sig=[(o.name,tuple(o.matrix_world.translation)) for o in bpy.data.objects]
fail(cfg,"already exists")
reset();r2=build_environment(cfg)
assert r["houses"]==r2["houses"]
assert sig==[(o.name,tuple(o.matrix_world.translation)) for o in bpy.data.objects]
# Scene-scale conversion, using a distinct initial scene in centimetres.
reset();bpy.context.scene.unit_settings.scale_length=.01
r=build_environment({"schema":1,"namespace":"CM","houses":[{"id":"A","location":[0,0,0],"width":8,"depth":6,"floors":1}]})
assert abs(bpy.data.objects["CM:A:foundation"].dimensions.x*0.01-8.12)<1e-4
assert r["metres_per_unit"]>0.00999
assert unit_transform(bpy.data.objects["CM:A:foundation"])
print("ENVIRONMENT TESTS PASS")
