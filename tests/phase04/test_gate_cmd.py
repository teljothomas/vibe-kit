import json
import subprocess

from vibe import cli


def make_repo(tmp_path, *, phase="04", status="in_progress", build_line=None):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    docs = tmp_path / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    state = {
        "schema": 2, "phase": phase, "status": status, "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))

    build = build_line or f"vibe/thing_{phase}.py"
    (docs / "phases" / f"phase-{phase}.md").write_text(
        f"# Phase {phase} — sample\nRead: docs/state.json\nBuild: {build}\n"
        f"Gate: scripts/gate --phase {phase}   (must exit 0)\nMock: nothing\nAccept: it works\n"
    )

    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return tmp_path


def write_gate_stub(root, outcome="pass"):
    if outcome == "pass":
        body = 'print("PASS phase-stub 1/1")\nsys.exit(0)\n'
    else:
        body = (
            'print("..F..")\n'
            'print("=== FAILURES ===")\n'
            'print("E   assert 1 == 2")\n'
            'print("FAILED tests/x.py::test_y - assert 1 == 2")\n'
            'sys.exit(1)\n'
        )
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "gate").write_text("import sys\n" + body)


def test_gate_pass_advances_in_progress_to_approved_when_gate_off(tmp_path, monkeypatch, capsys):
    # human_gate defaults to "off" (no docs/governance.json) — Phase 05: gated auto-advances.
    root = make_repo(tmp_path, phase="04", status="in_progress", build_line="a.txt")
    write_gate_stub(root, outcome="pass")
    (root / "a.txt").write_text("seed\nmore\n")
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "04"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "approved"
    assert state["log"][-1]["gate"] == "PASS phase-stub 1/1"
    assert state["log"][-1]["approved_by"] == "(gate:off)"
    assert state["active_deviations"] == []
    assert "PASS phase-stub 1/1" in capsys.readouterr().out


def test_gate_fail_leaves_state_in_progress(tmp_path, monkeypatch):
    root = make_repo(tmp_path, phase="04", status="in_progress")
    write_gate_stub(root, outcome="fail")
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "04"])

    assert code == 1
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "in_progress"
    assert "FAILED tests/x.py::test_y" in state["log"][-1]["gate"]


def test_gate_bumps_not_started_to_in_progress_before_running(tmp_path, monkeypatch):
    root = make_repo(tmp_path, phase="04", status="not_started")
    write_gate_stub(root, outcome="pass")
    monkeypatch.chdir(root)

    cli.main(["gate", "--phase", "04"])

    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "approved"


def test_gate_blocked_by_pending_amendment(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="04", status="in_progress")
    write_gate_stub(root, outcome="pass")
    (root / "docs" / "phases" / "phase-04-amend.md").write_text("proposed change\n")
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "04"])

    assert code == 2
    assert "pending amendment" in capsys.readouterr().err
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "in_progress"
    assert state["log"] == []


def test_gate_quick_never_writes_state_or_evidence(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="04", status="in_progress")
    write_gate_stub(root, outcome="pass")
    monkeypatch.chdir(root)
    before = (root / "docs" / "state.json").read_text()

    code = cli.main(["gate", "--quick"])

    assert code == 0
    assert (root / "docs" / "state.json").read_text() == before
    assert not (root / "docs" / "evidence" / "phase-04.json").exists()
    assert "PASS phase-stub 1/1" in capsys.readouterr().out


def test_gate_flags_undeclared_changed_file_as_deviation(tmp_path, monkeypatch):
    root = make_repo(tmp_path, phase="04", status="in_progress", build_line="vibe/only.py")
    write_gate_stub(root, outcome="pass")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "add gate stub"], cwd=root, check=True)

    (root / "surprise.py").write_text("oops\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    monkeypatch.chdir(root)

    cli.main(["gate", "--phase", "04"])

    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["active_deviations"] == ["surprise.py"]
    ev = json.loads((root / "docs" / "evidence" / "phase-04.json").read_text())
    assert ev["deviations"] == ["surprise.py"]


def test_gate_missing_script_raises_misconfigured(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="04", status="in_progress")
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "04"])

    assert code == 3
    assert "scripts" in capsys.readouterr().err


def test_gate_evidence_under_8kb_for_huge_output(tmp_path, monkeypatch):
    root = make_repo(tmp_path, phase="04", status="in_progress")
    lines = "\n".join(f"line {i}" for i in range(4000))
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "gate").write_text(
        "import sys\n"
        f'print("""{lines}\nFAILED tests/x.py::test_y - assert False""")\n'
        "sys.exit(1)\n"
    )
    monkeypatch.chdir(root)

    cli.main(["gate", "--phase", "04"])

    json_path = root / "docs" / "evidence" / "phase-04.json"
    log_path = root / "docs" / "evidence" / "phase-04.log"
    assert json_path.stat().st_size < 8192
    assert log_path.stat().st_size > 8192
