"""Mock: fixture repo in tmp_path (phase14/phase18 fixture pattern) (phase-20.md)."""
import hashlib
import importlib.util
import json
import re
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

from vibe import cli, context, report

GATE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "gate"


def load_gate():
    loader = SourceFileLoader("gate_under_test_p20", str(GATE_PATH))
    spec = importlib.util.spec_from_loader("gate_under_test_p20", loader)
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


def write(path, text):
    path.write_text(text, encoding="utf-8")


def make_repo(tmp_path):
    """Read: pkg/target.py, whole. Build: pkg/output.py (existing, capped-kind) and
    pkg/missing.py (not yet created). pkg/reader.py is only reachable through target.py's
    `from .reader import helper`, so it lands as a symbol-sliced import entry."""
    init_repo(tmp_path)

    (tmp_path / "docs" / "phases").mkdir(parents=True)
    write(
        tmp_path / "docs" / "phases" / "phase-77.md",
        "# Phase 77 — sample\n"
        "Read: pkg/target.py\n"
        "Build: pkg/output.py, pkg/missing.py\n"
        "Gate: scripts/gate --phase 77   (must exit 0)\n"
        "Mock: nothing\n"
        "Accept: it works\n",
    )
    write(tmp_path / "docs" / "invariants.md", "# Invariants\n1. Stdlib only.\n")

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    write(pkg / "target.py", "from .reader import helper\n\n\ndef go():\n    return helper()\n")
    write(pkg / "reader.py", "def helper():\n    return 1\n\n\ndef other():\n    return 2\n")
    write(pkg / "output.py", '"""Output module."""\ndef emit():\n    return 1\n')

    commit_all(tmp_path, "seed")
    return tmp_path


def read_lock(tmp_path):
    return json.loads((tmp_path / "docs" / "cache" / "pack.lock").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# pack.lock contents
# ---------------------------------------------------------------------------

def test_build_pack_writes_pack_lock_with_one_entry_per_input_sorted_by_path(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")

    lock = read_lock(tmp_path)
    paths = [e["path"] for e in lock["entries"]]
    assert paths == sorted(paths)
    assert paths == ["pkg/output.py", "pkg/reader.py", "pkg/target.py"]
    assert result["pack_lock_root"] == lock["merkle_root"]


def test_new_build_target_appears_in_pack_body_but_not_in_the_lock(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = context.build_pack("77")
    pack_text = Path(result["path"]).read_text(encoding="utf-8")

    assert "pkg/missing.py (new — not yet created)" in pack_text
    assert "pkg/missing.py" not in [e["path"] for e in read_lock(tmp_path)["entries"]]


def test_entry_kinds_reflect_how_each_input_reached_the_pack(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    context.build_pack("77")

    kinds = {e["path"]: e for e in read_lock(tmp_path)["entries"]}
    assert kinds["pkg/target.py"]["kind"] == "whole"
    assert kinds["pkg/output.py"]["kind"] == "capped"
    assert kinds["pkg/reader.py"]["kind"] == "sliced"
    assert kinds["pkg/reader.py"]["symbols"] == ["helper"]
    assert kinds["pkg/reader.py"]["ranges"] == [[1, 2]]


def test_two_consecutive_builds_produce_a_byte_identical_lock(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    context.build_pack("77")
    first = (tmp_path / "docs" / "cache" / "pack.lock").read_bytes()
    context.build_pack("77")
    second = (tmp_path / "docs" / "cache" / "pack.lock").read_bytes()

    assert first == second


# ---------------------------------------------------------------------------
# merkle root: pairwise sha256, odd leaf promoted
# ---------------------------------------------------------------------------

def test_merkle_root_pairs_hashes_and_promotes_the_odd_trailing_leaf():
    h = [hashlib.sha256(x.encode()).hexdigest() for x in ("a", "b", "c")]
    level2 = hashlib.sha256((h[0] + h[1]).encode()).hexdigest()
    expected_root = hashlib.sha256((level2 + h[2]).encode()).hexdigest()

    assert context._merkle_root(h) == expected_root


def test_merkle_root_of_a_single_hash_is_itself():
    h = hashlib.sha256(b"solo").hexdigest()
    assert context._merkle_root([h]) == h


def test_merkle_root_of_no_hashes_is_sha256_of_empty_string():
    assert context._merkle_root([]) == hashlib.sha256(b"").hexdigest()


# ---------------------------------------------------------------------------
# vibe verify: PACK-OK / PACK-DRIFT
# ---------------------------------------------------------------------------

def test_verify_pack_returns_none_when_no_lock_file_exists(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert report.verify_pack() is None


def test_editing_a_sliced_import_drifts_then_clears_after_regenerating(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    context.build_pack("77")

    write(tmp_path / "pkg" / "reader.py", "def helper():\n    return 999\n\n\ndef other():\n    return 2\n")

    assert report.verify_pack() == ("drift", "pkg/reader.py")

    context.build_pack("77")
    status, detail = report.verify_pack()
    assert status == "ok"
    assert detail == read_lock(tmp_path)["merkle_root"][:8]


def test_editing_a_capped_build_target_drifts_too(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    context.build_pack("77")

    write(tmp_path / "pkg" / "output.py", '"""Output module."""\ndef emit():\n    return 999\n')

    assert report.verify_pack() == ("drift", "pkg/output.py")


def test_cli_verify_prints_pack_drift_then_pack_ok(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    context.build_pack("77")

    write(tmp_path / "pkg" / "output.py", '"""Output module."""\ndef emit():\n    return 999\n')
    cli.main(["verify"])
    assert "PACK-DRIFT pkg/output.py" in capsys.readouterr().out

    context.build_pack("77")
    cli.main(["verify"])
    assert re.search(r"PACK-OK [0-9a-f]{8}\b", capsys.readouterr().out)


# ---------------------------------------------------------------------------
# vibe gate: lock root copied into the efficiency sidecar
# ---------------------------------------------------------------------------

def test_pack_lock_summary_is_empty_without_a_lock_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli._pack_lock_summary() == {}


def test_pack_lock_summary_returns_the_lock_root_when_present(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs" / "cache").mkdir(parents=True)
    (tmp_path / "docs" / "cache" / "pack.lock").write_text(json.dumps({"merkle_root": "abc123"}))

    assert cli._pack_lock_summary() == {"lock_root": "abc123"}


def test_phase_20_is_registered_in_checks():
    gate = load_gate()
    assert gate.CHECKS["20"] == [
        [gate.sys.executable, "-m", "pytest", "tests/phase20", "-q"]
    ]
