# Three.js Animation Preflight

**Catch character-through-wall mistakes before you spend time rendering.** Scan a Three.js animation, get the first bad frame and the object pair, and block your export if the check fails.

![Blocked and clear doorway compared side by side](demo/preview.gif)

## Try the doorway demo

Requires Node.js 20+. From this repository:

```sh
npm ci
npm test
node bin/preflight.mjs examples/door.mjs
node bin/preflight.mjs examples/door-broken.mjs
```

The open doorway passes. The blocked doorway reports a collision and exits with status 1. Add `--json` for a structured report. To see both paths, run `python3 -m http.server 8000` and open [the local demo](http://localhost:8000/demo/).

## Check your scene

Export a configuration from a trusted local JavaScript module. Keep the animation and export in separate steps; the scanner calls `sample` at fixed points and does not start your renderer.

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
  duration: 2,               // seconds
  sample(time) {
    actor.position.x = -2 + 2 * time;
  },
};
```

```sh
node bin/preflight.mjs preflight.config.mjs --json
```

The CLI runs your module as Node.js code; pass only modules you trust. Use `--fps 60` to sample at finer intervals. Exit codes: 0 = clear, 1 = collision, 2 = invalid input or runtime error. In a script, run your render command only if preflight exits successfully.

## API

```js
import { scanAnimation } from './src/index.mjs';

const report = scanAnimation(config);
if (!report.ok) throw new Error(JSON.stringify(report.hits[0]));
```

- `sample(time, frame)` must set the pose for the given time; do not advance it by a fixed delta. The scan includes the exact end of the clip.
- `actors` may be Three.js groups or meshes. Use meaningful names so reports are actionable.
- `colliders` are explicit box meshes, not automatically inferred from the scenery. Model a doorway as two side colliders and a header, rather than a single wall box.
- `tolerance` defaults to 0.004 in local collider units; `maxHits` limits reported hits, not the entire scan.
- Reports include `ok`, `framesChecked`, `truncated`, and `hits`. A hit includes `frame`, `time` in seconds, `actor`, `collider`, and `triangle`.

## Check characters against each other

Set `actorPairs: true` and register at least two actors. You can use it by itself (no static colliders) or in addition to the doorway check. Pair checks use conservative world-space boxes per visible mesh, after applying the current skin/morph pose. With `pairClearance: 0.02`, a pair of parts closer than 0.02 world units is flagged. This can deliberately report a near miss rather than allow clipping.

```sh
node bin/preflight.mjs examples/actors-crossing.mjs --json
```

Set `substeps: 4` to sample four poses per video frame at the chosen FPS; the scan includes the exact clip end. Fractional frame numbers (e.g. 52.5) indicate in-between samples. `framesChecked` counts all sampled poses. Actor-pair hits add `type: "actor-pair"`, `otherActor`, `parts` and `gap`.

## Limits

This is a **sampled check**, not a physics engine. A hit between sample times may be missed. It checks actor mesh triangles against designated static boxes, not arbitrary prop meshes or collisions with unregistered objects. Actor-pair mode conservatively checks world-space bounds for each mesh; it is not exact triangle–triangle collision and does not check self-intersection. A static box completely enclosed by a larger actor mesh can be missed when no actor triangle enters it. The scan changes the scene pose; reset it before reusing the same instance for rendering.
