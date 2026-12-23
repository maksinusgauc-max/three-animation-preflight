import { BoxGeometry } from 'three';

// Self-contained GLB with a moving crate and a fixed post. No external files.
export function makeExample(change = () => {}) {
  const box=new BoxGeometry(1,1,1).toNonIndexed();
  const arrays=[box.attributes.position.array,new Float32Array([0,2]),
    new Float32Array([-2,0,0, 2,0,0]),new Float32Array([-2,2,0, 2,2,0])];
  let size=0;
  const bufferViews=arrays.map(a=>{
    const view={buffer:0,byteOffset:size,byteLength:a.byteLength};
    size+=view.byteLength;
    return view;
  });
  const doc={asset:{version:'2.0'},scene:0,scenes:[{nodes:[0,1]}],
    nodes:[{name:'Crate',mesh:0},{name:'Post',mesh:0}],
    meshes:[{primitives:[{attributes:{POSITION:0}}]}],
    animations:['Collision','Clear'].map((name,i)=>({name,
      samplers:[{input:1,output:2+i,interpolation:'LINEAR'}],
      channels:[{sampler:0,target:{node:0,path:'translation'}}]})),
    buffers:[{byteLength:size}],bufferViews,
    accessors:arrays.map((a,i)=>({bufferView:i,componentType:5126,
      count:i===1?2:a.length/3,type:i===1?'SCALAR':'VEC3',
      ...(i===0?{min:[-.5,-.5,-.5],max:[.5,.5,.5]}:i===1?{min:[0],max:[2]}:{})}))};
  change(doc);
  const json=new TextEncoder().encode(JSON.stringify(doc));
  const len=Math.ceil(json.length/4)*4;
  const out=new Uint8Array(28+len+size);
  new Uint32Array(out.buffer,0,5).set([0x46546c67,2,out.length,len,0x4e4f534a]);
  out.fill(32,20,20+len);
  out.set(json,20);
  new Uint32Array(out.buffer,20+len,2).set([size,0x004e4942]);
  arrays.forEach((a,i)=>out.set(new Uint8Array(a.buffer),28+len+bufferViews[i].byteOffset));
  return out.buffer;
}
