"""Generate disposable CLI fixture; run only on a fresh Blender session."""
import bpy, json, sys
from pathlib import Path
out=Path(sys.argv[sys.argv.index('--')+1]);out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
m=bpy.data.meshes.new('Fixture');m.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
o=bpy.data.objects.new('Sleeve',m);bpy.context.collection.objects.link(o)
o.shape_key_add(name='Basis')
sk=o.shape_key_add(name='Stretch');sk.data[1].co.x+=.23
for frame,val in [(1,0),(2,0),(3,1)]:sk.value=val;sk.keyframe_insert(data_path='value',frame=frame)
for frame,val in [(1,(0,0,0)),(2,(.3,.5,1.7)),(3,(0,1.2,.7))]:o.rotation_euler=val;o.keyframe_insert(data_path='rotation_euler',frame=frame)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'proportion-fixture.blend'))
conf={'mesh':'Sleeve','frames':{'start':1,'end':3,'step':2},'proportions':{'scales':[{'object':'Sleeve','space':'world'}],'segments':[{'name':'sleeve span','a':{'object':'Sleeve','vertex':0},'b':{'object':'Sleeve','vertex':1},'expected':1}]}}
(out/'fail.json').write_text(json.dumps(conf));conf['proportions']['segments'][0]['exclude_frames']=[[3,3]]
(out/'pass.json').write_text(json.dumps(conf));conf['proportions']['segments'][0]['exclude_frames']=[];conf['proportions']['segments'][0]['b']['vertex']=99
(out/'invalid.json').write_text(json.dumps(conf))
