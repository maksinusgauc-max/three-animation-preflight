"""Generate starter motion profiles for the known bundled MPFB game-engine rigs."""
import argparse, json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from motion_guard import number,bone_named

def direction(b):
    v=b.tail_local-b.head_local
    if v.length<1e-8:raise ValueError(f'zero-length bone {b.name}')
    return v.normalized()

def local_axis(b,axis):
    return list((b.matrix_local.to_3x3().inverted()@axis).normalized())

def build_profile(rig,*,mode='walk',start,end,floor_z_m,plants=()):
    if rig.type!='ARMATURE' or not rig.name.endswith('_Rig'):raise ValueError('select a known MPFB character bank rig')
    scene=bpy.context.scene
    if rig.name not in scene.objects:raise ValueError('rig is not in active scene')
    if mode not in ('walk','run'):raise ValueError('mode must be walk or run')
    if type(start) is not int or type(end) is not int or not scene.frame_start<=start<=end<=scene.frame_end:raise ValueError('invalid shot frames')
    identity=rig.name[:-4];bones=rig.data.bones
    for name in ['Root']+[x+'_'+s for x in ('upperarm','lowerarm','hand','thigh','calf','foot') for s in ('l','r')]:bone_named(rig,name)
    markers={s:identity+'_Sole_'+s.upper() for s in ('l','r')}
    for name in markers.values():
        m=scene.objects.get(name)
        if m is None or m.parent!=rig or m.parent_type!='BONE':raise ValueError('mapped sole marker missing or not parented to rig: '+name)
    floor=number(floor_z_m,'floor metres');unit=number(scene.unit_settings.scale_length,'metres per unit',1e-8)
    fast=mode=='run';rules=[];lengths=[]
    for side in ('l','r'):
        upper=bones['thigh_'+side];lower=bones['calf_'+side];d1=direction(upper);d2=direction(lower)
        # Bank characters face armature -Y with +Z up. +X bends the lower leg backward.
        # Derive neutral signed bend and convert +X to this bone's measured local rest basis.
        hinge=Vector((1,0,0));bend=math.degrees(math.atan2(hinge.dot(d1.cross(d2)),d1.dot(d2)))
        if abs(bend)>45:raise ValueError('unexpected rest knee orientation; manually calibrate')
        rules.append({'name':'knee_'+side,'bone':lower.name,'axis':local_axis(lower,hinge),'twist_min_deg':-5-bend,'twist_max_deg':145-bend,
                      'max_swing_deg':18,'max_angular_speed_deg_s':1000 if fast else 600})
        upper=bones['upperarm_'+side];lower=bones['lowerarm_'+side];d1=direction(upper);d2=direction(lower)
        hinge=d1.cross(d2)
        if hinge.length<.05:raise ValueError('elbow bend plane is ambiguous, manually calibrate')
        bend=math.degrees(d1.angle(d2))
        if bend>90:raise ValueError('unexpected rest elbow orientation')
        rules.append({'name':'elbow_'+side,'bone':lower.name,'axis':local_axis(lower,hinge.normalized()),'twist_min_deg':-8-bend,'twist_max_deg':150-bend,
                      'max_swing_deg':30,'max_angular_speed_deg_s':1000 if fast else 600})
        rules.append({'name':'wrist_'+side,'bone':'hand_'+side,'axis':[0,1,0],'twist_min_deg':-100,'twist_max_deg':100,'max_swing_deg':90,'max_angular_speed_deg_s':1100 if fast else 750})
        for x in ('upperarm','lowerarm','thigh','calf'):
            name=x+'_'+side;lengths.append({'name':name,'bone':name,'expected_ratio':1,'max_relative_deviation':.025})
    plant_rules=[]
    for i,window in enumerate(plants):
        side=window['side']
        if side not in markers:raise ValueError('plant side must be l/r')
        a,b=window['start'],window['end']
        if type(a) is not int or type(b) is not int or not start<=a<=b<=end:raise ValueError('plant outside clip')
        plant_rules.append({'name':f'{side}-plant-{i}','point':{'object':markers[side]},'start':a,'end':b,
                            'ground_z_m':number(window.get('ground_z_m',floor),'plant floor'),'max_horizontal_drift_m':.03,'min_height_m':-.01,'max_height_m':.035})
    return {'profile':f'{identity} {mode} STARTER from measured rest axes; approve actual motion before rendering',
            'rig':rig.name,'meters_per_unit':unit,'frames':{'start':start,'end':end},'joints':rules,'bone_lengths':lengths,'plants':plant_rules,
            'ground_points':[{'name':'floor_'+side,'point':{'object':name},'min_z_m':floor-.01} for side,name in markers.items()],
            'root_motion':{'point':{'bone':'Root','point':'head'},'max_speed_m_s':8 if fast else 3,'max_acceleration_m_s2':30 if fast else 12},
            'require_no_ik_stretch':[x['bone'] for x in lengths],
            'rig_settings':{'disable_ik_stretch_bones':[x['bone'] for x in lengths]}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rig',required=True);p.add_argument('--mode',choices=['walk','run'],default='walk');p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True);p.add_argument('--floor-z-m',type=float,required=True);p.add_argument('--plants');p.add_argument('--output',required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);rig=bpy.context.scene.objects.get(a.rig)
    if rig is None:raise ValueError('rig missing')
    output=Path(a.output)
    if output.suffix.lower()!='.json' or output.exists():raise ValueError('output must be a new JSON file')
    windows=json.loads(Path(a.plants).read_text()) if a.plants else []
    if not isinstance(windows,list):raise ValueError('plant file must be list')
    result=build_profile(rig,mode=a.mode,start=a.start,end=a.end,floor_z_m=a.floor_z_m,plants=windows)
    with output.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    print('MPFB STARTER PROFILE',str(output),flush=True)

if __name__=='__main__':main()
