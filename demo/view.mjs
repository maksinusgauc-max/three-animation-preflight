import * as THREE from 'three';
import { scanAnimation } from '../src/index.mjs';
import makeBroken from '../examples/door-broken.mjs';
import makeClean from '../examples/door.mjs';

const byId = (id) => document.getElementById(id);
const views = [];
let playing = false;
let elapsed = 0;
let frameIndex = -1;
let fps = 24;
let previous;
let firstTime;
let duration = 3;

// A true top-down projection of the same sampled scene, not a second
// animation. Retain the report and timeline when WebGL is unavailable.
function topDown(container, config) {
  const ns = 'http://www.w3.org/2000/svg';
  function element(tag, attrs, parent) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    parent?.append(node);
    return node;
  }
  const svg = element('svg', {
    viewBox: '0 0 320 206', preserveAspectRatio: 'xMidYMid meet',
    role: 'img', 'aria-label': 'Top-down projection of the sampled animation; outlined red wall indicates a reported collision'
  }, container);
  container.dataset.renderer = '2d';
  const notice = document.createElement('span');
  notice.className = 'fallback-label';
  notice.textContent = 'TOP-DOWN · 2D';
  notice.title = 'WebGL unavailable; showing actual sampled top-down geometry';
  container.append(notice);
  const resizePlan = ()=>svg.setAttribute('viewBox', container.clientWidth < 260 ? '50 0 220 206' : '0 0 320 206');
  new ResizeObserver(resizePlan).observe(container);
  resizePlan();
  // Three units of travel fit on every viewport, including the mobile grid.
  const scale = 34, point = (x,z) => [160+x*scale, 102+z*scale];
  const polygon = (vertices) => vertices.map(v => point(v.x,v.z).map(x => x.toFixed(2)).join(',')).join(' ');
  const bounds = object => {
    // All fixture actors/colliders are box meshes. Project their world-space
    // vertex positions, including limb rotation, then compute the planar hull.
    const corners = [];
    const source = object.geometry.getAttribute('position');
    for (let i=0;i<source.count;i++) {
      const v = object.getVertexPosition(i, new THREE.Vector3()).applyMatrix4(object.matrixWorld);
      corners.push({x:v.x,z:v.z});
    }
    const sorted = corners.sort((a,b)=>a.x-b.x || a.z-b.z);
    const cross = (a,b,c)=>(b.x-a.x)*(c.z-a.z)-(b.z-a.z)*(c.x-a.x);
    function chain(list) {
      const result=[];
      for (const p of list) {
        while(result.length>1 && cross(result.at(-2),result.at(-1),p)<=0) result.pop();
        result.push(p);
      }
      result.pop();
      return result;
    }
    return chain(sorted).concat(chain(sorted.slice().reverse()));
  };
  element('rect',{x:42,y:16,width:236,height:172,fill:'#142838',stroke:'#416275','stroke-width':.7,rx:2},svg);
  for(let n=-3;n<=3;n++) {
    const x=point(n,0)[0];
    element('line',{x1:x,x2:x,y1:16,y2:188,stroke:'#254454','stroke-width':.5},svg);
  }
  for(let n=-2;n<=2;n++) {
    const y=point(0,n)[1];
    element('line',{x1:42,x2:278,y1:y,y2:y,stroke:'#254454','stroke-width':.5},svg);
  }
  for(const sign of [-1,1]) {
    const x=point(sign*.49,0)[0];
    element('line',{x1:x,x2:x,y1:30,y2:174,stroke:'#5bbaae','stroke-width':1,opacity:.8},svg);
  }
  // Sample the real actor root trajectory; restore the pose after sampling.
  const currentTime = elapsed;
  const route = [];
  for(let frame=0;frame<=Math.round(config.duration*config.fps);frame++){
    config.sample(frame/config.fps);
    config.scene.updateMatrixWorld(true);
    const actorPos=config.actors[0].object.getWorldPosition(new THREE.Vector3());
    route.push(point(actorPos.x,actorPos.z).join(','));
  }
  config.sample(currentTime);
  config.scene.updateMatrixWorld(true);
  element('polyline',{points:route.join(' '),fill:'none',stroke:'#e0bd79','stroke-width':1.4,'stroke-dasharray':'3 2',opacity:.9},svg);
  for(const [label,z] of [['EXIT',-2.1],['START',2.1]]){
    const xy=point(0,z);
    const text=element('text',{x:xy[0],y:xy[1]+(z<0?-5:10),'text-anchor':'middle',fill:'#b1c8cc','font-size':7},svg);
    text.textContent=label;
  }
  const wallNodes = config.colliders.map(({name,object})=>{
    const overhead = name === 'Lintel';
    return {name,object,overhead,node:element('polygon',{
      fill:overhead?'none':'#42677c',stroke:'#92b2c2','stroke-width':overhead?.75:1,
      'stroke-dasharray': overhead?'2 2':'none'
    },svg)};
  });
  const actorNodes=[];
  for(const {object} of config.actors){
    object.traverse(mesh=>{
      if(!mesh.isMesh || !mesh.visible) return;
      const color=mesh.material.color?.getStyle() || '#efad52';
      actorNodes.push({mesh,node:element('polygon',{fill:color,stroke:'#101b25','stroke-width':.6,'stroke-linejoin':'round'},svg)});
    });
  }
  const actorLabel=element('text',{fill:'#fff1d2','font-size':8,'font-weight':700,'text-anchor':'middle','paint-order':'stroke',stroke:'#13202a','stroke-width':2},svg);
  function render(intersecting) {
    config.scene.updateMatrixWorld(true);
    for(const {name,object,overhead,node} of wallNodes){
      node.setAttribute('points',polygon(bounds(object)));
      const hit=intersecting?.has(name);
      node.setAttribute('fill', overhead&&!hit?'none':hit?'#b84d50':'#42677c');
      node.setAttribute('stroke',hit?'#ffc0b7':'#92b2c2');
    }
    // Paint lower body parts first, so the top-down actor is recognizable.
    actorNodes.sort((a,b)=>a.mesh.getWorldPosition(new THREE.Vector3()).y-b.mesh.getWorldPosition(new THREE.Vector3()).y);
    for(const {mesh,node} of actorNodes) {
      node.setAttribute('points',polygon(bounds(mesh)));
      svg.insertBefore(node,actorLabel);
    }
    const pos=config.actors[0].object.getWorldPosition(new THREE.Vector3());
    const xy=point(pos.x,pos.z);
    actorLabel.setAttribute('x',xy[0]); actorLabel.setAttribute('y',xy[1]+15);
    actorLabel.textContent=config.actors[0].name;
  }
  return render;
}
function makeRenderer(container, config, id, firstIntersecting) {
  const display = document.createElement('canvas');
  let renderer, observer, context, fallback;
  let currentIntersecting=firstIntersecting;
  function enableFallback() {
    if(fallback) return;
    observer?.disconnect();
    display.remove();
    renderer?.dispose();
    fallback=topDown(container,config);
    fallback(currentIntersecting);
  }
  try {
    context=display.getContext('webgl2',{antialias:true});
    if(!context) throw Error('WebGL2 unavailable');
    renderer=new THREE.WebGLRenderer({canvas:display,context,antialias:true});
    renderer.setPixelRatio(Math.min(2,window.devicePixelRatio || 1));
    renderer.shadowMap.enabled=true;
    renderer.shadowMap.type=THREE.PCFSoftShadowMap;
    renderer.toneMapping=THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure=1.13;
    display.setAttribute('aria-label', id==='broken'?'Character intersects a jamb':'Character walks through the opening');
    container.append(display);
    container.dataset.renderer='webgl';
    const camera=new THREE.PerspectiveCamera(36,1,.05,40);
    camera.position.set(4.9,3.85,5.4);
    camera.lookAt(0,.62,-.06);
    const render=()=>{
      if(fallback) return;
      try{renderer.render(config.scene,camera);}
      catch{enableFallback();}
    };
    const resize=()=>{
      if(fallback) return;
      try{
        const w=container.clientWidth || 1,h=container.clientHeight || 1;
        camera.aspect=w/h;
        camera.updateProjectionMatrix();
        renderer.setSize(w,h,false);
        render();
      }catch{enableFallback();}
    };
    observer=new ResizeObserver(resize);
    observer.observe(container);
    display.addEventListener('webglcontextlost',event=>{
      event.preventDefault();
      enableFallback();
    });
    resize();
    return intersecting=>{
      currentIntersecting=intersecting;
      if(fallback) fallback(intersecting);
      else render();
    };
  }catch{
    enableFallback();
    return intersecting=>{
      currentIntersecting=intersecting;
      fallback(intersecting);
    };
  }
}
function view(id, fixture) {
  const config = fixture();
  const report = scanAnimation(config);
  const container = byId(id);
  const render = makeRenderer(container, config, id);
  const status = byId(id + '-badge');
  status.textContent = report.ok ? 'PASS' : 'FAIL';
  status.classList.add(report.ok ? 'pass' : 'fail');
  const first = report.hits[0];
  fps = config.fps;
  byId(id + '-report-title').textContent = first ? `First hit · Frame ${first.frame}` : 'All samples clear';
  byId(id + '-report').textContent = first
    ? `${first.actor} × ${first.collider} · ${first.time.toFixed(3)} s`
    : `${report.framesChecked} frames checked · 0 hits`;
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
      render(intersecting);
    },
  });
  return first;
}

