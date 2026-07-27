# Phase 15 — AST slicing and diff-aware repair packs
Read: vibe/context.py, vibe/cache.py, vibe/gitutil.py
Build: vibe/slice.py — symbol extraction. Python via stdlib ast: given a file and a set of
  symbol names, emit those defs plus the imports they use plus enclosing class headers, and
  nothing else. Non-Python (js/ts/go/rust): a brace/indent-delimited regex extractor emitting
  signatures only, falling back to whole-file when confidence is low — and labelling the
  fallback in the pack header, because a silent bad slice is worse than a large pack. Wire
  slicing into context.py selection rule 4 (replacing the P14 stub) and into module-*.md
  cache generation.
  `vibe context --for-fix` produces the repair pack: phase contract + failing test +
  failure_excerpt + the diff since the phase's base sha + only the sliced functions the diff
  touched. Nothing else. Target under 4 KB. A red gate is followed by this, not by re-reading
  the source.
Gate: scripts/gate --phase 15   (must exit 0)
Mock: nothing — slicing runs against this repo's own modules and against long fixture files
  in tmp_path
Out of scope: language servers, tree-sitter, any dependency (invariant 5)
Accept: slicing a 1200-line Python file for one function yields under 60 lines and still
  imports cleanly under ast.parse; a repair pack for a single failing test fits in 4 KB;
  every non-Python fallback is visible in the header, never silent
