"""Tests for pre-push enforcement: refuses when phase status != approved."""
import json
import subprocess

import pytest

from vibe import githooks


@pytest.fixture
def governed_repo(tmp_path):
    subprocess.run(["git", "init", str(tmp_path)], capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True, check=True)

    docs = tmp_path / "docs"
    docs.mkdir()

    state = {
        "schema": 2, "phase": "08", "status": "in_progress",
        "log": [], "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))
    return tmp_path


class TestPrePush:
    def test_refuses_unapproved(self, governed_repo):
        ok, msg = githooks.pre_push_check(governed_repo)
        assert not ok
        assert "not approved" in msg
        assert "vibe approve 08" in msg

    def test_passes_approved(self, governed_repo):
        state = json.loads((governed_repo / "docs" / "state.json").read_text())
        state["status"] = "approved"
        (governed_repo / "docs" / "state.json").write_text(json.dumps(state))

        ok, msg = githooks.pre_push_check(governed_repo)
        assert ok
        assert msg is None

    def test_passes_not_started(self, governed_repo):
        """not_started is allowed (initial phase before any work)."""
        state = json.loads((governed_repo / "docs" / "state.json").read_text())
        state["status"] = "not_started"
        (governed_repo / "docs" / "state.json").write_text(json.dumps(state))

        ok, msg = githooks.pre_push_check(governed_repo)
        assert ok

    def test_refuses_gated(self, governed_repo):
        state = json.loads((governed_repo / "docs" / "state.json").read_text())
        state["status"] = "gated"
        (governed_repo / "docs" / "state.json").write_text(json.dumps(state))

        ok, msg = githooks.pre_push_check(governed_repo)
        assert not ok
        assert "gated" in msg
