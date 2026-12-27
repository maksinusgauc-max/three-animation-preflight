"""Trusted additive CLI: blender -b source.blend --python-exit-code 2 --python this.py -- config.json NEW.blend NEW.report.json"""
from __future__ import annotations
import hashlib,json,os,sys,tempfile
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).parent))
from environment import build_environment

def file_hash(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main(args):
    if len(args)!=3:raise ValueError("expected config.json NEW.blend NEW.report.json")
    config,out,report=(Path(x).expanduser().resolve() for x in args)
    if out.suffix.lower()!=".blend" or report.suffix.lower()!=".json":raise ValueError("output must be .blend and report .json")
    source=Path(bpy.data.filepath).resolve() if bpy.data.filepath else None
    if len({config,out,report})!=3 or source in (out,report):raise ValueError("input, output and report paths must differ")
    if out.exists() or report.exists():raise FileExistsError("output/report already exists; choose new filenames")
    if not out.parent.is_dir() or not report.parent.is_dir():raise ValueError("output and report parent directories must exist")
    raw=json.loads(config.read_text(encoding="utf-8"))
    before=file_hash(source) if source and source.is_file() else None
    summary=build_environment(raw)
    tmp=None;created_output=False;created_report=False
    try:
        # Same directory keeps relative .blend asset path remapping valid.
        fd,t=tempfile.mkstemp(prefix=".environment-",suffix=".blend",dir=out.parent);os.close(fd);tmp=Path(t);tmp.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp),check_existing=False,relative_remap=True)
        if not tmp.is_file() or tmp.stat().st_size==0:raise RuntimeError("Blender did not save new blend")
        if before and file_hash(source)!=before:raise RuntimeError("source changed during environment build")
        checksum=file_hash(tmp)
        os.link(tmp,out);created_output=True # atomic no-clobber, same filesystem
        summary.update({"output":str(out),"sha256":checksum,"size_bytes":out.stat().st_size,"source":str(source) if source else None,"source_sha256":before})
        with open(report,"x",encoding="utf-8") as f:
            created_report=True;json.dump(summary,f,indent=2,ensure_ascii=False);f.write("\n")
    except Exception:
        if created_report:report.unlink(missing_ok=True)
        if created_output:out.unlink(missing_ok=True)
        raise
    finally:
        if tmp:tmp.unlink(missing_ok=True)
    print("ENVIRONMENT BUILD PASS", json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":
    try:main(sys.argv[sys.argv.index("--")+1:])
    except Exception as exc:
        print(f"ENVIRONMENT BUILD ERROR: {type(exc).__name__}: {exc}",file=sys.stderr)
        raise SystemExit(2)
