# Phase 07 — Attribution and commit trailers
Read: vibe/gitutil.py, vibe/evidence.py
Build: vibe/attribution.py — detect client and model from the environment (CLAUDECODE,
  CLAUDE_MODEL, CURSOR_*, AIDER_*, GIT_AUTHOR_*), degrading to {"client": "unknown"} rather
  than guessing. plugins/vibe-kit/templates/githooks/prepare-commit-msg appends trailers:
  Phase:, Gate:, Agent:, Approved-by:. Trailers are parsed back by gitutil.trailers(sha)
  for P12. The agent block of evidence is populated from attribution.
  docs/contracts/session.md — the reply form of AGENTS.md written down as a contract, so
  P17's rework metric can be computed from it. Note: this adds a file under
  docs/contracts/, which invariant 6 freezes after P01 — write phase-07-amend.md first and
  stop, per AGENTS.md. Do not skip the amendment because the file is new rather than edited.
Gate: scripts/gate --phase 07   (must exit 0)
Mock: environment variables per-test; a fixture repo in tmp_path for trailer round-trips
Out of scope: installing the hook (P08)
Accept: `git log --grep "Agent: "` returns attributable history; unknown clients are
  labelled unknown, never invented; a trailer written by the hook parses back identically
