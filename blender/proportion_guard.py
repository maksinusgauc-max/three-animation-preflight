"""Opt-in fixed dimensions, authored distances, and evaluated landmark checks.
No mutation. All distances are Euclidean; no rotation-dependent AABB comparison.
"""
import math
import bpy

def _keys(d,allowed,label):
    if not isinstance(d,dict):raise ValueError(f'{label} must be an object')
    extra=d.keys()-set(allowed)
    if extra:raise ValueError(f'{label}: unknown keys {sorted(extra)}')

def _number(v,label,positive=False):
    if type(v) not in (int,float) or not math.isfinite(v) or (v<=0 if positive else v<0):
        raise ValueError(f'invalid {label}: {v!r}')
    return float(v)

def _object(name):
    if not isinstance(name,str) or not name or name not in bpy.data.objects:
        raise ValueError(f'unknown object {name!r}')
    return bpy.data.objects[name]

def _endpoint(e):
    _keys(e,('object','vertex','bone','point'),'endpoint')
    obj=_object(e.get('object'))
    if 'vertex' in e:
        if 'bone' in e or 'point' in e or type(e['vertex']) is not int or e['vertex']<0 or obj.type!='MESH':
            raise ValueError(f'invalid vertex endpoint {e}')
    elif 'bone' in e:
        if obj.type!='ARMATURE' or not isinstance(e['bone'],str) or e['bone'] not in obj.pose.bones or e.get('point','head') not in ('head','tail'):
            raise ValueError(f'invalid bone endpoint {e}')
    elif 'point' in e:raise ValueError(f'point requires a bone {e}')
    return dict(e)

def _metric(matrix):
    # A proper rotation premultiplies M by R, preserving all column dot
    # products. Axis lengths and normalized cross-axis dots detect scale
    # and shear without penalizing a rigid rotation or translation.
    m=matrix.to_3x3();cols=[m.col[i] for i in range(3)]
    length=[v.length for v in cols]
    if not all(math.isfinite(x) for x in length):raise ValueError('non-finite transform')
    shear=[]
    for i,j in [(0,1),(0,2),(1,2)]:
        shear.append(cols[i].dot(cols[j])/(length[i]*length[j]) if length[i]*length[j]>1e-14 else None)
    if not all(x is None or math.isfinite(x) for x in shear):raise ValueError('non-finite shear')
    return length+shear

