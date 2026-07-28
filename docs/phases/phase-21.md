# Phase 21 — vibe checkpoint (session resume block)
Model: haiku (claude-haiku-4-5-20251001)
Read: vibe/state.py, vibe/cli.py, vibe/evidence.py
Build: `vibe checkpoint` — read-only; prints a resume block of <=12 lines, exactly this
  content: phase + status; each open deviation as one D-grammar line (P19); HEAD short
  sha + a dirty flag; pack.lock merkle_root first 8 hex (or `no-pack`); newest
  docs/evidence/phase-*.json filename + first 8 hex of its sha256. No state writes, no
  new files. `vibe status --resume` prints the same block via a shared renderer. Add the
  phase-21 entry to scripts/gate (runs tests/phase21).
Gate: scripts/gate --phase 21   (must exit 0)
Mock: fixture repo in tmp_path with a seeded state.json, one evidence file, and a
  pack.lock
Out of scope: restoring anything (checkpoint is a view — rollback is P24), serializing
  agent memory, writing state, new state.json fields.
Accept: block is <=12 lines on a fixture with 3 open deviations; byte-stable across two
  runs with no repo change; editing the evidence file changes the printed hash.
