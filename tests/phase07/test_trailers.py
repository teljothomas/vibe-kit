"""Tests for trailer round-trips: write trailers via the hook's logic, parse back via gitutil."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from vibe import gitutil


# ---------------------------------------------------------------------------
# Fixture: a real git repo in tmp_path with one initial commit
# ---------------------------------------------------------------------------

@pytest.fixture()
def repo(tmp_path):
    """Create a minimal git repo and return its root path."""
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@test.com"],
                   cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"],
                   cwd=tmp_path, check=True, capture_output=True)
    # Initial commit so HEAD exists.
    (tmp_path / "init.txt").write_text("init")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial commit"],
                   cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


# ---------------------------------------------------------------------------
# Trailer round-trip tests
# ---------------------------------------------------------------------------

class TestTrailerRoundTrip:
    """A trailer written by git interpret-trailers must parse back identically
    via gitutil.trailers(sha)."""

    def _commit_with_trailers(self, repo, trailers):
        """Make a commit whose message carries the given trailers dict."""
        msg = "test commit\n"
        for key, value in trailers.items():
            msg = gitutil.add_trailer(msg, key, value, cwd=repo)
        # Write a dummy change so git commit succeeds.
        f = repo / "change.txt"
        f.write_text(f"change {len(trailers)}")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", msg],
                       cwd=repo, check=True, capture_output=True)
        return gitutil.head_sha(cwd=repo, short=False)

    def test_single_trailer(self, repo):
        sha = self._commit_with_trailers(repo, {"Phase": "07"})
        parsed = gitutil.trailers(sha, cwd=repo)
        assert parsed["Phase"] == "07"

    def test_all_four_trailers(self, repo):
        written = {
            "Phase": "07",
            "Gate": "PASS phase-07 1/1",
            "Agent": "claude-code/opus-4",
            "Approved-by": "alice@example.com",
        }
        sha = self._commit_with_trailers(repo, written)
        parsed = gitutil.trailers(sha, cwd=repo)
        for key, value in written.items():
            assert parsed[key] == value, f"Trailer {key!r} did not round-trip"

    def test_unknown_agent_stays_unknown(self, repo):
        """Unknown clients are labelled unknown, never invented."""
        sha = self._commit_with_trailers(repo, {"Agent": "unknown"})
        parsed = gitutil.trailers(sha, cwd=repo)
        assert parsed["Agent"] == "unknown"

    def test_trailer_with_special_chars(self, repo):
        """Gate values may contain dashes, dots, and spaces."""
        gate_val = "FAIL phase-07 -- expected 200, got 401"
        sha = self._commit_with_trailers(repo, {"Gate": gate_val})
        parsed = gitutil.trailers(sha, cwd=repo)
        assert parsed["Gate"] == gate_val


class TestAddTrailer:
    """Unit tests for gitutil.add_trailer without a full commit cycle."""

    def test_trailer_appears_in_output(self):
        result = gitutil.add_trailer("subject\n\nbody\n", "Phase", "07")
        assert "Phase: 07" in result

    def test_multiple_trailers(self):
        msg = "subject\n"
        msg = gitutil.add_trailer(msg, "Phase", "07")
        msg = gitutil.add_trailer(msg, "Agent", "cursor")
        assert "Phase: 07" in msg
        assert "Agent: cursor" in msg


# ---------------------------------------------------------------------------
# Hook logic (prepare-commit-msg template)
# ---------------------------------------------------------------------------

class TestHookTemplate:
    """Verify the hook template is syntactically valid Python."""

    def test_hook_compiles(self):
        hook = (Path(__file__).resolve().parent.parent.parent /
                "plugins" / "vibe-kit" / "templates" / "githooks" / "prepare-commit-msg")
        assert hook.exists(), f"Hook template not found at {hook}"
        source = hook.read_text()
        compile(source, str(hook), "exec")  # SyntaxError → test failure
