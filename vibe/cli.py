"""Entry point for `python -m vibe`.

Phase 03 wired the full argparse tree from docs/contracts/cli.md. Phase 04 implements
`gate`. Phase 05 implements `approve`/`reject`. Phase 06 implements `approve --sign`
(signed mode). Phase 12 implements `report`/`verify`. Every subcommand is now
implemented except whatever a future phase still owns.
"""
import argparse
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from . import approvals as approvals_mod
from . import attribution as attribution_mod
from . import budget as budget_mod
from . import cache as cache_mod
from . import context as context_mod
from . import doctor as doctor_mod
from . import evidence as evidence_mod
from . import githooks as githooks_mod
from . import policy as policy_mod
from . import report as report_mod
from . import router as router_mod
from . import secrets as secrets_mod
from . import shims as shims_mod
from . import gitutil
from . import governance as governance_mod
from . import signing as signing_mod
from . import state as state_mod
from . import init as init_mod
from .errors import GovernanceBlocked, Misconfigured, format_traceback

GATE_SCRIPT = Path("scripts/gate")


def build_parser():
    parser = argparse.ArgumentParser(prog="vibe")
    parser.add_argument(
        "--version", action="store_true", help="print vibe's version and exit"
    )
    sub = parser.add_subparsers(dest="command")

    p_status = sub.add_parser(
        "status", help="one screen: phase, status, gate, pending approval, deviations"
    )
    p_status.add_argument(
        "--resume", action="store_true",
        help="print the checkpoint resume block instead (P21)",
    )

    sub.add_parser(
        "checkpoint",
        help="read-only resume block: phase/status, deviations, HEAD, pack lock, latest evidence",
    )

    p_gate = sub.add_parser("gate", help="run scripts/gate, write evidence, advance state")
    p_gate.add_argument("--phase")
    p_gate.add_argument("--quick", action="store_true")

    p_rollback = sub.add_parser(
        "rollback", help="list vibe-gate checkpoints, or restore one with --to"
    )
    p_rollback.add_argument("--to", dest="to_ref", help="checkpoint id, e.g. phase-24.1")

    p_approve = sub.add_parser(
        "approve", help="human only; refuses when agent markers present"
    )
    p_approve.add_argument("phase")
    p_approve.add_argument("--sign", action="store_true")
    p_approve.add_argument("--as", dest="as_who")
    p_approve.add_argument("--i-am-human", action="store_true", dest="i_am_human")

    p_reject = sub.add_parser("reject", help="human only")
    p_reject.add_argument("phase")
    p_reject.add_argument("--reason")
    p_reject.add_argument("--i-am-human", action="store_true", dest="i_am_human")

    p_verify = sub.add_parser("verify", help="re-check signatures + evidence hashes")
    p_verify.add_argument("--phase")

    p_report = sub.add_parser(
        "report", help="format md|json|html, optional --out PATH"
    )
    p_report.add_argument("--format", choices=("md", "json", "html"))
    p_report.add_argument("--out")
    p_report.add_argument(
        "--efficiency", action="store_true",
        help="add a ledger-wide efficiency metrics section (P17)",
    )

    p_hooks = sub.add_parser("hooks", help="git hook tier")
    p_hooks.add_argument("action", choices=("install", "uninstall"))

    p_shims = sub.add_parser("shims", help="generate per-tool config")
    p_shims.add_argument("--check", action="store_true", help="exit 1 if a shim has drifted from AGENTS.md")

    p_context = sub.add_parser("context", help="build a phase's context pack")
    p_context.add_argument("--phase")
    p_context.add_argument("--refresh", action="store_true")
    p_context.add_argument(
        "--tier", choices=context_mod.TIER_CHOICES,
        help="minimal|standard|full (P22); default resolves from policy.yaml's "
             "context.by_phase/context.tier_default, else 'standard'",
    )
    p_context.add_argument(
        "--for-fix", action="store_true",
        help="build a diff-aware repair pack instead (phase contract + failing test + "
             "failure_excerpt + diff + sliced diff-touched functions)",
    )
    p_context.add_argument(
        "--trace", action="store_true",
        help="with --for-fix: re-run the failing test under stdlib trace and drop every "
             "sliced function the run never entered to its signature line (P25)",
    )

    p_cache = sub.add_parser("cache", help="docs/cache/ store: architecture/contract/module summaries")
    p_cache.add_argument("action", choices=("build", "status", "clear", "answer"))
    p_cache.add_argument("path", nargs="?", help="answer: the file the question is about")
    p_cache.add_argument("question", nargs="?", help="answer: the question asked about that file")
    p_cache.add_argument(
        "--store", action="store_true",
        help="answer: read the answer from stdin and cache it (max 10 lines)",
    )

    p_doctor = sub.add_parser("doctor", help="verify the whole install")
    p_doctor.add_argument("--strict", action="store_true", help="the release check: every WARN becomes a FAIL")
    
    p_init = sub.add_parser("init", help="scaffold (invoked by the vibe-init skill)")
    p_init.add_argument("--template-dir", required=False, help="path to template directory")
    p_init.add_argument("--human-approval", choices=("off", "on", "signed"), default="off")
    p_init.add_argument("--token-budget", choices=("off", "advisory", "enforced"), default="advisory")

    p_budget = sub.add_parser("budget", help="resolve a phase's token budget and report spend")
    p_budget.add_argument("--phase")
    p_budget.add_argument("--set", dest="set_value", type=int, help="override spent, for this report only")
    p_budget.add_argument(
        "--tune", action="store_true",
        help="replay the evidence ledger through the PI loop and write "
             "docs/budget-state.json (a recommendation; policy.yaml is never written)",
    )

    p_route = sub.add_parser("route", help="print the configured model id for a work stage")
    p_route.add_argument("stage", choices=router_mod.STAGES)

    p_merge_check = sub.add_parser("merge-check", help="check for conflicts when merging ref into HEAD")
    p_merge_check.add_argument("ref")

    return parser


