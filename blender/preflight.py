"""Blender evaluated-mesh QA. Run with blender -b file.blend --python this.py -- cfg.json report.json."""
import bpy, json, sys, math
from pathlib import Path
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from proportion_guard import ProportionGuard
from anatomy_guard import AnatomyGuard

def selected(name, rule):
    return (not rule.get('prefixes') or name.startswith(tuple(rule['prefixes']))) and (not rule.get('suffixes') or name.endswith(tuple(rule['suffixes']))) and (not rule.get('names') or name in rule['names'])

def classify(obj, me, rules, min_vertices):
    groups={g.index:g.name for g in obj.vertex_groups}
    labels=[]
    for v in me.vertices:
        ws={p:0.0 for p in rules}; ws['_other']=0.0
        for g in v.groups:
            name=groups.get(g.group,'')
            matches=[p for p,r in rules.items() if selected(name,r)]
            if len(matches)>1: raise ValueError(f'ambiguous group {name}: {matches}')
            ws[matches[0] if matches else '_other']+=g.weight
        labels.append(max(ws,key=ws.get) if max(ws.values())>0 else '_other')
    faces={p:[list(f.vertices) for f in me.polygons if sum(labels[i]==p for i in f.vertices)>=min_vertices] for p in rules}
    ids={p:sorted({i for f in fs for i in f}) for p,fs in faces.items()}
    if any(not fs for fs in faces.values()): raise ValueError('empty part; check rules: '+str({p:len(f) for p,f in faces.items()}))
    return faces, ids

