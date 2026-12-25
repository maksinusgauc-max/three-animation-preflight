"""Validate a shot manifest against Blender's real camera cut timeline."""
import bpy, json, sys, math
from pathlib import Path

def validate_shots(scene, shots):
    violations=[]; result=[]
    def issue(kind, **details):violations.append({'kind':kind,**details})
    if not isinstance(shots,list) or not shots:
        raise ValueError('shots must be a non-empty array')
    expected=scene.frame_start
    marker_map={}
    for m in scene.timeline_markers:
        if m.camera is None:continue
        if m.frame in marker_map:issue('duplicate_camera_marker',frame=m.frame)
        marker_map[m.frame]=m.camera.name
    required={}
    old=scene.frame_current;oldcamera=scene.camera
    try:
        for i,shot in enumerate(shots):
            start,end,name=shot['start_frame'],shot['end_frame'],shot['camera']
            if type(start) is not int or type(end) is not int or end<start or not isinstance(name,str):
                raise ValueError(f'invalid shot {i}')
            if start!=expected:issue('gap_or_overlap',shot=i,expected_start=expected,actual_start=start)
            expected=end+1
            o=scene.objects.get(name)
            if o is None or o.type!='CAMERA':
                issue('missing_camera',shot=i,camera=name)
            required[start]=name
            if marker_map.get(start)!=name:issue('marker_camera_mismatch',shot=i,frame=start,actual=marker_map.get(start),expected=name)
            row={'shot':i,'start_frame':start,'end_frame':end,'camera':name,'duration_seconds':(end-start+1)*scene.render.fps_base/scene.render.fps}
            for f in sorted({start,end}):
                if f<scene.frame_start or f>scene.frame_end:continue
                scene.frame_set(f);bpy.context.view_layer.update()
                if scene.camera is None or scene.camera.name!=name:issue('active_camera_mismatch',shot=i,frame=f,actual=scene.camera.name if scene.camera else None,expected=name)
                elif not all(math.isfinite(x) for v in scene.camera.matrix_world for x in v):issue('nonfinite_camera_transform',shot=i,frame=f)
            result.append(row)
        if expected!=scene.frame_end+1:issue('timeline_end_mismatch',expected=scene.frame_end+1,actual=expected)
        for frame,name in marker_map.items():
            if scene.frame_start<=frame<=scene.frame_end and frame not in required:
                issue('unexpected_camera_cut',frame=frame,camera=name)
    finally:
        scene.frame_set(old); scene.camera=oldcamera
    return {'ok':not violations,'frame_start':scene.frame_start,'frame_end':scene.frame_end,'fps':scene.render.fps/scene.render.fps_base,'shots':result,'violations':violations}

if __name__=='__main__':
    try:
        cfg,report=map(Path,sys.argv[sys.argv.index('--')+1:])
        result=validate_shots(bpy.context.scene,json.loads(cfg.read_text()))
        report.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    except Exception as exc:
        print('CAMERA PREFLIGHT ERROR',exc,flush=True);sys.exit(2)
    print('CAMERA PREFLIGHT', 'PASS' if result['ok'] else 'FAIL',len(result['shots']),'shots',len(result['violations']),'violations',flush=True)
    sys.exit(0 if result['ok'] else 1)
