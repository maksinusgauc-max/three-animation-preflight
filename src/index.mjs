import { checkSurface, measureSurfaceContact } from './surface-contacts.mjs';
export { measureSurfaceContact, suggestSurfaceContact } from './surface-contacts.mjs';
import { actorPairClearance } from './actor-pairs.mjs';
export { actorPairClearance } from './actor-pairs.mjs';
import {Box3, Matrix4, Triangle, Vector3} from 'three';

const FRAME_LIMIT = 1_000_000;
function invariant(condition, message) {
  if (!condition) throw new TypeError(message);
}
function named(list, kind, predicate) {
  invariant(Array.isArray(list) && list.length > 0, `${kind} must be a non-empty array`);
  const names = new Set();
  return list.map((entry, index) => {
    invariant(entry && typeof entry.name === 'string' && entry.name.trim().length && predicate(entry.object), `Invalid ${kind}[${index}] (expected a name and an Object3D)`);
    invariant(!names.has(entry.name), `Duplicate ${kind} name "${entry.name}"`);
    names.add(entry.name);
    return {name:entry.name, object:entry.object};
  });
}
function getMeshes(root) {
  const list = [];
  function visit(object) {
    if (!object.visible) return;
    invariant(!object.isInstancedMesh && !object.isBatchedMesh, 'InstancedMesh and BatchedMesh actors are unsupported');
    if (object.isMesh) list.push(object);
    for (const child of object.children) visit(child);
  }
  for (let ancestor=root.parent; ancestor; ancestor=ancestor.parent) if (!ancestor.visible) return list;
  visit(root);
  return list;
}
function validPoint(x) {
  return Number.isFinite(x.x) && Number.isFinite(x.y) && Number.isFinite(x.z);
}
function boxOf(mesh, label, tolerance) {
  const geometry=mesh.geometry;
  invariant(geometry?.type==='BoxGeometry', `Collider "${label}" requires BoxGeometry`);
  const vertices=geometry.getAttribute('position');
  invariant(vertices && vertices.count >= 8, `Collider "${label}" has no valid positions`);
  const raw=new Box3().setFromBufferAttribute(vertices);
  const size=raw.getSize(new Vector3());
  invariant(validPoint(raw.min) && validPoint(raw.max) && Math.min(size.x,size.y,size.z)>2*tolerance, `Collider "${label}" must be finite and wider than twice the tolerance on each axis`);
  // Position/rotation/scale belong on the Mesh; rotations baked into geometry generally cease to describe its local box.
  const eps=Math.max(size.x,size.y,size.z)*1e-6;
  for(let i=0;i<vertices.count;i++){
    const x=vertices.getX(i),y=vertices.getY(i),z=vertices.getZ(i);
    invariant(Math.min(Math.abs(x-raw.min.x),Math.abs(x-raw.max.x),Math.abs(y-raw.min.y),Math.abs(y-raw.max.y),Math.abs(z-raw.min.z),Math.abs(z-raw.max.z)) <= eps, `Collider "${label}" is not a local-axis aligned box; rotate the Mesh, not its geometry`);
  }
  return raw.expandByScalar(-tolerance);
}
function ancestorScene(scene, object) {
  for(let current=object; current;current=current.parent) if(current===scene)return true;
  return false;
}
function worldMatrices(scene) {
  scene.updateMatrixWorld(true);
  const skeletons=new Set();
  scene.traverse(o=>{if (o.isSkinnedMesh && o.skeleton) skeletons.add(o.skeleton);});
  for (const s of skeletons) s.update();
}
function meshSnapshot(mesh, scratch) {
  const g=mesh.geometry;
  const positions=g?.getAttribute('position');
  invariant(positions && positions.itemSize===3 && positions.count>=3, `Actor mesh "${mesh.name || mesh.type}" has no valid triangle positions`);
  const positionsWorld=[];
  const worldBox=new Box3();
  for (let i=0;i<positions.count;i++) {
    mesh.getVertexPosition(i,scratch).applyMatrix4(mesh.matrixWorld);
    invariant(validPoint(scratch), `Actor mesh "${mesh.name || mesh.type}" has a non-finite vertex`);
    worldBox.expandByPoint(scratch);
    positionsWorld.push(scratch.clone());
  }
  const indices=g.index;
  const count=indices?.count ?? positions.count;
  invariant(count%3===0 && count>=3, `Actor mesh "${mesh.name || mesh.type}" has invalid triangle count`);
  if(indices)for(let i=0;i<count;i++){
    const index=indices.getX(i);
    invariant(Number.isInteger(index) && index>=0 && index<positions.count, `Actor mesh "${mesh.name || mesh.type}" has an invalid triangle index`);
  }
  return {positions:positionsWorld, indices, count, worldBox};
}
function firstTriangle(mesh, collider, tri) {
  if (!mesh.worldBox.intersectsBox(collider.worldBox)) return -1;
  const local = mesh.positions.map(p=>p.clone().applyMatrix4(collider.inverse));
  const {indices,count}=mesh;
  for (let i=0;i<count;i+=3) {
    const a=indices?indices.getX(i):i,b=indices?indices.getX(i+1):i+1,c=indices?indices.getX(i+2):i+2;
    if(collider.localBox.intersectsTriangle(tri.set(local[a],local[b],local[c])))return i/3;
  }
  return -1;
}
/**
 * Scan an explicitly sampled Three.js animation. Sampling is synchronous and changes the given scene.
 * Frame 0 and the exact terminal instant are each checked once; all elapsed times are seconds.
 * One intersecting triangle is reported per actor/collider/sample, not intersection depth or full containment.
 */
