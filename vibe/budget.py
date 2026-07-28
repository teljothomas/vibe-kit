"""Token budget resolution and spend reporting (Phase 16, invariant 13).

Budget comes from policy.yaml: per-phase override -> stage -> flat default.
Spend is resolved from a real, measurable source or not at all — never
estimated: a claude-code-transcript adapter (session JSONL usage records), a
VIBE_TOKENS_SPENT env adapter for other clients, otherwise source
"unmeasured" and spent None. The byte-proxy (context pack size) is always
computed and always labelled a proxy, independent of whether spend measured.
"""
import json
import os
import re
from pathlib import Path

PHASES_DIR = Path("docs/phases")

_SANITIZE_RE = re.compile(r"[:\\/ ]")


def resolve_budget(policy, phase=None, stage=None):
    """Per-phase override -> stage -> flat default (token_budget.per_phase).

    Returns an int, or None when nothing is configured for this phase/stage —
    absence is legal, never guessed.
    """
    token_budget = policy.get("token_budget") or {}
    by_phase = token_budget.get("by_phase") or {}
    if phase is not None:
        for key, value in by_phase.items():
            if str(key) == str(phase):
                return value
    by_stage = token_budget.get("by_stage") or {}
    if stage is not None and stage in by_stage:
        return by_stage[stage]
    return token_budget.get("per_phase")


def _sanitize_cwd(cwd):
    return _SANITIZE_RE.sub("-", cwd)


def discover_transcript(environ=None, home=None, cwd=None):
    """Locate the current Claude Code session's transcript JSONL, if any.

    CLAUDE_TRANSCRIPT_PATH is an explicit override (also how tests point at a
    synthetic transcript). Otherwise, Claude Code's own session-id env var
    plus its known `~/.claude/projects/<sanitized-cwd>/<session-id>.jsonl`
    layout. Returns None — never a guess — when the path isn't discoverable.
    """
    environ = os.environ if environ is None else environ

    override = environ.get("CLAUDE_TRANSCRIPT_PATH")
    if override:
        p = Path(override)
        return p if p.exists() else None

    session_id = environ.get("CLAUDE_CODE_SESSION_ID")
    if not session_id:
        return None

    home = Path(home) if home else Path.home()
    cwd = str(cwd) if cwd else str(Path.cwd())
    candidate = home / ".claude" / "projects" / _sanitize_cwd(cwd) / f"{session_id}.jsonl"
    return candidate if candidate.exists() else None


def _sum_transcript_usage(path):
    """Sum usage token fields across a session JSONL. None if no usage record found."""
    total = 0
    found = False
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            message = rec.get("message")
            usage = message.get("usage") if isinstance(message, dict) else rec.get("usage")
            if not usage:
                continue
            found = True
            total += usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
            total += usage.get("cache_creation_input_tokens", 0)
            total += usage.get("cache_read_input_tokens", 0)
    return total if found else None


def resolve_spend(environ=None):
    """Resolve measured spend: transcript adapter -> env adapter -> unmeasured.

    Returns (spent: int|None, source: str) — source is always one of
    "claude-code-transcript", "env", "unmeasured" (invariant 13: null +
    "unmeasured", never an estimate dressed as a measurement).
    """
    environ = os.environ if environ is None else environ

    transcript = discover_transcript(environ=environ)
    if transcript is not None:
        total = _sum_transcript_usage(transcript)
        if total is not None:
            return total, "claude-code-transcript"

    env_value = environ.get("VIBE_TOKENS_SPENT")
    if env_value:
        try:
            return int(env_value), "env"
        except ValueError:
            pass

    return None, "unmeasured"


def byte_proxy(phase):
    """Byte size of this phase's generated context pack — always a proxy, never a measurement."""
    pack_path = PHASES_DIR / f"phase-{phase}.context.md"
    if pack_path.exists():
        return pack_path.stat().st_size
    return None


def report(policy, *, phase=None, stage=None, environ=None, override_spent=None):
    """Full budget report: budget, spent, remaining, source, over_budget, proxy_bytes."""
    budget = resolve_budget(policy, phase=phase, stage=stage)
    if override_spent is not None:
        spent, source = override_spent, "set"
    else:
        spent, source = resolve_spend(environ=environ)
    remaining = budget - spent if (budget is not None and spent is not None) else None
    over_budget = bool(budget is not None and spent is not None and spent > budget)
    return {
        "phase": phase,
        "stage": stage,
        "budget": budget,
        "spent": spent,
        "remaining": remaining,
        "source": source,
        "over_budget": over_budget,
        "proxy_bytes": byte_proxy(phase) if phase is not None else None,
    }
