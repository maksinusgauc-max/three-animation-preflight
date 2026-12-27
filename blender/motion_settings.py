"""Apply explicitly mapped constraints to a new Blender file only after motion gate passes."""
import bpy, json, math, os, sys, uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from motion_guard import check_motion,rig_for,bone_named,number

def apply_settings(config):
    rig=rig_for(config);settings=config.get('rig_settings')
    if not isinstance(settings,dict):raise ValueError('rig_settings block required')
    names=settings.get('disable_ik_stretch_bones',[]);limits=settings.get('rotation_limits',[])
    if not isinstance(names,list) or not isinstance(limits,list) or not (names or limits):raise ValueError('explicit rig settings required')
    no_stretch=[bone_named(rig,name) for name in names]
    checked=[];seen=set()
    # Validate everything before changing the scene.
    for rule in limits:
        pb=bone_named(rig,rule.get('bone'))
        if pb.name in seen or pb.constraints.get('Preflight Motion Limit'):raise ValueError('duplicate/existing managed constraint: '+pb.name)
        seen.add(pb.name);axes=rule.get('axes')
        if not isinstance(axes,dict) or not axes or not set(axes)<={'x','y','z'}:raise ValueError('explicit local Euler axes required')
        vals={}
        for axis,bounds in axes.items():
            if not isinstance(bounds,list) or len(bounds)!=2:raise ValueError('axis bounds must be [min,max]')
            lo=number(bounds[0],'Euler minimum',-180,180);hi=number(bounds[1],'Euler maximum',lo,180);vals[axis]=(lo,hi)
        checked.append((pb,vals))
    for pb in no_stretch:
        pb.ik_stretch=0
        for c in pb.constraints:
            if c.type=='IK':c.use_stretch=False
    for pb,vals in checked:
        c=pb.constraints.new('LIMIT_ROTATION');c.name='Preflight Motion Limit';c.owner_space='LOCAL';c.influence=1.0
        if hasattr(c,'euler_order'):c.euler_order='XYZ'
        for axis,(lo,hi) in vals.items():
            setattr(c,'use_limit_'+axis,True);setattr(c,'min_'+axis,math.radians(lo));setattr(c,'max_'+axis,math.radians(hi))
    bpy.context.view_layer.update()
    return {'stretch_bones':[x.name for x in no_stretch],'rotation_limit_bones':[x.name for x,_ in checked]}

def main():
    args=sys.argv[sys.argv.index('--')+1:]
    if len(args)!=3:raise SystemExit('usage: -- config.json new.blend report.json')
    cfg,out,report=map(lambda x:Path(x).resolve(),args);source=Path(bpy.data.filepath).resolve()
    temp=None
    try:
        if not bpy.data.filepath or out==source or out.exists() or out.suffix.lower()!='.blend':raise ValueError('output must be a new .blend (never overwrite input or existing files)')
        if report in (source,out,cfg):raise ValueError('report path must be separate')
        config=json.loads(cfg.read_text(encoding='utf-8'))
        changes=apply_settings(config);result=check_motion(config);result['applied_settings']=changes
        if not result['ok']:
            code=1
        else:
            out.parent.mkdir(parents=True,exist_ok=True)
            temp=out.with_name('.'+out.stem+'-'+uuid.uuid4().hex+'.blend')
            bpy.ops.wm.save_as_mainfile(filepath=str(temp),copy=True)
            if not temp.is_file() or temp.stat().st_size==0:raise ValueError('Blender did not save new copy')
            os.link(temp,out) # atomic exclusive creation; fails closed if output already exists
            result['output']=str(out);code=0
    except Exception as exc:result={'ok':False,'error':str(exc)};code=2
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    # Never overwrite the source or config with a report, even on invalid paths.
    if report not in (source,out,cfg):report.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print('MOTION SETTINGS', 'PASS' if code==0 else 'FAIL',flush=True);return code

if __name__=='__main__':raise SystemExit(main())
