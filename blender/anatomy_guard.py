"""Opt-in anatomically labelled, explicitly calibrated evaluated-mesh QA.

Measures authored geometry; does not infer a body template or modify meshes.
All dimensions are world units in explicitly chosen orthonormal local axes.
"""
import math
import hashlib
from array import array
import bpy
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from proportion_guard import _keys, _number, _endpoint

AXES = {'x': 0, 'y': 1, 'z': 2}


def _name(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} must be a nonempty string')
    return value


def _list(value, label):
    if not isinstance(value, list):
        raise ValueError(f'{label} must be a list')
    return value


def _integer(value, label, min_value=0):
    if type(value) is not int or value < min_value:
        raise ValueError(f'{label} must be an integer >= {min_value}')
    return value


def _finite(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'{label} must be a finite number')
    return float(value)


def _axis(value):
    if not isinstance(value, str) or value not in AXES:
        raise ValueError(f'invalid axis {value!r}')
    return AXES[value]


def _scope(value):
    if value not in ('all', 'rest'):
        raise ValueError('scope must be all or rest')
    return value


def _coordinate(spec):
    _keys(spec, ('object', 'bone'), 'coordinate frame')
    _name(spec.get('object'), 'coordinate object')
    if 'bone' in spec:
        _name(spec['bone'], 'coordinate bone')
    return dict(spec)


def _tolerances(spec):
    return (_number(spec.get('abs_tolerance', .003), 'abs_tolerance'),
            _number(spec.get('rel_tolerance', .02), 'rel_tolerance'))


