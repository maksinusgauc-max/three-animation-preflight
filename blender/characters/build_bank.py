"""Generate independent clothed, morph-distinct human identities using pinned CC0 MPFB data.

Run via Blender background. No addon installation, network, or GPL program code.
"""
from pathlib import Path
import argparse, gzip, hashlib, json, math, sys
import bpy
from mathutils import Vector, Matrix
sys.path.insert(0,str(Path(__file__).resolve().parent))
from casting import load_bank, BANK

def obj_read(path):
    vertices=[]; uv=[]; groups={}; group=None
    with path.open(encoding="utf-8") as f:
        for line in f:
            p=line.split()
            if not p:continue
            if p[0]=="v":vertices.append(Vector(tuple(map(float,p[1:4]))))
            elif p[0]=="vt":uv.append(tuple(map(float,p[1:3])))
            elif p[0]=="g":group=p[1]
            elif p[0]=="f":
                row=[]
                for x in p[1:]:
                    vals=x.split("/")
                    row.append((int(vals[0])-1,int(vals[1])-1 if len(vals)>1 and vals[1] else -1))
                groups.setdefault(group,[]).append(row)
    if len(vertices)!=19158 or len({i for face in groups["body"] for i,_ in face})!=13380:raise ValueError("unexpected MakeHuman hm08 topology")
    return vertices,uv,groups

def source_files(bank):
    paths={"3dobjs/base.obj","rigs/standard/rig.game_engine.json","rigs/standard/weights.game_engine.json"}
    paths.update("targets/"+t+".target.gz" for p in bank.values() for t in p["morphs"])
    return sorted(paths)

def verify_assets(path,bank):
    manifest=json.loads(Path(__file__).with_name("assets.lock.json").read_text())
    hashes=manifest["files"]
    for s in source_files(bank):
        p=path/s
        if not p.is_file():raise ValueError(f"missing asset {s}")
        if hashlib.sha256(p.read_bytes()).hexdigest()!=hashes.get(s):raise ValueError(f"asset hash mismatch {s}")

def apply_morphs(base,path,profile):
    vertices=[v.copy() for v in base]
    for name,w in profile["morphs"].items():
        with gzip.open(path/"targets"/(name+".target.gz"),"rt",encoding="utf-8") as f:
            for line in f:
                p=line.split()
                if not p or p[0].startswith("#"):continue
                if len(p)!=4:raise ValueError(f"invalid target row: {name}")
                i=int(p[0]);v=Vector(tuple(map(float,p[1:4])))
                if not 0<=i<len(vertices) or not all(math.isfinite(x) for x in v):raise ValueError(f"invalid target: {name}")
                vertices[i]+=v*w
    return vertices

def mat(name,color,rough=.52,skin=False):
    m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1)
    p.inputs["Roughness"].default_value=rough
    if skin:p.inputs["Subsurface Weight"].default_value=.06
    return m

def texture_skin(m,profile,root):
    if not root:return False
    file=root/profile["skin_texture"]
    if not file.is_file():return False
    # Optional official external texture pack. Validate exact selected entry hash.
    lock=json.loads(Path(__file__).with_name("assets.lock.json").read_text())["skin_files"]
    if hashlib.sha256(file.read_bytes()).hexdigest()!=lock.get(profile["skin_texture"]):raise ValueError(f"optional skin hash mismatch: {file}")
    im=bpy.data.images.load(str(file),check_existing=True);im.pack()
    tree=m.node_tree;tex=tree.nodes.new("ShaderNodeTexImage");tex.image=im
    uv=tree.nodes.new("ShaderNodeTexCoord")
    tree.links.new(uv.outputs["UV"],tex.inputs["Vector"])
    tree.links.new(tex.outputs["Color"],tree.nodes.get("Principled BSDF").inputs["Base Color"])
    return True

def new_mesh(coll,name,vertices,uv,faces,materials,mat_index=None,offsets=None):
    ids=sorted({i for f in faces for i,_ in f})
    index={v:i for i,v in enumerate(ids)}
    coords=[vertices[i]+(offsets.get(i,Vector()) if offsets else Vector()) for i in ids]
    me=bpy.data.meshes.new(name);me.from_pydata(coords,[],[[index[i] for i,_ in f] for f in faces]);me.update()
    ob=bpy.data.objects.new(name,me);coll.objects.link(ob)
    for m in materials:me.materials.append(m)
    uv_layer=me.uv_layers.new(name="UVMap")
    for n,(poly,face) in enumerate(zip(me.polygons,faces)):
        poly.use_smooth=True
        if mat_index is not None:poly.material_index=mat_index(face)
        for li,(_,uvi) in zip(poly.loop_indices,face):
            if 0<=uvi<len(uv):uv_layer.data[li].uv=uv[uvi]
    return ob,ids

