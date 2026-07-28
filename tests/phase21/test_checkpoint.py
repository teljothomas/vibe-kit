"""Mock: fixture repo in tmp_path with a seeded state.json, one evidence file, and a
pack.lock (phase-21.md)."""
import hashlib
import importlib.util
import json
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

from vibe import cli, gitutil

GATE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "gate"


def load_gate():
    loader = SourceFileLoader("gate_under_test_p21", str(GATE_PATH))
    spec = importlib.util.spec_from_loader("gate_under_test_p21", loader)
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


def make_repo(tmp_path, *, deviations=None, with_pack=True):
    """docs/state.json at phase 21 with `deviations` open D-scope entries; two evidence
    files (phase-19, phase-20) so "newest" must pick the higher-numbered one, not
    whichever was written last; a pack.lock when with_pack."""
    init_repo(tmp_path)
    deviations = deviations if deviations is not None else [
        "docs/state.json", "scripts/gate", "vibe/cli.py",
    ]

    docs = tmp_path / "docs"
    (docs / "evidence").mkdir(parents=True)
    write_json(docs / "state.json", {
        "schema": 2, "phase": "21", "status": "in_progress", "log": [],
        "active_deviations": deviations, "resolved_deviations": [], "next": "",
    })
    write_json(docs / "evidence" / "phase-20.json", {"schema": 1, "phase": "20", "note": "newer"})
    write_json(docs / "evidence" / "phase-19.json", {"schema": 1, "phase": "19", "note": "older"})

    if with_pack:
        (docs / "cache").mkdir()
        write_json(docs / "cache" / "pack.lock", {
            "schema": 1, "entries": [], "merkle_root": "abcdef0123456789" * 4,
        })

    commit_all(tmp_path, "seed")
    return tmp_path


# ---------------------------------------------------------------------------
# vibe checkpoint: content and length
# ---------------------------------------------------------------------------

def test_checkpoint_prints_at_most_12_lines_with_three_open_deviations(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["checkpoint"])

    out = capsys.readouterr().out
    lines = out.rstrip("\n").splitlines()
    assert code == 0
    assert len(lines) <= 12
    assert lines[0] == "phase: 21 (in_progress)"
    assert "D-scope docs/state.json" in lines
    assert "D-scope scripts/gate" in lines
    assert "D-scope vibe/cli.py" in lines


def test_checkpoint_reports_head_sha_and_clean_flag_right_after_commit(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    sha = gitutil.head_sha(cwd=tmp_path)

    cli.main(["checkpoint"])

    assert f"head: {sha} (clean)" in capsys.readouterr().out


def test_checkpoint_flags_dirty_when_worktree_has_uncommitted_changes(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    (tmp_path / "scratch.txt").write_text("uncommitted\n")
    monkeypatch.chdir(tmp_path)

    cli.main(["checkpoint"])

    assert "(dirty)" in capsys.readouterr().out


def test_checkpoint_prints_pack_lock_root8(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    cli.main(["checkpoint"])

    assert "pack: abcdef01" in capsys.readouterr().out


def test_checkpoint_prints_no_pack_when_lock_file_is_absent(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, with_pack=False)
    monkeypatch.chdir(tmp_path)

    cli.main(["checkpoint"])

    assert "pack: no-pack" in capsys.readouterr().out


def test_checkpoint_picks_the_highest_numbered_evidence_file_and_hashes_it(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    expected_hash = hashlib.sha256(
        (tmp_path / "docs" / "evidence" / "phase-20.json").read_bytes()
    ).hexdigest()[:8]

    cli.main(["checkpoint"])

    assert f"evidence: phase-20.json ({expected_hash})" in capsys.readouterr().out


def test_editing_the_newest_evidence_file_changes_the_printed_hash(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cli.main(["checkpoint"])
    before_line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("evidence:"))

    write_json(tmp_path / "docs" / "evidence" / "phase-20.json", {"schema": 1, "phase": "20", "note": "edited"})

    cli.main(["checkpoint"])
    after_line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("evidence:"))

    assert before_line != after_line


def test_checkpoint_prints_evidence_none_when_directory_is_empty(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    for f in (tmp_path / "docs" / "evidence").iterdir():
        f.unlink()

    cli.main(["checkpoint"])

    assert "evidence: none" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# read-only + determinism
# ---------------------------------------------------------------------------

def test_two_consecutive_runs_are_byte_identical_with_no_repo_change(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    cli.main(["checkpoint"])
    first = capsys.readouterr().out
    cli.main(["checkpoint"])
    second = capsys.readouterr().out

    assert first == second


def test_checkpoint_is_read_only_state_json_untouched(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    state_path = tmp_path / "docs" / "state.json"
    before = state_path.read_bytes()

    cli.main(["checkpoint"])
    capsys.readouterr()

    assert state_path.read_bytes() == before


def test_checkpoint_writes_no_new_files(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    before = {p for p in tmp_path.rglob("*") if ".git" not in p.parts}

    cli.main(["checkpoint"])
    capsys.readouterr()

    after = {p for p in tmp_path.rglob("*") if ".git" not in p.parts}
    assert after == before


# ---------------------------------------------------------------------------
# vibe status --resume: shared renderer
# ---------------------------------------------------------------------------

def test_status_resume_flag_prints_the_same_block_as_checkpoint(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    cli.main(["checkpoint"])
    checkpoint_out = capsys.readouterr().out
    cli.main(["status", "--resume"])
    resume_out = capsys.readouterr().out

    assert checkpoint_out == resume_out


def test_status_without_resume_still_prints_the_normal_block(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    cli.main(["status"])

    out = capsys.readouterr().out
    assert "pending approval:" in out
    assert "head:" not in out


def test_phase_21_is_registered_in_checks():
    gate = load_gate()
    assert gate.CHECKS["21"] == [
        [gate.sys.executable, "-m", "pytest", "tests/phase21", "-q"]
    ]
