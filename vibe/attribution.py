"""Attribution: detect AI client and model from the environment (stdlib only).

Recognised signatures — env vars the known clients set by default:
  CLAUDECODE          → claude-code
  CLAUDE_MODEL        → model (paired with claude-code)
  CURSOR_TRACE_ID     → cursor
  CURSOR_SESSION_ID   → cursor
  AIDER_MODEL         → aider
  AIDER_CHAT_HISTORY_FILE → aider

Falls back to GIT_AUTHOR_NAME / GIT_AUTHOR_EMAIL when no AI client is detected.
Never guesses — returns {"client": "unknown"} if nothing matches.
"""
import os


# (env-var, client-name) — first match wins.
_CLIENT_SIGNATURES = [
    ("CLAUDECODE", "claude-code"),
    ("CLAUDE_CODE", "claude-code"),
    ("CURSOR_TRACE_ID", "cursor"),
    ("CURSOR_SESSION_ID", "cursor"),
    ("AIDER_MODEL", "aider"),
    ("AIDER_CHAT_HISTORY_FILE", "aider"),
]

# Checked in order; first non-empty value wins.
_MODEL_VARS = ["CLAUDE_MODEL", "AIDER_MODEL"]


def detect():
    """Return {"client": ..., "model": ...} from environment variables.

    * ``client`` is always present (``"unknown"`` when nothing matches).
    * ``model`` is present only when an env var supplies it.
    * ``git_author`` is present when GIT_AUTHOR_NAME is set and no AI client
      was recognised — it provides a human fallback, never a guess.
    """
    client = "unknown"
    for env_var, name in _CLIENT_SIGNATURES:
        if os.environ.get(env_var):
            client = name
            break

    model = None
    for var in _MODEL_VARS:
        val = os.environ.get(var)
        if val:
            model = val
            break

    result = {"client": client}
    if model:
        result["model"] = model

    # Human fallback — never promote to a client name.
    if client == "unknown":
        author = os.environ.get("GIT_AUTHOR_NAME")
        if author:
            result["git_author"] = author

    return result


def agent_string():
    """Single trailer-safe string: ``'client[/model]'``."""
    info = detect()
    s = info["client"]
    if "model" in info:
        s += "/" + info["model"]
    return s
