"""仅在临时目录验证项目生命周期。"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import project as p


class ProjectTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.ws = Path(t.name)
        self.root = self.ws / ".codex-pptx"

    def call(self, cmd, *args):
        return p.main([cmd, str(self.ws), *args])

    def test_order(self):
        self.call("init", "汇报", "--git", "off")
        self.assertIn("汇报", (self.root/"PPT大纲.md").read_text("utf8"))
        self.call("add", "同名")
        self.assertTrue((self.root/p.PAGES/"P001-同名/生成提示词.md").exists())
        self.call("add", "同名", "--at", "1")
        path = self.root / p.PAGES / "P001-同名" / "页面配置.json"
        p.write(path, {"path": "P001-同名/素材/a.png"})
        self.call("move", "1", "2")
        self.assertEqual(p.read(path.parent.with_name("P002-同名") / path.name)["path"], "P002-同名/素材/a.png")
        self.call("state", "SL-0002", "已检查")
        self.call("remove", "2")
        self.assertEqual(self.call("add", "新页")["id"], "SL-0003")
        self.assertFalse((self.root / ".git").exists())

    def test_conflict(self):
        (self.ws / "模板.pptx").touch()
        with self.assertRaises(ValueError):
            self.call("init", "汇报")
        self.call("init", "汇报", "--input", "模板.pptx", "--git", "off")
        with self.assertRaises(ValueError):
            self.call("init", "其他")

    def test_full(self):
        self.call("init", "汇报", "--git", "full")
        (self.root / "a.png").touch()
        self.call("checkpoint", "保存")
        self.assertIn("a.png", p.git(self.root, "ls-files"))

    def test_history(self):
        self.call("init", "汇报")
        image = self.root / "a.png"
        image.write_bytes(b"old")
        self.call("checkpoint", "定稿", "--tag", "V1.0")
        image.write_bytes(b"new")
        self.assertNotIn("a.png", p.git(self.root, "ls-files"))
        self.assertEqual(p.git(self.root, "tag"), "V1.0")
        z = str(self.ws / "backup.zip")
        self.call("archive", z, "--version", "V1.0")
        dest = self.ws / "恢复"
        p.main(["restore", str(dest), z])
        self.assertEqual((dest / ".codex-pptx/a.png").read_bytes(), b"old")
        with self.assertRaises(ValueError):
            p.main(["restore", str(dest), z])
