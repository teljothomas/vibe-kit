"""Integration tests — policy + secrets enforced in pre-commit and gate (Phase 09)."""
import json
import textwrap
from pathlib import Path
from unittest import mock

import pytest

from vibe import githooks as githooks_mod
from vibe import policy as policy_mod
from vibe import secrets as secrets_mod


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _setup_repo(tmp_path, *, policy_text="", governance=None, state=None, staged=None):
    """Create a minimal repo layout in tmp_path."""
    docs = tmp_path / "docs"
    docs.mkdir()
    phases = docs / "phases"
    phases.mkdir()

    # state.json
    st = state or {"schema": 2, "phase": "09", "status": "in_progress",
                    "log": [], "active_deviations": [], "resolved_deviations": []}
    (docs / "state.json").write_text(json.dumps(st))

    # governance.json (optional)
    if governance:
        (docs / "governance.json").write_text(json.dumps(governance))

    # policy.yaml
    if policy_text:
        (docs / "policy.yaml").write_text(textwrap.dedent(policy_text))

    # .git/hooks dir (for _hooks_dir)
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "hooks").mkdir()

    return tmp_path


# ---------------------------------------------------------------------------
# Pre-commit: require_human forces approval even with human_gate=off
# ---------------------------------------------------------------------------

class TestPreCommitRequireHuman:
    def test_require_human_blocks_without_approval(self, tmp_path):
        """Accept criterion: touching a require_human path forces approval
        even when the switch is off."""
        repo = _setup_repo(
            tmp_path,
            policy_text="""\
                require_human:
                  - "docs/governance.json"
            """,
            governance={"schema": 1, "human_gate": "off", "attribution": True,
                        "secret_scan": True, "policy_file": "docs/policy.yaml",
                        "signers_file": ".vibe/allowed_signers",
                        "protected_paths": []},
        )

        with mock.patch.object(githooks_mod, "_staged_files",
                               return_value=["docs/governance.json"]):
            ok, msg = githooks_mod.pre_commit_check(str(repo))

        assert not ok
        assert "require_human" in msg

    def test_require_human_passes_with_approval(self, tmp_path):
        """When an approval file exists, require_human should not block."""
        repo = _setup_repo(
            tmp_path,
            policy_text="""\
                require_human:
                  - "docs/governance.json"
            """,
            governance={"schema": 1, "human_gate": "off", "attribution": True,
                        "secret_scan": True, "policy_file": "docs/policy.yaml",
                        "signers_file": ".vibe/allowed_signers",
                        "protected_paths": []},
        )
        # Create approval file
        approvals = repo / "docs" / "approvals"
        approvals.mkdir()
        (approvals / "phase-09.json").write_text("{}")

        with mock.patch.object(githooks_mod, "_staged_files",
                               return_value=["docs/governance.json"]):
            ok, msg = githooks_mod.pre_commit_check(str(repo))

        assert ok

    def test_no_require_human_match_passes(self, tmp_path):
        """Files not matching require_human globs should pass."""
        repo = _setup_repo(
            tmp_path,
            policy_text="""\
                require_human:
                  - "docs/governance.json"
            """,
            governance={"schema": 1, "human_gate": "off", "attribution": True,
                        "secret_scan": True, "policy_file": "docs/policy.yaml",
                        "signers_file": ".vibe/allowed_signers",
                        "protected_paths": []},
        )

        with mock.patch.object(githooks_mod, "_staged_files",
                               return_value=["vibe/cli.py"]):
            with mock.patch.object(secrets_mod, "scan",
                                   return_value=secrets_mod.ScanResult(True, 0, [])):
                ok, msg = githooks_mod.pre_commit_check(str(repo))

        assert ok


# ---------------------------------------------------------------------------
# Pre-commit: secret findings block commit
# ---------------------------------------------------------------------------

class TestPreCommitSecrets:
    def test_secret_blocks_commit(self, tmp_path):
        repo = _setup_repo(
            tmp_path,
            governance={"schema": 1, "human_gate": "off", "attribution": True,
                        "secret_scan": True, "policy_file": "docs/policy.yaml",
                        "signers_file": ".vibe/allowed_signers",
                        "protected_paths": []},
        )

        # Write a file with a secret
        secret_file = repo / "secret.py"
        secret_file.write_text('AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n')

        with mock.patch.object(githooks_mod, "_staged_files",
                               return_value=["secret.py"]):
            ok, msg = githooks_mod.pre_commit_check(str(repo))

        assert not ok
        assert "secret" in msg.lower()

    def test_clean_files_pass(self, tmp_path):
        repo = _setup_repo(
            tmp_path,
            governance={"schema": 1, "human_gate": "off", "attribution": True,
                        "secret_scan": True, "policy_file": "docs/policy.yaml",
                        "signers_file": ".vibe/allowed_signers",
                        "protected_paths": []},
        )

        clean_file = repo / "clean.py"
        clean_file.write_text('x = 42\n')

        with mock.patch.object(githooks_mod, "_staged_files",
                               return_value=["clean.py"]):
            ok, msg = githooks_mod.pre_commit_check(str(repo))

        assert ok


# ---------------------------------------------------------------------------
# Policy: check_policy integration
# ---------------------------------------------------------------------------

class TestCheckPolicyIntegration:
    def test_violations_surfaced(self):
        policy = {**policy_mod.DEFAULT_POLICY, "max_files_changed": 2}
        diff = {"files": ["a.py", "b.py", "c.py"], "files_changed": 3, "insertions": 0}
        result = policy_mod.check_policy(policy, diff=diff)
        assert len(result.violations) == 1
        assert "max_files_changed" in result.violations[0]

    def test_no_violations(self):
        policy = {**policy_mod.DEFAULT_POLICY, "max_files_changed": 10, "max_insertions": 1000}
        diff = {"files": ["a.py"], "files_changed": 1, "insertions": 50}
        result = policy_mod.check_policy(policy, diff=diff)
        assert result.violations == []
