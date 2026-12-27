"""Actual Blender CLI settings copy and fail-closed regression."""
from pathlib import Path
import hashlib,json,shutil,subprocess,tempfile
B=Path(__file__).resolve().parent
blender=shutil.which('blender')
if not blender:raise SystemExit('Blender required')
def run(*items,code=0):
    p=subprocess.run([blender,'-b','-t','1','--disable-autoexec','--python-exit-code','2',*map(str,items)],capture_output=True,text=True,timeout=120)
    assert p.returncode==code,(p.returncode,code,p.stdout[-3000:],p.stderr[-3000:])
    return p
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    run('--factory-startup','--python',B/'motion_fixture.py','--',d)
    source=d/'overbend.blend';sha=hashlib.sha256(source.read_bytes()).hexdigest()
    run(source,'--python',B/'motion_guard.py','--',d/'profile.json',d/'initial.json',code=1)
    run(source,'--python',B/'motion_settings.py','--',d/'profile.json',d/'corrected.blend',d/'applied.json')
    assert hashlib.sha256(source.read_bytes()).hexdigest()==sha
    assert (d/'corrected.blend').is_file()
    run(d/'corrected.blend','--python',B/'motion_guard.py','--',d/'profile.json',d/'recheck.json')
    r=json.loads((d/'recheck.json').read_text());assert r['ok'] and r['frames_checked']==5
    run(source,'--python',B/'motion_settings.py','--',d/'profile.json',source,d/'unsafe.json',code=2)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==sha
    run(d/'bad.blend','--python',B/'motion_settings.py','--',d/'profile.json',d/'must-not-exist.blend',d/'failed.json',code=1)
    assert not (d/'must-not-exist.blend').exists()
    assert any(v['kind']=='foot_slide' for v in json.loads((d/'failed.json').read_text())['violations'])
print('MOTION CLI PASS: original unchanged, separate corrected rig, gate recheck, failed copy rejected')
