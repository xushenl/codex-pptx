"""在临时目录验证 Python 安装入口的拷贝、链接及卸载。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(source):
    """通过独立工作目录运行安装，避免接触用户现有 Skill。"""
    installer = source / "install.py"
    command = [sys.executable, str(installer)]
    with tempfile.TemporaryDirectory(prefix="codex-pptx-install-") as temporary:
        sandbox = Path(temporary)
        for mode in ("copy", "link"):
            skills = sandbox / mode / "skills"
            env = dict(os.environ, CODEX_HOME=str(skills.parent), HOME=str(sandbox),
                       USERPROFILE=str(sandbox), LOCALAPPDATA=str(sandbox / "local"),
                       XDG_DATA_HOME=str(sandbox / "data"), XDG_CONFIG_HOME=str(sandbox / "config"))
            location = ["--install-root", str(skills)]
            subprocess.run([*command, *location, "--mode", mode, "--yes", "--skip-deps"],
                           env=env, cwd=sandbox, check=True)
            installed = skills / "codex-pptx"
            assert (installed / "SKILL.md").is_file(), installed
            assert installed.samefile(source) == (mode == "link")
            subprocess.run([*command, *location, "--uninstall", "--yes"],
                           env=env, cwd=sandbox, check=True)
            assert not installed.exists()
            assert installer.is_file()


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
