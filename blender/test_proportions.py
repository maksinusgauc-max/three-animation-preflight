"""Run in Blender: blender -b -t 1 --python-exit-code 2 --python blender/test_proportions.py."""
import bpy, pathlib, sys, math
from mathutils import Vector
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from preflight import check_scene
bpy.ops.wm.read_factory_settings(use_empty=True)
m=bpy.data.meshes.new('Fixture')
m.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
obj=bpy.data.objects.new('Sleeve',m);bpy.context.collection.objects.link(obj)
root=bpy.data.objects.new('Root',None);bpy.context.collection.objects.link(root)
obj.parent=root
end=bpy.data.objects.new('Wrist',None);bpy.context.collection.objects.link(end);end.parent=root
end.location=(1,0,0)
def key(o,path,values):
    for frame,val in values:
        setattr(o,path,val);o.keyframe_insert(data_path=path,frame=frame)
key(root,'location',[(1,(0,0,0)),(2,(3,1,2)),(3,(3,1,2)),(4,(3,1,2))])
key(root,'rotation_euler',[(1,(0,0,0)),(2,(.2,.7,1.3)),(3,(.2,.7,1.3)),(4,(.2,.7,1.3))])
key(root,'scale',[(1,(1,1,1)),(2,(1,1,1)),(3,(1.2,1.2,1.2)),(4,(1,1,1))])
key(end,'location',[(1,(1,0,0)),(2,(1,0,0)),(3,(1,0,0)),(4,(1.23,0,0))])
basis=obj.shape_key_add(name='Basis')
sk=obj.shape_key_add(name='Stretch')
sk.data[1].co.x+=.23
for frame,val in [(1,0),(2,0),(3,0),(4,1)]:
    sk.value=val;sk.keyframe_insert(data_path='value',frame=frame)
config={'mesh':obj.name,'frames':{'start':1,'end':4},'proportions':{'reference_frame':1,'scales':[{'name':'sleeve-local','object':'Sleeve','space':'local'},{'name':'sleeve-world','object':'Sleeve','space':'world'}],
 'segments':[{'name':'joint length','a':{'object':'Root'},'b':{'object':'Wrist'}},{'name':'sleeve deformation','a':{'object':'Sleeve','vertex':0},'b':{'object':'Sleeve','vertex':1}}]}}
q=check_scene(config)
assert not q['ok'],q
assert not any(v['frame']==2 for v in q['violations']),q
assert not any(v.get('rule')=='sleeve-local' for v in q['violations']),q
assert any(v.get('rule')=='sleeve-world' and v['frame']==3 for v in q['violations']),q
assert any(v.get('rule')=='joint length' and v['frame']==4 and abs(v['actual']-1.23)<1e-4 for v in q['violations']),q
assert any(v.get('rule')=='sleeve deformation' and v['frame']==4 and abs(v['actual']-1.23)<1e-4 for v in q['violations']),q
assert all('expected' in v and 'tolerance' in v and 'objects' in v for v in q['violations']),q
# Explicitly waive intentional scaling/stretch, while first/last frames remain checked.
for rule in config['proportions']['scales']+config['proportions']['segments']:rule['exclude_frames']=[[3,4]]
assert check_scene(config)['ok']
# Reference outside selected QA range is honored (rather than choosing frame 4 as new baseline).
config['frames']={'start':4,'end':4}
config['proportions']['segments'][0].pop('exclude_frames')
assert not check_scene(config)['ok']
# Disabled rules are not silently measured; malformed rules rejected.
config['proportions']['segments'][0]['enabled']=False
assert check_scene(config)['ok']
config['proportions']['segments'][0]['enabled']=True
config['proportions']['segments'][0]['b']={'object':'Sleeve','vertex':100}
try:check_scene(config)
except ValueError:pass
else:raise AssertionError('invalid evaluated vertex accepted')
# Known authored baseline, not just first pose.
config['proportions']['segments']=[{'name':'explicit','a':{'object':'Root'},'b':{'object':'Wrist'},'expected':1.23}]
assert check_scene(config)['ok']
print('PASS proportions: parent scaling, rigid pose, authored length, evaluated shape-key stretch, opt-out, explicit reference, invalid index, expected baseline')
# Bone head/tail landmarks use evaluated pose, not edit/rest bones.
arm=bpy.data.armatures.new('Armature');rig=bpy.data.objects.new('CharacterRig',arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
bone=arm.edit_bones.new('UpperArm');bone.head=Vector((0,0,0));bone.tail=Vector((0,1,0))
bpy.ops.object.mode_set(mode='OBJECT')
pb=rig.pose.bones['UpperArm']
key(pb,'rotation_quaternion',[(1,(1,0,0,0)),(2,(.9238795,0,0,.3826834)),(3,(1,0,0,0))])
key(pb,'scale',[(1,(1,1,1)),(2,(1,1,1)),(3,(1,1.25,1))])
key(obj,'scale',[(1,(1,1,1)),(2,(1,1,1)),(3,(1.10,1,1))])
config={'mesh':'Sleeve','frames':{'start':1,'end':3},'proportions':{'scales':[{'name':'sleeve-local','object':'Sleeve','space':'local'}],'segments':[{'name':'upper arm','a':{'object':'CharacterRig','bone':'UpperArm','point':'head'},'b':{'object':'CharacterRig','bone':'UpperArm','point':'tail'}}]}}
q=check_scene(config)
assert not q['ok'] and all(v['frame']==3 for v in q['violations']),q
assert any(v['rule']=='upper arm' and abs(v['actual']-1.25)<1e-4 for v in q['violations']),q
assert any(v['rule']=='sleeve-local' and abs(v['actual']-1.10)<1e-4 for v in q['violations']),q
print('PASS bone-pose stretch and actual local object-scale gate')
