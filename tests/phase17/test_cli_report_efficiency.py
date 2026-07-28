"""`vibe report --efficiency` CLI wiring (Phase 17)."""
import json
import subprocess

from vibe import cli, state as state_mod


def seed_repo(tmp_path, phase="01"):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    phases = tmp_path / "docs" / "phases"
    phases.mkdir(parents=True)
    (phases / f"phase-{phase}.md").write_text(f"# Phase {phase}\nBuild: nothing\n")

    state = state_mod.new_state(phase=phase)
    state["status"] = "approved"
    state["log"] = [{
        "phase": phase, "gate": f"PASS phase-{phase} 1/1", "deviations": [],
        "commit": "uncommitted", "evidence": f"docs/evidence/phase-{phase}.json",
        "approved_by": "alice", "approved_at": "2026-07-28T00:00:00Z", "signature": None,
    }]
    (tmp_path / "docs" / "state.json").write_text(json.dumps(state))

    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir()
    evidence = {
        "schema": 1, "phase": phase, "started_at": "t0", "completed_at": "t1",
        "agent": {"client": "claude-code", "model": "opus", "source": "env"},
        "gate": {"command": "x", "exit_code": 0, "summary": "PASS",
                  "output_line": f"PASS phase-{phase} 1/1"},
        "diff": {"base": "x", "head": "y", "files_changed": 0, "insertions": 0,
                  "deletions": 0, "files": []},
        "declared_build": [], "deviations": [],
        "policy": {"violations": [], "requires_human": []},
        "secrets": {"scanned": True, "findings": 0},
    }
    (evidence_dir / f"phase-{phase}.json").write_text(json.dumps(evidence))
    (evidence_dir / f"phase-{phase}.log").write_text(f"PASS phase-{phase} 1/1\n")
    sidecar = {
        "phase": phase, "mode": {"token_budget": "advisory", "model_route": "advisory"},
        "budget": {"phase": phase, "stage": None, "budget": None, "spent": 50,
                    "remaining": None, "source": "env", "over_budget": False,
                    "proxy_bytes": None},
        "route": {"stage": None, "configured_model": None, "attributed_model": None,
                   "on_route": None},
    }
    (evidence_dir / f"phase-{phase}.efficiency.json").write_text(json.dumps(sidecar))


def test_report_without_efficiency_flag_omits_section(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["report", "--format", "md"])

    out = capsys.readouterr().out
    assert code == 0
    assert "## efficiency" not in out


def test_report_efficiency_flag_adds_markdown_section(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["report", "--format", "md", "--efficiency"])

    out = capsys.readouterr().out
    assert code == 0
    assert "## efficiency" in out
    assert "tokens_total" in out
    assert "50" in out


def test_report_efficiency_flag_adds_json_key(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["report", "--format", "json", "--efficiency"])

    parsed = json.loads(capsys.readouterr().out)
    assert code == 0
    assert parsed["efficiency"]["metrics"]["tokens_total"]["value"] == 50


def test_report_efficiency_flag_adds_html_section(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["report", "--format", "html", "--efficiency"])

    out = capsys.readouterr().out
    assert code == 0
    assert "<h2>efficiency</h2>" in out


# ---------------------------------------------------------------------------
# Mock: nothing -- against this repo's own real, already-shipped ledger.
# ---------------------------------------------------------------------------

def test_report_efficiency_against_this_repos_own_ledger(capsys):
    code = cli.main(["report", "--format", "json", "--efficiency"])

    parsed = json.loads(capsys.readouterr().out)
    assert code == 0
    assert "16" in parsed["efficiency"]["phases_considered"]
