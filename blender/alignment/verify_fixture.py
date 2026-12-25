import bpy, pathlib, sys
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from align import measure
s=bpy.data.objects['surface'];p=bpy.data.objects['probe']
for f in range(1,4):
 bpy.context.scene.frame_set(f)
 d,*_=measure(s,p,.02,0,.005)
 assert d['state']=='contact',d
 print('baked frame',f,'gap',d['gap'])
