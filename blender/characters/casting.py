"""Deterministic, explicit role-to-identity casting registry (stdlib only)."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
BANK = Path(__file__).with_name("identities.json")
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}\Z")
def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def load_bank(path=BANK):
    src=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(src,list) or not src:raise ValueError("identity bank must be a nonempty array")
    bank={}; geometry=set()
    for item in src:
        if not isinstance(item,dict):raise ValueError("identity must be object")
        i=item.get("id","")
        if not isinstance(i,str) or not SLUG.fullmatch(i) or i in bank:raise ValueError("invalid or duplicate identity id")
        h=item.get("height_m")
        if type(h) not in (int,float) or not math.isfinite(h) or not 1.3<=h<=2.2:raise ValueError("invalid adult height")
        m=item.get("morphs")
        if not isinstance(m,dict) or not m:raise ValueError("morphs required")
        for t,w in m.items():
            if not isinstance(t,str) or not re.fullmatch(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)+",t) or type(w) not in (int,float) or not math.isfinite(w) or not 0<w<=1:
                raise ValueError(f"invalid morph: {t}")
        signature=canonical([float(h),{k:float(v) for k,v in m.items()}])
        if signature in geometry:raise ValueError("duplicate identity geometry recipe")
        geometry.add(signature)
        for k in ("skin","hair_color","shirt","pants"):
            c=item.get(k)
            if not isinstance(c,list) or len(c)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in c):raise ValueError(f"invalid color {i}:{k}")
        if item.get("hair") not in {"cropped","receding","bob","close_curls"}:raise ValueError("unknown hair style")
        bank[i]=item
    return bank
def cast(bank,roles,seed="default",explicit=None,previous=None):
    if not isinstance(roles,(list,tuple)) or not roles or any(not isinstance(r,str) or not SLUG.fullmatch(r) for r in roles):raise ValueError("roles must use ASCII safe identifiers")
    roles=sorted(set(roles))
    assignments={}
    for table in (previous,explicit):
        if table is None:continue
        if not isinstance(table,dict):raise ValueError("assignments must be objects")
        for r,i in table.items():
            if r not in roles or i not in bank:raise ValueError("unknown role or identity")
            if r in assignments and assignments[r]!=i:raise ValueError("existing role cannot silently change")
            assignments[r]=i
    if len(set(assignments.values()))!=len(assignments):raise ValueError("duplicate character identity across roles")
    if len(roles)>len(bank):raise ValueError("identity bank exhausted; add a distinct identity")
    available=set(bank)-set(assignments.values())
    for r in roles:
        if r not in assignments:
            ident=min(available,key=lambda i:hashlib.sha256(canonical([str(seed),r,i]).encode()).hexdigest())
            assignments[r]=ident;available.remove(ident)
    return dict(sorted(assignments.items()))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--bank",default=str(BANK));p.add_argument("--seed",default="default");p.add_argument("--previous");p.add_argument("--explicit");p.add_argument("roles",nargs="+")
    a=p.parse_args()
    try:
        result=cast(load_bank(a.bank),a.roles,a.seed,json.loads(Path(a.explicit).read_text()) if a.explicit else None,json.loads(Path(a.previous).read_text()) if a.previous else None)
        print(json.dumps(result,indent=2))
    except (ValueError,OSError) as exc:p.error(str(exc))
if __name__=="__main__":main()