PACK_LOCK_PATH = Path("docs/cache/pack.lock")


def _pack_lock_summary():
    """{"lock_root": <merkle_root>} when docs/cache/pack.lock exists and parses, else {}
    (P20: `vibe gate` copies the current lock root into the phase's efficiency sidecar)."""
    if not PACK_LOCK_PATH.exists():
        return {}
    try:
        lock = json.loads(PACK_LOCK_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {"lock_root": lock.get("merkle_root")}


def _deviation_line(dev):
    """D-grammar (docs/codes.md): D-<class> <detail>. find_deviations() only ever
    yields undeclared-changed-file deviations today, i.e. the 'scope' class; the
    other classes in the closed list are reserved for later phases' emitters."""
    return f"D-scope {dev}"


EVIDENCE_DIR = Path("docs/evidence")
_EVIDENCE_FILE_RE = re.compile(r"^phase-(\d{2})\.json$")


def _newest_evidence():
    """(filename, sha256[:8]) for the highest-numbered docs/evidence/phase-NN.json, or
    None when the directory has none — mtime isn't used since a fresh checkout can give
    every file the same timestamp; the phase number is the real ordering."""
    if not EVIDENCE_DIR.is_dir():
        return None
    candidates = [
        (m.group(1), p) for p in EVIDENCE_DIR.iterdir() if (m := _EVIDENCE_FILE_RE.match(p.name))
    ]
    if not candidates:
        return None
    _, path = max(candidates, key=lambda t: t[0])
    return path.name, hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def _render_checkpoint():
    """<=12 lines, read-only, no state writes (P21): phase+status; each open deviation as
    a D-line; HEAD short sha + dirty flag; pack.lock root8 (or `no-pack`); newest evidence
    filename + its sha256[:8]. Every input is either repo-committed or content-addressed,
    so two runs with no repo change print byte-identical output."""
    state = state_mod.load()
    lines = [f"phase: {state.get('phase', '?')} ({state.get('status', '?')})"]
    lines += [_deviation_line(dev) for dev in state.get("active_deviations", [])]

    sha = gitutil.head_sha() or "unknown"
    dirty = "dirty" if gitutil.is_dirty() else "clean"
    lines.append(f"head: {sha} ({dirty})")

    pack_root = _pack_lock_summary().get("lock_root")
    lines.append(f"pack: {pack_root[:8] if pack_root else 'no-pack'}")

    newest = _newest_evidence()
    lines.append(f"evidence: {newest[0]} ({newest[1]})" if newest else "evidence: none")
    return lines


def cmd_checkpoint():
    for line in _render_checkpoint():
        print(line)
    return 0


def cmd_status(args=None):
    if getattr(args, "resume", False):
        return cmd_checkpoint()

    state = state_mod.load()
    phase = state.get("phase", "?")
    status = state.get("status", "?")
    log = state.get("log", [])
    gate_line = log[-1]["gate"] if log else "not yet run"
    pending = f"phase {phase}" if status == "gated" else "none"
    deviations = state.get("active_deviations", [])
    active = len(deviations)
    resolved = len(state.get("resolved_deviations", []))
    print(f"phase:      {phase} ({status})")
    print(f"gate:       {gate_line}")
    print(f"pending approval: {pending}")
    print(f"deviations: {active} active, {resolved} resolved")
    for dev in deviations:
        print(_deviation_line(dev))
    rollbacks = state.get("rollbacks", [])
    if rollbacks:
        last = rollbacks[-1]
        print(f"last rollback: {last['ref']} at {last['ts']}")
    return 0


def cmd_doctor(args):
    lines, exit_code = doctor_mod.run(strict=args.strict)
    for line in lines:
        print(line)
    return exit_code


def cmd_hooks(args):
    if args.action == "install":
        installed = githooks_mod.install()
        print(f"installed: {', '.join(installed)}")
    else:
        removed = githooks_mod.uninstall()
        if removed:
            print(f"uninstalled: {', '.join(removed)}")
        else:
            print("no vibe hooks to remove")
    return 0


def _first_nonempty(text):
    return next((line.strip() for line in text.splitlines() if line.strip()), "no output")


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_gate(args):
    if not GATE_SCRIPT.exists():
        raise Misconfigured(f"{GATE_SCRIPT} not found — run `vibe doctor`.")

    if args.quick:
        proc = subprocess.run(
            [sys.executable, str(GATE_SCRIPT), "--quick"], capture_output=True, text=True,
        )
        print(_first_nonempty(proc.stdout + proc.stderr))
        return 0 if proc.returncode == 0 else 1

    state = state_mod.load()
    phase = args.phase or state["phase"]

    gitutil.create_checkpoint(phase)

    amend = Path(f"docs/phases/phase-{phase}-amend.md")
    if amend.exists():
        raise GovernanceBlocked(
            f"pending amendment {amend} — merge or reject it before gating phase {phase}"
        )

    if phase != state["phase"] and state["status"] == "approved":
        expected = f"{int(state['phase']) + 1:02d}"
        if phase != expected:
            raise GovernanceBlocked(
                f"cannot gate phase {phase!r}: phase {expected!r} is next "
                f"(current: {state['phase']!r}, approved)"
            )
        state_mod.advance_phase(state, phase)

    is_current = phase == state["phase"]
    if is_current and state["status"] in ("not_started", "rejected"):
        state_mod.transition(state, "in_progress")
        state_mod.save(state)

    started_at = _now()
    proc = subprocess.run(
        [sys.executable, str(GATE_SCRIPT), "--phase", phase], capture_output=True, text=True,
    )
    output = proc.stdout + proc.stderr
    completed_at = _now()
    output_line = evidence_mod.excerpt(output)

    base_sha = gitutil.head_sha() or "uncommitted"
    diff = gitutil.diffstat(None if base_sha == "uncommitted" else base_sha)

    phase_file = Path(f"docs/phases/phase-{phase}.md")
    declared = evidence_mod.declared_build_files(phase_file.read_text()) if phase_file.exists() else []
    deviations = evidence_mod.find_deviations(diff["files"], declared, phase)

    # Policy and secrets checks
    config = governance_mod.load()
    policy = _load_policy(config)
    policy_result = policy_mod.check_policy(policy, diff=diff, staged_files=diff.get("files", []))
    scan_result = secrets_mod.scan(".")

    # Efficiency: budget + model route (P16). Stage comes from VIBE_STAGE — `vibe` never
    # infers what stage of work a phase is, same honesty rule as spend (invariant 13).
    efficiency_cfg = config.get("efficiency") or {}
    budget_mode = efficiency_cfg.get("token_budget", "advisory")
    route_mode = efficiency_cfg.get("model_route", "advisory")

    attribution_info = attribution_mod.detect()
    attributed_model = attribution_info.get("model")
    stage = os.environ.get("VIBE_STAGE")
    stage = stage if stage in router_mod.STAGES else None

    budget_report = budget_mod.report(policy, phase=phase, stage=stage)
    route_model = router_mod.resolve_route(policy, stage) if stage else None
    route_status = router_mod.on_route(policy, stage, attributed_model)

    efficiency_payload = {
        "phase": phase,
        "mode": {"token_budget": budget_mode, "model_route": route_mode},
        "budget": budget_report,
        "route": {
            "stage": stage,
            "configured_model": route_model,
            "attributed_model": attributed_model,
            "on_route": route_status,
        },
    }
    pack_summary = _pack_lock_summary()
    if pack_summary:
        efficiency_payload["pack"] = pack_summary
    evidence_mod.write_efficiency(efficiency_payload, phase)

    if route_mode == "enforced" and route_status is False:
        policy_result.violations.append(
            f"model.on_route: attributed {attributed_model!r} != configured "
            f"{route_model!r} for stage {stage!r}"
        )
    budget_failed = budget_mode == "enforced" and budget_report["over_budget"]

    gate_exit_code = proc.returncode
    if budget_failed and gate_exit_code == 0:
        gate_exit_code = 1
        output_line = (
            f"FAIL phase-{phase} — token budget exceeded: spent "
            f"{budget_report['spent']} > budget {budget_report['budget']}"
        )

    ev = evidence_mod.build(
        phase=phase,
        started_at=started_at,
        completed_at=completed_at,
        agent={
            "client": attribution_info.get("client", "unknown"),
            "model": attributed_model or "unknown",
            "source": budget_report["source"],
        },
        gate={
            "command": f"scripts/gate --phase {phase}",
            "exit_code": gate_exit_code,
            "summary": "PASS" if gate_exit_code == 0 else "FAIL",
            "output_line": output_line,
        },
        diff={"base": base_sha, "head": "uncommitted", **diff},
        declared_build=declared,
        deviations=deviations,
        policy={"violations": policy_result.violations, "requires_human": policy_result.requires_human},
        secrets={"scanned": scan_result.scanned, "findings": scan_result.findings},
    )
    evidence_mod.write(ev, phase, raw_output=output)
    print(output_line)
    for dev in deviations:
        print(_deviation_line(dev))

    # P27: advisory only — enforcement above is still governance efficiency.token_budget.
    advisory = _budget_advisory()
    if advisory:
        print(advisory)

    if is_current:
        state["active_deviations"] = deviations
        state_mod.append_log(state, {
            "phase": phase, "gate": output_line, "deviations": deviations,
            "commit": base_sha, "evidence": f"docs/evidence/phase-{phase}.json",
            "approved_by": None, "approved_at": None, "signature": None,
        })
        if gate_exit_code == 0 and state["status"] == "in_progress":
            state_mod.transition(state, "gated")
            if governance_mod.load()["human_gate"] == "off":
                state_mod.transition(state, "approved")
                state["log"][-1]["approved_by"] = "(gate:off)"
                state["log"][-1]["approved_at"] = completed_at
        state_mod.save(state)

    return 0 if gate_exit_code == 0 else 1


def _restorable(path, config):
    """Paths a rollback may overwrite. Excludes docs/evidence/** (append-only ledger),
    governance.is_protected paths (never revert a human's governance edit), and
    docs/state.json itself — state.py's "log" is transition-validated, append-only
    history (state.py: append_log only ever grows it); restoring the file wholesale
    would silently rewind phase/status and shrink that log, which cmd_status's
    `log[-1]["gate"]` and efficiency.py's ledger scan both assume never happens."""
    path = path.replace("\\", "/")
    if path == "docs/state.json" or path.startswith("docs/evidence/"):
        return False
    return not governance_mod.is_protected(config, path)


def cmd_rollback(args):
    if not args.to_ref:
        checkpoints = gitutil.list_checkpoints()
        if not checkpoints:
            print("no checkpoints")
            return 0
        for c in checkpoints:
            print(f"phase-{c['phase']}.{c['k']}  {c['sha']}  {c['at']}")
        return 0

    target = args.to_ref
    ref = f"{gitutil.CHECKPOINT_REF_PREFIX}{target}"
    if not gitutil.ref_exists(ref):
        raise Misconfigured(f"no such checkpoint: {target}")

    config = governance_mod.load()
    all_paths = gitutil.checkpoint_files(ref)
    restorable = [p for p in all_paths if _restorable(p, config)]
    skipped = len(all_paths) - len(restorable)
    gitutil.restore_from_ref(ref, restorable)

    state = state_mod.load()
    state_mod.append_rollback(state, {"event": "rollback", "ref": target, "ts": _now()})
    state_mod.save(state)

    skip_note = f"; {skipped} protected path(s) left untouched" if skipped else ""
    print(
        f"rolled back to {target}: {len(restorable)} file(s) restored; files created "
        f"since the checkpoint were left in place{skip_note}"
    )
    return 0


def _resolve_tier(phase, explicit):
    if explicit:
        return explicit
    config = governance_mod.load()
    context_policy = _load_policy(config).get("context", {})
    return context_policy.get("by_phase", {}).get(phase) or context_policy.get("tier_default") or "standard"


def cmd_context(args):
    state = state_mod.load()
    phase = args.phase or state["phase"]
    if args.for_fix:
        result = context_mod.build_repair_pack(phase, trace=args.trace)
    else:
        if args.trace:
            print("trace: ignored — --trace applies only to `vibe context --for-fix`")
        tier = _resolve_tier(phase, args.tier)
        result = context_mod.build_pack(phase, refresh=args.refresh, tier=tier)
    print(result["message"])
    if result.get("advisory"):
        print(result["advisory"])
    return 0 if result["ok"] else 1


def cmd_answer(args):
    """`vibe cache answer <path> "<question>"` — hit prints and exits 0, miss is silent, exits 1."""
    if not args.path or not args.question:
        print("usage: vibe cache answer <path> \"<question>\" [--store]")
        return 2
    target = Path(args.path)
    if not target.is_file():
        print(f"no such file: {args.path}")
        return 2
    if args.store:
        try:
            entry = cache_mod.store_answer(target, args.question, sys.stdin.read())
        except ValueError as exc:
            print(f"refused: {exc}")
            return 1
        print(f"cached: {entry.as_posix()}")
        return 0
    answer = cache_mod.read_answer(target, args.question)
    if answer is None:
        return 1
    print(answer, end="" if answer.endswith("\n") else "\n")
    return 0


def cmd_cache(args):
    if args.action == "answer":
        return cmd_answer(args)
    if args.action == "build":
        built = cache_mod.build()
        print(f"built: {', '.join(built) if built else 'nothing to build'}")
        return 0
    if args.action == "clear":
        removed = cache_mod.clear()
        print(f"cleared: {', '.join(removed) if removed else 'nothing to clear'}")
        return 0
    rows = cache_mod.status()
    if not rows:
        print("no cache entries built — run `vibe cache build`")
        return 0
    for row in rows:
        word = "stale" if row["stale"] else "fresh"
        behind = f", {row['commits_behind']} commits behind" if row["commits_behind"] else ""
        print(f"{row['name']}: {word} (built at {row['built_at_commit']}{behind})")
    return 0


def _load_policy(config):
    return policy_mod.load(config.get("policy_file", "docs/policy.yaml"))


def _fmt_opt(value, unset_label):
    return unset_label if value is None else str(value)


def _budget_advisory():
    """One line naming the standing recommendation, or None when --tune never ran."""
    state = budget_mod.read_state()
    if not state:
        return None
    clamped = state.get("clamped_by")
    return (
        f"advisory: recommended_budget="
        f"{_fmt_opt(state.get('recommended_budget'), 'unset')} "
        f"tier={state.get('recommended_tier', 'standard')}"
        + (f" (clamped by {clamped})" if clamped else "")
    )


def cmd_budget(args):
    state = state_mod.load()
    phase = args.phase or state["phase"]
    config = governance_mod.load()
    policy = _load_policy(config)

    if args.tune:
        tuned, counts = budget_mod.tune(policy)
        clamped = tuned["clamped_by"]
        print(
            f"tuned: recommended_budget="
            f"{_fmt_opt(tuned['recommended_budget'], 'unset')} "
            f"tier={tuned['recommended_tier']} "
            f"clamped_by={clamped or 'none'} "
            f"({counts['measured']} measured, {counts['proxy']} proxy)"
        )
        return 0

    rpt = budget_mod.report(policy, phase=phase, override_spent=args.set_value)
    print(
        f"phase {phase}: budget={_fmt_opt(rpt['budget'], 'unset')} "
        f"spent={_fmt_opt(rpt['spent'], 'unmeasured')} "
        f"unit={rpt['unit'] or 'n/a'} "
        f"raw_tokens={_fmt_opt(rpt['raw_tokens'], 'n/a')} (unweighted, not cost) "
        f"remaining={_fmt_opt(rpt['remaining'], 'n/a')} "
        f"source={rpt['source']} "
        f"byte_proxy={_fmt_opt(rpt['proxy_bytes'], 'n/a')} (proxy)"
    )
    return 1 if rpt["over_budget"] else 0


def cmd_route(args):
    config = governance_mod.load()
    policy = _load_policy(config)
    model = router_mod.resolve_route(policy, args.stage)
    print(model if model else f"no model configured for stage {args.stage!r}")
    return 0


_CONFLICT_RE = re.compile(r"^CONFLICT \([^)]+\): .* in (\S+)$")
_UNSUPPORTED_FLAG_RE = re.compile(r"unknown option.*write-tree", re.IGNORECASE)
_LEGACY_PATH_RE = re.compile(r"^\s+(?:base|our|their)\s+\d+\s+\S+\s+(\S.*)$")
_LEGACY_SECTION_RE = re.compile(r"^(changed in both|added in remote|added in local)$")


def cmd_merge_check(args):
    """Check if merging args.ref into HEAD would create conflicts. Returns 0 if clean,
    1 if conflicts exist, without modifying worktree/index/refs."""
    try:
        proc = subprocess.run(
            ["git", "merge-tree", "--write-tree", "--name-only", "HEAD", args.ref],
            capture_output=True, text=True, check=False,
        )
        if _UNSUPPORTED_FLAG_RE.search(proc.stderr):
            conflicts = _legacy_merge_check(args.ref)
        else:
            conflicts = _parse_merge_tree_output(proc.stdout + proc.stderr)
            if not conflicts and proc.returncode != 0:
                # Non-conflict failure (bad ref, etc.) — surface via non-zero exit.
                for line in (proc.stdout + proc.stderr).splitlines():
                    if line.strip():
                        print(line.strip())
                        return 1
        if not conflicts:
            print("MERGE-OK")
            return 0
        for line in conflicts:
            print(line)
        return 1
    except FileNotFoundError:
        raise Misconfigured("git not found")


def _parse_merge_tree_output(output):
    """Extract conflicted paths from git merge-tree's textual conflict lines
    (`CONFLICT (content): Merge conflict in <path>`), one `C <path>` per unique path,
    sorted for determinism."""
    paths = {m.group(1) for line in output.splitlines()
             if (m := _CONFLICT_RE.match(line.strip()))}
    return [f"C {path}" for path in sorted(paths)]


def _legacy_merge_check(ref):
    """Fallback for git too old to support `merge-tree --write-tree` (pre-2.38): use the
    3-arg `git merge-tree <merge-base> HEAD <ref>` form and parse its "changed in both"
    sections plus embedded <<<<<<</=======/>>>>>>> hunks for the conflicted path and
    <=6 words of context per side."""
    base = subprocess.run(
        ["git", "merge-base", "HEAD", ref], capture_output=True, text=True, check=False,
    ).stdout.strip()
    if not base:
        return []
    proc = subprocess.run(
        ["git", "merge-tree", base, "HEAD", ref], capture_output=True, text=True, check=False,
    )
    lines = proc.stdout.splitlines()

    conflicts = []
    path = None
    ours, theirs = [], []
    side = None
    in_conflict = False
    for line in lines:
        if _LEGACY_SECTION_RE.match(line.strip()):
            if path and in_conflict:
                conflicts.append(_legacy_conflict_line(path, ours, theirs))
            path, ours, theirs, side, in_conflict = None, [], [], None, False
            continue
        m = _LEGACY_PATH_RE.match(line)
        if m:
            path = m.group(1).strip()
            continue
        if line.startswith("+<<<<<<<"):
            in_conflict = True
            side = "ours"
            continue
        if line.startswith("+======="):
            side = "theirs"
            continue
        if line.startswith("+>>>>>>>"):
            side = None
            continue
        if line.startswith("+") and side == "ours":
            ours += line[1:].split()
        elif line.startswith("+") and side == "theirs":
            theirs += line[1:].split()

    if path and in_conflict:
        conflicts.append(_legacy_conflict_line(path, ours, theirs))

    return conflicts


def _legacy_conflict_line(path, ours, theirs):
    our_words = " ".join(ours[:6])
    their_words = " ".join(theirs[:6])
    if our_words or their_words:
        return f"C {path} {our_words} / {their_words}"
    return f"C {path}"


def _reviewer(args):
    return getattr(args, "as_who", None) or os.environ.get("USER") \
        or os.environ.get("USERNAME") or getpass.getuser()


def _require_gated(phase):
    state = state_mod.load()
    if state["phase"] != phase:
        raise GovernanceBlocked(
            f"phase {phase} is not the active phase (active: {state['phase']})"
        )
    if state["status"] != "gated":
        raise GovernanceBlocked(f"phase {phase} is {state['status']!r}, not 'gated'")
    return state


def _decide(args, decision, reason, mode="on", signature_ref=""):
    approvals_mod.require_human(i_am_human=args.i_am_human)
    state = _require_gated(args.phase)
    approval = approvals_mod.build(
        phase=args.phase, decision=decision, reviewer=_reviewer(args), reason=reason,
        at=_now(), head=gitutil.head_sha() or "uncommitted",
        evidence_sha256=approvals_mod.compute_evidence_sha256(args.phase), mode=mode,
        signature_ref=signature_ref,
    )
    approvals_mod.write(approval, args.phase)
    return state, approval


def cmd_approve(args):
    config = governance_mod.load()
    if config["human_gate"] == "signed" and not args.sign:
        raise GovernanceBlocked("human_gate is 'signed' — use `vibe approve NN --sign`")

    mode, signature_ref = "on", ""
    if args.sign:
        approvals_mod.require_human(i_am_human=args.i_am_human)
        _require_gated(args.phase)
        head = gitutil.head_sha() or "uncommitted"
        tag = signing_mod.sign_tag(args.phase, head)
        ok, detail = signing_mod.verify_tag(args.phase, config["signers_file"])
        if not ok:
            raise GovernanceBlocked(f"signed tag {tag} does not verify: {detail}")
        mode, signature_ref = "signed", tag

    state, approval = _decide(args, "approved", "", mode=mode, signature_ref=signature_ref)
    state_mod.transition(state, "approved")
    state["log"][-1]["approved_by"] = approval["reviewer"]
    state["log"][-1]["approved_at"] = approval["at"]
    state["log"][-1]["signature"] = signature_ref or None
    state_mod.save(state)
    print(f"approved phase-{args.phase}")
    return 0


def cmd_reject(args):
    if not args.reason:
        raise Misconfigured("vibe reject: --reason is required")
    state, approval = _decide(args, "rejected", args.reason)
    state_mod.transition(state, "rejected")
    state_mod.transition(state, "in_progress")
    state["log"][-1]["gate"] += f" [rejected: {args.reason}]"
    state_mod.save(state)
    print(f"rejected phase-{args.phase}: {args.reason}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"vibe {__version__}")
        return 0

    command = args.command
    if command is None:
        parser.print_help()
        return 0

    try:
        if command == "status":
            return cmd_status(args)
        if command == "checkpoint":
            return cmd_checkpoint()
        if command == "doctor":
            return cmd_doctor(args)
        if command == "gate":
            return cmd_gate(args)
        if command == "rollback":
            return cmd_rollback(args)
        if command == "approve":
            return cmd_approve(args)
        if command == "reject":
            return cmd_reject(args)
        if command == "hooks":
            return cmd_hooks(args)
        if command == "context":
            return cmd_context(args)
        if command == "cache":
            return cmd_cache(args)
        if command == "shims":
            return shims_mod.run(args)
        if command == "init":
            return init_mod.run(args)
        if command == "report":
            return report_mod.run_report(args)
        if command == "verify":
            return report_mod.run_verify(args)
        if command == "budget":
            return cmd_budget(args)
        if command == "route":
            return cmd_route(args)
        if command == "merge-check":
            return cmd_merge_check(args)
    except Exception as e:
        print(format_traceback(e), file=sys.stderr)
        return getattr(e, "exit_code", 1)

    parser.print_help()
    return 0
