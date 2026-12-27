"""Generate and render a material inspection board (factory startup, disposable)."""
import math,sys
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).parent))
from environment import Builder
from materials import PRESETS
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
b=Builder({"namespace":"MATERIALS","seed":1})
col=b.root
labels=bpy.data.materials.new("Sample label");labels.diffuse_color=(.8,.8,.8,1);labels.use_nodes=True
labels.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(.82,.82,.82,1)
labels.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value=.9
for i,mat in enumerate(PRESETS):
    x=(i%5)*1.48-2.96;z=(3-i//5)*1.13-1.695
    if mat in ("roof_tile","roof_slate"):
        # Local XY plane is turned vertical to preserve roof-course coordinates.
        b.centre_box(col,f"sample_{i}",(x,0,z+.09),(1.21,.84,.075),pitch=math.pi/2,mat=mat,bevel=.012)
    else:
        b.centre_box(col,f"sample_{i}",(x,0,z+.09),(1.21,.075,.84),mat=mat,bevel=.012)
    data=bpy.data.curves.new(f"label_{i}","FONT");data.body=mat.replace("_"," ");data.size=.14;data.align_x="CENTER"
    ob=bpy.data.objects.new(data.name,data);col.objects.link(ob);ob.location=(x,-.095,z-.48);ob.rotation_euler=(math.pi/2,0,0);ob.data.materials.append(labels)
b.centre_box(col,"backboard",(0,.1,0),(7.5,.1,4.7),mat="paint_taupe")
world=bpy.data.worlds.new("Neutral inspection world");world.use_nodes=True
world.node_tree.nodes["Background"].inputs["Color"].default_value=(.44,.44,.44,1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value=.23;s.world=world
b.light(col,"raking_key","AREA",(-4,-3.7,4.5),(0,0,0),630,(1,.96,.87),4.5)
b.light(col,"soft_fill","AREA",(5,-4,1),(0,0,0),210,(.86,.93,1),4.5)
d=bpy.data.cameras.new("Inspection Camera");d.type="ORTHO";d.ortho_scale=7.65
o=bpy.data.objects.new(d.name,d);col.objects.link(o);o.location=(0,-9,0);o.rotation_euler=(Vector((0,0,0))-o.location).to_track_quat("-Z","Y").to_euler();s.camera=o
s.render.engine="CYCLES";s.cycles.samples=64;s.cycles.use_denoising=False
s.render.resolution_x=960;s.render.resolution_y=640;s.render.resolution_percentage=100
s.render.image_settings.file_format="PNG";s.render.filepath=str(Path(sys.argv[sys.argv.index("--")+1]).resolve())
bpy.ops.render.render(write_still=True)
print("MATERIAL BOARD RENDER PASS")
