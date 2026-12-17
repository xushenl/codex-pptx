"""PPTX 结构检查、实际渲染与视觉复核材料生成。"""
import argparse
import hashlib
import json
import os
import posixpath
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageOps
from pptx import Presentation


def check_alpha(path):
    """检查透明背景和可见主体，不以通道存在作为通过依据。"""
    with Image.open(path) as im:
        alpha = im.convert("RGBA").getchannel("A")
        low, high = alpha.getextrema()
        corners = [alpha.getpixel((x, y)) for x in (0, im.width-1)
                   for y in (0, im.height-1)]
        return {"file": str(path), "size": im.size, "alpha": [low, high],
                "ok": im.format == "PNG" and low == 0 and high > 0 and min(corners) == 0}


def inspect_deck(path, report):
    """校验压缩包、内部关系和幻灯片对象边界。"""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if len(names) != len(z.infolist()) or z.testzip():
            raise ValueError("压缩包存在重复或损坏部件")
        for name in names:
            if not name.endswith((".xml", ".rels")):
                continue
            root = ET.fromstring(z.read(name))
            if not name.endswith(".rels"):
                continue
            ids = set()
            for rel in root:
                key = rel.attrib["Id"]
                if key in ids:
                    raise ValueError(f"{name} 重复关系 {key}")
                ids.add(key)
                if rel.get("TargetMode") == "External":
                    continue
                target = unquote(rel.attrib["Target"].split("#")[0])
                base = posixpath.dirname(posixpath.dirname(name))
                part = posixpath.normpath(posixpath.join(base, target)).lstrip("/")
                if part not in names:
                    raise ValueError(f"{name} 缺失内部引用 {part}")
    deck = Presentation(str(path))
    w, h = deck.slide_width, deck.slide_height
    report["pages"] = len(deck.slides)
    if not report["pages"] or min(w, h) <= 0:
        raise ValueError("空文稿或无效尺寸")
    for i, slide in enumerate(deck.slides, 1):
        for shape in slide.shapes:
            x, y, a, b = shape.left, shape.top, shape.width, shape.height
            if None not in (x, y, a, b) and min(x, y, w-x-a, h-y-b) < -12700:
                report["warnings"].append(f"P{i:03} {shape.name} 边界超出页面超过 1 磅")
    return 1920, round(1920*h/w)


COM = r"""
$ErrorActionPreference='Stop'
$a=New-Object -ComObject $env:QA_ID
$p=$a.Presentations.Open($env:QA_SRC,-1,0,0)
try {
    if ($p.Slides.Count -ne [int]$env:QA_COUNT) { throw 'slide count mismatch' }
    for($i=1;$i -le $p.Slides.Count;$i++){
        $p.Slides.Item($i).Export((Join-Path $env:QA_DIR ('P{0:D3}.png' -f $i)), 'PNG',1920,[int]$env:QA_H)
    }
    if ($a.Path -match 'kingsoft|wps|office6') { 'WPS' } else { 'PowerPoint' }
} finally { $p.Close() }
"""


