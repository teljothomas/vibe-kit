"""`vibe budget` / `vibe route` CLI surface (Phase 16)."""
import json
import subprocess

from vibe import cli


def make_repo(tmp_path, *, phase="16"):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    docs = tmp_path / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    state = {
        "schema": 2, "phase": phase, "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))

    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return tmp_path


def test_budget_cli_no_policy_reports_unmeasured(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["budget", "--phase", "16"])

    out = capsys.readouterr().out
    assert code == 0
    assert "budget=unset" in out
    assert "spent=unmeasured" in out
    assert "source=unmeasured" in out
    assert "(proxy)" in out


def test_budget_cli_set_over_budget_exits_1(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    (root / "docs" / "policy.yaml").write_text("token_budget:\n  per_phase: 10\n")
    monkeypatch.chdir(root)

    code = cli.main(["budget", "--phase", "16", "--set", "50"])

    out = capsys.readouterr().out
    assert code == 1
    assert "spent=50" in out
    assert "remaining=-40" in out
    assert "source=set" in out


def test_budget_cli_set_under_budget_exits_0(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    (root / "docs" / "policy.yaml").write_text("token_budget:\n  per_phase: 100\n")
    monkeypatch.chdir(root)

    code = cli.main(["budget", "--phase", "16", "--set", "10"])

    assert code == 0


def test_route_cli_prints_configured_model(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    (root / "docs" / "policy.yaml").write_text(
        "models:\n  default: claude-sonnet-5\n  routes:\n    planning: claude-opus-5\n"
    )
    monkeypatch.chdir(root)

    code = cli.main(["route", "planning"])

    out = capsys.readouterr().out.strip()
    assert code == 0
    assert out == "claude-opus-5"


def test_route_cli_no_config_reports_plainly(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["route", "review"])

    out = capsys.readouterr().out
    assert code == 0
    assert "no model configured" in out


def test_route_cli_rejects_unknown_stage(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    try:
        cli.main(["route", "not-a-real-stage"])
        raised = False
    except SystemExit:
        raised = True
    assert raised  # argparse choices= rejects it before cmd_route runs
