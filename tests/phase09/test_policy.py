"""Tests for vibe/policy.py — hand-rolled YAML-subset parser (Phase 09)."""
import subprocess
import sys
import textwrap

import pytest


# ---------------------------------------------------------------------------
# Import the module under test
# ---------------------------------------------------------------------------
from vibe import policy as policy_mod


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_policy(tmp_path, content):
    p = tmp_path / "policy.yaml"
    p.write_text(textwrap.dedent(content))
    return str(p)


# ---------------------------------------------------------------------------
# Parsing: valid subsets
# ---------------------------------------------------------------------------

class TestParseValidSubsets:
    def test_empty_file(self, tmp_path):
        path = _write_policy(tmp_path, "")
        result = policy_mod.load(path)
        assert result["require_human"] == []
        assert result["banned_deps"] == []
        assert result["max_files_changed"] is None
        assert result["max_insertions"] is None
        assert result["token_budget"] == {}
        assert result["models"] == {}

    def test_missing_file_returns_defaults(self, tmp_path):
        result = policy_mod.load(str(tmp_path / "nonexistent.yaml"))
        assert result == dict(policy_mod.DEFAULT_POLICY)

    def test_scalars(self, tmp_path):
        path = _write_policy(tmp_path, """\
            max_files_changed: 10
            max_insertions: 500
        """)
        result = policy_mod.load(path)
        assert result["max_files_changed"] == 10
        assert result["max_insertions"] == 500

    def test_block_list(self, tmp_path):
        path = _write_policy(tmp_path, """\
            require_human:
              - "docs/governance.json"
              - "docs/policy.yaml"
            banned_deps:
              - pyyaml
        """)
        result = policy_mod.load(path)
        assert result["require_human"] == ["docs/governance.json", "docs/policy.yaml"]
        assert result["banned_deps"] == ["pyyaml"]

    def test_inline_list(self, tmp_path):
        path = _write_policy(tmp_path, """\
            require_human: ["docs/contracts/**", "docs/governance.json"]
        """)
        result = policy_mod.load(path)
        assert "docs/contracts/**" in result["require_human"]
        assert "docs/governance.json" in result["require_human"]

    def test_token_budget_mapping(self, tmp_path):
        path = _write_policy(tmp_path, """\
            token_budget:
              per_phase: 50000
              total: 500000
        """)
        result = policy_mod.load(path)
        assert result["token_budget"]["per_phase"] == 50000
        assert result["token_budget"]["total"] == 500000

    def test_models_mapping(self, tmp_path):
        path = _write_policy(tmp_path, """\
            models:
              allowed:
                - "gemini-2.5-pro"
                - "gemini-2.5-flash"
              default: "gemini-2.5-flash"
        """)
        result = policy_mod.load(path)
        assert result["models"]["allowed"] == ["gemini-2.5-pro", "gemini-2.5-flash"]
        assert result["models"]["default"] == "gemini-2.5-flash"

    def test_models_inline_allowed(self, tmp_path):
        path = _write_policy(tmp_path, """\
            models:
              allowed: [gemini-2.5-pro, gemini-2.5-flash]
              default: gemini-2.5-flash
        """)
        result = policy_mod.load(path)
        assert result["models"]["allowed"] == ["gemini-2.5-pro", "gemini-2.5-flash"]

    def test_comments_and_blank_lines(self, tmp_path):
        path = _write_policy(tmp_path, """\
            # This is a comment
            max_files_changed: 20

            # Another comment
            max_insertions: 1000
        """)
        result = policy_mod.load(path)
        assert result["max_files_changed"] == 20
        assert result["max_insertions"] == 1000

    def test_full_template_parses(self):
        """The shipped template must parse without error."""
        from pathlib import Path
        template = Path("plugins/vibe-kit/templates/policy.yaml")
        if template.exists():
            result = policy_mod.load(str(template))
            assert result["max_files_changed"] == 40
            assert result["max_insertions"] == 2000
            assert result["token_budget"]["per_phase"] == 50000
            assert result["models"]["default"] == "gemini-2.5-flash"


# ---------------------------------------------------------------------------
# Parsing: unknown constructs → exit 3 with line naming
# ---------------------------------------------------------------------------

