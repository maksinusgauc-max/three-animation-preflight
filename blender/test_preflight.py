import bpy, pathlib, sys
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from preflight import check_scene
bpy.ops.wm.read_factory_settings(use_empty=True)
m=bpy.data.meshes.new('mesh');m.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0),(.2,.2,.002),(.3,.2,.002),(.3,.3,.002),(.2,.3,.002)],[],[(0,1,2,3),(4,5,6,7)])
o=bpy.data.objects.new('person',m);bpy.context.collection.objects.link(o)
for name,ids in [('face.1',range(4)),('hand.R',range(4,8))]:o.vertex_groups.new(name=name).add(list(ids),1,'REPLACE')
c={'mesh':'person','frames':{'start':1,'end':1},'parts':{'face':{'prefixes':['face']},'hand':{'suffixes':['.R']}},'contacts':[{'a':'hand','b':'face','max_gap':.003,'min_count':4,'min_fraction':1,'max_intersections':0}], 'ground':{'min':-.001}, 'bounds':{'max_edge':1.001,'max_size':[1.01,1.01,.1]}}
assert check_scene(c)['ok']
for v in m.vertices[4:]:v.co.z=.02
m.update();q=check_scene(c);assert not q['ok'] and 'coverage' in str(q['violations'])
for i,v in enumerate(m.vertices[4:]):v.co.z=-.01 if i%2 else .01
m.update();q=check_scene(c);assert not q['ok'] and q['frames'][0]['contacts'][0]['intersections']>0
for v in m.vertices[4:]:v.co.z=-.002
m.update();q=check_scene(c);assert not q['ok'] and q['frames'][0]['contacts'][0]['min_signed_gap']<0
print('PASS synthetic contact, gap, intersection, signed negative, ground')
