# Phase 16 — Token budget controller and model router
Read: vibe/policy.py, vibe/evidence.py, vibe/attribution.py
Build: vibe/budget.py — resolve a phase's budget from policy.yaml (per-phase override →
  stage → default), and resolve *spend* from a real source or not at all: a
  claude-code-transcript adapter reading the session JSONL's usage records when the path is
  discoverable, a VIBE_TOKENS_SPENT env adapter for other clients, otherwise
  source "unmeasured" and spent null (invariant 13). Always compute and always report the
  byte-proxy from the pack, labelled as a proxy. `vibe budget [--phase NN] [--set …]` prints
  budget/spent/remaining and exits 1 when over.
  vibe/router.py — `vibe route <planning|implementation|testing|review|summarize>` prints the
  configured model id. `vibe gate` compares it to attribution and sets model.on_route.
  Under enforced, over-budget fails the gate and off-route is a policy violation; under
  advisory both are recorded only. Add the efficiency block to governance DEFAULTS so
  absence stays legal and nothing migrates.
Gate: scripts/gate --phase 16   (must exit 0)
Mock: a synthetic transcript JSONL in tmp_path for the measured path; env for the other; the
  unmeasured path is the default and is asserted, not mocked
Out of scope: calling any model, switching any model, any network access (invariant 1).
  `vibe` never calls a model, so enforcement is after the fact at the gate — this is the
  honest version of a router in an offline tool.
Accept: with no measurable token source the tool says so plainly and still reports proxies;
  with enforced set, an over-budget phase cannot reach gated; nothing in this phase ever
  opens a socket
