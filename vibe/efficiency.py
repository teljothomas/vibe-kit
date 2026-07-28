"""Ledger-wide efficiency metrics (Phase 17, the v2.1 release). Reads every evidence file
under docs/evidence/ plus docs/state.json's per-attempt log and reports each metric honestly
measured or "unmeasured" (invariant 13) -- no estimate dressed as a measurement. Contracts
in docs/contracts/ are byte-stable (invariant 6), so this reads the existing evidence.json /
evidence.efficiency.json sidecar files rather than adding fields to their schemas.
"""
import json
import re
from pathlib import Path

from . import state as state_mod
from .errors import Misconfigured

EVIDENCE_DIR = Path("docs/evidence")
_EVIDENCE_FILE_RE = re.compile(r"^phase-(\d{2})\.json$")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _phase_numbers():
    """Every phase with a docs/evidence/phase-NN.json file -- the ledger's own scope."""
    if not EVIDENCE_DIR.is_dir():
        return []
    numbers = (_EVIDENCE_FILE_RE.match(p.name) for p in EVIDENCE_DIR.iterdir())
    return sorted(m.group(1) for m in numbers if m)


def _load_state():
    try:
        return state_mod.load()
    except Misconfigured:
        return state_mod.new_state()


def _log_by_phase(state):
    by_phase = {}
    for entry in state.get("log", []):
        by_phase.setdefault(entry.get("phase"), []).append(entry)
    return by_phase


def _metric(value, unit, source, note=""):
    return {"value": value, "unit": unit, "source": source, "note": note}


def _tokens(phases, sidecars):
    per_phase = []
    measured = []
    for p in phases:
        budget = (sidecars.get(p) or {}).get("budget") or {}
        spent = budget.get("spent")
        source = budget.get("source", "unmeasured")
        per_phase.append({"phase": p, "spent": spent, "source": source})
        if spent is not None:
            measured.append(spent)
    total = sum(measured) if measured else None
    return per_phase, total, len(phases) - len(measured)


def _approved_phase_count(phases, log_by_phase):
    return sum(
        1 for p in phases if any(e.get("approved_by") for e in log_by_phase.get(p, []))
    )


def _gate_attempt_stats(log_by_phase):
    """(first_attempt_pass_rate, rework_rate, phases_considered) over phases that have at
    least one `vibe gate` invocation recorded in docs/state.json's log -- the only place
    per-attempt history survives (phase-NN.json/.log hold only the latest run)."""
    phases = sorted(log_by_phase)
    if not phases:
        return None, None, []
    first_pass = sum(
        1 for p in phases if log_by_phase[p][0].get("gate", "").startswith("PASS")
    )
    reworked = sum(1 for p in phases if len(log_by_phase[p]) > 1)
    n = len(phases)
    return first_pass / n, reworked / n, phases


def _compression_ratio(phases):
    """Mean (excerpt bytes / raw .log bytes) over phases with both. Caveat: scripts/gate
    itself only ever emits its own terse summary line, so the .log file is already short --
    this measures bytes on disk, not the real pytest-output-to-one-line compression."""
    ratios = []
    for p in phases:
        log_path = EVIDENCE_DIR / f"phase-{p}.log"
        ev = _read_json(EVIDENCE_DIR / f"phase-{p}.json")
        if not log_path.exists() or not ev:
            continue
        raw = log_path.read_bytes()
        line = (ev.get("gate") or {}).get("output_line", "")
        if not raw or not line:
            continue
        ratios.append(len(line.encode("utf-8")) / len(raw))
    return (sum(ratios) / len(ratios)) if ratios else None


def _route_adherence(sidecars):
    votes = [
        (sc.get("route") or {}).get("on_route") for sc in sidecars.values() if sc
    ]
    votes = [v for v in votes if v is not None]
    return (sum(1 for v in votes if v) / len(votes)) if votes else None


