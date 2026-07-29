"""Mock: fixture git repo + the env adapter (VIBE_TOKENS_SPENT) for the measured path."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from vibe import githooks as githooks_mod


@pytest.fixture
def repo(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, check=True)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "state.json").write_text(json.dumps({"phase": "27", "status": "in_progress"}))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def msg_file(repo, text):
    p = repo / ".git" / "COMMIT_EDITMSG"
    p.write_text(text, encoding="utf-8")
    return p


def test_measured_spend_becomes_the_trailer_value(repo, monkeypatch):
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "4242")
    monkeypatch.delenv("CLAUDE_TRANSCRIPT_PATH", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    path = msg_file(repo, "Phase 27: budget feedback loop\n")

    githooks_mod.prepare_commit_msg_check(path, repo)

    assert path.read_text().splitlines() == [
        "Phase 27: budget feedback loop", "", "Vibe-Tokens: 4242",
    ]


def test_unmeasured_spend_is_labelled_not_guessed(repo, monkeypatch):
    for var in ("VIBE_TOKENS_SPENT", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(var, raising=False)
    path = msg_file(repo, "no measurement available\n")

    githooks_mod.prepare_commit_msg_check(path, repo)

    assert path.read_text().rstrip().endswith("Vibe-Tokens: unmeasured")


def test_byte_proxy_is_labelled_proxy(repo, monkeypatch):
    for var in ("VIBE_TOKENS_SPENT", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(var, raising=False)
    phases = repo / "docs" / "phases"
    phases.mkdir(parents=True, exist_ok=True)
    (phases / "phase-27.context.md").write_text("x" * 500, encoding="utf-8")
    path = msg_file(repo, "proxy path\n")

    githooks_mod.prepare_commit_msg_check(path, repo)

    assert path.read_text().rstrip().endswith("Vibe-Tokens: proxy:500")


def test_trailer_is_added_exactly_once(repo, monkeypatch):
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "100")
    monkeypatch.delenv("CLAUDE_TRANSCRIPT_PATH", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    path = msg_file(repo, "amend me\n")

    githooks_mod.prepare_commit_msg_check(path, repo)
    first = path.read_text()
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "999")
    githooks_mod.prepare_commit_msg_check(path, repo)

    assert path.read_text() == first
    assert path.read_text().count("Vibe-Tokens:") == 1


def test_trailer_joins_an_existing_trailer_block(repo, monkeypatch):
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "7")
    monkeypatch.delenv("CLAUDE_TRANSCRIPT_PATH", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    path = msg_file(repo, "subject\n\nCo-Authored-By: Someone <s@example.com>\n")

    githooks_mod.prepare_commit_msg_check(path, repo)

    assert path.read_text().splitlines() == [
        "subject", "", "Co-Authored-By: Someone <s@example.com>", "Vibe-Tokens: 7",
    ]


def test_trailer_goes_above_gits_comment_block(repo, monkeypatch):
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "5")
    monkeypatch.delenv("CLAUDE_TRANSCRIPT_PATH", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    path = msg_file(repo, "subject\n\n# Please enter the commit message\n# On branch master\n")

    githooks_mod.prepare_commit_msg_check(path, repo)

    lines = path.read_text().splitlines()
    assert lines[:3] == ["subject", "", "Vibe-Tokens: 5"]
    # Everything from here down is git's own comment block, which git strips.
    first_comment = next(i for i, l in enumerate(lines) if l.startswith("#"))
    assert first_comment > 2


def test_install_manages_the_prepare_commit_msg_hook(repo):
    installed = githooks_mod.install(repo)

    assert "prepare-commit-msg" in installed
    hook = repo / ".git" / "hooks" / "prepare-commit-msg"
    assert githooks_mod._is_vibe_managed(hook)
    # The shim must forward git's <msg-file> argument through to the module.
    assert "sys.argv[1:]" in hook.read_text()

    assert "prepare-commit-msg" in githooks_mod.uninstall(repo)
    assert not hook.exists()


def test_a_real_commit_carries_the_trailer_once(repo, monkeypatch):
    """End to end: install the hook, commit, and read the trailer off the commit."""
    githooks_mod.install(repo)
    (repo / "file.txt").write_text("hello\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)

    # The shim runs `python -m vibe.githooks` from the hooked repo's root; a real install
    # has vibe importable there, so make it importable from this fixture repo too.
    env = {**os.environ, "VIBE_TOKENS_SPENT": "31337"}
    env["PYTHONPATH"] = str(Path(githooks_mod.__file__).resolve().parent.parent)
    env.pop("CLAUDE_TRANSCRIPT_PATH", None)
    env.pop("CLAUDE_CODE_SESSION_ID", None)
    proc = subprocess.run(
        ["git", "commit", "-m", "test commit"],
        cwd=repo, env=env, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr

    body = subprocess.run(
        ["git", "log", "-1", "--pretty=%B"],
        cwd=repo, capture_output=True, text=True, check=True,
    ).stdout
    assert body.count("Vibe-Tokens:") == 1
    assert "Vibe-Tokens: 31337" in body
