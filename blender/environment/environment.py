"""Deterministic additive real-scale street and housing scene builder for Blender."""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

import bpy
from mathutils import Vector
if __package__:
    from .materials import PRESETS,DIRECTIONAL,FACADE,ROOFS,build_material,unit_transform
else:
    sys.path.insert(0,str(Path(__file__).parent))
    from materials import PRESETS,DIRECTIONAL,FACADE,ROOFS,build_material,unit_transform

def _keys(data,allowed,where):
    if not isinstance(data,dict): raise ValueError(f"{where} must be an object")
    extra=set(data)-set(allowed)
    if extra: raise ValueError(f"{where} unknown keys: {sorted(extra)}")

def _num(v,lo,hi,name):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:
        raise ValueError(f"{name} must be finite in [{lo}, {hi}]")
    return float(v)

def _vec(v,lo,hi,name):
    if not isinstance(v,list) or len(v)!=3: raise ValueError(f"{name} must be [x,y,z]")
    return tuple(_num(x,lo,hi,name) for x in v)

def _name(v,name):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,15}",v): raise ValueError(f"invalid {name}: {v!r}")
    return v

def _rotate(x,y,t):
    c,s=math.cos(t),math.sin(t)
    return (c*x-s*y,s*x+c*y)

def _footprint(h,pad=.5):
    x,y,_=h["location"];t=h["angle"];a,b=h["width"]*.5+pad,h["depth"]*.5+pad
    return [(x+u,y+v) for u,v in (_rotate(i,j,t) for i,j in [(-a,-b),(a,-b),(a,b),(-a,b)])]

def _intersects(a,b):
    # Separating-axis test including arbitrary house orientation.
    for p in (a,b):
        for i in range(len(p)):
            x,y=p[i];u,v=p[(i+1)%len(p)];axis=(-(v-y),u-x)
            q=[x*axis[0]+y*axis[1] for x,y in a];r=[x*axis[0]+y*axis[1] for x,y in b]
            if max(q)<=min(r)+1e-8 or max(r)<=min(q)+1e-8: return False
    return True

