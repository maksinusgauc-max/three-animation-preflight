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
