# Phase 03 — CLI skeleton: `status` and `doctor`
Read: docs/contracts/cli.md, vibe/state.py, vibe/governance.py
Build: vibe/cli.py argparse tree covering every subcommand in docs/contracts/cli.md
  (status, gate, approve, reject, verify, report, hooks install|uninstall, shims,
  doctor, init) plus the existing --version. Every subcommand other than status and
  doctor exits 3 with "not implemented in this phase" — no logic borrowed from later
  phases. `vibe status`: one screen, <=15 lines, reads docs/state.json via
  vibe/state.py and shows phase, status, gate result (from the last log entry, or
  "not yet run"), pending approval, and active/resolved deviation counts.
  vibe/doctor.py: checks Python version, guard.py reachable
  (plugins/vibe-kit/scripts/guard.py present), scripts/gate present, git repo
  present, signing configured (governance signers_file present), git hooks
  installed (.git/hooks/pre-commit present), and the resident-instruction budget
  (AGENTS.md <=40 lines, CLAUDE.md <=20 lines, every SKILL.md <=60 lines, using
  governance efficiency.resident_limits when present, else the invariant-10
  defaults) — prints one PASS/WARN/FAIL line per check, exits 1 if any check is
  FAIL, 0 otherwise.
Gate: scripts/gate --phase 03   (must exit 0)
Mock: nothing — doctor and status run for real against this repo and against
  fixture repos in tmp_path
Out of scope: gate/approve/report internals (P04-P06, P12); git hook install
  logic itself (P08) — doctor only detects, it does not install
Accept: `vibe doctor` on this repo reports honestly, including what is not yet
  built; `vibe status` stays within 15 lines; every unimplemented subcommand exits 3
  with a clear message instead of a traceback or a silent no-op
