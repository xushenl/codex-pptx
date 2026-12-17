import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from pptx import Presentation
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().parents[1]/"scripts/deck.py"


class TestDeck(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pic = root/"图.png"
            Image.new("RGBA", (80,40), (50,50,50,120)).save(pic)
            tpl = root/"03-视觉设计/项目模板.pptx"
            tpl.parent.mkdir()
            p = Presentation()
            for i in range(4):
                s = p.slides.add_slide(p.slide_layouts[6])
                s.shapes.add_picture(str(pic), 10, 10)
                s.shapes.add_textbox(0,0,500,500).text = "旧内容"
                s.notes_slide.notes_text_frame.text = "旧备注"
            p.save(tpl)
            subprocess.run([sys.executable,"-B",SCRIPT,"analyze",tpl,root],check=True)
            self.assertEqual(len(Presentation(root/"精简模板.pptx").slides),3)
            for i, mode in enumerate(["native","template","image"]):
                folder = root/"05-逐页制作"/f"P{i+1:03}-示例"
                folder.mkdir(parents=True)
                image = dict(type="image", source="../../图.png")
                group = dict(type="group", elements=[image, dict(type="text", text="标题")])
                cfg = dict(mode=mode, template_slide=2, notes=str(i),
                           elements=[image if i==2 else group])
                (folder/"页面配置.json").write_text(json.dumps(cfg),"utf8")
            output = root/"成品.pptx"
            subprocess.run([sys.executable,"-B",SCRIPT,"build",root,output],check=True)
            result = Presentation(output)
            self.assertEqual(result.slide_width,p.slide_width)
            self.assertEqual(len(result.slides),3)
            for i,s in enumerate(result.slides):
                self.assertEqual(len(s.shapes),2)
                self.assertEqual(s.notes_slide.notes_text_frame.text,str(i))
                self.assertEqual(s.shapes[0].image.blob,pic.read_bytes())
                if i<2:
                    self.assertEqual(s.shapes[1].shapes[1].text,"标题")
            with ZipFile(output) as z:
                self.assertEqual(len(z.namelist()),len(set(z.namelist())))


if __name__=="__main__":
    unittest.main()

