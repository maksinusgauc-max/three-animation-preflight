"""Verify and actually import the selected licensed ready-made animations in Blender."""
import bpy, hashlib, json, math, sys, tempfile, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def verify():
    manifest=json.loads((HERE/'manifest.json').read_text())
    archive=HERE/'ready-clips-cc0.zip'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['archive_sha256']
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(archive) as z:
        names={r['file'] for r in manifest['clips']}|{'LICENSE.CLIPS.md'}
        assert set(z.namelist())==names and len(z.namelist())==len(names)
        assert z.read('LICENSE.CLIPS.md')==(HERE/'LICENSE.CLIPS.md').read_bytes()
        for rec in manifest['clips']:
            name=rec['file'];raw=z.read(name);assert hashlib.sha256(raw).hexdigest()==rec['sha256']
            p=Path(td)/name;p.write_bytes(raw)
            bpy.ops.wm.read_factory_settings(use_empty=True)
            scene=bpy.context.scene;scene.render.fps=30;scene.render.fps_base=1
            bpy.ops.import_scene.fbx(filepath=str(p))
            rigs=[o for o in scene.objects if o.type=='ARMATURE']
            assert len(rigs)==1,(name,len(rigs));rig=rigs[0]
            assert len(rig.pose.bones)==rec['bones']
            assert rig.animation_data and rig.animation_data.action
            action=rig.animation_data.action;start,end=map(float,action.frame_range)
            assert abs((end-start)-(rec['end']-rec['start']))<.01,(name,start,end)
            hashes=set()
            for f in range(math.ceil(start),math.floor(end)+1):
                scene.frame_set(f);bpy.context.view_layer.update()
                ev=rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
                matrices=[[round(x,5) for row in b.matrix for x in row] for b in ev.pose.bones]
                assert all(math.isfinite(x) for matrix in matrices for x in matrix)
                hashes.add(hashlib.sha256(repr(matrices).encode()).hexdigest())
            assert len(hashes)>=rec['unique_pose_samples']-1,(name,len(hashes))
            print(name,len(rig.pose.bones),len(hashes),'actual unique sampled poses',flush=True)
    print('READY CLIPS PASS',len(manifest['clips']),flush=True)
if __name__=='__main__':verify()
