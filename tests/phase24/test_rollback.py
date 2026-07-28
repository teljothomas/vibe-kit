"""Mock: fixture git repo in tmp_path (phase-24.md)."""
import importlib.util
import json
import subprocess
from importlib.machinery import SourceFileLoader

from vibe import cli, gitutil

GATE_PATH_SEGMENTS = ("scripts", "gate")


def _gate_path():
    from pathlib import Path
    return Path(__file__).resolve().parents[2].joinpath(*GATE_PATH_SEGMENTS)


def load_gate():
    path = _gate_path()
    loader = SourceFileLoader("gate_under_test_p24", str(path))
    spec = importlib.util.spec_from_loader("gate_under_test_p24", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")


def write_gate_stub(root, outcome="pass"):
    if outcome == "pass":
        body = 'print("PASS phase-stub 1/1")\nsys.exit(0)\n'
    else:
        body = 'print("FAILED tests/x.py::test_y - assert 1 == 2")\nsys.exit(1)\n'
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "gate").write_text("import sys\n" + body)


def make_repo(tmp_path, *, phase="24", status="in_progress"):
    """A tracked file (a.txt), a pre-existing evidence file and governance.json (to prove
    they survive a rollback untouched), a passing gate stub, then one untracked file
    (b.txt) added after the seed commit — present when the checkpoint is taken, but never
    committed, exercising the "tracked + untracked" snapshot."""
    init_repo(tmp_path)
    docs = tmp_path / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()

    write_json(docs / "state.json", {
        "schema": 2, "phase": phase, "status": status, "log": [],
        "active_deviations": [], "resolved_deviations": [], "rollbacks": [], "next": "",
    })
    write_json(docs / "evidence" / "phase-23.json", {"schema": 1, "phase": "23", "note": "old-evidence"})
    write_json(docs / "governance.json", {"schema": 1, "human_gate": "off"})

    (docs / "phases" / f"phase-{phase}.md").write_text(
        f"# Phase {phase} — sample\nRead: vibe/gitutil.py\nBuild: checkpoint/rollback plumbing\n"
        f"Gate: scripts/gate --phase {phase}   (must exit 0)\nMock: nothing\nAccept: it works\n"
    )
    write_gate_stub(tmp_path, outcome="pass")

    (tmp_path / "a.txt").write_text("seed\n")
    commit_all(tmp_path, "seed")

    (tmp_path / "b.txt").write_text("untracked-original\n")
    return tmp_path


# ---------------------------------------------------------------------------
# gitutil: checkpoint plumbing
# ---------------------------------------------------------------------------

