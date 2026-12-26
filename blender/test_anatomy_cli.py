"""Run actual Blender CLI and assert quality/invalid exit contract."""
import json, os, pathlib, shutil, subprocess, tempfile
ROOT=pathlib.Path(__file__).resolve().parent
BLENDER=os.environ.get('BLENDER',shutil.which('blender'))
if not BLENDER:raise SystemExit('blender executable required')
with tempfile.TemporaryDirectory(prefix='anatomy-cli-') as d:
    p=pathlib.Path(d)
    env=dict(os.environ,BLENDER_USER_CONFIG=str(p/'config'))
    def run(*args,code=0):
        proc=subprocess.run([BLENDER,'-b','-t','1',*map(str,args)],
                            env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            text=True,timeout=120)
        assert proc.returncode==code,(proc.returncode,code,proc.stdout)
        return proc.stdout
    run('--python-exit-code','2','--python',ROOT/'test_anatomy.py','--','--fixture-dir',p)
    for name,expected in [('good',0),('damaged',1),('invalid',2)]:
        out=p/(name+'-report.json')
        stdout=run(p/'fixture.blend','--python',ROOT/'preflight.py','--',p/(name+'.json'),out,code=expected)
        result=json.loads(out.read_text())
        assert result['ok']==(expected==0),result
        if expected==0:assert not result['violations']
        elif expected==1:assert result['violations'] and 'PREFLIGHT FAIL' in stdout
        else:assert 'expected dimension' in result['error'],result
    print('PASS anatomy CLI: healthy 0, damaged 1, missing explicit expected 2')
