"""Offline technical export gate. Not an artistic or semantic review."""
import argparse, json, math, subprocess
from pathlib import Path
from fractions import Fraction

def run(cmd):
    return subprocess.run(cmd,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=300).stdout

def verify(path, config):
    path=Path(path)
    if not path.is_file():raise ValueError('video file does not exist')
    fps=float(config['fps']); frames=int(config['frames']); width=int(config['width']); height=int(config['height'])
    unique=float(config.get('min_unique_fraction',0))
    if min(fps,frames,width,height)<=0 or not 0<=unique<=1:raise ValueError('invalid expected video spec')
    meta=json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
    v=next((s for s in meta['streams'] if s['codec_type']=='video'),None)
    if not v:raise ValueError('no video stream')
    a=[s for s in meta['streams'] if s['codec_type']=='audio']
    # Decode the actual stored stream, retaining cadence; never manufacture a CFR stream for QC.
    md5=run(['ffmpeg','-v','error','-xerror','-i',str(path),'-map','0:v:0','-fps_mode','passthrough','-f','framemd5','-'])
    records=[line.split(',') for line in md5.splitlines() if line.strip() and not line.startswith('#')]
    hashes=[row[-1].strip() for row in records]
    pts=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)]))['frames']
    time=[float(x['best_effort_timestamp_time']) for x in pts]
    errors=[]
    def require(condition,reason):
        if not condition:errors.append(reason)
    actualfps=float(Fraction(v['avg_frame_rate']))
    require((v['width'],v['height'])==(width,height),'resolution')
    require(math.isclose(actualfps,fps,abs_tol=.005),'average_fps')
    require(len(hashes)==frames and len(time)==frames,'decoded_frame_count')
    if time:
        require(max(abs((t-time[0])-i/fps) for i,t in enumerate(time))<=.0015,'timestamp_cadence')
    frac=len(set(hashes))/len(hashes) if hashes else 0
    require(frac>=unique,'exact_decoded_unique_fraction')
    if config.get('require_audio'):require(bool(a),'missing_audio')
    # Full audio decode when available; stream presence alone does not validate decodability.
    if a:run(['ffmpeg','-v','error','-xerror','-i',str(path),'-map','0:a','-f','null','-'])
    duration=float(v.get('duration') or meta['format']['duration'])
    require(abs(duration-frames/fps)<=max(.0015,1/fps/2),'duration')
    return {'ok':not errors,'violations':errors,'width':v['width'],'height':v['height'],'fps':actualfps,'frames_decoded':len(hashes),'exact_unique_frames':len(set(hashes)),'exact_unique_fraction':frac,'duration':duration,'audio_streams':len(a),'notes':'Exact decoded hashes only; compressed duplicates may differ. Check source-frame hashes and subjective motion independently.'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('video');p.add_argument('config');p.add_argument('report');args=p.parse_args()
    try:
        result=verify(args.video,json.loads(Path(args.config).read_text()))
        code=0 if result['ok'] else 1
    except Exception as exc:
        result={'ok':False,'error':str(exc)};code=2
    Path(args.report).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('RENDER PREFLIGHT', 'PASS' if code==0 else 'FAIL',result)
    raise SystemExit(code)
