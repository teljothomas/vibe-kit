# Invariants

Canonical home. Break any of these and the build is wrong. `BUILD_PLAN.md` §0 points here.

1. No server, no daemon, no MCP, no network calls. Files, git, and local scripts only.
2. The agent cannot approve its own work, nor disable the thing that says so.
   `docs/governance.json`, `docs/policy.yaml`, `docs/approvals/**` are unwritable by the agent
   at two independent layers (guard hook + git pre-commit).
3. `vibe` is a machine-level tool, never a project dependency. Like `git`.
4. `scripts/gate` stays language-native and dumb: run checks, exit 0/1, print one line.
   It never writes state — `vibe gate` does.
5. Stdlib only. No pip installs, no yaml library, no required external binaries.
6. Contracts in `docs/contracts/` are byte-stable after Phase 01. Changes need an amendment.
7. Zero tokens at rest. Nothing loads into an agent's context unless invoked.
8. Every refusal states the reason in one line. A block is a fact, not a conversation.
9. Never spend model tokens on what a script, hook, cache, schema, or test can settle
   deterministically. Anything that *could* be a prompt must be a script instead.
10. Resident instruction budget is a hard cap, checked by `vibe doctor`: `AGENTS.md` <= 40
    lines, `CLAUDE.md` <= 20, any `SKILL.md` <= 60, MCP tool descriptions <= 0 (no MCP).
11. One rule, one home. No governance rule stated twice. `AGENTS.md` holds protocol, the
    phase file holds task scope, hooks hold enforcement, `policy.yaml` holds limits.
12. Context is packed, never pasted. From P14 the agent reads a generated pack, not the repo.
    Anything not in it goes to the `explorer` subagent.
13. Efficiency claims are measured or marked unmeasured. No estimate dressed as a measurement:
    `null` + `source: "unmeasured"`. Byte/file proxies are always labelled as proxies.
