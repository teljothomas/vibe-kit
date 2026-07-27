# Phase 04 — `vibe gate`, evidence ledger, deviations
Read: docs/contracts/evidence.schema.json, vibe/state.py,
  plugins/vibe-kit/templates/gate.py
Build: vibe/gitutil.py — diffstat, HEAD sha, changed files, trailer read/write, all via
  subprocess on git. vibe/evidence.py — build and write the evidence contract.
  `vibe gate`: block on a pending phase-NN-amend.md → run `scripts/gate --phase NN` →
  capture exit code and the one line → compute diff → detect deviations by comparing
  changed files against the phase file's `Build:` line → write evidence → advance
  in_progress → gated → populate active_deviations. Shrink
  plugins/vibe-kit/templates/gate.py to the checks-only contract (no state write, no
  amendment check).
  The evidence compressor lands here, not later: full gate output goes to
  docs/evidence/phase-NN.log (add to .gitignore); the <=400-char failure_excerpt is
  extracted deterministically — first line matching FAIL|ERROR|assert|Traceback, plus its
  file:line — and stored in gate.output_line, replacing scripts/gate's own <=160-char line
  for the JSON evidence (the short line still goes to stdout per AGENTS.md). tokens/context/
  efficiency blocks have no home in evidence.schema.json (additionalProperties: false
  throughout) and are not added here — see decisions.md; a dedicated amendment lands them
  when P14-P17 need them.
Gate: scripts/gate --phase 04   (must exit 0)
Mock: nothing — gate runs for real against this repo and against fixture repos in tmp_path
Out of scope: approval (P05, P06), policy and secrets (P09), populating the additive
  evidence blocks with real values (P14-P17)
Accept: the previously-dead active_deviations/resolved_deviations fields are populated; a
  red gate writes evidence and leaves state at in_progress; a gate producing 4000 lines of
  pytest output still yields an evidence file under 8 KB, asserted by a test
