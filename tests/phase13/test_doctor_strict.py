import subprocess

from vibe import cli, doctor


def make_healthy_repo(tmp_path):
    (tmp_path / "plugins" / "vibe-kit" / "scripts").mkdir(parents=True)
    (tmp_path / "plugins" / "vibe-kit" / "scripts" / "guard.py").write_text("# guard\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gate").write_text("# gate\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def test_strict_escalates_hooks_warn_to_fail(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    lax_lines, lax_code = doctor.run()
    strict_lines, strict_code = doctor.run(strict=True)

    assert any(line.startswith("WARN hooks") for line in lax_lines)
    assert lax_code == 0
    assert any(line.startswith("FAIL hooks") for line in strict_lines)
    assert strict_code == 1


def test_strict_escalates_resident_budget_warn_to_fail(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    (tmp_path / "AGENTS.md").write_text("\n".join(f"line {i}" for i in range(41)) + "\n")
    monkeypatch.chdir(tmp_path)

    lines, code = doctor.run(strict=True)

    resident_line = next(line for line in lines if "AGENTS.md" in line)
    assert resident_line.startswith("FAIL resident")
    assert code == 1


def test_strict_leaves_signing_as_warn_not_fail(tmp_path, monkeypatch):
    # Signing is the opt-in `signed` governance mode (README) — a default
    # (human_gate: off) release must not be blocked on it.
    root = make_healthy_repo(tmp_path)
    from vibe import githooks as githooks_mod
    githooks_mod.install(str(root))
    monkeypatch.chdir(root)

    lines, code = doctor.run(strict=True)

    signing_line = next(line for line in lines if "signing" in line)
    assert signing_line.startswith("WARN signing")
    assert code == 0


def test_strict_passes_on_a_fully_healthy_repo(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    from vibe import githooks as githooks_mod
    githooks_mod.install(str(root))
    monkeypatch.chdir(root)

    lines, code = doctor.run(strict=True)

    assert code == 0
    assert not any(line.startswith("FAIL") for line in lines)


def test_cli_doctor_strict_flag_wired(tmp_path, monkeypatch, capsys):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["doctor", "--strict"])

    out = capsys.readouterr().out
    assert code == 1
    assert "FAIL hooks" in out


def test_cli_doctor_without_strict_is_unchanged(tmp_path, monkeypatch, capsys):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["doctor"])

    out = capsys.readouterr().out
    assert code == 0
    assert "WARN hooks" in out
