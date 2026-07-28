# Phase 26 — vibe merge-check (conflict triples, no mutation)
Model: haiku (claude-haiku-4-5-20251001)
Read: vibe/gitutil.py, vibe/cli.py
Build: `vibe merge-check <ref>` — run `git merge-tree --write-tree --name-only HEAD
  <ref>`; when --write-tree is unsupported by the installed git, fall back to parsing
  legacy `git merge-tree` output. Print `MERGE-OK` and exit 0 when clean; otherwise one
  line per conflicted path — `C <path>` plus <=6 words per side from the nearest hunk
  context when the legacy output provides it — and exit 1. Never touches worktree,
  index, or refs. Add the phase-26 entry to scripts/gate (runs tests/phase26).
Gate: scripts/gate --phase 26   (must exit 0)
Mock: fixture repo in tmp_path with a branch engineered to conflict on one file and a
  second branch that merges clean
Out of scope: performing merges or rebases, rerere, resolution hints beyond the one
  line per path.
Accept: clean branch → MERGE-OK, exit 0; conflicting branch → one C line naming the
  file, exit 1; `git status --porcelain` output is byte-identical before and after in
  both cases.
