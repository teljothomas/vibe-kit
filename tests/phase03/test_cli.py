import json

import pytest

from vibe import cli


def write_state(path, **overrides):
    state = {
        "schema": 2,
        "phase": "03",
        "status": "in_progress",
        "log": [],
        "active_deviations": [],
        "resolved_deviations": [],
        "next": "",
    }
    state.update(overrides)
    docs = path / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "state.json").write_text(json.dumps(state))
    return state


@pytest.mark.parametrize("argv", [
    ["gate", "--phase", "03"],
    ["approve", "03"],
    ["reject", "03", "--reason", "no"],
    ["verify"],
    ["report"],
    ["hooks", "install"],
    ["shims"],
    ["init"],
])
def test_unimplemented_subcommands_exit_3(argv, capsys):
    code = cli.main(argv)
    assert code == 3
    assert "not implemented in this phase" in capsys.readouterr().err


def test_version_still_works(capsys):
    code = cli.main(["--version"])
    assert code == 0
    assert capsys.readouterr().out.startswith("vibe ")


def test_status_reports_phase_and_status(tmp_path, monkeypatch, capsys):
    write_state(tmp_path, phase="03", status="in_progress")
    monkeypatch.chdir(tmp_path)
    code = cli.main(["status"])
    out = capsys.readouterr().out
    assert code == 0
    assert "phase:      03 (in_progress)" in out
    assert "gate:       not yet run" in out
    assert "pending approval: none" in out
    assert "deviations: 0 active, 0 resolved" in out


def test_status_shows_pending_approval_when_gated(tmp_path, monkeypatch, capsys):
    write_state(tmp_path, phase="03", status="gated")
    monkeypatch.chdir(tmp_path)
    cli.main(["status"])
    out = capsys.readouterr().out
    assert "pending approval: phase 03" in out


def test_status_shows_gate_from_last_log_entry(tmp_path, monkeypatch, capsys):
    write_state(tmp_path, phase="03", status="gated", log=[{
        "phase": "03", "gate": "PASS phase-03 4/4", "deviations": [], "commit": "abc123",
        "evidence": "docs/evidence/phase-03.json", "approved_by": None,
        "approved_at": None, "signature": None,
    }])
    monkeypatch.chdir(tmp_path)
    cli.main(["status"])
    out = capsys.readouterr().out
    assert "gate:       PASS phase-03 4/4" in out


def test_status_output_within_15_lines(tmp_path, monkeypatch, capsys):
    write_state(tmp_path)
    monkeypatch.chdir(tmp_path)
    cli.main(["status"])
    out = capsys.readouterr().out
    assert len([line for line in out.splitlines() if line]) <= 15


def test_status_missing_state_exits_3(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    code = cli.main(["status"])
    assert code == 3
    assert "does not exist" in capsys.readouterr().err


def test_no_args_prints_help_and_exits_zero(capsys):
    code = cli.main([])
    assert code == 0
    assert "usage" in capsys.readouterr().out.lower()
