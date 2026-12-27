# Three.js Animation Preflight

**Production pipeline:** [Modular Blender film-production pipeline](pipeline/README.md). Check short independent shots, inspect sampled motion previews, render only missing or changed frames, assemble and verify the completed film. Includes an explicit local Python adapter contract to connect further tools. Existing Three.js animation and GLB APIs remain unchanged. Includes [environment and materials](blender/environment/README.md), [CC0 human identity bank](blender/characters/README.md), [ready-made humanoid motion clips](blender/motion_clips/README.md), and a [practical existing-tool-first workflow](pipeline/TOOLCHAIN.md). See [0.10.0 character motion profiles](blender/motion_profiles/README.md) for mapped joint constraints, foot contacts and root motion preflight.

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

## Intentional surface contact (scene modules)

Add an explicit contact probe at the palm or fingertip and choose the **surface
mesh** it should touch. The probe is an Object3D origin (a point by default, or
a sphere of the given radius). Orientation comes from the mesh triangle winding;
for an open vest or wall, choose outward-facing triangles. All lengths are world
units. This is separate from box/actor checks and is not available in the GLB
studio or raw GLB CLI mode.

```js
surfaceContacts: [{
  name: 'Right palm',
  probe: palmMarker, surface: jacketMesh,
  radius: 0.025, contactMin: 0, contactMax: 0.005,
  active: time => time >= 0.7 && time <= 1.5,
}]
```

No `actors` entry is necessary in a contact-only scene module. By default the
contact is required at all sampled times. Active samples outside the contact
band are reported as `surface-contact` hits: `penetrating` (negative gap),
`floating` (positive gap outside the requested band), or `ambiguous` (near-tied
faces disagree on the side). Valid contacts do not create failure hits.
`measureSurfaceContact(surface, point, options)` exposes the state, signed gap,
nearest world point, outward triangle normal, and triangle index for one pose.

Use `suggestSurfaceContact` to get a **suggestion**, not to mutate the rig:

```js
import { suggestSurfaceContact } from 'three-animation-preflight';

const result = suggestSurfaceContact(jacketMesh, palmWorldPosition, {
  radius: 0.025, contactMax: 0.005, targetGap: 0.002, maxCorrection: 0.05,
  previousOffset: lastActualOffset, maxOffsetChange: 0.01,
});
// result.target is a world-space IK target; result.after is a fresh measurement.
// result.reached is false when the bound or temporal limit keeps it off the surface.
```

Allow at most `maxOffsetChange` per call and pass the previous offset only when
sampling in order. Convert an allowed per-second speed to per-sample distance
using the actual time step; reset at cuts or timeline seeks. If the previous
offset was outside the current hard bound and both limits cannot hold, the hard
bound takes priority, `limitsConflict` is true, and `reached` is false.

```sh
node bin/preflight.mjs examples/hand-contact.mjs --json           # exit 1
node bin/preflight.mjs examples/hand-contact-corrected.mjs --json # exit 0
```

The helper uses world-space triangle positions from Three.js
`getVertexPosition()` to include skeletal pose and built-in morphs.
It does **not** do IK, full hand/cloth collision, self-collision, continuous
collision, global solid inside/outside, or custom shader displacement. One
probe can pass while the wrist, fingers, or sleeve intersect; add separate
probes where needed and validate the animation after applying any IK target.
This samples a single triangle mesh with a linear face search. Avoid using a
full-resolution character or inconsistent, self-intersecting surfaces when a
lower-resolution posed contact patch would suffice.

## Blender production preflight (optional)

For Blender projects, run the separate [surface and camera gates](blender/README.md) on trusted local scenes before rendering. They check actual evaluated mesh geometry, explicit contact coverage and camera cut continuity; no Python service, upload, or render credits required. The Three.js API remains independent.

## Production workflow

1. Establish the scene and explicit shot manifest.
2. Fit poses; use [bounded contact alignment](blender/alignment/README.md) where a compatible controller exists.
3. Run geometry and camera gates, then render a short motion test; review artistic quality.
4. Render approved shots and evaluate the export with [technical media preflight](media/README.md).

All three gates are local. The solver and numeric checks cannot guarantee acting, composition, sound, or style.

### Blender model-size / proportion gate
The offline Blender evaluator also supports optional rotation-invariant local/world scale and shear checks plus authored landmark distances (object origins, pose-bone joints, evaluated mesh vertices). It can flag a stretched sleeve or limb before expensive rendering even when the older rig-offset gate passes. Intentional scaling ranges can be explicitly exempted. See [configuration and examples](blender/README.md#model-size-and-limb-proportion-gate-optional). This detects violations; it does not automatically rescale meshes or correct rigs.

### Blender anatomical-region gate

For labelled human assets, use an explicit, independently calibrated [anatomical-region profile](blender/README.md#anatomical-region-profile-gate-optional). It guards evaluated regional dimensions, neutral bilateral symmetry, anatomical landmark lengths, bidirectional seam-loop coverage and selected nonadjacent surface/topology constraints. Required missing labels fail; optional omitted regions are reported. This is measurable preflight, not anatomy recognition or automatic repair. Use a separately inspected, versioned reference for each intended body type and combine it with visual QC.
