import * as THREE from 'three';
import { scanAnimation } from '../src/index.mjs';
import makeBroken from '../examples/door-broken.mjs';
import makeClean from '../examples/door.mjs';

const byId = (id) => document.getElementById(id);
const views = [];
let playing = true;
let elapsed = 0;
let previous;
let firstTime;
let duration = 3;

function view(id, fixture) {
  const config = fixture();
  const report = scanAnimation(config);
  const canvas = byId(id);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.13;
  renderer.domElement.setAttribute('aria-label', id === 'broken' ? 'Character intersects a jamb' : 'Character walks through the opening');
  canvas.appendChild(renderer.domElement);
  const camera = new THREE.PerspectiveCamera(36, 1, .05, 40);
  camera.position.set(4.9, 3.85, 5.4);
  camera.lookAt(0, .62, -.06);
  const resize = () => {
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    renderer.render(config.scene, camera);
  };
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  const status = byId(id + '-badge');
  status.textContent = report.ok ? 'PASS' : 'FAIL';
  status.classList.add(report.ok ? 'pass' : 'fail');
  const first = report.hits[0];
  byId(id + '-report').textContent = first
    ? `Frame ${first.frame}  /  ${first.time.toFixed(3)} s  /  ${first.actor} × ${first.collider}`
    : `${report.framesChecked} frames checked  /  no collisions`;
  const highlights = config.colliders.map(({ name, object }) => {
    object.material = object.material.clone();
    return { name, object };
  });
  const hits = new Map();
  for (const hit of report.hits) {
    if (!hits.has(hit.frame)) hits.set(hit.frame, new Set());
    hits.get(hit.frame).add(hit.collider);
  }

  views.push({
    report, update(time) {
      config.sample(time);
      const frame = Math.round(time * config.fps);
      const intersecting = hits.get(frame);
      for (const { name, object } of highlights) {
        if (intersecting?.has(name)) {
          object.material.emissive.set(0x93263a);
          object.material.emissiveIntensity = .86;
        } else {
          object.material.emissive.set(0x000000);
        }
      }
      renderer.render(config.scene, camera);
    },
  });
  return first;
}

function draw(t) {
  for (const v of views) v.update(t);
  byId('time').value = elapsed.toFixed(3);
  byId('clock').value = elapsed.toFixed(2) + ' s';
}
function setPlaying(state) {
  playing = state;
  byId('play').textContent = state ? 'Pause' : 'Play';
}
function animate(now) {
  if (playing && previous !== undefined) {
    elapsed = (elapsed + Math.min(.05, (now - previous) / 1000)) % duration;
    draw(elapsed);
  }
  previous = now;
  requestAnimationFrame(animate);
}
try {
  firstTime = view('broken', makeBroken)?.time;
  view('clean', makeClean);
  byId('jump').disabled = firstTime === undefined;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    elapsed = firstTime ?? 0;
    setPlaying(false);
  }
  byId('play').onclick = () => setPlaying(!playing);
  byId('jump').onclick = () => { setPlaying(false); elapsed = firstTime; draw(elapsed); };
  byId('time').oninput = (e) => { setPlaying(false); elapsed = Number(e.target.value); draw(elapsed); };
  window.preflightDemo = {
    reports: views.map((v) => v.report),
    seek(time) { setPlaying(false); elapsed = Math.max(0, Math.min(duration, time)); draw(elapsed); },
  };
  draw(elapsed);
  requestAnimationFrame(animate);
} catch (e) {
  byId('notice').hidden = false;
  byId('notice').textContent = 'Demo unavailable: ' + e.message;
  console.error(e);
}
