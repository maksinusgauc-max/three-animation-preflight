import bpy,sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from align import align_scene
def sample(z,cap=.2):
 bpy.ops.wm.read_factory_settings(use_empty=True)
 bpy.ops.mesh.primitive_plane_add(size=2)
 s=bpy.context.object;s.name='surface'
 p=bpy.data.objects.new('parent',None);bpy.context.collection.objects.link(p);p.scale=(2,3,2)
 t=bpy.data.objects.new('target',None);bpy.context.collection.objects.link(t);t.parent=p
 t.location.z=z/2
 q=bpy.data.objects.new('probe',None);bpy.context.collection.objects.link(q);q.parent=t
 config={'target':'target','probe':'probe','surface':'surface','frames':{'start':1,'end':3},'radius':.02,'max_gap':.005,'target_gap':.002,'max_correction':cap,'max_step':.2}
 return config,t,q
for z in [.09,.005]:
 c,t,q=sample(z)
 r=align_scene(c)
 assert r['ok'],r
 assert abs(q.matrix_world.translation.z-.022)<1e-5
c,t,q=sample(.09,.01);base=t.location.copy()
r=align_scene(c)
assert not r['ok'] and (t.location-base).length<1e-8 and t.animation_data is None
print('PASS floating, penetration, parent transform, impossible correction and rollback')
