"""Integration test: `vibe hooks install` and `vibe hooks uninstall` via CLI main()."""
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from vibe import cli, githooks


@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    """Git repo with CWD set so CLI finds .git/hooks."""
    subprocess.run(["git", "init", str(tmp_path)], capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True, check=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path


class TestCLIHooks:
    def test_install_via_cli(self, git_repo, capsys):
        rc = cli.main(["hooks", "install"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "pre-commit" in out
        assert "pre-push" in out
        # Hooks actually exist
        for name in githooks.HOOK_NAMES:
            assert (git_repo / ".git" / "hooks" / name).exists()

    def test_uninstall_via_cli(self, git_repo, capsys):
        cli.main(["hooks", "install"])
        rc = cli.main(["hooks", "uninstall"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "uninstalled" in out

    def test_uninstall_noop(self, git_repo, capsys):
        rc = cli.main(["hooks", "uninstall"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "no vibe hooks" in out
