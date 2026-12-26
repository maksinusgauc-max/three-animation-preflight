"""Deterministic anatomical gate fixtures, no private assets."""
import bpy, copy, pathlib, sys, json, math
from mathutils import Vector
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from preflight import check_scene

def fixture():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root=bpy.data.objects.new('Frame',None);bpy.context.collection.objects.link(root)
    def box(name,center,size):
        bpy.ops.mesh.primitive_cube_add(size=1,location=center)
        o=bpy.context.object;o.name=name;o.parent=root
        for v in o.data.vertices:
            for i in range(3):v.co[i]*=size[i]
        g=o.vertex_groups.new(name='region');g.add(list(range(len(o.data.vertices))),1,'REPLACE')
        return o
    neck=box('Neck',(0,0,1.30),(.12,.14,.18))
    head=box('Head',(0,0,1.49),(.2,.2,.2))
    left=box('ArmL',(.25,0,1.10),(.24,.1,.16))
    right=box('ArmR',(-.25,0,1.10),(.24,.1,.16))
    torso=box('Torso',(0,0,1.1),(.26,.26,.4))
    palm=box('Palm',(.48,0,1.10),(.12,.1,.08))
    finger1=box('Digit1',(.57,.03,1.10),(.06,.018,.02))
    finger2=box('Digit2',(.57,-.03,1.10),(.06,.018,.02))
    # A genuinely same-mesh two-part fixture: separated fingers, then vertex labels
    # are intentionally shared or bridged to demonstrate topology detection.
    mesh=bpy.data.meshes.new('DigitTopology')
    mesh.from_pydata([(0,0,0),(0,0,.03),(0,.03,0),(.05,0,0),(.05,0,.03),(.05,.03,0)],[],[(0,1,2),(3,4,5)])
    dt=bpy.data.objects.new('DigitTopology',mesh);bpy.context.collection.objects.link(dt)
    for name,ids in [('A',[0,1,2]),('B',[3,4,5])]:
        group=dt.vertex_groups.new(name=name);group.add(ids,1,'REPLACE')
    def key(o,path,values):
        for f,v in values:
            setattr(o,path,v);o.keyframe_insert(data_path=path,frame=f)
    key(root,'location',[(1,(0,0,0)),(2,(3,1,2)),(3,(3,1,2)),(4,(3,1,2)),(5,(3,1,2)),(6,(3,1,2))])
    key(root,'rotation_euler',[(1,(0,0,0)),(2,(.2,.7,1.3)),(3,(.2,.7,1.3)),(4,(.2,.7,1.3)),(5,(.2,.7,1.3)),(6,(.2,.7,1.3))])
    neck.shape_key_add(name='Basis')
    sk=neck.shape_key_add(name='Collapse posterior')
    for v in sk.data:
        if v.co.y>0:v.co.y*=.15
    key(sk,'value',[(1,0),(2,0),(3,1),(4,0),(5,0),(6,0)])
    key(left,'scale',[(1,(1,1,1)),(2,(1,1,1)),(3,(1,1,1)),(4,(1.5,1,1)),(5,(1,1,1)),(6,(1,1,1))])
    key(left,'location',[(1,(.25,0,1.10)),(2,(.25,0,1.10)),(3,(.25,0,1.10)),(4,(.31,0,1.10)),(5,(.5,0,1.10)),(6,(.25,0,1.10))])
    key(finger2,'location',[(1,(.57,-.03,1.10)),(2,(.57,-.03,1.10)),(3,(.57,-.03,1.10)),(4,(.57,-.03,1.10)),(5,(.57,-.03,1.10)),(6,(.57,.026,1.10))])
    def reg(name,obj,measurements=None,**kw):
        return {'name':name,'object':obj,'groups':['region'],'min_vertices':4,'measurements':measurements or [],**kw}
    def metric(name,axis,kind,expected,scope='all'):
        return {'name':name,'axis':axis,'kind':kind,'expected':expected,'scope':scope,'abs_tolerance':.004,'rel_tolerance':.02}
    config={'mesh':'Torso','frames':{'start':1,'end':6},'anatomy':{
        'profile':'Synthetic approved neutral geometry','rest_frame':1,
        'regions':[
            reg('neck','Neck',[metric('neck_depth','y','span',.14),metric('posterior_extent','y','max',.07)]),
            reg('head','Head'),
            reg('upper_arm.L','ArmL',[metric('left_length','x','span',.24)]),
            reg('upper_arm.R','ArmR',[metric('right_length','x','span',.24)]),
            reg('torso','Torso'),reg('palm.L','Palm'),reg('index.L','Digit1'),reg('middle.L','Digit2'),
            {'name':'distalA','object':'DigitTopology','groups':['A'],'min_vertices':3},
            {'name':'distalB','object':'DigitTopology','groups':['B'],'min_vertices':3},
            {'name':'optional_leg','object':'Absent','groups':['unused'],'required':False}],
        'symmetry':[{'name':'bilateral_arms','a':'upper_arm.L','b':'upper_arm.R','frame':{'object':'Frame'},'axis':'x','abs_tolerance':.005}],
        'pairs':[
            {'name':'shoulder_joint','a':'torso','b':'upper_arm.L','max_gap':.018},
            {'name':'finger_separation','a':'index.L','b':'middle.L','min_gap':.015,'max_intersections':0},
            {'name':'distinct_distal_topology','a':'distalA','b':'distalB','max_shared_vertices':0,'max_bridge_edges':0}
        ],
        'segments':[{'name':'head_to_neck','a':{'object':'Head'},'b':{'object':'Neck'},'expected':.19,'abs_tolerance':.003}]
    }}
    return config, neck, left, right, dt

