"""Entry point for `python -m vibe`.

Phase 03 wires the full argparse tree from docs/contracts/cli.md. `status` and
`doctor` are implemented; every other subcommand exits 3 with "not implemented
in this phase" rather than a traceback or a silent no-op.
"""
import argparse
import sys

from . import __version__
from . import doctor as doctor_mod
from . import state as state_mod
from .errors import VibeError

NOT_IMPLEMENTED = {
    "gate", "approve", "reject", "verify", "report", "hooks", "shims", "init",
}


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

    p_reject = sub.add_parser("reject", help="human only")
    p_reject.add_argument("phase")
    p_reject.add_argument("--reason")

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
    p_shims.add_argument("--tools")

    sub.add_parser("doctor", help="verify the whole install")
    sub.add_parser("init", help="scaffold (invoked by the vibe-init skill)")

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


def cmd_doctor():
    lines, exit_code = doctor_mod.run()
    for line in lines:
        print(line)
    return exit_code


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

    if command in NOT_IMPLEMENTED:
        print(f"vibe {command}: not implemented in this phase", file=sys.stderr)
        return 3

    try:
        if command == "status":
            return cmd_status()
        if command == "doctor":
            return cmd_doctor()
    except VibeError as e:
        print(f"vibe {command}: {e.message}", file=sys.stderr)
        return e.exit_code

    parser.print_help()
    return 0
