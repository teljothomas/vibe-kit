"""Phase 16 tests exercise attribution/budget/route env adapters. Without this, a real
Claude Code session's own CLAUDECODE/CLAUDE_CODE_SESSION_ID/etc. would leak into every
test's baseline, making 'unmeasured'/'unknown' assertions flaky depending on who runs
the suite. Each test opts back into whichever vars it needs via monkeypatch.setenv."""
import pytest

_ATTRIBUTION_ENV_VARS = [
    "CLAUDECODE", "CLAUDE_CODE", "CLAUDE_MODEL", "CURSOR_TRACE_ID", "CURSOR_SESSION_ID",
    "AIDER_MODEL", "AIDER_CHAT_HISTORY_FILE", "GIT_AUTHOR_NAME",
    "VIBE_STAGE", "VIBE_TOKENS_SPENT", "CLAUDE_TRANSCRIPT_PATH", "CLAUDE_CODE_SESSION_ID",
]


@pytest.fixture(autouse=True)
def _clean_attribution_env(monkeypatch):
    for var in _ATTRIBUTION_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
