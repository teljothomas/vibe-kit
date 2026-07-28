# Phase 27 — Budget feedback loop and token receipts
Model: sonnet (claude-sonnet-5)
Read: vibe/budget.py, vibe/efficiency.py, vibe/policy.py, vibe/githooks.py, vibe/cli.py
Build: `vibe budget --tune` — read every docs/evidence/phase-*.efficiency.json plus
  docs/cache/context-log.jsonl (P22); per phase compute error = spent − budget, using the
  byte proxy (labelled) only when spend is measured nowhere; a PI update (kp/ki from
  policy.yaml's efficiency block, defaults 0.5/0.1) writes docs/budget-state.json:
  {recommended_budget, recommended_tier, clamped_by}, clamped to policy.yaml floor and
  ceiling — policy.yaml itself is never written (invariant 2). `vibe gate` prints the
  recommendation as one advisory line when budget-state.json exists; enforcement remains
  exactly P16's governance efficiency.token_budget setting. githooks.py installs a new
  prepare-commit-msg hook appending a `Vibe-Tokens: <n|proxy:<bytes>|unmeasured>` trailer
  from budget's spend resolution when the trailer is absent. Add the phase-27 entry to
  scripts/gate (runs tests/phase27).
Gate: scripts/gate --phase 27   (must exit 0)
Mock: synthetic efficiency sidecars + context-log in tmp_path; the env adapter
  (VIBE_TOKENS_SPENT) for the measured path
Out of scope: writing policy.yaml or governance.json (agent-unwritable, invariant 2),
  auto-applying tier defaults (recommendation only), a derivative term (noise, not
  signal).
Accept: an over-budget history lowers recommended_budget monotonically toward the floor
  and never below it; phases with unmeasured spend and no proxy contribute nothing
  (invariant 13); a commit made after hook install carries the trailer exactly once.
