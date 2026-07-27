import subprocess

import pytest

from vibe import doctor


def make_healthy_repo(tmp_path):
    (tmp_path / "plugins" / "vibe-kit" / "scripts").mkdir(parents=True)
    (tmp_path / "plugins" / "vibe-kit" / "scripts" / "guard.py").write_text("# guard\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gate").write_text("# gate\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def test_run_passes_python_guard_gate_git_on_healthy_repo(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    lines, code = doctor.run()
    joined = "\n".join(lines)
    assert "PASS python" in joined
    assert "PASS guard" in joined
    assert "PASS gate" in joined
    assert "PASS git" in joined
    assert code == 0


def test_run_warns_signing_and_hooks_when_absent(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    lines, code = doctor.run()
    joined = "\n".join(lines)
    assert "WARN signing" in joined
    assert "WARN hooks" in joined
    assert code == 0  # WARN never fails the exit code


def test_run_fails_when_guard_missing(tmp_path, monkeypatch):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gate").write_text("# gate\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    lines, code = doctor.run()
    assert any(line.startswith("FAIL guard") for line in lines)
    assert code == 1


def test_run_fails_outside_git_repo(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    (tmp_path / ".git").rename(tmp_path / "not-git")
    monkeypatch.chdir(tmp_path)
    lines, code = doctor.run()
    assert any(line.startswith("FAIL git") for line in lines)
    assert code == 1


@pytest.mark.parametrize("n_lines,cap,expect", [(40, 40, "PASS"), (41, 40, "WARN")])
def test_resident_budget_boundary(tmp_path, monkeypatch, n_lines, cap, expect):
    make_healthy_repo(tmp_path)
    (tmp_path / "AGENTS.md").write_text("\n".join(f"line {i}" for i in range(n_lines)) + "\n")
    monkeypatch.chdir(tmp_path)
    limits = dict(doctor.DEFAULT_RESIDENT_LIMITS)
    limits["agents_md_lines"] = cap
    monkeypatch.setattr(doctor, "DEFAULT_RESIDENT_LIMITS", limits)
    lines, _ = doctor.run()
    resident_lines = [line for line in lines if "AGENTS.md" in line]
    assert len(resident_lines) == 1
    assert resident_lines[0].startswith(expect)


def test_resident_budget_absent_files_produce_no_line(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    lines, _ = doctor.run()
    assert not any("AGENTS.md" in line or "CLAUDE.md" in line for line in lines)


def test_resident_budget_uses_governance_efficiency_override(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    (tmp_path / "AGENTS.md").write_text("\n".join(f"line {i}" for i in range(5)) + "\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "governance.json").write_text(
        '{"schema": 1, "efficiency": {"resident_limits": {"agents_md_lines": 3}}}'
    )
    monkeypatch.chdir(tmp_path)
    lines, _ = doctor.run()
    assert any(line.startswith("WARN resident") and "AGENTS.md" in line for line in lines)
