"""Integration check in ordinary Python, drives the actual Blender CLI."""
from __future__ import annotations
import hashlib,json,os,shutil,subprocess,tempfile,sys
from pathlib import Path
BASE=Path(__file__).parent.resolve()
BLENDER=os.getenv("BLENDER") or shutil.which("blender")
assert BLENDER, "Blender executable required"
def hashfile(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def run(args,success=True):
    done=subprocess.run([BLENDER,"-b","-t","2","--python-exit-code","2",*map(str,args)],capture_output=True,text=True,timeout=70)
    if success:assert done.returncode==0,done.stdout[-3000:]+done.stderr[-1500:]
    else:assert done.returncode!=0,done.stdout[-1000:]
    return done.stdout+done.stderr
with tempfile.TemporaryDirectory() as td:
    p=Path(td);source=p/"source.blend";out=p/"environment.blend";report=p/"report.json"
    run(["--factory-startup","--python-expr",f"import bpy; bpy.context.object.name='Original'; bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})"])
    digest=hashfile(source)
    config=p/"config.json"
    config.write_text(json.dumps({"schema":1,"namespace":"TEST","houses":[{"id":"House", "location":[0,9,0],"width":7,"depth":5,"floors":1}],"assign_materials":[{"object":"Original","preset":"concrete"}]}))
    output=run([source,"--python",BASE/"configure.py","--",config,out,report])
    assert "ENVIRONMENT BUILD PASS" in output
    data=json.loads(report.read_text());assert data["ok"] and data["sha256"]==hashfile(out) and data["source_sha256"]==digest
    assert data["houses"][0]["id"]=="House"
    run([out,"--python-expr","import bpy; assert bpy.data.objects['Original'].data.materials[0]['env_preset']=='concrete'; assert bpy.data.collections['TEST']; assert len(bpy.context.scene.objects)>10; print('REOPEN PASS')"])
    assert hashfile(source)==digest
    unchanged=hashfile(out);saved=hashfile(report)
    msg=run([source,"--python",BASE/"configure.py","--",config,out,report],success=False)
    assert "already exists" in msg and hashfile(out)==unchanged and hashfile(report)==saved
    # Same actual tool through existing v0.9 registry and an upstream/downstream chain.
    sys.path.insert(0,str(BASE.parents[1]))
    from pipeline.produce import StageRegistry,StageFailure
    from blender.environment.adapter import environment_adapter
    registry=StageRegistry()
    registry.register("environment",lambda c:environment_adapter(c,blender=BLENDER))
    registry.register("check_hash",lambda c:{"ok":hashfile(Path(c["previous"]["blend"]))==c["previous"]["sha256"]})
    spec={"environment":{"config":str(config),"source":str(source),"output":str(p/"chain.blend"),"report":str(p/"chain.json")}}
    assert registry.run_chain(["environment","check_hash"],spec)[-1]["ok"]
    try:registry.run_chain(["environment","check_hash"],spec)
    except StageFailure:pass
    else:raise AssertionError("existing output incorrectly passed chain")
    # Invalid request aborts without output or report.
    badout=p/"bad.blend";badreport=p/"bad.json"
    config.write_text(json.dumps({"schema":1,"road":{"width":1}}))
    msg=run([source,"--python",BASE/"configure.py","--",config,badout,badreport],success=False)
    assert "road width" in msg and not badout.exists() and not badreport.exists()
    # Explicit same source destination rejected.
    msg=run([source,"--python",BASE/"configure.py","--",config,source,badreport],success=False)
    assert "must differ" in msg and hashfile(source)==digest
print("ENVIRONMENT CLI PASS")