class TestRejectUnknownConstructs:
    def test_unknown_top_level_key_exits_3(self, tmp_path):
        path = _write_policy(tmp_path, """\
            max_files_changed: 10
            some_unknown_key: value
        """)
        proc = subprocess.run(
            [sys.executable, "-c",
             f"from vibe.policy import load; load({path!r})"],
            capture_output=True, text=True,
        )
        assert proc.returncode == 3
        assert "some_unknown_key" in proc.stderr or "unsupported construct" in proc.stderr

    def test_unknown_key_names_line(self, tmp_path):
        path = _write_policy(tmp_path, """\
            max_files_changed: 10
            bad_key: oops
        """)
        proc = subprocess.run(
            [sys.executable, "-c",
             f"from vibe.policy import load; load({path!r})"],
            capture_output=True, text=True,
        )
        assert proc.returncode == 3
        # Line 2 should be named
        assert "2:" in proc.stderr

    def test_unknown_subkey_in_token_budget(self, tmp_path):
        path = _write_policy(tmp_path, """\
            token_budget:
              per_phase: 50000
              unknown_sub: 123
        """)
        proc = subprocess.run(
            [sys.executable, "-c",
             f"from vibe.policy import load; load({path!r})"],
            capture_output=True, text=True,
        )
        assert proc.returncode == 3
        assert "unknown_sub" in proc.stderr or "unsupported construct" in proc.stderr

    def test_unknown_subkey_in_models(self, tmp_path):
        path = _write_policy(tmp_path, """\
            models:
              allowed: [gpt-4]
              temperature: 0.5
        """)
        proc = subprocess.run(
            [sys.executable, "-c",
             f"from vibe.policy import load; load({path!r})"],
            capture_output=True, text=True,
        )
        assert proc.returncode == 3
        assert "temperature" in proc.stderr or "unsupported construct" in proc.stderr


# ---------------------------------------------------------------------------
# check_policy: require_human
# ---------------------------------------------------------------------------

class TestCheckPolicyRequireHuman:
    def test_matching_glob(self):
        policy = {**policy_mod.DEFAULT_POLICY, "require_human": ["docs/contracts/**"]}
        result = policy_mod.check_policy(policy, staged_files=["docs/contracts/cli.md"])
        assert "docs/contracts/cli.md" in result.requires_human

    def test_no_match(self):
        policy = {**policy_mod.DEFAULT_POLICY, "require_human": ["docs/contracts/**"]}
        result = policy_mod.check_policy(policy, staged_files=["vibe/cli.py"])
        assert result.requires_human == []

    def test_multiple_matches(self):
        policy = {**policy_mod.DEFAULT_POLICY, "require_human": ["docs/**"]}
        result = policy_mod.check_policy(
            policy, staged_files=["docs/governance.json", "docs/policy.yaml", "vibe/cli.py"]
        )
        assert len(result.requires_human) == 2

    def test_exact_match(self):
        policy = {**policy_mod.DEFAULT_POLICY, "require_human": ["docs/governance.json"]}
        result = policy_mod.check_policy(policy, staged_files=["docs/governance.json"])
        assert "docs/governance.json" in result.requires_human


# ---------------------------------------------------------------------------
# check_policy: max_files_changed / max_insertions
# ---------------------------------------------------------------------------

class TestCheckPolicyLimits:
    def test_max_files_changed_under(self):
        policy = {**policy_mod.DEFAULT_POLICY, "max_files_changed": 5}
        diff = {"files": ["a.py", "b.py"], "files_changed": 2, "insertions": 10}
        result = policy_mod.check_policy(policy, diff=diff)
        assert result.violations == []

    def test_max_files_changed_over(self):
        policy = {**policy_mod.DEFAULT_POLICY, "max_files_changed": 2}
        diff = {"files": ["a.py", "b.py", "c.py"], "files_changed": 3, "insertions": 10}
        result = policy_mod.check_policy(policy, diff=diff)
        assert any("max_files_changed" in v for v in result.violations)

    def test_max_insertions_under(self):
        policy = {**policy_mod.DEFAULT_POLICY, "max_insertions": 100}
        diff = {"files": [], "insertions": 50}
        result = policy_mod.check_policy(policy, diff=diff)
        assert result.violations == []

    def test_max_insertions_over(self):
        policy = {**policy_mod.DEFAULT_POLICY, "max_insertions": 100}
        diff = {"files": [], "insertions": 150}
        result = policy_mod.check_policy(policy, diff=diff)
        assert any("max_insertions" in v for v in result.violations)

    def test_no_limits_set(self):
        policy = dict(policy_mod.DEFAULT_POLICY)
        diff = {"files": ["a"] * 100, "files_changed": 100, "insertions": 99999}
        result = policy_mod.check_policy(policy, diff=diff)
        assert result.violations == []