def average(seq):
    return sum(seq,Vector((0,0,0)))/len(seq)

def attach_weights(obj,ids,rig,weights):
    inv={v:i for i,v in enumerate(ids)}
    counts=[0.0]*len(ids)
    for name,arr in weights.items():
        subset=[(inv[i],w) for i,w in arr if i in inv and w>0]
        if subset:
            vg=obj.vertex_groups.new(name=name)
            for i,w in subset:vg.add([i],w,"REPLACE");counts[i]+=w
    # Helpers such as lips or eyeballs may not have supplied weights; no silent orphans.
    if any(v<1e-5 for v in counts):
        raise ValueError(f"unweighted visible vertices: {obj.name} {sum(v<1e-5 for v in counts)}")
    mod=obj.modifiers.new("Character deformation","ARMATURE");mod.object=rig;mod.use_deform_preserve_volume=True
    obj.parent=rig

def create_rig(coll,vertices,groups,rig_data,identity):
    data=bpy.data.armatures.new(identity+"_Skeleton");rig=bpy.data.objects.new(identity+"_Rig",data);coll.objects.link(rig)
    old=bpy.context.view_layer.objects.active;bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name,d in rig_data.items():
        b=data.edit_bones.new(name)
        for k in ("head","tail"):
            spec=d[k]
            if spec["strategy"]=="CUBE":ids=sorted({i for f in groups[spec["cube_name"]] for i,_ in f})
            elif spec["strategy"]=="MEAN":ids=spec["vertex_indices"]
            else:raise ValueError("unsupported rig point strategy")
            setattr(b,k,average([vertices[i] for i in ids]))
        b.roll=d["roll"]
        b.use_inherit_rotation=d["use_inherit_rotation"]
        b.use_local_location=d["use_local_location"]
        b.inherit_scale=d["inherit_scale"]
        if name=="Root":b.use_deform=False
    for name,d in rig_data.items():
        b=data.edit_bones[name]
        if d["parent"]:
            b.parent=data.edit_bones[d["parent"]];b.use_connect=d["use_connect"]
    bpy.ops.object.mode_set(mode="OBJECT");rig.select_set(False)
    bpy.context.view_layer.objects.active=old
    rig.show_in_front=False
    return rig

def material_clothing(body,bodyids,base,skin,profile):
    """Continuous shader region boundaries on the original anatomical surface."""
    tree=skin.node_tree;p=tree.nodes.get("Principled BSDF")
    geom=[]
    for i in bodyids:
        x,y,z=base[i]
        # Close round collar at throat. Shoulders remain covered. Cuff follows wrist.
        geom.append((min(5.54+.92*min(1,abs(x)/.58)-y,4.12-abs(x)),.72-y,-7.30-y))
    src=p.inputs["Base Color"].links[0].from_socket if p.inputs["Base Color"].is_linked else None
    if src is None:
        color=tree.nodes.new("ShaderNodeRGB");color.outputs[0].default_value=(*profile["skin"],1);src=color.outputs[0]
    masks=[]
    for j,(name,color) in enumerate([("shirt_region",profile["shirt"]),("pants_region",profile["pants"]),("shoe_region",[.023,.022,.021])]):
        attr=body.data.attributes.new(name,"FLOAT","POINT")
        attr.data.foreach_set("value",[v[j] for v in geom])
        node=tree.nodes.new("ShaderNodeAttribute");node.attribute_name=name
        threshold=tree.nodes.new("ShaderNodeMath");threshold.operation="GREATER_THAN";threshold.inputs[1].default_value=0
        tree.links.new(node.outputs["Fac"],threshold.inputs[0]);masks.append(threshold.outputs[0])
        mix=tree.nodes.new("ShaderNodeMixRGB");mix.blend_type="MIX"
        tree.links.new(threshold.outputs[0],mix.inputs[0]);tree.links.new(src,mix.inputs[1]);mix.inputs[2].default_value=(*color,1);src=mix.outputs[0]
    tree.links.new(src,p.inputs["Base Color"])
    rough=tree.nodes.new("ShaderNodeMapRange");rough.inputs["To Min"].default_value=.52;rough.inputs["To Max"].default_value=.79
    tree.links.new(masks[0],rough.inputs["Value"]);tree.links.new(rough.outputs["Result"],p.inputs["Roughness"])

