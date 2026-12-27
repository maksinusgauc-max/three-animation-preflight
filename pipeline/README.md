# Local film-production pipeline

A small, offline orchestrator for trusted Blender scenes. Existing Three.js, Blender geometry/anatomy/proportion/contact and media APIs are unchanged. No account, paid render service or music service is required. This is a pipeline and verification tool, not a generator of human meshes, story ideas or animation.

## Quick start

Requirements: Python 3.11+, Blender 4.3.2 (tested), FFmpeg and ffprobe with libx264/AAC on PATH. Windows: invoke Python as `py -3` if needed; use `--blender "C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"` after the project argument. Use a project directory with trusted files and sufficient storage.

Create a disposable two-shot example, then run each stage:

```sh
blender -b -t 1 --factory-startup --python-exit-code 2 --python pipeline/make_fixture.py -- ./fixture
python pipeline/produce.py check fixture/project.json
python pipeline/produce.py preview fixture/project.json
python pipeline/produce.py status fixture/project.json
# inspect each actual preview.mp4 and preview-sheet.png listed by the tool
python pipeline/produce.py approve fixture/project.json --shot all
python pipeline/produce.py render fixture/project.json
python pipeline/produce.py assemble fixture/project.json
```

The example is intentionally simple geometry, not an artistic quality benchmark. The approval command is the human's explicit visual acceptance of the **current** preview, not automatic aesthetic evaluation. The preview video is silent and repeats a sparse set of native images (roughly six samples/sec with exact shot duration); the final render uses a native render for every required frame. Preview sheets show the first, middle and last pose. If a render is interrupted, simply rerun `render`; already saved validated frames are reused.

## Prepare assets with existing tools
Before checking a shot, select distinct people from the [character bank](../blender/characters/README.md), build an [environment](../blender/environment/README.md) or assign physical-scale materials to existing walls, and use [original ready-made clips](../blender/motion_clips/README.md) on a matching rig or after explicit retargeting. The resulting separate prepared blend is the shot input; no new renderer or arbitrary shell hooks are necessary. See [toolchain and selection rules](TOOLCHAIN.md).

## Project format

Use one separate packed `.blend` per shot if you want to avoid invalidating other shots when you change an animation. Paths in the manifest are relative to its directory and must stay inside it. All shots share resolution and integer frame rate; authored Blender FPS must match the project (retime it explicitly first). Order in `shots` is editorial order, independent of the Blender frame numbers.

```json
{
  "schema": 1,
  "width": 720,
  "height": 1280,
  "fps": 24,
  "threads": 2,
  "output": "output/film.mp4",
  "audio": "audio/final-mix.wav",
  "shots": [
    {
      "id": "01",
      "blend": "shots/01.blend",
      "camera": "Close",
      "start": 1,
      "end": 72,
      "geometry_configs": ["gates/01-human.json"],
      "motion_configs": ["gates/01-motion.json"],
      "dependencies": ["assets/wall.png"]
    },
    {
      "id": "02",
      "blend": "shots/02.blend",
      "camera": "Hall",
      "start": 1,
      "end": 48,
      "geometry_exempt_reason": "Empty hallway; no labelled moving actor"
    }
  ]
}
```

These names are illustrative, not included files. Prefer 2–4s shots. The optional `audio` is a supplied full-film mix; the assembler maps its first audio stream to the film, pads a shorter mix with silence, trims excess duration, and encodes AAC. Omit it for silent output. It does not compose music, mix separate stems or generate voice/SFX. Keep the final destination separate from source inputs.

