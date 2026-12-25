"""Narrow Blender EMPTY contact controller alignment. No original blend overwrite."""
import bpy, sys, math, json
from pathlib import Path
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

EPS=1e-6
def descendant(obj, parent):
    while obj:
        if obj==parent:return True
        obj=obj.parent
    return False

def surface_tree(surface):
    dg=bpy.context.evaluated_depsgraph_get()
    e=surface.evaluated_get(dg);m=e.to_mesh()
    try:
        verts=[e.matrix_world@v.co for v in m.vertices]
        sign=e.matrix_world.determinant()
        if not math.isfinite(sign) or abs(sign)<1e-12:raise ValueError('singular surface transform')
        faces=[list(f.vertices) if sign>0 else list(reversed(f.vertices)) for f in m.polygons]
        if not faces:raise ValueError('surface has no polygons')
        return BVHTree.FromPolygons(verts,faces,all_triangles=False,epsilon=0)
    finally:e.to_mesh_clear()

def measure(surface,probe,radius,lo,hi):
    bpy.context.view_layer.update()
    pos=probe.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy()
    t=surface_tree(surface);point,normal,_,d=t.find_nearest(pos)
    if point is None:raise ValueError('nearest surface unavailable')
    signs=[(pos-p).dot(n) for p,n,_,dist in t.find_nearest_range(pos,d+EPS) if p is not None and dist<=d+EPS]
    ambiguous=any(x>EPS for x in signs) and any(x<-EPS for x in signs)
    signed=-d if (pos-point).dot(normal)<-EPS else d
    gap=signed-radius
    state='ambiguous' if ambiguous else 'penetrating' if gap<-EPS else 'contact' if lo-EPS<=gap<=hi+EPS else 'floating'
    return {'state':state,'gap':None if ambiguous else gap},pos,point,normal
