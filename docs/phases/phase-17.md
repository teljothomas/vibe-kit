# Phase 17 — Efficiency analytics and the lean-rules audit  (the v2.1 release)
Read: vibe/report.py, vibe/doctor.py, docs/evidence/
Build: vibe/efficiency.py — compute ledger-wide metrics over every evidence file: tokens per
  phase and per approved change (or "unmeasured"), rework rate, gate pass rate on first
  attempt, context selection ratio, cache hit rate, evidence compression ratio, hook block
  rate, model route adherence, budget overrun count. `vibe report --efficiency` adds one
  section in all three formats — report.py needs no change if P12 did its job.
  vibe/doctor.py gains the duplication audit for invariant 11: flag any governance rule whose
  text appears in more than one of AGENTS.md, CLAUDE.md, SKILL.md, phase files, and the
  generated shims — normalized-line hashing, not semantics, which is cheap and sufficient.
  `vibe doctor --strict` fails on a resident-limit breach or a duplicated rule.
  Assert `vibe status` stays <=15 lines in a test; that number is itself a token budget.
Gate: scripts/gate --phase 17 — full suite plus `vibe doctor --strict`   (must exit 0)
Mock: nothing — metrics are computed over this repo's own eighteen phases of real evidence
Out of scope: cost in currency (model prices change and are not the tool's business);
  cross-project aggregation
Accept: `vibe report --efficiency` on this repo produces real numbers with unmeasured fields
  honestly marked; the duplication audit finds any rule you deliberately paste twice; a phase
  is never approved for being cheap — the gate and the human decide. This is the v2.1 release.
