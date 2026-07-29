# vibe-kit

**A build protocol for AI coding agents, and the stdlib-only CLI that enforces it.**

Not a framework, not an agent, not a server. A discipline layer that sits between you and
whatever agent you already use. The thesis is one sentence: *prose instructions to an LLM decay
over a long session; hooks, schemas, and scripts don't* — so every rule that can be mechanical
is made mechanical, and the model is never asked to remember it.

<!-- TODO: record asciinema of init→gate fail→context→pass -->

---

## Install

```bash
pipx install vibe-kit                          # the CLI, on your machine, like git
/plugin marketplace add Teljo/vibe-kit         # in Claude Code: the guard hook + skills
/plugin install vibe-kit@vibe-kit-marketplace
```

Full walkthrough, including the `~/.claude/CLAUDE.md` backstop rule and starter packs, in
[`INSTALL.md`](INSTALL.md). Python 3.9+. No dependencies, ever.

## The daily loop

```bash
vibe init                  # once per project: interview, contracts, phase files, gate
vibe status                # phase, status, gate, deviations — ~300 tokens, never the raw state
vibe context --phase 07    # the pack the agent reads: Read: line, sliced, deterministic
scripts/gate --phase 07    # the one thing that must exit 0
vibe approve 07            # yours, not the agent's — it is blocked from running this
```

## Enforcement tiers

Three layers, weakest to strongest. Each is listed with how it is bypassed, because a
protection whose limits are hidden is worse than one whose limits are known.

| Tier | Mechanism | Cost | Bypass |
|---|---|---|---|
| 0 — prose | `AGENTS.md`, 38 lines | every session, forever | the model forgetting at turn 40 |
| 1 — guard hook | `PreToolUse` exits 2: blocks reads outside the phase's `Read:` line, blocks writes to governance files unconditionally | **zero tokens** | `VIBE_GUARD=off` |
| 2 — git hooks | `pre-commit` / `pre-push` / `prepare-commit-msg` from `vibe hooks install` | zero tokens | `--no-verify` |
| 3 — CI | `.github/workflows/vibe.yml` — `vibe verify` + `scripts/gate` on every PR | zero tokens | only your branch protection rule |

Tiers 1–3 cost nothing at rest (invariant 7) and say the same thing at turn 400 as at turn 4.
Tier 3 is the only one not locally bypassable — and that is a property of your branch protection
settings, not of this code. **The guard hook is a discipline mechanism, not a security
boundary**; see [`SECURITY.md`](SECURITY.md).

## What defines a project

Four artifacts, and nothing else:

| File | What it is | Who writes it |
|---|---|---|
| `docs/phases/phase-NN.md` | Read / Build / Gate / Mock / Out of scope, ~20 lines | you, before any code |
| `docs/contracts/` | shapes as code, byte-stable after Phase 01 | you, once |
| `docs/state.json` | machine state, capped ~300 tokens | scripts append, the model only reads |
| `docs/decisions.md` | append-only rationale | appended, never edited |

`state.json` is capped by construction rather than by request: you cannot bloat what you cannot
hand-write. Append-only `decisions.md` is what keeps a prompt-cache prefix byte-stable.

## Docs

| | |
|---|---|
| [`INSTALL.md`](INSTALL.md) | install, starter packs, CI, verifying the guard |
| [`AGENTS.md`](AGENTS.md) | the session protocol itself — the portable core |
| [`docs/invariants.md`](docs/invariants.md) | the 13 invariants. 26 lines. The actual product |
| [`docs/contracts/cli.md`](docs/contracts/cli.md) | command contract and exit codes |
| [`docs/codes.md`](docs/codes.md) | the G/D/E output line grammars |
| [`vibe-kit-usage-plan.md`](vibe-kit-usage-plan.md) | day-to-day operations manual |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | the three kinds of change, and the rejected-proposals table |
| [`docs/meta-improvement.md`](docs/meta-improvement.md) | paste-able prompt for auditing and extending the protocol |
| [`docs/archive/BUILD_PLAN.md`](docs/archive/BUILD_PLAN.md) | historical construction record. Not session input |

17 subcommands. Uniform exit codes: **0** success, **1** check failed, **2** blocked by
governance, **3** misconfiguration.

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

## When NOT to use this

Adoption isn't free. Skip it if:

| Situation | Use instead |
|---|---|
| Under ~10 phases, one or two sessions | `AGENTS.md` alone |
| Single tool, single machine, short-lived repo | `AGENTS.md` alone |
| Exploratory prototyping where the spec *is* the unknown | Nothing. Explore first, adopt at the rewrite |
| No gate command exists or is possible | Fix that first — the gate is load-bearing |

The kit pays for itself when sessions outnumber your memory of what happened in them.

## Cost of adoption

- One interview (~10 min) per project.
- Writing contracts and phase files up front, before any code — the real cost.
- A working gate command. If you can't answer "what must exit 0," the protocol has nothing to
  stand on.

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

## On the efficiency claim

**The token savings are unmeasured.** Invariant 13 requires that claims are measured or marked
unmeasured, and no controlled A/B build has been run, so this one is marked. What exists today:
`vibe report --efficiency` emits every metric as `{value, unit, source, note}` with `source`
either `measured` or `unmeasured`, and three of them (`context_selection_ratio`,
`cache_hit_rate`, `hook_block_rate`) are hardcoded `unmeasured` because nothing collects the
underlying data yet. Byte and file counts are labelled as proxies wherever they appear.

The mechanical claims are checkable and not the same thing: the guard hook loads zero tokens
into context, `state.json` is capped at ~300 tokens by construction, and the pack layout is
deterministic so a repeated read has a byte-identical prefix. Whether that nets out to fewer
tokens per approved change on your project is exactly what has not been measured.
[`docs/meta-improvement.md`](docs/meta-improvement.md) specifies the experiment.

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md), and the adopted/rejected proposals table it points
at. If your idea is in that table, the burden is new evidence, not a restatement.

## License

[MIT](LICENSE).