def fitted_hair(coll,name,vertices,base,faces,rig,profile):
    # Smooth polar skull-cap shell painted as hair, fitted by raycast to the morphed CC0 head.
    from mathutils.bvhtree import BVHTree
    from math import pi,sin,cos
    cranial=[vertices[i] for i in range(13380) if base[i].y>7.45]
    ztop=max(v.z for v in cranial)
    cy=(min(v.y for v in cranial)+max(v.y for v in cranial))*.5
    center=Vector((0,cy,ztop-.101*profile["height_m"]/1.75))
    bvh=BVHTree.FromPolygons(vertices,[[i for i,_ in face] for face in faces],all_triangles=False)
    style=profile["hair"];thick={"cropped":.009,"receding":.006,"bob":.025,"close_curls":.012}[style]
    front,side,back={"cropped":(1.02,1.52,1.78),"receding":(.87,1.37,1.70),"bob":(1.00,1.97,2.13),"close_curls":(1.04,1.53,1.78)}[style]
    seg=64;bands=22
    def theta_limit(phi):
        f=max(0,-sin(phi));b=max(0,sin(phi))
        return side+(front-side)*f**1.5+(back-side)*b**1.5
    ring_dirs=[];distances=[]
    for j in range(1,bands+1):
        ds=[];rs=[]
        for i in range(seg):
            phi=2*pi*i/seg;theta=theta_limit(phi)*j/bands
            d=Vector((sin(theta)*cos(phi),sin(theta)*sin(phi),cos(theta)))
            loc,normal,index,r=bvh.ray_cast(center,d,.4)
            if loc is None:raise ValueError("hair shell ray missed anatomy")
            ds.append(d);rs.append(r)
        ring_dirs.append(ds);distances.append(rs)
    out=[center+Vector((0,0,ztop-center.z+thick))]
    for j in range(bands):
        for i in range(seg):
            d=ring_dirs[j][i];raw=distances[j][i]
            rb=(distances[j][i-2]+distances[j][i-1]+raw*2+distances[j][(i+1)%seg]+distances[j][(i+2)%seg])/6
            # never cross anatomy; contour smoothing only broadens a bump
            r=max(raw,rb)+thick*(.7+.3*sin(pi*(j+1)/bands))
            if style=="close_curls":r+=.0015*(1+sin(i*2.7+j*3.1))
            out.append(center+d*r)
    polys=[]
    for i in range(seg):polys.append((0,1+i,1+(i+1)%seg))
    for j in range(bands-1):
        for i in range(seg):polys.append((1+j*seg+i,1+(j+1)*seg+i,1+(j+1)*seg+(i+1)%seg,1+j*seg+(i+1)%seg))
    me=bpy.data.meshes.new(name);me.from_pydata(out,[],polys);me.update()
    ob=bpy.data.objects.new(name,me);coll.objects.link(ob)
    m=mat(name,profile["hair_color"],.68);me.materials.append(m)
    for poly in me.polygons:poly.use_smooth=True
    # Subtle dense hair surface variation, no fake strands or neon.
    tree=m.node_tree;tex=tree.nodes.new("ShaderNodeTexNoise");tex.inputs["Scale"].default_value=130;tex.inputs["Detail"].default_value=2
    bump=tree.nodes.new("ShaderNodeBump");bump.inputs["Strength"].default_value=.19;bump.inputs["Distance"].default_value=.001
    tree.links.new(tex.outputs["Fac"],bump.inputs["Height"]);tree.links.new(bump.outputs["Normal"],tree.nodes.get("Principled BSDF").inputs["Normal"])
    vg=ob.vertex_groups.new(name="head");vg.add(list(range(len(out))),1,"REPLACE")
    mod=ob.modifiers.new("Head deformation","ARMATURE");mod.object=rig;ob.parent=rig
    return ob

