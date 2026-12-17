"""解析用户偏好和项目偏好。"""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from jsonschema import validate, ValidationError

SCHEMAS = Path(__file__).resolve().parents[1] / "assets" / "schemas"
DEFAULTS = {
    "language": "auto", "default_mode": "native", "guidance": "standard",
    "batch_size": 5, "git_mode": "light", "slide_ratio": "16:9",
    "renderer": "auto", "image_provider": "host", "max_retries": 3,
    "preserve_history": True,
}


def data_directory():
    """定位用户数据目录，允许安装环境显式覆盖。"""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return Path(os.environ.get("CODEX_PPTX_DATA_HOME", base / "codex-pptx"))


def checked(value, schema):
    validate(value, json.loads((SCHEMAS / schema).read_text(encoding="utf-8")))
    return value


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    """先写临时文件，再原子替换 JSON。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def resolve(workspace, overrides):
    """当前请求优先，其次是项目、用户和内置默认值。"""
    user = data_directory() / "config.json"
    root = workspace / ".codex-pptx"
    project = root / "项目配置.json"
    local = root / "项目偏好.json"
    result = DEFAULTS.copy()
    if user.is_file():
        result.update(checked(read(user), "preferences.schema.json"))
    if project.is_file():
        result["git_mode"] = read(project)["git"]
    if local.is_file():
        result.update(checked(read(local), "preferences.schema.json"))
    result.update(checked(overrides, "preferences.schema.json"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["resolve", "set-user", "set-project"])
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--values", default="{}", help="UTF-8 JSON 文件路径或 JSON 对象")
    args = parser.parse_args()
    try:
        values = json.loads(args.values) if args.values.lstrip().startswith("{") else read(Path(args.values))
        checked(values, "preferences.schema.json")
        if args.action == "resolve":
            print(json.dumps(resolve(args.workspace, values), ensure_ascii=False))
            return
        root = args.workspace / ".codex-pptx"
        if args.action == "set-project" and not (root / "项目配置.json").is_file():
            raise ValueError("Project must be initialized / 请先初始化项目")
        path = data_directory() / "config.json" if args.action == "set-user" else root / "项目偏好.json"
        merged = {**(read(path) if path.is_file() else {}), **values}
        write(path, checked(merged, "preferences.schema.json"))
        print(path)
    except (OSError, ValueError, ValidationError) as exc:
        parser.exit(2, f"Configuration error / 配置错误: {getattr(exc, 'message', str(exc))}\n")


if __name__ == "__main__":
    main()
