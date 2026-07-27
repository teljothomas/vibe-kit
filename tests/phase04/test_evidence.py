import json
from pathlib import Path

from vibe import evidence

PHASE_TEXT = """# Phase 09 — Sample
Read: docs/contracts/policy.schema.json, vibe/state.py
Build: vibe/policy.py — enforce docs/policy.yaml. vibe/secrets.py — scan changed files.
  Also touches docs/risks.md for tracking.
Gate: scripts/gate --phase 09   (must exit 0)
Mock: nothing
Out of scope: docs/contracts/other.schema.json is out of scope, mentioned only to prove
  it is NOT picked up from this section.
Accept: vibe/policy.py works
"""


def test_declared_build_files_extracts_only_from_build_section():
    declared = evidence.declared_build_files(PHASE_TEXT)
    assert "vibe/policy.py" in declared
    assert "vibe/secrets.py" in declared
    assert "docs/risks.md" in declared
    assert "docs/contracts/policy.schema.json" not in declared  # Read:, not Build:
    assert "docs/contracts/other.schema.json" not in declared  # Out of scope:, not Build:


def test_find_deviations_flags_undeclared_files():
    changed = ["vibe/policy.py", "vibe/oops.py"]
    declared = ["vibe/policy.py"]
    assert evidence.find_deviations(changed, declared, "09") == ["vibe/oops.py"]


def test_find_deviations_exempts_own_phase_tests():
    changed = ["vibe/policy.py", "tests/phase09/test_policy.py"]
    declared = ["vibe/policy.py"]
    assert evidence.find_deviations(changed, declared, "09") == []


def test_excerpt_prefers_pytest_summary_line():
    output = "..F..\n=== FAILURES ===\nE   assert 1 == 2\nFAILED tests/x.py::test_y - assert 1 == 2\n"
    assert evidence.excerpt(output).startswith("FAILED tests/x.py::test_y")


def test_excerpt_falls_back_to_first_line_when_no_signal():
    assert evidence.excerpt("PASS phase-09 3/3\n") == "PASS phase-09 3/3"


def test_excerpt_caps_at_given_length():
    long_line = "FAIL " + ("x" * 500)
    assert len(evidence.excerpt(long_line, cap=400)) == 400


def test_write_creates_json_and_log_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ev = evidence.build(
        phase="09", started_at="2026-01-01T00:00:00Z", completed_at="2026-01-01T00:00:01Z",
        agent={"client": "unknown", "model": "unknown", "source": "unmeasured"},
        gate={"command": "scripts/gate --phase 09", "exit_code": 0, "summary": "PASS",
              "output_line": "PASS phase-09 1/1"},
        diff={"base": "abc123", "head": "uncommitted", "files_changed": 1,
              "insertions": 1, "deletions": 0, "files": ["vibe/policy.py"]},
        declared_build=["vibe/policy.py"],
        deviations=[],
    )
    json_path, log_path = evidence.write(ev, "09", raw_output="full pytest output\n")
    assert json_path == Path("docs/evidence/phase-09.json")
    assert json.loads(json_path.read_text())["phase"] == "09"
    assert log_path.read_text() == "full pytest output\n"
