"""列出待生成图片，检查并回填外部图片。"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath, PureWindowsPath

from jsonschema import ValidationError
from PIL import Image

from preferences import checked, read


def inside(root, name):
    """仅允许可移植的项目内相对路径，拒绝链接越界。"""
    posix = PurePosixPath(name)
    windows = PureWindowsPath(name)
    if posix.is_absolute() or windows.anchor or "\\" in name or ":" in name or ".." in posix.parts:
        raise ValueError(f"Invalid project path: {name}")
    path = (root / posix).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError(f"Path escapes project: {name}")
    return path


def load(root, manifest):
    """校验任务清单及其输出路径。"""
    if not manifest.resolve().is_relative_to(root):
        raise ValueError("Manifest must be inside .codex-pptx")
    tasks = checked(read(manifest), "image-tasks.schema.json")
    if len({task["task_id"] for task in tasks}) != len(tasks):
        raise ValueError("Duplicate task ID")
    outputs = [inside(root, task["output"]) for task in tasks]
    if len(set(outputs)) != len(tasks):
        raise ValueError("Duplicate task output")
    for task, output in zip(tasks, outputs):
        if output.suffix.lower() != ".png":
            raise ValueError(f"PNG output required: {output.name}")
        directory = output.relative_to(root).parts[0]
        if directory not in {"03-视觉设计", "04-公共素材", "05-逐页制作"}:
            raise ValueError(f"Invalid output directory: {directory}")
        for reference in task["references"]:
            if not inside(root, reference).is_file():
                raise ValueError(f"Missing reference: {reference}")
    return tasks


def inspect(data, task):
    """验证实际格式、像素尺寸及透明图是否包含可见与透明像素。"""
    with Image.open(BytesIO(data)) as image:
        image.verify()
    with Image.open(BytesIO(data)) as image:
        image.load()
        if image.format != "PNG" or getattr(image, "n_frames", 1) != 1:
            raise ValueError("Expected a static PNG")
        if image.width < task["min_width"] or image.height < task["min_height"]:
            raise ValueError("Image resolution below task minimum")
        if task["transparent_background"]:
            alpha = image.convert("RGBA").getchannel("A")
            low, high = alpha.getextrema()
            if low != 0 or high == 0:
                raise ValueError("Image must contain transparent and visible pixels")
    return sha256(data).hexdigest()


def run(root, manifest, action, task_id=None, source=None):
    """回填只创建新文件，已有结果通过重新校验识别。"""
    root = root.resolve()
    tasks = load(root, manifest)
    if action == "import":
        task = next((item for item in tasks if item["task_id"] == task_id), None)
        if task is None:
            raise ValueError(f"Unknown task: {task_id}")
        output = inside(root, task["output"])
        data = source.read_bytes()
        digest = inspect(data, task)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            try:
                stream.write(data)
            except OSError:
                output.unlink(missing_ok=True)
                raise
        return {"task_id": task_id, "output": task["output"], "sha256": digest}
    report = []
    for task in tasks:
        output = inside(root, task["output"])
        item = {**task, "status": "pending"}
        if output.exists():
            try:
                item.update(status="ready", sha256=inspect(output.read_bytes(), task))
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                item.update(status="invalid", error=str(exc))
        report.append(item)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("manifest", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("status")
    fill = commands.add_parser("import")
    fill.add_argument("task_id")
    fill.add_argument("source", type=Path)
    args = parser.parse_args()
    try:
        root = (args.workspace / ".codex-pptx").resolve()
        result = run(root, args.manifest, args.action, getattr(args, "task_id", None), getattr(args, "source", None))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, ValidationError, SyntaxError, Image.DecompressionBombError) as exc:
        parser.exit(2, f"Image task error / 图片任务错误: {getattr(exc, 'message', str(exc))}\n")


if __name__ == "__main__":
    main()
