"""Explicit trusted local production-stage adapter; import directly in ordinary Python.

No imports of bpy here. This wrapper accepts fixed file keys, never shell commands,
executable names, module names or Python snippets from a project JSON file.
"""
from __future__ import annotations
import hashlib,json,os,shutil,subprocess
from pathlib import Path

SCRIPT=Path(__file__).with_name("configure.py")

def _sha(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def environment_adapter(context, *, blender=None, timeout=180):
    inputs=context.get("inputs",{})
    spec=inputs.get("environment",{})
    allowed={"config","source","output","report"}
    if not isinstance(spec,dict) or set(spec)-allowed or not {"config","source","output","report"}<=set(spec):
        raise ValueError("environment input must contain config, source, output and report paths")
    config,source,output,report=(Path(spec[k]).resolve() for k in ("config","source","output","report"))
    # Blender binary is selected by trusted Python caller or PATH, never manifest data.
    exe=blender or shutil.which("blender")
    if not exe:raise RuntimeError("Blender not found on PATH")
    if not source.is_file() or source.suffix.lower()!=".blend":raise ValueError("existing trusted source .blend required")
    before=_sha(source)
    proc=subprocess.run([exe,"-b","--disable-autoexec",str(source),"--python-exit-code","2","--python",str(SCRIPT),"--",str(config),str(output),str(report)],
                        capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout)
    if proc.returncode:
        return {"ok":False,"returncode":proc.returncode,"error":(proc.stderr+"\n"+proc.stdout)[-2800:]}
    data=json.loads(report.read_text(encoding="utf-8"))
    actual=_sha(output)
    if data.get("ok") is not True or data.get("sha256")!=actual or data.get("source_sha256")!=before or _sha(source)!=before:
        return {"ok":False,"error":"environment output or source hash verification failed"}
    return {"ok":True,"blend":str(output),"sha256":actual,"report":str(report),"generated_objects":data["generated_objects"],"material_presets":data["material_presets"]}
