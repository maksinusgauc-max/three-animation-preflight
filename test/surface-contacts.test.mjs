import test from 'node:test';
import assert from 'node:assert/strict';
import { Bone, Float32BufferAttribute, Mesh, PlaneGeometry, Scene, Skeleton, SkinnedMesh, Uint16BufferAttribute, Vector3 } from 'three';
import { measureSurfaceContact, suggestSurfaceContact, scanAnimation } from '../src/index.mjs';

const measure=(surface,z)=>measureSurfaceContact(surface,new Vector3(0,0,z),{radius:.025,contactMax:.005});
test('touching, floating and penetrating are distinct, even with a probe radius',()=>{
 const surface=new Mesh(new PlaneGeometry(2,2));
 assert.equal(measure(surface,.025).state,'contact');
 assert.equal(measure(surface,.030).state,'contact');
 assert.equal(measure(surface,.050).state,'floating');
 assert.equal(measure(surface,.018).state,'penetrating');
 assert.equal(measure(surface,-.04).state,'penetrating');
});
test('measures posed skin, object transforms and morph vertices',()=>{
 const geometry=new PlaneGeometry(2,2);
 geometry.setAttribute('skinIndex',new Uint16BufferAttribute(new Uint16Array(16),4));
 geometry.setAttribute('skinWeight',new Float32BufferAttribute([1,0,0,0,1,0,0,0,1,0,0,0,1,0,0,0],4));
 const delta=new Float32BufferAttribute([0,0,.2,0,0,.2,0,0,.2,0,0,.2],3);
 geometry.morphAttributes.position=[delta]; geometry.morphTargetsRelative=true;
 const mesh=new SkinnedMesh(geometry);
 const bone=new Bone(); mesh.add(bone); mesh.bind(new Skeleton([bone]));
 mesh.position.z=.3; bone.position.z=.4; mesh.morphTargetInfluences[0]=.5;
 const m=measure(mesh,.825);
 assert.equal(m.state,'contact'); assert.ok(Math.abs(m.point.z-.8)<1e-6);
});
test('bounded correction does not call unreachable or smoothed poses contacts',()=>{
 const surface=new Mesh(new PlaneGeometry(2,2));
 const options={radius:.025,contactMax:.005,targetGap:.002,maxCorrection:.08};
 const p=new Vector3(0,0,.015);
 const solved=suggestSurfaceContact(surface,p,options);
 assert.equal(solved.after.state,'contact'); assert.equal(solved.before.state,'penetrating');
 assert.ok(Math.abs(solved.offset.z-.012)<1e-8); assert.equal(p.z,.015);
 const capped=suggestSurfaceContact(surface,new Vector3(0,0,.2),options);
 assert.equal(capped.after.state,'floating'); assert.equal(capped.reached,false);
 assert.ok(Math.abs(capped.offset.length()-.08)<1e-8);
 const gradual=suggestSurfaceContact(surface,p,{...options,previousOffset:new Vector3(),maxOffsetChange:.001});
 assert.equal(gradual.after.state,'penetrating');
 assert.ok(Math.abs(gradual.offset.length()-.001)<1e-8);
 const incoherent=suggestSurfaceContact(surface,p,{...options,previousOffset:new Vector3(0,0,1),maxOffsetChange:.01});
 assert.equal(incoherent.after.state,'floating'); assert.equal(incoherent.limitsConflict,true);
 assert.ok(incoherent.offset.length()<=options.maxCorrection+1e-8);
});
test('scene scan emits failures but never moves the declared contact probe',()=>{
 const scene=new Scene(), panel=new Mesh(new PlaneGeometry(4,4)), hand=new Mesh(new PlaneGeometry(.1,.1));
 scene.add(panel,hand);
 const report=scanAnimation({scene,duration:2,fps:1,
   sample(t){hand.position.z=[.02,.03,.08][t];},
   surfaceContacts:[{name:'Palm',probe:hand,surface:panel,radius:.03,contactMax:.005}]});
 assert.equal(report.ok,false); assert.equal(report.framesChecked,3);
 assert.deepEqual(report.hits.map(h=>[h.type,h.frame,h.state]),[['surface-contact',0,'penetrating'],['surface-contact',2,'floating']]);
 assert.equal(hand.position.z,.08);
});
test('a point coplanar but far past an edge is not a contact',()=>{
 const surface=new Mesh(new PlaneGeometry(2,2));
 assert.equal(measureSurfaceContact(surface,new Vector3(3,0,0)).state,'floating');
});
test('faces with inconsistent orientation fail closed when nearest face signs conflict',()=>{
 const g=new PlaneGeometry(2,2);
 const ind=g.index.array; [ind[4],ind[5]]=[ind[5],ind[4]];
 assert.equal(measureSurfaceContact(new Mesh(g),new Vector3(0,0,.05)).state,'ambiguous');
});
test('named probes require coverage independently and can target specific pose windows',()=>{
 const scene=new Scene(),surface=new Mesh(new PlaneGeometry(2,2));
 const palm=new Mesh(),finger=new Mesh(); scene.add(surface,palm,finger);
 const report=scanAnimation({scene,duration:1,fps:2,sample(t){
   surface.position.z=t;
   palm.position.z=t+.02;
   finger.position.z=t+.08;
 },surfaceContacts:[
   { name:'Palm', probe:palm,surface,radius:.02 },
   { name:'Grip finger',probe:finger,surface,radius:.02,active:t=>t===.5 },
 ]});
 assert.equal(report.framesChecked,3);
 assert.deepEqual(report.hits.map(h=>[h.actor,h.time,h.state]),[['Grip finger',.5,'floating']]);
});
