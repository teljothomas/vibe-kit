"""Approval contract: write/read docs/approvals/phase-NN.json, human-presence detection
(BUILD_PLAN.md §2.4)."""
import hashlib
import json
import os
import sys
from pathlib import Path

from .errors import GovernanceBlocked

SCHEMA = 1
APPROVALS_DIR = Path("docs/approvals")
CONFIRM_PHRASE = "I am human"

AGENT_ENV_EXACT = {"CLAUDECODE"}
AGENT_ENV_PREFIXES = ("CLAUDE_", "CURSOR_", "AIDER_", "REPL_")


def detect_agent_marker(environ):
    """The first env var name that looks like an agent/IDE marker, or None."""
    for key in environ:
        if key in AGENT_ENV_EXACT or key.startswith(AGENT_ENV_PREFIXES):
            return key
    return None


def require_human(i_am_human=False, environ=None, stdin=None, confirm=input):
    """Refuse (exit 2) unless a real human looks present at the keyboard. Best-effort: an
    agent marker or non-TTY stdin trips it, but nothing here is a guarantee — see README."""
    environ = os.environ if environ is None else environ
    stdin = sys.stdin if stdin is None else stdin
    marker = detect_agent_marker(environ)
    is_tty = bool(getattr(stdin, "isatty", lambda: False)())
    if marker is None and is_tty:
        return
    if not i_am_human:
        reason = f"agent marker {marker} is set" if marker else "stdin is not a TTY"
        raise GovernanceBlocked(
            f"refusing: {reason} (human-only command) — pass --i-am-human to override"
        )
    typed = confirm(f'Type "{CONFIRM_PHRASE}" to confirm you are human: ')
    if typed.strip() != CONFIRM_PHRASE:
        raise GovernanceBlocked("--i-am-human override requires the exact confirmation phrase")


def compute_evidence_sha256(phase):
    path = Path(f"docs/evidence/phase-{phase}.json")
    if not path.exists():
        raise GovernanceBlocked(f"no evidence for phase {phase} — run `vibe gate` first")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(*, phase, decision, reviewer, reason, at, head, evidence_sha256, mode,
          signature_ref=""):
    return {
        "schema": SCHEMA,
        "phase": phase,
        "decision": decision,
        "reviewer": reviewer,
        "reason": reason,
        "at": at,
        "head": head,
        "evidence_sha256": evidence_sha256,
        "mode": mode,
        "signature_ref": signature_ref,
    }


def write(approval, phase):
    APPROVALS_DIR.mkdir(parents=True, exist_ok=True)
    path = APPROVALS_DIR / f"phase-{phase}.json"
    path.write_text(json.dumps(approval, indent=2) + "\n")
    return path


def read(phase):
    path = APPROVALS_DIR / f"phase-{phase}.json"
    return json.loads(path.read_text())
