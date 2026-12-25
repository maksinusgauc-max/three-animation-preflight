import bpy,sys
from pathlib import Path
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add(size=2)
s=bpy.context.object;s.name='surface'
for f,z in [(1,0),(2,.01),(3,.03)]:
 s.location.z=z;s.keyframe_insert(data_path='location',frame=f)
parent=bpy.data.objects.new('parent',None);bpy.context.collection.objects.link(parent); parent.rotation_euler.z=.4;parent.scale=(2,3,2)
t=bpy.data.objects.new('target',None);bpy.context.collection.objects.link(t);t.parent=parent;t.location.z=.045
p=bpy.data.objects.new('probe',None);bpy.context.collection.objects.link(p);p.parent=t
bpy.context.scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(Path(sys.argv[sys.argv.index('--')+1]).resolve()))