def align_scene(c):
    sc=bpy.context.scene;t=bpy.data.objects[c['target']];p=bpy.data.objects[c['probe']];s=bpy.data.objects[c['surface']]
    if t.type!='EMPTY' or s.type!='MESH' or t.constraints or t.parent_type!='OBJECT':raise ValueError('target must be an unconstrained EMPTY with ordinary object parenting; surface must be mesh')
    if descendant(s,t) or descendant(t,s) or descendant(p,s) or p==s:raise ValueError('surface and control/probe hierarchy must be independent')
    ad=t.animation_data
    if ad and (ad.drivers or ad.nla_tracks):raise ValueError('target drivers and NLA unsupported')
    if t.delta_location.length>EPS:raise ValueError('target delta location unsupported')
    radius,lo,hi,goal,cap,step=[c.get(k,d) for k,d in [('radius',0),('min_gap',0),('max_gap',.005),('target_gap',.002),('max_correction',.05),('max_step',.01)]]
    if any(not isinstance(x,(float,int)) or not math.isfinite(x) or x<0 for x in (radius,lo,hi,goal,cap,step)) or not lo<=goal<=hi:raise ValueError('invalid contact band or limits')
    fcfg=c['frames'];a,b=fcfg['start'],fcfg['end']
    if type(a) is not int or type(b) is not int or b<a or b-a>2000:raise ValueError('explicit inclusive integer range, <=2001 frames required')
    frames=range(a,b+1);old_frame=sc.frame_current;old_loc=t.location.copy()
    original_action=ad.action if ad else None
    had_ad=ad is not None;new_action=None;success=False
    rows=[];poses=[];previous=Vector((0,0,0))
    # Keep temporary solving disconnected from animation data. Evaluate each frame
    # in the original animation before manually displacing translation.
    def matrix():
        bpy.context.view_layer.update()
        if t.parent:
            ep=t.parent.evaluated_get(bpy.context.evaluated_depsgraph_get())
            return (ep.matrix_world@t.matrix_parent_inverse).to_3x3()
        return Matrix.Identity(3)
    def rollback():
        nonlocal new_action
        if new_action is not None:
            t.animation_data.action=original_action
            if new_action.users==0:bpy.data.actions.remove(new_action)
        if not had_ad and t.animation_data:t.animation_data_clear()
        sc.frame_set(old_frame)
        if original_action is None:t.location=old_loc
        bpy.context.view_layer.update()
    try:
        # Sampling baseline first prevents inserted keys from corrupting later baseline poses.
        bases={}
        for f in frames:
            sc.frame_set(f);bpy.context.view_layer.update();bases[f]=t.location.copy()
        for f in frames:
            sc.frame_set(f);t.location=bases[f];bpy.context.view_layer.update()
            before,pos,point,normal=measure(s,p,radius,lo,hi)
            if before['state']=='ambiguous':rows.append({'frame':f,'before':before,'reason':'ambiguous'});return {'ok':False,'frames':rows}
            transform=matrix();inv=transform.inverted()
            offset=previous.copy()
            # Projection caps are relative to the original authored pose and previous
            # accepted correction. Never assume the desired IK target actually moved the probe.
            for attempt in range(10):
                t.location=bases[f]+inv@offset
                got,pos,point,normal=measure(s,p,radius,lo,hi)
                if got['state']=='contact':break
                if got['state']=='ambiguous':break
                radial=pos-point
                direction=radial.normalized() if radial.dot(normal)>EPS and radial.length>EPS else normal
                desired=offset+(point+direction*(radius+goal)-pos)
                desired=desired if desired.length<=cap else desired.normalized()*cap
                delta=desired-previous
                if delta.length>step:desired=previous+delta.normalized()*step
                if desired.length>cap:desired=desired.normalized()*cap
                if (desired-offset).length<EPS:break
                offset=desired
            actual,pos,point,normal=measure(s,p,radius,lo,hi)
            ok=actual['state']=='contact' and offset.length<=cap+EPS and (offset-previous).length<=step+EPS
            rows.append({'frame':f,'before':before,'after':actual,'offset':list(offset),'ok':ok})
            if not ok:return {'ok':False,'frames':rows}
            previous=offset.copy();poses.append((f,t.location.copy()))
        sc.frame_set(old_frame);t.location=old_loc
        if original_action:
            new_action=original_action.copy();t.animation_data.action=new_action
        else:
            new_action=bpy.data.actions.new('Contact alignment');t.animation_data_create().action=new_action
        for f,value in poses:
            sc.frame_set(f);t.location=value;t.keyframe_insert(data_path='location',frame=f,group='Contact alignment')
        for curve in new_action.fcurves:
            if curve.data_path=='location':
                for key in curve.keyframe_points:
                    if a<=key.co.x<=b:key.interpolation='LINEAR'
        # Verify real baked result, not just the temporary offset.
        for entry in rows:
            f=entry['frame'];sc.frame_set(f)
            after,*_=measure(s,p,radius,lo,hi);entry['baked']=after
            if after['state']!='contact':entry['ok']=False;return {'ok':False,'frames':rows}
        sc.frame_set(old_frame);bpy.context.view_layer.update();success=True
        return {'ok':True,'frames':rows}
    finally:
        if not success:rollback()

def main():
    config,out,report=map(Path,sys.argv[sys.argv.index('--')+1:])
    source=Path(bpy.data.filepath).resolve()
    if not bpy.data.filepath or out.resolve()==source or out.exists():raise ValueError('choose new separate output .blend path, must not exist')
    if out.suffix.lower()!='.blend' or report.resolve() in (source,out.resolve(),config.resolve()):raise ValueError('invalid output/report paths')
    result=align_scene(json.loads(config.read_text()))
    if result['ok']:
        saved=bpy.ops.wm.save_as_mainfile(filepath=str(out.resolve()))
        if 'FINISHED' not in saved or not out.is_file():raise RuntimeError('output save failed')
    report.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    return 0 if result['ok'] else 1

if __name__=='__main__':
    try:exit_code=main()
    except Exception as e:print('ALIGN ERROR',str(e),flush=True);exit_code=2
    sys.exit(exit_code)
