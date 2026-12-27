"""Local shot production orchestrator. Run with trusted Blender sources only."""
from __future__ import annotations
import argparse, contextlib, hashlib, json, math, os, re, shutil, struct, subprocess, sys, tempfile, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT/'pipeline'/'blender_worker.py'
class StageFailure(RuntimeError): pass

class StageRegistry:
    """Explicit trusted Python adapters. No code or executable names from project JSON."""
    def __init__(self): self._stages={}
    def register(self,name,adapter):
        if not isinstance(name,str) or not name or name in self._stages or not callable(adapter):
            raise ValueError(f'invalid or duplicate stage: {name}')
        self._stages[name]=adapter
    def run(self,name,context):
        if name not in self._stages: raise ValueError(f'unknown stage: {name}')
        result=self._stages[name](context)
        if not isinstance(result,dict) or result.get('ok') is not True:
            raise StageFailure(f'{name} failed: {result}')
        return result
    def run_chain(self,names,inputs):
        """Pass each successful output to the next registered adapter, stop on any failure."""
        if not isinstance(inputs,dict):raise ValueError('chain inputs must be mapping')
        outputs=[]
        for name in names:
            outputs.append(self.run(name,{'inputs':inputs,'previous':outputs[-1] if outputs else None}))
        return outputs

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def file_hash(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def read_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))

