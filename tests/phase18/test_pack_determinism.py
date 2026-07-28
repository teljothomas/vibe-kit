"""Mock: fixture repo in tmp_path (phase14 fixture pattern) (phase-18.md)."""
import hashlib
import subprocess
from pathlib import Path

from vibe import cache, context

TAIL_MARKER = "## 4. Volatile tail"


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def write(path, text):
    path.write_text(text, encoding="utf-8")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def make_repo(tmp_path):
    init_repo(tmp_path)

    (tmp_path / "docs" / "phases").mkdir(parents=True)
    write(
        tmp_path / "docs" / "phases" / "phase-77.md",
        "# Phase 77 — sample\n"
        "Read: pkg/reader.py\n"
        "Build: pkg/target.py\n"
        "Gate: scripts/gate --phase 77   (must exit 0)\n"
        "Mock: nothing\n"
        "Accept: it works\n",
    )
    write(tmp_path / "docs" / "invariants.md", "# Invariants\n1. Stdlib only.\n")
    write(tmp_path / "docs" / "policy.yaml", 'module_roots:\n  - "pkg/"\n')
    contracts = tmp_path / "docs" / "contracts"
    contracts.mkdir()
    write(contracts / "cli.md", "# vibe CLI contract\nsome text\n")

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    write(pkg / "reader.py", '"""Reader module."""\ndef read():\n    return 1\n')
    write(pkg / "target.py", '"""Target module."""\ndef go():\n    return 1\n')

    commit_all(tmp_path, "seed")
    return tmp_path


def _stable_prefix(text):
    return text.split(TAIL_MARKER, 1)[0]


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_two_consecutive_runs_are_byte_identical(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    first = context.build_pack("77")
    second = context.build_pack("77")

    assert read(first["path"]) == read(second["path"])


def test_section_order_is_contract_then_architecture_then_phase_file_then_tail(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77")["path"])

    assert text.index("## 1. Contracts and invariants") < text.index("## 2. Architecture and module summaries")
    assert text.index("## 2. Architecture and module summaries") < text.index("## 3. Phase file")
    assert text.index("## 3. Phase file") < text.index(TAIL_MARKER)


def test_editing_a_target_file_only_changes_the_pack_from_the_volatile_tail_onward(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    before_text = read(context.build_pack("77")["path"])
    before_prefix_hash = _sha(_stable_prefix(before_text))

    write(tmp_path / "pkg" / "target.py", '"""Target module."""\ndef go():\n    return 2\n')

    after_text = read(context.build_pack("77")["path"])
    after_prefix_hash = _sha(_stable_prefix(after_text))

    assert before_prefix_hash == after_prefix_hash
    assert before_text != after_text
    assert "return 1" in before_text
    assert "return 2" in after_text.split(TAIL_MARKER, 1)[1]


def test_timestamp_is_the_final_line_of_the_pack(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77")["path"])
    lines = [line for line in text.splitlines() if line.strip()]

    assert lines[-1].startswith("built_at: ")
    assert text.count("built_at:") == 1


def test_existing_phase14_and_phase15_tests_still_pass():
    result = subprocess.run(
        ["python", "-m", "pytest", "tests/phase14", "tests/phase15", "-q"],
        cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
