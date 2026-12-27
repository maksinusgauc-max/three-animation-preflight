# Blender surface preflight (local)
An offline render gate for Blender 4.3.2. No external services. It evaluates the scene at every explicitly selected frame, including the exact end if the step skips it. It does not save or rewrite the input blend.

```sh
blender -b trusted.blend -t 2 --python preflight.py -- config.json report.json
# Exit 0 pass, 1 quality-gate failure, 2 invalid input/runtime exception.
blender -b -t 2 --python-exit-code 2 --python test_preflight.py
```

Use only trusted blends. Run the same gate before rendering and after animation fixes; do not infer clearance from a single preview still. Check high-resolution final geometry separately (remove disable_modifiers and adjust thresholds for the actual evaluated geometry).

### Configuration
`mesh`: object name. `frames`: inclusive integer start/end, optional positive step. `parts`: vertex-group labels based on lists of prefixes, suffixes and/or complete names. Selectors are AND across categories, OR within each category. Unmatched groups belong to other. The dominant sum of weights labels each vertex; faces qualify when at least min_part_face_vertices (default 3) vertex labels agree. Triangular faces require all three by default. A label overlap is rejected. Empty labels are errors.
`disable_modifiers`: explicitly disable named viewport modifiers **in memory only** for cheaper base-cage gates, and report these choices.
`contacts`: each directed pair a->b; optional integer start/end limits requirement. A source vertex within max_gap of the nearest target triangle counts toward min_count and min_fraction. Both minima must be met. Set min_count:0 and omit min_fraction for intersection-only checks. BVH overlap triangle/polygon pair count must be <= max_intersections. The signed gap is negative when the nearest point is behind its oriented face normal. Optional min_signed_gap enables that local sign gate; omitted for open/concave articulated targets whose distant nearest surfaces might have opposite normals. This is not a solid signed-distance field and not a reliable global inside/outside test. Contact does not imply anatomy, grip, or broad contact area. Validate several source parts for full palm/finger coverage or choose suitable min_count/fraction at chosen mesh density.
`ground`: min world Z clearance threshold. `bounds`: max_edge and max_size (world XYZ extents).
`rig`: evaluated armature object and max_drift; maximum element change in relative world transform from first sample checks static geometry/rig offset **drift**, not initial bind correctness or bone deformation. Compare initial relative transform separately for a rig that was misaligned at frame 1.

All distances use world units (SCP project uses metres). This is a sampled evaluator, not swept collision, solid containment, IK or auto-correction. Coplanar faces and shared seam vertices can overlap by construction. Use nonadjacent part pairs; inspect false positives and never lower thresholds solely to make a failing render pass. Coverage is per vertex, not surface area. Subdivision changes density and vertex weights. The report includes raw minima/counts, part labels, frame, violations and mesh resolution. Check camera or audio separately.

### SCP integration
`scp096-base-cage.example.json` selects both hands and head on the continuous anatomical mesh. It gates the held-hand range 145–217; at least two vertices per hand within 3 mm, zero BVH overlap with head/other hand, ground clearance at least -2 mm, max edge 120 mm, extents [2.5,2.5,3.5] m, relative transform drift 1e-4. This intentionally tests base cage to match the contact rig, not render subdivision. Scenes are user-owned and not distributed with this tool.

### Camera timeline gate
`camera_preflight.py` checks a scene against an explicit shot manifest. It rejects missing cameras, gaps, overlaps, missing or wrong cut markers, unexpected camera cuts, mismatched active cameras at each shot's first/last frame, and non-finite transforms.

```sh
blender -b trusted.blend -t 2 --python camera_preflight.py -- shots.json camera-report.json
blender -b -t 2 --python-exit-code 2 --python test_camera_preflight.py
```
Example manifest: `[{"start_frame":1,"end_frame":72,"camera":"Evidence"},{"start_frame":73,"end_frame":144,"camera":"Alarm"}]`. The ranges must cover the scene's actual frame_start through frame_end, inclusive, with exactly one bound camera marker at each start. Deliberate cuts must be explicit. This checks editing continuity, not artistic composition, occlusion, image quality, or audio sync.

### Verified on a real study scene
With the same base-cage configuration over 73 sampled frames, the original scene failed 146 hand-contact requirements, and the revised scene passed them with zero designated BVH intersections. Contact was minimal (2 near vertices on one hand, 5–6 the other), not palm-wide. The revised six-shot 336-frame storyboard also passed the camera gate. Private source scene not included. These checks do not guarantee subjective animation quality.

