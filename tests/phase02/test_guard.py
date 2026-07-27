"""Fixture-driven hook-payload tests for plugins/vibe-kit/scripts/guard.py
(BUILD_PLAN.md Phase 02). Each test sends one hook payload on stdin and asserts the
exit code, mirroring exactly how Claude Code invokes the guard.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[2] / "plugins" / "vibe-kit" / "scripts" / "guard.py"

ALLOW = 0
BLOCK = 2


def make_repo(tmp_path, *, phase="02", read_line=None, risks_line=None,
              governance=None, status="in_progress"):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "state.json").write_text(json.dumps({"phase": phase, "status": status}))
    phases_dir = docs / "phases"
    phases_dir.mkdir()
    lines = [f"# Phase {phase} — guard hardening"]
    if read_line is not None:
        lines.append(f"Read: {read_line}")
    if risks_line is not None:
        lines.append(f"Risks: {risks_line}")
    (phases_dir / f"phase-{phase}.md").write_text("\n".join(lines) + "\n")
    if governance is not None:
        (docs / "governance.json").write_text(json.dumps(governance))
    return tmp_path


def run_guard(root, payload, env=None):
    payload = {"cwd": str(root), **payload}
    run_env = dict(os.environ)
    run_env.pop("CLAUDE_PROJECT_DIR", None)
    run_env.pop("VIBE_GUARD", None)
    if env:
        run_env.update(env)
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=run_env,
    )


# --- read-scope (v1, must stay byte-identical) -----------------------------------

def test_read_allowed_on_read_line(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "docs/contracts/governance.schema.json"},
    })
    assert result.returncode == ALLOW


def test_read_blocked_outside_scope(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "vibe/state.py"},
    })
    assert result.returncode == BLOCK
    assert "not on this phase's Read: line" in result.stderr


def test_read_always_allowed_even_off_read_line(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "docs/state.json"},
    })
    assert result.returncode == ALLOW


def test_glob_blocked_outside_scope(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Glob",
        "tool_input": {"path": "vibe/**/*.py"},
    })
    assert result.returncode == BLOCK


def test_grep_blocked_outside_scope(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Grep",
        "tool_input": {"path": "vibe/state.py"},
    })
    assert result.returncode == BLOCK


def test_subagent_exempt_from_read_scope(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "vibe/state.py"},
        "subagent_type": "explorer",
    })
    assert result.returncode == ALLOW


def test_vibe_guard_off_env_exempts_read_scope(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "vibe/state.py"},
    }, env={"VIBE_GUARD": "off"})
    assert result.returncode == ALLOW


def test_non_vibe_repo_noop_for_read(tmp_path):
    result = run_guard(tmp_path, {
        "tool_name": "Read",
        "tool_input": {"file_path": "anything.py"},
    })
    assert result.returncode == ALLOW


def test_bash_explorer_blocked_outside_scope(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Bash",
        "tool_input": {"command": "cat vibe/state.py"},
    })
    assert result.returncode == BLOCK
    assert "reaches outside the phase's Read: line" in result.stderr


def test_bash_explorer_allowed_on_read_line(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Bash",
        "tool_input": {"command": "cat docs/contracts/governance.schema.json"},
    })
    assert result.returncode == ALLOW


def test_bash_explorer_no_target_blocked(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Bash",
        "tool_input": {"command": "wc -l"},
    })
    assert result.returncode == BLOCK
    assert "repo exploration" in result.stderr


def test_bash_non_explorer_command_unrestricted(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Bash",
        "tool_input": {"command": "python -m pytest tests/phase02 -q"},
    })
    assert result.returncode == ALLOW


def test_risks_line_permits_extra_read(tmp_path):
    root = make_repo(
        tmp_path,
        read_line="docs/contracts/governance.schema.json",
        risks_line="vibe/governance.py",
    )
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "vibe/governance.py"},
    })
    assert result.returncode == ALLOW


def test_risks_line_absent_changes_nothing(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Read",
        "tool_input": {"file_path": "vibe/governance.py"},
    })
    assert result.returncode == BLOCK


# --- governance protection (v2, new) ----------------------------------------------

@pytest.mark.parametrize("tool,field,path", [
    ("Write", "file_path", "docs/governance.json"),
    ("Edit", "file_path", "docs/policy.yaml"),
    ("NotebookEdit", "notebook_path", "docs/evidence/phase-02.json"),
    ("Write", "file_path", "docs/contracts/state.schema.json"),
    ("Write", "file_path", "docs/approvals/phase-02.json"),
])
def test_governance_write_blocked_on_default_protected_paths(tmp_path, tool, field, path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {"tool_name": tool, "tool_input": {field: path}})
    assert result.returncode == BLOCK
    assert "protected_paths" in result.stderr


def test_write_allowed_on_non_protected_path(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Write",
        "tool_input": {"file_path": "vibe/foo.py"},
    })
    assert result.returncode == ALLOW


def test_write_blocked_uses_governance_json_custom_protected_paths(tmp_path):
    root = make_repo(
        tmp_path,
        read_line="docs/contracts/governance.schema.json",
        governance={"schema": 1, "protected_paths": ["secrets/**"]},
    )
    result = run_guard(root, {
        "tool_name": "Write",
        "tool_input": {"file_path": "secrets/token.txt"},
    })
    assert result.returncode == BLOCK


def test_custom_protected_paths_replaces_not_merges_defaults(tmp_path):
    """protected_paths in docs/governance.json replaces the default list, matching
    vibe/governance.py's dict.update() merge semantics — not additive."""
    root = make_repo(
        tmp_path,
        read_line="docs/contracts/governance.schema.json",
        governance={"schema": 1, "protected_paths": ["secrets/**"]},
    )
    result = run_guard(root, {
        "tool_name": "Write",
        "tool_input": {"file_path": "docs/governance.json"},
    })
    assert result.returncode == ALLOW


