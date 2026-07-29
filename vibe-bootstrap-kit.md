# VIBE-KIT — Self-Installing Build Discipline for Any AI Coding Agent

One protocol, tiny per-tool shims. Any vibe-coding prompt in any agent triggers a prerequisite
interview + scaffold **before a single line of code is written**. Keep this file in a template
repo; every shim points here.

---

## 0. THE RULE (paste into every tool's global config)

```
If this repo has no docs/state.json, do NOT write code, do NOT explore the repo.
Run VIBE-INIT: ask the 6 init questions in ONE message, wait for answers
(the user may answer "auto" to any question — then you decide and record the
decision in docs/decisions.md), scaffold the structure in VIBE-KIT §2,
then say: "Scaffold ready. /clear and say `next` to start Phase 0."
If docs/state.json exists: read it + docs/phases/phase-{N}.md only, and follow AGENTS.md.
```

---

## 1. VIBE-INIT — the interview (one message, 6 questions)

1. **Build what?** One paragraph + what "done" looks like for v1.
2. **Stack + hard constraints?** Or "auto" — agent picks, justifies in ≤3 lines, locks it.
3. **Phases.** Agent proposes 5–15 shippable slices for approval *before* writing phase files.
4. **Gate per phase.** What command must exit 0? (tests, build, lint, smoke script)
5. **Mock boundaries.** What's faked, and at which phase do real APIs/keys enter?
6. **Non-negotiables.** Banned deps, style, security, per-phase budget cap, model routing
   (mechanical → cheap model, design → strong model).

"auto" is a valid answer to everything except Q1.

---

## 2. Scaffold (generated after answers)

```
docs/
  contracts/
    models.pyi | models.d.ts   # shapes AS CODE — agent copies verbatim, never translates prose
    routes.yaml                # OpenAPI fragment
    tree.txt                   # flat repo layout — verified, not explored
  phases/
    phase-00.md ... phase-NN.md  # ONE file per phase; each has a Read: line naming exact files/sections
  decisions.md                 # append-only rationale. Contracts stay byte-stable → prompt-cache hits
docs/state.json                # machine state (schema §3). Scripts append; model only reads
scripts/gate.*                 # ONE implementation: a script in a language the project already
                               # depends on, OR a compiled binary in the project's own language.
                               # Go/Rust projects should NOT take a Node/Python dep for the gate.
scripts/gate.ps1 / gate.sh     # 2-line OS shims that exec the above. Never fork the logic.
scripts/guard.ps1 / guard.sh   # same pattern
AGENTS.md                      # session protocol (§4) — the cross-tool standard file
```

Phase file template (~20 lines max):

```markdown
# Phase 07 — <name>
Read: docs/contracts/models.pyi, docs/contracts/routes.yaml §posts
Build: <exact deliverables>
Gate: scripts/gate.ps1 -phase 07   (must exit 0)
Mock: <what is faked in this phase>
Out of scope: <explicit exclusions>
```

**Amendments.** Plans meet reality; the phase file is allowed to change. Split by blast radius so
you never deadlock at 2am waiting on yourself:

- **Narrowing** (dropping scope, splitting a phase, correcting a Read: line) — agent edits the
  phase file directly, appends one line to `decisions.md`. No approval, no blocking.
- **Expanding, or touching `docs/contracts/`** — agent writes `phase-{N}-amend.md` and stops.
  The gate refuses to pass while that file exists. Approve by merging it, or say `approve amend`.

Contract edits break byte-stability and therefore prompt caching. If contracts change more than
once or twice a build, the phase plan was wrong — fix the plan, not the contract.

---

## 3. state.json schema — state as data, not prose

```json
{
  "phase": "07",
  "status": "in_progress",
  "log": [
    { "phase": "06", "gate": "14/14", "deviations": [], "commit": "abc1234" },
    { "phase": "05", "gate": "11/11", "deviations": ["rate-limit fallback added"], "commit": "def5678" }
  ],
  "active_deviations": ["TikTok scope limited to upload-only"],
  "resolved_deviations": ["rate-limit fallback added"],
  "next": "wire scheduler to queue"
}
```

Rules: the gate script appends the log entry on pass — the model never writes prose here.
State read cost is capped at ~300 tokens forever. If you want a human view, generate
STATE.md *from* this JSON; never hand-edit it.

---

## 4. AGENTS.md — session protocol (body)

```markdown
# Session Protocol

## Enforced mechanically where the tool supports it
Hooks/guards may block these. Do not restate or argue with them; a block is a fact, not feedback.
- Read ONLY: docs/state.json + docs/phases/phase-{N}.md (+ files on its Read: line). Nothing else.
- Gate: run scripts/gate. Read exit code, then at most:
  `FAIL phase-07 unit/auth:42 — expected 200, got 401`
  One line. No stack traces, no full test output. Re-run to see more, don't dump more.

## NOT enforced — you are the only thing enforcing these
Nothing will stop you from breaking these. Breaking them is how the build degrades.
- Write final code once. Edits are targeted diffs. No stubs, no full-file rewrites.
- Need a file that is NOT on the Read: line? That is the sanctioned path, not a violation:
  dispatch a subagent to read it and return ≤10 lines. Cost is bounded, main context stays clean.
  If the phase genuinely needs that file every time, the phase spec is wrong — amend the
  Read: line (§2) rather than repeating the lookup.
- Exploration, log-reading, verification → same rule. Never paste raw logs here.
- On pass: gate script appends the log entry to docs/state.json. Commit with a one-line message.
- Reply format: built / gate result / next. ≤5 lines. Stop.
- /clear (or fresh session) between phases.
```