function draw(t) {
  const frame = Math.min(Math.round(duration * fps), Math.round(t * fps));
  if (frame === frameIndex) return;
  frameIndex = frame;
  const time = frame / fps;
  for (const v of views) v.update(time);
  byId('time').value = String(frame);
  byId('time').setAttribute('aria-valuetext', `Frame ${frame}, ${time.toFixed(3)} seconds`);
  byId('clock').value = `Frame ${frame} · ${time.toFixed(3)} s`;
  const hits = views[0].report.hits.filter(h => h.frame === frame);
  const status = byId('frame-status');
  status.classList.toggle('hit', hits.length > 0);
  status.textContent = hits.length
    ? `✕ Frame ${frame}: ${hits.map(h => `${h.actor} intersects ${h.collider}`).join('; ')}`
    : `✓ Frame ${frame}: no sampled collision in either path.`;
  status.setAttribute('aria-live', playing ? 'off' : 'polite');
}
function hitTrack(report) {
  const frames = [...new Set(report.hits.map(h => h.frame))];
  const max = report.framesChecked - 1;
  byId('sample-count').textContent = `${report.framesChecked} per path @ ${fps} FPS`;
  byId('time').max = String(max);
  let group;
  for (const frame of frames) {
    if (!group || frame > group.end + 1) {
      group = {start:frame,end:frame, element:document.createElement('span')};
      byId('hit-track').append(group.element);
    } else group.end = frame;
    group.element.style.left = `${Math.max(0, (group.start - .5) / max * 100)}%`;
    group.element.style.width = `${Math.min(100 - parseFloat(group.element.style.left), (group.end - group.start + 1) / max * 100)}%`;
  }
}
function setPlaying(state) {
  playing = state;
  byId('play').textContent = state ? 'Pause' : 'Play';
  byId('play').setAttribute('aria-pressed', String(state));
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
  hitTrack(views[0].report);
  elapsed = firstTime ?? 0;
  setPlaying(false);
  byId('play').onclick = () => setPlaying(!playing);
  byId('jump').onclick = () => { setPlaying(false); elapsed = firstTime; draw(elapsed); };
  byId('time').oninput = (e) => { setPlaying(false); elapsed = Number(e.target.value) / fps; draw(elapsed); };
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
