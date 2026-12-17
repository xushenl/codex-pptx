"""单工作空间项目管理。命令入口见 references/项目接口.md。"""
import argparse
import sys
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile

CONFIG = "项目配置.json"
PAGES = "05-逐页制作"
HISTORY = "10-运行记录/历史"
STATES = ["待制作", "提示词完成", "效果图完成", "素材完成", "已组装", "已检查", "已确认", "待修改"]
DIRS = ["01-原始资料", "02-模板分析", "03-视觉设计", "04-公共素材", PAGES,
        "06-制作脚本", "07-预览版本", "08-质量检查", "10-运行记录"]


def seed(folder, names, **fields):
    """首次创建时带入模板，恢复和重排不覆盖已填写内容。"""
    for name in names:
        dest = folder / (name + ".md")
        if dest.exists():
            continue
        source = Path(__file__).resolve().parents[1] / "assets/templates" / dest.name
        content = source.read_text("utf-8-sig")
        for key, val in fields.items():
            content = content.replace("{{" + key + "}}", val)
        write(dest, content)


def write(path, value):
    """在同目录原子替换，避免中断留下半份配置。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(uuid.uuid4().hex)
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(value, encoding="utf-8")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(root, *args):
    """隔离父仓库及调用者的 Git 环境，不访问远端。"""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    if args[0] != "init":
        require((root / ".git").is_dir(), "缺少项目独立仓库")
    return subprocess.check_output(
        ["git", "-c", "user.name=codex-pptx", "-c", "user.email=project@localhost",
         "-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false", *args],
        cwd=root, env=env, encoding="utf-8").strip()


def setup(root, mode):
    if mode == "off":
        return
    git(root, "init", "-q")
    ignore = ("*\n!*/\n!.gitignore\n!*.md\n!*.json\n!*.py\n!*.js\n!*.ps1\n!*.yaml\n"
              if mode == "light" else "")
    write(root / ".gitignore", ignore + "/07-预览版本/\n/10-运行记录/\n__pycache__/\n*.log\n页面预览.png\n效果对比.png\n")


def safe(path):
    return not path.is_symlink() and not getattr(path, "is_junction", lambda: False)()


def files(root):
    """不追随链接，防止把项目外文件带入快照。"""
    for folder, dirs, names in os.walk(root):
        base = Path(folder)
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in dirs + names:
            require(safe(base / name), f"不支持链接 {name}")
        for name in names:
            yield base / name


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checkpoint(workspace, message, tag=None):
    """按内容去重保存历史依赖，轻量和关闭 Git 时也能恢复。"""
    root = Path(workspace).resolve() / ".codex-pptx"
    cfg = read(root / CONFIG)
    enabled = cfg["git"] != "off"
    if tag:
        require(re.fullmatch(r"V\d+\.\d+", tag), "版本标签应为 Va.b")
        if enabled:
            require(not git(root, "tag", "-l", tag), "标签已存在")
    history = root / HISTORY
    key = tag or uuid.uuid4().hex
    manifest = history / "索引" / (key + ".json")
    require(not manifest.exists(), "已有该版本")
    if tag:
        # 轻量仓库也保留版本记录，以便从标签定位本地素材快照。
        write(root / "版本记录" / (tag + ".json"), {"version": tag, "message": message})
    objects = history / "对象"
    objects.mkdir(parents=True, exist_ok=True)
    index = {}
    for path in files(root):
        rel = path.relative_to(root)
        if history in path.parents or rel.parts[0] == "07-预览版本" or path.suffix == ".log":
            continue
        sha = digest(path)
        target = objects / sha
        if not target.exists():
            shutil.copyfile(path, target)
        index[rel.as_posix()] = sha
    if enabled:
        git(root, "add", "-A", "--", ".")
        if git(root, "diff", "--cached", "--name-only"):
            git(root, "commit", "-qm", message)
        if tag:
            git(root, "tag", tag)
    write(manifest, {"message": message, "files": index})
    return key


def progress(root, cfg):
    pages = cfg["pages"]
    done = sum(p["status"] in ("已检查", "已确认") for p in pages)
    rows = [f"# {cfg['name']}", f"\n已检查 {done}/{len(pages)} 页\n"]
    rows.extend(f"- {p['dir']} ({p['id']}) {p['status']}" for p in pages)
    write(root / "制作进度.md", "\n".join(rows) + "\n")
    write(root / CONFIG, cfg)


def reorder(root, pages, removed):
    """先暂存变动页，避免同名页互换时覆盖。删除页移入历史区。"""
    base = root / PAGES
    changes = {}
    moves = []
    for n, page in enumerate(pages, 1):
        old = page.get("dir")
        new = f"P{n:03}-{page['title']}"
        if old and old != new:
            changes[old] = new
            moves.append((base / old, base / new))
        page["dir"] = new
    if removed:
        moves.append((base / removed["dir"], root / "10-运行记录/已删除" / removed["id"]))
    for src, dst in moves:
        require(src.resolve().parent == base and safe(src) and src.is_dir(), "原页面路径异常")
    sources = {s for s, _ in moves}
    for p in pages:
        dst = base / p["dir"]
        if p.get("new") or dst in [d for _, d in moves]:
            require(not dst.exists() or dst in sources, "页面目录冲突")
    staged = []
    try:
        for src, dst in moves:
            tmp = base / uuid.uuid4().hex
            src.rename(tmp)
            staged.append((src, tmp, dst))
        for _, tmp, dst in staged:
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp.rename(dst)
    except OSError:
        for _, tmp, dst in staged:
            if not tmp.exists():
                dst.rename(tmp)
        for src, tmp, _ in staged:
            tmp.rename(src)
        raise
    if changes:
        pattern = re.compile(r"(?<![^/\\])(" + "|".join(map(re.escape, changes)) + r")(?=[/\\]|$)")
        def update(obj):
            if isinstance(obj, str):
                return pattern.sub(lambda m: changes[m[0]], obj)
            if isinstance(obj, list):
                return [update(x) for x in obj]
            if isinstance(obj, dict):
                return {k: update(v) for k, v in obj.items()}
            return obj
        for folder in [PAGES, "04-公共素材", "06-制作脚本"]:
            for path in (root / folder).rglob("*.json"):
                if "历史版本" not in path.parts:
                    data = read(path)
                    if data != update(data):
                        write(path, update(data))
    for page in pages:
        if page.pop("new", False):
            (base / page["dir"] / "素材").mkdir(parents=True)
            seed(base / page["dir"], ["页面设计", "生成提示词"], 页面ID=page["id"],
                 页面标题=page["title"], 页码=page["dir"][:4])


def validate_name(name):
    require(name and not re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            and name == name.strip().rstrip("."), "名称不合法")


def conflicts(root, cfg):
    allowed = set(cfg.get("inputs", []))
    return [p.name for p in root.parent.iterdir() if p.suffix.lower() in (".ppt", ".pptx", ".pptm")
            and p.name not in allowed and not (cfg.get("initialized") and re.fullmatch(
                re.escape(cfg["name"]) + r"_V\d+\.\d+\.pptx", p.name, re.I))]


def restore(root, source):
    """仅恢复到空工作空间，拒绝越界路径、Git 元数据及重复文件。"""
    require(not any(root.parent.iterdir()), "请在空工作空间恢复")
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        dest = Path(tmp) / "project"
        dest.mkdir()
        with zipfile.ZipFile(source) as archive:
            for item in archive.infolist():
                rel = Path(item.filename)
                require(not rel.anchor and ".." not in rel.parts and ":" not in item.filename
                        and all(part.rstrip(". ").lower() != ".git" for part in rel.parts), "非法归档路径")
                path = dest / rel
                require(path.resolve().is_relative_to(dest.resolve()), "路径越界")
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as src, path.open("xb") as out:
                    shutil.copyfileobj(src, out)
        cfg = read(dest / CONFIG)
        for folder in DIRS:
            (dest / folder).mkdir(exist_ok=True)
        for page in cfg["pages"]:
            require(Path(page["dir"]).name == page["dir"] and page["dir"].startswith("P")
                    and ":" not in page["dir"], "页面路径无效")
            (dest / PAGES / page["dir"] / "素材").mkdir(parents=True, exist_ok=True)
        setup(dest, cfg["git"])
        dest.rename(root)
    return checkpoint(root.parent, "restore: 恢复项目")


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="cmd", required=True)
    for cmd in "init add remove move state status checkpoint archive restore".split():
        sub = commands.add_parser(cmd)
        sub.add_argument("workspace", type=Path)
        if cmd == "init":
            sub.add_argument("name")
            sub.add_argument("--git", choices=["light", "full", "off"])
            sub.add_argument("--input", action="append", default=[])
        if cmd == "add":
            sub.add_argument("title")
            sub.add_argument("--at", type=int)
        if cmd in ("remove", "move", "state"):
            sub.add_argument("page")
        if cmd == "move":
            sub.add_argument("at", type=int)
        if cmd == "state":
            sub.add_argument("status", choices=STATES)
        if cmd == "checkpoint":
            sub.add_argument("message")
            sub.add_argument("--tag")
        if cmd in ("archive", "restore"):
            sub.add_argument("file", type=Path)
            if cmd == "archive":
                sub.add_argument("--version")
    a = parser.parse_args(argv)
    cmd = a.cmd
    ws = a.workspace.resolve()
    root = ws / ".codex-pptx"
    require(safe(root), "项目目录不能是链接")
    if cmd in ("restore", "init"):
        ws.mkdir(parents=True, exist_ok=True)
    if cmd == "restore":
        return restore(root, a.file)
    if cmd == "init" and not root.exists():
        validate_name(a.name)
        cfg = dict(name=a.name, git=a.git or "light", inputs=[Path(x).name for x in a.input],
                   pages=[], next_id=1)
        extra = conflicts(root, cfg)
        require(not extra, f"请更换工作目录或用 --input 指定资料 {extra}")
        if any((parent / ".git").exists() for parent in root.parents):
            print("工作空间位于已有仓库，请在父仓库忽略 .codex-pptx/，避免重复跟踪", file=sys.stderr)
        root.mkdir()
        for folder in DIRS:
            (root / folder).mkdir()
        setup(root, cfg["git"])
        seed(root, ["制作需求", "PPT大纲", "视觉设计规范"], 项目名=a.name, 确认状态="未确认")
        cfg["initialized"] = True
        progress(root, cfg)
        checkpoint(ws, "init: 初始化制作项目")
        return cfg
    cfg = read(root / CONFIG)
    extra = conflicts(root, cfg)
    if cmd == "status":
        return dict(cfg, conflicts=extra)
    if cmd == "checkpoint":
        return checkpoint(ws, a.message, a.tag)
    if cmd == "archive":
        require(not a.file.resolve().is_relative_to(root), "归档须放在过程目录外")
        if a.version:
            require(re.fullmatch(r"V\d+\.\d+|[a-f0-9]{32}", a.version), "版本号无效")
            history = root / HISTORY
            index = read(history / "索引" / (a.version + ".json"))["files"]
            entries = [(history / "对象" / sha, rel) for rel, sha in index.items()]
            for path, rel in entries:
                require(re.fullmatch("[a-f0-9]{64}", index[rel]) and digest(path) == index[rel], "快照损坏")
        else:
            entries = [(p, p.relative_to(root)) for p in files(root)]
        with zipfile.ZipFile(a.file, "x", zipfile.ZIP_DEFLATED) as z:
            for path, rel in entries:
                z.write(path, rel)
        return str(a.file)
    require(not extra, f"发现其他 PPT，请更换工作目录 {extra}")
    if cmd == "init":
        require(cfg["name"] == a.name and a.git in (None, cfg["git"]), "已有其他项目或策略不同，请更换目录")
        return cfg
    pages = cfg["pages"]
    removed = None
    if cmd == "add":
        validate_name(a.title)
        page = dict(id=f"SL-{cfg['next_id']:04}", title=a.title, status=STATES[0], new=True)
        cfg["next_id"] += 1
    else:
        page = next((p for i, p in enumerate(pages, 1) if a.page in (str(i), p["id"], f"P{i:03}")), None)
        require(page, "找不到页面")
        if cmd == "state":
            page["status"] = a.status
        else:
            pages.remove(page)
            if cmd == "remove":
                removed = page
    if cmd in ("add", "move"):
        at = len(pages)+1 if a.at is None else a.at
        require(1 <= at <= len(pages)+1, "页码越界")
        pages.insert(at-1, page)
    if cmd != "state":
        checkpoint(ws, "chore: 保存重排前状态")
        reorder(root, pages, removed)
    progress(root, cfg)
    checkpoint(ws, f"feat: {cmd} {page['id']} {page['status']}")
    return page


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False))

