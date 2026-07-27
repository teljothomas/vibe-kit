# vibe-kit v2 — Build Plan

Execution spec for Sonnet 5. Eighteen phases, each independently shippable and gateable.

**What v1 already is:** a Claude-Code-only plugin that blocks out-of-scope reads and runs a
project-defined gate. **What v2 adds:** a human approval gate with an on/off switch, an evidence
ledger, AI attribution, cryptographic approval, enforcement that works in *any* AI tool via
git hooks, and **token efficiency as an enforced property rather than a habit** — with no server,
no daemon, and no MCP.

Read `vibe-bootstrap-kit.md` for the protocol this implements. That file is the constitution;
this file is the construction sequence. Where they disagree, the bootstrap kit wins.

**Build status:** Phase 00 complete. Phase 01 in progress. Phases 02–17 open.
Sections §2.1–§2.6 are as agreed with Phase 01. §2.7–§2.11 are **additive**: every field they
introduce is optional with a default, so a Phase 01 implementation that has never heard of them
loads and validates unchanged, and no schema number moves. Absence is legal everywhere.

---

## 0. Invariants — break any of these and the build is wrong

1. **No server, no daemon, no MCP, no network calls.** Every capability is files, git, and local
   scripts. `vibe report` reads git history; it does not phone anywhere.
2. **The agent cannot approve its own work, and cannot disable the thing that says so.**
   `docs/governance.json`, `docs/policy.yaml`, and `docs/approvals/**` are unwritable by the
   agent at two independent layers (guard hook + git pre-commit).
3. **`vibe` is a machine-level tool, never a project dependency.** Like `git`. A Go project gets
   governance without acquiring Python in its manifest. Python is already required at machine
   level by `guard.py`, so this adds nothing new.
4. **`scripts/gate` stays language-native and stays dumb.** Its entire contract is: run the
   project's checks, exit 0 or 1, print one line. It no longer writes state — `vibe gate` does.
   This is a change from v1 and it is the point: projects should not reimplement evidence,
   policy, and amendment logic in Go.
5. **Stdlib only.** No pip installs, no yaml library (parse the policy subset by hand), no
   external binaries required. Optional integrations (`gitleaks`) degrade to skip when absent.
6. **Contracts in §2 are byte-stable after Phase 01.** Changes go through an amendment.
7. **Zero tokens at rest.** Nothing added here loads into an agent's context unless invoked.
8. **Every refusal states the reason in one line.** A block is a fact, not a conversation.
9. **Never spend model tokens on what a script, hook, cache, schema, or test can settle
   deterministically.** Tokens are for understanding intent, designing solutions, writing code,
   and judging ambiguous evidence. They are not for remembering rules, enforcing gates, tracking
   phase state, re-reading the repo, or restating instructions. Every feature in this plan that
   *could* be a prompt must be a script instead.
10. **Resident instruction budget is a hard cap, checked by `vibe doctor`.** `AGENTS.md` ≤ 40
    lines, generated `CLAUDE.md` ≤ 20 lines, any single `SKILL.md` ≤ 60 lines, every MCP-style
    tool description ≤ 0 (there is no MCP). Rules that do not fit go into the phase contract,
    which loads only for the phase that needs them.
11. **One rule, one home.** No governance rule may be stated in two places. `AGENTS.md` holds
    protocol, the phase file holds task scope, hooks hold enforcement, `policy.yaml` holds limits.
    Duplication is a `vibe doctor` finding, not a style preference — you pay for it every session.
12. **Context is packed, never pasted.** From P14 the agent reads a generated context pack; it
    does not browse the repository. Anything not in the pack goes to the `explorer` subagent, so
    exploration cost stays out of the main context.
13. **Efficiency claims must be measured or marked unmeasured.** Token counts are reported only
    from a source that actually produced them. Where no such source exists the field is `null`
    with `source: "unmeasured"` — never an estimate dressed as a measurement. Byte- and
    file-level proxies are always available and are labelled as proxies.

---

## 1. Target layout

```
vibe-kit/
├── .claude-plugin/marketplace.json          exists
├── plugins/vibe-kit/                        exists — extended in P02, P11
│   ├── .claude-plugin/plugin.json
│   ├── agents/explorer.md
│   ├── hooks/hooks.json
│   ├── scripts/{guard.py,guard.sh,guard.ps1,postwrite.sh}
│   ├── skills/{vibe-init,next,approve}/SKILL.md
│   └── templates/
│       ├── AGENTS.md, gate.py, state.json, governance.json, policy.yaml
│       ├── phases/phase.md
│       ├── githooks/{pre-commit,pre-push,prepare-commit-msg}
│       └── packs/{nextjs-app,fastapi-service,cli-tool}/
├── vibe/                                    NEW — the CLI, stdlib only
│   ├── __main__.py  cli.py  errors.py
│   ├── state.py  governance.py  evidence.py
│   ├── approvals.py  signing.py  attribution.py
│   ├── policy.py  secrets.py  githooks.py
│   ├── shims.py  report.py  doctor.py  gitutil.py
│   ├── context.py  cache.py  slice.py           NEW P14, P15 — the context packer
│   ├── budget.py  router.py                     NEW P16 — budgets and model routing
│   └── efficiency.py                            NEW P17 — metrics over the ledger
├── tests/                                   NEW — pytest, one module per phase
├── docs/                                    NEW — vibe-kit governs itself
│   ├── contracts/{state.schema.json,governance.schema.json,evidence.schema.json,
│   │              approval.schema.json,context_pack.schema.json,cli.md}
│   ├── phases/phase-00.md … phase-17.md
│   ├── phases/phase-NN.context.md               generated — the phase's whole world
│   ├── cache/{architecture.md,module-*.md,contracts.md,index.json}
│   ├── decisions.md  risks.md  governance.json  policy.yaml
│   └── state.json
├── scripts/gate                             NEW — vibe-kit's own gate (Python; dogfood)
├── BUILD_PLAN.md  README.md  INSTALL.md
├── vibe-bootstrap-kit.md  vibe-kit-usage-plan.md
```

