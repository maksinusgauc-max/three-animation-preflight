"""Open the generated environment blend, run this script and write one preview PNG."""
import sys
from pathlib import Path
import bpy
s=bpy.context.scene
s.render.engine="CYCLES"
s.cycles.samples=96;s.cycles.use_denoising=False
s.render.resolution_x=720;s.render.resolution_y=480;s.render.resolution_percentage=100
s.render.image_settings.file_format="PNG"
s.render.filepath=str(Path(sys.argv[sys.argv.index("--")+1]).resolve())
bpy.ops.render.render(write_still=True)
print("ENVIRONMENT RENDER PASS")
