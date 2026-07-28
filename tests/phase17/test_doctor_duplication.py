"""vibe/doctor.py -- the invariant-11 duplication audit (Phase 17)."""
import subprocess

from vibe import cli, doctor


def make_healthy_repo(tmp_path):
    (tmp_path / "plugins" / "vibe-kit" / "scripts").mkdir(parents=True)
    (tmp_path / "plugins" / "vibe-kit" / "scripts" / "guard.py").write_text("# guard\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gate").write_text("# gate\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def test_no_duplication_passes_on_a_clean_repo(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    (root / "AGENTS.md").write_text("A rule stated exactly once, long enough to count.\n")
    monkeypatch.chdir(root)

    lines, code = doctor.run()

    assert any(line.startswith("PASS duplication") for line in lines)
    assert code == 0


def test_duplicated_line_across_agents_and_skill_warns(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    (root / "AGENTS.md").write_text("Reply in this exact form for every phase, no more.\n")
    skill_dir = root / "plugins" / "vibe-kit" / "skills" / "next"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: next\n---\nReply in this exact form for every phase, no more.\n"
    )
    monkeypatch.chdir(root)

    lines, code = doctor.run()

    dup_lines = [line for line in lines if "duplication" in line]
    assert any(line.startswith("WARN duplication") for line in dup_lines)
    assert "AGENTS.md" in dup_lines[0]
    assert code == 0  # WARN never fails the exit code without --strict


def test_strict_escalates_duplication_warn_to_fail(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    (root / "AGENTS.md").write_text("Reply in this exact form for every phase, no more.\n")
    skill_dir = root / "plugins" / "vibe-kit" / "skills" / "next"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: next\n---\nReply in this exact form for every phase, no more.\n"
    )
    monkeypatch.chdir(root)

    lines, code = doctor.run(strict=True)

    assert any(line.startswith("FAIL duplication") for line in lines)
    assert code == 1


def test_short_lines_below_threshold_are_ignored(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    (root / "AGENTS.md").write_text("# Do\n- ok\n")
    skill_dir = root / "plugins" / "vibe-kit" / "skills" / "next"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\nname: next\n---\n# Do\n- ok\n")
    monkeypatch.chdir(root)

    lines, code = doctor.run()

    assert any(line.startswith("PASS duplication") for line in lines)
    assert code == 0


def test_phase_file_to_phase_file_overlap_is_not_flagged(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    phases = root / "docs" / "phases"
    phases.mkdir(parents=True)
    shared = "Mock: nothing -- this phase has no product surface to fake.\n"
    (phases / "phase-00.md").write_text(shared)
    (phases / "phase-01.md").write_text(shared)
    monkeypatch.chdir(root)

    lines, code = doctor.run()

    assert any(line.startswith("PASS duplication") for line in lines)
    assert code == 0


def test_templates_directory_is_excluded_from_the_scan(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    (root / "AGENTS.md").write_text("Hooks may block these, a block is a fact not feedback.\n")
    tmpl_dir = root / "plugins" / "vibe-kit" / "templates"
    tmpl_dir.mkdir(parents=True)
    (tmpl_dir / "AGENTS.md").write_text("Hooks may block these, a block is a fact not feedback.\n")
    monkeypatch.chdir(root)

    lines, code = doctor.run()

    assert any(line.startswith("PASS duplication") for line in lines)
    assert code == 0


def test_cli_doctor_strict_reports_duplicated_rule(tmp_path, monkeypatch, capsys):
    root = make_healthy_repo(tmp_path)
    (root / "AGENTS.md").write_text("Reply in this exact form for every phase, no more.\n")
    skill_dir = root / "plugins" / "vibe-kit" / "skills" / "next"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: next\n---\nReply in this exact form for every phase, no more.\n"
    )
    monkeypatch.chdir(root)

    code = cli.main(["doctor", "--strict"])

    out = capsys.readouterr().out
    assert code == 1
    assert "FAIL duplication" in out


# ---------------------------------------------------------------------------
# Accept: the audit finds any rule deliberately pasted twice -- and, having had that
# exact instance (the built:/gate:/next: block in AGENTS.md and next/SKILL.md) fixed as
# part of this phase, this repo's own governance files now pass cleanly for real.
# ---------------------------------------------------------------------------

def test_doctor_strict_duplication_check_passes_against_this_repos_own_files():
    lines, _code = doctor.run(strict=True)
    dup_line = next(line for line in lines if "duplication" in line)
    assert dup_line.startswith("PASS duplication")
