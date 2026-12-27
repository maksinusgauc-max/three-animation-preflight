"""Rig-mapped, evaluated character motion gates. Independent of mesh anatomy."""
import bpy, json, math, sys
from pathlib import Path
from mathutils import Quaternion, Vector

def number(value,name,low=None,high=None):
    if type(value) not in (int,float) or not math.isfinite(value) or (low is not None and value<low) or (high is not None and value>high):
        raise ValueError(f'invalid {name}: {value!r}')
    return float(value)

def integer(value,name):
    if type(value) is not int:raise ValueError(f'{name} must be integer')
    return value

def bone_named(rig,name):
    if not isinstance(name,str) or not name or name not in rig.pose.bones:raise ValueError(f'missing mapped pose bone: {name}')
    return rig.pose.bones[name]

def rig_for(config):
    name=config.get('rig');rig=bpy.context.scene.objects.get(name) if isinstance(name,str) else None
    if not rig or rig.type!='ARMATURE':raise ValueError(f'mapped armature missing: {name}')
    return rig

def list_of(config,name):
    value=config.get(name,[])
    if not isinstance(value,list):raise ValueError(f'{name} must be list')
    return value

def require_names(rows,label):
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('name'),str) or not row['name'] or row['name'] in seen:
            raise ValueError(f'{label} requires unique nonempty rule names')
        seen.add(row['name'])

def axis_vector(raw):
    if not isinstance(raw,list) or len(raw)!=3:raise ValueError('axis must have 3 local components')
    v=Vector([number(x,'axis') for x in raw])
    if v.length<1e-8:raise ValueError('zero joint axis')
    return v.normalized()

def local_rotation(pb):
    # Recover the evaluated pose relative to armature rest and evaluated parent,
    # including constraints and inherited transforms, not the authored matrix_basis.
    if pb.parent:
        m=pb.bone.convert_local_to_pose(pb.matrix,pb.bone.matrix_local,parent_matrix=pb.parent.matrix,parent_matrix_local=pb.parent.bone.matrix_local,invert=True)
    else:m=pb.bone.convert_local_to_pose(pb.matrix,pb.bone.matrix_local,invert=True)
    q=m.to_quaternion().normalized()
    if not all(math.isfinite(x) for x in q):raise ValueError('nonfinite evaluated joint rotation')
    if q.w<0:q.negate()
    return q

def angle_degrees(q):
    q=q.normalized()
    return math.degrees(2*math.atan2(math.sqrt(q.x*q.x+q.y*q.y+q.z*q.z),abs(q.w)))

def swing_twist(q,axis):
    projection=Vector((q.x,q.y,q.z)).dot(axis)
    norm=math.hypot(q.w,projection)
    if norm<1e-8:return None,180.0
    twist=Quaternion((q.w/norm,*(axis*(projection/norm))))
    signed=math.degrees(2*math.atan2(projection,q.w))
    return signed,angle_degrees(q@twist.inverted())

def point_schema(spec,rig,scene):
    if not isinstance(spec,dict):raise ValueError('point must be object or mapped bone endpoint')
    if ('bone' in spec)==('object' in spec):raise ValueError('point must name exactly one of bone/object')
    if 'bone' in spec:
        bone_named(rig,spec['bone'])
        if spec.get('point','head') not in ('head','tail'):raise ValueError('bone endpoint must be head or tail')
    else:
        if not isinstance(spec['object'],str) or not scene.objects.get(spec['object']):raise ValueError(f'missing mapped marker: {spec}')
    return spec

def evaluate_point(spec,rig_eval,dg,scene,unit):
    if 'bone' in spec:
        b=bone_named(rig_eval,spec['bone']);p=rig_eval.matrix_world@(b.tail if spec.get('point')=='tail' else b.head)
    else:p=scene.objects[spec['object']].evaluated_get(dg).matrix_world.translation.copy()
    p=p*unit
    if not all(math.isfinite(x) for x in p):raise ValueError('nonfinite marker position')
    return p

def above(value,limit):return value>limit+1e-5
def below(value,limit):return value<limit-1e-5

