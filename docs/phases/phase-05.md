# Phase 05 — Human gate, file mode (`human_gate: on`)
Read: docs/contracts/approval.schema.json, vibe/state.py, vibe/evidence.py
Build: vibe/approvals.py — write and read the approval contract, compute evidence_sha256
  binding the approval to the exact evidence file. vibe/cli.py wires in `vibe approve NN`
  / `vibe reject NN --reason "…"` with human-presence detection: refuse with exit 2 when
  CLAUDECODE, CLAUDE_*, CURSOR_*, AIDER_*, or REPL_* markers are set or stdin is not a TTY,
  overridable only by explicit --i-am-human plus a typed confirmation. `vibe gate` now
  auto-advances gated to approved when human_gate is off (unchanged: still stops at gated
  when on/signed). `vibe status` shows the pending approval. Reject returns state to
  in_progress and records the reason.
Gate: scripts/gate --phase 05   (must exit 0)
Mock: environment markers and TTY state are faked per-test; nothing else
Out of scope: signatures (P06)
Accept: with the switch on, nothing advances past gated without an approval file; with it
  off, behavior is identical to P04. Document plainly in README that `on` mode is
  best-effort — environment markers are a speed bump, not a guarantee. P06 is the guarantee.
