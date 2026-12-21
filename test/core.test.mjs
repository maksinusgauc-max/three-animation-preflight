import test from 'node:test';
import assert from 'node:assert/strict';
import {Scene, Mesh, BoxGeometry, Group, SphereGeometry, InstancedMesh, BufferGeometry, Float32BufferAttribute, Uint16BufferAttribute, Bone, Skeleton, SkinnedMesh} from 'three';
import {scanAnimation} from '../src/index.mjs';

function fixture() {
  const scene = new Scene();
  const actor = new Mesh(new BoxGeometry(.5,.5,.5));
  const wall = new Mesh(new BoxGeometry(.4, 2, 2));
  scene.add(actor,wall);
  return {scene, actor, wall, actors:[{name:'actor',object:actor}], colliders:[{name:'wall',object:wall}], duration:1, fps:4};
}
test('catches wall and moving collider transforms, allows clear path', () => {
  let c=fixture();
  const sample=t=>{c.actor.position.x=2*t-1;};
  let r=scanAnimation({...c,sample});
  assert.deepEqual(r.hits.map(h=>[h.frame,h.time,h.actor,h.collider]),[[2,.5,'actor','wall']]);
  assert.equal(r.ok,false);
  assert.equal(r.framesChecked,5);
  c.wall.rotation.set(0,Math.PI/4,0);
  r=scanAnimation({...c,sample:t=>{sample(t);c.wall.position.y=5;}});
  assert.equal(r.ok,true);
});
test('collider hierarchy transforms, containment, and tolerance', () => {
  const c=fixture();
  const group=new Group();
  group.position.x=10;
  group.add(c.wall,c.actor);
  group.rotation.y=.9;
  c.wall.scale.set(1.5,1,1);
  c.scene.add(group);
  const sample = ()=>{c.actor.position.x=.54;};
  assert.equal(scanAnimation({...c,sample,tolerance:0}).ok,false);
  assert.equal(scanAnimation({...c,sample,tolerance:.01}).ok,true);
  assert.equal(scanAnimation({...c,sample:()=>{c.actor.position.x=0;}}).ok,false);
});
test('checks fractional terminal instant once; capped hits still scans all frames', () => {
  const c=fixture(), times=[];
  const r=scanAnimation({...c,duration:.6,maxHits:1,sample:(t,i)=>{times.push([t,i]);}});
  assert.deepEqual(times,[[0,0],[.25,1],[.5,2],[.6,3]]);
  assert.equal(r.framesChecked,4);
  assert.equal(r.hits.length,1);
  assert.equal(r.truncated,true);
  assert.equal(scanAnimation({...c,duration:0,sample(){}}).framesChecked,1);
});
test('reads currently deformed vertex data and morph targets', () => {
  const c=fixture(), g=new BufferGeometry();
  g.setAttribute('position',new Float32BufferAttribute([2,0,0,2,1,0,2,0,1],3));
  g.morphAttributes.position = [new Float32BufferAttribute([0,0,0,0,1,0,0,0,1],3)];
  c.actor.geometry=g;
  c.actor.updateMorphTargets();
  const r=scanAnimation({...c,sample(t){c.actor.morphTargetInfluences[0]=t;}});
  assert.deepEqual(r.hits.map(h=>h.time),[1]);
  g.morphAttributes.position=[];
  const p=g.getAttribute('position');
  const manual=scanAnimation({...c,sample(t){for(let i=0;i<3;i++)p.setX(i,2*(1-t));}});
  assert.deepEqual(manual.hits.map(h=>h.time),[1]);
});
test('samples skinned vertices after animated bone transforms', () => {
  const c=fixture(), g=new BufferGeometry();
  g.setAttribute('position',new Float32BufferAttribute([2,0,0,2,1,0,2,0,1],3));
  g.setAttribute('skinIndex',new Uint16BufferAttribute(new Array(12).fill(0),4));
  g.setAttribute('skinWeight',new Float32BufferAttribute([1,0,0,0,1,0,0,0,1,0,0,0],4));
  const mesh=new SkinnedMesh(g), bone=new Bone();
  mesh.add(bone);c.scene.add(mesh);
  mesh.bind(new Skeleton([bone]));
  const result=scanAnimation({...c,actors:[{name:'skinned',object:mesh}],sample(t){bone.position.x=-2*t;}});
  assert.deepEqual(result.hits.map(h=>h.time),[1]);
});
test('does not silently accept unsupported, invisible, or invalid inputs', () => {
  const c=fixture(), sample=()=>{};
  assert.throws(()=>scanAnimation({...c,sample,fps:0}),/fps/);
  assert.throws(()=>scanAnimation({...c,sample,actors:[]}),/actors/);
  const ball=new Mesh(new SphereGeometry()), instance=new InstancedMesh(new BoxGeometry(),undefined,1);
  c.scene.add(ball,instance);
  assert.throws(()=>scanAnimation({...c,sample,colliders:[{name:'ball',object:ball}]}),/BoxGeometry/);
  assert.throws(()=>scanAnimation({...c,sample,actors:[{name:'instance',object:instance}]}),/InstancedMesh/);
  assert.throws(()=>scanAnimation({...c,sample:async()=>{}}),/synchronous/);
  c.actor.visible=false;
  assert.equal(scanAnimation({...c,sample}).ok,true);
});
