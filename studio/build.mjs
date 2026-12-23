import {build} from 'esbuild';
import {readFile, writeFile} from 'node:fs/promises';
const bundle=async options=>(await build({bundle:true,write:false,format:'iife',target:'es2022',minify:true,...options})).outputFiles[0].text;
const worker=await bundle({stdin:{resolveDir:process.cwd(),contents:`
import {inspectGLB,scanGLB} from './src/glb.mjs';
onmessage=async({data:{data,options}})=>{
  try{postMessage({report:scanGLB(await inspectGLB(data),options)})}
  catch(e){postMessage({error:e.message})}
};`}});
const js=await bundle({entryPoints:['studio/ui.mjs'],define:{WORKER_SOURCE:JSON.stringify(worker)}});
const licenses=await Promise.all(['LICENSE','node_modules/three/LICENSE'].map(p=>readFile(p,'utf8')));
const template=await readFile('studio/index.html','utf8');
await writeFile('preflight.html',template.replace('/*BUNDLE*/',()=> '/*!\n'+licenses.join('\n')+'\n*/\n'+js.replaceAll('</script','<\\/script')));