def validate_config(raw):
    """Fail closed before creating or modifying datablocks. Return normalized data."""
    _keys(raw,{"schema","namespace","seed","road","houses","assign_materials","lighting","camera"},"environment")
    if type(raw.get("schema")) is not int or raw["schema"]!=1: raise ValueError("schema must be 1")
    ns=_name(raw.get("namespace","ENV"),"namespace")
    seed=raw.get("seed",1)
    if type(seed) is not int or not 0<=seed<=2**31-1:raise ValueError("seed must be an integer in [0,2^31-1]")
    norm={"schema":1,"namespace":ns,"seed":seed,"road":None,"houses":[],"assign_materials":[],
          "lighting":raw.get("lighting","none"),"camera":None}
    scene=bpy.context.scene
    factor=scene.unit_settings.scale_length
    _num(factor,.001,1000,"scene metre scale")
    if norm["lighting"] not in ("none","dusk","overcast"):raise ValueError("lighting must be none, dusk or overcast")
    if "road" in raw:
        r=raw["road"];_keys(r,{"length","width","sidewalk","markings","streetlights"},"road")
        marks=r.get("markings",True);lamps=r.get("streetlights",False)
        if type(marks) is not bool or type(lamps) is not bool:raise ValueError("markings/streetlights must be booleans")
        norm["road"]={"length":_num(r.get("length",50),12,250,"road length"),"width":_num(r.get("width",6.4),3.2,12,"road width"),"sidewalk":_num(r.get("sidewalk",1.65),.9,3,"sidewalk"),"markings":marks,"streetlights":lamps}
    hlist=raw.get("houses",[])
    if not isinstance(hlist,list) or len(hlist)>30:raise ValueError("houses must be list of at most 30 entries")
    seen=set()
    for i, h in enumerate(hlist):
        _keys(h,{"id","location","width","depth","floors","floor_height","facing_deg","facade","roof","roof_style","window_lit_fraction"},f"house {i}")
        ident=_name(h.get("id"),"house id")
        if ident in seen:raise ValueError(f"duplicate house id: {ident}")
        seen.add(ident)
        floors=h.get("floors",2)
        if type(floors) is not int or not 1<=floors<=4:raise ValueError("floors must be integer 1..4")
        fac=h.get("facade","brick_red");roof=h.get("roof","roof_tile")
        if not isinstance(fac,str) or not isinstance(roof,str) or fac not in FACADE or roof not in ROOFS:raise ValueError(f"invalid house facade or roof: {ident}")
        style=h.get("roof_style","gable")
        if style not in ("gable","flat"):raise ValueError("roof_style must be gable or flat")
        d={"id":ident,"location":_vec(h.get("location"),-10000,10000,"house location"),"width":_num(h.get("width",8),4.8,20,"house width"),"depth":_num(h.get("depth",7),4,16,"house depth"),"floors":floors,"floor_height":_num(h.get("floor_height",2.75),2.6,3.8,"floor height"),"angle":math.radians(_num(h.get("facing_deg",0),-360,360,"facing degrees")),"facade":fac,"roof":roof,"roof_style":style,"window_lit_fraction":_num(h.get("window_lit_fraction",.2),0,1,"window lit fraction")}
        for other in norm["houses"]:
            if _intersects(_footprint(d),_footprint(other)):raise ValueError(f"overlapping house footprints: {ident} and {other['id']}")
        if norm["road"]:
            road=norm["road"];L=road["length"]*.5;W=road["width"]*.5+road["sidewalk"]
            if _intersects(_footprint(d),[(-L,-W),(L,-W),(L,W),(-L,W)]):
                raise ValueError(f"house {ident} intersects road/sidewalk")
        norm["houses"].append(d)
    assigns=raw.get("assign_materials",[])
    if not isinstance(assigns,list) or len(assigns)>400:raise ValueError("assign_materials must be a list of at most 400 entries")
    assigned=set()
    bpy.context.view_layer.update()
    for a in assigns:
        _keys(a,{"object","preset"},"material assignment")
        target=a.get("object");preset=a.get("preset")
        if not isinstance(target,str) or not target or target in assigned:raise ValueError("invalid or duplicate material target")
        assigned.add(target)
        obj=bpy.data.objects.get(target)
        if obj is None or obj.type!="MESH" or scene.objects.get(target)!=obj:raise ValueError(f"mesh target not found in current scene: {target!r}")
        if not isinstance(preset,str) or preset not in PRESETS:raise ValueError(f"unknown material preset: {preset!r}")
        # Blender 4.0 has no ID.is_editable; linked object/mesh IDs are still rejected.
        if obj.library or obj.data.library or not getattr(obj.data,"is_editable",True):raise ValueError(f"cannot edit linked mesh target: {target!r}")
        if preset in DIRECTIONAL and not unit_transform(obj):raise ValueError(f"directional material needs applied unit world scale: {target!r}")
        norm["assign_materials"].append({"object":target,"preset":preset})
    if "camera" in raw:
        c=raw["camera"];_keys(c,{"position","target","lens_mm"},"camera")
        pos=_vec(c.get("position"),-10000,10000,"camera position")
        target=_vec(c.get("target"),-10000,10000,"camera target")
        if math.dist(pos,target)<.001:raise ValueError("camera target equals position")
        norm["camera"]={"position":pos,"target":target,"lens":_num(c.get("lens_mm",38),15,85,"lens")}
    if not (norm["houses"] or norm["road"] or norm["assign_materials"] or norm["camera"] or norm["lighting"]!="none"):
        raise ValueError("empty environment request")
    if bpy.data.collections.get(ns):raise ValueError(f"collection already exists: {ns!r}; use a fresh namespace")
    # Reject incompatible pre-existing material names even if not all will be used.
    for preset in PRESETS:
        m=bpy.data.materials.get(f"{ns}_{preset}_m{factor:g}")
        if m and (m.get("env_version")!=1 or m.get("env_preset")!=preset or m.get("metres_per_unit")!=factor):
            raise ValueError(f"incompatible material namespace: {m.name}")
    return norm