- `check`: checks named camera/range and authored conflicting cut markers, verifies declared external file references and runs each existing Blender geometry configuration and each optional [motion profile](../blender/motion_profiles/README.md) over **all** rendered frames. It does not alter source files. Use independently calibrated anatomy JSON and actual named mesh/landmark groups; an explicit exemption is only for a shot where those checks do not apply. This is not automatic visual quality recognition.
- `preview`: runs checks first, then creates low-resolution sampled motion proxy and a sheet. Paths reported and visible through `status`.
- `approve --shot ID`: records acceptance of that exact snapshot and actual hashed preview files. A source change or changed preview means a new approval.
- `render --shot ID`: refusal when check/preview approval is missing/stale. One process per shot, atomic PNG + SHA-256 receipts, resume only missing or corrupt frames. Each shot cache keyed by source .blend, camera/span, project resolution/fps, explicit geometry and motion config, external dependency bytes, Blender version and gate/worker code version.
- `assemble`: refuses any incomplete or unapproved shot. Builds a contiguous sequence from validated PNGs, encodes H.264, optionally muxes provided audio, checks decoded frame count, cadence, duration, resolution and audio before replacing the output. The JSON report binds the output SHA-256, shots and audio fingerprint. The old output is preserved on failure; `status` distinguishes an old export from the current project.
- `status`: JSON with each shot's fingerprint, cache path, checked/preview/approved state, verified frame count, and current export status.

Check stages exit nonzero (1 for quality failure or incomplete evidence, 2 for invalid configuration/runtime). A failed check writes a report where possible. Stage output is machine-readable JSON on success. A stale/failed gate cannot authorize final rendering. Use full render QC too: previews do not prove acting, cinematography, texture quality, audio quality or geometry between samples.

### Recover and change shots

The generated `.production-cache/` directory is disposable build output but holds all completed render frames; **preserve it** to resume. Back it up with the exact source files/manifest to survive machine deletion. A new shot edit chooses a new fingerprint-specific directory and leaves the old one alone. No automatic deletion. Shared dependency changes invalidate every shot that declares that dependency. If all shots use the same changed .blend, all of those shots invalidate (split files first). Never edit inputs mid-run. The code checks input hashes both before and after each Blender process; concurrent external mutation is not a trusted workflow. OS advisory locks prevent simultaneous orchestrators/workers for the same project/cache. Unsupported simulations, external sequences, shader/text files or other dependencies beyond enumerated Blender paths must be packed/baked or declared explicitly; no generic guarantee of deterministic simulation. Do not copy untrusted Python into the pipeline, and open only trusted .blend files. Blender automatic script execution is disabled; bake any required custom scripted drivers before use.

## Extend without rewriting existing blocks

The common Python adapter contract is a callable taking a context and returning a JSON-like dictionary with `ok: True` on success. Any missing/false `ok` or exception stops the chain. Register any *trusted local* tool in a wrapper, pass its inputs and upstream result to the next adapter, and leave the shot/caching implementation untouched:

```python
from pipeline.produce import StageRegistry

registry = StageRegistry()
registry.register("prepare", lambda c: {"ok": True, "shot_id": c["inputs"]["id"]})
registry.register("validate", lambda c: {
    "ok": bool(c["previous"]["shot_id"]),
    "checked": c["previous"]["shot_id"],
})
results = registry.run_chain(["prepare", "validate"], {"id": "01"})
```

For the built-in production stages, create `Project("project.json")`; use `project.registry.run("check", shot)` or other stages with a shot from `project.select("01")` under `lock(project.work / "project.lock")`. Additional adapters can be registered on the same registry. In a separate trusted Python wrapper, call external tools with explicit argv (no shell), validate their results, and connect artifacts by their verified paths and hashes. The manifest does **not** load or execute arbitrary module names or commands. A future module for motion generation, lighting, texture QA, storyboard, original sound or a different renderer can implement this contract; those integrations are not shipped or tested by this version.

## Test

```sh
python -m unittest -v pipeline.test_pipeline
```

The test drives real Blender and FFmpeg through two shots, rejects invalid cameras and failed geometry checks, refuses unapproved render, checks preview playback/export, corrupts a frame and resumes, confirms unchanged neighboring frames by timestamps and SHA, checks final decoded video/audio, invalidates a changed shot only, and validates custom adapter chaining/fail-closed behavior.
