#!/usr/bin/env python3
"""REFERENCE gate. Rewrite it in the project's own language.

The kit does not care what language this is — it cares about the contract:

  scripts/gate --phase NN     full gate. exit 0 = pass. On pass, append to state.
  scripts/gate --quick        fast checks only (lint/typecheck). Never appends.

  Output on failure: ONE line.   FAIL phase-07 unit/auth:42 — expected 200, got 401
  Output on pass:    ONE line.   PASS phase-07 14/14

  Blocks on a pending docs/phases/phase-NN-amend.md.

Only the model is forbidden from writing docs/state.json. This script owns it.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "docs", "state.json")

# Per-phase checks. Replace with the project's real commands.
CHECKS = {
    "quick": ["ruff check .", "mypy src"],
    "00": ["pytest tests/phase00 -q"],
    "07": ["pytest tests/phase07 -q", "npm run build --silent"],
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


def append_log(phase, result):
    with open(STATE) as f:
        state = json.load(f)
    sha = subprocess.run(
        "git rev-parse --short HEAD", shell=True, cwd=ROOT,
        capture_output=True, text=True,
    ).stdout.strip() or "uncommitted"
    state["log"].insert(0, {
        "phase": phase, "gate": result, "deviations": [], "commit": sha,
    })
    state["status"] = "done"
    with open(STATE, "w") as f:
        json.dump(state, f, indent=2)


def main():
    args = sys.argv[1:]
    if "--quick" in args:
        fail = run(CHECKS.get("quick", []))
        print(f"FAIL quick — {fail}" if fail else "PASS quick")
        sys.exit(1 if fail else 0)

    phase = args[args.index("--phase") + 1] if "--phase" in args else \
        json.load(open(STATE))["phase"]

    amend = os.path.join(ROOT, "docs", "phases", f"phase-{phase}-amend.md")
    if os.path.exists(amend):
        print(f"FAIL phase-{phase} — pending amendment: {amend}. Merge or reject it first.")
        sys.exit(1)

    cmds = CHECKS.get(phase)
    if not cmds:
        print(f"FAIL phase-{phase} — no checks defined. A phase without a gate cannot ship.")
        sys.exit(1)

    fail = run(cmds)
    if fail:
        print(f"FAIL phase-{phase} — {fail}")
        sys.exit(1)

    result = f"{len(cmds)}/{len(cmds)}"
    append_log(phase, result)
    print(f"PASS phase-{phase} {result}")


if __name__ == "__main__":
    main()