def test_create_checkpoint_captures_tracked_and_untracked_files(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    ref = gitutil.create_checkpoint("24")

    assert ref == "refs/vibe/checkpoints/phase-24.1"
    files = gitutil.checkpoint_files(ref)
    assert "a.txt" in files
    assert "b.txt" in files


def test_second_checkpoint_for_same_phase_increments_k(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    first = gitutil.create_checkpoint("24")
    second = gitutil.create_checkpoint("24")

    assert first == "refs/vibe/checkpoints/phase-24.1"
    assert second == "refs/vibe/checkpoints/phase-24.2"


def test_checkpoint_creation_does_not_disturb_the_real_index_or_worktree(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    (root / "staged.txt").write_text("staged-content\n")
    subprocess.run(["git", "add", "staged.txt"], cwd=root, check=True)
    before = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=True
    ).stdout

    gitutil.create_checkpoint("24")

    after = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    assert after == before


def test_list_checkpoints_sorted_oldest_first_by_phase_then_k(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    gitutil.create_checkpoint("24")
    gitutil.create_checkpoint("24")
    gitutil.create_checkpoint("03")

    checkpoints = gitutil.list_checkpoints()

    assert [(c["phase"], c["k"]) for c in checkpoints] == [("03", 1), ("24", 1), ("24", 2)]


def test_ref_exists_true_for_created_checkpoint_false_otherwise(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    ref = gitutil.create_checkpoint("24")

    assert gitutil.ref_exists(ref) is True
    assert gitutil.ref_exists("refs/vibe/checkpoints/phase-24.999") is False


# ---------------------------------------------------------------------------
# vibe gate: snapshots first
# ---------------------------------------------------------------------------

def test_gate_creates_a_checkpoint_ref(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "24"])

    assert code == 0
    assert [c["ref"] for c in gitutil.list_checkpoints()] == ["refs/vibe/checkpoints/phase-24.1"]


def test_second_gate_run_increments_the_checkpoint_index(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    cli.main(["gate", "--phase", "24"])

    cli.main(["gate", "--phase", "24"])

    assert [c["k"] for c in gitutil.list_checkpoints()] == [1, 2]


# ---------------------------------------------------------------------------
# vibe rollback --to: the Accept scenario
# ---------------------------------------------------------------------------

def test_rollback_reverts_edit_restores_checkpoint_era_untracked_leaves_new_file(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    cli.main(["gate", "--phase", "24"])
    capsys.readouterr()

    (root / "a.txt").write_text("seed\nedited\n")
    (root / "b.txt").unlink()
    (root / "c.txt").write_text("created-after-checkpoint\n")

    code = cli.main(["rollback", "--to", "phase-24.1"])

    assert code == 0
    assert (root / "a.txt").read_text() == "seed\n"
    assert (root / "b.txt").read_text() == "untracked-original\n"
    assert (root / "c.txt").read_text() == "created-after-checkpoint\n"
    assert "files created since the checkpoint were left in place" in capsys.readouterr().out


def test_rollback_leaves_evidence_and_governance_protected_paths_untouched(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    cli.main(["gate", "--phase", "24"])

    write_json(root / "docs" / "evidence" / "phase-23.json",
               {"schema": 1, "phase": "23", "note": "edited-after-checkpoint"})
    write_json(root / "docs" / "governance.json",
               {"schema": 1, "human_gate": "off", "note": "edited-after-checkpoint"})

    cli.main(["rollback", "--to", "phase-24.1"])

    evidence = json.loads((root / "docs" / "evidence" / "phase-23.json").read_text())
    governance = json.loads((root / "docs" / "governance.json").read_text())
    assert evidence["note"] == "edited-after-checkpoint"
    assert governance["note"] == "edited-after-checkpoint"


def test_rollback_does_not_revert_state_json_transitions(tmp_path, monkeypatch):
    root = make_repo(tmp_path, status="in_progress")
    monkeypatch.chdir(root)
    cli.main(["gate", "--phase", "24"])
    before = json.loads((root / "docs" / "state.json").read_text())
    assert before["status"] == "approved"

    cli.main(["rollback", "--to", "phase-24.1"])

    after = json.loads((root / "docs" / "state.json").read_text())
    assert after["status"] == "approved"
    assert after["log"] == before["log"]


def test_rollback_appends_a_rollback_entry_visible_in_vibe_status(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    cli.main(["gate", "--phase", "24"])
    cli.main(["rollback", "--to", "phase-24.1"])
    capsys.readouterr()

    cli.main(["status"])

    assert "last rollback: phase-24.1" in capsys.readouterr().out


def test_rollback_with_no_checkpoints_prints_a_message_and_exits_0(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["rollback"])

    assert code == 0
    assert "no checkpoints" in capsys.readouterr().out


def test_rollback_without_to_lists_checkpoints(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    cli.main(["gate", "--phase", "24"])
    capsys.readouterr()

    code = cli.main(["rollback"])

    assert code == 0
    assert "phase-24.1" in capsys.readouterr().out


def test_rollback_to_unknown_checkpoint_is_misconfigured(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["rollback", "--to", "phase-24.99"])

    assert code == 3
    assert "no such checkpoint" in capsys.readouterr().err


def test_phase_24_is_registered_in_checks():
    gate = load_gate()
    assert gate.CHECKS["24"] == [
        [gate.sys.executable, "-m", "pytest", "tests/phase24", "-q"]
    ]