def test_subagent_does_not_exempt_protected_write(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Write",
        "tool_input": {"file_path": "docs/governance.json"},
        "subagent_type": "explorer",
    })
    assert result.returncode == BLOCK


def test_risks_line_does_not_exempt_protected_write(tmp_path):
    root = make_repo(
        tmp_path,
        read_line="docs/contracts/governance.schema.json",
        risks_line="docs/governance.json",
    )
    result = run_guard(root, {
        "tool_name": "Write",
        "tool_input": {"file_path": "docs/governance.json"},
    })
    assert result.returncode == BLOCK


def test_non_vibe_repo_noop_for_protected_write(tmp_path):
    result = run_guard(tmp_path, {
        "tool_name": "Write",
        "tool_input": {"file_path": "docs/governance.json"},
    })
    assert result.returncode == ALLOW


@pytest.mark.parametrize("command", [
    "vibe approve 02",
    "vibe reject 02 --reason 'no'",
    "vibe hooks uninstall",
    "echo hi && vibe approve 02",
    "python -m vibe approve 02 --as me",
    "VIBE approve 02",
    "Vibe.exe APPROVE 02",
    "VIBE HOOKS UNINSTALL",
])
def test_bash_blocks_governance_bypass_commands(tmp_path, command):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {"tool_name": "Bash", "tool_input": {"command": command}})
    assert result.returncode == BLOCK
    assert "human-only" in result.stderr


@pytest.mark.parametrize("command", [
    "vibe status",
    "vibe gate --phase 02",
    "vibe hooks install",
])
def test_bash_allows_non_bypass_vibe_commands(tmp_path, command):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {"tool_name": "Bash", "tool_input": {"command": command}})
    assert result.returncode == ALLOW


def test_bash_governance_bypass_not_exempt_for_subagent(tmp_path):
    root = make_repo(tmp_path, read_line="docs/contracts/governance.schema.json")
    result = run_guard(root, {
        "tool_name": "Bash",
        "tool_input": {"command": "vibe approve 02"},
        "subagent_type": "explorer",
    })
    assert result.returncode == BLOCK


def test_non_vibe_repo_noop_for_governance_bypass_command(tmp_path):
    result = run_guard(tmp_path, {
        "tool_name": "Bash",
        "tool_input": {"command": "vibe approve 02"},
    })
    assert result.returncode == ALLOW
