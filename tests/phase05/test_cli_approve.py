import json
import subprocess
import sys

from vibe import approvals, cli


class FakeStdin:
    def isatty(self):
        return True


def make_repo(tmp_path, *, phase="05", status="gated", governance=None):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    docs = tmp_path / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    state = {
        "schema": 2, "phase": phase, "status": status,
        "log": [{
            "phase": phase, "gate": f"PASS phase-{phase} 1/1", "deviations": [],
            "commit": "abc1234", "evidence": f"docs/evidence/phase-{phase}.json",
            "approved_by": None, "approved_at": None, "signature": None,
        }],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))
    (docs / "evidence" / f"phase-{phase}.json").write_text('{"phase": "%s"}\n' % phase)
    if governance is not None:
        (docs / "governance.json").write_text(json.dumps(governance))

    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return tmp_path


def clean_human_env(monkeypatch):
    import os
    for key in list(os.environ):
        if approvals.detect_agent_marker({key: "1"}):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "stdin", FakeStdin())


def test_approve_transitions_gated_to_approved_and_writes_file(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "05", "--as", "jack"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "approved"
    assert state["log"][-1]["approved_by"] == "jack"
    assert state["log"][-1]["approved_at"]
    approval = json.loads((root / "docs" / "approvals" / "phase-05.json").read_text())
    assert approval["decision"] == "approved"
    assert approval["reviewer"] == "jack"
    assert approval["mode"] == "on"
    assert approval["evidence_sha256"]
    assert "approved phase-05" in capsys.readouterr().out


def test_approve_refuses_when_agent_marker_present(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)
    monkeypatch.setenv("CLAUDECODE", "1")

    code = cli.main(["approve", "05"])

    assert code == 2
    assert "CLAUDECODE" in capsys.readouterr().err
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "gated"
    assert not (root / "docs" / "approvals" / "phase-05.json").exists()


def test_approve_wrong_phase_is_blocked(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="05", status="gated")
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "04"])

    assert code == 2
    assert "not the active phase" in capsys.readouterr().err


def test_approve_when_not_gated_is_blocked(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, status="in_progress")
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "05"])

    assert code == 2
    assert "not 'gated'" in capsys.readouterr().err


def test_approve_sign_not_yet_supported(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "05", "--sign"])

    assert code == 3
    assert "Phase 06" in capsys.readouterr().err


def test_reject_returns_state_to_in_progress_and_records_reason(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["reject", "05", "--reason", "needs fixes"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "in_progress"
    assert "[rejected: needs fixes]" in state["log"][-1]["gate"]
    approval = json.loads((root / "docs" / "approvals" / "phase-05.json").read_text())
    assert approval["decision"] == "rejected"
    assert approval["reason"] == "needs fixes"
    assert "rejected phase-05" in capsys.readouterr().out


def test_reject_without_reason_is_misconfigured(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["reject", "05"])

    assert code == 3
    assert "--reason" in capsys.readouterr().err


def write_gate_stub(root, outcome="pass"):
    body = 'print("PASS phase-stub 1/1")\nsys.exit(0)\n' if outcome == "pass" else \
        'print("FAILED tests/x.py::test_y - assert 1 == 2")\nsys.exit(1)\n'
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "gate").write_text("import sys\n" + body)


def test_gate_auto_advances_to_approved_when_human_gate_off(tmp_path, monkeypatch):
    root = tmp_path
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@x.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
    docs = root / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    (docs / "phases" / "phase-05.md").write_text(
        "# Phase 05\nRead: docs/state.json\nBuild: a.txt\n"
        "Gate: scripts/gate --phase 05   (must exit 0)\nMock: nothing\nAccept: it works\n"
    )
    state = {
        "schema": 2, "phase": "05", "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))
    write_gate_stub(root, outcome="pass")
    (root / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=root, check=True)
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "05"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "approved"
    assert state["log"][-1]["approved_by"] == "(gate:off)"
    assert state["log"][-1]["approved_at"]


def test_gate_stops_at_gated_when_human_gate_on(tmp_path, monkeypatch):
    root = tmp_path
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@x.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
    docs = root / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    (docs / "phases" / "phase-05.md").write_text(
        "# Phase 05\nRead: docs/state.json\nBuild: a.txt\n"
        "Gate: scripts/gate --phase 05   (must exit 0)\nMock: nothing\nAccept: it works\n"
    )
    (docs / "governance.json").write_text(json.dumps({"schema": 1, "human_gate": "on"}))
    state = {
        "schema": 2, "phase": "05", "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))
    write_gate_stub(root, outcome="pass")
    (root / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=root, check=True)
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "05"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "gated"
    assert state["log"][-1]["approved_by"] is None
