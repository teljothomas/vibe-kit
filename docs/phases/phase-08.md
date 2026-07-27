# Phase 08 — Git hook tier (the multi-tool enforcement layer)
Read: plugins/vibe-kit/templates/githooks/, vibe/governance.py, vibe/state.py
Build: vibe/githooks.py — `vibe hooks install|uninstall`, writing to .git/hooks/ and chaining
  to any pre-existing hook rather than clobbering it. pre-commit: refuse when a pending
  amendment exists, when protected paths are modified without a verifying signature, or when
  policy requires an approval that is absent. pre-push: refuse to push a phase whose state is
  not approved. Every refusal prints one line and the exact command to resolve it.
Gate: scripts/gate --phase 08   (must exit 0)
Mock: fixture repos in tmp_path with pre-existing hooks, to prove chaining does not clobber
Out of scope: CI (P13)
Accept: governance binds in Codex, Cursor, Aider, and a bare terminal — no Claude Code
  required. `vibe hooks install` on this repo makes doctor's hooks check PASS. Document
  --no-verify as a known bypass that P13's CI check closes.