def check_motion(config):
    if not isinstance(config,dict) or not isinstance(config.get('profile'),str) or not config['profile'].strip():raise ValueError('calibrated motion profile name required')
    rig=rig_for(config);scene=bpy.context.scene
    unit=number(config.get('meters_per_unit'),'meters_per_unit',1e-8,10000)
    if not isinstance(config.get('frames'),dict):raise ValueError('frames block required')
    a=integer(config['frames'].get('start'),'start');b=integer(config['frames'].get('end'),'end')
    if not scene.frame_start<=a<=b<=scene.frame_end or b-a+1>20000:raise ValueError('motion frame range outside scene or too large')
    if config['frames'].get('step',1)!=1:raise ValueError('motion gate requires every frame')
    fps=number(scene.render.fps/scene.render.fps_base,'scene fps',1e-3,1000)
    joints=list_of(config,'joints');lengths=list_of(config,'bone_lengths');plants=list_of(config,'plants');grounds=list_of(config,'ground_points');nostretch=list_of(config,'require_no_ik_stretch')
    require_names(joints,'joints');require_names(lengths,'bone_lengths');require_names(plants,'plants');require_names(grounds,'ground_points')
    if not any((joints,lengths,plants,grounds,nostretch,config.get('root_motion'))):raise ValueError('motion profile contains no checks')
    parsed_j=[]
    for rule in joints:
        bone_named(rig,rule.get('bone'));axis=axis_vector(rule.get('axis'))
        lo=number(rule.get('twist_min_deg'),'twist_min_deg',-180,180);hi=number(rule.get('twist_max_deg'),'twist_max_deg',lo,180)
        swing=number(rule.get('max_swing_deg'),'max_swing_deg',0,180)
        speed=number(rule['max_angular_speed_deg_s'],'max_angular_speed_deg_s',0) if 'max_angular_speed_deg_s' in rule else None
        parsed_j.append((rule,axis,lo,hi,swing,speed))
    parsed_l=[]
    for rule in lengths:
        pb=bone_named(rig,rule.get('bone'));ref=number(pb.bone.length,'rest bone length',1e-8)
        ratio=number(rule['expected_ratio'],'expected_ratio',1e-6) if 'expected_ratio' in rule else 1.0
        tol=number(rule.get('max_relative_deviation'),'max_relative_deviation',0,1)
        parsed_l.append((rule,ref,ratio,tol))
    parsed_p=[]
    for rule in plants:
        point_schema(rule.get('point'),rig,scene)
        start=integer(rule.get('start'),'plant start');end=integer(rule.get('end'),'plant end')
        if not a<=start<=end<=b:raise ValueError(f'plant window must be inside shot: {rule["name"]}')
        ground=number(rule.get('ground_z_m'),'ground_z_m');drift=number(rule.get('max_horizontal_drift_m'),'max_horizontal_drift_m',0)
        low=number(rule.get('min_height_m'),'min_height_m');high=number(rule.get('max_height_m'),'max_height_m',low)
        parsed_p.append((rule,start,end,ground,drift,low,high))
    for rule in grounds:
        point_schema(rule.get('point'),rig,scene);number(rule.get('min_z_m'),'min_z_m')
    for name in nostretch:bone_named(rig,name)
    root=config.get('root_motion')
    if root is not None:
        if not isinstance(root,dict):raise ValueError('root_motion must be object')
        point_schema(root.get('point'),rig,scene)
        if not any(k in root for k in ('max_speed_m_s','max_acceleration_m_s2')):raise ValueError('root_motion requires speed or acceleration limit')
        for k in ('max_speed_m_s','max_acceleration_m_s2'):
            if k in root:number(root[k],k,0)
    old=scene.frame_current;old_sub=scene.frame_subframe
    findings=[];rows=[];prev={};anchors={};old_pos=None;old_velocity=None
    def issue(frame,kind,name,value,expected):
        findings.append({'frame':frame,'kind':kind,'rule':name,'actual':value,'expected':expected})
    try:
        # Settings may be animated, so inspect evaluated IK flags at each frame.
        for f in range(a,b+1):
            scene.frame_set(f);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();re=rig.evaluated_get(dg)
            row={'frame':f,'joints':[],'bone_lengths':[],'plants':[],'ground_points':[]}
            for name in nostretch:
                pb=bone_named(re,name)
                if pb.ik_stretch>1e-5:issue(f,'ik_stretch',name,float(pb.ik_stretch),0)
                for c in pb.constraints:
                    if c.type=='IK' and not c.mute and c.influence>0 and c.use_stretch:issue(f,'ik_constraint_stretch',name+':'+c.name,True,False)
            for rule,axis,lo,hi,max_swing,max_speed in parsed_j:
                name=rule['name'];pb=bone_named(re,rule['bone']);q=local_rotation(pb);tw,swing=swing_twist(q,axis)
                record={'name':name,'twist_deg':tw,'swing_deg':swing}
                if tw is None:issue(f,'joint_twist_ambiguous',name,None,[lo,hi])
                elif below(tw,lo) or above(tw,hi):issue(f,'joint_twist',name,tw,[lo,hi])
                if above(swing,max_swing):issue(f,'joint_swing',name,swing,max_swing)
                if name in prev:
                    speed=angle_degrees(prev[name].rotation_difference(q))*fps;record['angular_speed_deg_s']=speed
                    if max_speed is not None and above(speed,max_speed):issue(f,'joint_speed',name,speed,max_speed)
                prev[name]=q.copy();row['joints'].append(record)
            for rule,ref,ratio,tol in parsed_l:
                pb=bone_named(re,rule['bone']);actual=number((pb.tail-pb.head).length/ref,'evaluated bone length ratio',0)
                row['bone_lengths'].append({'name':rule['name'],'ratio':actual})
                if above(abs(actual-ratio),ratio*tol):issue(f,'bone_length',rule['name'],actual,[ratio*(1-tol),ratio*(1+tol)])
            for rule,start,end,ground,max_drift,low,high in parsed_p:
                if not start<=f<=end:continue
                name=rule['name'];p=evaluate_point(rule['point'],re,dg,scene,unit)
                anchor=anchors.setdefault(name,p.copy())
                drift=math.hypot(p.x-anchor.x,p.y-anchor.y);height=p.z-ground
                row['plants'].append({'name':name,'horizontal_drift_m':drift,'height_m':height})
                if above(drift,max_drift):issue(f,'foot_slide',name,drift,max_drift)
                if below(height,low) or above(height,high):issue(f,'foot_height',name,height,[low,high])
            for rule in grounds:
                p=evaluate_point(rule['point'],re,dg,scene,unit)
                row['ground_points'].append({'name':rule['name'],'z_m':p.z})
                if below(p.z,rule['min_z_m']):issue(f,'ground_penetration',rule['name'],p.z,rule['min_z_m'])
            if root is not None:
                p=evaluate_point(root['point'],re,dg,scene,unit);record={'position_m':list(p)}
                if old_pos is not None:
                    velocity=(p-old_pos)*fps;speed=velocity.length;record['speed_m_s']=speed
                    if 'max_speed_m_s' in root and above(speed,root['max_speed_m_s']):issue(f,'root_speed','root',speed,root['max_speed_m_s'])
                    if old_velocity is not None:
                        acceleration=(velocity-old_velocity).length*fps;record['acceleration_m_s2']=acceleration
                        if 'max_acceleration_m_s2' in root and above(acceleration,root['max_acceleration_m_s2']):issue(f,'root_acceleration','root',acceleration,root['max_acceleration_m_s2'])
                    old_velocity=velocity.copy()
                old_pos=p.copy();row['root']=record
            rows.append(row)
    finally:scene.frame_set(old,subframe=old_sub);bpy.context.view_layer.update()
    return {'ok':not findings,'profile':config['profile'],'rig':rig.name,'frames_checked':len(rows),'fps':fps,'frames':rows,'violations':findings}

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    if len(args)!=2:raise SystemExit('usage: -- config.json report.json')
    cfg,out=map(lambda x:Path(x).resolve(),args)
    if out in (cfg,Path(bpy.data.filepath).resolve()) or out.suffix.lower()!='.json':raise SystemExit(2)
    try:result=check_motion(json.loads(cfg.read_text(encoding='utf-8')));code=0 if result['ok'] else 1
    except Exception as exc:result={'ok':False,'error':str(exc)};code=2
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print('MOTION GATE', 'PASS' if code==0 else 'FAIL',len(result.get('violations',[])),flush=True);sys.exit(code)
