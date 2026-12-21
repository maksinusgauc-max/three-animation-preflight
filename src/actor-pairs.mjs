import { Box3, Vector3 } from 'three';

const temp=new Vector3();
const usedVertexCache=new WeakMap();

function countOf(g,p) { return g.index?.count??p.count; }
function indices(g,p) {
  const length=countOf(g,p);
  const start=Math.min(length,Math.max(0,g.drawRange.start));
  const end=Math.min(length,start+g.drawRange.count);
  const old=usedVertexCache.get(g);
  if(old&&old.start===start&&old.end===end&&old.index===g.index&&old.version===g.index?.version&&old.count===p.count)return old.vertices;
  let vertices;
  if(g.index){
    const found=new Set();
    for(let i=start;i<end;i++){
      const ix=g.index.getX(i);
      if(!Number.isInteger(ix)||ix<0||ix>=p.count)throw new TypeError('Actor mesh has an invalid index');
      found.add(ix);
    }
    vertices=[...found];
  } else {
    vertices=Array.from({length:end-start},(_,i)=>start+i);
  }
  usedVertexCache.set(g,{start,end,index:g.index,version:g.index?.version,count:p.count,vertices});
  return vertices;
}

function visible(m){for(let n=m;n;n=n.parent)if(!n.visible)return false;return true;}
export function collectPairMeshes(root){
 const result=[];
 function walk(obj){
   if(!obj.visible)return;
   if(obj.isInstancedMesh||obj.isBatchedMesh)throw new TypeError('Actor-pair scan does not support InstancedMesh or BatchedMesh');
   if(obj.isMesh)result.push(obj);
   obj.children.forEach(walk);
 }
 if(visible(root))walk(root);
 return result;
}

function boxFor(mesh){
  if(mesh.isInstancedMesh||mesh.isBatchedMesh)throw new TypeError('Actor-pair scan does not support InstancedMesh or BatchedMesh');
  const g=mesh.geometry,p=g?.getAttribute('position'),box=new Box3();
  if(!p||p.itemSize!==3)throw new TypeError('Actor mesh needs three-component positions');
  for(const i of indices(g,p)){
    mesh.getVertexPosition(i,temp).applyMatrix4(mesh.matrixWorld);
    if(![temp.x,temp.y,temp.z].every(Number.isFinite))throw new TypeError('Actor mesh has a non-finite world vertex');
    box.expandByPoint(temp);
  }
  return box;
}

function separation(a,b) {
 return Math.hypot(
   Math.max(0,a.min.x-b.max.x,b.min.x-a.max.x),
   Math.max(0,a.min.y-b.max.y,b.min.y-a.max.y),
   Math.max(0,a.min.z-b.max.z,b.min.z-a.max.z));
}

/** Conservative pair clearance. Invoke after updating world matrices and skeletons. */
export function actorPairClearance(actors,clearance=.02){
 if(!Array.isArray(actors)||!Number.isFinite(clearance)||clearance<0)throw new TypeError('Invalid actors or pair clearance');
 const records=actors.map(({name,object,meshes})=>{
   const entries=(meshes??collectPairMeshes(object)).filter(visible);
   return {name,parts:entries.map(mesh=>({mesh,name:mesh.name||mesh.type,bounds:boxFor(mesh)})).filter(part=>!part.bounds.isEmpty())};
 });
 const hits=[];
 let minClearance=Infinity;
 for(let i=0;i<records.length;i++)for(let j=i+1;j<records.length;j++){
   const a=records[i],b=records[j];let smallest=Infinity,closest;
   for(const x of a.parts)for(const y of b.parts){
     if(x.mesh===y.mesh)throw new TypeError('Actor groups must not share meshes');
     const d=separation(x.bounds,y.bounds);
     if(d<smallest){smallest=d;closest=[x.name,y.name];}
   }
   if(!closest)continue;
   minClearance=Math.min(smallest,minClearance);
   if(smallest<=clearance)hits.push({actor:a.name,otherActor:b.name,parts:closest,gap:smallest});
 }
 return {hits,minClearance:Number.isFinite(minClearance)?minClearance:null};
}
