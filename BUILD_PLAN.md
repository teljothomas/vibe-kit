# vibe-kit v2 — Build Plan

Execution spec for Sonnet 5. Fourteen phases, each independently shippable and gateable.

**What v1 already is:** a Claude-Code-only plugin that blocks out-of-scope reads and runs a
project-defined gate. **What v2 adds:** a human approval gate with an on/off switch, an evidence
ledger, AI attribution, cryptographic approval, and enforcement that works in *any* AI tool via
git hooks — with no server, no daemon, and no MCP.

Read `vibe-bootstrap-kit.md` for the protocol this implements. That file is the constitution;
this file is the construction sequence. Where they disagree, the bootstrap kit wins.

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
├── tests/                                   NEW — pytest, one module per phase
├── docs/                                    NEW — vibe-kit governs itself
│   ├── contracts/{state.schema.json,governance.schema.json,evidence.schema.json,
│   │              approval.schema.json,cli.md}
│   ├── phases/phase-00.md … phase-13.md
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
vibe report [--format md|json|html] [--out PATH]
vibe hooks install|uninstall         git hook tier
vibe shims [--tools cursor,aider,…]  generate per-tool config
vibe doctor                          verify the whole install
vibe init                            scaffold (invoked by the vibe-init skill)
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
- **Gate:** `scripts/gate --phase 04`
- **Out of scope:** approval, policy, secrets
- **Accept:** the previously-dead `active_deviations`/`resolved_deviations` fields are populated;
  a red gate writes evidence *and* leaves state at `in_progress`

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
- **Gate:** `scripts/gate --phase 09`
- **Out of scope:** OPA, SAST, dependency CVE scanning
- **Accept:** touching a `require_human` path forces approval even when the switch is `off`

### Phase 10 — Shim generator (multi-tool reach)
- **Read:** `vibe-bootstrap-kit.md §4, §5`, `plugins/vibe-kit/templates/AGENTS.md`
- **Build:** `vibe/shims.py` — `AGENTS.md` is the single source; generate `.cursor/rules/session.mdc`
  (`alwaysApply: true`), `.github/copilot-instructions.md`, `CONVENTIONS.md` + `.aider.conf.yml`,
  `.windsurfrules`, `.continue/rules.md`. Every generated file carries a
  `<!-- generated by vibe shims — edit AGENTS.md instead -->` header and is regenerated, never
  merged. `vibe shims --check` exits 1 when a shim has drifted from AGENTS.md.
- **Gate:** `scripts/gate --phase 10`
- **Out of scope:** tool-specific features beyond rule text
- **Accept:** one protocol edit propagates to every tool with one command

### Phase 11 — vibe-init rewrite and the skill surface
- **Read:** `plugins/vibe-kit/skills/vibe-init/SKILL.md`, `plugins/vibe-kit/skills/next/SKILL.md`, `vibe/*`
- **Build:** `vibe init` doing the mechanical scaffold (contracts, phases, state, governance,
  policy, git hooks, shims, `scripts/gate` stub in the project's language). `vibe-init/SKILL.md`
  keeps the 6-question interview and the approval-before-writing step, then *calls* `vibe init`
  instead of hand-writing files — the interview stays in the model, the scaffolding leaves it.
  Add Q7: "Human approval — off, on, or signed?" defaulting to `off`. New
  `skills/approve/SKILL.md` that only ever *reports* pending approvals and tells the human what
  to run; it must never invoke `vibe approve`. Update `next/SKILL.md` for the new state values.
- **Gate:** `scripts/gate --phase 11`
- **Out of scope:** phase packs (P13)
- **Accept:** a fresh project scaffolds in one command with governance wired

### Phase 12 — `vibe report` and `vibe verify`
- **Read:** `vibe/gitutil.py`, `vibe/approvals.py`, `vibe/signing.py`
- **Build:** `vibe/report.py` — reconstruct the full record from git history plus evidence and
  approval files: every phase, gate result, deviations, agent attribution, approver, signature
  status. Markdown, JSON, and single-file HTML (inline CSS, no CDN). `vibe verify` re-checks
  every signature and evidence hash and reports each phase as verified / unverified / tampered.
- **Gate:** `scripts/gate --phase 12`
- **Out of scope:** compliance-framework control mapping
- **Accept:** deleting `docs/evidence/` and re-running `vibe report` still reconstructs
  everything recorded in commit trailers — git is the system of record, the files are a cache

### Phase 13 — Packaging, packs, CI, docs
- **Read:** `INSTALL.md`, `README.md`, `vibe-kit-usage-plan.md`, `.claude-plugin/marketplace.json`
- **Build:** phase packs under `templates/packs/` for `nextjs-app`, `fastapi-service`, `cli-tool`
  (phase sets + native gate implementations). `.github/workflows/vibe.yml` running
  `vibe verify` and `scripts/gate` on PRs — the tier-3 backstop for `--no-verify`. Rewrite the
  three docs for v2. Bump `plugin.json`. `vibe doctor --strict` as the release check.
- **Gate:** `scripts/gate --phase 13` — full suite plus `vibe doctor --strict`
- **Out of scope:** publishing to a public marketplace
- **Accept:** clean-machine install → scaffold → build → gate → approve → report, no manual steps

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

Rules that apply every session:

- **Never** paste raw test output or stack traces into context. Re-run the gate to see more.
- Anything outside the phase's `Read:` line goes to the `explorer` subagent, not the main context.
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
