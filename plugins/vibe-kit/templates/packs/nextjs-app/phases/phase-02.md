# Phase 02 — Pure logic under test
Read: lib/format.js
Build: `lib/format.js` — one pure utility function extracted out of a component, plus
  `test/format.test.mjs` exercising it with Node's built-in `node:test`/`node:assert`.
  No test framework dependency: the runtime already ships the runner.
Gate: scripts/gate --phase 02   (must exit 0)
Mock: nothing — `node --test test/` runs for real
Out of scope: component/integration tests, coverage thresholds