def violations(q,frame=None):
    return [v for v in q['violations'] if frame is None or v['frame']==frame]

config,neck,left,right,dt=fixture()
if '--fixture-dir' in sys.argv:
    destination=pathlib.Path(sys.argv[sys.argv.index('--fixture-dir')+1]); destination.mkdir(parents=True,exist_ok=True)
    good=copy.deepcopy(config);good['frames']={'start':2,'end':2}
    invalid=copy.deepcopy(good);del invalid['anatomy']['regions'][0]['measurements'][0]['expected']
    for name,c in [('good',good),('damaged',config),('invalid',invalid)]:
        (destination/(name+'.json')).write_text(json.dumps(c))
    bpy.ops.wm.save_as_mainfile(filepath=str(destination/'fixture.blend'))
    raise SystemExit(0)

# Feature missing should fail this test before implementing anatomy_guard.
q=check_scene(config)
assert not q['ok'], 'damaged anatomy was silently accepted'
assert q['anatomy_profile']=='Synthetic approved neutral geometry'
assert len(q['frames'])==6 and 'anatomy_rest' in q
assert not violations(q,1),violations(q,1)
assert not violations(q,2),violations(q,2)
assert any(x['rule']=='posterior_extent' for x in violations(q,3)),q
assert any(x['rule']=='left_length' for x in violations(q,4)),q
assert any(x['rule']=='shoulder_joint' for x in violations(q,5)),q
assert any(x['rule']=='finger_separation' and x['component']=='intersections' for x in violations(q,6)),q
assert any(x['status']=='skipped' and x['region']=='optional_leg' for x in q['frames'][0]['anatomy']['regions'])
# Good frames check rest even when range excludes rest. Shape damage cannot be "learned" by choosing a later frame.
good=copy.deepcopy(config);good['frames']={'start':2,'end':2};assert check_scene(good)['ok']
late=copy.deepcopy(config);late['anatomy']['rest_frame']=3;late['frames']={'start':3,'end':3}
q=check_scene(late);assert not q['ok']
keys=[(v['frame'],v['kind'],v['rule'],v['component']) for v in q['violations']]
assert len(keys)==len(set(keys)), 'same gate failure counted twice at rest and sampled frame'
# Explicit expected profile must be checked at the rest frame even when scan omits it.
rest_bad=copy.deepcopy(good);rest_bad['anatomy']['rest_frame']=3
assert any(v['rule']=='posterior_extent' and v['frame']==3 for v in check_scene(rest_bad)['violations']), 'rest dimensions skipped outside sampled interval'
# Rest-only symmetry rejects a genuinely asymmetric rest pose even if the scan is outside that frame.
asym=copy.deepcopy(config);asym['anatomy']['rest_frame']=5;asym['frames']={'start':2,'end':2}
assert any(v['rule']=='bilateral_arms' and v['frame']==5 for v in check_scene(asym)['violations'])
# Required groups cannot go silently missing. Optional missing groups are reported without failing.
bad=copy.deepcopy(good);bad['anatomy']['regions'][0]['groups']=['Unknown']
q=check_scene(bad);assert not q['ok'] and any(v['kind']=='anatomy_missing_region' for v in q['violations'])
# Exact group existence but no weighted geometry also fails.
neck.vertex_groups.new(name='EmptyGroup')
bad['anatomy']['regions'][0]['groups']=['EmptyGroup'];assert not check_scene(bad)['ok']
# Explicit expected must be present. No silent baseline calibration, invalid thresholds fail configuration.
for field,value in [('expected',None),('rel_tolerance',-1),('axis','bad')]:
    bad=copy.deepcopy(good);bad['anatomy']['regions'][0]['measurements'][0][field]=value
    try:check_scene(bad)
    except ValueError:pass
    else:raise AssertionError(f'accepted invalid {field}')
# Distal topology guard: cross-region edge, shared selected vertex. No "finger anatomy" inference.
dt.vertex_groups['A'].add([3],1,'REPLACE')
dt.data.clear_geometry()
dt.data.from_pydata([(0,0,0),(0,0,.03),(0,.03,0),(.05,0,0),(.05,0,.03),(.05,.03,0)],[(1,4)],[(0,1,2),(3,4,5)])
# Reset assignments after geometry regeneration.
for name,ids in [('A',[0,1,2,3]),('B',[3,4,5])]:
    (dt.vertex_groups.get(name) or dt.vertex_groups.new(name=name)).add(ids,1,'REPLACE')
