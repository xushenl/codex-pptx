"""按页面配置构建演示文稿，模板页码从 1 开始。"""
import argparse
import json
from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Pt, Inches

REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def discard(prs, indices):
    """删除原页并清除可能指向旧页的自定义放映和分节。"""
    ids = prs.slides._sldIdLst
    for i in sorted(indices, reverse=True):
        item = ids[i]
        ids.remove(item)
        prs.part.drop_rel(item.rId)
    for node in prs._element.xpath('./p:custShowLst | .//*[local-name()="sectionLst"]'):
        node.getparent().remove(node)


def clone(prs, original, cfg):
    """复制模板页，保留版式和背景，仅转移仍在使用的关系。"""
    slide = prs.slides.add_slide(original.slide_layout)
    root = slide._element
    root[:] = [deepcopy(n) for n in original._element]
    root.attrib.clear()
    root.attrib.update(original._element.attrib)
    root.attrib.pop("show", None)
    # add_slide 已缓存形状树，替换 XML 后需重新绑定。
    slide.__dict__.pop("shapes", None)
    slide.__dict__.pop("placeholders", None)
    for n in root.xpath("./p:timing | ./p:transition | ./p:extLst"):
        root.remove(n)
    keep = cfg.get("keep_ids")
    remove = cfg.get("remove_ids", [])
    replace = cfg.get("replace", {})
    for s in list(slide.shapes):
        key = str(s.shape_id)
        if key in replace:
            if not s.has_text_frame:
                raise ValueError("替换目标必须是文字对象 " + key)
            s.text = replace[key]
        elif s.shape_id in remove or (s.shape_id not in (keep or []) and
                (keep is not None or s.is_placeholder or s.has_table or s.has_chart
                 or (s.has_text_frame and s.text.strip()))):
            s._element.getparent().remove(s._element)
    for n in root.iter():
        for k, rid in list(n.attrib.items()):
            if not k.startswith(REL) or not rid:
                continue
            r = original.part.rels[rid]
            if r.reltype.endswith("/slide"):
                if n.tag in (qn("a:hlinkClick"), qn("a:hlinkMouseOver")):
                    n.getparent().remove(n)
                    continue
                raise ValueError("不支持复制跨页引用")
            target = r.target_ref if r.is_external else r.target_part
            n.set(k, slide.part.relate_to(target, r.reltype, r.is_external))
    return slide


def draw(shapes, e, folder, w, h):
    """按相对坐标放置元素，图片默认等比居中。"""
    kind = e["type"]
    if kind == "group":
        obj = shapes.add_group_shape()
        for child in sorted(e["elements"], key=lambda x: x.get("z_index", 0)):
            draw(obj.shapes, child, folder, w, h)
    else:
        x, y, a, b = [round(e.get(k, d)*scale) for k, d, scale in
                      [('x', 0, w), ('y', 0, h), ('width', 1, w), ('height', 1, h)]]
        if min(a, b) <= 0:
            raise ValueError("元素尺寸必须为正")
        if kind == "image":
            obj = shapes.add_picture(str(folder / e["source"]), x, y)
            ratio = min(a/obj.width, b/obj.height)
            obj.width, obj.height = round(obj.width*ratio), round(obj.height*ratio)
            obj.left += (a-obj.width)//2
            obj.top += (b-obj.height)//2
            if e.get("alt"):
                obj._element.xpath("./p:nvPicPr/p:cNvPr")[0].set("descr", e["alt"])
        elif kind == "text":
            obj = shapes.add_textbox(x, y, a, b)
            tf = obj.text_frame
            tf.auto_size = None
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.text = e["text"]
            for p in tf.paragraphs:
                p.alignment = getattr(PP_ALIGN, e.get("align", "left").upper())
                for run in p.runs:
                    f = run.font
                    f.name = e.get("font", "微软雅黑")
                    f.size = Pt(e.get("font_size", 20))
                    f.bold = e.get("bold", False)
                    f.color.rgb = RGBColor.from_string(e.get("color", "222222").lstrip("#"))
                    rp = run._r.get_or_add_rPr()
                    rp.append(rp.makeelement(qn("a:ea"), {"typeface": f.name}))
        else:
            raise ValueError("未知元素 " + kind)
    obj.name = e.get("name") or e.get("id") or obj.name
    obj.rotation = e.get("rotation", 0)
    return obj


def build(directory, output, template=None):
    base = Path(directory)
    tpl = Path(template) if template else base/"03-视觉设计/项目模板.pptx"
    if template or tpl.exists():
        prs = Presentation(str(tpl))
        if tpl.resolve() == Path(output).resolve():
            raise ValueError("不能覆盖模板")
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(40/3), Inches(7.5)
    originals = list(prs.slides)
    folders = sorted(d for d in (base/"05-逐页制作").glob("P[0-9]*-*") if d.is_dir())
    if not folders:
        raise ValueError("找不到页面")
    for folder in folders:
        cfg = json.loads((folder/"页面配置.json").read_text("utf-8-sig"))
        mode = cfg.get("mode", "native")
        if mode not in ("native", "template", "image"):
            raise ValueError(mode)
        if originals:
            idx = cfg.get("template_slide", 1)
            if not 1 <= idx <= len(originals):
                raise ValueError(f"{folder}: 模板页码越界")
            slide = clone(prs, originals[idx-1], cfg)
        elif mode == "template" or "template_slide" in cfg:
            raise ValueError("需要有效的项目模板")
        else:
            slide = prs.slides.add_slide(min(prs.slide_layouts, key=lambda l: len(l.placeholders)))
        elements = cfg.get("elements", [])
        if mode == "image":
            elements = elements or [dict(type="image", source=cfg.get("source", "效果图.png"))]
            if len(elements) != 1 or elements[0]["type"] != "image":
                raise ValueError("整图直出需要一张图片")
        for e in sorted(elements, key=lambda x: x.get("z_index", 0)):
            obj = draw(slide.shapes, e, folder, prs.slide_width, prs.slide_height)
            if mode == "image":
                slide.shapes._spTree.insert(2, obj._element)
        if cfg.get("notes"):
            slide.notes_slide.notes_text_frame.text = cfg["notes"]
    discard(prs, range(len(originals)))
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "analyze", "extract"])
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--template", type=Path)
    parser.add_argument("--pages", help="代表页码，逗号分隔")
    args = parser.parse_args()
    if args.command == "build":
        build(args.source, args.output, args.template)
    else:
        from deck_analysis import analyze
        analyze(args.source, args.output, args.pages, discard)