def _budget_overrun_count(sidecars):
    return sum(1 for sc in sidecars.values() if sc and (sc.get("budget") or {}).get("over_budget"))


def build_report():
    """{phases_considered, gate_log_phases_considered, metrics}. Every metric is either a
    real number computed from docs/evidence/**/*.json + docs/state.json, or None with
    source "unmeasured" and a note naming the missing data source -- never a guess."""
    phases = _phase_numbers()
    sidecars = {p: _read_json(EVIDENCE_DIR / f"phase-{p}.efficiency.json") for p in phases}
    state = _load_state()
    log_by_phase = _log_by_phase(state)

    _per_phase_tokens, total_tokens, unmeasured_count = _tokens(phases, sidecars)
    approved_count = _approved_phase_count(phases, log_by_phase)
    first_attempt_rate, rework_rate, gate_log_phases = _gate_attempt_stats(log_by_phase)
    compression = _compression_ratio(phases)
    route_adherence = _route_adherence(sidecars)
    overrun_count = _budget_overrun_count(sidecars)
    sidecar_count = sum(1 for sc in sidecars.values() if sc)

    metrics = {
        "tokens_total": _metric(
            total_tokens, "tokens",
            "measured" if total_tokens is not None else "unmeasured",
            f"{unmeasured_count}/{len(phases)} phase(s) have no efficiency sidecar or "
            "unmeasured spend" if phases else "no evidence files found",
        ),
        "tokens_per_approved_change": _metric(
            (total_tokens / approved_count) if total_tokens is not None and approved_count else None,
            "tokens/change",
            "measured" if total_tokens is not None and approved_count else "unmeasured",
            f"{approved_count} approved phase(s) recorded in docs/state.json log"
            if approved_count else "no phase in the log has a recorded approver",
        ),
        "gate_pass_rate_first_attempt": _metric(
            first_attempt_rate, "ratio",
            "measured" if first_attempt_rate is not None else "unmeasured",
            f"over {len(gate_log_phases)} phase(s) with a docs/state.json gate log"
            if gate_log_phases else "docs/state.json has no gate log entries",
        ),
        "rework_rate": _metric(
            rework_rate, "ratio",
            "measured" if rework_rate is not None else "unmeasured",
            f"over {len(gate_log_phases)} phase(s) with a docs/state.json gate log"
            if gate_log_phases else "docs/state.json has no gate log entries",
        ),
        "context_selection_ratio": _metric(
            None, "ratio", "unmeasured",
            "vibe/context.py overwrites its pack per invocation; no historical pack-size "
            "ledger exists",
        ),
        "cache_hit_rate": _metric(
            None, "ratio", "unmeasured",
            "vibe/cache.py exposes only a point-in-time fresh/stale snapshot, not a "
            "hit/miss counter",
        ),
        "evidence_compression_ratio": _metric(
            compression, "excerpt bytes / raw log bytes",
            "measured" if compression is not None else "unmeasured",
            "scripts/gate itself only ever emits one terse line, so this measures bytes "
            "on disk, not real pytest-output compression" if compression is not None
            else "no phase has both a .log file and a gate.output_line",
        ),
        "hook_block_rate": _metric(
            None, "ratio", "unmeasured",
            "vibe/githooks.py does not log blocked commits/pushes anywhere",
        ),
        "model_route_adherence": _metric(
            route_adherence, "ratio",
            "measured" if route_adherence is not None else "unmeasured",
            "" if route_adherence is not None else
            "no gate run recorded a stage (VIBE_STAGE) with both a configured and an "
            "attributed model",
        ),
        "budget_overrun_count": _metric(
            overrun_count, "count", "measured",
            f"over {sidecar_count} phase(s) with an efficiency sidecar" if sidecar_count
            else "no phase has an efficiency sidecar yet",
        ),
    }

    return {
        "phases_considered": phases,
        "gate_log_phases_considered": gate_log_phases,
        "metrics": metrics,
    }
