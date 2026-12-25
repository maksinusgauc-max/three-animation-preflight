import pathlib,subprocess,tempfile,unittest
from render_preflight import verify
class MediaTests(unittest.TestCase):
 def test_true_motion_and_repeated_frames(self):
  with tempfile.TemporaryDirectory() as d:
   d=pathlib.Path(d);good=d/'good.mp4';bad=d/'bad.mp4'
   for output,graph in [(good,'testsrc2=size=160x90:rate=24:duration=1'),(bad,'color=black:size=160x90:rate=24:duration=1')]:
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','lavfi','-i',graph,'-c:v','libx264','-pix_fmt','yuv420p',str(output)],check=True)
   cfg={'width':160,'height':90,'fps':24,'frames':24,'min_unique_fraction':.8,'require_audio':False}
   self.assertTrue(verify(good,cfg)['ok'])
   self.assertFalse(verify(bad,cfg)['ok'])
   self.assertFalse(verify(good,dict(cfg,frames=25))['ok'])
if __name__=='__main__':unittest.main()
