"""验证更新包校验和诊断报告的数据范围。"""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import install


class InstallerTests(unittest.TestCase):
    def test_update_archive_checksum_and_version(self):
        """模拟发行下载，确保损坏的包无法解压。"""
        tag = "v2.3.4"
        name = f"codex-pptx-{tag}"
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr(f"{name}/SKILL.md", "# Skill")
            archive.writestr(f"{name}/VERSION", tag)
        payload = data.getvalue()
        checksum = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as directory, patch.object(
                install, "read_url", side_effect=[f"{checksum}  {name}.zip\n".encode(), payload]):
            install.unpack_release(tag, Path(directory))
            self.assertEqual(install.version(Path(directory)), "2.3.4")
        with tempfile.TemporaryDirectory() as directory, patch.object(
                install, "read_url", side_effect=[f"{checksum}  {name}.zip\n".encode(), b"bad"]):
            with self.assertRaisesRegex(ValueError, "checksum"):
                install.unpack_release(tag, Path(directory))

    def test_doctor_does_not_report_sensitive_paths_or_values(self):
        """诊断输出不含用户路径及凭据环境变量。"""
        with tempfile.TemporaryDirectory(prefix="private-location-") as directory:
            root = Path(directory)
            with patch.dict("os.environ", {"CODEX_PPTX_DATA_DIR": str(root), "TEST_SECRET": "private-value"}):
                report = str(install.doctor(root / "codex-pptx", install.SOURCE))
            for value in (directory, "private-location", "private-value", "TEST_SECRET"):
                self.assertNotIn(value, report)
