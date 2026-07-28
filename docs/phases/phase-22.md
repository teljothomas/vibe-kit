# Phase 22 — Tiered context packs (progressive disclosure)
Model: sonnet (claude-sonnet-5)
Read: vibe/context.py, vibe/slice.py, vibe/policy.py, vibe/cli.py
Build: `vibe context --tier minimal|standard|full`, default standard == today's pack
  byte-for-byte (P18 determinism holds per tier). minimal: the phase file + signature-only
  slices of Build-line targets (def/class lines + first docstring line) + contract
  pointers (path + sha8, no content). full: standard + whole-file targets + direct-import
  slices deepened one level. The tier name goes into the pack header line and into
  pack.lock (P20). policy.py accepts `context: {tier_default, by_phase}` (nested-mapping
  precedent: P16's token_budget.by_phase). Escalation is manual — the agent re-runs with
  a higher tier; every generation appends one JSON line {phase, tier, ts} to
  docs/cache/context-log.jsonl so P27 can count escalations. Add the phase-22 entry to
  scripts/gate (runs tests/phase22).
Gate: scripts/gate --phase 22   (must exit 0)
Mock: fixture repo in tmp_path
Out of scope: automatic escalation on gate failure, changing standard-tier content,
  budget coupling (P27).
Accept: the minimal pack for the phase14 fixture is <40% of standard's bytes (labelled a
  byte proxy, invariant 13); standard is byte-identical to the P18 golden output; the
  tier is recorded in pack.lock and context-log.jsonl.