def write_json(p,value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('w',encoding='utf-8') as f:
            json.dump(value,f,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(temp,p)
    finally:
        if temp.exists():temp.unlink()

def execute(args):
    p=subprocess.run([str(x) for x in args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
    if p.returncode:raise StageFailure(f'command failed ({p.returncode}): {Path(str(args[0])).name}\n{p.stdout[-5000:]}')
    return p.stdout

@contextlib.contextmanager
def lock(path):
    """OS-released advisory lock; a crash never leaves an unrecoverable lockfile."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        f.seek(0,2)
        if f.tell()==0:f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e:raise StageFailure('project already running') from e
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as e:raise StageFailure('project already running') from e
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)

def int_value(v,label,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ValueError(f'{label} must be integer {lo}..{hi}')
    return v

def png_valid(p,width,height):
    # Blender publishes only files it has written; hash receipts ensure no later byte changes.
    try:
        with p.open('rb') as f:
            hdr=f.read(24);f.seek(-12,2);end=f.read(12)
        return hdr.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR') and struct.unpack('>II',hdr[16:24])==(width,height) and end==b'\x00\x00\x00\x00IEND\xaeB\x60\x82'
    except (OSError,ValueError,struct.error):return False

def frame_valid(path,width,height):
    try:
        r=read_json(path.with_suffix('.json'))
        return png_valid(path,width,height) and r=={'sha256':file_hash(path)}
    except (OSError,ValueError,TypeError):return False

def evidence_valid(path,fingerprint):
    try:
        r=read_json(path)
        return r.get('ok') is True and r.get('fingerprint')==fingerprint
    except (OSError,ValueError,AttributeError):return False

class Project:
    def __init__(self, path, blender='blender', registry=None):
        self.path=Path(path).resolve(); self.base=self.path.parent
        self.work=self.base/'.production-cache';self.blender=blender
        self.registry=registry or StageRegistry()
        c=read_json(self.path)
        if not isinstance(c,dict) or c.get('schema')!=1:raise ValueError('project schema must be 1')
        self.width=int_value(c.get('width'),'width',32,8192);self.height=int_value(c.get('height'),'height',32,8192)
        if self.width%2 or self.height%2:raise ValueError('H.264 output dimensions must be even')
        self.fps=int_value(c.get('fps'),'fps',1,120)
        self.threads=int_value(c.get('threads',2),'threads',1,64)
        self.output=self.resolve(c.get('output','output/final.mp4'),must_exist=False)
        if self.output.suffix.lower()!='.mp4':raise ValueError('output must be .mp4')
        if self.output.is_relative_to(self.work):raise ValueError('output must be outside cache')
        self.audio=self.resolve(c['audio']) if 'audio' in c else None
        self.audio_sha=file_hash(self.audio) if self.audio else None
        self.blender_version=execute([blender,'--version']).splitlines()[0]
        self.tool_hash=digest({str(f.relative_to(ROOT)):file_hash(f) for f in sorted([WORKER,Path(__file__).resolve(),ROOT/'blender'/'preflight.py',ROOT/'blender'/'proportion_guard.py',ROOT/'blender'/'anatomy_guard.py',ROOT/'blender'/'camera_preflight.py',ROOT/'blender'/'motion_guard.py'])})
        self.shots=[];ids=set()
        if not isinstance(c.get('shots'),list) or not c['shots']:raise ValueError('shots must be non-empty list')
        for s in c['shots']:
            self.shots.append(self.parse_shot(s,ids))
        if sum(len(s['frames']) for s in self.shots)>200000:raise ValueError('project exceeds 200000 frames')
        self.register_defaults()

    def resolve(self,value,must_exist=True):
        if not isinstance(value,str) or not value:raise ValueError('expected path string')
        p=(self.base/value).resolve()
        # Explicit project-contained inputs prevent accidental reads/overwrites beyond the project.
        if not p.is_relative_to(self.base):raise ValueError(f'path outside project: {value}')
        if must_exist and not p.is_file():raise ValueError(f'file missing: {value}')
        return p

    def parse_shot(self,s,ids):
        if not isinstance(s,dict):raise ValueError('shot must be object')
        name=s.get('id')
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',name) or name in ids:raise ValueError('invalid or duplicate shot id')
        ids.add(name)
        start=int_value(s.get('start'),'start',-100000,1000000);end=int_value(s.get('end'),'end',start,1000000)
        if end-start+1>20000:raise ValueError('shot exceeds 20000 frames')
        camera=s.get('camera')
        if not isinstance(camera,str) or not camera:raise ValueError('camera required')
        blend=self.resolve(s.get('blend'))
        if blend.suffix.lower()!='.blend':raise ValueError('source must be .blend')
        configs=s.get('geometry_configs',[]);motion=s.get('motion_configs',[]);deps=s.get('dependencies',[])
        if not isinstance(configs,list) or not isinstance(motion,list) or not isinstance(deps,list):raise ValueError('geometry_configs, motion_configs and dependencies must be arrays')
        configs=[self.resolve(x) for x in configs];motion=[self.resolve(x) for x in motion];deps=[self.resolve(x) for x in deps]
        exempt=s.get('geometry_exempt_reason')
        if not configs and (not isinstance(exempt,str) or not exempt.strip()):raise ValueError('geometry configs or explicit exemption required')
        if configs and exempt:raise ValueError('geometry exemption cannot accompany configs')
        inputs={str(p.relative_to(self.base)):file_hash(p) for p in (blend,*configs,*motion,*deps)}
        definition={'tool':self.tool_hash,'blender_version':self.blender_version,'width':self.width,'height':self.height,'fps':self.fps,'shot':s,'source_hashes':inputs}
        key=digest(definition)
        return {'id':name,'fingerprint':key,'cache':self.work/name/key,'blend':blend,'camera':camera,'frames':list(range(start,end+1)),'configs':configs,'motion_configs':motion,'dependencies':deps,'exempt':exempt,'source_hashes':inputs}

    def fresh(self,s):
        for name,value in s['source_hashes'].items():
            if file_hash(self.base/name)!=value:raise StageFailure(f'{s["id"]}: source changed during run; rerun')

    def frame_paths(self,s,preview=False):
        frames=s['frames']
        if preview:
            stride=max(1,math.ceil(self.fps/6))
            frames=sorted(set(frames[::stride])|{frames[0],frames[len(frames)//2],frames[-1]})
        return [s['cache']/('preview' if preview else 'frames')/f'{i:06d}.png' for i in frames]

    def preview_size(self):return max(32,(self.width//4)*2),max(32,(self.height//4)*2)
    def sheet_paths(self,s):
        frames=s['frames']
        return [s['cache']/'preview'/f'{i:06d}.png' for i in sorted({frames[0],frames[len(frames)//2],frames[-1]})]

    def preview_info(self,s):
        paths=self.frame_paths(s,True);w,h=self.preview_size()
        if not all(frame_valid(p,w,h) for p in paths):return None
        sheet=s['cache']/'preview-sheet.png';video=s['cache']/'preview.mp4'
        try:
            if not png_valid(sheet,w*len(self.sheet_paths(s)),h):return None
            report=read_json(s['cache']/'preview.report.json')
            frames=[file_hash(p) for p in paths]
            if report.get('ok') is not True or report.get('source_hashes')!=frames or report.get('sha256')!=file_hash(video):return None
            return {'frames':frames,'sheet':file_hash(sheet),'video':report['sha256']}
        except (OSError,ValueError,AttributeError):return None

    def approved(self,s):
        try:
            a=read_json(s['cache']/'approval.json');info=self.preview_info(s)
            return info is not None and a=={'fingerprint':s['fingerprint'],'preview':info} and evidence_valid(s['cache']/'check.json',s['fingerprint'])
        except (OSError,ValueError):return False

    def shot_summary(self):
        return [{'id':s['id'],'fingerprint':s['fingerprint'],'frames':len(s['frames'])} for s in self.shots]

    def status(self):
        shots=[{'id':s['id'],'fingerprint':s['fingerprint'],'cache':str(s['cache']),
            'checked':evidence_valid(s['cache']/'check.json',s['fingerprint']),
            'preview_ready':self.preview_info(s) is not None,'approved':self.approved(s),
            'rendered_frames':sum(frame_valid(p,self.width,self.height) for p in self.frame_paths(s)),'expected_frames':len(s['frames'])} for s in self.shots]
        current=False
        report_path=self.output.with_suffix('.report.json')
        try:
            r=read_json(report_path)
            current=(r.get('ok') is True and r.get('shots')==self.shot_summary()
                     and r.get('audio_sha256')==self.audio_sha and r.get('sha256')==file_hash(self.output)
                     and all(x['approved'] and x['rendered_frames']==x['expected_frames'] for x in shots))
        except (OSError,ValueError,AttributeError):pass
        return {'ok':True,'shots':shots,'final':{'current':current,'path':str(self.output),'report':str(report_path)}}

    def select(self,name):
        selected=self.shots if name=='all' else [s for s in self.shots if s['id']==name]
        if not selected:raise ValueError(f'unknown shot: {name}')
        return selected

    def worker(self,s,stage,frames=(),resolution=None):
        self.fresh(s);s['cache'].mkdir(parents=True,exist_ok=True)
        job={'stage':stage,'camera':s['camera'],'frame_start':s['frames'][0],'frame_end':s['frames'][-1],
             'fps':self.fps,'resolution':list(resolution or (self.width,self.height)),
             'frames':list(frames),'cache':str(s['cache']),'fingerprint':s['fingerprint'],
             'geometry_configs':[str(x) for x in s['configs']],'motion_configs':[str(x) for x in s['motion_configs']],'geometry_exempt_reason':s['exempt'],
             'dependencies':[str(x) for x in s['dependencies']]}
        with tempfile.TemporaryDirectory(prefix='job-',dir=s['cache']) as td:
            jobpath=Path(td)/'job.json';write_json(jobpath,job)
            try:log=execute([self.blender,'-b','--factory-startup','--disable-autoexec',s['blend'],'-t',self.threads,'--python-exit-code','2','--python',WORKER,'--',jobpath])
            except StageFailure as e:
                self.fresh(s)
                report=Path(td)/'result.json'
                if report.is_file() and stage=='check':
                    result=read_json(report)
                    if isinstance(result,dict):
                        result.update(ok=False,fingerprint=s['fingerprint'])
                        write_json(s['cache']/'check.json',result)
                raise
            self.fresh(s)
            result=read_json(Path(td)/'result.json')
            if result.get('ok') is not True or result.get('fingerprint')!=s['fingerprint']:raise StageFailure(f'{s["id"]}: {result}')
            return result

    def check(self,s):
        self.fresh(s)
        if evidence_valid(s['cache']/'check.json',s['fingerprint']):return {'ok':True,'cached':True}
        result=self.worker(s,'check');write_json(s['cache']/'check.json',result)
        return result

    def preview(self,s):
        self.registry.run('check',s)
        w,h=self.preview_size(); paths=self.frame_paths(s,True)
        missing=[int(p.stem) for p in paths if not frame_valid(p,w,h)]
        if missing:self.worker(s,'preview',missing,(w,h))
        if not all(frame_valid(p,w,h) for p in paths):raise StageFailure('preview frame validation failed')
        sheet=s['cache']/'preview-sheet.png';sheet_paths=self.sheet_paths(s)
        if missing or not png_valid(sheet,w*len(sheet_paths),h):
            temp=sheet.with_name('sheet-'+uuid.uuid4().hex+'.png')
            args=['ffmpeg','-v','error','-y']
            for p in sheet_paths:args+=['-i',p]
            if len(sheet_paths)>1:args+=['-filter_complex_threads','1','-filter_complex',f'hstack=inputs={len(sheet_paths)}']
            try:execute(args+['-frames:v','1','-threads','1',temp]);os.replace(temp,sheet)
            finally:temp.unlink(missing_ok=True)
        if not self.preview_info(s):
            # Repeat sampled poses until the next sample, retaining exact shot duration.
            # These repeats are explicitly a low-rate motion preview, never final render frames.
            with tempfile.TemporaryDirectory(prefix='proxy-',dir=s['cache']) as td:
                td=Path(td);idx=0;current=paths[0];j=0
                for f in s['frames']:
                    while j+1<len(paths) and int(paths[j+1].stem)<=f:
                        j+=1;current=paths[j]
                    target=td/f'{idx:06d}.png'
                    try:os.link(current,target)
                    except OSError:shutil.copyfile(current,target)
                    idx+=1
                proxy=td/'preview.mp4'
                execute(['ffmpeg','-v','error','-y','-framerate',str(self.fps),'-i',td/'%06d.png','-frames:v',str(idx),'-c:v','libx264','-pix_fmt','yuv420p','-crf','25','-threads','2',proxy])
                sys.path.insert(0,str(ROOT/'media'))
                from render_preflight import verify
                report=verify(proxy,{'width':w,'height':h,'fps':self.fps,'frames':idx})
                if not report.get('ok'):raise StageFailure(f'preview technical gate: {report}')
                report['sha256']=file_hash(proxy);report['source_hashes']=[file_hash(p) for p in paths]
                os.replace(proxy,s['cache']/'preview.mp4')
                write_json(s['cache']/'preview.report.json',report)
        if not self.preview_info(s):raise StageFailure('preview invalid')
        return {'ok':True,'sheet':str(sheet),'video':str(s['cache']/'preview.mp4')}

    def approve(self,s):
        self.fresh(s);info=self.preview_info(s)
        if not info or not evidence_valid(s['cache']/'check.json',s['fingerprint']):raise StageFailure('check and preview required before manual approval')
        write_json(s['cache']/'approval.json',{'fingerprint':s['fingerprint'],'preview':info})
        return {'ok':True}

    def render(self,s):
        self.fresh(s)
        if not self.approved(s):raise StageFailure(f'{s["id"]}: inspect and approve current preview first')
        paths=self.frame_paths(s)
        missing=[int(p.stem) for p in paths if not frame_valid(p,self.width,self.height)]
        if missing:self.worker(s,'render',missing)
        if not all(frame_valid(p,self.width,self.height) for p in paths):raise StageFailure('final frames invalid')
        return {'ok':True,'rendered':len(missing),'reused':len(paths)-len(missing)}

    def assemble(self,_):
        for s in self.shots:
            self.fresh(s)
            if not self.approved(s) or not all(frame_valid(p,self.width,self.height) for p in self.frame_paths(s)):raise StageFailure(f'{s["id"]}: incomplete or stale shot')
        if self.audio and self.audio==self.output:raise ValueError('audio and output cannot be same file')
        self.output.parent.mkdir(parents=True,exist_ok=True)
        n=sum(len(s['frames']) for s in self.shots)
        with tempfile.TemporaryDirectory(prefix='assembly-',dir=self.output.parent) as td:
            td=Path(td);i=0
            for s in self.shots:
                for p in self.frame_paths(s):
                    target=td/f'{i:06d}.png'
                    try:os.link(p,target)
                    except OSError:shutil.copyfile(p,target)
                    i+=1
            out=td/'final.mp4'
            args=['ffmpeg','-v','error','-y','-framerate',str(self.fps),'-i',td/'%06d.png']
            if self.audio:args+=['-i',self.audio,'-map','0:v:0','-map','1:a:0','-af','apad','-c:a','aac','-b:a','192k']
            args+=['-frames:v',str(n),'-t',str(n/self.fps),'-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-threads','2','-movflags','+faststart',out]
            execute(args)
            sys.path.insert(0,str(ROOT/'media'))
            from render_preflight import verify
            report=verify(out,{'width':self.width,'height':self.height,'fps':self.fps,'frames':n,'require_audio':bool(self.audio)})
            if report.get('ok') is not True:raise StageFailure(f'export gate: {report}')
            if self.audio:
                audio_info=json.loads(execute(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=duration','-of','json',out]))
                duration=float(audio_info['streams'][0]['duration'])
                if not math.isfinite(duration) or abs(duration-n/self.fps)>max(.06,1/self.fps):
                    raise StageFailure(f'audio duration {duration} != film duration {n/self.fps}')
                if file_hash(self.audio)!=self.audio_sha:raise StageFailure('audio changed during assembly')
                report['audio_duration']=duration
            report['audio_sha256']=self.audio_sha
            # Never replace previous export until decoded output has passed.
            for s in self.shots:self.fresh(s)
            report['sha256']=file_hash(out);report['shots']=self.shot_summary()
            os.replace(out,self.output)
            write_json(self.output.with_suffix('.report.json'),report)
        return report

    def register_defaults(self):
        for stage in ('check','preview','approve','render','assemble'):
            self.registry.register(stage,getattr(self,stage))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['status','check','preview','approve','render','assemble'])
    parser.add_argument('project');parser.add_argument('--shot',default='all');parser.add_argument('--blender',default='blender')
    args=parser.parse_args()
    try:
        p=Project(args.project,args.blender)
        if args.stage=='status':print(json.dumps(p.status(),indent=2));return 0
        with lock(p.work/'project.lock'):
            if args.stage=='assemble':
                if args.shot!='all':raise ValueError('assemble requires all shots')
                result=p.registry.run('assemble',None)
            else:
                result={'ok':True,'results':[]}
                for s in p.select(args.shot):
                    result['results'].append({'shot':s['id'],**p.registry.run(args.stage,s)})
            print(json.dumps(result,indent=2));return 0
    except StageFailure as e:print(str(e),file=sys.stderr);return 1
    except Exception as e:print(f'ERROR: {e}',file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
