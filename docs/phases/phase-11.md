# Phase 11 — vibe-init rewrite and the skill surface
Read: plugins/vibe-kit/skills/vibe-init/SKILL.md, plugins/vibe-kit/skills/next/SKILL.md,
  vibe/
Build: `vibe init` doing the mechanical scaffold — contracts, phases, state, governance,
  policy, git hooks, shims, and a scripts/gate stub in the project's language.
  vibe-init/SKILL.md keeps the 6-question interview and the approval-before-writing step,
  then *calls* `vibe init` instead of hand-writing files: the interview stays in the model,
  the scaffolding leaves it. Add Q7 "Human approval — off, on, or signed?" defaulting to off,
  and Q8 "Token budgets and model routing — off, advisory, or enforced?" defaulting to
  advisory. Scaffold docs/cache/ plus a .gitignore entry for docs/evidence/*.log. New
  skills/approve/SKILL.md that only ever *reports* pending approvals and tells the human what
  to run — it must never invoke `vibe approve`. Rewrite next/SKILL.md for the new state values
  and change its shape: it runs `vibe context --phase NN` and points at the pack instead of
  describing the phase.
  Every SKILL.md written or touched here must come in under resident_limits.skill_md_lines
  (60). The interview belongs in the skill, the scaffolding belongs in `vibe init`, and
  neither belongs in both.
Gate: scripts/gate --phase 11   (must exit 0)
Mock: nothing — `vibe init` scaffolds real fixture projects in tmp_path and the result is
  gated
Out of scope: phase packs (P13); `vibe context` itself (P14) — next/SKILL.md may reference
  the command before it exists only if the skill degrades cleanly when it exits 3
Accept: a fresh project scaffolds in one command with governance wired; `vibe doctor` in that
  fresh project passes; no SKILL.md exceeds its cap
