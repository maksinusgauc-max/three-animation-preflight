import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const cli = fileURLToPath(new URL('../bin/preflight.mjs', import.meta.url));
const run = (args = [], cwd) => spawnSync(process.execPath, [cli, ...args], {
  cwd,
  encoding: 'utf8',
  timeout: 10_000,
});

async function fixture(t, { collides = false, factory = false } = {}) {
  const dir = await mkdtemp(join(tmpdir(), 'three-preflight-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  await mkdir(join(dir, 'local scenes'));
  await writeFile(join(dir, 'local scenes', '# test.mjs'), `
    import * as THREE from ${JSON.stringify(import.meta.resolve('three'))};
    const scene = new THREE.Scene();
    const wall = new THREE.Mesh(new THREE.BoxGeometry(0.4, 2, 2));
    const actor = new THREE.Mesh(new THREE.SphereGeometry(0.5, 12, 8));
    scene.add(wall, actor);
    const config = {
      scene,
      duration: 1,
      fps: 8,
      actors: [{ name: 'actor', object: actor }],
      colliders: [{ name: 'wall', object: wall }],
      sample(time) {
        actor.position.x = 1.5;
        if (${collides} && time >= 0.25 && time < 0.5) actor.position.x = 0.2;
      },
    };
    export default ${factory ? 'async () => config' : 'config'};
  `);
  return { cwd: dir, input: 'local scenes/# test.mjs' };
}

test('help prints usage without a scene', () => {
  const res = run(['--help']);
  assert.equal(res.status, 0, res.stderr);
  assert.match(res.stdout, /Usage:/);
  assert.match(res.stdout, /--json/);
});

test('safe named scene loads relative to cwd and reports success as JSON', async (t) => {
  const { cwd, input } = await fixture(t);
  const res = run([input, '--json'], cwd);
  assert.equal(res.status, 0, res.stderr);
  const report = JSON.parse(res.stdout);
  assert.equal(report.ok, true);
  assert.ok(report.framesChecked > 0);
  assert.deepEqual(report.hits, []);
  assert.equal(res.stderr, '');
});

test('collisions use exit code 1 and report frame, timestamp, and object names', async (t) => {
  const { cwd, input } = await fixture(t, { collides: true });
  const res = run([input], cwd);
  assert.equal(res.status, 1, res.stderr);
  assert.match(res.stdout, /Frame 2 · 0\.250s · actor × wall/);
  assert.equal(res.stderr, '');
});

test('supports async factory and fps override', async (t) => {
  const { cwd, input } = await fixture(t, { collides: true, factory: true });
  const res = run(['--json', '--fps', '4', input], cwd);
  assert.equal(res.status, 1, res.stderr);
  const report = JSON.parse(res.stdout);
  assert.equal(report.ok, false);
  assert.equal(report.hits[0].frame, 1);
  assert.equal(report.hits[0].time, 0.25);
});

test('invalid arguments, remote paths and invalid configuration return exit 2', async (t) => {
  const { cwd } = await fixture(t);
  await writeFile(join(cwd, 'invalid.mjs'), 'export default undefined;');
  const cases = [
    [[], /scene module/i],
    [['--unknown'], /unknown option/i],
    [['--fps', 'zero', 'scene.mjs'], /fps/i],
    [['--fps', 'Infinity', 'scene.mjs'], /fps/i],
    [['https://example.invalid/scene.mjs'], /local file/i],
    [['data:text/javascript,export default {}'], /local file/i],
    [['missing.mjs'], /missing\.mjs/],
    [['invalid.mjs'], /default.*config/i],
  ];
  for (const [args, message] of cases) {
    const res = run(args, cwd);
    assert.equal(res.status, 2, `args: ${args.join(' ')}\n${res.stderr}`);
    assert.match(res.stderr, message);
    assert.equal(res.stdout, '');
  }
});

test('scene evaluation failure returns exit 2 without a partial JSON report', async (t) => {
  const { cwd } = await fixture(t);
  await writeFile(join(cwd, 'throws.mjs'), "throw new Error('example scene failure');");
  const res = run(['--json', 'throws.mjs'], cwd);
  assert.equal(res.status, 2);
  assert.match(res.stderr, /example scene failure/);
  assert.equal(res.stdout, '');
});

test('in JSON mode, normal console output from the scene goes to stderr', async (t) => {
  const { cwd, input } = await fixture(t);
  await writeFile(join(cwd, 'logs.mjs'), `
    import config from ${JSON.stringify('./' + input.replace('#', '%23'))};
    console.log('creating test scene');
    export default config;
  `);
  const res = run(['--json', 'logs.mjs'], cwd);
  assert.equal(res.status, 0, res.stderr);
  assert.equal(JSON.parse(res.stdout).ok, true);
  assert.match(res.stderr, /creating test scene/);
});
