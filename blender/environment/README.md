# Environment & material presets

Offline, deterministic **Blender** environment preparation stage. It creates housing geometry and physically scoped procedural materials; it does not download assets, require paid credits, call an image model, or fetch image files. Use the resulting **separate** blend as a shot source in the production pipeline. Three.js support is separate; these shader graphs are Blender-native and do not export as procedural glTF materials.

Tested on Blender 4.3.2. Python 3.11+ for the optional external wrapper/test. Input scene must be trusted. The CLI works on the current loaded scene (additive) and does not apply or normalize old transforms. The floor is flat; this is a block-scale exterior builder, not a fully furnished architectural simulator.

## Material set

| Preset | Surface | Meter mapping |
|---|---|---|
| `brick_red`, `brick_brown` | Varied reddish/brown masonry, .215m-wide / .065m-high brick courses, mortar relief | object-local X/Z |
| `plaster_warm`, `plaster_grey` | weathered exterior/interior plaster | world |
| `concrete`, `stone` | mottling, aggregate grain, roughness and normal variation | world |
| `asphalt` | dark granular road surface | world |
| `road_paint` | worn pale road marks | world |
| `paint_taupe` | subdued interior/exterior painted surface | world |
| `wood` | vertical timber grain, for doors | object-local Z |
| `roof_tile`, `roof_slate` | staggered material courses on actual pitched roof geometry | object-local X/Y |
| `metal`, `painted_metal` | subdued rail/frame surfaces | world |
| `window_dark`, `window_warm` | reflective dark and moderately lit **opaque** exterior pane proxies | world |
| `ground` | simple ground-tone surface (not individual blades) | world |

All are Principled BSDF material graphs with physically measured procedural frequencies and explicit bump distances. `Geometry Position` and correctly oriented, unit-world-transform object coordinates are converted to metres using Blender's current `scene.unit_settings.scale_length`. For directional material assignments on existing static meshes, apply scales in Blender **first** and orient local axes to match the table; the validator rejects non-orthogonal/non-unit world transforms (including inherited scale). Do not use these object-local directional presets as an automatic animated-skin texturing solution. Copy a material under a fresh name before artistic edits if you want to preserve the stock preset. No external texture license is needed: original procedural source under the repository MIT license. The textures are shader presets rather than photo scans or bitmap atlas files. If bitmap assets are added later, record provenance, license, dimensions, and physical UV scale.

## Prepare a separate blend

To generate a blank-scene example from scratch:

```sh
blender -b --factory-startup --disable-autoexec --python-expr "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True)" --python-exit-code 2 --python blender/environment/configure.py -- blender/environment/example_street.json street.blend street.report.json
blender -b street.blend -t 4 --python-exit-code 2 --python blender/environment/render_example.py -- street.png
blender -b --factory-startup -t 4 --python-exit-code 2 --python blender/environment/render_material_board.py -- material-board.png
```

For an existing shot (including objects and camera keyframes):

```sh
blender -b original.blend --disable-autoexec --python-exit-code 2 --python blender/environment/configure.py -- my_environment.json prepared.blend prepared.report.json
```

The source file remains unchanged. If you request `lighting` or `camera`, the preparation stage will explicitly change those settings **in the new blend**, so leave them absent / set `lighting: "none"` to preserve the shot's design. Output and report must be new paths in existing directories; the wrapper refuses overwrites and uses an atomic no-clobber hardlink on the output filesystem (e.g. NTFS, ext4). Failure to build produces no successful receipt; resave to a supported filesystem if hardlinks are not available. The report includes exact output/source SHA-256, number of generated objects, house dimensions, openings, material names and any assignment targets.

## Configuration schema 1

An explicit scene config avoids repeated identical houses:

```json
{
  "schema": 1,
  "namespace": "BLOCK_A",
  "seed": 71,
  "road": {"length": 45, "width": 6.4, "sidewalk": 1.65, "markings": true, "streetlights": true},
  "houses": [
    {"id": "Red", "location": [-6, 8.8, 0], "width": 8.2, "depth": 6.6, "floors": 2, "facade": "brick_red", "roof": "roof_tile"},
    {"id": "Plaster", "location": [5, 9.2, 0], "width": 8.0, "depth": 7.1, "floors": 3, "floor_height": 2.85, "facade": "plaster_warm", "roof": "roof_slate", "roof_style": "flat"}
  ],
  "lighting": "dusk",
  "camera":{"position":[21,-4.3,1.8],"target":[0,8.4,3.8],"lens_mm":32}
}
```

