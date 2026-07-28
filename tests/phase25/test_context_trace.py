"""Mock: a fixture package with one failing test whose execution path touches 1 of 3
functions in the target module (phase-25.md). The trace is real — a child interpreter runs
the fixture's own pytest under stdlib `trace` — so nothing here monkeypatches subprocess,
pytest, or the tracer.
"""
import json
import re
import subprocess
from pathlib import Path

from vibe import cli, context, slice as slice_mod

MOD_SEED = (
    '"""Sample module."""\n'
    "\n\n"
    "def alpha():\n"
    "    return 1\n"
    "\n\n"
    "def beta():\n"
    "    return 2\n"
    "\n\n"
    "def gamma():\n"
    "    return 3\n"
)

# Every function's body changes, so P15's diff-touched slice selects all three; only beta
# is ever executed by the failing test.
MOD_BROKEN = MOD_SEED.replace("return 1", "return 11").replace(
    "return 2", "return 22").replace("return 3", "return 33")

TEST_BODY = (
    "from pkg.mod import beta\n"
    "\n\n"
    "def test_beta():\n"
    "    assert beta() == 2\n"
)


def write(path, text):
    path.write_text(text, encoding="utf-8")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def make_repo(tmp_path, *, output_line):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    (tmp_path / "docs" / "phases").mkdir(parents=True)
    write(tmp_path / "docs" / "state.json", json.dumps({
        "schema": 2, "phase": "99", "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }))
    write(
        tmp_path / "docs" / "phases" / "phase-99.md",
        "# Phase 99 — traced repair\n"
        "Read: pkg/mod.py\n"
        "Build: pkg/mod.py\n"
        "Gate: scripts/gate --phase 99   (must exit 0)\n"
        "Mock: nothing\n"
        "Accept: it works\n",
    )

    write(tmp_path / "conftest.py", "")
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    write(pkg / "__init__.py", "")
    write(pkg / "mod.py", MOD_SEED)
    (tmp_path / "tests" / "phase99").mkdir(parents=True)
    write(tmp_path / "tests" / "phase99" / "test_mod.py", TEST_BODY)

    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    base_sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=tmp_path, check=True,
        capture_output=True, text=True,
    ).stdout.strip()

    write(pkg / "mod.py", MOD_BROKEN)

    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir(parents=True)
    write(evidence_dir / "phase-99.json", json.dumps({
        "schema": 1, "phase": "99",
        "gate": {
            "command": "scripts/gate --phase 99", "exit_code": 1, "summary": "FAIL",
            "output_line": output_line,
        },
        "diff": {"base": base_sha, "head": "uncommitted", "files": ["pkg/mod.py"]},
    }))
    return base_sha


FAILING_LINE = "FAILED tests/phase99/test_mod.py::test_beta - assert 22 == 2"


def sliced_section(text):
    return text.split("## Diff-touched functions (sliced)")[1]


def without_timestamp(text):
    return re.sub(r"^built_at: .*$", "", text, flags=re.MULTILINE)


def test_traced_pack_keeps_only_the_executed_function_body(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99", trace=True)

    assert result["ok"] and result["traced"] and result["advisory"] is None
    section = sliced_section(read(result["path"]))
    assert "return 22" in section          # beta ran — body kept
    assert "def alpha(): ..." in section   # never entered — signature only
    assert "def gamma(): ..." in section
    assert "return 11" not in section
    assert "return 33" not in section


def test_traced_pack_writes_the_executed_lines_map(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)

    context.build_repair_pack("99", trace=True)

    coverage = json.loads(read(tmp_path / "docs" / "cache" / "coverage-phase-99.json"))
    assert coverage["test_id"] == "tests/phase99/test_mod.py::test_beta"
    executed = coverage["files"]["pkg/mod.py"]
    lines = MOD_BROKEN.splitlines()
    assert lines.index("    return 22") + 1 in executed
    assert lines.index("    return 11") + 1 not in executed
    assert lines.index("    return 33") + 1 not in executed


def test_traced_pack_is_smaller_than_the_p15_pack(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)

    p15 = context.build_repair_pack("99")
    traced = context.build_repair_pack("99", trace=True)

    assert traced["size_bytes"] < p15["size_bytes"]


def test_without_trace_the_pack_is_unchanged_from_p15(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99")
    text = read(result["path"])

    assert result["traced"] is False and result["advisory"] is None
    assert "(sliced — diff-touched)" in text
    section = sliced_section(text)
    assert "return 11" in section and "return 22" in section and "return 33" in section
    assert not (tmp_path / "docs" / "cache" / "coverage-phase-99.json").exists()


def test_unparseable_test_id_falls_back_byte_identical(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line="G-FAIL phase-99 gate — py_compile: invalid syntax")
    monkeypatch.chdir(tmp_path)

    baseline = without_timestamp(read(context.build_repair_pack("99")["path"]))
    result = context.build_repair_pack("99", trace=True)

    assert result["ok"] and result["traced"] is False
    assert "no runnable test id" in result["advisory"]
    assert without_timestamp(read(result["path"])) == baseline
    assert not (tmp_path / "docs" / "cache" / "coverage-phase-99.json").exists()


def test_traced_run_that_never_collects_falls_back_byte_identical(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line="FAILED tests/phase99/test_mod.py::test_missing - nope")
    monkeypatch.chdir(tmp_path)

    baseline = without_timestamp(read(context.build_repair_pack("99")["path"]))
    result = context.build_repair_pack("99", trace=True)

    assert result["ok"] and result["traced"] is False
    assert result["advisory"].startswith("trace: unavailable")
    assert without_timestamp(read(result["path"])) == baseline
    assert not (tmp_path / "docs" / "cache" / "coverage-phase-99.json").exists()


def test_non_python_test_id_is_not_traced(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line="G-FAIL phase-99 spec/mod_spec.rb::beta — expected 2")
    monkeypatch.chdir(tmp_path)

    result = context.build_repair_pack("99", trace=True)

    assert result["ok"] and result["traced"] is False
    assert "no runnable test id" in result["advisory"]


def test_cli_for_fix_trace_dispatch(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["context", "--phase", "99", "--for-fix", "--trace"])

    assert code == 0
    out = capsys.readouterr().out
    assert "phase-99.repair.md" in out
    assert "trace: unavailable" not in out


def test_cli_trace_without_for_fix_is_reported_not_silent(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)

    cli.main(["context", "--phase", "99", "--trace"])

    assert "trace: ignored" in capsys.readouterr().out


def test_parse_test_id_accepts_both_gate_line_shapes(tmp_path, monkeypatch):
    make_repo(tmp_path, output_line=FAILING_LINE)
    monkeypatch.chdir(tmp_path)
    expected = "tests/phase99/test_mod.py::test_beta"

    assert context._parse_test_id(FAILING_LINE) == expected
    assert context._parse_test_id(f"G-FAIL phase-99 {expected} — assert 22 == 2") == expected
    assert context._parse_test_id("G-PASS phase-99") is None
    assert context._parse_test_id("FAILED tests/gone.py::test_x - nope") is None
    assert context._parse_test_id("") is None


def test_slice_by_coverage_collapses_and_still_parses():
    text = (
        "import os\n"
        "\n\n"
        "class Box:\n"
        "    def used(self):\n"
        "        return os.sep\n"
        "\n"
        "    def unused(self):\n"
        "        return 2\n"
    )
    lines = text.splitlines()
    executed = {lines.index("        return os.sep") + 1}

    sliced, ok, collapsed = slice_mod.slice_python_by_coverage(
        text, {"Box.used", "Box.unused"}, executed
    )

    assert ok and collapsed == ["Box.unused"]
    assert "return os.sep" in sliced
    assert "    def unused(self): ..." in sliced
    assert "return 2" not in sliced
    compile(sliced, "<sliced>", "exec")


def test_slice_by_coverage_with_no_executed_lines_keeps_every_signature():
    text = "def a():\n    return 1\n\n\ndef b():\n    return 2\n"

    sliced, ok, collapsed = slice_mod.slice_python_by_coverage(text, {"a", "b"}, set())

    assert ok and collapsed == ["a", "b"]
    assert sliced == "def a(): ...\n\ndef b(): ...\n"
