# Phase 20 — Pack lockfile and Merkle root in evidence
Model: sonnet (claude-sonnet-5)
Read: vibe/context.py, vibe/evidence.py, vibe/cli.py
Build: `vibe context` additionally writes docs/cache/pack.lock (JSON): one entry per pack
  input {path, sha256 of the bytes actually used (post-slice), slice ranges}, sorted by
  path, plus a merkle_root over the sorted entry hashes (hashlib sha256, pairwise, odd
  leaf promoted). `vibe gate` copies the current merkle_root (when pack.lock exists) into
  the phase's efficiency sidecar docs/evidence/phase-NN.efficiency.json (P16 precedent)
  as `pack: {lock_root}`. `vibe verify` gains a pack check: recompute every entry hash
  from the current worktree and print one line — `PACK-OK <root8>` or `PACK-DRIFT <path>`
  naming the first drifted file. Add the phase-20 entry to scripts/gate (runs
  tests/phase20).
Gate: scripts/gate --phase 20   (must exit 0)
Mock: fixture repo in tmp_path
Out of scope: signing the lockfile (approval signatures already bind evidence),
  evidence.schema.json (frozen — sidecar only, P16 precedent), the tier field (P22).
Accept: pack → edit a packed source file → `vibe verify` prints PACK-DRIFT naming that
  file; regenerate → PACK-OK; the lock is byte-deterministic given P18 (same inputs,
  same lock, no timestamps).
