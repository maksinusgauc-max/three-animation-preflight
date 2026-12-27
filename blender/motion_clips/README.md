# Ready-made motion clips (CC0)

Avoid hand-authoring every basic human movement. This small, offline asset subset contains four **existing** FBX animations from the [KinemIQ CC0 release](https://github.com/Kinemiq/free-game-animations), derived from [Quaternius Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html). Source author/license and the pinned dataset revision are in `manifest.json`; separate CC0 license is included. These are authored/retargeted animation assets, **not asserted to be live motion capture**. The official full library also offers motion-capture clips under separate CC BY terms; check attribution before using a different asset.

| Clip | Actual imported pose samples at 30 fps |
|---|---:|
| Walk forwards | 40 |
| Run jog forwards | 27 |
| Idle talking | 89 |
| Idle relaxed | 76 |

Each selected **FBX** was imported in real Blender 4.3.2 and verified to contain a 66-bone armature, a nonempty action and changing evaluated poses. The corresponding animation-only GLB imported as nodes, not an armature in this test, so use FBX for this workflow. Extract `ready-clips-cc0.zip` and import through Blender's native FBX importer. The bundled MPFB characters instead use a 53-bone deform rig; these assets need explicit, rest-pose-aware retargeting to that rig. Do not assign actions across unlike skeletons blindly. For an existing compatible rig use the matching action, retime to the film FPS, review foot contacts and use the motion gate. The pack does not include a general automatic retargeter or the mannequin asset; the upstream release contains the compatible mannequin.

```sh
blender -b -t 1 --factory-startup --disable-autoexec --python-exit-code 2 --python blender/motion_clips/verify_clips.py
```

This actually imports and evaluates every bundled clip and checks the published checksums. No paid credits, external runtime or downloads required to run the test.
