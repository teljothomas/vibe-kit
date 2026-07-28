# Phase 19 — Output codes legend (G/D/E line grammars)
Model: sonnet (claude-sonnet-5)
Read: vibe/errors.py, vibe/state.py, scripts/gate, vibe/cli.py
Build: docs/codes.md — a <=60-line legend defining three line grammars: gate results
  `G-PASS phase-NN` / `G-FAIL phase-NN <test-id> — <reason>`; deviations `D-<class> <one
  line>` with a closed class list (scope, budget, route, process, contract); errors
  `E:<ExcType>@<file>:<line> — <reason>` (deterministic: exception type + deepest in-repo
  frame). scripts/gate emits its one line in G-grammar; `vibe gate`/`vibe status` print
  deviations in D-grammar; traceback-derived failure excerpts are reformatted to
  E-grammar. The human-readable reason stays as each line's tail — codes prefix, never
  replace. Add the phase-19 entry to scripts/gate (runs tests/phase19).
Gate: scripts/gate --phase 19   (must exit 0)
Mock: synthetic pytest/traceback outputs as strings (reuse the phase-03/04 gate-line
  fixture shapes)
Out of scope: docs/contracts/ (the legend lives at docs/codes.md deliberately — it is
  descriptive; enforcement is the emitting code. See decisions.md), postwrite.sh changes,
  any numeric error-cluster registry (the grammar is the cluster id — no state to keep).
Accept: the same failure always yields the same E-line; a G-FAIL line's test-id is
  machine-parseable (P25 will parse it); docs/codes.md is <=60 lines, each <=80 chars.
