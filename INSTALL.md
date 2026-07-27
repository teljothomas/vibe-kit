# Install

```bash
/plugin marketplace add <you>/vibe-kit
/plugin install vibe-kit@vibe-kit-marketplace
```

Then add the 8-line backstop to `~/.claude/CLAUDE.md` (covers the case where skill
description-matching misses):

```
If this repo has no docs/state.json, do NOT write code and do NOT explore the repo.
Invoke the vibe-kit:vibe-init skill instead.
If docs/state.json exists, follow AGENTS.md and read only the current phase's Read: line.
```

Verify: `claude plugin validate ./plugins/vibe-kit` then `claude plugin details vibe-kit`.

## What installs where

| Component | Fires | Cost |
|---|---|---|
| `vibe-init` skill | model-invoked on build requests in an un-scaffolded repo | description only, until invoked |
| `next` skill | you type `/vibe-kit:next` | description only, until invoked |
| `explorer` agent | when the guard blocks a read | description only, until dispatched |
| guard hook | every Bash/Read/Grep/Glob | zero tokens |
| post-write hook | every Write/Edit | zero tokens |

## The gate is yours

`templates/gate.py` is a reference, not a dependency. Rewrite it in the project's own
language and keep the contract: `--phase NN` / `--quick`, exit 0 on pass, one line of
output, appends to `docs/state.json` on pass, blocks on a pending `-amend.md`.

Never add a Node or Python dependency to a Go or Rust project just to run the gate.

## Verify the guard on your machine

The subagent-exemption key in the hook payload is the one thing that varies by Claude
Code version. Confirm it once:

```bash
claude --debug   # dispatch the explorer agent, watch the guard's stdin payload
```

If subagent reads are being blocked, set `VIBE_GUARD=off` in the subagent's environment
or add the key your version uses to `in_subagent()` in `scripts/guard.py`.
