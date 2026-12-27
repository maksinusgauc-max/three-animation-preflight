# Changelog

## 0.10.2

- Install the distro Blender FBX importer's NumPy dependency in Ubuntu integration CI. No change to motion assets or validation.

## 0.10.1

- Preserve linked-mesh rejection in the environment material stage on Blender 4.0, whose mesh ID does not expose is_editable.

## 0.10.0

- Add independently configurable, evaluated Blender character motion profiles, opt-in local rig settings with fail-closed output copies, and motion gates integrated in the production manifest.
- Add independently configurable street preparation with 17 procedural meter-scale materials and non-repeated housing geometry.
- Add an offline CC0 MakeHuman/MPFB-derived library of four distinct rigged identities and stable role casting.
- Bundle four original CC0 ready-made Quaternius/KinemIQ FBX motion clips and verify real Blender import; provide starter profiles mapped to the four MPFB rig variants.

## 0.9.0

- Add an offline shot-manifest production CLI: camera and geometry checks, sampled animated preview and contact sheet, fingerprint-bound approval, resumable native-frame rendering, assembly and decoded video/audio verification.
- Add an explicit Python adapter registry and fail-closed stage chaining for future tool integrations.
- Include real two-shot integration tests; no proprietary project assets or network services.

## 0.8.0

- Add opt-in Blender anatomical-region profiles with explicit calibrated geometric expectations, neutral symmetry, evaluated bone/vertex landmarks, bidirectional seam coverage and labelled distal topology/overlap rules.
- Report required/optional missing areas; preserve legacy proportion and contact CLI behavior. Geometry QA is not anatomy recognition or automatic repair.

## 0.7.0

- Add opt-in Blender model-proportion checks for sampled object scale/shear and explicit bone, object or evaluated-mesh landmark lengths.
- Fail before rendering when a declared dimension changes outside tolerance; report the frame, expected length and measured value. Does not automatically resize arbitrary meshes.

## 0.6.0

- Add an optional bounded Blender EMPTY/IK-target contact alignment helper with rollback and post-bake verification.
- Add offline technical video export checks for decoded frames, cadence, duration, resolution, audio, and exact decoded duplicates.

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
