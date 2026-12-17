"""跨平台部署、更新和脱敏诊断入口。"""
import argparse
import hashlib
import json
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
import venv
import zipfile

SOURCE = Path(__file__).resolve().parent
MARKER = ".codex-pptx-install.json"
REQUIRED = ("SKILL.md", "requirements.txt", "scripts", "assets", "references", "agents")
OPTIONAL = ("install.py", "install.ps1", "install.sh", "uninstall.ps1", "uninstall.sh",
            "LICENSE", "README.md", "README.en.md", "CHANGELOG.md", "VERSION")
RELEASES = "https://github.com/xushenl/codex-pptx/releases/download/"
API = "https://api.github.com/repos/xushenl/codex-pptx/releases/latest"
PACKAGES = ("pptx", "PIL", "lxml", "jsonschema", "yaml", "fitz")


def data_root():
    """运行环境独立放置，避免污染已安装 Skill。"""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    override = os.environ.get("CODEX_PPTX_DATA_DIR") or os.environ.get("CODEX_PPTX_DATA_HOME")
    return Path(override).expanduser() if override else base / "codex-pptx"


def interpreter():
    return data_root() / ("venv/Scripts/python.exe" if os.name == "nt" else "venv/bin/python")


def linked(path):
    return path.is_symlink() or path.is_junction()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(path, top_level=True):
    """拒绝遍历安装目录中的联接，也保护清单之外的文件。"""
    files = {}
    for child in path.iterdir():
        if linked(child):
            raise ValueError("Unexpected link in managed files")
        if child.is_dir():
            files.update({f"{child.name}/{key}": value for key, value in inventory(child, False).items()})
        elif child.is_file() and not (top_level and child.name == MARKER):
            files[child.name] = digest(child)
    return files


def state(target, source):
    if linked(target):
        if target.resolve() != source.resolve():
            raise ValueError("Unmanaged link")
        return "Link"
    if not target.exists():
        return "Absent"
    marker = target / MARKER
    if not marker.is_file() or linked(marker):
        raise ValueError("Unmanaged installation")
    record = json.loads(marker.read_text(encoding="utf-8-sig"))
    expected = {key.replace(chr(92), "/"): value.lower() for key, value in record["files"].items()}
    if (Path(record["target"]).resolve() != target or "SKILL.md" not in expected
            or inventory(target) != expected):
        raise ValueError("Installation contains local changes")
    return "Copy"


def version(source):
    version_file = source / "VERSION"
    if version_file.is_file():
        value = version_file.read_text(encoding="utf-8").strip().removeprefix("v")
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", value):
            raise ValueError("Invalid distribution version")
        return value
    changelog = source / "CHANGELOG.md"
    match = re.search(r"\bv(\d+\.\d+(?:\.\d+)?(?:-[\w.]+)?)", changelog.read_text(encoding="utf-8"), re.I) if changelog.is_file() else None
    value = match.group(1) if match else "1.0.0"
    return value + ".0" if re.fullmatch(r"\d+\.\d+", value) else value


def setup_runtime(source, libreoffice):
    python = interpreter()
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(python.parents[1])
    args = [str(python), "-m", "pip", "--disable-pip-version-check", "install",
            "-r", str(source / "requirements.txt")]
    if libreoffice:
        args.append("PyMuPDF")
    subprocess.run(args, check=True)


def copy_item(source, target):
    if linked(source):
        raise ValueError("Unexpected link in distribution")
    if source.is_dir():
        target.mkdir()
        for child in source.iterdir():
            if child.name not in {"__pycache__", ".git", ".venv"} and child.suffix != ".pyc":
                copy_item(child, target / child.name)
    elif source.is_file():
        shutil.copyfile(source, target)