### Optional bounded contact alignment
Use the [alignment helper](alignment/README.md) when a pre-existing independent EMPTY/IK target actually moves the contact marker. It saves a separate blend only after the baked point-contact result passes. It does not solve general anatomy, mesh-wide collisions, or create rigs. Re-run full geometry and camera preflight on the new file, and inspect a short motion test before full rendering.

### Model-size and limb-proportion gate (optional)

Add a `proportions` block to the same `preflight.py` config. It checks evaluated poses before rendering, independently of collision and the older world AABB/rig drift checks. It is intentionally opt-in: silhouettes and bounding boxes can legitimately change when a character bends.

```json
{
  "mesh": "CivilianMesh",
  "frames": {"start": 1, "end": 120, "step": 1},
  "proportions": {
    "reference_frame": 1,
    "scales": [
      {"name":"body world size","object":"CivilianMesh","space":"world"},
      {"name":"rig local scale","object":"CivilianRig","space":"local",
       "expected_axes":[1,1,1], "rel_tolerance":0.002}
    ],
    "segments": [
      {"name":"upper arm length",
       "a":{"object":"CivilianRig","bone":"upper_arm.R","point":"head"},
       "b":{"object":"CivilianRig","bone":"upper_arm.R","point":"tail"},
       "abs_tolerance":0.003, "rel_tolerance":0.01},
      {"name":"forearm length from explicit landmarks",
       "a":{"object":"ElbowMarker.R"}, "b":{"object":"WristMarker.R"},
       "expected":0.27, "abs_tolerance":0.003, "rel_tolerance":0.01},
      {"name":"sleeve deformation",
       "a":{"object":"CivilianMesh","vertex":42},
       "b":{"object":"CivilianMesh","vertex":117},
       "abs_tolerance":0.003, "rel_tolerance":0.01}
    ]
  }
}
```

All names, vertex indices and expected dimensions in this example are placeholders: use the actual mesh/rig and an approved pose. **No automatic fixing or auto-rescaling.**

- `reference_frame`: explicit integer frame; defaults to the first sampled frame. It can be outside the sampled interval. A reference only proves the measured baseline: set a known `expected` length or `expected_axes` if the reference pose may already be wrong. Choose stable, nonzero anatomical lengths.
- `scales`: the lengths of the three transformed local basis vectors plus their three normalized pairwise dot products (shear), not world-axis extents. A rigid translation or rotation of the object in world space preserves these measurements. `space:"local"` measures the evaluated object's `matrix_basis` (authored transform, excluding parent/constraint world effects); `space:"world"` measures the evaluated world transform, including parenting and constraints. Use both when appropriate. Rotating a child inside a nonuniformly scaled parent can genuinely deform it; the world gate can flag that. Scale checks are magnitude-based, not a handedness/reflection sign check.
- `segments`: Euclidean world-space distance between two authored points. Each point is either an object origin, an evaluated armature bone head/tail, or an evaluated mesh vertex by index. Bone points map through the armature world transform. Vertices are checked after enabled modifiers and shape keys; their indices must identify the same anatomical landmark at every pose. A vertex count/edge count/face count change errors out; identical counts do **not** prove stable topology or indices. Do not select points whose separation naturally changes with joint flexion (for example opposite sides of a folding joint). For segment lengths choose two landmarks on the same anatomical limb region.
- `abs_tolerance` and `rel_tolerance`: pass if the absolute deviation is <= max(absolute tolerance, reference magnitude × relative tolerance). Defaults are 0.001 units (scale factor for transforms, world units for segments) and 0.005 (0.5%). `shear_tolerance` is an absolute normalized dot-product deviation, default 0.005. Degenerate reference values fail as invalid input.
- Intentionally animated scale/length: set `enabled:false` on an entire named rule, or supply `exclude_frames:[[48,72]]` (inclusive integer ranges) per rule. Exclusions do not alter the reference, so deviation outside the allowed range still fails. Reference calculation remains mandatory for an enabled rule. No blanket global exemption.
- Reports include the chosen reference, active rules/exemptions, disabled rule names, raw measurements by frame and violations with rule name, measured value, expected value, tolerance, component, object(s) and endpoints. The existing CLI exit contract remains 0 pass / 1 gate failure / 2 invalid input. A missing or out-of-range landmark is invalid configuration/runtime, not a passing check.
- For correction, an animator can remove unintended scaling keys, disable stretch on an applicable IK constraint, fix the shape-key animation/weights or adjust the authored pose. Re-run the same guard without changing the reference or thresholds simply to pass. The guard cannot infer unknown human proportions, ensure topology correspondence, or certify every part of a mesh from a handful of landmarks; use contact, geometry, and visual inspection together.