class AnatomyGuard:
    def __init__(self, cfg):
        _keys(cfg, ('profile', 'rest_frame', 'regions', 'symmetry', 'segments', 'pairs'), 'anatomy')
        self.profile = _name(cfg.get('profile'), 'approved reference profile')
        self.rest_frame = cfg.get('rest_frame')
        if type(self.rest_frame) is not int:
            raise ValueError('anatomy rest_frame must be an explicit integer')
        self.regions = {}
        self.rules = []
        rule_names = set()

        def name_rule(spec):
            name = _name(spec.get('name'), 'rule name')
            if name in rule_names:
                raise ValueError(f'duplicate anatomy rule {name!r}')
            rule_names.add(name)
            return name

        def pair_regions(spec):
            a, b = spec.get('a'), spec.get('b')
            if not isinstance(a, str) or not isinstance(b, str) or a == b or a not in self.regions or b not in self.regions:
                raise ValueError(f'unknown or identical anatomy regions {a!r}, {b!r}')

        for r in _list(cfg.get('regions'), 'anatomy regions'):
            _keys(r, ('name', 'object', 'groups', 'required', 'min_weight', 'min_vertices', 'frame', 'measurements'), 'anatomy region')
            name = _name(r.get('name'), 'region name')
            if name in self.regions:
                raise ValueError(f'duplicate anatomical region {name}')
            obj = _name(r.get('object'), 'mesh object')
            groups = _list(r.get('groups'), f'{name} groups')
            if not groups or len(set(_name(g, 'vertex group') for g in groups)) != len(groups):
                raise ValueError(f'{name} needs nonempty distinct group names')
            required = r.get('required', True)
            if type(required) is not bool:
                raise ValueError(f'{name} required must be boolean')
            weight = _number(r.get('min_weight', .5), 'min_weight', positive=True)
            if weight > 1:
                raise ValueError('min_weight cannot exceed 1')
            self.regions[name] = dict(name=name, object=obj, groups=groups,
                required=required, min_weight=weight,
                min_vertices=_integer(r.get('min_vertices', 3), 'min_vertices', 1),
                frame=_coordinate(r.get('frame', {'object': obj})))
            for m in _list(r.get('measurements', []), 'region measurements'):
                _keys(m, ('name', 'axis', 'kind', 'expected', 'scope', 'abs_tolerance', 'rel_tolerance'), 'region measurement')
                kind=m.get('kind')
                if kind not in ('span','min','max'):
                    raise ValueError('region measurement kind must be span, min or max')
                expected = _finite(m.get('expected'), 'explicit expected dimension')
                if kind=='span' and expected <= 0:
                    raise ValueError('expected span must be positive')
                absolute, relative = _tolerances(m)
                self.rules.append(dict(kind='dimension', name=name_rule(m), region=name,
                    axis=_axis(m.get('axis')), measure=kind, expected=expected,
                    scope=_scope(m.get('scope','all')), abs_tolerance=absolute, rel_tolerance=relative))
        if not self.regions:
            raise ValueError('anatomy requires named regions')
        for s in _list(cfg.get('symmetry', []), 'symmetry'):
            _keys(s, ('name','a','b','frame','axis','plane','abs_tolerance','rel_tolerance'), 'symmetry rule')
            pair_regions(s)
            absolute, relative = _tolerances(s)
            self.rules.append(dict(kind='symmetry', name=name_rule(s), a=s['a'], b=s['b'],
                frame=_coordinate(s.get('frame')), axis=_axis(s.get('axis','x')),
                plane=_finite(s.get('plane',0),'symmetry plane'), scope='rest',
                abs_tolerance=absolute, rel_tolerance=relative))
        for s in _list(cfg.get('segments', []), 'segments'):
            _keys(s, ('name','a','b','expected','scope','abs_tolerance','rel_tolerance'), 'anatomy segment')
            absolute, relative = _tolerances(s)
            self.rules.append(dict(kind='segment',name=name_rule(s),
                a=_endpoint(s.get('a')),b=_endpoint(s.get('b')),
                expected=_number(s.get('expected'),'explicit expected length',positive=True),
                scope=_scope(s.get('scope','all')),abs_tolerance=absolute,rel_tolerance=relative))
        for s in _list(cfg.get('pairs', []), 'pairs'):
            limits=('min_gap','max_gap','max_intersections','max_shared_vertices','max_bridge_edges')
            _keys(s, ('name','a','b','scope','seam_max_distance','seam_min_fraction')+limits, 'anatomy pair')
            pair_regions(s)
            active={}
            for k in limits:
                if k in s:
                    active[k] = (_number(s[k],k) if k.endswith('gap') else _integer(s[k],k))
            if 'seam_max_distance' in s:
                active['seam_max_distance']=_number(s['seam_max_distance'],'seam_max_distance')
                fraction=_number(s.get('seam_min_fraction',1),'seam_min_fraction',positive=True)
                if fraction>1:raise ValueError('seam_min_fraction must be <= 1')
                active['seam_min_fraction']=fraction
            elif 'seam_min_fraction' in s:
                raise ValueError('seam_min_fraction needs seam_max_distance')
            if not active:
                raise ValueError('pair requires at least one threshold')
            if active.get('min_gap',0) > active.get('max_gap',math.inf):
                raise ValueError('pair min_gap exceeds max_gap')
            if any(k in active for k in ('max_shared_vertices','max_bridge_edges')) and self.regions[s['a']]['object'] != self.regions[s['b']]['object']:
                raise ValueError('shared vertices / bridge edges require two regions on the same mesh')
            self.rules.append(dict(kind='pair',name=name_rule(s),a=s['a'],b=s['b'],scope=_scope(s.get('scope','all')),**active))
        self.vertex_topology={}
        if not self.rules:
            raise ValueError('anatomy requires at least one explicit measurement or pair rule')

    def metadata(self):
        return {'anatomy_profile': self.profile,'anatomy_rest_frame':self.rest_frame,
                'anatomy_regions':list(self.regions.values()),'anatomy_rules':self.rules}

    def sample(self, dg, frame, rest=False):
        evaluated, meshes, region_data, frames, trees, kdt = {}, {}, {}, {}, {}, {}
        report={'regions':[],'measurements':[]}
        violations=[]

        def ev(name):
            if name not in evaluated:
                obj=bpy.data.objects.get(name)
                if obj is None:
                    raise ValueError(f'missing object {name!r}')
                evaluated[name]=obj.evaluated_get(dg)
            return evaluated[name]

        def mesh(name):
            if name not in meshes:
                obj=ev(name)
                if obj.type!='MESH':
                    raise ValueError(f'anatomy object {name} is not a mesh')
                me=obj.to_mesh(preserve_all_data_layers=True,depsgraph=dg)
                if me is None:
                    raise ValueError(f'cannot evaluate anatomy mesh {name}')
                # Cache before any additional operation so cleanup occurs on exceptions.
                meshes[name]={'mesh':me}
                coords=[obj.matrix_world@v.co for v in me.vertices]
                if not coords or any(not all(math.isfinite(x) for x in v) for v in coords):
                    raise ValueError(f'empty or nonfinite anatomy mesh {name}')
                by_group={}
                for v in me.vertices:
                    for assignment in v.groups:
                        by_group.setdefault(assignment.group,[]).append((v.index,assignment.weight))
                meshes[name].update(coords=coords,by_group=by_group)
            return meshes[name]

        def axes(spec):
            key=(spec['object'],spec.get('bone'))
            if key not in frames:
                obj=ev(spec['object'])
                mat=obj.matrix_world
                if 'bone' in spec:
                    if obj.type!='ARMATURE' or spec['bone'] not in obj.pose.bones:
                        raise ValueError(f'missing coordinate bone {spec}')
                    mat=mat@obj.pose.bones[spec['bone']].matrix
                cols=[mat.to_3x3().col[i].copy() for i in range(3)]
                if any(not all(math.isfinite(x) for x in c) or c.length<1e-8 for c in cols):
                    raise ValueError(f'degenerate coordinate axes {spec}')
                cols=[v.normalized() for v in cols]
                if any(abs(cols[i].dot(cols[j]))>1e-4 for i,j in [(0,1),(0,2),(1,2)]):
                    raise ValueError(f'sheared coordinate axes {spec}; use an unsheared reference')
                origin=mat.translation.copy()
                if not all(math.isfinite(x) for x in origin):
                    raise ValueError(f'nonfinite frame origin {spec}')
                frames[key]=(origin,cols)
            return frames[key]

        def bounds(data, spec):
            origin,cols=axes(spec)
            coords=data['mesh_data']['coords']
            pp=[[(coords[i]-origin).dot(c) for i in data['ids']] for c in cols]
            return [(min(x),max(x)) for x in pp]

        def topology(name,me):
            # Indexed connectivity, not just counts: fail closed if vertex IDs might shift.
            if name not in checked_topology:
                digest=hashlib.sha256()
                for collection,prop,width in [(me.edges,'vertices',2),(me.loops,'vertex_index',1),
                                               (me.polygons,'loop_start',1),(me.polygons,'loop_total',1)]:
                    a=array('i',[0])*(len(collection)*width)
                    collection.foreach_get(prop,a)
                    digest.update(a.tobytes())
                sig=(len(me.vertices),len(me.edges),len(me.loops),len(me.polygons),digest.hexdigest())
                if rest:self.vertex_topology[name]=sig
                elif self.vertex_topology.get(name)!=sig:
                    raise ValueError(f'evaluated topology changed for vertex landmark {name} at frame {frame}')
                checked_topology.add(name)

        checked_topology=set()
        def point(e):
            obj=ev(e['object'])
            if 'vertex' in e:
                md=mesh(e['object']);coords=md['coords']
                topology(e['object'],md['mesh'])
                if e['vertex']>=len(coords):
                    raise ValueError(f'out of range landmark {e}')
                p=coords[e['vertex']]
            elif 'bone' in e:
                p=obj.matrix_world@getattr(obj.pose.bones[e['bone']],e.get('point','head'))
            else:
                p=obj.matrix_world.translation
            if not all(math.isfinite(x) for x in p):
                raise ValueError(f'nonfinite landmark {e}')
            return p

        def tree(name):
            if name not in trees:
                data=region_data[name]
                me=data['mesh_data']['mesh']
                ids=data['ids']
                # Full-face ownership only; do not extend a region into unrelated faces.
                polys=[list(p.vertices) for p in me.polygons if all(i in ids for i in p.vertices)]
                if not polys:
                    raise ValueError(f'{name} has no fully labelled faces; gap/overlap requires faces')
                trees[name]=BVHTree.FromPolygons(data['mesh_data']['coords'],polys,all_triangles=False,epsilon=0)
            return trees[name]

        def seam_tree(name):
            if name not in kdt:
                data=region_data[name]
                kd=KDTree(len(data['ids']))
                for i in data['ids']:
                    kd.insert(data['mesh_data']['coords'][i],i)
                kd.balance()
                kdt[name]=kd
            return kdt[name]

        def record(rule, component, actual, *, expected=None, tolerance=None, limit=None, lower=False):
            if not math.isfinite(actual):
                raise ValueError(f'nonfinite anatomy result {rule["name"]}')
            rec={'frame':frame,'kind':'anatomy_'+rule['kind'],'rule':rule['name'],
                 'part':rule.get('region',rule['name']),'component':component,'actual':actual,
                 'scope':'rest' if rest else 'sample'}
            if 'a' in rule:
                rec.update(a=rule['a'],b=rule['b'])
            if expected is not None:
                rec.update(expected=expected,tolerance=tolerance,limit=tolerance)
                ok=abs(actual-expected)<=tolerance+1e-9
            else:
                rec['limit']=limit
                ok=actual>=limit-1e-9 if lower else actual<=limit+1e-9
            rec['status']='pass' if ok else 'fail'
            report['measurements'].append(rec)
            if not ok:violations.append(rec)
            return rec

        def observed(rule, component, value, expected=None, relative_base=None):
            expected=rule['expected'] if expected is None else expected
            base=abs(expected) if relative_base is None else relative_base
            record(rule,component,value,expected=expected,
                   tolerance=max(rule['abs_tolerance'],rule['rel_tolerance']*base))

        try:
            for name,r in self.regions.items():
                missing=[]
                ids=set()
                obj=bpy.data.objects.get(r['object'])
                if obj is None:
                    missing.append(f'missing object {r["object"]}')
                elif obj.type!='MESH':
                    raise ValueError(f'anatomy object {r["object"]} is not mesh')
                else:
                    md=mesh(r['object'])
                    me=md['mesh']
                    groups={g.name:g.index for g in ev(r['object']).vertex_groups}
                    for g in r['groups']:
                        if g not in groups:
                            missing.append(f'missing group {g}')
                    want={groups[g]:g for g in r['groups'] if g in groups}
                    for i,g in want.items():
                        group_ids={vid for vid,w in md['by_group'].get(i,[]) if w>=r['min_weight']}
                        if not group_ids:
                            missing.append(f'no selected vertices in group {g}')
                        ids.update(group_ids)
                    if len(ids)<r['min_vertices']:
                        missing.append(f'{len(ids)} vertices < minimum {r["min_vertices"]}')
                item={'region':name,'object':r['object'],'required':r['required'],'vertices':len(ids)}
                if missing:
                    item.update(status='fail' if r['required'] else 'skipped',reasons=missing)
                    if r['required']:
                        violations.append({'frame':frame,'kind':'anatomy_missing_region','rule':name,'part':name,
                            'component':'region_presence','actual':len(ids),'limit':r['min_vertices'],'reasons':missing})
                else:
                    item['status']='present'
                    region_data[name]={'ids':ids,'mesh_data':md,'region':r}
                report['regions'].append(item)
            for rule in self.rules:
                if rule['scope']=='rest' and not rest:
                    continue
                names=([rule['region']] if rule['kind']=='dimension' else
                       [rule['a'],rule['b']] if rule['kind'] in ('pair','symmetry') else [])
                absent=[n for n in names if n not in region_data]
                if absent:
                    report['measurements'].append({'rule':rule['name'],'frame':frame,'status':'skipped',
                        'reason':'missing region(s): '+', '.join(absent)})
                    continue
                if rule['kind']=='dimension':
                    bb=bounds(region_data[rule['region']],self.regions[rule['region']]['frame'])[rule['axis']]
                    actual={'span':bb[1]-bb[0],'min':bb[0],'max':bb[1]}[rule['measure']]
                    observed(rule,rule['measure'],actual)
                elif rule['kind']=='segment':
                    observed(rule,'length',(point(rule['a'])-point(rule['b'])).length)
                elif rule['kind']=='symmetry':
                    a=bounds(region_data[rule['a']],rule['frame'])
                    b=bounds(region_data[rule['b']],rule['frame'])
                    for i,axis in enumerate(AXES):
                        wa=a[i][1]-a[i][0];wb=b[i][1]-b[i][0]
                        observed(rule,'size_'+axis,wa-wb,expected=0,relative_base=max(wa,wb))
                        ca=sum(a[i])/2;cb=sum(b[i])/2
                        want=2*rule['plane']-cb if i==rule['axis'] else cb
                        observed(rule,'center_'+axis,ca-want,expected=0,relative_base=max(wa,wb))
                else:
                    a,b=rule['a'],rule['b']
                    da,db=region_data[a],region_data[b]
                    if any(k in rule for k in ('min_gap','max_gap','max_intersections')):
                        ta,tb=tree(a),tree(b)
                        overlap=len(ta.overlap(tb))
                        if 'max_intersections' in rule:
                            record(rule,'intersections',overlap,limit=rule['max_intersections'])
                        if 'min_gap' in rule or 'max_gap' in rule:
                            gaps=[]
                            for src,t in [(da,tb),(db,ta)]:
                                for i in src['ids']:
                                    hit=t.find_nearest(src['mesh_data']['coords'][i])
                                    if hit[0] is None:raise ValueError('anatomy nearest point unavailable')
                                    gaps.append(hit[3])
                            gap=0. if overlap else min(gaps)
                            if 'min_gap' in rule:record(rule,'min_gap',gap,limit=rule['min_gap'],lower=True)
                            if 'max_gap' in rule:record(rule,'max_gap',gap,limit=rule['max_gap'])
                    if 'seam_max_distance' in rule:
                        radius=rule['seam_max_distance']
                        for label,src,target in [('a_to_b',da,b),('b_to_a',db,a)]:
                            kd=seam_tree(target)
                            distances=[kd.find(src['mesh_data']['coords'][i])[2] for i in src['ids']]
                            if any(not math.isfinite(x) for x in distances):
                                raise ValueError('nonfinite seam correspondence')
                            near=sum(d<=radius+1e-9 for d in distances)
                            rec=record(rule,'seam_coverage_'+label,near/len(distances),
                                       limit=rule['seam_min_fraction'],lower=True)
                            rec.update(near_count=near,probe_vertices=len(distances),
                                       distance_limit=radius,max_distance=max(distances))
                    if 'max_shared_vertices' in rule:
                        record(rule,'shared_vertices',len(da['ids']&db['ids']),limit=rule['max_shared_vertices'])
                    if 'max_bridge_edges' in rule:
                        aa=da['ids']-db['ids'];bb=db['ids']-da['ids']
                        count=sum((i in aa and j in bb) or (i in bb and j in aa)
                                  for i,j in (e.vertices for e in da['mesh_data']['mesh'].edges))
                        record(rule,'bridge_edges',count,limit=rule['max_bridge_edges'])
        finally:
            for name in meshes:
                evaluated[name].to_mesh_clear()
        return report,violations
