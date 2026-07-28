"""vibe/efficiency.py -- ledger-wide metrics, honestly measured or "unmeasured"
(invariant 13, Phase 17)."""
import json
import subprocess

from vibe import efficiency, state as state_mod


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def write_state(tmp_path, log):
    state = state_mod.new_state(phase="02")
    state["status"] = "approved"
    state["log"] = log
    (tmp_path / "docs").mkdir(exist_ok=True)
    (tmp_path / "docs" / "state.json").write_text(json.dumps(state))


def write_evidence(tmp_path, phase, output_line=None):
    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    line = output_line or f"PASS phase-{phase} 1/1"
    evidence = {
        "schema": 1, "phase": phase, "started_at": "t0", "completed_at": "t1",
        "agent": {"client": "claude-code", "model": "opus", "source": "measured"},
        "gate": {"command": "x", "exit_code": 0, "summary": "PASS", "output_line": line},
        "diff": {"base": "x", "head": "y", "files_changed": 1, "insertions": 1,
                  "deletions": 0, "files": []},
        "declared_build": [], "deviations": [],
        "policy": {"violations": [], "requires_human": []},
        "secrets": {"scanned": True, "findings": 0},
    }
    (evidence_dir / f"phase-{phase}.json").write_text(json.dumps(evidence))
    (evidence_dir / f"phase-{phase}.log").write_text(line + "\n")


def write_sidecar(tmp_path, phase, spent=None, source="unmeasured", over_budget=False, on_route=None):
    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    sidecar = {
        "phase": phase,
        "mode": {"token_budget": "advisory", "model_route": "advisory"},
        "budget": {"phase": phase, "stage": None, "budget": None, "spent": spent,
                    "remaining": None, "source": source, "over_budget": over_budget,
                    "proxy_bytes": None},
        "route": {"stage": None, "configured_model": None, "attributed_model": None,
                   "on_route": on_route},
    }
    (evidence_dir / f"phase-{phase}.efficiency.json").write_text(json.dumps(sidecar))