Run the deterministic regression and generate a disposable fixture for CLI integration testing:

```sh
blender -b -t 1 --python-exit-code 2 --python blender/test_proportions.py
blender -b -t 1 --python-exit-code 2 --python blender/make_proportion_fixture.py -- /tmp/proportion-test
blender -b /tmp/proportion-test/proportion-fixture.blend -t 1 --python blender/preflight.py -- /tmp/proportion-test/fail.json /tmp/proportion-test/report.json
# expected exit 1: a shape key stretches the explicit sleeve landmarks by 0.23 units
```

### Anatomical-region profile gate (optional)

A generic, authored **anatomy** block complements the preceding proportion and contact guards. It is not a scanner that recognizes people, a model generator, a rig fixer, or a universal human-proportion standard. Use a visually inspected, correctly scaled reference asset of the intended body type; record its revision, units, labels and explicitly measured expectations in a versioned profile. Do not calibrate against the distorted target being inspected. Reuse that frozen profile on the target scene. The `profile` string records provenance but cannot authenticate artist approval; the reviewer must verify the reference. Measurements do not auto-learn from the target or adjust tolerances to force a pass.

The **[template](anatomy.example.json)** lists common anatomical regions (head, neck, torso, shoulders, upper arms, forearms, wrists, palms, ten fingers, thighs, shins, feet and separate example seam/distal groups). Replace every example object, bone, group, numerical expectation, axis, orientation and tolerance with the approved asset's values; the template is not calibrated for any particular human and is not expected to pass on an unlabelled mesh. Each region is a real selection: only metrics declared for that region are checked, so presence alone does not certify its shape. Stylized, adult, child and deliberately asymmetrical characters need their own profiles. Do not apply a human profile to nonhuman monsters.

```json
{
  "mesh": "Body",
  "frames": {"start": 1, "end": 120},
  "anatomy": {
    "profile": "Approved asset revision and measurement provenance",
    "rest_frame": 1,
    "regions": [
      {"name":"neck","object":"Body","groups":["neck"],
       "min_vertices":16, "frame":{"object":"NeckBasis"},
       "measurements":[
         {"name":"posterior neck extent","axis":"y","kind":"max",
          "expected":0.065,"abs_tolerance":0.004,"rel_tolerance":0.025,"scope":"rest"}
       ]},
      {"name":"shoulder seam torso","object":"Body","groups":["shoulder_torso_seam.L"],"min_vertices":8},
      {"name":"shoulder seam arm","object":"Sleeve","groups":["shoulder_arm_seam.L"],"min_vertices":8}
    ],
    "pairs":[
      {"name":"left shoulder continuity","a":"shoulder seam torso","b":"shoulder seam arm",
       "seam_max_distance":0.003,"seam_min_fraction":0.95}
    ]
  }
}
```

