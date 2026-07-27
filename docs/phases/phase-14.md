# Phase 14 — Context packer and summary cache
Read: vibe/state.py, vibe/governance.py, plugins/vibe-kit/templates/phases/phase.md
Note: docs/contracts/context_pack.schema.json does not exist yet — P01 wrote only the four
  §2 schemas plus cli.md. Adding it puts a new file under docs/contracts/, which invariant 6
  freezes: write phase-14-amend.md first and stop, per AGENTS.md.
Build: vibe/context.py — the context pack, deterministic, no model anywhere in the path.
  Selection rules in order: (1) the phase file's `Read:` line verbatim, expanded through
  globs; (2) the `Build:` line's target files, whole if new, sliced if existing; (3) test
  files whose path or name matches a target module; (4) direct imports as signatures only —
  stubbed to whole-file this phase with a TODO(P15) marker and a test asserting the stub is
  reached; (5) cached architecture and contract summaries, never raw source; (6)
  docs/risks.md lines whose glob matches a target path.
  vibe/cache.py — the docs/cache/ store with index.json (source_globs, built_at_commit,
  built_by, sha256), commit-distance staleness rather than timestamps, and
  `vibe cache build|status|clear`. Stale entries are labelled stale in the pack header and
  used anyway: a labelled stale summary beats re-reading 40 files.
  `vibe context [--phase NN] [--refresh]` writes docs/phases/phase-NN.context.md and prints
  its path plus size. Overflow past pack_max_bytes (default 32000) drops sections in reverse
  priority 6→1, records the drop in the header, and exits 1 with "phase NN does not fit in a
  context pack — split it". An unpackable phase is a phase that should be split; the budget
  failure is the design feedback. `vibe gate` populates the context block of evidence from
  the pack header.
Gate: scripts/gate --phase 14   (must exit 0)
Mock: nothing — packs are built for this repo's own phases and for fixture repos in tmp_path
Out of scope: AST slicing (P15). Cache entries are never evidence — `vibe verify` ignores
  docs/cache/ entirely.
Accept: a pack for any phase of this repo builds in under a second, contains the phase
  contract verbatim, and contains no file the phase does not name; deleting docs/cache/
  changes pack content but never pack validity