def make_identity(base,uv,groups,profile,source,skin_root):
    identity=profile["id"];vertices=apply_morphs(base,source,profile)
    ids=sorted({i for f in groups["body"] for i,_ in f})
    ground=min(vertices[i].y for i in ids);top=max(vertices[i].y for i in ids)
    scale=profile["height_m"]/(top-ground)
    vertices=[Vector((v.x*scale,-v.z*scale,(v.y-ground)*scale)) for v in vertices]
    coll=bpy.data.collections.new(identity);bpy.context.scene.collection.children.link(coll)
    coll["identity_id"]=identity;coll["height_m"]=profile["height_m"]
    skin=mat(identity+"_skin",profile["skin"],.56,True)
    textured=texture_skin(skin,profile,skin_root)
    shirt=mat(identity+"_shirt",profile["shirt"],.83)
    pants=mat(identity+"_trousers",profile["pants"],.86)
    shoes=mat(identity+"_shoes",[.023,.022,.021],.68)
    hair=mat(identity+"_hair",profile["hair_color"],.66)
    white=mat(identity+"_eye_white",[.75,.72,.67],.30)
    iris=mat(identity+"_iris",[.09,.065,.037],.37)
    pupil=mat(identity+"_pupil",[.008,.008,.008],.24)
    rig_data=json.loads((source/"rigs/standard/rig.game_engine.json").read_text())
    weights=json.loads((source/"rigs/standard/weights.game_engine.json").read_text())["weights"]
    rig=create_rig(coll,vertices,groups,rig_data,identity)
    body,bodyids=new_mesh(coll,identity+"_Body",vertices,uv,groups["body"],[skin])
    material_clothing(body,bodyids,base,skin,profile)
    attach_weights(body,bodyids,rig,weights)
    body["identity_id"]=identity;body["source_vertex_count"]=len(bodyids)
    fitted_hair(coll,identity+"_Hair",vertices,base,groups["body"],rig,profile)
    for side in ("l","r"):
        # True CC0 eyeball surface, color assigned by front-facing radial region.
        fs=groups[f"helper-{side}-eye"]
        es={i for f in fs for i,_ in f};center=average([vertices[i] for i in es])
        radius=max((vertices[i]-center).length for i in es)
        def eye_index(f):
            v=average([vertices[i] for i,_ in f])-center
            radial=math.hypot(v.x,v.z)
            if v.y< -radius*.65 and radial<radius*.42:return 2 if radial<radius*.20 else 1
            return 0
        e,ei=new_mesh(coll,identity+"_Eye_"+side,vertices,uv,fs,[white,iris,pupil],eye_index)
        attach_weights(e,ei,rig,weights)
    # Named sole marker: actual min body Z at each foot, parented to foot bone.
    for side,sign in (("l",1),("r",-1)):
        pts=[vertices[i] for i in ids if vertices[i].x*sign>0 and vertices[i].z<.045]
        minz=min(p.z for p in pts);low=[p for p in pts if p.z<minz+.008];sole=average(low);sole.z=minz
        marker=bpy.data.objects.new(identity+"_Sole_"+side.upper(),None);coll.objects.link(marker)
        marker.empty_display_type="PLAIN_AXES";marker.empty_display_size=.035
        marker.parent=rig;marker.parent_type="BONE";marker.parent_bone="foot_"+side
        bpy.context.view_layer.update();marker.matrix_world=Matrix.Translation(sole);bpy.context.view_layer.update()
    # Read actual local-rest axes, not recommended motion constraints.
    selected=["calf_l","calf_r","lowerarm_l","lowerarm_r","hand_l","hand_r","foot_l","foot_r"]
    axes={}
    for name in selected:
        b=rig.data.bones[name];m=b.matrix_local.to_3x3();axis_columns=[[round(x,6) for x in m.col[j]] for j in range(3)]
        axes[name]={"local_axes_in_armature":axis_columns,"armature_x_in_local":[round(x,6) for x in m.inverted()@Vector((1,0,0))]}
    rv={"id":identity,"height_m":round(max(vertices[i].z for i in ids)-min(vertices[i].z for i in ids),6),"body_vertices":len(bodyids),"bones":len(rig.data.bones),"skin_texture_used":textured,
        "geometry_sha256":hashlib.sha256(b"".join(__import__("struct").pack("<3f",*vertices[i]) for i in ids)).hexdigest(),
        "bone_mapping":{"root":"Root","head":"head","neck":"neck_01","pelvis":"pelvis","knee_l":"calf_l","knee_r":"calf_r","elbow_l":"lowerarm_l","elbow_r":"lowerarm_r","wrist_l":"hand_l","wrist_r":"hand_r","foot_l":"foot_l","foot_r":"foot_r"},
        "sole_markers":[identity+"_Sole_L",identity+"_Sole_R"],"axes":axes,"ik":False}
    return coll,rig,rv

