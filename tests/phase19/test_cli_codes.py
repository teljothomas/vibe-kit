"""Mock: synthetic pytest/traceback outputs as strings (reuse the phase-03/04
gate-line fixture shapes) (phase-19.md). D-grammar via `vibe gate`/`vibe status`,
E-grammar via vibe.errors.format_traceback.
"""
import json
import re
import subprocess
from pathlib import Path

from vibe import cli
from vibe.errors import format_traceback

EM_DASH = "—"


def make_repo(tmp_path, *, phase="19", status="in_progress", build_line="a.txt"):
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
    (docs / "phases" / f"phase-{phase}.md").write_text(
        f"# Phase {phase} — sample\nRead: docs/state.json\nBuild: {build_line}\n"
        f"Gate: scripts/gate --phase {phase}   (must exit 0)\nMock: nothing\nAccept: it works\n"
    )

    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return tmp_path


def write_gate_stub(root, outcome="pass"):
    body = 'print("G-PASS phase-stub")\nsys.exit(0)\n' if outcome == "pass" else (
        'print("G-FAIL phase-stub gate — boom")\nsys.exit(1)\n'
    )
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "gate").write_text("import sys\n" + body)


# ---------------------------------------------------------------------------
# D — deviations, printed by `vibe gate` and `vibe status`
# ---------------------------------------------------------------------------

def test_gate_prints_d_scope_line(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="19", status="in_progress", build_line="vibe/only.py")
    write_gate_stub(root, outcome="pass")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "add gate stub"], cwd=root, check=True)

    (root / "surprise.py").write_text("oops\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    monkeypatch.chdir(root)

    cli.main(["gate", "--phase", "19"])
    out = capsys.readouterr().out

    assert "D-scope surprise.py" in out
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["active_deviations"] == ["surprise.py"]


def test_status_prints_d_scope_line_for_each_active_deviation(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="19", status="gated")
    state = json.loads((root / "docs" / "state.json").read_text())
    state["active_deviations"] = ["surprise.py", "another.py"]
    (root / "docs" / "state.json").write_text(json.dumps(state))
    monkeypatch.chdir(root)

    cli.main(["status"])
    out = capsys.readouterr().out

    assert "D-scope surprise.py" in out
    assert "D-scope another.py" in out


def test_status_prints_no_d_lines_when_no_deviations(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, phase="19", status="in_progress")
    monkeypatch.chdir(root)

    cli.main(["status"])
    out = capsys.readouterr().out

    assert "D-" not in out


# ---------------------------------------------------------------------------
# E — errors, from vibe.errors.format_traceback
# ---------------------------------------------------------------------------

def _raise_key_error():
    raise KeyError("missing")


def test_format_traceback_matches_e_grammar():
    try:
        _raise_key_error()
    except KeyError as e:
        line = format_traceback(e)
    assert re.match(r"^E:KeyError@.+:\d+ " + EM_DASH + r" .+$", line)


def test_format_traceback_is_deterministic_for_the_same_failure():
    def trigger():
        try:
            _raise_key_error()
        except KeyError as e:
            return format_traceback(e)

    assert trigger() == trigger()


def test_format_traceback_uses_deepest_frame_inside_the_vibe_package():
    from vibe import state as state_mod
    from vibe.errors import Misconfigured

    try:
        state_mod.load(Path("/does/not/exist/state.json"))
    except Misconfigured as e:
        line = format_traceback(e)

    assert line.startswith("E:Misconfigured@vibe/state.py:")
    assert "does not exist" in line


def test_cli_prints_e_line_instead_of_a_raw_traceback_for_missing_state(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)

    code = cli.main(["status"])
    err = capsys.readouterr().err

    assert code == 3
    assert re.match(r"^E:Misconfigured@vibe/state\.py:\d+ " + EM_DASH + r" .+does not exist", err)


def test_cli_e_line_is_the_same_across_repeated_failures(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    cli.main(["status"])
    first = capsys.readouterr().err
    cli.main(["status"])
    second = capsys.readouterr().err

    assert first == second
