"""Portable checks and a synthetic local video regression."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / 'skills/brandx-media-qa/scripts'
sys.path.insert(0, str(MEDIA))
import frames


class Audit(unittest.TestCase):
    def test_contrast(self):
        points = ([0], [3])
        self.assertEqual(frames.contrast(bytes([0,0,0,255,255,255]), points), 21)
        self.assertEqual(frames.contrast(bytes(6), points), 1)

    def test_invalid_span(self):
        item = dict(name='body', box=[0,0,12,12], start=0, end=3, reference=3,
                    ink='ffffff', minimum=4.5)
        with self.assertRaises(ValueError):
            frames.regions({'regions':[item]}, 3, 12, 12)

    def test_fractional_credits(self):
        for balance, code in [('0.14',3),('0.15',0),('NaN',2)]:
            p = subprocess.run([sys.executable,'-S',str(MEDIA/'probe.py'),'--preflight',
                                '--cost','0.15','--balance',balance],capture_output=True)
            self.assertEqual(p.returncode,code)
            if code != 2:
                self.assertEqual(json.loads(p.stdout)['skills'],'1.0.3')

    def test_icons(self):
        for path in ('plugin.json','.codex-plugin/plugin.json'):
            manifest = json.loads((ROOT/path).read_bytes())
            interface = manifest.get('interface') or manifest['extensions']['com.openai']['interface']
            for field in ('logo','composerIcon'):
                png = (ROOT/interface[field]).read_bytes()
                self.assertEqual(png[16:24],bytes.fromhex('0000020000000200'))

    @unittest.skipUnless(shutil.which('ffprobe') and shutil.which('ffmpeg'), 'FFmpeg required')
    def test_synthetic_fade(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'demo.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=white:s=128x128:r=25',
                            '-vf',"drawbox=32:32:64:64:gray:t=fill:enable='eq(n,0)',drawbox=32:32:64:64:black:t=fill:enable='gte(n,1)'",
                            '-frames:v','4','-c:v','mpeg4',str(path)],check=True)
            plan = path.with_suffix('.json')
            plan.write_text(json.dumps({'regions':[dict(name='<Title>',box=[0,0,128,128],
                            start=0,end=4,reference=2,ink='000000',minimum=4.5)]}))
            from argparse import Namespace
            result = dict(brand={'name':'Sample'},profile={'id':'demo'},checks={},streams=[])
            args = Namespace(frames=4,html=path.with_suffix('.html'),plan=plan)
            frames.audit(args,result,path,dict(width=128,height=128),25)
            self.assertEqual(result['audit']['low_contrast'],[0])
            self.assertTrue(result['checks']['cadence'])
            self.assertIn('&lt;Title&gt;', args.html.read_text(encoding='utf-8'))
            self.assertEqual(args.html.read_bytes().count(b'data:image/jpeg'),4)