def render(path, out, size, report):
    """各候选在独立临时目录导出，避免拿到上次运行的页面。"""
    modes = ["PowerPoint.Application", "KWPP.Application"] if os.name == "nt" else []
    for mode in modes + ["LibreOffice"]:
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                folder = Path(tmp)
                src = folder / "input.pptx"
                shutil.copyfile(path, src)
                files = [folder / f"P{i+1:03}.png" for i in range(report["pages"])]
                if mode == "LibreOffice":
                    exe = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
                    subprocess.run([exe, "-env:UserInstallation="+(folder/"profile").as_uri(),
                                    "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                                   check=True, timeout=120, capture_output=True)
                    import fitz
                    with fitz.open(src.with_suffix(".pdf")) as pdf:
                        if len(pdf) != len(files):
                            raise ValueError("PDF 页数不符")
                        for page, target in zip(pdf, files):
                            scale = size[0]/page.rect.width
                            page.get_pixmap(matrix=fitz.Matrix(scale, scale)).save(str(target))
                    engine = mode
                else:
                    env = dict(os.environ, QA_ID=mode, QA_SRC=str(src), QA_DIR=tmp,
                               QA_COUNT=str(len(files)), QA_H=str(size[1]))
                    proc = subprocess.run([shutil.which("pwsh") or "powershell", "-NoProfile",
                                           "-NonInteractive", "-Command", COM], env=env,
                                          capture_output=True, timeout=180, errors="replace", text=True)
                    if proc.returncode:
                        raise RuntimeError(proc.stderr[-500:])
                    engine = proc.stdout.strip().splitlines()[-1]
                for file in files:
                    with Image.open(file) as im:
                        im.load()
                        if max(abs(a-b) for a,b in zip(im.size, size)) > 2:
                            raise ValueError(f"导出尺寸不符 {im.size}")
                out.mkdir(exist_ok=True)
                for file in files:
                    shutil.copyfile(file, out/file.name)
                report["renderer"] = engine
                return [out/file.name for file in files]
        except Exception as exc:
            report["attempts"].append(f"{mode}: {exc}")
    raise RuntimeError("没有成功完成实际渲染，禁止用效果图替代")


def previews(files, out, refs, report):
    """生成带页码的总览及左效果图、右实渲图。"""
    cols = min(4, len(files))
    board = Image.new("RGB", (cols*400, ((len(files)+cols-1)//cols)*256), "#18253b")
    draw = ImageDraw.Draw(board)
    for i, file in enumerate(files):
        x, y = i%cols*400, i//cols*256
        with Image.open(file) as im:
            shot = im.convert("RGB")
        board.paste(ImageOps.pad(shot, (384,216), color="#101928"), (x+8,y+8))
        draw.text((x+8,y+228), file.stem, fill="white", font_size=16)
        if refs is None:
            continue
        candidates = [p for p in [refs/file.name, refs/file.stem/"效果图.png",
                      *refs.glob(file.stem+"-*/效果图.png")] if p.is_file()]
        if len(candidates) != 1:
            report["warnings"].append(file.stem+" 效果图缺失或不唯一")
            continue
        pair = Image.new("RGB", (shot.width*2+10,shot.height), "#18253b")
        with Image.open(candidates[0]) as ref:
            pair.paste(ImageOps.pad(ref.convert("RGB"), shot.size, color="#18253b"))
        pair.paste(shot, (shot.width+10,0))
        (out/"效果对比").mkdir(exist_ok=True)
        pair.save(out/"效果对比"/file.name)
        report["compared"].append(file.stem)
    board.save(out/"全部页面预览.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--refs", type=Path)
    parser.add_argument("--alpha", type=Path, action="append", default=[])
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    project = next((p for p in (out,*out.parents) if p.name == ".codex-pptx"), None)
    refs = args.refs or (project/"05-逐页制作" if project else None)
    r = dict(errors=[], warnings=[], attempts=[], assets=[], compared=[], renderer=None, pages=0)
    try:
        r["sha256"] = hashlib.sha256(args.file.read_bytes()).hexdigest()
        size = inspect_deck(args.file, r)
        for asset in args.alpha:
            result = check_alpha(asset)
            r["assets"].append(result)
            if not result["ok"]:
                r["errors"].append(f"透明检查失败 {asset}")
        if not args.check_only:
            files = render(args.file, out/"页面预览", size, r)
            previews(files, out, refs, r)
    except Exception as exc:
        r["errors"].append(f"{type(exc).__name__}: {exc}")
    r["ok"] = not r["errors"]
    (out/"文件结构检查.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf8")
    lines = ["# 质量检查报告", f"自动检查{'通过' if r['ok'] else '失败'}",
             f"实际渲染器 {r['renderer'] or '未完成'}", f"页数 {r['pages']}，已生成对比 {len(r['compared'])} 页",
             "须人工核对文字溢出、遮挡、历史内容、透明边缘和视觉一致性。"]
    (out/"质量检查报告.md").write_text("\n\n".join(lines+r["errors"]+r["warnings"]), encoding="utf8")
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

