# Install

Two independent halves. The CLI works alone; the plugin is what adds tier-1 enforcement in
Claude Code.

## 1. The CLI

```bash
pipx install vibe-kit
vibe --version
```

Python 3.9 or newer. No dependencies — stdlib only, and that is an invariant, not a current
state of affairs.

**Install it on the machine, never in a project.** Invariant 3: `vibe` is a machine-level tool
like `git`. It does not belong in a project's `requirements.txt`, `pyproject.toml`,
`package.json`, or virtualenv, and a governed project must never need it installed for its own
gate to run — that is why `scripts/gate` is language-native and standalone.

`pipx` is the recommended route for exactly that reason: it gives you a `vibe` on your PATH
without putting the package inside any project's environment. `pip install --user vibe-kit`
works too. From a clone, `python -m vibe` is equivalent to `vibe` — same entry point.

## 2. The Claude Code plugin

```bash
/plugin marketplace add Teljo/vibe-kit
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
| `approve` skill | you ask to approve/review a phase | description only, until invoked — never runs `vibe approve` itself, it only tells the human what to run |
| `explorer` agent | when the guard blocks a read | description only, until dispatched |
| guard hook | every Bash/Read/Grep/Glob | zero tokens |
| post-write hook | every Write/Edit | zero tokens |

## Starter packs

`plugins/vibe-kit/templates/packs/{nextjs-app,fastapi-service,cli-tool}/` are pre-built
starting points for common stacks. Each ships:

- `policy.yaml` — the same subset `vibe`'s policy parser accepts everywhere, with
  `token_budget:`, `models:`, and `module_roots:` already filled in for that stack instead of
  left at generic defaults.
- `gate` — a native gate implementation in the stack's own language (Node for `nextjs-app`,
  Python for `fastapi-service` and `cli-tool`), following the same `--phase NN` / `--quick`,
  exit-0-on-pass, one-line-output contract as `templates/gate.py`. None of them install
  dependencies or touch the network to pass — they syntax-check source and run
  dependency-free tests, so the gate never needs the project's own venv/`node_modules` to
  exist first.
- `phases/phase-00.md` onward — a short starter phase set (scaffold → one feature → tests)
  demonstrating the stack's own gate in action. Extend it with your own phases the same way
  you would any vibe-kit project.

To use one: copy the pack's `policy.yaml` to `docs/policy.yaml`, its `gate` to `scripts/gate`,
and its `phases/*.md` into `docs/phases/`, on top of what `vibe init` scaffolds.

## CI — the tier-3 backstop

`.github/workflows/vibe.yml` runs `vibe verify` and `scripts/gate --phase <current>` on every
PR. Tier 1 is the guard hook, tier 2 is `vibe hooks install`'s pre-commit/pre-push pair — both
bypassable locally with `--no-verify`. CI is not: merging is only as unbypassable as the branch
protection rule that requires this workflow to pass. Copy it into new projects alongside the
pack files above; it needs no project-specific configuration beyond a Python interpreter.

`vibe doctor --strict` is the release-readiness check — every WARN that indicates an
incomplete install (missing git hooks, an over-budget resident file) becomes a FAIL. Signing
stays a WARN under `--strict`: it's the opt-in `signed` governance mode, not something a
default (`human_gate: off`) release is incomplete without.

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
or add the key your version uses to `in_subagent()` in `scripts/guard.py`. The same
workaround is documented in that function's docstring, next to the code you would change.

The failure mode is safe: a key this guard does not recognise means the explorer is held to
the phase's `Read:` line, not that governance is skipped. The governance checks never consult
`in_subagent()` at all, so no payload-key drift can turn a protected-path write into an allow.

## Other tools

Tier 1 (the blocking guard hook) exists only in Claude Code today. Tiers 2 and 3 —
`vibe hooks install` and the CI workflow — are tool-agnostic and are what bind governance in
Cursor, Aider, Codex, Windsurf, Continue, and a bare terminal. Run `vibe shims` to project
`AGENTS.md` into each tool's own config file:

| Tool | File `vibe shims` writes |
|---|---|
| Cursor | `.cursor/rules/session.mdc` |
| GitHub Copilot | `.github/copilot-instructions.md` |
| Aider | `CONVENTIONS.md` + `.aider.conf.yml` (a `read:` directive pointing at it) |
| Windsurf | `.windsurfrules` |
| Continue | `.continue/rules.md` |
| Codex, Amp, Gemini CLI | `AGENTS.md` itself — they read it natively |

`vibe shims --check` exits 1 when any of them has drifted from `AGENTS.md`.

### Porting the guard to Cursor — future work

Cursor has been adding hooks (`beforeShellExecution`, `beforeReadFile`) that could carry a
tier-1 port. It is **not** implemented here, deliberately: a guard that fails open is worse
than no guard, because users believe they are protected. Before uncommenting anything, verify
against current Cursor documentation that (a) the hook can return a *deny*, not just observe,
and (b) something equivalent to a subagent exists — read-scope enforcement deadlocks without
an escape hatch, which is exactly what `in_subagent()` provides in Claude Code.

```jsonc
// .cursor/hooks.json — SKETCH, NOT SUPPORTED. Verify the API before enabling.
// {
//   "hooks": {
//     "beforeShellExecution": [
//       { "command": "python plugins/vibe-kit/scripts/guard.py" }
//     ],
//     "beforeReadFile": [
//       { "command": "python plugins/vibe-kit/scripts/guard.py" }
//     ]
//   }
// }
```

The contract a port must satisfy is written out in
[`docs/meta-improvement.md`](docs/meta-improvement.md) §3: one JSON event on stdin, exit 0 to
allow, exit 2 with one line of reason on stderr to block, exit 0 on unparseable input, exit 0
when `docs/state.json` is absent, and `VIBE_GUARD=off` as the escape.

## Publishing a fork

`scripts/repo-setup.sh` configures a GitHub repo in one pass: topics, Discussions, branch
protection requiring the `gate` check, private vulnerability reporting, the version tag, and a
draft release. It defaults to a dry run and changes nothing until you pass `--apply`.

```bash
./scripts/repo-setup.sh            # show what it would do
./scripts/repo-setup.sh --apply    # do it
```

Branch protection is the step that matters. Tiers 1 and 2 are bypassable by design
(`VIBE_GUARD=off`, `--no-verify`); CI is the backstop, and CI is only as unbypassable as the
rule requiring it to pass. Without that rule the third tier does not exist.

To start a new project from this repo as a template:

```bash
gh repo create myproj --template Teljo/vibe-kit --private --clone
```