def deploy(source, target, mode, current, dependencies, libreoffice):
    """同卷暂存，通过清单校验后切换，失败时恢复旧安装。"""
    if source == target.resolve() or target.is_relative_to(source):
        if not (mode == current == "Link"):
            raise ValueError("Install destination overlaps source")
    if current not in ("Absent", mode):
        raise ValueError("Uninstall before changing installation mode")
    for name in REQUIRED:
        if not (source / name).exists():
            raise ValueError(f"Missing distribution entry {name}")
    if dependencies:
        setup_runtime(source, libreoffice)
    target.parent.mkdir(parents=True, exist_ok=True)
    if mode == "Link":
        if current == "Absent":
            if os.name == "nt":
                # 使用参数传递路径，避免将路径拼入命令。
                env = dict(os.environ, CODEX_PPTX_LINK=str(target), CODEX_PPTX_SOURCE=str(source))
                subprocess.run(["pwsh", "-NoProfile", "-Command",
                                "New-Item -ItemType Junction -Path $env:CODEX_PPTX_LINK "
                                "-Target $env:CODEX_PPTX_SOURCE -ErrorAction Stop | Out-Null"],
                               env=env, check=True)
            else:
                target.symlink_to(source, target_is_directory=True)
        return
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        stage, backup = Path(directory) / "stage", Path(directory) / "backup"
        stage.mkdir()
        for name in REQUIRED + OPTIONAL:
            if (source / name).exists():
                copy_item(source / name, stage / name)
        files = inventory(stage)
        if "SKILL.md" not in files:
            raise ValueError("Invalid staged distribution")
        (stage / MARKER).write_text(json.dumps({"source": str(source), "target": str(target),
                                                "files": files}, ensure_ascii=False), encoding="utf-8")
        if current == "Copy":
            target.rename(backup)
        try:
            stage.rename(target)
        except OSError:
            if backup.exists():
                backup.rename(target)
            raise


