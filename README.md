# Three.js Animation Preflight

## 0.3.0 · Check your own GLB

Open the standalone **preflight.html** in a recent desktop browser. It works offline and processes the selected file on this device. Choose a clip and two independent mesh nodes or groups. Select a sampling rate, run the scan, scrub the highlighted ranges, switch projection or export JSON. The Russian-language studio ships with a built-in two-clip example. To rebuild it from source, run `npm ci`, then `npm run studio`.

The CLI accepts the same files without a scene module:

```sh
node bin/preflight.mjs scene.glb --list
node bin/preflight.mjs scene.glb --a 0 --b 1 --clip 0 --fps 24 --substeps 2 --json
```

Use the numeric IDs from --list. Zero-based IDs depend on the imported hierarchy. Exit 1 flags possible contacts, including touching bounds. The optional CLI setting --clearance uses scene units and defaults to zero. The terminal sample is clamped to the clip end. Timestamps are authoritative for partial frames. The scan compares world-axis-aligned bounds of individual meshes. The studio shows the combined projected bounds for each selection. Overlap in a projection alone cannot establish contact in 3D.

Use trusted GLB 2.0 files with an embedded binary buffer and uncompressed triangles, up to 64 MiB and 20,001 poses. Choose the default scene and bake transforms or skeletal motion into clips before export. Textures are ignored. Draco, meshopt, GPU instancing and animation pointers are unsupported. Avoid huge meshes or clips with many parts. Bounds can overlap when surfaces do not. This feature does not test self-collision, resolve contacts or guarantee continuous clearance.

**Catch characters clipping through walls or each other before you render.**

Scan a Three.js animation at sampled poses. Get the first bad frame, timestamp and names of the colliding objects; fail a render or export pipeline before wasting time on bad footage.

[Try the interactive demo](https://maksinusgauc-max.github.io/three-animation-preflight/) · [MIT license](LICENSE)

The demo uses WebGL when available, with an interactive top-down fallback for browsers without WebGL.

![Actual preflight comparison: the broken doorway fails at frame 31, the corrected trajectory passes all 73 sampled poses](demo/preview.gif)

## Quickstart

Requires Node.js 20+. Clone the repository and run these two examples:

```sh
git clone https://github.com/maksinusgauc-max/three-animation-preflight.git
cd three-animation-preflight
npm ci
node bin/preflight.mjs examples/door.mjs --json
node bin/preflight.mjs examples/door-broken.mjs --json
```

The corrected doorway passes (exit 0; 73 sampled poses). The broken trajectory fails (exit 1). Its actual JSON report begins:

```json
{
  "ok": false,
  "framesChecked": 73,
  "truncated": false,
  "hits": [
    {
      "frame": 31,
      "time": 1.2916666666666667,
      "actor": "Courier",
      "collider": "Right jamb",
      "triangle": 0
    }
  ]
}
```

Only the first hit is shown here. The example reports 10 hits in total.

## What it checks

- Actor mesh triangles against explicitly registered box colliders (including transformed boxes).
- Optional actor-to-actor checks, using conservative per-mesh bounds after skinning and morph targets.
- Extra samples between render frames via `substeps`, including the exact end of a clip.
- Human-readable or JSON reports; nonzero exit codes suitable for build scripts and render pipelines.

The scanner does not need a browser, renderer or GPU. It executes trusted local scene modules as JavaScript.

## Use it with your scene

Keep pose sampling separate from rendering. Export a configuration with a deterministic `sample(time, frame)` function that sets the pose for a given timestamp.

```js
// preflight.config.mjs
import { BoxGeometry, Mesh, MeshBasicMaterial, Scene } from 'three';

const scene = new Scene();
const actor = new Mesh(new BoxGeometry(0.5, 1.7, 0.5), new MeshBasicMaterial());
const wall = new Mesh(new BoxGeometry(0.2, 3, 3), new MeshBasicMaterial());
scene.add(actor, wall);

export default {
  scene,
  actors: [{ name: 'actor', object: actor }],
  colliders: [{ name: 'wall', object: wall }],
  fps: 24,
  duration: 2, // seconds
  sample(time) {
    actor.position.x = -2 + 2 * time;
  },
};
```

```sh
node bin/preflight.mjs preflight.config.mjs --json
```

The CLI exits `0` for clear, `1` for collisions and `2` for invalid input or runtime errors. Use `--fps 60` for finer sampling; your render command should run only on exit `0`.

Or call the API directly:

```js
import { scanAnimation } from './src/index.mjs';

const report = scanAnimation(config);
if (!report.ok) throw new Error(JSON.stringify(report.hits[0]));
config.sample(0, 0); // reset before rendering
```

## Actor pairs and options

Enable `actorPairs: true` and register at least two actors. This mode can run without static colliders. Set `pairClearance: 0.02` to also flag parts within 0.02 world units; intentionally conservative near-miss reporting is useful for animation checks.

```sh
node bin/preflight.mjs examples/actors-crossing.mjs --json
```

- `actors`: named Three.js groups or meshes.
- `colliders`: named box meshes. Model an opening as separate boxes for the jambs and lintel.
- `substeps: 4`: sample four poses per render frame (fractional frame numbers identify in-between poses).
- `tolerance`: defaults to 0.004 in local collider units.
- `maxHits`: limits the number of hits returned, not the number of poses checked.
- Pair hits include `type: "actor-pair"`, `otherActor`, `parts`, and `gap`.

## Limits

This is a **sampled collision checker**, not a physics engine or an automatic animation fixer. It can miss contacts between samples, unregistered objects, arbitrary non-box collider shapes, and a box fully enclosed by an actor with no mesh triangle entering the box. Actor-pair mode uses per-mesh bounds, not exact triangle-triangle or self-intersection checks; false positives are possible. Intentional contacts may need appropriate collider choices or tolerance. A scan changes the scene pose; reset before rendering.

## Development

```sh
npm test
python3 -m http.server 8000
```

Open [the local interactive demo](http://localhost:8000/demo/) to inspect broken and corrected trajectories side by side. Tests cover CLI exit codes, deformation, transforms, tolerance, actor pairs, and between-frame collisions.

If you use Three.js to generate animations, feedback is welcome: [open an issue](https://github.com/maksinusgauc-max/three-animation-preflight/issues) with a reproducible example of a clipping problem you need to catch.
