"""在临时目录验证 QA 接口。"""
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image
from pptx import Presentation
from scripts.qa import check_alpha, inspect_deck, previews


class QualityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def test_transparency(self):
        path = self.path/"素材.png"
        for alpha in (0, 255):
            im = Image.new("RGBA", (8, 8), (255,255,255,alpha))
            im.save(path)
            self.assertFalse(check_alpha(path)["ok"])
        im.putpixel((0,0), (0,0,0,0))
        im.save(path)
        self.assertTrue(check_alpha(path)["ok"])

    def test_missing_part(self):
        deck = Presentation()
        deck.slides.add_slide(deck.slide_layouts[0])
        path = self.path/"文件.pptx"
        deck.save(path)
        self.assertEqual(inspect_deck(path, {"warnings":[]}), (1920,1440))
        broken = self.path/"broken.pptx"
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(broken,"w") as dst:
            for name in src.namelist():
                if name != "ppt/slides/slide1.xml":
                    dst.writestr(name,src.read(name))
        with self.assertRaisesRegex(ValueError,"缺失内部引用"):
            inspect_deck(broken, {})

    def test_compare(self):
        ref = self.path/"P001-封面"
        ref.mkdir()
        Image.new("RGB",(80,60),"red").save(ref/"效果图.png")
        actual = self.path/"页面预览"
        actual.mkdir()
        Image.new("RGB",(80,60),"blue").save(actual/"P001.png")
        previews([actual/"P001.png"],self.path,self.path,{"compared":[]})
        with Image.open(self.path/"效果对比/P001.png") as im:
            self.assertEqual(im.getpixel((10,10)),(255,0,0))
            self.assertEqual(im.getpixel((100,10)),(0,0,255))
        self.assertTrue((self.path/"全部页面预览.png").exists())
