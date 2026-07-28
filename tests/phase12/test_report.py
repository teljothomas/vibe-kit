import hashlib
import json
import shutil
import subprocess

from vibe import report, state as state_mod


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=tmp_path,
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def write_phase_file(tmp_path, phase):
    phases = tmp_path / "docs" / "phases"
    phases.mkdir(parents=True, exist_ok=True)
    (phases / f"phase-{phase}.md").write_text(f"# Phase {phase}\nBuild: nothing\n")


def write_state(tmp_path, phase, log):
    state = state_mod.new_state(phase=phase)
    state["status"] = "approved"
    state["log"] = log
    (tmp_path / "docs" / "state.json").write_text(json.dumps(state))


def write_evidence(tmp_path, phase, extra_fields=None):
    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    evidence = {
        "schema": 1, "phase": phase, "started_at": "t0", "completed_at": "t1",
        "agent": {"client": "claude-code", "model": "opus", "source": "measured"},
        "gate": {"command": f"scripts/gate --phase {phase}", "exit_code": 0,
                  "summary": "PASS", "output_line": f"PASS phase-{phase} 1/1"},
        "diff": {"base": "x", "head": "y", "files_changed": 1, "insertions": 1,
                  "deletions": 0, "files": ["a.txt"]},
        "declared_build": [], "deviations": [],
        "policy": {"violations": [], "requires_human": []},
        "secrets": {"scanned": True, "findings": 0},
    }
    if extra_fields:
        evidence.update(extra_fields)
    path = evidence_dir / f"phase-{phase}.json"
    path.write_text(json.dumps(evidence, indent=2))
    return path


def write_approval(tmp_path, phase, evidence_path, mode="on", reviewer="alice"):
    approvals_dir = tmp_path / "docs" / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    approval = {
        "schema": 1, "phase": phase, "decision": "approved", "reviewer": reviewer,
        "reason": "", "at": "2026-07-28T00:00:00Z", "head": "abc1234",
        "evidence_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        "mode": mode, "signature_ref": "",
    }
    (approvals_dir / f"phase-{phase}.json").write_text(json.dumps(approval))
    return approval


# ---------------------------------------------------------------------------
# list_phases
# ---------------------------------------------------------------------------

def test_list_phases_reads_phase_contract_files_only(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "00")
    write_phase_file(tmp_path, "01")
    (tmp_path / "docs" / "phases" / "phase-01-amend.md").write_text("amendment")
    (tmp_path / "docs" / "phases" / "notes.md").write_text("not a phase file")
    monkeypatch.chdir(tmp_path)

    assert report.list_phases() == ["00", "01"]


def test_list_phases_empty_without_phases_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert report.list_phases() == []


# ---------------------------------------------------------------------------
# phase_record fallback chain
# ---------------------------------------------------------------------------