---

## 2. Contracts — authoritative, transcribe verbatim in P01

### 2.1 `docs/state.json` (schema 2)

```json
{
  "schema": 2,
  "phase": "07",
  "status": "not_started|in_progress|gated|approved|rejected",
  "log": [
    {
      "phase": "06",
      "gate": "14/14",
      "deviations": [],
      "commit": "abc1234",
      "evidence": "docs/evidence/phase-06.json",
      "approved_by": "jack <j@x.com>",
      "approved_at": "2026-07-27T10:00:00Z",
      "signature": "vibe/phase-06/approved"
    }
  ],
  "active_deviations": [],
  "resolved_deviations": [],
  "next": "wire scheduler to queue"
}
```

`status` transitions, enforced in `state.py` — any other move raises and exits 2:

```
not_started → in_progress → gated → approved → (next phase) not_started
                               ↓
                            rejected → in_progress
```

`gated` means the machine gate passed. `approved` means a human signed off. When
`human_gate` is `off`, `gated` auto-advances to `approved` with `approved_by: "(gate:off)"` —
the transition still happens and is still logged, so turning governance on later does not
change the schema or invalidate history.

A file without `"schema"` is v1: migrate in place on first read, back it up to
`docs/state.json.v1.bak`.

### 2.2 `docs/governance.json` (schema 1)

```json
{
  "schema": 1,
  "human_gate": "off",
  "attribution": true,
  "secret_scan": true,
  "policy_file": "docs/policy.yaml",
  "signers_file": ".vibe/allowed_signers",
  "protected_paths": [
    "docs/governance.json",
    "docs/policy.yaml",
    "docs/approvals/**",
    "docs/evidence/**",
    "docs/contracts/**"
  ]
}
```

`human_gate` is the switch: `off` (machine gate only) → `on` (approval file) → `signed`
(verified git signature). Default `off` so adoption costs nothing on day one.

**Additive block (P14–P17), schema stays 1.** Absent means "all defaults", which means the
efficiency layer is inert. Phase 01 does not need to know these keys exist; `governance.load()`
already merges over `DEFAULTS`, so P14 adds them to `DEFAULTS` and nothing migrates.

```json
{
  "efficiency": {
    "context_packs": true,
    "pack_max_bytes": 32000,
    "cache": true,
    "cache_ttl_commits": 25,
    "token_budgets": "advisory",
    "model_routing": "advisory",
    "resident_limits": { "agents_md_lines": 40, "claude_md_lines": 20, "skill_md_lines": 60 }
  }
}
```

`token_budgets` and `model_routing` are `off | advisory | enforced`. `advisory` records the
recommendation and the actual, and reports drift. `enforced` makes an over-budget phase a gate
failure (exit 1) and an off-route model a policy violation. Default `advisory` for the same
reason `human_gate` defaults to `off`: a governance feature nobody can adopt governs nothing.

### 2.3 `docs/evidence/phase-NN.json` (schema 1)

```json
{
  "schema": 1,
  "phase": "07",
  "started_at": "…", "completed_at": "…",
  "agent": { "client": "claude-code", "model": "claude-opus-5", "source": "env:CLAUDECODE" },
  "gate": { "command": "scripts/gate --phase 07", "exit_code": 0,
            "summary": "14/14", "output_line": "PASS phase-07 14/14" },
  "diff": { "base": "abc1234", "head": "def5678", "files_changed": 7,
            "insertions": 210, "deletions": 14, "files": ["src/a.py"] },
  "declared_build": ["…"],
  "deviations": ["src/cache.py touched but not in Build:"],
  "policy": { "violations": [], "requires_human": ["migrations/**"] },
  "secrets": { "scanned": true, "findings": 0 }
}
```

**Additive blocks (P14–P17), schema stays 1.** `vibe gate` writes them from P04 onward as
`null`/zero placeholders and the later phases fill them in; a reader must treat every key here
as optional.

```json
{
  "tokens": {
    "source": "unmeasured|claude-code-transcript|env",
    "budget": 21000,
    "spent": null,
    "by_stage": { "planning": null, "implementation": null, "testing": null, "review": null },
    "over_budget": false
  },
  "context": {
    "pack": "docs/phases/phase-07.context.md",
    "pack_bytes": 8214,
    "pack_files": 6,
    "repo_files": 412,
    "selection_ratio": 0.0146,
    "cache_hits": 3,
    "cache_misses": 1,
    "sliced": ["app/billing/webhooks.py:verify_signature"]
  },
  "model": { "recommended": "claude-sonnet-5", "actual": "claude-opus-5", "on_route": false },
  "efficiency": {
    "gate_attempts": 2,
    "rework": true,
    "hook_blocks": 1,
    "evidence_compression_ratio": 41.2,
    "failure_excerpt": "tests/test_webhook.py::test_missing_signature — expected 400, got 500"
  }
}
```

`failure_excerpt` is capped at 400 characters and is the **only** place raw tool output is ever
allowed to enter the ledger. `evidence_compression_ratio` is `bytes(full gate output) /
bytes(evidence file)` — the number that proves the compressor is doing work. `spent` stays
`null` unless a real source produced it (invariant 13); a `null` here is a correct answer, not a
missing one.

### 2.4 `docs/approvals/phase-NN.json` (schema 1)

```json
{
  "schema": 1,
  "phase": "07",
  "decision": "approved|rejected",
  "reviewer": "jack <j@x.com>",
  "reason": "",
  "at": "2026-07-27T10:00:00Z",
  "head": "def5678",
  "evidence_sha256": "9f2b…",
  "mode": "on|signed",
  "signature_ref": "vibe/phase-07/approved"
}
```

