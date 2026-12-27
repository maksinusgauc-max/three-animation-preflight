"""Contract tests with tiny real Blender shots; no paid services."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'pipeline' / 'produce.py'

def command(*args, expected=0, **kwargs):
    r = subprocess.run([str(x) for x in args], capture_output=True, text=True, timeout=180, **kwargs)
    if r.returncode != expected:
        raise AssertionError(f'expected exit {expected}, got {r.returncode}\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}')
    return r

@unittest.skipUnless(shutil.which('blender') and shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Blender and FFmpeg required')
class PipelineIntegration(unittest.TestCase):
    def test_real_two_shot_lifecycle_and_invalidation(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            command('blender','-b','-t','1','--factory-startup','--python-exit-code','2','--python',ROOT/'pipeline'/'make_fixture.py','--',p)
            manifest=p/'project.json'
            # Diagnostic silent PCM (not music); exercise actual AAC muxing.
            with wave.open(str(p/'mix.wav'),'wb') as audio:
                audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(48000)
                audio.writeframes(b'\x00\x00'*12000)
            m=json.loads(manifest.read_text());m['audio']='mix.wav';manifest.write_text(json.dumps(m))
            def cli(stage,*extra,expected=0):
                return command(sys.executable,CLI,stage,manifest,*extra,expected=expected)
            def status():
                return json.loads(cli('status').stdout)
            self.assertEqual(len(status()['shots']),2)
            cli('render',expected=1)
            cli('check')
            check_report=Path(status()['shots'][0]['cache'])/'check.json'
            checked=json.loads(check_report.read_text())
            self.assertTrue(checked['motion'][0]['ok'])
            self.assertEqual(checked['motion'][0]['frames_checked'],3)
            cli('preview')
            preview_path=Path(status()['shots'][0]['cache'])/'preview.mp4'
            self.assertTrue(preview_path.is_file())
            from media.render_preflight import verify
            self.assertTrue(verify(preview_path,{'width':32,'height':32,'fps':24,'frames':3})['ok'])
            cli('approve','--shot','all')
            cli('render')
            first=status()
            self.assertEqual([x['rendered_frames'] for x in first['shots']],[3,3])
            self.assertTrue(all(x['approved'] for x in first['shots']))
            frames1=list(Path(first['shots'][0]['cache']).glob('frames/*.png'))
            frames2=list(Path(first['shots'][1]['cache']).glob('frames/*.png'))
            self.assertEqual(len(frames1),3); self.assertEqual(len(frames2),3)
            before={f.name:(f.stat().st_mtime_ns,hashlib.sha256(f.read_bytes()).hexdigest()) for f in frames2}
            cli('render')
            self.assertEqual(before,{f.name:(f.stat().st_mtime_ns,hashlib.sha256(f.read_bytes()).hexdigest()) for f in frames2})
            victim=frames1[1]; victim.write_bytes(b'broken PNG')
            self.assertEqual(status()['shots'][0]['rendered_frames'],2)
            cli('assemble',expected=1)
            cli('render')
            self.assertEqual(status()['shots'][0]['rendered_frames'],3)
            self.assertEqual(before,{f.name:(f.stat().st_mtime_ns,hashlib.sha256(f.read_bytes()).hexdigest()) for f in frames2})
            cli('assemble')
            self.assertTrue(status()['final']['current'])
            report=json.loads((p/'output'/'final.report.json').read_text())
            self.assertTrue(report['ok']); self.assertEqual(report['frames_decoded'],6); self.assertEqual(report['audio_streams'],1); self.assertAlmostEqual(report['audio_duration'],.25,delta=.06)
            # Changing just one source file invalidates its cache/approval, not other shots.
            c=json.loads(manifest.read_text())
            c['shots'][0]['camera']='DoesNotExist'; manifest.write_text(json.dumps(c))
            second=status()
            self.assertFalse(second['final']['current']); self.assertFalse(second['shots'][0]['approved']); self.assertEqual(second['shots'][0]['rendered_frames'],0)
            self.assertTrue(second['shots'][1]['approved']); self.assertEqual(second['shots'][1]['rendered_frames'],3)
            cli('check','--shot','a',expected=1)
            cli('render','--shot','a',expected=1)
            c['shots'][0]['camera']='Camera'
            c['shots'][0]['geometry_configs']=['bad.json']; c['shots'][0].pop('geometry_exempt_reason',None)
            manifest.write_text(json.dumps(c))
            cli('check','--shot','a',expected=1)
            cli('preview','--shot','a',expected=1)
            c['shots'][0]['geometry_configs']=['good.json']
            c['shots'][0]['motion_configs']=['bad-motion.json'];manifest.write_text(json.dumps(c))
            cli('check','--shot','a',expected=1)
            bad_report=json.loads((Path(status()['shots'][0]['cache'])/'check.json').read_text())
            self.assertTrue(any(v['kind']=='root_speed' for v in bad_report['violations']))


class PluginContract(unittest.TestCase):
    def test_registered_stage_output_fails_closed(self):
        from pipeline.produce import StageRegistry, StageFailure
        registry=StageRegistry()
        registry.register('custom', lambda context: {'ok':False,'reason':'intentional fail'})
        with self.assertRaises(StageFailure): registry.run('custom', {})
        with self.assertRaises(ValueError):registry.register('custom',lambda c:{'ok':True})
        registry.register('broken',lambda context:{'message':'no pass signal'})
        with self.assertRaises(StageFailure):registry.run('broken',{})
        registry.register('valid',lambda context:{'ok':True,'value':42})
        self.assertEqual(registry.run('valid',{})['value'],42)
        called=[]
        registry.register('next',lambda c: {'ok':True,'value':c['previous']['value']+1})
        registry.register('sentinel',lambda c: called.append(1) or {'ok':True})
        self.assertEqual(registry.run_chain(['valid','next'],{})[-1]['value'],43)
        with self.assertRaises(StageFailure):registry.run_chain(['valid','custom','sentinel'],{})
        self.assertEqual(called,[])
