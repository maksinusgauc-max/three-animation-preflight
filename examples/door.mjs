import * as THREE from 'three';

export function makeDoor({ broken = false } = {}) {
  const duration = 3;
  const fps = 24;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1525);
  scene.fog = new THREE.Fog(0x0b1525, 7, 17);
  const mat = (color, metalness = .15, roughness = .73) =>
    new THREE.MeshStandardMaterial({ color, metalness, roughness });
  const concrete = mat(0x416281);
  const trim = mat(0x648a9d, .48);
  const cap = mat(0x1a3849, .30);
  const suit = mat(0xf2a756, .24);
  const boot = mat(0x293041, .5);
  const face = mat(0xc6e4f6, .82, .38);
  const light = new THREE.MeshStandardMaterial({
    color: 0x6deeda, emissive: 0x41ceb4, emissiveIntensity: .9, roughness: .6,
  });

  function box(parent, name, size, pos, material) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(...size), material);
    mesh.name = name;
    mesh.position.set(...pos);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  }

  box(scene, 'Floor (contact allowed)', [7, .18, 7.3], [0, -.09, -.12], mat(0x2c445e));
  for (let i = -6; i <= 6; i++) {
    box(scene, 'Floor seam', [.011, .005, 7.3], [i * .51, .004, -.12], cap);
    box(scene, 'Floor seam', [7, .005, .011], [0, .004, i * .51], cap);
  }

  const colliders = [];
  function solid(name, size, pos) {
    const block = box(scene, name, size, pos, concrete);
    colliders.push({ name, object: block });
    return block;
  }
  const left = solid('Left jamb', [1.26, 1.71, .34], [-1.28, .855, 0]);
  const right = solid('Right jamb', [1.26, 1.71, .34], [1.28, .855, 0]);
  solid('Lintel', [3.82, .42, .34], [0, 1.92, 0]);
  for (const wall of [left, right]) {
    for (const side of [-1, 1]) {
      box(wall, 'Front cladding', [1.22, .044, .016], [0, .63, side * .178], trim);
      box(wall, 'Jamb edge', [.055, 1.69, .023], [wall === left ? .59 : -.59, 0, side * .18], trim);
      box(wall, 'Sensor', [.082, .22, .027], [wall === left ? .50 : -.50, .18, side * .185], light);
    }
  }
  for (const x of [-.49, .49]) {
    box(scene, 'Route marking', [.024, .006, 4.0], [x, .010, 0], light);
  }
  const agent = new THREE.Group();
  agent.name = 'Courier';
  scene.add(agent);
  const body = new THREE.Group();
  agent.add(body);
  box(body, 'Jacket', [.36, .445, .25], [0, .79, 0], suit);
  box(body, 'Harness', [.39, .083, .26], [0, .615, 0], boot);
  box(body, 'Task badge', [.11, .072, .016], [.077, .858, -.132], light);
  box(body, 'Helmet', [.255, .235, .237], [0, 1.105, -.015], suit);
  box(body, 'Visor', [.206, .085, .025], [0, 1.115, -.143], face);

  const arms = [], legs = [];
  for (const sign of [-1, 1]) {
    const arm = new THREE.Group();
    arm.position.set(sign * .21, .985, 0);
    body.add(arm);
    box(arm, 'Upper arm', [.117, .24, .125], [0, -.104, 0], suit);
    box(arm, 'Glove', [.097, .141, .106], [0, -.269, -.013], boot);
    arms.push(arm);
    const leg = new THREE.Group();
    leg.position.set(sign * .108, .55, 0);
    body.add(leg);
    box(leg, 'Trouser', [.148, .421, .152], [0, -.212, .004], boot);
    box(leg, 'Sole', [.159, .10, .236], [0, -.461, -.047], boot);
    legs.push(leg);
  }
  const floorGuides = new THREE.GridHelper(6.8, 13, 0x507999, 0x365575);
  floorGuides.position.y = .013;
  scene.add(floorGuides);
  scene.add(new THREE.HemisphereLight(0xcfeaff, 0x384232, 2.35));
  const top = new THREE.DirectionalLight(0xffe4b5, 3.1);
  top.position.set(3.8, 6, 2.6);
  top.castShadow = true;
  top.shadow.mapSize.set(1024, 1024);
  top.shadow.normalBias = .022;
  top.shadow.bias = -.0002;
  scene.add(top);
  const rim = new THREE.DirectionalLight(0x71e6e0, 1.55);
  rim.position.set(-2.4, 4, -4.5);
  scene.add(rim);

  const ease = (u) => u * u * (3 - 2 * u);
  function sample(time) {
    const u = Math.max(0, Math.min(1, time / duration));
    const envelope = Math.min(1, u * 10, (1-u) * 10);
    const walk = Math.sin(8 * Math.PI * u);
    const x = broken ? .91 * Math.sin(Math.PI * ease(u)) ** 2 : .065 * walk * envelope;
    agent.position.set(x, 0, THREE.MathUtils.lerp(2.11, -2.12, ease(u)));
    agent.rotation.y = -.08 * walk * envelope;
    body.position.y = .014 * envelope * (1 - Math.cos(16 * Math.PI * u));
    body.rotation.z = .026 * walk * envelope;
    for (let i = 0; i < 2; i++) {
      const swing = walk * envelope * (i === 0 ? 1 : -1);
      arms[i].rotation.x = .28 * swing;
      legs[i].rotation.x = -.39 * swing;
    }
  }
  sample(0);
  return { scene, actors: [{ name: agent.name, object: agent }], colliders, sample, duration, fps };
}

export default function door() { return makeDoor(); }
