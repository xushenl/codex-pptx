"""构建安装包、源码包和独立示例包。"""
import argparse
import hashlib
from pathlib import Path
import re
import zipfile

RUNTIME = (
    "SKILL.md", "README.md", "README.en.md", "LICENSE", "requirements.txt",
    "CHANGELOG.md", "install.py", "install.ps1", "install.sh", "uninstall.ps1",
    "uninstall.sh", "agents", "assets", "references", "scripts",
)
SOURCE = RUNTIME + (
    ".github", ".gitignore", "docs", "tests", "tools", "openspec",
    "CONTRIBUTING.md", "SECURITY.md", "PRIVACY.md",
)
EXAMPLES = ("01-native-rebuild", "02-template-refinement", "03-image-direct")
VERSION = re.compile(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?")
BLOCKED = {".git", ".codex-pptx", ".venv", "venv", "__pycache__", "cache", "logs", "node_modules"}
SAFE_EXTENSIONS = {".md", ".txt", ".py", ".ps1", ".sh", ".yml", ".yaml", ".json",
                   ".toml", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".pptx"}


def files(root, entries):
    """仅收集允许的普通文件，并跳过各级目录中的本地状态。"""
    for entry in entries:
        path = root / entry
        for file in sorted(path.rglob("*") if path.is_dir() else [path]):
            relative = file.relative_to(root)
            if any(part.lower() in BLOCKED or part.startswith(".") and part not in {".github", ".gitignore"}
                   for part in relative.parts):
                continue
            if any((root.joinpath(*relative.parts[:i])).is_symlink()
                   or (root.joinpath(*relative.parts[:i])).is_junction()
                   for i in range(1, len(relative.parts) + 1)):
                continue
            if file.is_file() and (file.suffix.lower() in SAFE_EXTENSIONS or file.name in {"LICENSE", ".gitignore"}):
                yield file, relative


def make_zip(destination, root, entries, prefix, version=None):
    """使用固定时间戳生成 ZIP，并保留 Shell 脚本的可执行权限。"""
    with zipfile.ZipFile(destination, "x", zipfile.ZIP_DEFLATED) as archive:
        for file, relative in files(root, entries):
            item = zipfile.ZipInfo(f"{prefix}/{relative.as_posix()}", (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (0o100755 if file.suffix == ".sh" else 0o100644) << 16
            archive.writestr(item, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        if version:
            item = zipfile.ZipInfo(f"{prefix}/VERSION", (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, version + "\n")


def build(root, output, version, examples=None):
    """检查发行输入，构建压缩包并生成 SHA-256 清单。"""
    if not VERSION.fullmatch(version):
        raise ValueError("版本必须形如 v1.0.0 或 v1.0.0-rc.1")
    missing = [entry for entry in RUNTIME if not (root / entry).exists()]
    if missing:
        raise ValueError(f"安装包缺少文件 {', '.join(missing)}")
    if examples is None and "-" not in version:
        raise ValueError("稳定版需要完整示例目录")
    if examples is not None:
        for entry in EXAMPLES:
            if not any(relative.suffix == ".pptx" for _, relative in files(examples, [entry])):
                raise ValueError(f"示例缺少演示文稿 {entry}")
        if not (examples / "LICENSE").is_file():
            raise ValueError("示例目录缺少 LICENSE")
    if output.exists() and any(output.iterdir()):
        raise ValueError("发行输出目录必须为空")
    output.mkdir(parents=True, exist_ok=True)
    prefix = f"codex-pptx-{version}"
    packages = [(root, RUNTIME, ""), (root, SOURCE, "-source")]
    if examples is not None:
        packages.append((examples, (*EXAMPLES, "LICENSE", "README.md"), "-examples"))
    for source, entries, suffix in packages:
        make_zip(output / f"{prefix}{suffix}.zip", source, entries, prefix + suffix,
                 None if suffix == "-examples" else version)
    with (output / "SHA256SUMS.txt").open("x", encoding="ascii", newline="\n") as manifest:
        for archive in sorted(output.glob("*.zip")):
            with archive.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            manifest.write(f"{digest}  {archive.name}\n")


def main():
    """从命令行读取发行输入和目标目录。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--examples", type=Path)
    args = parser.parse_args()
    try:
        build(args.root, args.output, args.version, args.examples)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
