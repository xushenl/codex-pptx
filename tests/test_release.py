import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch
from pptx import Presentation
from scripts.release import Release, digest


class Delivery(unittest.TestCase):
    def test_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root/'.codex-pptx'
            base.mkdir()
            (base/'项目配置.json').write_text(json.dumps({'name':'汇报','git':'off'}))
            job = Release(root)
            deck = job.preview()
            ppt = Presentation()
            ppt.slides.add_slide(ppt.slide_layouts[6])
            ppt.save(deck)
            report = base/'报告.md'
            talk = base/'讲稿.md'
            for f in [report,talk]:
                f.write_text('测试',encoding='utf8')
            qa = base/'文件结构检查.json'
            qa.write_text(json.dumps(dict(ok=True,renderer=None,sha256=digest(deck))))
            with self.assertRaises(ValueError):
                job.review(deck,report,talk)
            qa.write_text(json.dumps(dict(ok=True,renderer='test',sha256=digest(deck))))
            job.review(deck,report,talk)
            with self.assertRaises(ValueError):
                job.publish()
            talk.write_text('修改',encoding='utf8')
            with self.assertRaises(ValueError):
                job.publish(True)
            with patch('scripts.release.subprocess.run'):
                for tag,major in [('V1.0',False),('V1.1',False),('V2.0',True)]:
                    job.review(deck,report,talk)
                    out,notes = job.publish(True,major)
                    self.assertEqual(out.name,f'汇报_{tag}.pptx')
                    self.assertEqual(talk.read_bytes(),notes.read_bytes())
                    self.assertEqual(out.read_bytes(),deck.read_bytes())
                out.write_bytes(b'edited')
                self.assertIn(out.name, Release(root).audit())
