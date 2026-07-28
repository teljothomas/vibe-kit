# Phase 23 — Explorer answer cache
Model: haiku (claude-haiku-4-5-20251001)
Read: vibe/cache.py, vibe/cli.py, plugins/vibe-kit/agents/explorer.md
Build: `vibe cache answer <path> "<question>"` — key = sha256(file bytes) + sha256 of the
  lowercased, whitespace-collapsed question; on hit print the stored <=10-line answer and
  exit 0; on miss print nothing and exit 1. With `--store`, read the answer from stdin
  (refuse >10 lines with one line) and write it to docs/cache/answers/<key16>.txt.
  explorer.md gains two lines: check the cache before reading the file; store the answer
  after producing it. Add the phase-23 entry to scripts/gate (runs tests/phase23).
Gate: scripts/gate --phase 23   (must exit 0)
Mock: tmp_path files only; no subagent is spawned in tests (the CLI surface is the unit)
Out of scope: TTL/eviction (content-hash keys cannot go stale — a changed file is a
  different key; orphan pruning is a later doctor --gc concern), caching main-agent
  reads, fuzzy question matching.
Accept: store then same query → hit; one-byte file change → miss; an 11-line store
  attempt is refused with one line and writes nothing.