`evidence_sha256` binds the approval to the exact evidence file. If the agent modifies
evidence after approval, `vibe verify` fails. This is what makes approval mean something in
`on` mode.

### 2.5 CLI contract — `docs/contracts/cli.md`

```
vibe status                          one screen: phase, status, gate, pending approval, deviations
vibe gate [--phase NN] [--quick]     run scripts/gate, write evidence, advance state
vibe approve NN [--sign] [--as WHO]  human only; refuses when agent markers present
vibe reject NN --reason "…"          human only
vibe verify [--phase NN]             re-check signatures + evidence hashes
vibe report [--format md|json|html] [--out PATH] [--efficiency]
vibe hooks install|uninstall         git hook tier
vibe shims [--tools cursor,aider,…]  generate per-tool config
vibe doctor                          verify the whole install
vibe init                            scaffold (invoked by the vibe-init skill)

vibe context [--phase NN] [--refresh] [--for-fix]   build/print the phase context pack
vibe cache build|status|clear        module + architecture summaries, staleness by commit
vibe budget [--phase NN] [--set …]   show or set the phase token budget; exit 1 if over
vibe route <planning|implementation|testing|review|summarize>   print the model for a stage
```

Exit codes, uniform across every subcommand:

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | check failed (gate red, policy violation, verification mismatch) |
| 2 | blocked by governance (approval required/missing, agent attempted a human action) |
| 3 | misconfiguration (no scaffold, bad schema, missing signer file) |

### 2.6 `scripts/gate` — the project's obligation, reduced

```
scripts/gate --phase NN     run this phase's checks. exit 0 = pass.
scripts/gate --quick        lint/typecheck only.
Output: exactly one line.   PASS phase-07 14/14   |   FAIL phase-07 unit/auth:42 — expected 200, got 401
```

It no longer writes `docs/state.json` and no longer checks amendments — `vibe gate` owns both.
`templates/gate.py` shrinks accordingly in P04.

**One line is a contract, not a courtesy.** `vibe gate` captures full stdout/stderr to
`docs/evidence/phase-NN.log` (gitignored, local, never read by an agent) and puts only the one
line plus a ≤400-char `failure_excerpt` into evidence. A gate that prints a 4,000-line pytest
dump still costs the agent one line. This is the single highest-leverage token saving in the
system, because gate output is the one thing an agent reads on every iteration.

### 2.7 `docs/phases/phase-NN.context.md` — the context pack (P14)

Generated, never hand-edited, regenerated on `vibe context --refresh`. This file *is* the
agent's world for the phase; invariant 12 says it reads nothing else.

````md
<!-- generated by vibe context — phase 07 — head def5678 — 8214 bytes / 6 files -->
# Phase 07 context pack

## Contract
<verbatim docs/phases/phase-07.md>

## Architecture (cached, docs/cache/architecture.md, fresh as of abc1234)
<≤40 lines>

## Interfaces you must not break
<sliced signatures from docs/cache/contracts.md>

## Files in scope
### app/billing/webhooks.py  (sliced: class WebhookHandler, def verify_signature)
```python
…
```
### tests/test_webhook.py  (full, 61 lines)
…

## Open risks touching this phase
<matching lines from docs/risks.md>

## Not included
Everything else. Ask the explorer subagent.
````

Selection rules, in order, all deterministic — **no model is involved in building a pack**:

1. The phase file's `Read:` line — verbatim, always included, expanded through globs.
2. The phase file's `Build:` line — target files, whole if new, sliced if existing.
3. Test files whose path or name matches a target module.
4. Direct imports of the target files, as **signatures only** (P15 slicing).
5. Cached architecture and contract summaries (§2.8), never raw source.
6. `docs/risks.md` lines whose glob matches a target path.

Hard stop at `pack_max_bytes` (default 32 000 ≈ 8 000 tokens). On overflow, drop in reverse
order 6→1, record what was dropped in the header, and exit 1 with one line naming the phase as
too large to pack. **An unpackable phase is a phase that should be split** — the budget failure
is the design feedback, and saying so is the feature.

### 2.8 `docs/cache/` — summaries the agent never re-derives

| File | Content | Invalidated by |
|---|---|---|
| `architecture.md` | ≤40 lines: modules, boundaries, data flow | any change under a declared module root |
| `module-<name>.md` | ≤25 lines per module: purpose, public surface, deps | changes under that module |
| `contracts.md` | public signatures across the repo, sliced | any signature change |
| `index.json` | per-entry `{source_globs, built_at_commit, built_by, sha256}` | — |

Staleness is a **commit-distance** check, not a timestamp: an entry is stale when its
`source_globs` changed since `built_at_commit`, or when more than `cache_ttl_commits` commits
have passed. Stale entries are marked stale in the pack header and used anyway, because a
labelled stale summary beats re-reading 40 files. `vibe cache status` lists staleness; a human
or an explorer subagent rebuilds. `built_by` records whether an entry came from a model or from
`vibe/slice.py`; `vibe verify` never trusts a cache entry as evidence — the cache is an
accelerant, never a record.

### 2.9 `docs/policy.yaml` additions — the parseable subset (P16)

Extends the P09 hand-rolled parser. Anything outside the documented subset still exits 3 rather
than guessing.

```yaml
token_budget:
  default: 20000
  planning: 3000
  implementation: 12000
  testing: 4000
  review: 2000
  phase-09: 30000        # per-phase override wins over default

models:
  planning: claude-opus-5
  implementation: claude-sonnet-5
  testing: claude-sonnet-5
  summarize: claude-haiku-4-5-20251001
  review: claude-opus-5
  security_review: claude-opus-5    # plus human gate, always
```

