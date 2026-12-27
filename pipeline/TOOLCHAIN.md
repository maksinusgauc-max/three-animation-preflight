# Use the right existing production tool first

Preflight is a coordinator and set of measurable checks, not a replacement for Blender, a human generator, an animation library, a compositor or a sound editor.

Before authoring a new film, look at available tools and original licensed asset sources. For each stage write down which tool was **actually** used, the exact source/provenance, what worked on a short test, and what remains unverified. A listed skill or plugin is not proof of working access. Choose applicable tools by task, not by quantity; avoid spending on redundant generators.

| Stage | Preferred starting point |
|---|---|
| Story, hook and shot plan | Short coherent story, purposeful cuts and plain dialogue. Review the hook and causality before rendering; text/style skills apply here. |
| Human body and casting | [MakeHuman/MPFB-derived bank](../blender/characters/README.md), choose distinct identities, keep casting stable. Prefer actual licensed skinned meshes over primitives. |
| Motion | [Existing CC0 ready clips](../blender/motion_clips/README.md), native Blender FBX importer, compatible retargeting workflow; use sampled [motion profiles](../blender/motion_profiles/README.md) to catch joint/plant/root problems. Do not manually recreate a long walk/run cycle merely because a script can. |
| Sets, surfaces and lighting | Real, appropriately licensed scanned PBR assets when available and appropriate; [meter-scaled material and street presets](../blender/environment/README.md) are an offline baseline, not a photo asset marketplace. Use physical set scale, optics, and lighting appropriate to the story; no arbitrary neon defaults. |
| 3D rendering | Blender EEVEE/Cycles depending on hardware and verified runtime; Three.js is useful for interactive preview or genuinely web-native animation. Separate shot source files and prove a cheap motion preview before native render. |
| Motion titles and graphics | [Three.js Skills](https://github.com/cloudai-x/threejs-skills) targets web rendering; [Motion Skills](https://github.com/iart-ai/motion-skills) covers motion graphics and web/video formats. Evaluate their small relevant parts rather than installing entire catalogues. They are not a replacement for skeletal human motion. |
| Sound and narration | Use available authorized original sound/voice tools or licensed recorded effects; verify actual outputs, source rights, costs, clear speech, synchronization and levels. Do not assume a plugin shows up or has free credits. Supply a final mix separately. |
| Editing / export | Blender/FFmpeg plus production manifest: motion & geometry checks, preview, approval, render, assembly and decoded QA. Check subtitles, thumbnail crop and final audio visually/by ear where available. |

For a representative test, include an actual rendered shot or motion clip rather than the design alone. Explicitly label missing capabilities, such as a source rig that has not been retargeted, a GPU unavailable for rendering, speech not listened to, or a style that is only a procedural baseline. Keep raw source hashes and separate shot files, and preserve the original on revisions.
