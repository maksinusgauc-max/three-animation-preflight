import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {makeExample} from '../examples/sample-glb.mjs';
import {inspectGLB,scanGLB} from '../src/glb.mjs';

test('two clips, repeatable scans, exact sample windows',async()=>{
  const model=await inspectGLB(makeExample());
  assert.deepEqual(model.nodes.map(n=>n.name),['Crate','Post']);
  const run=clip=>scanGLB(model,{a:0,b:1,clip});
  const first=run(0);
  assert.equal(first.framesChecked,49);
  assert.equal(first.hits[0].frame,12);
  assert.equal(first.hits.at(-1).frame,36);
  assert.equal(run(1).ok,true);
  assert.deepEqual(run(0),first);
  assert.throws(()=>scanGLB(model,{a:0,b:0}));
  assert.throws(()=>run(2));
});
test('rejects invalid files, external buffers and unsupported compression',async()=>{
  await assert.rejects(inspectGLB(new ArrayBuffer(16)));
  await assert.rejects(inspectGLB(makeExample(d=>d.buffers[0].uri='file:///missing')),/External/);
  await assert.rejects(inspectGLB(makeExample(d=>d.extensionsUsed=['EXT_meshopt_compression'])),/Unsupported/);
});
test('GLB CLI list and exit codes',t=>{
  const dir=mkdtempSync(join(tmpdir(),'glb-test-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const path=join(dir,'fixture.glb');
  writeFileSync(path,new Uint8Array(makeExample()));
  const run=(...args)=>spawnSync(process.execPath,['bin/preflight.mjs',path,'--json',...args],{encoding:'utf8',timeout:8000});
  assert.equal(JSON.parse(run('--list').stdout).clips.length,2);
  assert.equal(run().status,2);
  const opts=['--a','0','--b','1'];
  const hit=run(...opts);
  assert.equal(hit.status,1,hit.stderr);
  assert.equal(JSON.parse(hit.stdout).hits[0].time,.5);
  assert.equal(run(...opts,'--clip','1').status,0);
});
