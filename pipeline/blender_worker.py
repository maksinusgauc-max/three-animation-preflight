"""Trusted local Blender worker. One .blend per shot; no edits to input files."""
import bpy, hashlib, json, math, os, sys, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
sys.path.insert(0,str(ROOT/'blender'))
from produce import write_json, lock, frame_valid, png_valid
from preflight import check_scene
from motion_guard import check_motion

def camera_at(s,cam,f):
    s.frame_set(f);bpy.context.view_layer.update()
    # The shot manifest chooses the camera explicitly. Do not silently override an authored conflicting cut.
    relevant=[m for m in s.timeline_markers if m.camera and m.frame<=f]
    if relevant and max(relevant,key=lambda m:m.frame).camera!=cam:
        raise ValueError(f'conflicting camera cut at frame {f}')
    s.camera=cam
    ec=cam.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if not all(math.isfinite(x) for row in ec.matrix_world for x in row):raise ValueError(f'nonfinite camera at {f}')

def run(job):
    s=bpy.context.scene;cam=s.objects.get(job['camera'])
    if cam is None or cam.type!='CAMERA':raise ValueError('missing named camera: '+job['camera'])
    a,b=job['frame_start'],job['frame_end']
    if abs(s.render.fps/s.render.fps_base-job['fps'])>1e-6:raise ValueError('authored scene FPS differs from project FPS; retime explicitly')
    if a<s.frame_start or b>s.frame_end:raise ValueError('shot range is outside authored Blender timeline')
    # A packed blend or explicitly hashed external dependencies is required for reliable invalidation.
    declared={Path(x).resolve() for x in job['dependencies']}
    unresolved=[]
    for raw in bpy.utils.blend_paths(absolute=True,packed=True,local=False):
        p=Path(raw).resolve()
        if p not in declared or not p.is_file():unresolved.append(str(p))
    if unresolved:raise ValueError('undeclared external assets; pack or declare every file: '+repr(unresolved[:20]))
    result={'ok':True,'fingerprint':job['fingerprint']}
    if job['stage']=='check':
        if len({m.frame for m in s.timeline_markers if m.camera})!=sum(bool(m.camera) for m in s.timeline_markers):raise ValueError('duplicate camera cut marker')
        for f in range(a,b+1):camera_at(s,cam,f)
        reports=[]
        for path in job['geometry_configs']:
            config=json.loads(Path(path).read_text(encoding='utf-8'))
            config['frames']={'start':a,'end':b,'step':1}
            rec=check_scene(config);reports.append(rec)
        motion=[]
        for path in job.get('motion_configs',[]):
            config=json.loads(Path(path).read_text(encoding='utf-8'))
            config['frames']={'start':a,'end':b,'step':1}
            motion.append(check_motion(config))
        result['geometry']=reports;result['motion']=motion;result['geometry_exempt_reason']=job['geometry_exempt_reason']
        result['ok']=all(x.get('ok') is True for x in reports+motion)
        if not result['ok']:result['violations']=[v for r in reports+motion for v in r.get('violations',[])]
        return result
    w,h=job['resolution'];s.render.resolution_x=w;s.render.resolution_y=h;s.render.resolution_percentage=100
    s.render.fps=job['fps'];s.render.fps_base=1;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
    s.render.use_file_extension=True;s.render.use_multiview=False;s.render.use_border=False
    folder=Path(job['cache'])/('preview' if job['stage']=='preview' else 'frames');folder.mkdir(parents=True,exist_ok=True)
    # Separate worker lock prevents duplicate workers after abrupt orchestrator termination.
    with lock(Path(job['cache'])/'worker.lock'):
        for f in job['frames']:
            if not a<=f<=b:raise ValueError('frame outside shot')
            path=folder/f'{f:06d}.png'
            if frame_valid(path,w,h):continue
            camera_at(s,cam,f);temp=folder/('temp-'+uuid.uuid4().hex+'.png')
            try:
                s.render.filepath=str(temp);bpy.ops.render.render(write_still=True)
                if not png_valid(temp,w,h):raise ValueError('invalid rendered PNG')
                with temp.open('rb') as fd:sha=hashlib.file_digest(fd,'sha256').hexdigest()
                os.replace(temp,path);write_json(path.with_suffix('.json'),{'sha256':sha})
            finally:temp.unlink(missing_ok=True)
    return result

jobpath=Path(sys.argv[sys.argv.index('--')+1])
try:
    result=run(json.loads(jobpath.read_text(encoding='utf-8')))
except Exception as exc:
    result={'ok':False,'error':str(exc)}
write_json(jobpath.parent/'result.json',result)
if not result['ok']:print('PRODUCTION GATE FAILED:',str(result)[-2500:],flush=True);sys.exit(1)
print('PRODUCTION GATE PASS',flush=True)
