"""检查 Skill 元数据、JSON Schema、YAML 及 Markdown 本地链接。"""
from pathlib import Path
import json
import re
import subprocess
from urllib.parse import unquote, urlsplit

from jsonschema.validators import validator_for
import yaml

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(?:<([^>]+)>|([^\s)]+))")
FENCE = re.compile(r"(?m)^\s*[`~]{3,}[^\n]*\n[\s\S]*?^\s*[`~]{3,}[^\n]*$")


def check():
    """报告版本库中无效的结构和相对文件链接。"""
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8-sig")
    parts = skill.split("---", 2)
    if len(parts) != 3 or parts[0].strip():
        raise SystemExit("SKILL.md 缺少 YAML 元数据")
    metadata = yaml.safe_load(parts[1])
    assert metadata["name"] == "codex-pptx" and metadata["description"].strip()
    for file in (ROOT / "assets/schemas").glob("*.schema.json"):
        schema = json.loads(file.read_text(encoding="utf-8-sig"))
        validator_for(schema).check_schema(schema)
    names = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z",
                                     "--cached", "--others", "--exclude-standard"])
    failures = []
    for name in names.decode("utf-8").split("\0"):
        if not name:
            continue
        path = ROOT / name
        if not path.is_file():
            continue
        if path.suffix in {".yml", ".yaml"}:
            yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        if path.suffix != ".md":
            continue
        for first, second in LINK.findall(FENCE.sub("", path.read_text(encoding="utf-8-sig"))):
            link = urlsplit(first or second)
            if link.scheme or link.netloc or not link.path:
                continue
            target = path.parent / unquote(link.path)
            if not target.resolve().is_relative_to(ROOT) or not target.exists():
                failures.append(f"{name} → {first or second}")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    check()
