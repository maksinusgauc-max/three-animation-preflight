# Technical render preflight
With FFmpeg and ffprobe installed, run:
```
python render_preflight.py clip.mp4 export-spec.json report.json
python -m unittest -v test_render_preflight.py
```
Example spec:
```json
{"width":720,"height":1280,"fps":24,"frames":72,"require_audio":false,"min_unique_fraction":0.98}
```
Checks dimensions, decoded frame count, timestamp cadence, duration, audio presence if required and decodability, and exact decoded frame hashes. Returns 0 only if all configured criteria pass. Intentional still shots and blackouts should have a suitable uniqueness threshold. A lossy re-encoded repeated frame can hash differently, so this does not prove actual native motion; compare source frame hashes and inspect the animation. This is no substitute for voice, narrative, or artistic review.
