"""登记预览、检测手改并发布审核过的文件。"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from pptx import Presentation


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
    tmp.replace(path)


class Release:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.base = self.root / '.codex-pptx'
        config = json.loads((self.base/'项目配置.json').read_text('utf-8-sig'))
        self.name = config['name']
        if re.search(r'[<>:"/\\|?*\x00-\x1f]', self.name) or not self.name.strip():
            raise ValueError('项目名称不能作为文件名')
        self.log = self.base/'10-运行记录'/'交付记录.json'
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.state = json.loads(self.log.read_text('utf8')) if self.log.exists() else {'files': {}}

    def audit(self):
        """报告与登记时不同的文件，保留原件。"""
        return [key for key, sha in self.state['files'].items()
                if not (self.root/key).is_file() or digest(self.root/key) != sha]

    def track(self, path):
        self.state['files'][path.relative_to(self.root).as_posix()] = digest(path)

    def preview(self):
        """预留独立预览目录，避免覆盖上一次。"""
        for n in range(1, 100000):
            folder = self.base/'07-预览版本'/f'V0.{n}'
            try:
                folder.mkdir(parents=True)
            except FileExistsError:
                continue
            return folder/f'{self.name}_V0.{n}.pptx'
        raise RuntimeError('预览版本数超限')

    def review(self, deck, report, speech=None):
        """检查通过后登记确切的预览文件、检查报告和选配讲稿。"""
        files = [Path(p).resolve(strict=True) for p in (deck, report, speech) if p]
        if not files[0].is_relative_to((self.base/'07-预览版本').resolve()):
            raise ValueError('只接受预览目录中的 PPTX')
        if files[0].suffix.lower() != '.pptx' or not len(Presentation(files[0]).slides):
            raise ValueError('缺少有效页面')
        if any(not p.is_relative_to(self.base) or p.suffix.lower() != '.md' or
               not p.read_text('utf-8-sig').strip() for p in files[1:]):
            raise ValueError('报告和讲稿必须是过程目录内非空 Markdown')
        if len(files) == 3 and files[1] == files[2]:
            raise ValueError('报告与讲稿不能是同一文件')
        qa = files[1].with_name('文件结构检查.json')
        result = json.loads(qa.read_text('utf-8-sig'))
        if (not result.get('ok') or not result.get('renderer') or
                result.get('sha256') != digest(files[0])):
            raise ValueError('预览缺少匹配的实际渲染及通过的文件检查')
        for p in files:
            self.track(p)
        self.state['review'] = [p.relative_to(self.root).as_posix() for p in files]
        self.state['review_changes'] = {k: digest(self.root/k) if (self.root/k).is_file() else None
                                        for k in self.audit()}
        self.state['known_changes'] = self.audit()
        write_json(self.log, self.state)
        tag = files[0].parent.name
        if re.fullmatch(r'V0\.\d+',tag):
            manifest = self.base/'10-运行记录'/'历史'/'索引'/(tag+'.json')
            if not manifest.exists():
                subprocess.run([sys.executable, str(Path(__file__).with_name('project.py')), 'checkpoint',
                                str(self.root), f'docs: 审核预览{tag}', '--tag', tag],check=True)

    def publish(self, confirmed=False, major=False):
        if not confirmed or not self.state.get('review'):
            raise ValueError('需登记已检查预览并获得用户明确的定稿确认')
        keys = self.state['review']
        changed = self.audit()
        if (set(changed).intersection(keys) or changed != self.state['known_changes'] or
                any((digest(self.root/k) if (self.root/k).is_file() else None) != sha
                    for k,sha in self.state['review_changes'].items())):
            raise ValueError(f'发现外部变动，需重新审核 {changed}')
        pattern = re.compile(re.escape(self.name)+r'(?:_讲稿)?_V(\d+)\.(\d+)\.(?:pptx|md)', re.I)
        versions = [tuple(map(int, m.groups())) for p in [*self.root.iterdir(), *map(Path,self.state['files'])]
                    if (m := pattern.fullmatch(p.name))]
        a,b = max(versions, default=(0,0))
        tag = f'V{a+1}.0' if major or not a else f'V{a}.{b+1}'
        outputs = [(keys[0],self.root/f'{self.name}_{tag}.pptx')]
        if len(keys)==3:
            outputs.append((keys[2],self.root/f'{self.name}_讲稿_{tag}.md'))
        created = []
        try:
            for key, target in outputs:
                data = (self.root/key).read_bytes()
                if hashlib.sha256(data).hexdigest() != self.state['files'][key]:
                    raise ValueError('审核后文件已变化')
                with target.open('xb') as out:
                    created.append(target)
                    out.write(data)
                self.track(target)
            self.state.pop('review')
            write_json(self.log,self.state)
        except Exception:
            for target in created:
                target.unlink(missing_ok=True)
            raise
        print(*created,sep='\n')
        subprocess.run([sys.executable, str(Path(__file__).with_name('project.py')), 'checkpoint',
                        str(self.root), f'release: 完成{tag}正式交付','--tag',tag], check=True)
        return created


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['audit','preview','review','publish'])
    parser.add_argument('root')
    parser.add_argument('--deck')
    parser.add_argument('--report')
    parser.add_argument('--speech')
    for flag in ('confirmed','major','checked'):
        parser.add_argument('--'+flag,action='store_true')
    args = parser.parse_args()
    job = Release(args.root)
    if args.action == 'review':
        if not (args.checked and args.deck and args.report):
            parser.error('需 --deck --report 和完成审核后的 --checked')
        job.review(args.deck,args.report,args.speech)
    elif args.action == 'publish':
        job.publish(args.confirmed,args.major)
    else:
        print(getattr(job,args.action)())
