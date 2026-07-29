# Phase 00 — Foundation and dogfood harness
Read: docs/archive/BUILD_PLAN.md §1, §2
Build: vibe/ package skeleton (__main__.py dispatching to cli.py, cli.py wired for
  --version only, errors.py with VibeError exit-code subclasses matching §2.5);
  tests/ with pytest config; scripts/gate (Python, stdlib) implementing §2.6 for this
  repo, wired to pytest; docs/state.json at phase 00; docs/decisions.md; docs/risks.md.
Gate: scripts/gate --phase 00   (must exit 0)
Mock: nothing — this phase has no product surface to fake
Out of scope: every subcommand except --version; governance, evidence, approvals, policy
Accept: the repo can now gate itself; all later phases are verifiable
