"""Real append and collision tests using an already generated asset bank."""
import hashlib,json,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*items,expected=0):
    p=subprocess.run([shutil.which('blender'),'-b','-t','1','--disable-autoexec','--python-exit-code','2',*map(str,items)],capture_output=True,text=True,timeout=120)
    assert p.returncode==expected,(p.returncode,expected,p.stdout[-1500:],p.stderr[-1500:])
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
bank=Path(sys.argv[1]).resolve();banksha=sha(bank)
with tempfile.TemporaryDirectory() as td:
    d=Path(td);source=d/'source.blend'
    run('--factory-startup','--python-expr',f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})")
    sh=sha(source);casting=d/'cast.json';casting.write_text(json.dumps({'witness':'h01_lean','guard':'h02_stocky','operator':'h03_compact','resident':'h04_tall'}))
    dest=d/'shot.blend'
    def append(src,out,expected=0):run(src,'--python',HERE/'append_cast.py','--','--asset-bank',bank,'--casting',casting,'--output',out,expected=expected)
    append(source,dest)
    report=json.loads(dest.with_suffix('.casting.json').read_text())
    assert report['ok'] and report['source_sha256']==sh and report['output_sha256']==sha(dest)
    assert len(report['new_roles'])==4 and not report['reused_roles']
    append(dest,d/'reused.blend')
    report2=json.loads((d/'reused.casting.json').read_text());assert len(report2['new_roles'])==0 and len(report2['reused_roles'])==4
    casting.write_text(json.dumps({'extra':'h01_lean'}));append(dest,d/'duplicate.blend',expected=2);assert not (d/'duplicate.blend').exists()
    assert sha(source)==sh and sha(bank)==banksha
print('CASTING CLI PASS: four roles, reuse, duplicate rejected and actual hashes')