### 2.10 Model routing is advisory by construction

`vibe` never calls a model and never will — invariant 1 forbids the network. `vibe route`
therefore **prints** the model a stage should use; `vibe/attribution.py` (P07) records what
actually ran; evidence stores both and `on_route`. Enforcement, when `model_routing: enforced`,
happens *after the fact* at the gate: a phase implemented off-route fails with one line. This is
the honest version of a router in an offline tool, and it is strictly more auditable than a
router that silently swaps models.

### 2.11 Structured session output — `docs/contracts/session.md`

The §4 reply form is a contract, not a convention, and P17's rework metric is computed from it.
Free-text narration of what the agent did is duplicated by the diff, the evidence file, and the
commit trailers — three places that cost nothing to read later. Prose costs tokens now and
decays immediately.

---

## 3. Phases

Each phase below is the source for `docs/phases/phase-NN.md`. Sonnet writes that file in the
form of `plugins/vibe-kit/templates/phases/phase.md` before starting the phase.

### Phase 00 — Foundation and dogfood harness
- **Read:** `BUILD_PLAN.md §1, §2`
- **Build:** `vibe/` package skeleton with `__main__.py` dispatching to a `cli.py` that knows only
  `--version`. `vibe/errors.py` with `VibeError(exit_code)` subclasses matching §2.5. `tests/`
  with pytest config. `scripts/gate` (Python, stdlib) implementing §2.6 for this repo, wired to
  pytest. `docs/state.json` at phase 00, `docs/decisions.md`, `docs/risks.md`.
- **Gate:** `scripts/gate --phase 00` → pytest collects, `python -m vibe --version` exits 0
- **Out of scope:** every other subcommand
- **Accept:** the repo can now gate itself; all later phases are verifiable

### Phase 01 — State v2 and governance core
- **Read:** `BUILD_PLAN.md §2.1, §2.2`, `plugins/vibe-kit/templates/state.json`
- **Build:** `vibe/state.py` — load/save/migrate, transition validation, log append.
  `vibe/governance.py` — load with defaults, resolve `human_gate`, expand `protected_paths`
  globs. `docs/contracts/*.schema.json` transcribed from §2. `templates/governance.json`.
  v1→v2 migration writing `.v1.bak`.
- **Gate:** `scripts/gate --phase 01`
- **Out of scope:** anything that *uses* governance; this phase only models it
- **Accept:** illegal transitions raise with exit 2; a v1 state file migrates without loss

### Phase 02 — Guard hardening
- **Read:** `plugins/vibe-kit/scripts/guard.py`, `docs/contracts/governance.schema.json`
- **Build:** extend `guard.py` — (a) block `Write`/`Edit`/`NotebookEdit` targeting
  `protected_paths`; (b) block `Bash` commands containing `vibe approve|reject|hooks uninstall`;
  (c) permit files named on a new optional `Risks:` line in the phase file; (d) keep every v1
  read-scope behavior byte-identical. Fixture-driven tests: ≥16 hook payloads covering allow,
  block, subagent exemption, non-vibe repo no-op.
- **Gate:** `scripts/gate --phase 02`
- **Out of scope:** git hooks (P08)
- **Accept:** guard still no-ops outside a vibe-kit repo; agent cannot write governance.json

### Phase 03 — CLI skeleton: `status` and `doctor`
- **Read:** `docs/contracts/cli.md`, `vibe/state.py`, `vibe/governance.py`
- **Build:** `vibe/cli.py` argparse tree for every §2.5 subcommand, unimplemented ones exiting 3
  with "not implemented in this phase". `vibe status` — one screen, ≤15 lines. `vibe/doctor.py`
  — checks Python version, guard reachable, `scripts/gate` present and executable, git repo,
  signing configured, hooks installed; prints one line per check.
- **Efficiency delta:** `vibe doctor` gains the resident-instruction check now, because it costs
  nothing and it is the invariant most easily violated by drift — count lines in `AGENTS.md`,
  `CLAUDE.md`, and every `SKILL.md`, compare against `efficiency.resident_limits` (§2.2), warn
  with the actual number and the cap. `vibe status` stays ≤15 lines; that number is itself a
  token budget and P17 will assert it in a test.
- **Gate:** `scripts/gate --phase 03`
- **Out of scope:** gate/approve/report internals
- **Accept:** `vibe doctor` on this repo reports honestly, including what is not yet built

### Phase 04 — `vibe gate`, evidence ledger, deviations
- **Read:** `docs/contracts/evidence.schema.json`, `vibe/state.py`, `plugins/vibe-kit/templates/gate.py`
- **Build:** `vibe/gitutil.py` (diffstat, HEAD sha, changed files, trailer read/write — all via
  `subprocess` on `git`). `vibe/evidence.py` — build and write §2.3. `vibe gate`: block on
  pending `phase-NN-amend.md` → run `scripts/gate --phase NN` → capture exit code and the one
  line → compute diff → **detect deviations** by comparing changed files against the phase
  file's `Build:` line → write evidence → advance `in_progress → gated` → populate
  `active_deviations`. Shrink `templates/gate.py` to §2.6 (checks only).
- **Efficiency delta — the evidence compressor lands here, not later.** Full gate output goes to
  `docs/evidence/phase-NN.log` (add to `.gitignore`); evidence carries the one line plus a
  ≤400-char `failure_excerpt` extracted by a deterministic rule (first line matching
  `FAIL|ERROR|assert|Traceback`, plus its file:line). Write the §2.3 additive blocks with
  placeholder values — `tokens.source: "unmeasured"`, `context`/`model`/`efficiency` present and
  zeroed — so P14–P17 fill fields rather than change a schema. Record
  `efficiency.gate_attempts` by counting prior evidence writes for the same phase at the same
  base sha, and set `rework: true` on the second attempt. A test asserts no evidence file
  exceeds 8 KB.