class ProportionGuard:
    def __init__(self,c,start):
        _keys(c,('reference_frame','scales','segments'),'proportions')
        self.reference_frame=c.get('reference_frame',start)
        if type(self.reference_frame) is not int:raise ValueError('reference_frame must be an integer')
        self.rules=[];self.disabled_rules=[];self.ref={};self.topology={};self.names=set()
        common=('name','enabled','exclude_frames','abs_tolerance','rel_tolerance')
        for kind,keys in [('scales',('object','space','shear_tolerance','expected_axes')),('segments',('a','b','expected'))]:
            if not isinstance(c.get(kind,[]),list):raise ValueError(f'{kind} must be a list')
            for n,r in enumerate(c.get(kind,[])):
                _keys(r,common+keys,kind)
                name=r.get('name',f'{kind}[{n}]')
                if not isinstance(name,str) or not name or name in self.names:raise ValueError(f'invalid/duplicate proportion name {name!r}')
                self.names.add(name)
                enabled=r.get('enabled',True)
                if type(enabled) is not bool:raise ValueError(f'invalid enabled flag {name}')
                if not enabled:self.disabled_rules.append(name);continue
                spec=dict(r);spec['name']=name;spec['kind']=kind
                spec['abs_tolerance']=_number(r.get('abs_tolerance',0.001),f'{name} abs_tolerance')
                spec['rel_tolerance']=_number(r.get('rel_tolerance',0.005),f'{name} rel_tolerance')
                ranges=r.get('exclude_frames',[])
                if not isinstance(ranges,list) or any(not isinstance(x,list) or len(x)!=2 or not all(type(y) is int for y in x) or x[0]>x[1] for x in ranges):
                    raise ValueError(f'invalid exclude_frames {name}')
                spec['exclude_frames']=ranges
                if kind=='scales':
                    spec['objects']=[_object(r.get('object')).name]
                    spec['space']=r.get('space','world')
                    if spec['space'] not in ('world','local'):raise ValueError(f'invalid scale space {name}')
                    spec['shear_tolerance']=_number(r.get('shear_tolerance',.005),f'{name} shear_tolerance')
                    if 'expected_axes' in r:
                        v=r['expected_axes']
                        if not isinstance(v,list) or len(v)!=3:raise ValueError(f'{name} expected_axes must have three numbers')
                        spec['expected_axes']=[_number(x,name,positive=True) for x in v]
                else:
                    spec['a']=_endpoint(r.get('a'));spec['b']=_endpoint(r.get('b'))
                    spec['objects']=list(dict.fromkeys([spec['a']['object'],spec['b']['object']]))
                    if 'expected' in r:spec['expected']=_number(r['expected'],f'{name} expected',positive=True)
                self.rules.append(spec)

    def sample(self,dg,frame,reference=False):
        cache={}; meshes={}; topology={}
        def evaluated(name):
            if name not in cache:cache[name]=_object(name).evaluated_get(dg)
            return cache[name]
        def point(e):
            name=e['object'];o=evaluated(name);world=o.matrix_world
            if 'vertex' in e:
                if name not in meshes:
                    me=o.to_mesh()
                    if me is None:raise ValueError(f'could not evaluate mesh {name}')
                    meshes[name]=me
                    topology[name]=(len(me.vertices),len(me.edges),len(me.polygons))
                me=meshes[name];idx=e['vertex']
                if not reference and self.topology.get(name)!=topology[name]:
                    raise ValueError(f'evaluated topology changed for vertex endpoint {name} at frame {frame}')
                if idx>=len(me.vertices):raise ValueError(f'evaluated vertex {idx} out of range for {name} at frame {frame}')
                v=world@me.vertices[idx].co
            elif 'bone' in e:
                b=o.pose.bones[e['bone']];v=world@getattr(b,e.get('point','head'))
            else:v=world.translation.copy()
            if not all(math.isfinite(x) for x in v):raise ValueError(f'non-finite endpoint {e} at frame {frame}')
            return v
        results=[];violations=[]
        def record(r,component,actual,expected,tol):
            # Preserve the ordinary preflight 'limit' field for consumers;
            # expected and tolerance are also explicit for exact diagnosis.
            v={'frame':frame,'kind':'proportion_'+('scale' if r['kind']=='scales' else 'segment'),'part':r['name'],'rule':r['name'],'objects':r['objects'],'component':component,'expected':expected,'actual':actual,'tolerance':tol,'limit':tol}
            if r['kind']=='segments':v.update({'a':r['a'],'b':r['b']})
            else:v['space']=r['space']
            results.append(v)
            if actual is None or abs(actual-expected)>tol:violations.append(v)
        try:
            for r in self.rules:
                name=r['name']
                if not reference and any(a<=frame<=b for a,b in r['exclude_frames']):continue
                if r['kind']=='scales':
                    o=evaluated(r['object'])
                    actual=_metric(o.matrix_world if r['space']=='world' else o.matrix_basis)
                    if reference:
                        baseline=list(actual)
                        if any(x is None for x in baseline) or min(baseline[:3])<=1.e-7:raise ValueError(f'degenerate scale reference {name}')
                        if 'expected_axes' in r:baseline[:3]=r['expected_axes']
                        self.ref[name]=baseline
                    else:
                        for i,c in enumerate(('axis_x','axis_y','axis_z','shear_xy','shear_xz','shear_yz')):
                            expected=self.ref[name][i]
                            tol=r['shear_tolerance'] if i>=3 else max(r['abs_tolerance'],abs(expected)*r['rel_tolerance'])
                            record(r,c,actual[i],expected,tol)
                else:
                    actual=(point(r['a'])-point(r['b'])).length
                    if not math.isfinite(actual):raise ValueError(f'non-finite segment {name}')
                    if reference:
                        self.ref[name]=r.get('expected',actual)
                        if self.ref[name]<=1.e-7:raise ValueError(f'zero reference segment {name}')
                    else:
                        expected=self.ref[name];tol=max(r['abs_tolerance'],expected*r['rel_tolerance'])
                        record(r,'length',actual,expected,tol)
            if reference:self.topology.update(topology)
        finally:
            for name in meshes:cache[name].to_mesh_clear()
        return results,violations