def test_phase_record_falls_back_to_state_log_without_evidence_or_approval(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "01")
    write_state(tmp_path, "01", [{
        "phase": "01", "gate": "PASS phase-01 3/3", "deviations": ["x.py"],
        "commit": "uncommitted", "evidence": "docs/evidence/phase-01.json",
        "approved_by": "bob", "approved_at": "2026-07-28T00:00:00Z", "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    state = state_mod.load()
    record = report.phase_record("01", state)

    assert record["gate"] == "PASS phase-01 3/3"
    assert record["deviations"] == ["x.py"]
    assert record["approver"] == "bob"
    assert record["signature_status"] == "unverified"
    assert record["evidence_present"] is False
    assert record["approval_present"] is False


def test_phase_record_prefers_commit_trailers_over_state_log(tmp_path, monkeypatch):
    init_repo(tmp_path)
    write_phase_file(tmp_path, "01")
    (tmp_path / "a.txt").write_text("seed\n")
    msg = "phase 01\n"
    sha = None
    from vibe import gitutil
    msg = gitutil.add_trailer(msg, "Phase", "01", cwd=tmp_path)
    msg = gitutil.add_trailer(msg, "Gate", "PASS phase-01 9/9", cwd=tmp_path)
    msg = gitutil.add_trailer(msg, "Agent", "claude-code/opus", cwd=tmp_path)
    msg = gitutil.add_trailer(msg, "Approved-by", "carol", cwd=tmp_path)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=tmp_path, check=True)
    sha = gitutil.head_sha(cwd=tmp_path)
    write_state(tmp_path, "01", [{
        "phase": "01", "gate": "PASS phase-01 1/1", "deviations": [],
        "commit": sha, "evidence": "docs/evidence/phase-01.json",
        "approved_by": "(gate:off)", "approved_at": None, "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    state = state_mod.load()
    record = report.phase_record("01", state)

    assert record["gate"] == "PASS phase-01 9/9"
    assert record["agent"] == "claude-code/opus"
    assert record["approver"] == "carol"


# ---------------------------------------------------------------------------
# verify_phase
# ---------------------------------------------------------------------------

def test_verify_phase_unverified_without_approval(tmp_path, monkeypatch):
    write_evidence(tmp_path, "01")
    monkeypatch.chdir(tmp_path)
    status, detail = report.verify_phase("01")
    assert status == "unverified"


def test_verify_phase_verified_when_hash_matches(tmp_path, monkeypatch):
    ev = write_evidence(tmp_path, "01")
    write_approval(tmp_path, "01", ev, mode="on")
    monkeypatch.chdir(tmp_path)
    status, detail = report.verify_phase("01")
    assert status == "verified"


def test_verify_phase_tampered_when_evidence_edited_after_approval(tmp_path, monkeypatch):
    ev = write_evidence(tmp_path, "01")
    write_approval(tmp_path, "01", ev, mode="on")
    ev.write_text(ev.read_text().replace('"summary": "PASS"', '"summary": "FAIL"'))
    monkeypatch.chdir(tmp_path)

    status, detail = report.verify_phase("01")

    assert status == "tampered"


def test_verify_phase_unverified_when_evidence_deleted_after_approval(tmp_path, monkeypatch):
    ev = write_evidence(tmp_path, "01")
    write_approval(tmp_path, "01", ev, mode="on")
    ev.unlink()
    monkeypatch.chdir(tmp_path)

    status, detail = report.verify_phase("01")

    assert status == "unverified"


# ---------------------------------------------------------------------------
# Accept: deleting docs/evidence/ still reconstructs the record
# ---------------------------------------------------------------------------

def test_report_survives_deleting_evidence_directory(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "01")
    write_state(tmp_path, "01", [{
        "phase": "01", "gate": "PASS phase-01 2/2", "deviations": ["y.py"],
        "commit": "uncommitted", "evidence": "docs/evidence/phase-01.json",
        "approved_by": "dave", "approved_at": "2026-07-28T00:00:00Z", "signature": None,
    }])
    write_evidence(tmp_path, "01", extra_fields={"deviations": ["y.py"]})
    monkeypatch.chdir(tmp_path)

    before = report.build_report()
    shutil.rmtree(tmp_path / "docs" / "evidence")
    after = report.build_report()

    before_rec = next(r for r in before["phases"] if r["phase"] == "01")
    after_rec = next(r for r in after["phases"] if r["phase"] == "01")
    assert after_rec["gate"] == before_rec["gate"] == "PASS phase-01 2/2"
    assert after_rec["deviations"] == before_rec["deviations"] == ["y.py"]
    assert after_rec["approver"] == before_rec["approver"] == "dave"


# ---------------------------------------------------------------------------
# renderers
# ---------------------------------------------------------------------------

def test_render_markdown_includes_phase_row_and_skips_empty_extra(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "01")
    write_evidence(tmp_path, "01", extra_fields={"efficiency": {}})
    write_state(tmp_path, "01", [{
        "phase": "01", "gate": "PASS phase-01 1/1", "deviations": [],
        "commit": "uncommitted", "evidence": "docs/evidence/phase-01.json",
        "approved_by": None, "approved_at": None, "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    md = report.render_markdown(report.build_report())

    assert "| phase | gate |" in md
    assert "PASS phase-01 1/1" in md
    assert "efficiency" not in md


def test_render_markdown_shows_populated_extra_block(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "01")
    write_evidence(tmp_path, "01", extra_fields={"efficiency": {"tokens": 1234}})
    write_state(tmp_path, "01", [{
        "phase": "01", "gate": "PASS phase-01 1/1", "deviations": [],
        "commit": "uncommitted", "evidence": "docs/evidence/phase-01.json",
        "approved_by": None, "approved_at": None, "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    md = report.render_markdown(report.build_report())

    assert "efficiency" in md
    assert "1234" in md


def test_render_json_round_trips(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "01")
    monkeypatch.chdir(tmp_path)
    rendered = report.render_json(report.build_report())
    parsed = json.loads(rendered)
    assert parsed["phases"][0]["phase"] == "01"


def test_render_html_is_self_contained_and_escapes(tmp_path, monkeypatch):
    write_phase_file(tmp_path, "01")
    write_evidence(tmp_path, "01")
    write_state(tmp_path, "01", [{
        "phase": "01", "gate": "<script>bad</script>", "deviations": [],
        "commit": "uncommitted", "evidence": "docs/evidence/phase-01.json",
        "approved_by": None, "approved_at": None, "signature": None,
    }])
    monkeypatch.chdir(tmp_path)

    out = report.render_html(report.build_report())

    assert "<table>" in out
    assert "<script>bad</script>" not in out
    assert "cdn" not in out.lower()
    assert "<link" not in out and "<script src" not in out
