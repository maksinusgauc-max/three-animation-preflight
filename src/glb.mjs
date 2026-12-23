import { AnimationMixer, LoopOnce, LoadingManager } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { scanAnimation } from './index.mjs';

export const byteLimit = 64 * 1024 * 1024;
function requireValue(test, message) {
  if (!test) throw new Error(message);
}

// Keep the original binary chunk. Discard materials before Three.js can load images.
function geometryOnly(buffer) {
  const view = new DataView(buffer);
  const u32 = offset => view.getUint32(offset, true);
  requireValue(buffer.byteLength <= byteLimit, 'GLB exceeds 64 MiB.');
  requireValue(buffer.byteLength >= 28 && u32(0) === 0x46546c67 && u32(4) === 2 &&
    u32(8) === buffer.byteLength && u32(16) === 0x4e4f534a, 'Expected a GLB 2.0 file.');
  const end = 20 + u32(12);
  requireValue(end + 8 <= buffer.byteLength && u32(end+4) === 0x004e4942 &&
    end + 8 + u32(end) === buffer.byteLength, 'Expected one embedded binary chunk.');
  const data = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,end-20)));
  requireValue(data.buffers?.length === 1 && data.buffers[0].uri === undefined &&
    data.buffers[0].byteLength <= u32(end), 'External buffers are unsupported.');
  for (const ext of data.extensionsUsed ?? []) {
    requireValue(!/draco|meshopt|gpu_instancing|animation_pointer|node_visibility/.test(ext),
      'Unsupported extension: ' + ext + '. Export uncompressed triangles and transform tracks.');
  }
  for(const a of data.accessors ?? []) {
    requireValue(Number.isSafeInteger(a.count) && a.count > 0 && a.count <= 8000000,
      'Invalid or oversized accessor.');
  }
  for (const mesh of data.meshes ?? []) for (const primitive of mesh.primitives) {
    requireValue((primitive.mode ?? 4) === 4, 'Only triangle meshes are supported.');
    delete primitive.material;
  }
  delete data.images; delete data.materials; delete data.textures;
  const json = new TextEncoder().encode(JSON.stringify(data));
  const size = Math.ceil(json.length/4)*4;
  const out = new Uint8Array(20 + size + buffer.byteLength-end);
  out.set(new Uint8Array(buffer,0,20));
  out.fill(32,20,20+size);
  out.set(json,20);
  out.set(new Uint8Array(buffer,end),20+size);
  const header = new DataView(out.buffer);
  header.setUint32(8,out.length,true);
  header.setUint32(12,size,true);
  return out.buffer;
}

export async function inspectGLB(buffer) {
  const manager = new LoadingManager();
  manager.setURLModifier(() => { throw new Error('External requests disabled.'); });
  const {scene,animations} = await new GLTFLoader(manager).parseAsync(geometryOnly(buffer),'');
  const objects = [];
  scene.traverse(o => {
    if(o === scene) return;
    let mesh = false;
    o.traverse(child => { if(child.isMesh) mesh=true; });
    if(mesh) objects.push(o);
  });
  const nodes = objects.map((o,i) => ({id:i, name:o.name || o.type}));
  const clips = animations.map((c,i) => ({id:i,name:c.name || 'Clip '+i,seconds:c.duration}));
  return {nodes,clips,scene,objects,animations};
}

export function scanGLB(model,{a,b,clip=0,fps=24,substeps=1,clearance=0}) {
  const {scene,objects,animations,nodes,clips}=model;
  const track = animations[clip];
  requireValue(Number.isInteger(clip) && track && track.tracks.length, 'Select an animated clip from the list.');
  requireValue([a,b].every(i => Number.isInteger(i) && objects[i]) && a!==b,
    'Select two different object IDs from the list.');
  const nested = (x,y) => objects[x].getObjectById(objects[y].id);
  requireValue(!nested(a,b) && !nested(b,a),'Choose independent objects, not a parent and its child.');
  requireValue(track.duration*fps*substeps <= 20000,'Too many samples. Lower FPS or substeps.');
  const mixer = new AnimationMixer(scene);
  const action = mixer.clipAction(track).setLoop(LoopOnce,1);
  action.clampWhenFinished=true;
  action.play();
  try {
    const actors=[a,b].map(id=>({name:nodes[id].name+' ['+id+']',object:objects[id]}));
    const report=scanAnimation({scene, actors, actorPairs:true, pairClearance:clearance,
      fps,substeps,duration:track.duration, maxHits:20001,
      sample(t) { action.paused=false; mixer.setTime(t); }});
    return {...report, mode:'sampled world-space mesh bounds',clip:clips[clip],
      objects:[nodes[a],nodes[b]],fps,substeps,clearance};
  } finally { mixer.stopAllAction(); mixer.uncacheRoot(scene); }
}
