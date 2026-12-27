"""Actual Blender pose tests; no private characters."""
import bpy, math, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from motion_guard import check_motion

from motion_fixture import fixture

rig,cfg=fixture()
cfg['ground_points']=[{'name':'sole','point':{'object':'FootMarker'},'min_z_m':-.005}]
r=check_motion(cfg);assert r['ok'],r
assert r['frames_checked']==5
assert max(x['joints'][0]['twist_deg'] for x in r['frames'])>20,r
rig,cfg=fixture('bad')
cfg['ground_points']=[{'name':'sole','point':{'object':'FootMarker'},'min_z_m':-.005}]
r=check_motion(cfg);assert not r['ok'],r
kinds={v['kind'] for v in r['violations']}
assert {'joint_twist','joint_speed','bone_length','foot_slide','foot_height','ground_penetration','root_speed','root_acceleration'}<=kinds,kinds
assert any(v['frame']==3 for v in r['violations'])
rig,cfg=fixture();rig.pose.bones['Knee'].ik_stretch=.5
r=check_motion(cfg);assert not r['ok'] and any(v['kind']=='ik_stretch' for v in r['violations'])
rig,cfg=fixture()
cfg['joints'][0]['bone']='DoesNotExist'
try:check_motion(cfg);raise AssertionError('missing bone accepted')
except ValueError:pass
# Check actual settings modifier on an exaggerated but otherwise supported joint.
from motion_settings import apply_settings
rig,cfg=fixture()
knee=rig.pose.bones['Knee'];knee.rotation_euler.x=math.radians(160);knee.keyframe_insert(data_path='rotation_euler',frame=3)
cfg['joints'][0].pop('max_angular_speed_deg_s')
r=check_motion(cfg);assert not r['ok']
cfg['rig_settings']={'disable_ik_stretch_bones':['Knee'],'rotation_limits':[{'bone':'Knee','axes':{'x':[0,80],'y':[-5,5],'z':[-5,5]}}]}
apply_settings(cfg)
r=check_motion(cfg);assert r['ok'],r
assert max(x['joints'][0]['twist_deg'] for x in r['frames'])<=80.01

# A parent can rotate without adding rotation or speed to its child joint.
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;s.frame_start=1;s.frame_end=3;s.render.fps=24;s.render.fps_base=1
arm=bpy.data.armatures.new('Chain');rig=bpy.data.objects.new('Chain',arm);s.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
parent=arm.edit_bones.new('Parent');parent.head=(0,0,0);parent.tail=(0,1,0)
child=arm.edit_bones.new('Child');child.head=(0,1,0);child.tail=(0,2,0);child.parent=parent;child.use_connect=True
bpy.ops.object.mode_set(mode='OBJECT')
parent=rig.pose.bones['Parent'];child=rig.pose.bones['Child'];parent.rotation_mode='XYZ';child.rotation_mode='XYZ'
for f in (1,2,3):
    parent.rotation_euler.z=math.radians(50*f);parent.keyframe_insert(data_path='rotation_euler',frame=f)
c={'profile':'parent invariance','rig':'Chain','meters_per_unit':1,'frames':{'start':1,'end':3},
   'joints':[{'name':'child','bone':'Child','axis':[1,0,0],'twist_min_deg':-.1,'twist_max_deg':.1,'max_swing_deg':.1,'max_angular_speed_deg_s':.1}]}
r=check_motion(c);assert r['ok'],r
child.rotation_euler.y=math.radians(60);child.keyframe_insert(data_path='rotation_euler',frame=2)
r=check_motion(c);assert not r['ok'] and any(v['kind']=='joint_swing' for v in r['violations'])

print('MOTION TEST PASS: valid, backward knee, wrist jump, stretch, slipping foot, ground, root teleport, mapped settings')
