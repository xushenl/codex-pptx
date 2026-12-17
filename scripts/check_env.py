"""检查依赖或核对一个 JSON 文件。"""
import argparse
import json
import shutil
from pathlib import Path
from importlib.metadata import version
import jsonschema

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',nargs='?',choices=['project','slide','asset'])
    p.add_argument('file',nargs='?',type=Path)
    a = p.parse_args()
    if a.kind:
        if not a.file:
            p.error('请指定文件路径')
        path = Path(__file__).resolve().parents[1]/'assets'/'schemas'/f'{a.kind}.schema.json'
        jsonschema.validate(json.loads(a.file.read_text('utf-8-sig')),json.loads(path.read_text('utf8')))
        print('结构校验通过')
    else:
        for pkg in ['python-pptx','Pillow','lxml','jsonschema','PyYAML']:
            print(pkg,version(pkg))
        print('Git',shutil.which('git'))
