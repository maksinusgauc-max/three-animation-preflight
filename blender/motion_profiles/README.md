# Character animation settings and measured motion gates

Use these **templates**, not universal anatomical standards. They describe intended movement for a mapped, inspected Blender rig. The walk, run, and creature profiles have independent limits; a stylized/horror creature must not be forced into human ranges. None of the example names or angles automatically match an arbitrary rig. Replace the illustrative axis directions, bounds, frames, and marker names with measured values from your approved reference. Values here are conservative artistic starting points, not anatomical/medical measurements.

## Apply explicit rig constraints safely

```sh
blender -b trusted.blend --disable-autoexec --python blender/motion_settings.py -- calibrated.json corrected.blend settings-report.json
blender -b corrected.blend --disable-autoexec --python blender/motion_guard.py -- calibrated.json motion-report.json
```

The optional `rig_settings` block disables Blender IK stretch for the exact named pose bones/IK constraints and adds named LOCAL XYZ Euler rotation limits for explicitly mapped axes. It is an opt-in authoring aid, not blanket clamping. The settings command saves **a new file only after the actual evaluated motion guard passes**, never overwrites the original or an existing file. If another problem (e.g. foot sliding) remains, it fails and does not write a corrected blend. Re-open the output and re-check. Existing rig constraints can interact; choose the authored order, axes, and ranges deliberately. Swing/twist validation is not mathematically identical to an Euler limit, so a valid constraint setting still requires the separate motion check.

## Motion config

```json
{
  "profile": "approved walk rig v1",
  "rig": "CharacterRig",
  "meters_per_unit": 1,
  "frames": {"start": 1, "end": 48},
  "joints": [{
    "name": "left knee", "bone": "knee.L", "axis": [1,0,0],
    "twist_min_deg": -3, "twist_max_deg": 120,
    "max_swing_deg": 12, "max_angular_speed_deg_s": 450
  }],
  "bone_lengths": [{
    "name": "left shin", "bone": "shin.L",
    "expected_ratio": 1, "max_relative_deviation": 0.02
  }],
  "plants": [{
    "name": "first left plant", "point": {"object": "Sole.L"},
    "start": 1, "end": 14, "ground_z_m": 0,
    "min_height_m": -0.005, "max_height_m": 0.035,
    "max_horizontal_drift_m": 0.02
  }],
  "ground_points": [{"name": "left sole", "point": {"object": "Sole.L"}, "min_z_m": -0.005}],
  "root_motion": {
    "point": {"object": "RootMotion"},
    "max_speed_m_s": 3, "max_acceleration_m_s2": 12
  },
  "require_no_ik_stretch": ["shin.L"],
  "rig_settings": {
    "disable_ik_stretch_bones": ["shin.L"],
    "rotation_limits": [{"bone": "knee.L", "axes": {"x": [-3,120], "y": [-8,8], "z": [-8,8]}}]
  }
}
```

Rules:
- Exact armature and pose bone names, explicit normalized local twist axis. Local rotation is recovered from the actual evaluated pose relative to armature rest and evaluated parent, including constraints. Measure signed twist and swing separately; ambiguous 180° swing fails rather than guessing. Angular speed uses shortest quaternion difference between consecutive samples, not differences of wrapped Euler coordinates. Reference is the approved rig's rest pose, not whichever bad pose happened to occur at frame one.
- `bone_lengths` measures actual evaluated head-to-tail length divided by rest length in armature space, independent of global placement. Check alongside existing model proportion, mesh seam and contact gates; it does not measure a stretched mesh sleeve when bone endpoints remain unchanged.
- Plants are explicit inclusive stance windows with a real sole marker or bone endpoint: `{"bone":"foot.L","point":"tail"}`. Height is relative to each window's ground elevation and XY drift relative to that window's first sample. For stairs, annotate separate elevations and windows. Ground points can guard the whole shot above a flat floor. Sliding across moving platforms requires platform-relative markers/rules, not this fixed-world gate. A planted foot must start at the correct location; the gate does not plan steps or infer gait.
- Root movement uses world metres/sec and metres/sec² at scene FPS. Angular speed is available from the second frame, acceleration from the third. For cuts use separate shot ranges. All authored frames in the selected span are sampled; no continuous/swept guarantee between frames.
- Stretch flags check evaluated pose bone IK stretch and active IK constraints on explicitly named bones. This is not a comprehensive rig validation; map all relevant IK chain bones.
- Reports give frame, named rule, actual measurement and bound. Invalid profile, missing bone/marker, no checks, invalid limits or a plant window outside the shot fail closed. No auto-learning from the damaged actor. Review the real animation and proportions visually.

## Connect to production pipeline

After calibrating on the chosen actor, set `"motion_configs": ["gates/walk-civilian.json"]` on a shot in the [production manifest](../../pipeline/README.md). Every declared motion profile runs before the preview, over every shot frame. It is independent of geometry/anatomy. A failed movement gate blocks preview and final render; changed profile bytes change the shot fingerprint. Apply settings first to a separate file if needed, open and inspect the animation, then use that blend as the new shot source. Multiple actors can each have an independent motion config.

The three included templates are starting points for human walk, human run and a stylized custom creature. Each uses exact authored foot windows; fill them for the actual clip. Creature profile deliberately omits Euler constraint application. These tools don't create walk/run cycles or IK rigs, retarget mocap, automatically fix foot sliding or generate new character models; those are separate production modules.

## Starter profile for the actual bundled people

There is also a measured-rest-basis starter profile generator for the four bundled MPFB game-engine rigs:

```sh
blender -b shot-with-characters.blend --disable-autoexec --python-exit-code 2 --python blender/motion_profiles/mpfb_game_engine.py -- --rig h01_lean_Rig --mode walk --start 1 --end 48 --floor-z-m 0 --output motion.json
```

This uses measured actual rest bone bases for knees and elbows, known rig names, attached sole markers and root motion. Optional `--plants windows.json` supplies an array of `{"side":"l","start":1,"end":14,"ground_z_m":0}` windows, explicitly entered after reviewing the clip. Without windows only floor penetration is checked. The generator provides an artistic starting profile and disables explicitly mapped IK stretch, not a validated clinical range or automatic animation retarget. It intentionally does not infer non-cardinal Euler constraints. Tested on all four actual neutral rig variants; an intentionally reversed knee fails on each.

## Tests

```sh
blender -b -t 1 --python-exit-code 2 --python blender/test_motion.py
python blender/test_motion_cli.py
python -m unittest -v pipeline.test_pipeline
```

The first test uses actual Blender rig evaluation to reject a backwards knee, wrist jump, shin stretch, sliding/penetrating foot and root teleport. The CLI test confirms a local limit fixes a supported exaggerated knee, writes a new file, reopens and passes it, and refuses a still-broken pose without output. The production integration test checks the motion profile's pass/fail path and cache integration on the real fixture.
