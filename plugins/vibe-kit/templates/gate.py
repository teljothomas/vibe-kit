#!/usr/bin/env python3
"""REFERENCE gate. Rewrite it in the project's own language.

The kit does not care what language this is — it cares about the contract:

  scripts/gate --phase NN     full gate. exit 0 = pass. Prints exactly one line.
  scripts/gate --quick        fast checks only (lint/typecheck). Same contract.

  Output on failure: ONE line.   FAIL phase-07 unit/auth:42 — expected 200, got 401
  Output on pass:    ONE line.   PASS phase-07 14/14

This script stays dumb: run checks, exit 0/1, print one line. It never writes
docs/state.json and never checks for a pending amendment — `vibe gate` owns both.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Per-phase checks. Replace with the project's real commands.
CHECKS = {
    "quick": ["ruff check .", "mypy src"],
    "00": ["pytest tests/phase00 -q"],
}


def run(cmds):
    for c in cmds:
        p = subprocess.run(c, shell=True, cwd=ROOT, capture_output=True, text=True)
        if p.returncode != 0:
            first = next(
                (l for l in (p.stdout + p.stderr).splitlines() if l.strip()), "no output"
            )
            return first[:160]
    return None


def main():
    args = sys.argv[1:]
    if "--quick" in args:
        fail = run(CHECKS.get("quick", []))
        print(f"FAIL quick — {fail}" if fail else "PASS quick")
        sys.exit(1 if fail else 0)

    if "--phase" not in args:
        print("FAIL gate — usage: scripts/gate --phase NN | scripts/gate --quick")
        sys.exit(3)
    phase = args[args.index("--phase") + 1]

    cmds = CHECKS.get(phase)
    if not cmds:
        print(f"FAIL phase-{phase} — no checks defined. A phase without a gate cannot ship.")
        sys.exit(1)

    fail = run(cmds)
    if fail:
        print(f"FAIL phase-{phase} — {fail}")
        sys.exit(1)

    print(f"PASS phase-{phase} {len(cmds)}/{len(cmds)}")


if __name__ == "__main__":
    main()
