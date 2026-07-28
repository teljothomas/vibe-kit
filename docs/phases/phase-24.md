# Phase 24 — Gate checkpoints and vibe rollback
Model: sonnet (claude-sonnet-5)
Read: vibe/gitutil.py, vibe/cli.py, vibe/state.py, vibe/governance.py
Build: every `vibe gate` run first snapshots the worktree — tracked + untracked, via a
  temporary index (GIT_INDEX_FILE + add -A + write-tree + commit-tree; the real index is
  untouched) — to refs/vibe/checkpoints/phase-NN.<k> (k increments per run). `vibe
  rollback` lists checkpoints; `vibe rollback --to phase-NN.<k>` restores that tree's
  files into the worktree (git restore --source semantics), leaves files created after
  the checkpoint in place and says so in one line, and appends a rollback entry {event,
  ref, ts} to the state log. Two path classes are excluded from restore and asserted so:
  docs/evidence/** (append-only ledger) and governance.is_protected paths (a rollback
  must never revert a human's governance edit). refs/vibe/* is outside refs/heads and is
  never pushed. Add the phase-24 entry to scripts/gate (runs tests/phase24).
Gate: scripts/gate --phase 24   (must exit 0)
Mock: fixture git repo in tmp_path
Out of scope: rolling back state.json transitions (the log is append-only history, not
  restored), pruning old checkpoint refs (later doctor --gc), reflog UX.
Accept: gate → edit a tracked file + add an untracked file → rollback → edit reverted and
  checkpoint-era untracked files restored; docs/evidence/** and protected paths untouched
  even when they differ; the rollback event is visible in vibe status.
