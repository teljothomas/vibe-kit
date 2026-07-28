# Phase 18 — Deterministic pack layout for prompt caching
Model: haiku (claude-haiku-4-5-20251001)
Read: vibe/context.py, vibe/cache.py
Build: reorder `vibe context` pack emission into strict stability order — (1) contract and
  invariant excerpts, (2) architecture/module summaries, (3) the phase file, (4) volatile
  tail: target-file slices, diff, deviations. Section content is unchanged; only order and
  a fixed section-header scheme change. The pack must be byte-deterministic: two runs with
  unchanged inputs produce byte-identical files — stable sort keys everywhere, and any
  timestamp or run metadata moves to the final line of the volatile tail. Add the phase-18
  entry to scripts/gate (runs tests/phase18).
Gate: scripts/gate --phase 18   (must exit 0)
Mock: fixture repo in tmp_path (reuse the phase14 fixture pattern)
Out of scope: changing what any section contains, tiering (P22), lockfile (P20), cache.py
  summary content.
Accept: two consecutive runs on an unchanged fixture are byte-identical; editing one
  target file changes the pack only from the volatile tail onward (assert the stable-prefix
  hash unchanged); every existing phase14/phase15 test passes unmodified.
