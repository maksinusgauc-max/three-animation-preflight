"""Install the local CC0 data subset; SHA-256 verify each file, no network."""
import argparse,hashlib,json,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def install(archive,dest):
    archive=Path(archive);dest=Path(dest).resolve();lock=json.loads((HERE/"assets.lock.json").read_text())["files"]
    dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if len(set(names))!=len(names) or set(names)!=set(lock)|{"LICENSE.ASSETS.md"}:raise ValueError("unexpected archive members")
        for name,expected in lock.items():
            raw=z.read(name)
            if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError(f"asset SHA mismatch: {name}")
        # Write only names from known lock; avoid symlink traversal or overwrite of other files.
        for name in sorted(lock):
            p=dest/name
            if not p.resolve().is_relative_to(dest):raise ValueError("unsafe destination")
            p.parent.mkdir(parents=True,exist_ok=True)
            data=z.read(name)
            if p.exists() and p.read_bytes()!=data:raise ValueError(f"existing file differs: {p}")
            p.write_bytes(data)
        license_file=dest/"LICENSE.ASSETS.md";data=z.read("LICENSE.ASSETS.md")
        if data!=(HERE/"LICENSE.ASSETS.md").read_bytes():raise ValueError("archive license mismatch")
        if not license_file.resolve().is_relative_to(dest):raise ValueError("unsafe license path")
        if license_file.exists() and license_file.read_bytes()!=data:raise ValueError("existing license differs")
        license_file.write_bytes(data)
    return len(lock)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--archive",default=str(HERE/"core-assets-cc0.zip"));p.add_argument("--output",required=True);a=p.parse_args()
    print("ASSET PACK PASS",install(a.archive,a.output))
if __name__=="__main__":main()
