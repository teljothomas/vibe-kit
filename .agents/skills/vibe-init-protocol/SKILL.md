---
name: vibe-init-protocol
description: >
  Session entry-point for vibe-kit repos. If docs/state.json is missing,
  run VIBE-INIT (ask 6 init questions, scaffold). If it exists, read
  state.json + current phase file and follow AGENTS.md.
---

# VIBE-INIT Protocol

## Entry Gate

1. Check for `docs/state.json` in the workspace root.

### Path A — No `docs/state.json`

Do NOT write code. Do NOT explore the repo.

Run **VIBE-INIT**: ask the 6 init questions **in ONE message**, then wait
for answers. The user may answer "auto" to any question — decide yourself
and record each auto-decision in `docs/decisions.md`.

The 6 init questions are defined in `vibe-bootstrap-kit.md` §1.

After answers are collected, scaffold the structure per VIBE-KIT §2,
then say exactly:

> Scaffold ready. `/clear` and say `next` to start Phase 0.

### Path B — `docs/state.json` exists

1. Read `docs/state.json`.
2. Read `docs/phases/phase-{N}.md` for the current phase N.
3. Follow the rules in `AGENTS.md`.
