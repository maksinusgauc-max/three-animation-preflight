# Character identities for Blender

Independent adult identity bank: four distinct, full-body MakeHuman-derived meshes with real morph differences in head, jaw, nose, torso, height and body build. Every model uses the same **topology family** to make switching and retargeting practical, not the same face/body mesh. Each has a real 53-bone deform armature and weights. Choose one identity per screenplay role; keep the role-to-identity map with the film.

## Offline setup and usage (Blender 4.3.2 tested)

```sh
python blender/characters/prepare_core.py --output /tmp/character-data
blender -b -t 2 --factory-startup --python-exit-code 2 --python blender/characters/build_bank.py -- --assets /tmp/character-data --output /tmp/my-character-bank --preview
blender -b /tmp/my-character-bank/character_bank.blend -t 2 --python-exit-code 2 --python blender/characters/verify_bank.py
python -m unittest -v blender.characters.test_casting
```

The optional `--preview` makes portrait and full-body sample stills, not an animation. Default materials are procedural/flat skin tones. Optional **official CC0 skin textures**, tested with all four skin files, can be extracted from the [MakeHuman system assets](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html) download to a directory and provided using `--skins /path/to/asset-pack`. The specific files and SHA-256 digests are recorded in `assets.lock.json`; a mismatched file fails instead of silently adopting new provenance. The default 1.97 MB core asset subset already contains the base mesh, chosen morph targets, original rig and weights; it needs no network. If the binary archive is distributed separately, pass its path via `prepare_core.py --archive`. Full skin textures are not in the small source pack.

| Identity | Neutral shape |
|---|---|
| h01_lean | 1.88 m lean younger man, oval face |
| h02_stocky | 1.69 m heavier mature man, broader jaw |
| h03_compact | 1.61 m compact younger woman, rounder face |
| h04_tall | 1.77 m taller mature woman, angular face |

Each named collection is marked as a Blender asset and stored in its own scene, with feet on the floor and the same origin. The bank is intended as a **neutral rig foundation**. Clothing is a smooth procedural garment color mask on the body surface (close-fitting placeholder, not a separate simulation-ready garment), hair is a fitted smooth cap placeholder, eyes are actual base-mesh helper surfaces with simple iris coloration. No photorealism, facial rig, cloth/hair simulation, IK, or complete walk/run animations are claimed. Replace outfits/hair as needed, and run independent anatomy/contact/pose gates and visual QC on the exact production model.

## Lock identity across shots

```sh
python blender/characters/casting.py --seed film-01 witness guard operator resident > casting.json
blender -b original.blend -t 2 --python-exit-code 2 --python blender/characters/append_cast.py -- --asset-bank /tmp/my-character-bank/character_bank.blend --casting casting.json --output shot-with-characters.blend
```

The casting registry returns a deterministic mapping independent of role list order, rejects duplicate explicitly assigned identities or a bank that cannot cover all distinct roles. Repeated role names collapse to one. **Persist casting.json**; when adding a role, pass the previous map via `--previous casting.json` while listing all previous roles and new roles, to freeze previous choices. Use `--explicit another-map.json` for direct creative assignment. Stable identity IDs remain identical across scenes. Never reuse an ID for two named characters within the same scene. `append_cast.py` appends one collection per role, checks existing assignments and duplicate IDs, accepts optional JSON placements `{"witness":[x,y,z,yaw_degrees]}`, writes a separate new file (refuses overwrite), and never modifies the input blend. Default placement is for a basic lineup. Other roles/identities can be added by extending the bank with a distinct recipe and verified CC0 data. Changing only shirt or skin color does not create a new geometric identity.

## Motion integration

Each identity collection has a body object `<id>_Body`, rig `<id>_Rig` and foot markers `<id>_Sole_L/R` parented to foot bones at the evaluated neutral body's lowest foot points. Armature bone names are unchanged from the CC0 game-engine rig: `Root`, `pelvis`, `spine_01/02/03`, `neck_01`, `head`, `clavicle_l/r`, `upperarm_l/r`, `lowerarm_l/r`, `hand_l/r`, `thigh_l/r`, `calf_l/r`, `foot_l/r`, `ball_l/r`, and 30 finger segments. The JSON report records each identity's measured local rest basis in armature coordinates (matrix columns X,Y,Z) for knees, elbows, wrists and feet, plus armature-X expressed in that joint's local frame. These are measurements, not calibrated allowable rotation angles. Use the actual rig and independently approved neutral/motion poses to set constraints for the motion module. Skinning and foot-marker movement were exercised on each model, but whole-character motion quality and all joint limits are not guaranteed.

## Assets & license

The original code in this module follows the parent repository MIT license. The separate core data archive contains only MakeHuman/MPFB graphical assets under CC0-1.0, not program logic. Exact upstream revision: [30c159e4632ce72a6c0c6ec9650987cf432608cc](https://github.com/makehumancommunity/mpfb2/tree/30c159e4632ce72a6c0c6ec9650987cf432608cc), exact file hashes in `assets.lock.json`; see [official license split](https://github.com/makehumancommunity/mpfb2/blob/30c159e4632ce72a6c0c6ec9650987cf432608cc/LICENSE.md) and separate `LICENSE.ASSETS.md`. Optional skins from the official MakeHuman system asset CC0 pack, each file verified by CRC and SHA-256; no private/proprietary user project materials. No network calls from Blender or casting scripts.
