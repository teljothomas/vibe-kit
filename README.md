# vibe-kit

A build protocol for AI coding agents. One spec, tiny per-tool shims, self-installing on the
first vibe-coding prompt. See `vibe-bootstrap-kit.md` for the protocol itself.

**v2.0** — the CLI (`vibe status|gate|approve|reject|verify|report|hooks|shims|doctor|init`),
the guard hook, the git hook tier, and starter packs for `nextjs-app`, `fastapi-service`, and
`cli-tool` are built and tested (see `docs/evidence/`, `docs/state.json`). `INSTALL.md` walks
through installing the plugin; `vibe-kit-usage-plan.md` is the day-to-day operations manual.

---

## Why not just use AGENTS.md alone?

Fair question — `AGENTS.md` gets you most of the way, and if it's enough for your project you
should stop there. It fails on exactly four things, all of which show up only at scale.

**1. Stated rules decay; enforced rules don't.**
A rule at the top of context is followed at turn 3 and forgotten at turn 40. This isn't a
model defect, it's attention over a long window. A `PreToolUse` hook that exits 2 blocks the
call at turn 400 identically to turn 4, and costs zero tokens to keep saying so.

**2. A prose state file can only ask to stay small.**
`AGENTS.md` can say "keep STATE.md compact." Nothing makes that true. Session-notes files grow
monotonically — 100KB / ~25K tokens loaded into every session is a normal 30-phase outcome.
`state.json` written by the gate script instead of the model caps state at ~300 tokens by
construction. You can't bloat what you can't hand-write.

**3. You can't un-read a log.**
"Never paste raw logs" is unenforceable after the fact: once 2,000 lines of stack trace are in
context, they're in context for the rest of the session and every cache miss thereafter.
Subagent quarantine makes the separation physical — the dirty context is discarded, ≤10 lines
come back.

**4. Prompt caching needs byte-stability, which is a property of contracts, not instructions.**
Repeated spec reads hit cache at roughly 10% cost only if the prefix is identical. That's a
decision about where edits are allowed to land (`decisions.md`, append-only), and no amount
of `AGENTS.md` prose creates it.

`AGENTS.md` is still the portable core of this kit — §4 of the spec lives there, and it's the
only thing a brand-new agent needs. The rest is what you add when the honor system stops
scaling.

---

## When NOT to use this

Adoption isn't free. Skip it if:

| Situation | Use instead |
|---|---|
| Under ~10 phases, one or two sessions | `AGENTS.md` alone |
| Single tool, single machine, short-lived repo | `AGENTS.md` alone |
| Exploratory prototyping where the spec *is* the unknown | Nothing. Explore first, adopt at the rewrite |
| No gate command exists or is possible | Fix that first — the gate is load-bearing |

The kit pays for itself when sessions outnumber your memory of what happened in them.

---

## Cost of adoption

- One interview (~10 min) per project.
- Writing contracts and phase files up front, before any code — the real cost.
- A working gate command. If you can't answer "what must exit 0," the protocol has nothing to
  stand on.

---

## Human gate

`docs/governance.json`'s `human_gate` switch: `off` (default) → `on` (approval file) →
`signed` (verified SSH git signature). In `on` mode, `vibe approve`/`vibe reject`
refuse when common agent/IDE environment markers (`CLAUDECODE`, `CLAUDE_*`, `CURSOR_*`,
`AIDER_*`, `REPL_*`) are set or stdin isn't a TTY, overridable only with `--i-am-human`
plus a typed confirmation.

This is best-effort, not a guarantee — environment markers are a speed bump an agent
could unset, and detection is heuristic. It stops accidents, not a determined bypass.
`signed` mode, which binds the approval to a verified SSH git signature
(`vibe approve NN --sign`, checked against `docs/governance.json`'s `signers_file` via
`git verify-tag`), is the actual guarantee: an agent with no configured private key
cannot produce an approval that verifies.

---

## Install

Install vibe-kit as a Claude Code plugin — see `INSTALL.md` for the full walkthrough
(`/plugin marketplace add`, `/plugin install`, the CLAUDE.md backstop rule). Then paste THE
RULE (§0 of the spec) into your agent's global config once, per machine, for tools that don't
read plugin manifests. Every future project inherits it.

Starting a new project in a stack with a starter pack (`nextjs-app`, `fastapi-service`,
`cli-tool` — under `plugins/vibe-kit/templates/packs/`) gets you a `policy.yaml` with
`token_budget`/`models`/`module_roots` already filled in and a native `gate` in the stack's
own language, on top of the interview `vibe-init` runs regardless of stack.

---

## Contributing / proposals

Read §8 of the spec first. It records what was proposed and rejected, with reasons. If your
idea is in that table, the burden is on new evidence, not a restatement.
