import bpy,sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from camera_preflight import validate_shots
scene=bpy.context.scene
scene.timeline_markers.clear()
scene.frame_start=1;scene.frame_end=10;scene.render.fps=24
def camera(name):
 o=bpy.data.objects.new(name,bpy.data.cameras.new(name));scene.collection.objects.link(o);return o
a=camera('A');b=camera('B')
for f,o in [(1,a),(6,b)]:scene.timeline_markers.new(o.name,frame=f).camera=o
scene.camera=a
good=[{'start_frame':1,'end_frame':5,'camera':'A'},{'start_frame':6,'end_frame':10,'camera':'B'}]
assert validate_shots(scene,good)['ok']
bad=[dict(good[0]),dict(good[1],start_frame=7)]
assert not validate_shots(scene,bad)['ok']
bad=[dict(good[0]),dict(good[1],camera='A')]
assert not validate_shots(scene,bad)['ok']
bad=[dict(good[0],end_frame=6),dict(good[1])]
assert not validate_shots(scene,bad)['ok']
scene.timeline_markers.new('unexpected',frame=3).camera=b
assert not validate_shots(scene,good)['ok']
print('CAMERA TEST PASS: valid cuts, gap, wrong camera, overlap, unexpected cut')
