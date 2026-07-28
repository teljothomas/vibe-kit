"""Mock: nothing (phase-15.md). Repair packs are built for real fixture repos in tmp_path —
no monkeypatched subprocess, no stubbed git plumbing.
"""
import json
import subprocess
from pathlib import Path

import pytest

from vibe import cli, context
from vibe.errors import Misconfigured


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def head_sha(tmp_path):
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=tmp_path, check=True,
        capture_output=True, text=True,
    ).stdout.strip()


def write(path, text):
    path.write_text(text, encoding="utf-8")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def make_repo(tmp_path):
    init_repo(tmp_path)

    (tmp_path / "docs" / "phases").mkdir(parents=True)
    write(tmp_path / "docs" / "state.json", json.dumps({
        "schema": 2, "phase": "99", "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }))
    write(
        tmp_path / "docs" / "phases" / "phase-99.md",
        "# Phase 99 — sample repair\n"
        "Read: pkg/mod.py\n"
        "Build: pkg/mod.py\n"
        "Gate: scripts/gate --phase 99   (must exit 0)\n"
        "Mock: nothing\n"
        "Accept: it works\n",
    )

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    write(
        pkg / "mod.py",
        '"""Sample module."""\n\n\ndef foo():\n    return 1\n\n\ndef bar():\n    return 2\n',
    )

    (tmp_path / "tests" / "phase99").mkdir(parents=True)
    write(
        tmp_path / "tests" / "phase99" / "test_mod.py",
        "def test_foo():\n    assert True\n\n\ndef test_bar():\n    assert True\n",
    )

    commit_all(tmp_path, "seed")
    base_sha = head_sha(tmp_path)

    write(pkg / "mod.py", '"""Sample module."""\n\n\ndef foo():\n    return 1\n\n\ndef bar():\n    return 22\n')

    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir(parents=True)
    write(evidence_dir / "phase-99.json", json.dumps({
        "schema": 1, "phase": "99",
        "gate": {
            "command": "scripts/gate --phase 99", "exit_code": 1, "summary": "FAIL",
            "output_line": "FAILED tests/phase99/test_mod.py::test_bar - assert 22 == 2",
        },
        "diff": {"base": base_sha, "head": "uncommitted", "files": ["pkg/mod.py"]},
    }))
    return base_sha


def test_repair_pack_includes_only_the_diff_touched_function(tmp_path, monkeypatch):
    base_sha = make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99")

    assert result["ok"]
    text = read(result["path"])
    assert "## Diff-touched functions (sliced)" in text
    sliced_section = text.split("## Diff-touched functions (sliced)")[1]
    assert "def bar" in sliced_section
    assert "def foo" not in sliced_section  # untouched by the diff, not pulled in
    assert base_sha in text


def test_repair_pack_includes_failure_excerpt_and_failing_test(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99")

    text = read(result["path"])
    assert "FAILED tests/phase99/test_mod.py::test_bar" in text
    assert "tests/phase99/test_mod.py" in text
    assert "def test_bar" in text


def test_repair_pack_includes_phase_contract(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99")

    text = read(result["path"])
    assert "Phase 99 — sample repair" in text


def test_repair_pack_fits_under_4kb(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99")

    assert result["size_bytes"] < 4096
    assert result["under_target"] is True


def test_repair_pack_missing_phase_file_is_misconfigured(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(Misconfigured):
        context.build_repair_pack("77")


def test_repair_pack_missing_evidence_is_misconfigured(tmp_path, monkeypatch):
    make_repo(tmp_path)
    (tmp_path / "docs" / "evidence" / "phase-99.json").unlink()
    monkeypatch.chdir(tmp_path)

    with pytest.raises(Misconfigured):
        context.build_repair_pack("99")


def test_cli_context_for_fix_dispatch(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["context", "--phase", "99", "--for-fix"])

    assert code == 0
    out = capsys.readouterr().out
    assert "phase-99.repair.md" in out
