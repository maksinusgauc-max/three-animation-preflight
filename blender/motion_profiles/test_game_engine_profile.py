"""Verify starter profiles on the actual four MPFB rig variants from the asset bank."""
import bpy, math, sys
from pathlib import Path
from mathutils import Quaternion, Vector
sys.path.insert(0,str(Path(__file__).parent))
sys.path.insert(0,str(Path(__file__).parent.parent))
from mpfb_game_engine import build_profile
from motion_guard import check_motion

count=0
for scene in bpy.data.scenes:
    rigs=[ob for ob in scene.objects if ob.type=='ARMATURE']
    if not rigs:continue
    bpy.context.window.scene=scene
    for rig in rigs:
        cfg=build_profile(rig,mode='walk',start=1,end=2,floor_z_m=0)
        checked=check_motion(cfg);assert checked['ok'],checked['violations']
        assert len(cfg['joints'])==6 and len(cfg['bone_lengths'])==8
        knee=rig.pose.bones['calf_l'];mode=knee.rotation_mode;old=knee.matrix_basis.copy()
        knee.rotation_mode='QUATERNION'
        rule=next(x for x in cfg['joints'] if x['bone']=='calf_l')
        knee.rotation_quaternion=Quaternion(Vector(rule['axis']),math.radians(-60))
        bpy.context.view_layer.update()
        fail=check_motion(cfg)
        assert not fail['ok'] and any(x['kind']=='joint_twist' for x in fail['violations']),fail
        knee.rotation_mode=mode;knee.matrix_basis=old;bpy.context.view_layer.update()
        assert check_motion(cfg)['ok']
        count+=1
assert count==4,count
print('MPFB GAME RIG PROFILE PASS: 4 actual neutral identities, bad-knee positive controls')
