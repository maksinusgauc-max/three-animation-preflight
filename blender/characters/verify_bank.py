"""Verify actual generated .blend identities and their deform rigs in Blender."""
import hashlib,json,math,struct,sys
from pathlib import Path
import bpy
from mathutils import Quaternion,Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from casting import load_bank
def verify():
    bank=load_bank();hashes=set()
    for ident,p in bank.items():
        scene=bpy.data.scenes.get(ident);coll=bpy.data.collections.get(ident)
        assert scene and coll and scene.collection.children.get(ident),"missing isolated identity"
        bpy.context.window.scene=scene
        assert coll.get("identity_id")==ident
        body=bpy.data.objects[ident+"_Body"];rig=bpy.data.objects[ident+"_Rig"]
        assert body.parent==rig and len(body.data.vertices)==13380 and len(rig.data.bones)==53
        coords=[v.co.copy() for v in body.data.vertices]
        z=[v.z for v in coords]
        assert abs(min(z))<1e-5 and abs(max(z)-p["height_m"])<1e-5
        h=hashlib.sha256(b"".join(struct.pack("<3f",*v) for v in coords)).hexdigest()
        assert h not in hashes;hashes.add(h)
        # actual armature evaluates a changed elbow rotation, with no change to rest mesh.
        bpy.context.view_layer.update()
        def evaluated():
            ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
            v=[x.co.copy() for x in m.vertices];ev.to_mesh_clear();return v
        v0=evaluated();bone=rig.pose.bones["lowerarm_l"];bone.rotation_mode="QUATERNION";bone.rotation_quaternion=Quaternion((1,0,0),math.radians(35));bpy.context.view_layer.update();v1=evaluated()
        moved=[(a-b).length for a,b in zip(v0,v1)]
        assert max(moved)>.02 and sum(x>.003 for x in moved)>100
        assert [v.co.copy() for v in body.data.vertices]==coords
        bone.rotation_quaternion=Quaternion((1,0,0),0);bpy.context.view_layer.update()
        # Validate sole marker placement and actual bone parenting; perturb foot.
        marker=bpy.data.objects[ident+"_Sole_L"];assert marker.parent==rig and marker.parent_bone=="foot_l"
        initial=marker.matrix_world.translation.copy()
        assert abs(initial.z)<.02,initial
        foot=rig.pose.bones["foot_l"];foot.rotation_mode="QUATERNION";foot.rotation_quaternion=Quaternion((1,0,0),.35);bpy.context.view_layer.update()
        assert (marker.matrix_world.translation-initial).length>.001
        foot.rotation_quaternion=Quaternion((1,0,0),0);bpy.context.view_layer.update()
        print(f"{ident} PASS height={max(z):.3f}m body={len(coords)} bones={len(rig.data.bones)} elbowMoved={sum(x>.003 for x in moved)}",flush=True)
    assert len(hashes)==4
    print("CHARACTER DEFORM PASS 4",flush=True)
if __name__=="__main__":verify()