def doctor(target, source):
    """仅报告固定字段与状态，不采集路径、账号或环境变量。"""
    python = interpreter()
    packages = dict.fromkeys(PACKAGES, False)
    if python.is_file():
        code = ("import importlib.util,json; print(json.dumps(["
                f"importlib.util.find_spec(p) is not None for p in {PACKAGES!r}]))")
        result = subprocess.run([str(python), "-c", code], capture_output=True, text=True, timeout=15)
        if result.returncode == 0:
            packages.update(zip(PACKAGES, json.loads(result.stdout)))
    try:
        installed = state(target, source)
    except (ValueError, OSError, KeyError):
        installed = "Unmanaged or modified"
    windows_renderers = {}
    if os.name == "nt":
        import winreg
        for name, key in {"powerpoint": "PowerPoint.Application", "wps": "KWPP.Application"}.items():
            try:
                with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, key + r"\CLSID"):
                    windows_renderers[name] = True
            except OSError:
                windows_renderers[name] = False
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    for base in filter(None, (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"))):
        soffice = soffice or (Path(base) / "LibreOffice/program/soffice.exe").is_file()
    soffice = soffice or Path("/Applications/LibreOffice.app/Contents/MacOS/soffice").is_file()
    try:
        release_version = version(target if installed in {"Copy", "Link"} else source)
    except (ValueError, OSError):
        release_version = "Unknown"
    return {"python": ".".join(map(str, sys.version_info[:3])), "venv": python.is_file(),
            "packages": packages, "git": bool(shutil.which("git")),
            "workspace_access": os.access(Path.cwd(), os.R_OK | os.W_OK),
            "configuration": (data_root() / "config.json").is_file(),
            "installation": installed, "version": release_version,
            "renderers_detected": {"libreoffice": bool(soffice), **windows_renderers}}


def read_url(url):
    with urlopen(url, timeout=30) as response:
        return response.read()


def release():
    metadata = json.loads(read_url(API))
    tag = metadata["tag_name"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or metadata["prerelease"] or metadata["draft"]:
        raise ValueError("No stable release found")
    return tag, metadata.get("body", "")


def unpack_release(tag, root):
    """仅解压标准发行包中的运行文件，拒绝路径穿越及重复条目。"""
    name = f"codex-pptx-{tag}.zip"
    base = f"{RELEASES}{tag}/"
    checksums = read_url(base + "SHA256SUMS.txt").decode("utf-8")
    match = re.search(rf"^([a-fA-F0-9]{{64}})\s+\*?{re.escape(name)}\s*$", checksums, re.M)
    archive = root / name
    archive.write_bytes(read_url(base + name))
    if not match or digest(archive) != match[1].lower():
        raise ValueError("Release checksum mismatch")
    with zipfile.ZipFile(archive) as bundle:
        prefixes = [entry[:-len("SKILL.md")] for entry in bundle.namelist()
                    if entry in ("SKILL.md", f"codex-pptx-{tag}/SKILL.md", "codex-pptx/SKILL.md")]
        if len(prefixes) != 1:
            raise ValueError("Invalid release layout")
        for item in bundle.infolist():
            if not item.filename.startswith(prefixes[0]) or item.is_dir():
                continue
            relative = item.filename[len(prefixes[0]):]
            parts = relative.split("/")
            if any(part in {"", ".", ".."} or any(char in part for char in "\\:") for part in parts):
                raise ValueError("Invalid archive path")
            if parts[0] not in REQUIRED + OPTIONAL:
                continue
            output = root.joinpath(*parts)
            output.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(item) as stream, output.open("xb") as file:
                shutil.copyfileobj(stream, file)
    if version(root) != tag[1:]:
        raise ValueError("Release version mismatch")


def main():
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group()
    for name in ("status", "uninstall", "doctor", "version", "check-update", "update", "runtime-python"):
        action.add_argument("--" + name, action="store_true")
    parser.add_argument("--mode", choices=("copy", "link"), type=str.lower)
    parser.add_argument("--install-root", type=Path)
    parser.add_argument("--lang", choices=("en", "zh"))
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--skip-deps", action="store_true")
    parser.add_argument("--libreoffice", action="store_true")
    parser.add_argument("--export", nargs="?", const="codex-pptx-doctor.json", type=Path)
    args = parser.parse_args()
    if args.export and not args.doctor:
        parser.error("--export requires --doctor")
    chinese = (args.lang or (locale.getlocale()[0] or ""))[:2].lower() == "zh"
    root = args.install_root or Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "skills"
    target = root.resolve() / "codex-pptx"
    if args.runtime_python:
        print(interpreter() if interpreter().is_file() else sys.executable)
        return
    if args.doctor:
        report = json.dumps(doctor(target, SOURCE), indent=2)
        if args.export:
            with args.export.open("x", encoding="utf-8") as stream:
                stream.write(report + "\n")
        print(report)
        return
    if args.version:
        print(version(target if (target / "SKILL.md").is_file() else SOURCE))
        return
    current = state(target, SOURCE)
    if args.status:
        print(current)
        return
    if args.uninstall:
        if current == "Link":
            target.rmdir() if target.is_junction() else target.unlink()
        elif current == "Copy":
            if target == SOURCE:
                raise ValueError("Run uninstall from outside the installed directory")
            shutil.rmtree(target)
        return
    if args.update or args.check_update:
        tag, notes = release()
        local_version = version(target if current != "Absent" else SOURCE)
        print(f"{local_version} → {tag}\n{notes}")
        numeric = lambda value: tuple(map(int, value.split("-")[0].split(".")))
        if args.check_update or (numeric(local_version) >= numeric(tag[1:]) and "-" not in local_version):
            return
        if current != "Copy" or target == SOURCE:
            raise ValueError("Update requires a copy installation and an external installer. Update links via Git.")
        if not args.yes and (not sys.stdin.isatty() or input("更新 [y/N]? " if chinese else "Update [y/N]? ").strip().lower() != "y"):
            return
        with tempfile.TemporaryDirectory() as path:
            staged = Path(path)
            unpack_release(tag, staged)
            deploy(staged, target, "Copy", current, not args.skip_deps, args.libreoffice)
        return
    mode = (args.mode or "copy").title()
    if args.mode is None and not args.yes and sys.stdin.isatty():
        print(json.dumps(doctor(target, SOURCE), indent=2))
        mode = "Link" if input("安装方式 [1=拷贝 / 2=链接，默认 1] " if chinese else
                               "Mode [1=Copy / 2=Link, default 1] ").strip() == "2" else "Copy"
        print(target)
        if input("继续安装 [y/N]? " if chinese else "Install [y/N]? ").strip().lower() != "y":
            return
    deploy(SOURCE, target, mode, current, not args.skip_deps, args.libreoffice)
    print("安装完成。使用 $codex-pptx。" if chinese else "Installed. Start with $codex-pptx.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        sys.exit(str(error))
