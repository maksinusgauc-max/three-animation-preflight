# Blender contact alignment (local)
Blender 4.3.2; uses evaluated mesh triangles and adjusts a named, unconstrained EMPTY controller in its parent space. No renderer or paid services. This is a narrow contact-target helper, not full inverse kinematics or whole-hand collision resolution.

```sh
blender -b trusted-source.blend -t 2 --python align.py -- example_config.json separate-new-output.blend report.json
# Exit 0 success and a new blend saved; 1 contact cannot be solved within limits (no blend saved); 2 input/runtime error.
```

JSON config:
* target: EMPTY controller, ordinary object parenting; existing action is copied, not edited in place. No target constraints, NLA tracks, drivers or delta location allowed.
* probe: name of a marker defining a contact point. It may be a child of target or respond indirectly to a rig's IK controller. The selected target must actually move the probe. A nonresponsive rig fails the measured gate.
* surface: independent evaluated mesh, consistently outward-facing triangle winding, not in the controller/probe hierarchy. Must not be indirectly driven by the controller; authors must check this separately. Surface morph and pose are evaluated at each frame.
* radius: radius of a virtual sphere centered on the marker, default 0 for point contact.
* min_gap / max_gap: allowed nonnegative signed surface clearance after subtracting radius (world units); target_gap within this band.
* max_correction: offset norm from the original authored target pose; max_step: maximum change of offset per integer sample, including first sample from zero.
* frames: start/end inclusive integer samples, max 2001, every frame checked.

A local nearest oriented triangle defines the signed gap; near-equal nearest faces with contradictory side signs are refused. Open/self-intersecting surfaces can yield misleading local sign, so choose the relevant isolated outward-facing patch. This is not a global inside/outside test.

The solver takes bounded iterative steps, measuring the evaluated probe after each control update. It captures baseline locations before baking; original action remains untouched. Only when every sampled frame is in the contact band, it creates/copies the action and inserts linear location keys at every sampled frame, then measures the baked animation again. Failed solves restore the original action and location, never saving a separate blend. Always set a new output path. Original scene on disk is never rewritten. The selected control may influence other body parts and adjacent animation outside the specified window; **review the full resulting motion**. No continuous clearance, limb articulation, arm reach guarantee, collision coverage or automatic rig generation. Run Blender preflight on multiple anatomical regions and render a preview before shipping. Explicit vertex-group test/area coverage not supported by this helper; use Blender Preflight for that.

## Reproducible tests
```sh
blender -b -t 2 --python-exit-code 2 --python test_align.py
blender -b -t 2 --python-exit-code 2 --python make_fixture.py -- /tmp/align-demo.blend
blender -b /tmp/align-demo.blend -t 2 --python align.py -- example_config.json /tmp/align-demo-fixed.blend /tmp/align-report.json
blender -b /tmp/align-demo-fixed.blend -t 2 --python-exit-code 2 --python verify_fixture.py
```
Fixture generation creates only synthetic planes and empties. No asset files shipped. Tests include transformed parent, floating and penetrating probes, impossible bounded correction and rollback. The fixture animates the independent contact surface and verifies the reopened baked animation.