def test_no_evidence_returns_empty_and_unmeasured(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["phases_considered"] == []
    m = report["metrics"]
    assert m["tokens_total"]["value"] is None
    assert m["tokens_total"]["source"] == "unmeasured"
    assert m["context_selection_ratio"]["source"] == "unmeasured"
    assert m["cache_hit_rate"]["source"] == "unmeasured"
    assert m["hook_block_rate"]["source"] == "unmeasured"


def test_tokens_total_sums_measured_sidecars_only(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_evidence(tmp_path, "02")
    write_sidecar(tmp_path, "01", spent=100, source="claude-code-transcript")
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["phases_considered"] == ["01", "02"]
    assert report["metrics"]["tokens_total"]["value"] == 100
    assert report["metrics"]["tokens_total"]["source"] == "measured"
    assert "1/2" in report["metrics"]["tokens_total"]["note"]


def test_tokens_per_approved_change_uses_approved_count(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_sidecar(tmp_path, "01", spent=200, source="claude-code-transcript")
    write_state(tmp_path, [{
        "phase": "01", "gate": "PASS phase-01 1/1", "deviations": [], "commit": "x",
        "evidence": "docs/evidence/phase-01.json", "approved_by": "alice",
        "approved_at": "t", "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["tokens_per_approved_change"]["value"] == 200.0


def test_tokens_per_approved_change_unmeasured_without_an_approver(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_sidecar(tmp_path, "01", spent=200, source="claude-code-transcript")
    write_state(tmp_path, [{
        "phase": "01", "gate": "PASS phase-01 1/1", "deviations": [], "commit": "x",
        "evidence": "docs/evidence/phase-01.json", "approved_by": None,
        "approved_at": None, "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["tokens_per_approved_change"]["value"] is None
    assert report["metrics"]["tokens_per_approved_change"]["source"] == "unmeasured"


def test_gate_pass_rate_first_attempt_and_rework_rate(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_evidence(tmp_path, "02")
    write_state(tmp_path, [
        {"phase": "01", "gate": "FAIL phase-01 -- boom", "deviations": [], "commit": "x",
         "evidence": "docs/evidence/phase-01.json", "approved_by": None,
         "approved_at": None, "signature": None},
        {"phase": "01", "gate": "PASS phase-01 1/1", "deviations": [], "commit": "x",
         "evidence": "docs/evidence/phase-01.json", "approved_by": "alice",
         "approved_at": "t", "signature": None},
        {"phase": "02", "gate": "PASS phase-02 1/1", "deviations": [], "commit": "x",
         "evidence": "docs/evidence/phase-02.json", "approved_by": "alice",
         "approved_at": "t", "signature": None},
    ])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["gate_pass_rate_first_attempt"]["value"] == 0.5
    assert report["metrics"]["rework_rate"]["value"] == 0.5
    assert report["gate_log_phases_considered"] == ["01", "02"]


def test_gate_log_empty_marks_rates_unmeasured(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["gate_pass_rate_first_attempt"]["value"] is None
    assert report["metrics"]["rework_rate"]["value"] is None


def test_budget_overrun_count_counts_only_over_budget_sidecars(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_evidence(tmp_path, "02")
    write_sidecar(tmp_path, "01", spent=5, source="env", over_budget=True)
    write_sidecar(tmp_path, "02", spent=5, source="env", over_budget=False)
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["budget_overrun_count"]["value"] == 1
    assert report["metrics"]["budget_overrun_count"]["source"] == "measured"


def test_budget_overrun_count_is_zero_not_unmeasured_without_sidecars(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["budget_overrun_count"]["value"] == 0
    assert report["metrics"]["budget_overrun_count"]["source"] == "measured"


def test_model_route_adherence_measured_when_sidecar_has_on_route(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_evidence(tmp_path, "02")
    write_sidecar(tmp_path, "01", on_route=True)
    write_sidecar(tmp_path, "02", on_route=False)
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["model_route_adherence"]["value"] == 0.5


def test_model_route_adherence_unmeasured_when_no_stage_recorded(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01")
    write_sidecar(tmp_path, "01", on_route=None)
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["model_route_adherence"]["value"] is None
    assert report["metrics"]["model_route_adherence"]["source"] == "unmeasured"


def test_compression_ratio_measured_when_log_and_output_line_present(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_evidence(tmp_path, "01", output_line="PASS phase-01 1/1")
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    m = report["metrics"]["evidence_compression_ratio"]
    assert m["value"] is not None
    assert m["source"] == "measured"


def test_compression_ratio_unmeasured_without_log_file(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "docs" / "evidence").mkdir(parents=True)
    evidence = {
        "schema": 1, "phase": "01", "started_at": "t0", "completed_at": "t1",
        "agent": {"client": "unknown", "model": "unknown", "source": "unmeasured"},
        "gate": {"command": "x", "exit_code": 0, "summary": "PASS", "output_line": "ok"},
        "diff": {"base": "x", "head": "y", "files_changed": 0, "insertions": 0,
                  "deletions": 0, "files": []},
        "declared_build": [], "deviations": [],
        "policy": {"violations": [], "requires_human": []},
        "secrets": {"scanned": True, "findings": 0},
    }
    (tmp_path / "docs" / "evidence" / "phase-01.json").write_text(json.dumps(evidence))
    write_state(tmp_path, [])
    monkeypatch.chdir(tmp_path)

    report = efficiency.build_report()

    assert report["metrics"]["evidence_compression_ratio"]["value"] is None
    assert report["metrics"]["evidence_compression_ratio"]["source"] == "unmeasured"


# ---------------------------------------------------------------------------
# Mock: nothing -- smoke test against this repo's own real, already-shipped ledger.
# ---------------------------------------------------------------------------

def test_report_against_this_repos_own_ledger():
    report = efficiency.build_report()

    assert "16" in report["phases_considered"]
    assert report["metrics"]["tokens_total"]["value"] is not None
    assert report["metrics"]["tokens_total"]["source"] == "measured"
    assert report["metrics"]["context_selection_ratio"]["source"] == "unmeasured"
    assert report["metrics"]["cache_hit_rate"]["source"] == "unmeasured"
    assert report["metrics"]["hook_block_rate"]["source"] == "unmeasured"
