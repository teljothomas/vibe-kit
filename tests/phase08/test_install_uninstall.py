"""Tests for vibe hooks install / uninstall — chaining, idempotency, sentinel."""
import subprocess
from pathlib import Path

import pytest

from vibe import githooks


@pytest.fixture
def git_repo(tmp_path):
    """Initialise a bare git repo in tmp_path and return its root."""
    subprocess.run(["git", "init", str(tmp_path)], capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, capture_output=True, check=True)
    return tmp_path


def _hooks_dir(repo):
    return repo / ".git" / "hooks"


class TestInstall:
    def test_install_creates_hooks(self, git_repo):
        installed = githooks.install(git_repo)
        assert set(installed) == {"pre-commit", "pre-push"}
        for name in githooks.HOOK_NAMES:
            hook = _hooks_dir(git_repo) / name
            assert hook.exists()
            assert githooks._is_vibe_managed(hook)

    def test_install_chains_existing_hook(self, git_repo):
        """A pre-existing pre-commit is renamed to .pre-vibe and chained."""
        hooks_dir = _hooks_dir(git_repo)
        hooks_dir.mkdir(exist_ok=True)
        existing = hooks_dir / "pre-commit"
        existing.write_text("#!/bin/sh\necho original\n")

        githooks.install(git_repo)

        # Original moved to .pre-vibe
        backup = hooks_dir / "pre-commit.pre-vibe"
        assert backup.exists()
        assert "original" in backup.read_text()

        # New hook has sentinel and chain block
        hook = hooks_dir / "pre-commit"
        content = hook.read_text()
        assert githooks.SENTINEL in content
        assert "pre-vibe" in content  # chain reference

    def test_install_idempotent(self, git_repo):
        """Double-install does not clobber or duplicate backups."""
        githooks.install(git_repo)
        githooks.install(git_repo)
        for name in githooks.HOOK_NAMES:
            hook = _hooks_dir(git_repo) / name
            assert githooks._is_vibe_managed(hook)
            backup = _hooks_dir(git_repo) / f"{name}.pre-vibe"
            assert not backup.exists()  # no phantom backup


class TestUninstall:
    def test_uninstall_removes_hooks(self, git_repo):
        githooks.install(git_repo)
        removed = githooks.uninstall(git_repo)
        assert set(removed) == {"pre-commit", "pre-push"}
        for name in githooks.HOOK_NAMES:
            assert not (_hooks_dir(git_repo) / name).exists()

    def test_uninstall_restores_backup(self, git_repo):
        hooks_dir = _hooks_dir(git_repo)
        hooks_dir.mkdir(exist_ok=True)
        existing = hooks_dir / "pre-commit"
        existing.write_text("#!/bin/sh\necho original\n")

        githooks.install(git_repo)
        githooks.uninstall(git_repo)

        restored = hooks_dir / "pre-commit"
        assert restored.exists()
        assert "original" in restored.read_text()
        assert not githooks._is_vibe_managed(restored)

    def test_uninstall_noop_when_no_hooks(self, git_repo):
        removed = githooks.uninstall(git_repo)
        assert removed == []