export function scanAnimation({scene,actors,colliders=[],sample,duration,fps=24,tolerance=.004,maxHits=100,actorPairs=false,pairClearance=.02,substeps=1,surfaceContacts=[]}={}) {
  invariant(scene?.isObject3D, 'scene must be an Object3D');
  invariant(typeof sample==='function','sample must be a synchronous function');
  invariant(Number.isFinite(duration)&&duration>=0,'duration must be finite and non-negative');
  invariant(Number.isFinite(fps)&&fps>0,'fps must be finite and positive');
  invariant(Number.isFinite(tolerance)&&tolerance>=0,'tolerance must be finite and non-negative');
  invariant(Number.isSafeInteger(maxHits)&&maxHits>0,'maxHits must be a positive safe integer');
  invariant(typeof actorPairs==='boolean','actorPairs must be a boolean');
  invariant(Number.isFinite(pairClearance)&&pairClearance>=0,'pairClearance must be finite and non-negative');
  invariant(Number.isSafeInteger(substeps)&&substeps>=1&&substeps<=32,'substeps must be an integer from 1 to 32');
  const samplesPerSecond=fps*substeps;
  const sequenceSize=duration*samplesPerSecond, nearest=Math.round(sequenceSize);
  const finalIndex=sequenceSize>0 && nearest===0?1:Math.abs(sequenceSize-nearest)<1e-10?nearest:Math.ceil(sequenceSize);
  invariant(Number.isSafeInteger(finalIndex)&&finalIndex<FRAME_LIMIT,`frame count must not exceed ${FRAME_LIMIT}`);

  invariant(Array.isArray(surfaceContacts),'surfaceContacts must be an array');
  const contactNames=new Set();
  for(const [i, contact] of surfaceContacts.entries()) {
    invariant(typeof contact?.name==='string' && contact.name.trim() && contact.probe?.isObject3D,
      `Invalid surfaceContacts[${i}] (expected name, probe and surface)`);
    invariant(!contactNames.has(contact.name),`Duplicate surface contact name "${contact.name}"`);
    contactNames.add(contact.name);
    checkSurface(contact.surface);
    invariant(ancestorScene(scene,contact.probe)&&ancestorScene(scene,contact.surface),
      `Surface contact "${contact.name}" must use scene descendants`);
    invariant(!ancestorScene(contact.surface,contact.probe) &&
      !ancestorScene(contact.probe,contact.surface),`Surface contact "${contact.name}" needs independent objects`);
  }
  const moving=actors===undefined && surfaceContacts.length?[]:named(actors,'actors',x=>x?.isObject3D);
  const solids=Array.isArray(colliders)&&colliders.length===0?[]:named(colliders,'colliders',x=>x?.isMesh&&!x.isSkinnedMesh&&!x.isInstancedMesh&&!x.isBatchedMesh);
  invariant(!actorPairs||moving.length>=2,'actorPairs requires at least two actors');
  invariant(!solids.length||moving.length,'colliders require at least one actor');
  invariant(solids.length>0||actorPairs||surfaceContacts.length,'provide colliders, enable actorPairs or define surfaceContacts');
  for(const x of [...moving,...solids])invariant(ancestorScene(scene,x.object),`"${x.name}" must be a descendant of scene (or scene itself)`);
  for(const actor of moving){
    invariant(!solids.some(c=>ancestorScene(actor.object,c.object)),`Actor "${actor.name}" must not contain its own collider`);
    let hasMesh=false;
    actor.object.traverse(o=>{if(o.isMesh)hasMesh=true;});
    invariant(hasMesh,`Actor "${actor.name}" must contain a Mesh`);
  }
  for(const collider of solids)collider.localBox=boxOf(collider.object,collider.name,tolerance);
  const tri=new Triangle(), scratch=new Vector3(), hits=[];
  let truncated=false;
  for(let index=0;index<=finalIndex;index++){
    const frame=index/substeps;
    const time=index===finalIndex?duration:index/samplesPerSecond;
    const returned=sample(time,frame);
    invariant(!returned||typeof returned.then!=='function','sample must be synchronous');
    worldMatrices(scene);
    for(const contact of surfaceContacts) {
      const {probe,surface,name}=contact;
      if (contact.active!==undefined) {
        invariant(typeof contact.active==='function',`Surface contact "${name}" active must be a synchronous predicate`);
        const active=contact.active(time,frame);
        invariant(typeof active==='boolean',`Surface contact "${name}" active must return a boolean`);
        if (!active) continue;
      }
      const result=measureSurfaceContact(surface,probe.getWorldPosition(scratch),contact);
      if(result.withinBand) continue;
      if(hits.length<maxHits) hits.push({frame,time,actor:name,collider:surface.name||surface.type,
        type:'surface-contact',state:result.state,gap:result.gap,triangle:result.triangle});
      else truncated=true;
    }
    if(actorPairs){
      for(const hit of actorPairClearance(moving,pairClearance).hits){
        if(hits.length<maxHits)hits.push({frame,time,...hit,collider:hit.otherActor,type:'actor-pair'});
        else truncated=true;
      }
    }
    for(const collider of solids) {
      const matrix=collider.object.matrixWorld;
      invariant(matrix.elements.every(Number.isFinite)&&matrix.determinant()!==0,`Collider "${collider.name}" has an invalid world transform at frame ${frame}`);
      collider.worldBox=collider.localBox.clone().applyMatrix4(matrix);
      collider.inverse=new Matrix4().copy(matrix).invert();
    }
    for(const actor of (solids.length?moving:[])) {
      const meshes=getMeshes(actor.object).map(m=>meshSnapshot(m,scratch));
      for(const collider of solids){
        for(const mesh of meshes) {
          const triangle=firstTriangle(mesh,collider,tri);
          if(triangle<0)continue;
          if(hits.length<maxHits)hits.push({frame,time,actor:actor.name,collider:collider.name,triangle});
          else truncated=true;
          break;
        }
      }
    }
  }
  return {ok:hits.length===0,framesChecked:finalIndex+1,truncated,hits};
}