- **Gate:** `scripts/gate --phase 04`
- **Out of scope:** approval, policy, secrets
- **Accept:** the previously-dead `active_deviations`/`resolved_deviations` fields are populated;
  a red gate writes evidence *and* leaves state at `in_progress`; a gate producing 4 000 lines of
  pytest output still yields an evidence file under 8 KB

### Phase 05 — Human gate, file mode (`human_gate: on`)
- **Read:** `docs/contracts/approval.schema.json`, `vibe/state.py`, `vibe/evidence.py`
- **Build:** `vibe/approvals.py` — write/read §2.4, compute `evidence_sha256`.
  `vibe approve NN` / `vibe reject NN --reason` with human-presence detection: refuse (exit 2)
  when `CLAUDECODE`, `CLAUDE_*`, `CURSOR_*`, `AIDER_*`, `REPL_*` markers are set or stdin is not
  a TTY, overridable only by explicit `--i-am-human` plus a typed confirmation.
  `vibe gate` now stops at `gated` when the switch is `on`, and `vibe status` shows the pending
  approval. Reject returns state to `in_progress` and records the reason.
- **Gate:** `scripts/gate --phase 05`
- **Out of scope:** signatures
- **Accept:** with the switch `on`, nothing advances past `gated` without an approval file;
  with it `off`, behavior is identical to P04. **Document plainly that `on` mode is
  best-effort — environment markers are a speed bump, not a guarantee. P06 is the guarantee.**

### Phase 06 — Human gate, signed mode (`human_gate: signed`)
- **Read:** `vibe/approvals.py`, `vibe/gitutil.py`
- **Build:** `vibe/signing.py` — SSH signing (`gpg.format=ssh`, `user.signingkey`), preferred
  over GPG for onboarding. `vibe approve NN --sign` creates an annotated signed tag
  `vibe/phase-NN/approved` over the evidence-bound commit. Verification via `git verify-tag`
  against `signers_file`. `vibe gate` refuses to advance in `signed` mode without a tag that
  verifies. `vibe doctor` gains a signing-readiness check with the exact `git config` commands
  to fix it.
- **Gate:** `scripts/gate --phase 06`
- **Out of scope:** GPG (document as unsupported-but-compatible; `verify-tag` handles both)
- **Accept:** an agent with no private key cannot produce an approval that verifies. This is
  the phase that makes the governance claim true rather than decorative.

### Phase 07 — Attribution and commit trailers
- **Read:** `vibe/gitutil.py`, `vibe/evidence.py`
- **Build:** `vibe/attribution.py` — detect client and model from environment
  (`CLAUDECODE`, `CLAUDE_MODEL`, `CURSOR_*`, `AIDER_*`, `GIT_AUTHOR_*`), degrade to
  `{"client":"unknown"}` rather than guessing. `templates/githooks/prepare-commit-msg` appends
  trailers: `Phase:`, `Gate:`, `Agent:`, `Approved-by:`. Trailers are parsed back by
  `gitutil.trailers(sha)` for P12.
- **Gate:** `scripts/gate --phase 07`
- **Out of scope:** installing the hook (P08)
- **Accept:** `git log --grep "Agent: "` returns attributable history; unknown clients are
  labelled unknown, never invented

### Phase 08 — Git hook tier (the multi-tool enforcement layer)
- **Read:** `templates/githooks/*`, `vibe/governance.py`, `vibe/state.py`
- **Build:** `vibe/githooks.py` — `vibe hooks install|uninstall`, writing to `.git/hooks/` and
  chaining to any pre-existing hook rather than clobbering it. `pre-commit`: refuse when a
  pending amendment exists, when protected paths are modified without a verifying signature, or
  when policy requires approval that is absent. `pre-push`: refuse to push a phase whose state
  is not `approved`. Every refusal prints one line and the exact command to resolve it.
- **Gate:** `scripts/gate --phase 08`
- **Out of scope:** CI (P13)
- **Accept:** governance now binds in Codex, Cursor, Aider, and a bare terminal — no Claude
  Code required. Document `--no-verify` as a known bypass that P13's CI check closes.

### Phase 09 — Policy and secret scanning
- **Read:** `docs/contracts/governance.schema.json`, `vibe/evidence.py`
- **Build:** `vibe/policy.py` — hand-rolled parser for a fixed `policy.yaml` subset (no yaml
  dep): `require_human:` globs, `banned_deps:`, `max_files_changed:`, `max_insertions:`.
  `vibe/secrets.py` — regex pass for common key shapes plus `gitleaks` passthrough when on PATH,
  skipped cleanly when absent. Both feed the `policy` and `secrets` blocks of evidence; both are
  enforced in `vibe gate` and in `pre-commit`. `templates/policy.yaml` with commented examples.
- **Efficiency delta:** the parser must already accept and expose the `token_budget:` and
  `models:` blocks of §2.9 — parsed, validated, returned, and otherwise unused. Adding them here
  costs one mapping each and spares P16 a change to a frozen parser subset.
- **Gate:** `scripts/gate --phase 09`
- **Out of scope:** OPA, SAST, dependency CVE scanning; enforcing budgets or routes (P16)
- **Accept:** touching a `require_human` path forces approval even when the switch is `off`

### Phase 10 — Shim generator (multi-tool reach)
- **Read:** `vibe-bootstrap-kit.md §4, §5`, `plugins/vibe-kit/templates/AGENTS.md`
- **Build:** `vibe/shims.py` — `AGENTS.md` is the single source; generate `.cursor/rules/session.mdc`
  (`alwaysApply: true`), `.github/copilot-instructions.md`, `CONVENTIONS.md` + `.aider.conf.yml`,
  `.windsurfrules`, `.continue/rules.md`. Every generated file carries a
  `<!-- generated by vibe shims — edit AGENTS.md instead -->` header and is regenerated, never
  merged. `vibe shims --check` exits 1 when a shim has drifted from AGENTS.md.
