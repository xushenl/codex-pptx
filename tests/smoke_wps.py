"""本机实渲集成测试，临时项目内生成合成测试页，不调用生图服务。"""
import json
from pathlib import Path
import tempfile
import sys
import subprocess
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project import main,git
from release import Release
from deck import build

with tempfile.TemporaryDirectory() as tmp:
    ws = Path(tmp)
    root = ws/'.codex-pptx'
    main(['init',tmp,'验证'])
    job = Release(ws)
    tpl = Presentation()
    tpl.slide_width = Inches(40/3)
    tpl.slides.add_slide(tpl.slide_layouts[6])
    tpl.save(root/'03-视觉设计/项目模板.pptx')
    for i,mode in enumerate(['native','template','image'],1):
        page = main(['add',tmp,mode])
        folder = root/'05-逐页制作'/page['dir']
        Image.new('RGB',(1600,900),'#cbe4fc').save(folder/'效果图.png')
        cfg = dict(mode=mode,template_slide=1,notes='备注')
        if mode != 'image':
            cfg['elements'] = [dict(type='text',text=f'集成验证 {i}',x=.1,y=.2,width=.8,height=.2)]
        (folder/'页面配置.json').write_text(json.dumps(cfg),'utf8')
    out = job.preview()
    build(root,out)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve().parents[1]/'scripts/qa.py'),
                    str(out),str(out.parent)],check=True)
    report = json.loads((out.parent/'文件结构检查.json').read_text('utf8'))
    assert len(report['compared']) == 3 and report['renderer']
    job.review(out,out.parent/'质量检查报告.md')
    job.publish(True)
    assert git(root,'tag').splitlines() == ['V0.1','V1.0']
    assert not job.audit()
    assert not any(x.endswith('.png') for x in git(root,'ls-files').splitlines())
    print('PASS', report['renderer'])
