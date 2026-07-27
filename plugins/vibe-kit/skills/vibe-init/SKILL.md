---
name: vibe-init
description: Set up spec-first build discipline before writing any code.
when_to_use: Trigger phrases include build me an X, create an app that, make a tool for, lets build, scaffold a project.
allowed-tools: Read Write Bash(mkdir *) Bash(git init *) Bash(vibe init *)
---

# VIBE-INIT

State check: !`test -f docs/state.json && echo SCAFFOLDED || echo NOT_SCAFFOLDED`

If SCAFFOLDED: stop. Tell the user the repo is already set up and to say `next`.
If NOT_SCAFFOLDED: do not write product code, do not explore the repo. Run the interview below.

## Step 1 — Ask all EIGHT in ONE message. Then stop and wait.

1. **Build what?** One paragraph, plus what "done" looks like for v1.
2. **Stack + hard constraints?**
3. **Phases** — I'll propose 5–15 shippable slices for your approval.
4. **Gate per phase** — what command must exit 0? (tests, build, lint, smoke)
5. **Mock boundaries** — what's faked, and which phase brings in real APIs/keys?
6. **Non-negotiables** — banned deps, style, security.
7. **Human approval** — off, on, or signed? (default off)
8. **Token budgets and model routing** — off, advisory, or enforced? (default advisory)

`auto` is a valid answer except Q1. Decide `auto`s, justify in ≤3 lines in `docs/decisions.md`.

## Step 2 — Propose the phase plan in chat. Get approval before writing files.

Each phase must be independently shippable and gateable. Name what's out of scope.
Do not write phase files until the user approves the list.

## Step 3 — Scaffold

Call vibe init to generate scaffolding:

```bash
vibe init --template-dir ${CLAUDE_SKILL_DIR}/../../templates/ --human-approval <Q7> --token-budget <Q8>
```

Then write:
docs/contracts/          shapes AS CODE (.pyi / .d.ts / routes.yaml) — never prose
docs/phases/phase-NN.md  one per phase, ~20 lines, from templates/phases/phase.md
docs/decisions.md        append-only rationale

Contracts must be byte-stable after this point. Corrections go in `docs/decisions.md`.

## Step 4 — Stop

Say exactly: `Scaffold ready. /clear, then say "next" to start Phase 00.`
