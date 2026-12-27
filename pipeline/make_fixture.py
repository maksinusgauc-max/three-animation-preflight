"""Generate disposable, original two-shot integration fixture in a chosen directory."""
import bpy, json, math, sys
from pathlib import Path
from mathutils import Vector
p=Path(sys.argv[sys.argv.index('--')+1]).resolve(); p.mkdir(parents=True,exist_ok=True)
for shot, offset in [('a',0),('b',.5)]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=1,location=(offset,0,0)); cube=bpy.context.object; cube.name='Actor'
    for f in (1,3):
        cube.location.x=offset+(f-1)*.35; cube.keyframe_insert(data_path='location',frame=f)
    mat=bpy.data.materials.new('Mat');mat.diffuse_color=(.55,.18,.08,1);cube.data.materials.append(mat)
    bpy.ops.object.camera_add(location=(3,-5,3)); cam=bpy.context.object;cam.name='Camera'
    cam.rotation_euler=(Vector((.35,0,0))-cam.location).to_track_quat('-Z','Y').to_euler()
    bpy.ops.object.armature_add(location=(0,0,0));rig=bpy.context.object;rig.name='Rig'
    s.camera=cam;s.frame_start=1;s.frame_end=3;s.render.engine='BLENDER_WORKBENCH'
    s.display.shading.light='STUDIO';s.display.shading.color_type='MATERIAL';s.display.shading.show_shadows=False
    s.render.resolution_x=64;s.render.resolution_y=64;s.render.resolution_percentage=100;s.render.fps=24
    bpy.ops.wm.save_as_mainfile(filepath=str(p/f'{shot}.blend'))
(p/'good.json').write_text(json.dumps({'mesh':'Actor','frames':{'start':1,'end':3,'step':1},'bounds':{'max_edge':1.1}}))
(p/'bad.json').write_text(json.dumps({'mesh':'Actor','frames':{'start':1,'end':3,'step':1},'bounds':{'max_edge':.1}}))
(p/'motion.json').write_text(json.dumps({'profile':'test','rig':'Rig','meters_per_unit':1,'frames':{'start':1,'end':3},'root_motion':{'point':{'object':'Actor'},'max_speed_m_s':20}}))
(p/'bad-motion.json').write_text(json.dumps({'profile':'bad','rig':'Rig','meters_per_unit':1,'frames':{'start':1,'end':3},'root_motion':{'point':{'object':'Actor'},'max_speed_m_s':.1}}))
(p/'project.json').write_text(json.dumps({'schema':1,'width':64,'height':64,'fps':24,'shots':[{'id':k,'blend':k+'.blend','camera':'Camera','start':1,'end':3,'geometry_configs':['good.json'],'motion_configs':['motion.json']} for k in ('a','b')],'output':'output/final.mp4'}))
