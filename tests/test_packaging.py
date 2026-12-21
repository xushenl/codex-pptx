"""验证发行包内容、排除规则和校验清单。"""
import hashlib
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from tools.build_release import EXAMPLES, RUNTIME, build


class PackagingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.source = base / "source"
        self.source.mkdir()
        self.output = base / "dist"
        self.examples = base / "examples"
        for entry in RUNTIME:
            path = self.source / entry
            if not path.suffix and entry != "LICENSE":
                path.mkdir()
                path /= "fixture.md"
            path.write_text(entry, encoding="utf-8")
        (self.source / "tests").mkdir()
        (self.source / "tests/test_fixture.py").touch()
        for hidden in ("scripts/.env", "scripts/.codex-pptx/private.md",
                       "scripts/.git/config", "scripts/__pycache__/fixture.py",
                       "scripts/config.json.bak"):
            path = self.source / hidden
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        for entry in EXAMPLES:
            path = self.examples / entry
            path.mkdir(parents=True)
            from pptx import Presentation
            deck = Presentation()
            deck.slides.add_slide(deck.slide_layouts[0])
            deck.save(path / "presentation.pptx")
        (self.examples / "LICENSE").write_text("Fixture license", encoding="utf-8")

    def test_complete_release(self):
        build(self.source, self.output, "v1.0.0", self.examples)
        archives = {}
        for line in (self.output / "SHA256SUMS.txt").read_text().splitlines():
            digest, name = line.split("  ")
            archive = self.output / name
            self.assertEqual(digest, hashlib.sha256(archive.read_bytes()).hexdigest())
            with ZipFile(archive) as zipped:
                self.assertIsNone(zipped.testzip())
                archives[name] = {name.split("/", 1)[1] for name in zipped.namelist()}
        self.assertEqual(len(archives), 3)
        runtime = archives["codex-pptx-v1.0.0.zip"]
        self.assertIn("scripts/fixture.md", runtime)
        self.assertTrue(all(not name.startswith("scripts/") or name == "scripts/fixture.md" for name in runtime))
        self.assertNotIn("tests/test_fixture.py", runtime)
        self.assertIn("tests/test_fixture.py", archives["codex-pptx-v1.0.0-source.zip"])
        self.assertEqual(archives["codex-pptx-v1.0.0-examples.zip"],
                         {"LICENSE", *(f"{entry}/presentation.pptx" for entry in EXAMPLES)})

    def test_preview_without_examples(self):
        with self.assertRaisesRegex(ValueError, "稳定版"):
            build(self.source, self.output, "v1.0.0")
        build(self.source, self.output, "v1.0.0-rc.1")
        with ZipFile(self.output / "codex-pptx-v1.0.0-rc.1.zip") as archive:
            self.assertEqual(archive.read("codex-pptx-v1.0.0-rc.1/VERSION"), b"v1.0.0-rc.1\n")
        self.assertEqual(len(list(self.output.glob("*.zip"))), 2)
        with self.assertRaisesRegex(ValueError, "必须为空"):
            build(self.source, self.output, "v1.0.0-rc.1")

    def test_incomplete_examples(self):
        (self.examples / EXAMPLES[0] / "presentation.pptx").unlink()
        with self.assertRaisesRegex(ValueError, "示例缺少"):
            build(self.source, self.output, "v1.0.0", self.examples)
        self.assertFalse(self.output.exists())
