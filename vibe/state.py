"""State v2 — load/save/migrate, transition validation, log append (BUILD_PLAN.md §2.1)."""
import json
from pathlib import Path

from .errors import GovernanceBlocked, Misconfigured

SCHEMA = 2
DEFAULT_PATH = Path("docs/state.json")

STATUSES = ("not_started", "in_progress", "gated", "approved", "rejected")

# not_started -> in_progress -> gated -> approved -> (next phase) not_started
#                                   \-> rejected -> in_progress
# "approved" has no exit here: moving to the next phase is advance_phase(), not transition().
TRANSITIONS = {
    "not_started": {"in_progress"},
    "in_progress": {"gated"},
    "gated": {"approved", "rejected"},
    "rejected": {"in_progress"},
    "approved": set(),
}

LOG_ENTRY_FIELDS = (
    "phase", "gate", "deviations", "commit", "evidence",
    "approved_by", "approved_at", "signature",
)

# Kept separate from "log" (LOG_ENTRY_FIELDS): cmd_status and efficiency.py both read
# state["log"][-1]/each entry expecting the gate-log shape, so a rollback record — a
# different shape entirely — gets its own list rather than an incompatible entry appended
# to "log" (Phase 24).
ROLLBACK_ENTRY_FIELDS = ("event", "ref", "ts")


def new_state(phase="00"):
    return {
        "schema": SCHEMA,
        "phase": phase,
        "status": "not_started",
        "log": [],
        "active_deviations": [],
        "resolved_deviations": [],
        "rollbacks": [],
        "next": "",
    }


def load(path=DEFAULT_PATH):
    path = Path(path)
    if not path.exists():
        raise Misconfigured(f"{path} does not exist — run `vibe init`.")
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise Misconfigured(f"{path} is not valid JSON: {e}")
    if "schema" not in raw:
        raw = _migrate_v1(raw, path)
    if raw.get("schema") != SCHEMA:
        raise Misconfigured(f"{path} has unsupported schema {raw.get('schema')!r}")
    if raw.get("status") not in STATUSES:
        raise Misconfigured(f"{path} has unknown status {raw.get('status')!r}")
    return raw


def _migrate_v1(raw, path):
    """A file without "schema" is v1: back it up, then fill in v2 fields without loss."""
    backup = path.parent / (path.name + ".v1.bak")
    backup.write_text(json.dumps(raw, indent=2) + "\n")
    migrated = dict(raw)
    migrated["schema"] = SCHEMA
    migrated.setdefault("phase", "00")
    migrated.setdefault("status", "not_started")
    migrated.setdefault("log", [])
    migrated.setdefault("active_deviations", [])
    migrated.setdefault("resolved_deviations", [])
    migrated.setdefault("next", "")
    save(migrated, path)
    return migrated


def save(state, path=DEFAULT_PATH):
    Path(path).write_text(json.dumps(state, indent=2) + "\n")


def transition(state, new_status):
    current = state["status"]
    allowed = TRANSITIONS.get(current, set())
    if new_status not in allowed:
        raise GovernanceBlocked(
            f"illegal transition {current!r} -> {new_status!r} for phase {state.get('phase')!r}"
        )
    state["status"] = new_status
    return state


def advance_phase(state, next_phase, next_note=""):
    """The one legal exit from "approved": bump the phase and reset to not_started."""
    if state["status"] != "approved":
        raise GovernanceBlocked(
            f"cannot advance to phase {next_phase!r}: "
            f"phase {state.get('phase')!r} is {state['status']!r}, not 'approved'"
        )
    state["phase"] = next_phase
    state["status"] = "not_started"
    state["next"] = next_note
    return state


def append_log(state, entry):
    missing = set(LOG_ENTRY_FIELDS) - entry.keys()
    if missing:
        raise Misconfigured(f"log entry missing fields: {sorted(missing)}")
    state["log"].append(entry)
    return state


def append_rollback(state, entry):
    missing = set(ROLLBACK_ENTRY_FIELDS) - entry.keys()
    if missing:
        raise Misconfigured(f"rollback entry missing fields: {sorted(missing)}")
    state.setdefault("rollbacks", []).append(entry)
    return state