Road is centered at the origin along +X/-X; sidewalk and curbs on both sides, a low continuous terrain base, markings, optional lamps. All parameters use **metres** except specified angles, proportions and focal length. House origin is its footprint center at ground Z; unrotated front faces local -Y; use `facing_deg: 180` to face the opposite side of the road. Locations and roof-padded oriented footprints are checked against the road and each other; real building parts include foundation, facade wall thickness, cut-out door/window openings, inset glazing, frames, sill, entrance step, drainpipe, eaves, optional gable or flat roof/parapet. Width, depth, floor count and material selections vary between houses. `window_lit_fraction` in [0,1] and integer `seed` control deterministic warm/dark window assignment and gable pitch variation; these are visually modest window proxies, not actual room lights. Road length 12–250m, width 3.2–12m; 0.9–3m sidewalk. Up to 30 houses, width 4.8–20m, depth 4–16m, floor height 2.6–3.8m, floors 1–4. Namespace/house IDs are distinct safe names of at most 16 characters, not filesystem paths. Unknown fields, invalid types, non-finite quantities, conflicting namespaces, missing exact mesh targets, overlapping footprints and incompatible material assignments fail validation before construction. `overcast` and `dusk` use broad, neutral/low-saturation sun and ambient lighting, not default neon, and `none` leaves existing lighting/camera unchanged unless explicitly requested.

Material-only use against an existing static house/wall:

```json
{
  "schema": 1,
  "namespace": "HOUSE_MATS",
  "assign_materials": [
    {"object": "FrontWall", "preset": "brick_red"},
    {"object": "KitchenWall", "preset": "paint_taupe"},
    {"object": "Sidewalk", "preset": "concrete"}
  ]
}
```

Each exact selected object gets one fresh tagged material assignment replacing its previous slots in the new blend; copies shared mesh data rather than altering other objects using the same mesh. This is intentionally opt-in and not an automated material classifier. No old files are replaced.

## Link additional tools with the existing production adapter

A reviewed local Python orchestrator may register the explicit adapter; the manifest cannot supply executable names or commands.

```python
from pipeline.produce import StageRegistry
from blender.environment.adapter import environment_adapter
registry = StageRegistry()
registry.register("environment", environment_adapter)
result = registry.run_chain(["environment"], {"environment": {
    "source": "shot-original.blend",
    "config": "my_environment.json",
    "output": "shot-environment.blend",
    "report": "shot-environment.report.json"
}})[0]
# result["ok"] must be true. Generated blend is hash-verified.
# Use result["blend"] as the reviewed shot source in the production project.
```

For an explicit next stage, verify the artifact paths and hashes in `context["previous"]`. The external wrapper uses fixed argv without a shell, selects Blender from PATH or a trusted Python keyword, disables automatic script execution, and read-backs source and output hashes. Existing source trusted only; not a file sandbox. `check`, `preview`, and `approve` in the production pipeline remain required before final render. Rebuilding an environment creates a new source hash and invalidates the appropriate shot cache. Separate house/street prep does not auto-generate navigation, terrain, trees, furnished interiors, distant city skyline, weather, collisions or artistic shots. Geometry collision/lighting continuity are still separately inspected in each film.

## Test

```sh
blender -b --factory-startup --python-exit-code 2 --python blender/environment/test_environment.py
python blender/environment/test_cli.py
```

Tests check 17 actual PBR graphs, meter-scale brick courses and centimetre-unit scene dimensions, house variety and dimensions, actual ray-cast through recessed opening, deterministic object locations, rejection on wrong config/overlapping houses or road intrusion, invalid material/scale/target, shared-mesh nonmutation, saved .blend reload, SHA-256 source preservation, no overwrite and refusal of invalid outputs, plus real Blender invocation through the existing StageRegistry chain with a downstream verified hash. The optional material inspection board and example street render demonstrate actual shaded results. This is a credible baseline with reusable configuration, not a claim of photorealism.