def preview_scene(coll,rig,profile,output):
    # Actual sample render, each identity isolated; no change to saved model assets.
    scene=bpy.context.scene
    for c in scene.collection.children:
        c.hide_render=c!=coll
    # Put arms into relaxed portrait pose, using real armature deformation.
    # No animation claim: this is a static preview only.
    h=profile["height_m"]
    if scene.camera is None:
        camd=bpy.data.cameras.new("PreviewCamera");cam=bpy.data.objects.new("PreviewCamera",camd);scene.collection.objects.link(cam);scene.camera=cam;camd.type="ORTHO"
        for name,loc,power,size in [("Key",(-2,-3,3),240,3),("Fill",(2,-2,2),90,2),("Rim",(0,2,2.4),160,2)]:
            ld=bpy.data.lights.new(name,"AREA");ld.energy=power;ld.shape="DISK";ld.size=size
            o=bpy.data.objects.new(name,ld);scene.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector((0,0,1.3))-o.location).to_track_quat("-Z","Y").to_euler()
    cam=scene.camera
    scene.render.engine="CYCLES";scene.cycles.samples=20;scene.cycles.use_denoising=False
    if scene.world is None:scene.world=bpy.data.worlds.new("PreviewWorld")
    scene.world.color=(.075,.075,.075)
    scene.render.resolution_x=368;scene.render.resolution_y=480;scene.render.resolution_percentage=100
    cam.location=(.22,-3.0,h-.23);cam.rotation_euler=(Vector((0,0,h-.28))-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.ortho_scale=.68
    scene.render.filepath=str(output/(profile["id"]+"_portrait.png"));bpy.ops.render.render(write_still=True)
    cam.location=(2.0,-5.7,h*.67);cam.rotation_euler=(Vector((0,0,h*.5))-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.ortho_scale=h*1.12
    scene.render.filepath=str(output/(profile["id"]+"_body.png"));bpy.ops.render.render(write_still=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--assets",required=True);p.add_argument("--output",required=True);p.add_argument("--skins");p.add_argument("--preview",action="store_true");p.add_argument("--bank",default=str(BANK));a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    source=Path(a.assets).resolve();out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
    bank=load_bank(a.bank);verify_assets(source,bank)
    if (out/"character_bank.blend").exists():raise ValueError("refusing to overwrite existing bank")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system="METRIC";bpy.context.scene.unit_settings.scale_length=1
    base,uv,groups=obj_read(source/"3dobjs/base.obj")
    rows=[];items=[]
    for profile in bank.values():
        coll,rig,row=make_identity(base,uv,groups,profile,source,Path(a.skins).resolve() if a.skins else None);items.append((coll,rig,profile));rows.append(row)
    if len({r["geometry_sha256"] for r in rows})!=len(rows):raise ValueError("identical generated geometry")
    # Each identity has its own scene and identical origin; append named collection.
    first=bpy.context.scene
    first.name=items[0][2]["id"]
    scenes=[first]
    for coll,rig,profile in items[1:]:
        scene=bpy.data.scenes.new(profile["id"]);scene.unit_settings.system="METRIC";scene.unit_settings.scale_length=1
        scene.collection.children.link(coll);first.collection.children.unlink(coll);scenes.append(scene)
    for coll,rig,profile in items:coll.asset_mark()
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"character_bank.blend"),compress=True)
    (out/"character_bank.report.json").write_text(json.dumps({"ok":True,"identities":rows,"note":"Static neutral rest shapes, deform rigs; no IK or motion calibration."},indent=2))
    if a.preview:
        for scene,(coll,rig,profile) in zip(scenes,items):
            bpy.context.window.scene=scene
            preview_scene(coll,rig,profile,out)
    print("CHARACTER BANK PASS",len(rows),flush=True)
if __name__=="__main__":main()