- **Region presence**: `regions` list names must be distinct. Each maps one mesh object and one or more exact vertex-group names. The union of vertices with individual group weight >= `min_weight` (default 0.5) is sampled from evaluated geometry; each listed group must exist **and contribute a selected vertex**. `min_vertices` defaults to 3. Region groups may share boundary vertices legitimately. Missing required objects/groups/coverage are quality violations (exit 1). `required:false` explicitly permits a missing region and records a skip and dependent skipped rules; omit irrelevant optional rules rather than treating a skip as a pass. A malformed config or non-mesh object is invalid (exit 2). Region presence is checked at the rest frame and every sampled frame.
- **Dimensions**: `measurements` have a unique rule name, axis `x|y|z`, kind `span` (projected max minus min), `min` or `max` (signed extrema relative to the reference frame's origin), **explicit finite expected** and tolerances. `frame` is an object origin and local axes (default the region mesh); optionally supply a pose bone, e.g. `{"object":"Rig","bone":"neck"}`. The chosen evaluated axes must be orthogonal and nondegenerate. Lengths use world units; orientation frames are normalized, so a scaled mesh is not normalized away, and rigid rotations do not inflate dimensions. The signed posterior neck extent requires an anatomically appropriate neck anchor and orientation; global bounding-box measurements in a bending pose are not stable. `scope:"rest"` evaluates only the explicit neutral frame, while default `"all"` also evaluates every sampled frame. Select a bone-attached frame and dimensions appropriate to motion; legitimate folding and muscular deformation may require rest-only dimensions or their own authored tolerances.
- **Neutral bilateral symmetry**: `symmetry` pairs two known region names with a common reference `frame`, reflection `axis` (default x) and signed `plane` coordinate (default 0). It compares their projected extents and reflects their bounding-box centers, all in this neutral coordinate frame, not world AABB or a moving pose. The expected difference is zero; relative tolerance uses the larger region span as a scale. This is coarse regional symmetry, not full point correspondence. If a valid design is asymmetric, omit that particular symmetry rule and retain its calibrated independent dimensions.
- **Landmark distances**: `segments` use explicit expected positive distances and object origin, evaluated pose bone head/tail or evaluated mesh vertex endpoints (same schema as the proportion guard). The rest frame and all-scope samples use the unchanged expectation. Evaluated indexed topology connectivity (edges, loop vertex indices, face loop boundaries and counts) is checked against the rest mesh for vertex endpoints; reordering/changed topology fails invalid input rather than silently treating a new index as the same landmark. Even equal connectivity cannot prove semantic landmark correspondence: choose stable authored indices and the same topology/version. For an explicit seam landmark match, use a small expected distance above zero, or the coverage gate below for coincident boundaries.
- **Seam coverage**: for a pair of dedicated small seam-loop groups, `seam_max_distance` (world distance) and `seam_min_fraction` (default 1, in (0,1]) require **both** directed fractions of vertices whose nearest opposing seam vertex is within the distance threshold. Reports include near/total counts, max sampled distance and threshold. This does not require full faces; exactly shared vertices in a continuous body are valid. A single contact point cannot conceal a mostly detached seam. Choose loops on either side of the intended interface, not the entire torso and arm; thresholds must reflect sampling density. Nearest-neighbor coverage is not one-to-one pairing and can miss under-sampled holes or buckling; use dimensions, known topology, landmarks and render inspection together.
- **Surface pair checks**: `pairs` may also use `min_gap`, `max_gap` and/or `max_intersections`. Gap is **minimum sampled vertex-to-opposing-triangle** distance across both directions (zero for BVH overlaps); a single shared/contact point can satisfy max_gap, so use seam coverage for seam assurance. Only polygons whose vertices all belong to the region participate, avoiding implicit adjacent-face coverage. Surface gap/overlap needs fully labelled faces. BVH overlap is a count of reported polygon pairs, not reliable signed penetration volume; touching coplanar faces and shared seams may overlap. Only check nonadjacent or purposely separated surfaces with calibrated max_intersections; do not enforce finger separation in clenched/contact poses.
- **Topology controls**: for two regions of the same mesh, `max_shared_vertices` limits selected vertices shared by both labels and `max_bridge_edges` counts evaluated edges directly connecting their exclusive selected vertex sets. Use distal finger segments away from their natural webbing and palm; preserve legitimate shared group/edge boundaries when configuring adjacent joints. These checks detect some fused/intersecting or missing labelled digits but cannot count an arbitrary unlabelled mesh's fingers or diagnose all morphology. For distinct mesh objects, only the surface/coverage tests are meaningful.
- Tolerances are nonnegative and every dimension/segment requires an expected value; measured deviation is permitted up to max(absolute tolerance, relative tolerance × absolute expected). Default absolute is 0.003 world units; relative 0.02. For mirrored region metrics relative tolerance uses the larger span. Adjust for asset scale and intended morphology independently of failures. The rest checks are mandatory even if `frames` skips the neutral pose. All checks are sampled, not swept collision.
- The report adds profile/region/rule metadata, `anatomy_rest` and per-frame `anatomy` records (including explicit skips), plus violations with component/value/expectation/limit. CLI exit contract stays 0 pass / 1 gate failure / 2 invalid input. No file is rewritten. Legacy configs without `anatomy` behave unchanged. Both legacy and new checks may be enabled together; a failure in either fails render preflight. Always perform visual QC, rig/skin weighting and camera checks: no handful of region metrics certifies a complete anatomical mesh.

```sh
blender -b trusted.blend -t 2 --python blender/preflight.py -- anatomy-calibrated.json anatomy-report.json
blender -b -t 1 --python-exit-code 2 --python blender/test_anatomy.py
python blender/test_anatomy_cli.py
```

### Character movement and rig settings

Use the independent [motion module](motion_profiles/README.md) for evaluated joint swing/twist, angular speed, bone length, planted foot drift/height, root motion and explicit no-stretch checks. Opt in using `motion_configs` in the production manifest; settings copy command can apply calibrated local Euler limits and disable mapped IK stretch, saving only when the motion gate passes. The module does not generate walk/run clips or identify an unknown rig automatically.

### Existing assets for production

Use the [character identity bank](characters/README.md) (four CC0-based skinned humans), [motion clip pack](motion_clips/README.md) (four verified CC0 FBX actions) and [environment materials/street module](environment/README.md), then run the production pipeline. They are separate reusable preparation steps, not an automatic retargeting or content generation engine.
