import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from image_tasks import run
from preferences import resolve, write


class RuntimeTests(unittest.TestCase):
    def test_preference_precedence(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / ".codex-pptx"
            user = root / "user"
            with patch.dict(os.environ, {"CODEX_PPTX_DATA_HOME": str(user)}):
                self.assertEqual(resolve(root, {})["batch_size"], 5)
                write(user / "config.json", {"batch_size": 8, "language": "en"})
                write(project / "项目配置.json", {"git": "off"})
                write(project / "项目偏好.json", {"batch_size": 4})
                self.assertEqual(resolve(root, {})["batch_size"], 4)
                result = resolve(root, {"batch_size": 2})
                self.assertEqual((result["batch_size"], result["language"], result["git_mode"]), (2, "en", "off"))

    def test_import_validation_and_no_overwrite(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "tasks.json"
            output = "05-逐页制作/P001/素材/icon.png"
            task = {
                "task_id": "E01", "type": "asset", "prompt": "图标",
                "references": [], "transparent_background": True,
                "output": output, "min_width": 4, "min_height": 4,
            }
            write(manifest, [task])
            source = root / "incoming.png"
            self.assertEqual(run(root, manifest, "status")[0]["status"], "pending")
            image = Image.new("RGBA", (4, 4), (1, 2, 3, 255))
            image.save(source)
            with self.assertRaisesRegex(ValueError, "transparent"):
                run(root, manifest, "import", "E01", source)
            image.putpixel((0, 0), (0, 0, 0, 0))
            image.save(source)
            imported = run(root, manifest, "import", "E01", source)
            self.assertEqual(run(root, manifest, "status")[0]["sha256"], imported["sha256"])
            with self.assertRaises(FileExistsError):
                run(root, manifest, "import", "E01", source)
            task["output"] = "../escape.png"
            write(manifest, [task])
            with self.assertRaisesRegex(ValueError, "Invalid project path"):
                run(root, manifest, "status")
