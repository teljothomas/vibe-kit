"""Entry point for `python -m vibe`.

Phase 03 wired the full argparse tree from docs/contracts/cli.md. Phase 04 implements
`gate`. Phase 05 implements `approve`/`reject`. Phase 06 implements `approve --sign`
(signed mode). Phase 12 implements `report`/`verify`. Every subcommand is now
implemented except whatever a future phase still owns.
"""
import argparse
import getpass
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from . import approvals as approvals_mod
from . import cache as cache_mod
from . import context as context_mod
from . import doctor as doctor_mod
from . import evidence as evidence_mod
from . import githooks as githooks_mod
from . import policy as policy_mod
from . import report as report_mod
from . import secrets as secrets_mod
from . import shims as shims_mod
from . import gitutil
from . import governance as governance_mod
from . import signing as signing_mod
from . import state as state_mod
from . import init as init_mod
from .errors import GovernanceBlocked, Misconfigured, VibeError

GATE_SCRIPT = Path("scripts/gate")


def build_parser():
    parser = argparse.ArgumentParser(prog="vibe")
    parser.add_argument(
        "--version", action="store_true", help="print vibe's version and exit"
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser(
        "status", help="one screen: phase, status, gate, pending approval, deviations"
    )

    p_gate = sub.add_parser("gate", help="run scripts/gate, write evidence, advance state")
    p_gate.add_argument("--phase")
    p_gate.add_argument("--quick", action="store_true")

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

    p_hooks = sub.add_parser("hooks", help="git hook tier")
    p_hooks.add_argument("action", choices=("install", "uninstall"))

    p_shims = sub.add_parser("shims", help="generate per-tool config")
    p_shims.add_argument("--check", action="store_true", help="exit 1 if a shim has drifted from AGENTS.md")

    p_context = sub.add_parser("context", help="build a phase's context pack")
    p_context.add_argument("--phase")
    p_context.add_argument("--refresh", action="store_true")
    p_context.add_argument(
        "--for-fix", action="store_true",
        help="build a diff-aware repair pack instead (phase contract + failing test + "
             "failure_excerpt + diff + sliced diff-touched functions)",
    )

    p_cache = sub.add_parser("cache", help="docs/cache/ store: architecture/contract/module summaries")
    p_cache.add_argument("action", choices=("build", "status", "clear"))

    p_doctor = sub.add_parser("doctor", help="verify the whole install")
    p_doctor.add_argument("--strict", action="store_true", help="the release check: every WARN becomes a FAIL")
    
    p_init = sub.add_parser("init", help="scaffold (invoked by the vibe-init skill)")
    p_init.add_argument("--template-dir", required=False, help="path to template directory")
    p_init.add_argument("--human-approval", choices=("off", "on", "signed"), default="off")
    p_init.add_argument("--token-budget", choices=("off", "advisory", "enforced"), default="advisory")

    return parser


def cmd_status():
    state = state_mod.load()
    phase = state.get("phase", "?")
    status = state.get("status", "?")
    log = state.get("log", [])
    gate_line = log[-1]["gate"] if log else "not yet run"
    pending = f"phase {phase}" if status == "gated" else "none"
    active = len(state.get("active_deviations", []))
    resolved = len(state.get("resolved_deviations", []))
    print(f"phase:      {phase} ({status})")
    print(f"gate:       {gate_line}")
    print(f"pending approval: {pending}")
    print(f"deviations: {active} active, {resolved} resolved")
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
    policy_path = config.get("policy_file", "docs/policy.yaml")
    policy = policy_mod.load(policy_path)
    policy_result = policy_mod.check_policy(policy, diff=diff, staged_files=diff.get("files", []))
    scan_result = secrets_mod.scan(".")

    ev = evidence_mod.build(
        phase=phase,
        started_at=started_at,
        completed_at=completed_at,
        agent={"client": "unknown", "model": "unknown", "source": "unmeasured"},
        gate={
            "command": f"scripts/gate --phase {phase}",
            "exit_code": proc.returncode,
            "summary": "PASS" if proc.returncode == 0 else "FAIL",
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

    if is_current:
        state["active_deviations"] = deviations
        state_mod.append_log(state, {
            "phase": phase, "gate": output_line, "deviations": deviations,
            "commit": base_sha, "evidence": f"docs/evidence/phase-{phase}.json",
            "approved_by": None, "approved_at": None, "signature": None,
        })
        if proc.returncode == 0 and state["status"] == "in_progress":
            state_mod.transition(state, "gated")
            if governance_mod.load()["human_gate"] == "off":
                state_mod.transition(state, "approved")
                state["log"][-1]["approved_by"] = "(gate:off)"
                state["log"][-1]["approved_at"] = completed_at
        state_mod.save(state)

    return 0 if proc.returncode == 0 else 1


def cmd_context(args):
    state = state_mod.load()
    phase = args.phase or state["phase"]
    if args.for_fix:
        result = context_mod.build_repair_pack(phase)
    else:
        result = context_mod.build_pack(phase, refresh=args.refresh)
    print(result["message"])
    return 0 if result["ok"] else 1


def cmd_cache(args):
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
            return cmd_status()
        if command == "doctor":
            return cmd_doctor(args)
        if command == "gate":
            return cmd_gate(args)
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
    except VibeError as e:
        print(f"vibe {command}: {e.message}", file=sys.stderr)
        return e.exit_code

    parser.print_help()
    return 0