- **Efficiency delta:** this phase is invariant 11 made mechanical — one source, N generated
  copies, drift detectable. Enforce the resident cap at generation time: refuse to generate
  (exit 1) when `AGENTS.md` exceeds `resident_limits.agents_md_lines`, naming the overage. A
  protocol that does not fit in 40 lines is being paid for in every session of every tool.
- **Gate:** `scripts/gate --phase 10`
- **Out of scope:** tool-specific features beyond rule text
- **Accept:** one protocol edit propagates to every tool with one command, and an oversized
  `AGENTS.md` cannot propagate at all

### Phase 11 — vibe-init rewrite and the skill surface
- **Read:** `plugins/vibe-kit/skills/vibe-init/SKILL.md`, `plugins/vibe-kit/skills/next/SKILL.md`, `vibe/*`
- **Build:** `vibe init` doing the mechanical scaffold (contracts, phases, state, governance,
  policy, git hooks, shims, `scripts/gate` stub in the project's language). `vibe-init/SKILL.md`
  keeps the 6-question interview and the approval-before-writing step, then *calls* `vibe init`
  instead of hand-writing files — the interview stays in the model, the scaffolding leaves it.
  Add Q7: "Human approval — off, on, or signed?" defaulting to `off`. New
  `skills/approve/SKILL.md` that only ever *reports* pending approvals and tells the human what
  to run; it must never invoke `vibe approve`. Update `next/SKILL.md` for the new state values.
- **Efficiency delta:** add Q8 "Token budgets and model routing — off, advisory, or enforced?"
  defaulting to `advisory`, and scaffold `docs/cache/` plus a `.gitignore` entry for
  `docs/evidence/*.log`. `next/SKILL.md` changes shape: instead of describing the phase, it runs
  `vibe context --phase NN` and points at the pack. Every `SKILL.md` written or touched in this
  phase must come in under `resident_limits.skill_md_lines`; the interview belongs in the skill,
  the scaffolding belongs in `vibe init`, and neither belongs in both.
- **Gate:** `scripts/gate --phase 11`
- **Out of scope:** phase packs (P13)
- **Accept:** a fresh project scaffolds in one command with governance wired

### Phase 12 — `vibe report` and `vibe verify`
- **Read:** `vibe/gitutil.py`, `vibe/approvals.py`, `vibe/signing.py`
- **Build:** `vibe/report.py` — reconstruct the full record from git history plus evidence and
  approval files: every phase, gate result, deviations, agent attribution, approver, signature
  status. Markdown, JSON, and single-file HTML (inline CSS, no CDN). `vibe verify` re-checks
  every signature and evidence hash and reports each phase as verified / unverified / tampered.
- **Efficiency delta:** the renderer reads the §2.3 additive blocks and renders whatever is
  populated, skipping empty ones silently — so P17 adds a section without touching `report.py`.
- **Gate:** `scripts/gate --phase 12`
- **Out of scope:** compliance-framework control mapping; the efficiency section itself (P17)
- **Accept:** deleting `docs/evidence/` and re-running `vibe report` still reconstructs
  everything recorded in commit trailers — git is the system of record, the files are a cache

### Phase 13 — Packaging, packs, CI, docs
- **Read:** `INSTALL.md`, `README.md`, `vibe-kit-usage-plan.md`, `.claude-plugin/marketplace.json`
- **Build:** phase packs under `templates/packs/` for `nextjs-app`, `fastapi-service`, `cli-tool`
  (phase sets + native gate implementations). `.github/workflows/vibe.yml` running
  `vibe verify` and `scripts/gate` on PRs — the tier-3 backstop for `--no-verify`. Rewrite the
  three docs for v2. Bump `plugin.json`. `vibe doctor --strict` as the release check.
- **Efficiency delta:** each pack ships a `policy.yaml` with `token_budget:` and `models:` filled
  in for that stack, and a `module roots` declaration the P14 cache builder keys off.
- **Gate:** `scripts/gate --phase 13` — full suite plus `vibe doctor --strict`
- **Out of scope:** publishing to a public marketplace
- **Accept:** clean-machine install → scaffold → build → gate → approve → report, no manual steps.
  **This is the v2.0 release.** Governance is complete and shippable without P14–P17.

---

### The efficiency layer — v2.1

Phases 14–17 are separable and additive. Nothing in P00–P13 depends on them, every field they
populate is already reserved and optional, and `efficiency.context_packs: false` returns the
tool to exactly v2.0 behavior. They are last because they must be: a context packer built before
`vibe gate` and the evidence schema exist would be guessing at what it is packing for.

### Phase 14 — Context packer and summary cache

- **Read:** `docs/contracts/context_pack.schema.json`, `vibe/state.py`, `vibe/governance.py`,
  `plugins/vibe-kit/templates/phases/phase.md`
- **Build:** `vibe/context.py` — implement §2.7 selection rules 1–3 and 5–6, deterministic, no
  model anywhere in the path. `vibe/cache.py` — §2.8 store with `index.json`, commit-distance
  staleness, `vibe cache build|status|clear`. `vibe context [--phase NN] [--refresh]` writes
  `docs/phases/phase-NN.context.md` and prints its path plus size. Overflow past
  `pack_max_bytes` drops sections in reverse priority, records the drop in the header, and exits
  1 with "phase NN does not fit in a context pack — split it". `vibe gate` populates the
  `context` block of evidence from the pack header. Cache entries are never evidence: `vibe
  verify` ignores `docs/cache/` entirely.
- **Gate:** `scripts/gate --phase 14`
- **Out of scope:** AST slicing (P15) — rule 4 is stubbed to whole-file with a `TODO(P15)` marker
  and a test asserting the stub is reached
- **Accept:** a pack for any phase of this repo builds in under a second, contains the phase
  contract verbatim, and contains no file the phase does not name; deleting `docs/cache/`
  changes pack *content* but never pack *validity*

### Phase 15 — AST slicing and diff-aware repair packs

- **Read:** `vibe/context.py`, `vibe/cache.py`, `vibe/gitutil.py`
- **Build:** `vibe/slice.py` — symbol extraction. Python via stdlib `ast`: given a file and a set
  of symbol names, emit those defs plus the imports they use plus enclosing class headers, and
  nothing else. Non-Python: a brace/indent-delimited regex extractor for js/ts/go/rust that
  emits signatures only, falling back to whole-file when confidence is low — **and labelling the
  fallback in the pack header**, because a silent bad slice is worse than a large pack. Wire
  slicing into §2.7 rule 4 and into `module-*.md` cache generation. `vibe context --for-fix`
  produces the repair pack: phase contract + failing test + `failure_excerpt` + the diff since
  the phase's base sha + only the sliced functions the diff touched. Nothing else. Target under
  4 KB.
- **Gate:** `scripts/gate --phase 15`
- **Out of scope:** language servers, tree-sitter, any dependency (invariant 5)
- **Accept:** slicing a 1 200-line Python file for one function yields under 60 lines and still
  imports cleanly under `ast.parse`; a repair pack for a single failing test fits in 4 KB; every
  non-Python fallback is visible in the header, never silent

### Phase 16 — Token budget controller and model router

- **Read:** `vibe/policy.py`, `vibe/evidence.py`, `vibe/attribution.py`
- **Build:** `vibe/budget.py` — resolve a phase's budget from §2.9 (per-phase override → stage →
  default), and resolve *spend* from a real source or not at all: a `claude-code-transcript`
  adapter reading the session JSONL's usage records when the path is discoverable, a
  `VIBE_TOKENS_SPENT` env adapter for other clients, otherwise `source: "unmeasured"` and
  `spent: null` (invariant 13). Always compute and always report the byte-proxy from the pack,
  labelled as a proxy. `vibe budget` prints budget/spent/remaining, exit 1 when over.
  `vibe/router.py` — `vibe route <stage>` prints the configured model id; `vibe gate` compares
  it to `attribution` and sets `model.on_route`. Under `enforced`, over-budget fails the gate
  and off-route is a policy violation; under `advisory` both are recorded only.
