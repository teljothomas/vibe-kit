"""Mock: synthetic pytest/traceback outputs as strings (reuse the phase-03/04
gate-line fixture shapes) (phase-19.md). scripts/gate has no .py suffix, so it
is loaded dynamically the same way `python scripts/gate` runs it."""
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

GATE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "gate"
EM_DASH = "—"


def load_gate():
    loader = SourceFileLoader("gate_under_test", str(GATE_PATH))
    spec = importlib.util.spec_from_loader("gate_under_test", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_split_failure_extracts_pytest_test_id_and_reason():
    gate = load_gate()
    test_id, reason = gate.split_failure("FAILED tests/x.py::test_y - assert 1 == 2")
    assert test_id == "tests/x.py::test_y"
    assert reason == "assert 1 == 2"


def test_split_failure_extracts_from_error_lines_too():
    gate = load_gate()
    test_id, reason = gate.split_failure(
        "ERROR tests/x.py::test_setup - ModuleNotFoundError: no module"
    )
    assert test_id == "tests/x.py::test_setup"
    assert reason == "ModuleNotFoundError: no module"


def test_split_failure_falls_back_to_gate_test_id_for_non_pytest_lines():
    gate = load_gate()
    test_id, reason = gate.split_failure("ValueError: boom")
    assert test_id == "gate"
    assert reason == "ValueError: boom"


def test_run_all_prints_g_pass_with_no_count(monkeypatch, capsys):
    gate = load_gate()
    monkeypatch.setattr(gate, "run", lambda cmd: None)
    gate.run_all("phase-99", [["ignored"]])
    assert capsys.readouterr().out.strip() == "G-PASS phase-99"


def test_run_all_prints_g_fail_with_test_id_and_reason(monkeypatch, capsys):
    gate = load_gate()
    monkeypatch.setattr(
        gate, "run", lambda cmd: "FAILED tests/x.py::test_y - assert 1 == 2"
    )
    with pytest.raises(SystemExit) as exc_info:
        gate.run_all("phase-99", [["ignored"]])
    assert exc_info.value.code == 1
    expected = f"G-FAIL phase-99 tests/x.py::test_y {EM_DASH} assert 1 == 2"
    assert capsys.readouterr().out.strip() == expected


def test_run_all_falls_back_to_gate_test_id_for_a_signal_line_with_no_summary(
    monkeypatch, capsys
):
    gate = load_gate()
    monkeypatch.setattr(gate, "run", lambda cmd: "Traceback (most recent call last):")
    with pytest.raises(SystemExit):
        gate.run_all("phase-99", [["ignored"]])
    expected = f"G-FAIL phase-99 gate {EM_DASH} Traceback (most recent call last):"
    assert capsys.readouterr().out.strip() == expected


def test_phase_19_is_registered_in_checks():
    gate = load_gate()
    assert gate.CHECKS["19"] == [
        [gate.sys.executable, "-m", "pytest", "tests/phase19", "-q"]
    ]
