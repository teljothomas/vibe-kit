---
name: vibe-init
description: Set up spec-first build discipline before writing any code. Use at the START of any request to build, create, make, or scaffold an app, tool, site, service, script, or feature, when the repo has no docs/state.json. Runs a 6-question prerequisite interview and scaffolds contracts, phases, state, and gates.
when_to_use: Trigger phrases include build me an X, create an app that, make a tool for, lets build, scaffold a project, vibe code, start a new project.
allowed-tools: Read Write Bash(mkdir *) Bash(git init *)
---

# VIBE-INIT

State check: !`test -f docs/state.json && echo SCAFFOLDED || echo NOT_SCAFFOLDED`

If SCAFFOLDED: stop. Tell the user the repo is already set up and to say `next`.

If NOT_SCAFFOLDED: do not write product code, do not explore the repo. Run the interview below.

## Step 1 — Ask all six in ONE message. Then stop and wait.

1. **Build what?** One paragraph, plus what "done" looks like for v1.
2. **Stack + hard constraints?**
3. **Phases** — I'll propose 5–15 shippable slices for your approval.
4. **Gate per phase** — what command must exit 0? (tests, build, lint, smoke)
5. **Mock boundaries** — what's faked, and which phase brings in real APIs/keys?
6. **Non-negotiables** — banned deps, style, security, budget cap, model routing.

`auto` is a valid answer to anything except Q1. For each `auto`, decide, justify in ≤3 lines,
and record it in `docs/decisions.md`.

## Step 2 — Propose the phase plan in chat. Get approval before writing files.

Each phase must be independently shippable and gateable. Name what's out of scope.
Do not write phase files until the user approves the list.

## Step 3 — Scaffold

Templates are in `${CLAUDE_SKILL_DIR}/../../templates/`. Copy and fill:

```
docs/contracts/          shapes AS CODE (.pyi / .d.ts / routes.yaml) — never prose
docs/phases/phase-NN.md  one per phase, ~20 lines, from templates/phases/phase.md
docs/decisions.md        append-only rationale
docs/state.json          from templates/state.json, phase set to "00"
scripts/gate             a script in a language the project ALREADY depends on,
                         or a compiled binary in the project's own language.
                         Never add a Node/Python dependency just for the gate.
AGENTS.md                from templates/AGENTS.md, verbatim
```

Contracts must be byte-stable after this point — later changes break prompt caching.
Corrections go in `docs/decisions.md`.

## Step 4 — Generate shims for the user's other tools

Ask which they use, then write only those:
- **Cursor** → `.cursor/rules/session.mdc` with `alwaysApply: true`, body = AGENTS.md §Session Protocol
- **Antigravity** → tell them to `/learn` THE RULE and load `docs/contracts/` as Knowledge Items
- **Anything else** → `AGENTS.md` already covers it

## Step 5 — Stop

Say exactly: `Scaffold ready. /clear, then say "next" to start Phase 00.`
Write no product code in this session.
