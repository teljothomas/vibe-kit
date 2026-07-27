"""Tests for vibe.attribution — environment-based client/model detection."""
import os
import pytest
from vibe import attribution


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clean_env(monkeypatch):
    """Remove all attribution-relevant env vars so tests are isolated."""
    for var, _ in attribution._CLIENT_SIGNATURES:
        monkeypatch.delenv(var, raising=False)
    for var in attribution._MODEL_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv("GIT_AUTHOR_NAME", raising=False)
    monkeypatch.delenv("GIT_AUTHOR_EMAIL", raising=False)


# ---------------------------------------------------------------------------
# detect()
# ---------------------------------------------------------------------------

class TestDetect:
    def test_unknown_when_nothing_set(self, monkeypatch):
        _clean_env(monkeypatch)
        result = attribution.detect()
        assert result["client"] == "unknown"
        assert "model" not in result

    def test_claude_code_detected(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CLAUDECODE", "1")
        result = attribution.detect()
        assert result["client"] == "claude-code"

    def test_claude_code_alt_env(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CLAUDE_CODE", "1")
        result = attribution.detect()
        assert result["client"] == "claude-code"

    def test_claude_model_captured(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CLAUDECODE", "1")
        monkeypatch.setenv("CLAUDE_MODEL", "opus-4")
        result = attribution.detect()
        assert result["client"] == "claude-code"
        assert result["model"] == "opus-4"

    def test_cursor_detected(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CURSOR_TRACE_ID", "abc-123")
        result = attribution.detect()
        assert result["client"] == "cursor"

    def test_cursor_session_detected(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CURSOR_SESSION_ID", "sess-456")
        result = attribution.detect()
        assert result["client"] == "cursor"

    def test_aider_detected(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("AIDER_MODEL", "gpt-4")
        result = attribution.detect()
        assert result["client"] == "aider"
        assert result["model"] == "gpt-4"

    def test_aider_chat_history(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("AIDER_CHAT_HISTORY_FILE", "/tmp/hist")
        result = attribution.detect()
        assert result["client"] == "aider"

    def test_first_match_wins(self, monkeypatch):
        """CLAUDECODE takes precedence over CURSOR_TRACE_ID."""
        _clean_env(monkeypatch)
        monkeypatch.setenv("CLAUDECODE", "1")
        monkeypatch.setenv("CURSOR_TRACE_ID", "abc")
        result = attribution.detect()
        assert result["client"] == "claude-code"

    def test_git_author_fallback(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("GIT_AUTHOR_NAME", "Alice")
        result = attribution.detect()
        assert result["client"] == "unknown"
        assert result["git_author"] == "Alice"

    def test_git_author_not_set_when_client_known(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CLAUDECODE", "1")
        monkeypatch.setenv("GIT_AUTHOR_NAME", "Alice")
        result = attribution.detect()
        assert result["client"] == "claude-code"
        assert "git_author" not in result

    def test_never_guesses(self, monkeypatch):
        """Unknown env vars must not produce a made-up client name."""
        _clean_env(monkeypatch)
        monkeypatch.setenv("SOME_RANDOM_AI_TOOL", "yes")
        result = attribution.detect()
        assert result["client"] == "unknown"


# ---------------------------------------------------------------------------
# agent_string()
# ---------------------------------------------------------------------------

class TestAgentString:
    def test_unknown_no_model(self, monkeypatch):
        _clean_env(monkeypatch)
        assert attribution.agent_string() == "unknown"

    def test_client_with_model(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CLAUDECODE", "1")
        monkeypatch.setenv("CLAUDE_MODEL", "opus-4")
        assert attribution.agent_string() == "claude-code/opus-4"

    def test_client_without_model(self, monkeypatch):
        _clean_env(monkeypatch)
        monkeypatch.setenv("CURSOR_TRACE_ID", "abc")
        assert attribution.agent_string() == "cursor"
