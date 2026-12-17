"""提取结构、主题和媒体，按版式及几何特征推荐代表页。"""
import json
import hashlib
from pathlib import Path
from zipfile import ZipFile
from pptx import Presentation
from pptx.oxml.ns import qn


def describe(s):
    d = dict(id=s.shape_id, name=s.name, type=str(s.shape_type),
             bounds=[s.left, s.top, s.width, s.height], rotation=s.rotation,
             placeholder=str(s.placeholder_format.type) if s.is_placeholder else None,
             text=s.text if s.has_text_frame else "")
    if hasattr(s, "shapes"):
        d["children"] = [describe(c) for c in s.shapes]
    d["fonts"] = [dict(r.attrib) for r in s._element.xpath('.//a:rPr | .//a:defRPr')]
    d["faces"] = sorted({n.get("typeface","") for n in s._element.xpath('.//a:latin | .//a:ea')})
    d["colors"] = [n.get("val") for n in s._element.xpath('.//a:srgbClr | .//a:schemeClr')]
    return d


def analyze(source, out, pages, discard):
    source, out = Path(source), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    dest = out/"精简模板.pptx"
    if source.resolve() == dest.resolve():
        raise ValueError("不能覆盖模板")
    prs = Presentation(str(source))
    data = dict(width=prs.slide_width, height=prs.slide_height, slides=[], media={})
    with ZipFile(source) as z:
        for name in z.namelist():
            if name.startswith(("ppt/media/", "ppt/theme/")) and not name.endswith("/"):
                blob = z.read(name)
                target = out/"提取素材"/Path(name).name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(blob)
                data["media"][name] = hashlib.sha256(blob).hexdigest()
    seen = {}
    index = ["# 模板页面索引", ""]
    for i, slide in enumerate(prs.slides, 1):
        layout = slide.slide_layout
        shapes = [describe(s) for s in slide.shapes]
        role = "封面" if i == 1 else "结束" if i == len(prs.slides) else "内容"
        if role == "内容":
            title = "".join(d["text"] for d in shapes).replace(" ", "")
            if "目录" in title[:12]:
                role = "目录"
            elif any(s.has_chart for s in slide.shapes):
                role = "图表"
            elif any(s.has_table for s in slide.shapes):
                role = "表格"
            elif "节标题" in layout.name:
                role = "章节"
            elif any("PICTURE" in d["type"] for d in shapes):
                role = "图文"
        key = (role, layout.part.partname, tuple((d["type"], tuple(d["bounds"])) for d in shapes))
        seen.setdefault(key, i)
        refs = {r.rId: str(r.target_part.partname) for r in slide.part.rels.values() if not r.is_external}
        data["slides"].append(dict(page=i, role=role, representative=seen[key], layout=layout.name,
            master=str(layout.slide_master.part.partname), relationships=refs, shapes=shapes,
            animation=bool(slide._element.xpath("./p:timing")), transition=bool(slide._element.xpath("./p:transition"))))
        index.append(f"- P{i:03} {role} · {layout.name} · 代表页 {seen[key]} · {len(shapes)} 个对象")
    keep = sorted(set(map(int, pages.split(",")))) if pages else list(seen.values())
    if not keep or min(keep)<1 or max(keep)>len(prs.slides):
        raise ValueError("代表页码越界")
    data["selected"] = keep
    (out/"模板结构.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")
    (out/"模板页面索引.md").write_text("\n".join(index)+f"\n\n精简模板依次对应原页 {keep}", "utf8")
    items = [s for p in data["slides"] for s in p["shapes"]]
    faces = sorted({f for s in items for f in s["faces"]})
    colors = sorted({c for s in items for c in s["colors"] if c})
    (out/"模板风格分析.md").write_text(f"""# 模板风格分析（结构初稿）

- 页面尺寸（EMU） {prs.slide_width} × {prs.slide_height}
- 显式字体 {faces}
- 显式色值和主题色引用 {colors}
- 代表页 {keep}

## 视觉复核

请结合逐页渲染确认背景、固定标识、历史文案、版式变体和字体继承。
""", "utf8")
    discard(prs, set(range(len(prs.slides))) - {i-1 for i in keep})
    prs.save(str(dest))
