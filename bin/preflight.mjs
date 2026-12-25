#!/usr/bin/env node
import { Console } from 'node:console';
import { stat, readFile } from 'node:fs/promises';
import { isAbsolute, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const usage = `Usage: three-animation-preflight <scene-module> [--json] [--fps FPS]
       three-animation-preflight model.glb --list
       three-animation-preflight model.glb --a 0 --b 1 [--clip 0] [--substeps 1] [--clearance 0] [--fps 24] [--json]

GLB mode compares two independent objects using conservative world-space mesh bounds.
IDs start at 0. Clearance uses scene units. Use trusted, uncompressed GLB 2.0 files.

Check a Three.js animation for mesh collisions before exporting it.
The local scene module must default-export a config object or a factory.

Options:
  --json       Print the completed scan report as JSON
  --fps FPS    Override the scene's sampling rate
  -h, --help   Show this help

Exit codes: 0 = clean, 1 = collision, 2 = invalid input or runtime error.
Only run scene modules that you trust; Node executes their code.
`;

async function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      help: { type: 'boolean', short: 'h' },
      json: { type: 'boolean' },
      fps: { type: 'string' },
      list: { type:'boolean' },
      ...Object.fromEntries(['a','b','clip','substeps','clearance'].map(key=>[key,{type:'string'}])),
    },
  });
  if (values.help) {
    process.stdout.write(usage);
    return 0;
  }
  if (positionals.length !== 1 || !positionals[0]) {
    throw new Error('Provide exactly one local scene module. Run with --help for usage.');
  }
  const [file] = positionals;
  if ((!isAbsolute(file) && /^[a-z][a-z0-9+.-]*:/i.test(file)) || file.includes('://')) {
    throw new Error('The scene module must be a local file path, not a URL.');
  }

  let fpsOverride;
  if (values.fps !== undefined) {
    const raw = values.fps.trim();
    fpsOverride = Number(raw);
    if (!/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(raw) ||
        !Number.isFinite(fpsOverride) || fpsOverride <= 0) {
      throw new Error('--fps must be a finite positive number.');
    }
  }

  const abs = resolve(file);
  if (!(await stat(abs)).isFile()) {
    throw new Error(`Scene module is not a file: ${file}`);
  }
  // Reserve stdout for machine-readable output even if a scene logs during import or sampling.
  if (values.json) globalThis.console = new Console(process.stderr, process.stderr);
  const keys=['a','b','clip','substeps','clearance'].filter(k=>values[k]!==undefined);
  if (/\.glb$/i.test(file)) {
    const {inspectGLB,scanGLB,byteLimit}=await import('../src/glb.mjs');
    if((await stat(abs)).size>byteLimit) throw new Error('GLB exceeds 64 MiB.');
    const bytes=await readFile(abs);
    const model=await inspectGLB(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
    if(values.list){
      process.stdout.write(JSON.stringify({nodes:model.nodes,clips:model.clips},null,2)+'\n');
      return 0;
    }
    const settings={fps:fpsOverride};
    for (const k of keys) {
      if(!values[k].trim() || !Number.isFinite(Number(values[k]))) throw new Error('Invalid --'+k);
      settings[k]=Number(values[k]);
    }
    const report=scanGLB(model,settings);
    if(!values.json) console.log('GLB · sampled mesh bounds · review possible contacts');
    return printReport(report,values.json);
  }
  if(keys.length || values.list) throw new Error('GLB options require a .glb file.');
  const { default: exported } = await import(pathToFileURL(abs).href);
  const options = typeof exported === 'function' ? await exported() : exported;
  if (!options || typeof options !== 'object' || Array.isArray(options)) {
    throw new Error('The scene module must default-export a config object or a factory that returns one.');
  }

  const { scanAnimation } = await import('../src/index.mjs');
  const result = scanAnimation(fpsOverride === undefined ? options : { ...options, fps: fpsOverride });
  return printReport(result,values.json);
}
function printReport(result,json) {
  if (json) {
    process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
  } else if (result.ok) {
    console.log(`PASS · ${result.framesChecked} frames checked · no collisions`);
  } else {
    const contact=result.hits.some(h=>h.type==='surface-contact');
    console.log(`FAIL · ${result.framesChecked} frames checked · ${result.hits.length} ${contact?'collision/contact hits':'collision hits'}${result.truncated ? ' (report capped)' : ''}`);
    for (const { frame, time, actor, collider, state } of result.hits) {
      console.log(`Frame ${frame} · ${time.toFixed(3)}s · ${actor} × ${collider}${state ? ` · ${state}` : ''}`);
    }
  }
  return result.ok ? 0 : 1;
}

try {
  process.exitCode = await main();
} catch (error) {
  console.error(`Preflight error: ${error instanceof Error ? error.message : String(error)}`);
  process.exitCode = 2;
}
