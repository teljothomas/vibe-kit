# Phase 25 — Coverage-sliced repair packs (stdlib trace)
Model: sonnet (claude-sonnet-5)
Read: vibe/context.py, vibe/slice.py, vibe/gitutil.py, vibe/cli.py, scripts/gate
Build: `vibe context --for-fix --trace`: parse the failing test id from the last gate
  line (G-grammar, P19); re-run exactly that one test under stdlib
  trace.Trace(count=1, trace=0); write the executed-lines map to
  docs/cache/coverage-phase-NN.json; intersect the P15 repair-pack slices with executed
  lines — a sliced function with zero executed lines drops to its signature line.
  Without --trace, or when the test id cannot be parsed, or when the traced run itself
  errors, behavior is exactly P15 (fall back with one advisory line; never fail the pack
  build). Add the phase-25 entry to scripts/gate (runs tests/phase25).
Gate: scripts/gate --phase 25   (must exit 0)
Mock: a fixture package with one failing test whose execution path touches 1 of 3
  functions in the target module
Out of scope: multi-test tracing, branch coverage, non-Python targets (advisory line +
  P15 fallback), invoking any model (vibe runs the test itself, invariant 1).
Accept: the fixture's repair pack contains the executed function's body and only
  signatures for the two unexecuted ones; every fallback path's output is byte-identical
  to P15's.
