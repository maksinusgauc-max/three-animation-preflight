# Changelog

## 0.5.0

- Add optional local Blender evaluated-mesh QA for contact coverage, intersections, ground and deformation bounds.
- Validate an explicit shot manifest against the actual Blender camera timeline.
- Include synthetic tests and documented real-scene validation results.

## 0.4.0

- Check required contact probes against posed mesh triangles, including supported skin and morph deformation.
- Report gaps, penetration and ambiguous surface orientation before export.
- Suggest bounded world-space correction offsets; validate the resulting probe and report unsatisfied constraints.

## 0.3.0

- Inspect local animated GLB files and scan selected meshes directly from the CLI.
- Report the clip and selected objects alongside collision results.