class Builder:
    def __init__(self,norm):
        self.c=norm;self.scene=bpy.context.scene;self.u=self.scene.unit_settings.scale_length;self.ns=norm["namespace"]
        self.root=bpy.data.collections.new(self.ns);self.scene.collection.children.link(self.root)
        self.rng=random.Random(norm["seed"]);self.count=0;self.mats={};self.house_reports=[]
    def mat(self,p):
        if p not in self.mats:self.mats[p]=build_material(p,self.u,namespace=self.ns)
        return self.mats[p]
    def subgroup(self,name):
        c=bpy.data.collections.new(f"{self.ns}:{name}");self.root.children.link(c);return c
    def mesh(self,collection,name,vertices,faces,origin=(0,0,0),yaw=0,pitch=0,mat="concrete"):
        """Vertices and origin in metres; unit object scale and physical local axes."""
        n=f"{self.ns}:{name}"
        me=bpy.data.meshes.new(n);me.from_pydata([tuple(v/self.u for v in x) for x in vertices],[],faces);me.update()
        ob=bpy.data.objects.new(n,me);collection.objects.link(ob)
        ob.location=tuple(v/self.u for v in origin);ob.rotation_euler=(pitch,0,yaw)
        ob.data.materials.append(self.mat(mat));ob["env_role"]=name.split(":")[-1].split("_")[0];self.count+=1
        return ob
    def box(self,col,name,origin,bounds,*,yaw=0,pitch=0,mat="concrete",bevel=0):
        x0,x1,y0,y1,z0,z1=bounds
        verts=[(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
        ob=self.mesh(col,name,verts,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],origin,yaw,pitch,mat)
        if bevel:
            mod=ob.modifiers.new("Millimetre edge bevel","BEVEL")
            mod.width=min(bevel,(x1-x0)*.24,(y1-y0)*.24,(z1-z0)*.24)/self.u
            mod.segments=2
        return ob
    def centre_box(self,col,name,center,size,*,yaw=0,pitch=0,mat="concrete",bevel=0):
        w,d,h=size
        return self.box(col,name,center,(-w/2,w/2,-d/2,d/2,-h/2,h/2),yaw=yaw,pitch=pitch,mat=mat,bevel=bevel)
    def house(self,h):
        col=self.subgroup(h["id"]);hh=h["floor_height"];w,d=h["width"],h["depth"]
        height=h["floors"]*hh;angle=h["angle"];ox,oy,oz=h["location"]
        n=h["id"];fac=h["facade"];roof=h["roof"]
        def world(x,y,z):
            a,b=_rotate(x,y,angle)
            return ox+a,oy+b,oz+z
        base=self.centre_box(col,n+":foundation",world(0,0,.11),(w+.12,d+.12,.22),yaw=angle,mat="stone",bevel=.025)
        self.centre_box(col,n+":slab",world(0,0,.21),(w-.2,d-.2,.13),yaw=angle,mat="concrete")
        # Each wall has one shared local origin for uninterrupted brick coordinates.
        # Front local -Y faces street; side walls rotate their local X to follow wall length.
        anchors=[("front",0,-d/2,w,0),("right",w/2,0,d,math.pi/2),("back",0,d/2,w,math.pi),("left",-w/2,0,d,-math.pi/2)]
        openings_total=0;windows_total=0;door_total=0
        for side,x,y,L,yaw in anchors:
            origin=world(x,y,0);Y=angle+yaw;th=.24
            prefix=n+":"+side
            rows=[];door=side=="front"
            # One opening bay for every ~2.3 m. Windows vary slightly by house type;
            # exact rectangles drive geometry, not flat stickers on a wall.
            bays=max(2,min(6,round(L/2.5)));spacing=L/(bays+.3)
            centers=[(i-(bays-1)/2)*spacing for i in range(bays)]
            door_idx=(0 if bays==2 else 1) if door else -1
            winw=min(1.37,spacing*.57)
            for floor in range(h["floors"]):
                for i,cx in enumerate(centers):
                    if floor==0 and i==door_idx:
                        rows.append((cx-.47,cx+.47,.22,2.38,"door"))
                    else:
                        sill=.93+floor*hh;top=sill+min(1.32,hh-1.17)
                        rows.append((cx-winw/2,cx+winw/2,sill,top,"window"))
            openings_total+=len(rows)
            # Tile the wall in horizontal slices, skipping opening intervals.
            # All front/side sections are real thick mesh; no overlap with opening interior.
            cuts=sorted({.22,height,*[z for row in rows for z in row[2:4]]})
            idx=0
            for z0,z1 in zip(cuts,cuts[1:]):
                mids=(z0+z1)/2; holes=sorted((x0,x1) for x0,x1,zlo,zhi,_ in rows if zlo<mids<zhi)
                start=-L/2
                for a,b in holes+[(L/2,L/2)]:
                    if a-start>.002:
                        self.box(col,f"{prefix}:wall_{idx}",origin,(start,a,-th/2,th/2,z0,z1),yaw=Y,mat=fac,bevel=.004)
                        idx+=1
                    start=b
            for j,(a,b,z0,z1,kind) in enumerate(rows):
                tag=f"{prefix}:{kind}_{j}"
                if kind=="door":
                    door_total+=1
                    self.box(col,tag,origin,(a+.055,b-.055,-.068,.016,z0+.01,z1-.065),yaw=Y,mat="wood",bevel=.009)
                    # Recessed lower panel and handle.
                    self.box(col,tag+"_panel",origin,(a+.15,b-.15,-.09,-.068,z0+.16,z0+.85),yaw=Y,mat="wood",bevel=.007)
                    self.box(col,tag+"_handle",origin,(b-.22,b-.12,-.115,-.07,z0+1.00,z0+1.035),yaw=Y,mat="metal",bevel=.006)
                    self.box(col,tag+"_step",origin,(a-.16,b+.16,-.63,-.12,0,.16),yaw=Y,mat="stone",bevel=.014)
                else:
                    windows_total+=1; glass="window_warm" if self.rng.random()<h["window_lit_fraction"] else "window_dark"
                    self.box(col,tag+"_pane",origin,(a+.048,b-.048,-.035,.007,z0+.048,z1-.048),yaw=Y,mat=glass)
                    self.box(col,tag+"_mullion",origin,((a+b)/2-.022,(a+b)/2+.022,-.102,-.015,z0,z1),yaw=Y,mat="painted_metal",bevel=.006)
                    self.box(col,tag+"_sill",origin,(a-.07,b+.07,-.24,-.03,z0-.065,z0),yaw=Y,mat="stone",bevel=.007)
                # Recessed metal jambs: front outer edge a few cm beyond wall, not a thick sticker.
                k=.05
                for num,(xa,xb,za,zb) in enumerate([(a,a+k,z0,z1),(b-k,b,z0,z1),(a+k,b-k,z1-k,z1)]+([(a+k,b-k,z0,z0+k)] if kind=="window" else [])):
                    self.box(col,tag+f"_frame{num}",origin,(xa,xb,-.128,-.013,za,zb),yaw=Y,mat="painted_metal",bevel=.004)
        self.centre_box(col,n+":eaves",world(0,0,height-.03),(w+.22,d+.22,.15),yaw=angle,mat="stone",bevel=.014)
        if h["roof_style"]=="gable":
            theta=math.radians(26+5*self.rng.random());half=d/2+.32;rise=math.tan(theta)*d/2
            # Gabled side-wall ends at the original wall plane.
            for side,x,yaw in [("right",w/2,math.pi/2),("left",-w/2,-math.pi/2)]:
                # Triangular prism with local X/Z masonry coordinates.
                t=.12;L=d/2
                verts=[(-L,-t,height),(L,-t,height),(0,-t,height+rise),(-L,t,height),(L,t,height),(0,t,height+rise)]
                self.mesh(col,n+":"+side+":gable",verts,[(2,1,0),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5)],world(x,0,0),angle+yaw,0,fac)
            for j,sign in enumerate((-1,1)):
                ctr=world(0,sign*half/2,height+rise-math.tan(theta)*half/2+.05)
                self.centre_box(col,n+f":roof_slope_{j}",ctr,(w+.64,half/math.cos(theta),.15),yaw=angle,pitch=-sign*theta,mat=roof,bevel=.009)
            self.centre_box(col,n+":roof_ridge",world(0,0,height+rise+.12),(w+.65,.18,.17),yaw=angle,mat=roof,bevel=.02)
        else:
            self.centre_box(col,n+":flat_roof",world(0,0,height+.05),(w+.22,d+.22,.17),yaw=angle,mat=roof,bevel=.017)
            for j,y in enumerate((-d/2,d/2)):
                self.centre_box(col,n+f":parapet_long_{j}",world(0,y,height+.27),(w+.20,.17,.4),yaw=angle,mat=fac,bevel=.012)
            for j,x in enumerate((-w/2,w/2)):
                self.centre_box(col,n+f":parapet_short_{j}",world(x,0,height+.27),(.17,d-.17,.4),yaw=angle,mat=fac,bevel=.012)
        # Downpipes, foundation and porch are distinct physical objects.
        self.centre_box(col,n+":downspout",world(w/2-.23,-d/2-.145,height/2),(.065,.065,height-.28),yaw=angle,mat="metal",bevel=.02)
        self.house_reports.append({"id":n,"facade":fac,"roof":roof,"floors":h["floors"],"width_m":w,"depth_m":d,"wall_height_m":height,"windows":windows_total,"doors":door_total})
    def road(self,r):
        col=self.subgroup("Street");L,W,S=r["length"],r["width"],r["sidewalk"]
        self.centre_box(col,"terrain_base",(0,0,-.31),(L+110,W+S*2+110,.42),mat="ground")
        self.centre_box(col,"road_asphalt",(0,0,-.055),(L,W,.11),mat="asphalt",bevel=.008)
        for side,sign in enumerate((-1,1)):
            self.centre_box(col,f"sidewalk_{side}",(0,sign*(W/2+S/2),.048),(L,S,.096),mat="concrete",bevel=.012)
            self.centre_box(col,f"curb_{side}",(0,sign*(W/2+.085),.085),(L,.17,.17),mat="stone",bevel=.025)
            for i in range(max(1,int(L/1.35))):
                x=-L/2+(i+.5)*1.35
                self.centre_box(col,f"sidewalk_joint_{side}_{i}",(x,sign*(W/2+S/2),.096),(0.007,S-.15,.003),mat="stone")
            # Ground extends behind houses; physical slab stops under pavements for clean contact.
            self.centre_box(col,f"verge_{side}",(0,sign*(W/2+S+9),-.045),(L,18,.09),mat="ground")
            if r["streetlights"]:
                count=max(1,int(L/14))
                for i in range(count):
                    x=-L/2+(i+.5)*L/count;y=sign*(W/2+S-.3)
                    self.centre_box(col,f"lamp_base_{side}_{i}",(x,y,.18),(.22,.22,.36),mat="concrete",bevel=.025)
                    self.centre_box(col,f"lamp_pole_{side}_{i}",(x,y,1.95),(.082,.082,3.7),mat="painted_metal",bevel=.029)
                    self.centre_box(col,f"lamp_arm_{side}_{i}",(x,y-sign*.36,3.79),(.065,.77,.07),mat="painted_metal",bevel=.025)
                    self.centre_box(col,f"lamp_head_{side}_{i}",(x,y-sign*.72,3.75),(.34,.18,.09),mat="metal",bevel=.024)
                    if self.c["lighting"]=="dusk":
                        self.light(col,f"lamp_light_{side}_{i}","AREA",(x,y-sign*.72,3.69),(x,y-sign*.78,0),42,(1,.79,.53),.24)
        if r["markings"] and W>=5:
            for i in range(int(L/7)):
                self.centre_box(col,f"road_mark_{i}",(-L/2+(i+.5)*7,0,.004),(2.8,.12,.008),mat="road_paint")
    def light(self,col,name,kind,pos,target,energy,color,size=1):
        d=bpy.data.lights.new(f"{self.ns}:{name}",kind);d.energy=energy;d.color=color
        if kind=="AREA":d.shape="DISK";d.size=size/self.u
        elif kind=="SUN": d.angle=math.radians(size)
        ob=bpy.data.objects.new(d.name,d);col.objects.link(ob);ob.location=tuple(v/self.u for v in pos)
        ob.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat("-Z","Y").to_euler()
        self.count+=1
    def lighting(self,mode):
        if mode=="none":return
        col=self.subgroup("Lighting")
        world=bpy.data.worlds.new(f"{self.ns}:World");world.use_nodes=True
        bg=world.node_tree.nodes.get("Background")
        if mode=="overcast":
            bg.inputs["Color"].default_value=(.47,.56,.66,1);bg.inputs["Strength"].default_value=.36
            self.light(col,"soft_sun","SUN",(-35,-60,80),(0,0,0),1.2,(.91,.94,1),30)
        else:
            bg.inputs["Color"].default_value=(.28,.35,.52,1);bg.inputs["Strength"].default_value=.24
            self.light(col,"low_sky_key","SUN",(-45,-65,36),(0,0,0),.7,(1,.82,.65),20)
            # broad cool fill, not colored emissive strips/neon
            # Sun directions supply far-field fill, robust without HDRI downloads.
            self.light(col,"sky_fill","SUN",(40,25,48),(0,0,0),.23,(.68,.78,1),55)
        self.scene.world=world
    def camera(self,c):
        if not c:return
        data=bpy.data.cameras.new(f"{self.ns}:Camera");data.lens=c["lens"];data.clip_end=350/self.u
        ob=bpy.data.objects.new(data.name,data);self.root.objects.link(ob)
        ob.location=tuple(v/self.u for v in c["position"])
        ob.rotation_euler=(Vector(c["target"])-Vector(c["position"])).to_track_quat("-Z","Y").to_euler()
        self.scene.camera=ob;self.count+=1
    def run(self):
        if self.c["road"]:self.road(self.c["road"])
        for h in self.c["houses"]:self.house(h)
        for a in self.c["assign_materials"]:
            ob=bpy.data.objects[a["object"]]
            # Do not change material assignments on other objects sharing this mesh datablock.
            if ob.data.users>1:ob.data=ob.data.copy()
            ob.data.materials.clear();ob.data.materials.append(self.mat(a["preset"]))
            for p in ob.data.polygons:p.material_index=0
        self.lighting(self.c["lighting"]);self.camera(self.c["camera"])
        bpy.context.view_layer.update()
        return {"ok":True,"schema":1,"namespace":self.ns,"seed":self.c["seed"],"metres_per_unit":self.u,
                "generated_objects":self.count,"houses":self.house_reports,"material_presets":sorted(self.mats),
                "assigned_objects":self.c["assign_materials"],"lighting":self.c["lighting"],
                "camera":self.scene.camera.name if self.c["camera"] else None,
                "notes":["Original procedural textures; no external files or license dependencies.",
                         "Opaque exterior window proxy; not furnished interiors.",
                         "Manual artistic review required; no automatic collision clearance or photorealism guarantee."]}

def build_environment(config):
    return Builder(validate_config(config)).run()