q=check_scene(good)
assert any(v['rule']=='distinct_distal_topology' and v['component']=='shared_vertices' for v in q['violations']),q
assert any(v['rule']=='distinct_distal_topology' and v['component']=='bridge_edges' for v in q['violations']),q
# A topology-changing evaluated mesh cannot silently reuse the same vertex index.
late=copy.deepcopy(good);late['anatomy']['segments']=[
    {'name':'vertex_landmark','a':{'object':'Head','vertex':0},'b':{'object':'Head','vertex':1},'expected':.2}]
m=bpy.data.objects['Head'].modifiers.new('Topology change','SUBSURF')
m.subdivision_type='SIMPLE'
for f,level in [(1,0),(2,1)]:m.levels=level;m.keyframe_insert(data_path='levels',frame=f)
try:check_scene(late)
except ValueError as ex:assert 'topology changed' in str(ex),str(ex)
else:raise AssertionError('topology-changing vertex landmark silently reused')
# A single shared vertex masks a severely broken seam for min nearest distance.
# Compare seam-only groups bidirectionally with a coverage threshold instead.
config,neck,left,right,dt=fixture()
seam=copy.deepcopy(config);seam['frames']={'start':1,'end':1}
seam['anatomy']['pairs']=[{'name':'seam coverage','a':'distalA','b':'distalB',
    'max_gap':.001,'seam_max_distance':.002,'seam_min_fraction':.95}]
dt.vertex_groups['B'].remove([3,4,5]);dt.vertex_groups['B'].add([0,1,2],1,'REPLACE')
assert check_scene(seam)['ok'], 'identical legitimate shared seam failed'
dt.vertex_groups['B'].remove([1,2]);dt.vertex_groups['B'].add([3,4,5],1,'REPLACE')
q=check_scene(seam)
assert not q['ok'] and any(v['rule']=='seam coverage' and v['component'].startswith('seam_coverage') for v in q['violations'])
assert any(m['component']=='max_gap' and m['status']=='pass' and m['actual']==0 for m in q['frames'][0]['anatomy']['measurements'] if m.get('rule')=='seam coverage'),q
# Seam-only groups with no faces do not need BVH. Both directions must be measured.
seam['anatomy']['pairs'][0].pop('max_gap')
dt.vertex_groups['A'].remove([2]);dt.vertex_groups['B'].remove([4,5])
for r in seam['anatomy']['regions']:
    if r['name'] in ('distalA','distalB'):r['min_vertices']=2
q=check_scene(seam);assert not q['ok']
assert len([v for v in q['frames'][0]['anatomy']['measurements'] if v.get('rule')=='seam coverage' and v.get('component','').startswith('seam_coverage')])==2
# Pose-bone coordinate frames and explicit bone head/tail lengths.
bpy.ops.wm.read_factory_settings(use_empty=True)
arm=bpy.data.armatures.new('Armature');rig=bpy.data.objects.new('Rig',arm)
bpy.context.collection.objects.link(rig);rig.select_set(True);bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode='EDIT')
bone=arm.edit_bones.new('UpperArm');bone.head=Vector((0,0,0));bone.tail=Vector((0,.3,0))
bpy.ops.object.mode_set(mode='OBJECT')
pb=rig.pose.bones['UpperArm']
bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,0))
part=bpy.context.object;part.name='ArmMesh'
for v in part.data.vertices:
    v.co.x*=.08;v.co.y=.3*(v.co.y+.5);v.co.z*=.08
g=part.vertex_groups.new(name='arm');g.add(list(range(8)),1,'REPLACE')
con=part.constraints.new('COPY_TRANSFORMS');con.target=rig;con.subtarget='UpperArm'
for f,qv,scale in [(1,(1,0,0,0),(1,1,1)),(2,(.9238795,0,0,.3826834),(1,1,1)),(3,(1,0,0,0),(1,1.3,1))]:
    pb.rotation_quaternion=qv;pb.keyframe_insert(data_path='rotation_quaternion',frame=f)
    pb.scale=scale;pb.keyframe_insert(data_path='scale',frame=f)
c={'mesh':'ArmMesh','frames':{'start':1,'end':3},'anatomy':{'profile':'Explicit synthetic bone dimensions','rest_frame':1,
   'regions':[{'name':'arm','object':'ArmMesh','groups':['arm'],'frame':{'object':'Rig','bone':'UpperArm'},
               'measurements':[{'name':'arm volume length','axis':'y','kind':'span','expected':.3}]}],
   'segments':[{'name':'arm bone length','a':{'object':'Rig','bone':'UpperArm','point':'head'},
                'b':{'object':'Rig','bone':'UpperArm','point':'tail'},'expected':.3}]}}
bpy.context.scene.frame_set(2);old=bpy.context.scene.frame_current
q=check_scene(c)
assert bpy.context.scene.frame_current==old and not q['ok'] and all(v['frame']==3 for v in q['violations']),q
assert {v['rule'] for v in q['violations']}=={'arm volume length','arm bone length'},q
print('PASS anatomy complete')
