import test from 'node:test';
import assert from 'node:assert/strict';
import { BoxGeometry, Group, Mesh, Scene } from 'three';
import { scanAnimation } from '../src/index.mjs';

function setup() {
  const scene = new Scene();
  const a=new Group(),b=new Group();
  const hand=new Mesh(new BoxGeometry(.1,.1,.1)), chest=new Mesh(new BoxGeometry(.5,.6,.3));
  hand.name='Glove';chest.name='Torso';a.add(hand);b.add(chest);scene.add(a,b);
  return {scene,actors:[{name:'Courier',object:a},{name:'Guard',object:b}],hand,chest};
}
test('flags two actor parts and gives names, time and conservative distance',()=>{
 const {hand,chest,...config}=setup();
 const r=scanAnimation({...config,actorPairs:true,duration:1,fps:12,sample:t=>{hand.position.x=t-.5;chest.position.x=.2;}});
 assert.equal(r.ok,false);assert.equal(r.hits[0].actor,'Courier');assert.equal(r.hits[0].otherActor,'Guard');
 assert.deepEqual(r.hits[0].parts,['Glove','Torso']);assert.equal(r.hits[0].type,'actor-pair');
});
test('substeps catch an overlap that happens strictly between rendered frames',()=>{
 const {hand,chest,...config}=setup();
 const opts={...config,actorPairs:true,duration:1/24,fps:24,sample:t=>{hand.position.x=Math.abs(t-1/48)<.001?0:2;chest.position.x=0;}};
 assert.equal(scanAnimation(opts).ok,true);
 const r=scanAnimation({...opts,substeps:4});
 assert.equal(r.hits.length,1);assert.equal(r.hits[0].frame,.5);assert.equal(r.framesChecked,5);
});
test('per-mesh bounds ignore invisible parts and allow close but separated actors',()=>{
 const {hand,chest,...config}=setup();
 const opts={...config,actorPairs:true,duration:0,sample(){}};
 hand.position.set(.35,0,0);
 assert.equal(scanAnimation(opts).ok,true);
 hand.position.set(.308,0,0);
 assert.equal(scanAnimation(opts).ok,false);
 assert.equal(scanAnimation({...opts,pairClearance:0}).ok,true);
 hand.visible=false; hand.position.set(0,0,0);
 assert.equal(scanAnimation(opts).ok,true);
});
