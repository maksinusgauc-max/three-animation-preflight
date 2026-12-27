"""Original disposable fixture, no private models."""
import bpy, math, sys, json
from pathlib import Path
def fixture(mode='clean'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.frame_start=1;s.frame_end=5;s.render.fps=24;s.render.fps_base=1
    arm=bpy.data.armatures.new('Armature');rig=bpy.data.objects.new('Rig',arm);s.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
    for name,x in [('Knee',0),('Wrist',1),('Shin',2)]:
        bone=arm.edit_bones.new(name);bone.head=(x,0,0);bone.tail=(x,1,0)
    bpy.ops.object.mode_set(mode='OBJECT')
    knee=rig.pose.bones['Knee'];wrist=rig.pose.bones['Wrist'];shin=rig.pose.bones['Shin']
    for pb in (knee,wrist,shin):pb.rotation_mode='XYZ';pb.ik_stretch=0
    foot=bpy.data.objects.new('FootMarker',None);s.collection.objects.link(foot)
    root=bpy.data.objects.new('Root',None);s.collection.objects.link(root)
    for f in range(1,6):
        knee.rotation_euler=(math.radians(-60 if mode=='bad' and f==3 else 10+f*3),0,0)
        wrist.rotation_euler=(0,math.radians(130 if mode=='bad' and f==3 else f*2),0)
        shin.scale=(1,1.3 if mode=='bad' and f==3 else 1,1)
        for pb,field in [(knee,'rotation_euler'),(wrist,'rotation_euler'),(shin,'scale')]:pb.keyframe_insert(data_path=field,frame=f)
        foot.location=(.25 if mode=='bad' and f==3 else 0,0,-.05 if mode=='bad' and f==3 else .01);foot.keyframe_insert(data_path='location',frame=f)
        root.location=(3 if mode=='bad' and f==3 else f*.025,0,1);root.keyframe_insert(data_path='location',frame=f)
    s.frame_set(1)
    cfg={'profile':'fixture-human','rig':'Rig','meters_per_unit':1,'frames':{'start':1,'end':5},
         'joints':[{'name':'knee','bone':'Knee','axis':[1,0,0],'twist_min_deg':0,'twist_max_deg':100,'max_swing_deg':5,'max_angular_speed_deg_s':200},
                   {'name':'wrist','bone':'Wrist','axis':[0,1,0],'twist_min_deg':-80,'twist_max_deg':80,'max_swing_deg':40,'max_angular_speed_deg_s':200}],
         'bone_lengths':[{'name':'shin','bone':'Shin','expected_ratio':1,'max_relative_deviation':.02}],
         'plants':[{'name':'left stance','point':{'object':'FootMarker'},'start':1,'end':5,'ground_z_m':0,'max_horizontal_drift_m':.025,'max_height_m':.035,'min_height_m':-.005}],
         'root_motion':{'point':{'object':'Root'},'max_speed_m_s':3,'max_acceleration_m_s2':5},
         'require_no_ik_stretch':['Knee','Wrist','Shin']}
    return rig,cfg

if __name__=='__main__':
    d=Path(sys.argv[sys.argv.index('--')+1]);d.mkdir(parents=True,exist_ok=True)
    rig,cfg=fixture('bad');bpy.ops.wm.save_as_mainfile(filepath=str(d/'bad.blend'))
    rig,cfg=fixture();knee=rig.pose.bones['Knee'];knee.rotation_euler.x=math.radians(160);knee.keyframe_insert(data_path='rotation_euler',frame=3)
    cfg['joints'][0].pop('max_angular_speed_deg_s')
    cfg['rig_settings']={'disable_ik_stretch_bones':['Knee'],'rotation_limits':[{'bone':'Knee','axes':{'x':[0,80],'y':[-5,5],'z':[-5,5]}}]}
    (d/'profile.json').write_text(json.dumps(cfg));bpy.ops.wm.save_as_mainfile(filepath=str(d/'overbend.blend'))