- **Gate:** `scripts/gate --phase 16`
- **Out of scope:** calling any model, switching any model, any network access (invariant 1)
- **Accept:** with no measurable token source the tool says so plainly and still reports proxies;
  with `enforced` set, an over-budget phase cannot reach `gated`; nothing in this phase ever
  opens a socket

### Phase 17 — Efficiency analytics and the lean-rules audit

- **Read:** `vibe/report.py`, `vibe/doctor.py`, `docs/evidence/*.json`
- **Build:** `vibe/efficiency.py` — compute the ledger-wide metrics over every evidence file:
  tokens per phase and per approved change (or "unmeasured"), rework rate, gate pass rate on
  first attempt, context selection ratio, cache hit rate, evidence compression ratio, hook block
  rate, model route adherence, budget overrun count. `vibe report --efficiency` adds one section
  in all three formats. `vibe doctor` gains the duplication audit for invariant 11: flag any
  governance rule whose text appears in more than one of `AGENTS.md`, `CLAUDE.md`, `SKILL.md`,
  phase files, and the generated shims (normalized-line hashing, not semantics — cheap and
  sufficient). `vibe doctor --strict` fails on a resident-limit breach or a duplicated rule.
- **Gate:** `scripts/gate --phase 17` — full suite plus `vibe doctor --strict`
- **Out of scope:** cost in currency (model prices change and are not the tool's business);
  cross-project aggregation
- **Accept:** `vibe report --efficiency` on this repo's own eighteen phases produces real
  numbers with unmeasured fields honestly marked; the duplication audit finds any rule you
  deliberately paste twice; **this is the v2.1 release**

---

## 4. Execution protocol for Sonnet 5

One phase per session. Do not batch.

```
Session N:
  1. Read BUILD_PLAN.md §0 (invariants), §2 (contracts), and the phase's section in §3.
  2. Write docs/phases/phase-NN.md from templates/phases/phase.md.
  3. Build the deliverables. Final code once — no stubs, no full-file rewrites.
  4. Run scripts/gate --phase NN. Read the exit code and at most one failure line.
  5. Reply in exactly this form:
        built: <deliverables>
        gate:  <pass|fail + one line>
        next:  <phase N+1 name>
  6. /clear
```

From P14 onward, step 1 becomes `vibe context --phase NN` and you read the pack instead of the
plan. From P15 onward, a red gate is followed by `vibe context --for-fix`, not by re-reading the
source. The protocol shrinks as the tool grows — that is the whole thesis, tested on itself.

Rules that apply every session:

- **Never** paste raw test output or stack traces into context. Re-run the gate to see more.
  The full log is on disk at `docs/evidence/phase-NN.log` for a *human* to read.
- Anything outside the phase's `Read:` line goes to the `explorer` subagent, not the main context.
  The subagent may read fifty files; it returns a recommendation, not its reading.
- Do not restate the phase contract, summarize what you are about to do, or explain what you
  just did. The diff, the evidence file, and the commit trailers already say it, permanently and
  for free. The reply form in step 5 is the complete output.
- Prefer one correct implementation over an exploratory one. Rework is the most expensive thing
  in this system: a wrong first attempt costs the tokens of the attempt, the diagnosis, and the
  fix. Acceptance criteria exist to make the first attempt right, so read them before coding.
- Narrowing scope → edit the phase file, append one line to `docs/decisions.md`, keep going.
  Expanding scope or touching `docs/contracts/` → write `phase-NN-amend.md` and stop.
- After P08, `vibe hooks install` is active on this repo and will refuse bad commits. That is
  the system working. Do not bypass it with `--no-verify`.
- From P04 onward vibe-kit gates itself with its own tooling. If a phase breaks the tool, the
  next phase cannot gate — fix forward, never disable the gate to make a phase pass.

---

## 5. Known risks

| Risk | Mitigation | Phase |
|---|---|---|
| `on`-mode human detection is spoofable by env manipulation | Documented as best-effort; `signed` mode is the real control | P05, P06 |
| `--no-verify` bypasses the whole git hook tier | CI check as tier 3; unbypassable at merge | P08, P13 |
| Subagent-exemption key varies by Claude Code version | Multi-key check plus `VIBE_GUARD=off` override, already in v1 | P02 |
| Hand-rolled YAML parser mishandles real YAML | Fixed documented subset; reject anything outside it with exit 3 rather than guessing | P09 |
| SSH signing unavailable on old git (<2.34) | `vibe doctor` detects and reports; GPG path still verifies | P06 |
| vibe-kit governing its own build deadlocks after a bad phase | `scripts/gate` and `vibe` are separable; gate never depends on unbuilt subcommands | P00 |
| **A context pack omits something the phase needed — the failure mode that trades tokens for quality** | Packs are additive over the phase's own `Read:` line, never subtractive; the explorer subagent is always available; a phase that cannot be packed fails loudly instead of silently shipping a thin pack | P14 |
| Non-Python AST slicing emits a broken or misleading fragment | Signatures-only for non-Python, whole-file fallback on low confidence, fallback always labelled in the pack header | P15 |
| Cached summaries go stale and the agent reasons from a false map | Commit-distance staleness, stale entries labelled in the pack header, cache never accepted as evidence by `vibe verify` | P14 |
| Token counts are unavailable or wrong, and the efficiency report becomes fiction | Invariant 13: `null` + `source: "unmeasured"` rather than an estimate; byte/file proxies always computed and always labelled as proxies | P16, P17 |
| Budgets or routing get enforced too eagerly and block real work | Both default to `advisory`; `enforced` is opt-in per project, exactly like `human_gate` | P16 |
| Optimizing for the efficiency metrics degrades the work | Every metric is reported beside the gate result and the approval; a phase is never approved for being cheap. Lower context is only safe because verification is stronger — the gate is the constraint, the budget is the hint | P17 |

---

## 6. Token efficiency — where each principle is enforced

The doctrine in one line:

> **Minimum necessary context, maximum verifiable evidence.**
> Limit tokens by removing noise, not by removing judgment. Preserve quality by replacing trust
> with verification.

Every principle below is enforced by a mechanism, not by an instruction. If a row's mechanism is
a prompt, the row is wrong and should be rebuilt as a script, a hook, a schema, or a test.

| # | Principle | Mechanism in this build | Where |
|---|---|---|---|
| 1 | Zero-token enforcement | `guard.py` + git hooks decide; the agent is never asked to obey | Inv. 2, P02, P08 |
| 2 | Small resident rules | Hard line caps, checked by `doctor`, enforced at shim generation | Inv. 10, P03, P10 |
| 3 | Just-in-time context | Phase `Read:` line; nothing global is ever loaded | Inv. 12, §4 |
| 4 | Phase context packs | `vibe context` → `phase-NN.context.md`, deterministic selection | §2.7, P14 |
| 5 | Evidence compression | One line + ≤400-char excerpt; full log to a gitignored file | §2.3, §2.6, P04 |
| 6 | Thin tool surface | No MCP, no server, no tool schemas resident anywhere | Inv. 1 |
| 7 | Subagent quarantine | `agents/explorer.md`; exploration returns conclusions, not reading | P02, §4 |
| 8 | Model routing | `policy.yaml models:` + `vibe route`, advisory, verified after the fact | §2.9, §2.10, P16 |
| 9 | Structured output | The §4 reply form is a contract; evidence and trailers carry the rest | §2.11, P07 |
| 10 | Acceptance criteria | Every phase has `Accept:`; rework is the costliest failure mode | §3, all |
| 11 | Verify, don't over-reason | The gate is the arbiter; the agent is not asked to self-assess | Inv. 4, P04 |
| 12 | Token budgets | `policy.yaml token_budget:` → `vibe budget`, advisory then enforced | §2.9, P16 |
| 13 | Context caching | `docs/cache/` with commit-distance staleness | §2.8, P14 |
| 14 | AST-based selection | `vibe/slice.py`, stdlib `ast`, labelled fallback elsewhere | P15 |
| 15 | Diff-aware repair | `vibe context --for-fix` — contract + failing test + diff + slices | P15 |
| 16 | Efficiency analytics | `vibe report --efficiency` over the evidence ledger | P17 |
| 17 | No duplicate governance | One rule, one home; duplication is a `doctor --strict` failure | Inv. 11, P17 |
| 18 | Quality preserved by gates | Cheapness never approves a phase; the gate and the human do | Inv. 2, P05, P06 |

Two things this plan deliberately does **not** promise:

- **Measured token counts everywhere.** No offline tool can observe another program's token
  usage. Where a client exposes it, `vibe` reads it; where none does, the field is `null` and
  says so. Byte and file proxies are always available, always labelled. A governance tool that
  invents numbers has destroyed the only thing it sells.
- **Automatic model switching.** `vibe` never calls a model, so it cannot route one. It publishes
  the intended route, records the actual, and reports the difference — which is auditable, while
  a silent swap is not.

The single rule to apply when this plan is ambiguous:

> Never use model tokens for something a script, hook, cache, schema, or test can handle
> deterministically.
