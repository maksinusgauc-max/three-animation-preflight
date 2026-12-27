"""Append one distinct named character collection per role into a separate Blender scene copy."""
import argparse, hashlib, json, math, os, sys, uuid
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from casting import cast,load_bank,BANK

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--asset-bank",required=True);p.add_argument("--casting",required=True);p.add_argument("--output",required=True);p.add_argument("--bank",default=str(BANK));p.add_argument("--placements")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);dest=Path(a.output).resolve();source=Path(bpy.data.filepath).resolve() if bpy.data.filepath else None;assetbank=Path(a.asset_bank).resolve()
    if dest.exists() or dest==source or dest==assetbank or dest.suffix.lower()!=".blend":raise ValueError("output must be a new .blend distinct from source and asset bank")
    report_path=dest.with_suffix(".casting.json")
    if report_path.exists():raise ValueError("casting report already exists")
    source_sha=sha(source) if source else None;bank_sha=sha(assetbank)
    doc=json.loads(Path(a.casting).read_text());bank=load_bank(a.bank)
    if not isinstance(doc,dict):raise ValueError("casting must map role to identity")
    selections=cast(bank,list(doc),explicit=doc)
    placements=json.loads(Path(a.placements).read_text()) if a.placements else {}
    if not isinstance(placements,dict) or set(placements)-set(selections):raise ValueError("unknown placement role")
    for role,placement in placements.items():
        if not isinstance(placement,list) or len(placement)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in placement):raise ValueError("placement requires [x,y,z,yaw_deg]")
    scene=bpy.context.scene
    existing={}
    pending=list(scene.collection.children);seen=set()
    while pending:
        c=pending.pop()
        if c.name in seen:continue
        seen.add(c.name);pending.extend(c.children)
        role=c.get("role_id")
        if role:
            if role in existing:raise ValueError("duplicate role already in scene")
            existing[role]=c
    # Reserve existing role IDs and identities across scene, not merely this call.
    occupied={c.get("identity_id"):role for role,c in existing.items()}
    if len(occupied)!=len(existing):raise ValueError("duplicate identity already in scene")
    for role,ident in selections.items():
        if role in existing and existing[role].get("identity_id")!=ident:raise ValueError("role changed identity")
        if ident in occupied and occupied[ident]!=role:raise ValueError("identity already cast to a different role")
    append=[(role,ident) for role,ident in selections.items() if role not in existing]
    requested=[ident for _,ident in append]
    # Fail before appending if namespace already contains ambiguous collection or objects.
    if any(bpy.data.collections.get(i) for i in requested):raise ValueError("identity collection already exists in file outside active casting")
    if requested:
        with bpy.data.libraries.load(str(assetbank),link=False) as (src,dst):
            if any(i not in src.collections for i in requested):raise ValueError("missing identity collection in asset bank")
            dst.collections=requested
        for n,((role,ident),coll) in enumerate(zip(append,dst.collections)):
            if coll is None or coll.get("identity_id")!=ident:raise ValueError("asset bank identity metadata mismatch")
            rig=[o for o in coll.objects if o.type=="ARMATURE"]
            bodies=[o for o in coll.objects if o.get("identity_id")==ident and o.type=="MESH"]
            if len(rig)!=1 or len(bodies)!=1:raise ValueError("asset bank rig/body mismatch")
            scene.collection.children.link(coll);coll.name="Character_"+role;coll["role_id"]=role
            pos=placements.get(role,[2.2*(len(existing)+n),0,0,0]);rig[0].location=pos[:3];rig[0].rotation_euler.z=math.radians(pos[3])
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_name("."+dest.stem+"-"+uuid.uuid4().hex+".blend")
    report_temp=report_path.with_name("."+report_path.name+"-"+uuid.uuid4().hex+".tmp")
    created=False
    try:
        bpy.ops.wm.save_as_mainfile(filepath=str(temp),compress=True,copy=True)
        if (source is not None and sha(source)!=source_sha) or sha(assetbank)!=bank_sha:raise ValueError("input changed during casting")
        report={"ok":True,"casting":selections,"new_roles":[r for r,_ in append],"reused_roles":[r for r in selections if r in existing],"source_preserved":True,
                "source_sha256":source_sha,"asset_bank_sha256":bank_sha,"output_sha256":sha(temp)}
        report_temp.write_text(json.dumps(report,indent=2))
        os.link(temp,dest);created=True
        try:os.link(report_temp,report_path)
        except Exception:
            if created:dest.unlink(missing_ok=True)
            raise
    finally:
        temp.unlink(missing_ok=True);report_temp.unlink(missing_ok=True)
    print("CAST PASS",json.dumps(report),flush=True)
if __name__=="__main__":main()
