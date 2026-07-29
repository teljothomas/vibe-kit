"""Token budget resolution and spend reporting (Phase 16, invariant 13).

Budget comes from policy.yaml: per-phase override -> stage -> flat default.
Spend is resolved from a real, measurable source or not at all — never
estimated: a claude-code-transcript adapter (session JSONL usage records), a
VIBE_TOKENS_SPENT env adapter for other clients, otherwise source
"unmeasured" and spent None. The byte-proxy (context pack size) is always
computed and always labelled a proxy, independent of whether spend measured.

Phase 27 adds the feedback loop: tune() replays the evidence ledger through a PI
controller and writes docs/budget-state.json as a recommendation. It never writes
policy.yaml (invariant 2) and never changes what the gate enforces.
"""
import json
import os
import re
from pathlib import Path

PHASES_DIR = Path("docs/phases")
EVIDENCE_DIR = Path("docs/evidence")
CONTEXT_LOG_PATH = Path("docs/cache/context-log.jsonl")
BUDGET_STATE_PATH = Path("docs/budget-state.json")

TIERS = ("minimal", "standard", "full")
DEFAULT_KP = 0.5
DEFAULT_KI = 0.1

_SANITIZE_RE = re.compile(r"[:\\/ ]")
_EFFICIENCY_FILE_RE = re.compile(r"^phase-(\d{2})\.efficiency\.json$")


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


# ---------------------------------------------------------------------------
# Phase 27 — budget feedback loop (`vibe budget --tune`)
# ---------------------------------------------------------------------------

def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def samples(evidence_dir=None):
    """Per-phase (phase, budget, spent, basis) in phase order, from the efficiency sidecars.

    basis is "measured" when the sidecar recorded real spend, "proxy" when it did not and
    the byte proxy stands in (always labelled, never presented as a measurement). A phase
    with no recorded budget, or with neither measured spend nor a proxy, yields no sample
    at all rather than a zero — invariant 13: absence stays absent.
    """
    evidence_dir = EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    if not evidence_dir.is_dir():
        return []

    out = []
    for path in sorted(evidence_dir.iterdir()):
        m = _EFFICIENCY_FILE_RE.match(path.name)
        if not m:
            continue
        sidecar = _read_json(path)
        budget = (sidecar or {}).get("budget") or {}
        configured = budget.get("budget")
        if configured is None:
            continue  # no budget recorded → error is undefined, not zero
        spent, basis = budget.get("spent"), "measured"
        if spent is None:
            spent, basis = budget.get("proxy_bytes"), "proxy"
        if spent is None:
            continue  # unmeasured and no proxy → contributes nothing
        out.append((m.group(1), configured, spent, basis))
    return out


def _tier_anchor(context_log=None):
    """The tier of the most recent docs/cache/context-log.jsonl entry (P22), else standard."""
    context_log = CONTEXT_LOG_PATH if context_log is None else Path(context_log)
    if not context_log.exists():
        return "standard"
    tier = None
    for line in context_log.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("tier") in TIERS:
            tier = rec["tier"]
    return tier or "standard"


def _step_tier(anchor, recommended, base):
    """One step cheaper when the loop wants less budget, one richer when it wants more."""
    i = TIERS.index(anchor)
    if recommended is None or base is None or recommended == base:
        return anchor
    i += -1 if recommended < base else 1
    return TIERS[max(0, min(len(TIERS) - 1, i))]


def trajectory(policy, evidence_dir=None):
    """The PI recommendation after each phase, oldest first — a real controller's running
    output, not a single end-state. error = spent - budget (positive = overspend), so the
    proportional and integral terms are *subtracted*: sustained overspend walks the
    recommendation down. No derivative term (out of scope: noise, not signal).
    """
    eff = policy.get("efficiency") or {}
    kp = float(eff.get("kp", DEFAULT_KP))
    ki = float(eff.get("ki", DEFAULT_KI))

    rows = samples(evidence_dir)
    base = resolve_budget(policy)
    if base is None:
        base = (sum(r[1] for r in rows) / len(rows)) if rows else None
    if base is None:
        return [], None

    integral = 0.0
    points = []
    for _phase, budget, spent, _basis in rows:
        error = spent - budget
        integral += error
        points.append(int(round(base - (kp * error + ki * integral))))
    return points, int(round(base))


def _clamp(value, eff):
    """Clamp to policy.yaml's floor/ceiling. Returns (value, clamped_by|None)."""
    floor, ceiling = eff.get("floor"), eff.get("ceiling")
    if floor is not None and value < floor:
        return floor, "floor"
    if ceiling is not None and value > ceiling:
        return ceiling, "ceiling"
    return value, None


def tune(policy, evidence_dir=None, context_log=None, write=True):
    """Run the loop over the whole evidence ledger and write docs/budget-state.json.

    policy.yaml is never written (invariant 2) — this is a recommendation the human may
    adopt by hand. Enforcement stays exactly P16's governance efficiency.token_budget.
    """
    eff = policy.get("efficiency") or {}
    points, base = trajectory(policy, evidence_dir)
    rows = samples(evidence_dir)

    recommended, clamped_by = (points[-1] if points else base), None
    if recommended is not None:
        recommended, clamped_by = _clamp(recommended, eff)

    anchor = _tier_anchor(context_log)
    state = {
        "recommended_budget": recommended,
        "recommended_tier": _step_tier(anchor, recommended, base),
        "clamped_by": clamped_by,
    }

    if write:
        BUDGET_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        BUDGET_STATE_PATH.write_text(
            json.dumps(state, indent=2) + "\n", encoding="utf-8"
        )

    counts = {"measured": 0, "proxy": 0}
    for _p, _b, _s, basis in rows:
        counts[basis] += 1
    return state, counts


def read_state(path=None):
    """docs/budget-state.json, or None when `vibe budget --tune` has never run."""
    path = BUDGET_STATE_PATH if path is None else Path(path)
    return _read_json(path) if path.exists() else None


def trailer_value(phase=None, environ=None):
    """The `Vibe-Tokens:` trailer body: measured count, else `proxy:<bytes>`, else
    `unmeasured` — the same three-way spend resolution the rest of this module uses."""
    spent, _source = resolve_spend(environ=environ)
    if spent is not None:
        return str(spent)
    proxy = byte_proxy(phase) if phase is not None else None
    return f"proxy:{proxy}" if proxy is not None else "unmeasured"
