# v2.2 Sprint Runbook — phases 18–27

Operator (human) loop. Every phase is one fresh session per AGENTS.md; this file is
never session input for the agent (invariant 7 — it costs zero tokens at rest).

Sprint 1 — caching core:   18 haiku · 19 sonnet · 20 sonnet · 21 haiku · 22 sonnet
Sprint 2 — feedback loops: 23 haiku · 24 sonnet · 25 sonnet · 26 haiku · 27 sonnet

Model ids: sonnet = claude-sonnet-5, haiku = claude-haiku-4-5-20251001. The `Model:`
line on each phase file is the routing decision; nothing in vibe reads it — apply it
with `/model` (or `claude --model …`) when launching the session.

Per phase NN:
1. `/clear` (fresh context), then `/model` per the phase file's `Model:` line.
2. Invoke the plugin's `next` skill — or paste: "Run `vibe status`, read
   docs/phases/phase-NN.md, build it per AGENTS.md."
3. The session ends at the <=5-line reply (built/gate/next) and a one-line commit.
4. Verify from a clean shell: the commit exists, `scripts/gate --phase NN` exits 0,
   `docs/evidence/phase-NN.json` was written.
5. Gating: this repo runs governance DEFAULTS (`human_gate: off` → auto-approve after a
   passing gate). To require approval for these phases, add `docs/governance.json`
   yourself (human edit — agent-unwritable) before starting sprint 1.

Escalation rule:
- haiku fails its gate twice in one session → `/clear`, rerun the same phase on sonnet.
  Never carry the failed session's context forward.
- sonnet fails twice → stop; narrow or split the phase file (edit + one decisions.md
  line per AGENTS.md), then rerun.

Dependencies — do not reorder:
- 18 before 20 (lock determinism assumes deterministic packs)
- 20 before 21 and 22 (both consume pack.lock)
- 19 before 25 (G-grammar gate line is parsed)
- 22 before 27 (context-log.jsonl is consumed)

Sprint boundaries: after 22 and after 27, run `vibe report --efficiency` and keep the
numbers — that report is P27's own input data, and the before/after pair is the measured
(not estimated) verdict on the sprint, per invariant 13.