---

## 5. Per-tool shims

### Claude Code (also covers Cowork / Claude Desktop — skills and settings are shared)

**`~/.claude/CLAUDE.md`** — paste THE RULE (§0). 8 lines, applies to every project.

**`~/.claude/commands/vibe.md`** — slash command so `/vibe` runs the interview explicitly:

```markdown
Run VIBE-INIT from the vibe-kit template: ask the 6 questions in one message,
accept "auto" answers, then scaffold §2 and stop before writing any product code.
```

**`~/.claude/settings.json`** — hooks = zero-token, deterministic enforcement of the rules
the original strategy pays tokens to state in prose:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "pwsh -File scripts/guard.ps1" }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          { "type": "command", "command": "pwsh -File scripts/gate.ps1 -quick" }
        ]
      }
    ]
  }
}
```

`guard.ps1` reads the hook JSON from stdin, blocks `find|grep|tree|cat`-style exploration
outside the phase's Read list by exiting **2** (exit 2 = block + reason fed back; exit 1 blocks
nothing). `gate.ps1 -quick` lints/typechecks every write automatically — the model never
"forgets" to run the gate again. Optional: bundle CLAUDE.md rule + /vibe command + hooks as one
**plugin** for one-command install on any machine.

### Cursor

- **User Rules** (global, Settings → Rules): paste THE RULE.
- VIBE-INIT writes `.cursor/rules/session.mdc` with `alwaysApply: true` containing §4, plus
  phase-scoped rules using `globs:` so contract rules load only when matching files are touched.

### Antigravity

- `/learn` THE RULE once → persisted as a workspace rule.
- Load `docs/contracts/` as **Knowledge Items** (cheaper than full file reads).
- §4 goes in as a rule; phases stay as files.

### Any other / future tool

`AGENTS.md` is the fallback — most agents (Codex, Amp, Gemini CLI, etc.) read it natively.
Because §4 lives there, a new tool needs zero setup beyond THE RULE if it supports global rules.

---

## 6. Distribution — write once, inherit everywhere

Keep this kit as a GitHub **template repo** (`vibe-kit`):

```
gh repo create myproj --template teljothomas/vibe-kit --private --clone
# or: npx degit teljothomas/vibe-kit myproj
```

Shims are 3–10 line pointers. Update the protocol in one place; every tool and every new
project inherits it.

---

## 7. Upgrades over the original strategy (what this kit adds)

| # | Upgrade | Replaces | Why it wins |
|---|---|---|---|
| 1 | Hooks (rules-as-code) | Prose rules like "no exploratory reading" | 0 tokens, 100% compliance, can't be forgotten |
| 2 | state.json + script appends | STATE.md + archiving discipline | Bloat impossible by construction; ~300-token reads forever |
| 3 | Subagent quarantine | "No exploratory reading" ban | Exploration allowed but context is throwaway; main thread stays clean |
| 4 | Byte-stable contracts + decisions.md | Editing CONTRACTS.md mid-build | Prompt caching: repeated spec reads at ~10% cost |
| 5 | Model routing per phase class | One model for everything | Mechanical phases on cheap models; spend drops without token changes |
| 6 | AGENTS.md + template repo | Per-tool manual setup | Protocol is portable and self-installing |

---

## 8. v2 proposals — adopted / rejected

| Proposal | Verdict |
|---|---|
| Cross-platform gate/guard | **Adopted, modified** — one implementation + OS shims, not two forks that drift |
| Phase amendment process | **Adopted, modified** — scoped by blast radius; narrowing never blocks |
| `resolved_deviations` | **Adopted** as-is |
| Structured gate output | **Adopted, trimmed** — dropped the `suggestion` field: a shell script can't diagnose "missing token check", so it's either hardcoded noise or an LLM inside your deterministic layer |
| `.vibe-deviation` self-authorized reads | **Rejected** — the agent writes the permission slip it then presents to the guard. That is not a guard. Subagents already solve the deadlock without the loophole |
| `preview.md` dry-run | **Rejected** — §1 Q3 already gates the phase plan on approval in chat. Same gate, extra file |
| `deviations.log` file | **Rejected as scaffold** — derived state that can go stale. Make it `gate --render` output, like STATE.md |
| Contract backward-compat checker | **Deferred** — writing one is its own project, and frequent contract churn is a symptom to fix, not tooling to buy |

**Watch the meta-cost.** `AGENTS.md` is read every single session. v2's version is roughly double
the length, and its exception clauses are exactly the kind of prose the hooks exist to replace.
Every rule you add there is a permanent per-session tax and one more thing to be partially obeyed.
Prefer: enforce in a hook, or delete.
