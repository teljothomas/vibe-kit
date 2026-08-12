"""Token budget resolution and spend reporting (Phase 16, invariant 13).

Budget comes from policy.yaml: per-phase override -> stage -> flat default.
Spend is resolved from a real, measurable source or not at all — never
estimated: a claude-code-transcript adapter (session JSONL usage records), a
VIBE_TOKENS_SPENT env adapter for other clients, otherwise source
"unmeasured" and spent None. The byte-proxy (context pack size) is always
computed and always labelled a proxy, independent of whether spend measured.

Transcript spend is reported in *cost-equivalent* tokens: the four usage counters
weighted by COST_WEIGHTS rather than summed flat, because output, cache-write and
cache-read tokens do not cost the same as input tokens. `report()` carries both the
unit and the naive raw sum so the two meters are never mistaken for each other.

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

# Anthropic cost weights, normalized so a base input token = 1.0. Summing the four
# usage counters at equal weight is not a cost meter: an output token costs 5x an
# input token and a cache-read token costs a tenth of one, so a raw sum overstates
# cache-heavy sessions by several times. The weighted sum is reported in
# "cost-equivalent tokens" — one unit is one base input token's worth of spend —
# which is the unit token_budget is meant to be compared against.
#
# Ratios are stable across the current model line; only the base rate moves:
#   Opus   input $15/M  output $75/M  cache write $18.75/M  cache read $1.50/M
#   Sonnet input  $3/M  output $15/M  cache write  $3.75/M  cache read $0.30/M
COST_WEIGHTS = {
    "input_tokens": 1.0,
    "output_tokens": 5.0,
    "cache_creation_input_tokens": 1.25,
    "cache_read_input_tokens": 0.1,
}
COST_EQUIVALENT = "cost-equivalent-tokens"
RAW = "raw-tokens"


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


def transcript_usage(path):
    """Per-field usage totals for a session JSONL, plus both meters.

    Returns a dict with the four raw counters, `raw_total` (their naive sum, kept
    only so the two meters can be compared), and `cost_equivalent` (the
    COST_WEIGHTS-weighted sum, which is what spend actually is). None when the
    transcript holds no usage record at all.
    """
    counts = dict.fromkeys(COST_WEIGHTS, 0)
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
            for field in counts:
                counts[field] += usage.get(field, 0) or 0
    if not found:
        return None
    counts["raw_total"] = sum(counts[f] for f in COST_WEIGHTS)
    counts["cost_equivalent"] = int(
        round(sum(counts[f] * w for f, w in COST_WEIGHTS.items()))
    )
    return counts


def _sum_transcript_usage(path):
    """Cost-equivalent spend for a session JSONL. None if no usage record found."""
    usage = transcript_usage(path)
    return usage["cost_equivalent"] if usage is not None else None


def spend_detail(environ=None):
    """Resolve measured spend: transcript adapter -> env adapter -> unmeasured.

    Returns (spent, source, unit, raw_total). The transcript adapter reports
    cost-equivalent tokens and carries the naive raw sum alongside it so the two
    meters are never confused. The env adapter reports whatever integer the caller
    supplied, so its unit is raw tokens and its raw_total is None — vibe does not
    know the mix behind an externally supplied number and will not invent one.
    """
    environ = os.environ if environ is None else environ

    transcript = discover_transcript(environ=environ)
    if transcript is not None:
        usage = transcript_usage(transcript)
        if usage is not None:
            return (
                usage["cost_equivalent"],
                "claude-code-transcript",
                COST_EQUIVALENT,
                usage["raw_total"],
            )

    env_value = environ.get("VIBE_TOKENS_SPENT")
    if env_value:
        try:
            return int(env_value), "env", RAW, None
        except ValueError:
            pass

    return None, "unmeasured", None, None


def resolve_spend(environ=None):
    """(spent: int|None, source: str) — source is always one of
    "claude-code-transcript", "env", "unmeasured" (invariant 13: null +
    "unmeasured", never an estimate dressed as a measurement)."""
    spent, source, _unit, _raw = spend_detail(environ=environ)
    return spent, source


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
        spent, source, unit, raw_total = override_spent, "set", RAW, None
    else:
        spent, source, unit, raw_total = spend_detail(environ=environ)
    remaining = budget - spent if (budget is not None and spent is not None) else None
    over_budget = bool(budget is not None and spent is not None and spent > budget)
    return {
        "phase": phase,
        "stage": stage,
        "budget": budget,
        "spent": spent,
        "unit": unit,
        "raw_tokens": raw_total,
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
    """The `Vibe-Tokens:` trailer body: `ce:<n>` for a cost-equivalent measurement, a
    bare count for a raw one, else `proxy:<bytes>`, else `unmeasured` — the same spend
    resolution the rest of this module uses, with the unit never left to guesswork."""
    spent, _source, unit, _raw = spend_detail(environ=environ)
    if spent is not None:
        return f"ce:{spent}" if unit == COST_EQUIVALENT else str(spent)
    proxy = byte_proxy(phase) if phase is not None else None
    return f"proxy:{proxy}" if proxy is not None else "unmeasured"
