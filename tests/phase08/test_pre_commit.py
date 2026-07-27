"""Tests for pre-commit enforcement: amendments, protected paths, missing approval."""
import json
import subprocess
from pathlib import Path

import pytest

from vibe import githooks


@pytest.fixture
def governed_repo(tmp_path):
    """A git repo with docs/state.json and docs/governance.json set up for testing."""
    subprocess.run(["git", "init", str(tmp_path)], capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True, check=True)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "phases").mkdir()

    state = {
        "schema": 2, "phase": "08", "status": "in_progress",
        "log": [], "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))

    governance = {
        "schema": 1, "human_gate": "off", "attribution": True,
        "secret_scan": True, "protected_paths": ["docs/governance.json", "docs/policy.yaml"],
    }
    (docs / "governance.json").write_text(json.dumps(governance))

    # Initial commit so git diff --cached works
    (tmp_path / "README.md").write_text("init")
    subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True, check=True)

    return tmp_path


class TestPendingAmendment:
    def test_refuses_with_amendment(self, governed_repo):
        amend = governed_repo / "docs" / "phases" / "phase-08-amend.md"
        amend.write_text("amendment")

        ok, msg = githooks.pre_commit_check(governed_repo)
        assert not ok
        assert "pending amendment" in msg
        assert "vibe gate --phase 08" in msg

    def test_passes_without_amendment(self, governed_repo):
        ok, msg = githooks.pre_commit_check(governed_repo)
        assert ok
        assert msg is None


class TestProtectedPaths:
    def test_refuses_protected_path_signed_mode(self, governed_repo):
        # Switch to signed mode
        gov = json.loads((governed_repo / "docs" / "governance.json").read_text())
        gov["human_gate"] = "signed"
        (governed_repo / "docs" / "governance.json").write_text(json.dumps(gov))

        # Stage a protected file
        (governed_repo / "docs" / "policy.yaml").write_text("new policy")
        subprocess.run(["git", "add", "docs/policy.yaml"], cwd=governed_repo,
                        capture_output=True, check=True)

        ok, msg = githooks.pre_commit_check(governed_repo)
        assert not ok
        assert "protected path" in msg
        assert "--sign" in msg


class TestMissingApproval:
    def test_refuses_unapproved_on_mode(self, governed_repo):
        gov = json.loads((governed_repo / "docs" / "governance.json").read_text())
        gov["human_gate"] = "on"
        (governed_repo / "docs" / "governance.json").write_text(json.dumps(gov))

        ok, msg = githooks.pre_commit_check(governed_repo)
        assert not ok
        assert "not approved" in msg
        assert "vibe approve 08" in msg

    def test_passes_when_approved(self, governed_repo):
        gov = json.loads((governed_repo / "docs" / "governance.json").read_text())
        gov["human_gate"] = "on"
        (governed_repo / "docs" / "governance.json").write_text(json.dumps(gov))

        state = json.loads((governed_repo / "docs" / "state.json").read_text())
        state["status"] = "approved"
        (governed_repo / "docs" / "state.json").write_text(json.dumps(state))

        ok, msg = githooks.pre_commit_check(governed_repo)
        assert ok

    def test_passes_gate_off(self, governed_repo):
        """human_gate=off never blocks on approval."""
        ok, msg = githooks.pre_commit_check(governed_repo)
        assert ok