def check_scene(c):
    scene=bpy.context.scene
    obj=bpy.data.objects[c['mesh']]
    if obj.type!='MESH': raise ValueError('mesh is not a mesh object')
    frames=c['frames']; start,end,step=frames['start'],frames['end'],frames.get('step',1)
    if not all(type(x) is int for x in (start,end,step)) or step<=0 or start>end:raise ValueError('invalid explicit frame range')
    fs=list(range(start,end+1,step))
    if fs[-1]!=end:fs.append(end)
    if len(fs)>10000:raise ValueError('sample cap exceeded')
    guard=ProportionGuard(c['proportions'],start) if 'proportions' in c else None
    anatomy=AnatomyGuard(c['anatomy']) if 'anatomy' in c else None
    anatomy_rest=None
    off=[]
    for name in c.get('disable_modifiers',[]):
        mod=obj.modifiers[name];off.append((mod,mod.show_viewport));mod.show_viewport=False
    oldframe=scene.frame_current; oldsubframe=scene.frame_subframe; out=[];viol=[]; rig_ref=None
    anatomy_seen=set()
    def anatomy_issues(issues):
        # Rest can also be one of the sampled frames. Keep both report views,
        # while counting each actual failed anatomy rule/component/frame once.
        for item in issues:
            key=tuple(item[k] for k in ('frame','kind','rule','component'))
            if key not in anatomy_seen:
                anatomy_seen.add(key)
                viol.append(item)
    def issue(frame,kind,actual,limit,part=None):
        viol.append({'frame':frame,'kind':kind,'part':part,'actual':actual,'limit':limit})
    try:
        if guard:
            scene.frame_set(guard.reference_frame);bpy.context.view_layer.update()
            guard.sample(bpy.context.evaluated_depsgraph_get(),guard.reference_frame,reference=True)
        if anatomy:
            scene.frame_set(anatomy.rest_frame);bpy.context.view_layer.update()
            anatomy_rest,issues=anatomy.sample(bpy.context.evaluated_depsgraph_get(),anatomy.rest_frame,rest=True)
            anatomy_issues(issues)
        for f in fs:
            scene.frame_set(f);bpy.context.view_layer.update()
            dg=bpy.context.evaluated_depsgraph_get()
            if guard:
                measurements,issues=guard.sample(dg,f)
                viol.extend(issues)
            if anatomy:
                anatomy_report,issues=anatomy.sample(dg,f)
                anatomy_issues(issues)
            evaluated=obj.evaluated_get(dg); me=evaluated.to_mesh(preserve_all_data_layers=True,depsgraph=dg)
            try:
                world=evaluated.matrix_world
                a=[world@v.co for v in me.vertices]
                if not a or any(not all(math.isfinite(k) for k in v) for v in a):raise ValueError('empty or non-finite mesh')
                rec={'frame':f,'vertices':len(a),'contacts':[]}
                if guard:rec['proportions']=measurements
                if anatomy:rec['anatomy']=anatomy_report
                rec['ground_min']=min(v.z for v in a)
                rec['bounds_size']=[max(v[i] for v in a)-min(v[i] for v in a) for i in range(3)]
                rec['max_edge']=max(((a[e.vertices[0]]-a[e.vertices[1]]).length for e in me.edges),default=0)
                if 'ground' in c and rec['ground_min']<c['ground']['min']:issue(f,'ground',rec['ground_min'],c['ground']['min'])
                b=c.get('bounds',{})
                if 'max_edge' in b and rec['max_edge']>b['max_edge']:issue(f,'max_edge',rec['max_edge'],b['max_edge'])
                if 'max_size' in b and any(x>y for x,y in zip(rec['bounds_size'],b['max_size'])):issue(f,'bounds_size',rec['bounds_size'],b['max_size'])
                if 'rig' in c:
                    r=c['rig'];rig=bpy.data.objects[r['object']].evaluated_get(dg)
                    relative=rig.matrix_world.inverted()@world
                    # Relative full transform drift from reference; element max includes position, linear scale/rotation.
                    if rig_ref is None:rig_ref=relative.copy()
                    divergence=max(abs(relative[i][j]-rig_ref[i][j]) for i in range(4) for j in range(4))
                    rec['rig_transform_drift']=divergence
                    if divergence>r['max_drift']:issue(f,'rig_transform_drift',divergence,r['max_drift'])
                if c.get('contacts'):
                    faces,ids=classify(obj,me,c['parts'],c.get('min_part_face_vertices',3))
                    trees={p:BVHTree.FromPolygons(a,polys,all_triangles=False,epsilon=0) for p,polys in faces.items()}
                    for spec in c['contacts']:
                        if not spec.get('start',start)<=f<=spec.get('end',end):continue
                        p,q=spec['a'],spec['b']; t=trees[q]
                        hits=[(a[i],t.find_nearest(a[i])) for i in ids[p]]
                        if any(x[1][0] is None for x in hits):raise ValueError('nearest point not found')
                        ds=[h[1][3] for h in hits]
                        signs=[-h[1][3] if (h[0]-h[1][0]).dot(h[1][1])<-1e-9 else h[1][3] for h in hits]
                        gap=spec.get('max_gap',.003); near=sum(x<=gap for x in ds)
                        frac=near/len(ds); pairs=trees[p].overlap(t); overlap=len(pairs)
                        d={'a':p,'b':q,'min_gap':min(ds),'min_signed_gap':min(signs),'near_count':near,'probe_vertices':len(ds),'near_fraction':frac,'intersections':overlap,'max_gap':gap}
                        rec['contacts'].append(d); pair=p+'->'+q
                        if near<spec.get('min_count',1) or frac<spec.get('min_fraction',0):
                            issue(f,'coverage',{'count':near,'fraction':frac},{'count':spec.get('min_count',1),'fraction':spec.get('min_fraction',0)},pair)
                        if overlap>spec.get('max_intersections',0):issue(f,'intersections',overlap,spec.get('max_intersections',0),pair)
                        if 'min_signed_gap' in spec and min(signs)<spec['min_signed_gap']:issue(f,'signed_gap',min(signs),spec['min_signed_gap'],pair)
                out.append(rec)
            finally:evaluated.to_mesh_clear()
    finally:
        for mod,enabled in off:mod.show_viewport=enabled
        scene.frame_set(oldframe,subframe=oldsubframe)
    return {'ok':not viol,'blend':bpy.data.filepath,'mesh':obj.name,'disabled_modifiers':c.get('disable_modifiers',[]),'frames_checked':len(out),'frames':out,'violations':viol,**({'proportion_reference_frame':guard.reference_frame,'proportion_rules':guard.rules,'disabled_proportion_rules':guard.disabled_rules} if guard else {}),**({**anatomy.metadata(),'anatomy_rest':anatomy_rest} if anatomy else {})}

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    config,report=map(Path,args)
    try:
        result=check_scene(json.loads(config.read_text()))
        report.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    except Exception as e:
        report.write_text(json.dumps({'ok':False,'error':str(e)}))
        print('PREFLIGHT ERROR',str(e),flush=True);sys.exit(2)
    print(f"PREFLIGHT {'PASS' if result['ok'] else 'FAIL'} {result['frames_checked']} frames, {len(result['violations'])} violations",flush=True)
    sys.exit(0 if result['ok'] else 1)
