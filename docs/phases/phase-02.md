# Phase 02 — Guard hardening
Read: plugins/vibe-kit/scripts/guard.py, docs/contracts/governance.schema.json
Risks: vibe/governance.py, plugins/vibe-kit/hooks/hooks.json
Build: extend guard.py — (a) block Write/Edit/NotebookEdit targeting a protected_paths
  glob, read from docs/governance.json and falling back to the v1 default list when
  absent; (b) block Bash invocations of `vibe approve`, `vibe reject`, or
  `vibe hooks uninstall`; (c) add an optional Risks: line to the phase-file format,
  additive to Read: for allowed-path purposes only — it can never exempt a path from
  the protected-path write block; (d) keep every v1 read-scope behavior (Read/Glob/
  Grep, Bash explorer commands, subagent exemption, non-vibe-repo no-op) unchanged.
  The two governance checks above apply unconditionally — no subagent exemption —
  because invariant 2 makes no exception for subagents. Register Write/Edit/
  NotebookEdit in plugins/vibe-kit/hooks/hooks.json's PreToolUse matcher so the new
  checks actually fire. tests/phase02/test_guard.py: fixture-driven hook-payload
  tests, >=16 cases across allow/block/subagent-exemption/non-vibe-repo-no-op.
Gate: scripts/gate --phase 02   (must exit 0)
Mock: nothing — guard.py runs for real against fixture repos in tmp_path
Out of scope: git hooks (P08)
Accept: guard still no-ops outside a vibe-kit repo; the agent cannot write
  docs/governance.json, even via a subagent or a Risks: line naming it; `vibe
  approve`/`vibe reject`/`vibe hooks uninstall` are blocked from Bash
