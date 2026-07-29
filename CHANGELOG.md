# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each release corresponds to a completed run of build phases. Phase specs are in
`docs/phases/`, the machine record of each gate is in `docs/state.json`, and the evidence
sidecars are in `docs/evidence/`.

## [Unreleased]

### Added
- `LICENSE` (MIT), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, this changelog,
  and GitHub issue templates.
- `pyproject.toml` — `pipx install vibe-kit` gives a `vibe` console script. Dependencies stay
  empty (invariant 5); `requires-python = ">=3.9"`.
- `.github/workflows/test.yml` — the suite on ubuntu / macOS / Windows × Python 3.9, 3.11, 3.13.
- `docs/meta-improvement.md` — a paste-able meta-prompt for auditing and extending the protocol.
- `scripts/repo-setup.sh` — one-shot GitHub repo configuration (topics, Discussions, branch
  protection, release draft).

### Fixed
- `vibe shims` generated an `.aider.conf.yml` containing only a comment, so Aider loaded no
  protocol at all. It now emits `read: [CONVENTIONS.md]`.

### Changed
- `BUILD_PLAN.md` moved to `docs/archive/BUILD_PLAN.md`.
- Author identity unified to `Teljo` across `plugin.json`, `marketplace.json`, and `.mailmap`;
  version unified to 2.2.0 across `plugin.json` and `vibe.__version__`.

### Removed
- `firebase-debug.log` and `docs/state.json.v1.bak` are no longer tracked.

## [2.2.0] — 2026-07-29

The token-economics layer. Phases 18–27.

### Added
- **Deterministic pack layout** (P18) — context packs are emitted in a fixed order so a
  repeated read hits the prompt cache instead of paying full price for a reshuffled prefix.
- **Output codes legend** (P19) — `docs/codes.md`, the G/D/E line grammars every command emits.
- **Pack lockfile and Merkle root** (P20) — `docs/cache/pack.lock` records a hash per packed
  entry; the root lands in the evidence sidecar, and `vibe verify` prints `PACK-OK <root8>` or
  `PACK-DRIFT <path>`.
- **`vibe checkpoint`** (P21) — a session-resume block, and `vibe status --resume`.
- **Tiered context packs** (P22) — `vibe context --tier` for progressive disclosure, logged to
  `docs/cache/context-log.jsonl`.
- **Explorer answer cache** (P23) — `vibe cache build|status|clear|answer`, keyed by commit
  distance so a stale summary is detected rather than trusted.
- **Gate checkpoints and rollback** (P24) — snapshots under `refs/vibe/checkpoints`, restored
  with `vibe rollback --to`.
- **Coverage-sliced repair packs** (P25) — `vibe context --for-fix --trace` slices to the
  symbols a failing test actually executed, using the stdlib tracer. No pytest import inside
  `vibe` (invariant 5); it runs in a child process.
- **`vibe merge-check`** (P26) — conflict triples from `git merge-tree`, read-only, mutates
  nothing.
- **Budget feedback loop** (P27) — `vibe budget --tune` replays the efficiency ledger through a
  PI controller and writes a *recommendation* to `docs/budget-state.json`. `policy.yaml` is
  never written (invariant 2). A `prepare-commit-msg` hook appends a
  `Vibe-Tokens: <n|proxy:<bytes>|unmeasured>` trailer.

## [2.1.0] — 2026-07-28

The context layer. Phases 14–17.

### Added
- **Context packer and summary cache** (P14) — `vibe context` builds a pack from the phase's
  `Read:` line; `docs/cache/` holds architecture, contract, and module summaries. Invariant 12
  dates from here: context is packed, never pasted.
- **AST slicing and diff-aware repair packs** (P15) — `vibe/slice.py` extracts just the symbols
  under discussion using the stdlib `ast` module, regex elsewhere.
- **Token budget controller and model router** (P16) — `vibe budget`, `vibe route STAGE`, and
  the `efficiency` block in `governance.json` (`off` / `advisory` / `enforced`). The router
  resolves a configured model id for a stage and never calls a model.
- **Efficiency analytics and the lean-rules audit** (P17) — `vibe report --efficiency`, and
  `vibe doctor`'s resident-instruction budget and duplication checks, enforcing invariants 10
  and 11. Invariant 13 dates from here: every metric carries `source: measured|unmeasured`, and
  byte/file proxies are labelled as proxies.

## [2.0.0] — 2026-07-28

First complete release. Phases 00–13.

### Added
- **The CLI** — `vibe status|gate|approve|reject|verify|report|hooks|shims|doctor|init`, stdlib
  only, uniform exit codes: 0 success, 1 check failed, 2 blocked by governance,
  3 misconfiguration.
- **State v2 and governance core** (P01) — `docs/state.json` with enforced status transitions,
  `docs/governance.json`, and the four byte-stable contracts in `docs/contracts/`, frozen after
  this phase under invariant 6.
- **Guard hardening** (P02) — the `PreToolUse` hook: read-scope enforcement against the phase's
  `Read:` line with a subagent exemption, plus unconditional governance blocking of writes to
  `governance.json`, `policy.yaml`, `approvals/**`, `evidence/**`, and `contracts/**`, and of
  `vibe approve|reject|hooks uninstall` invocations.
- **Gate, evidence ledger, deviations** (P04) — `scripts/gate` stays language-native and dumb;
  `vibe gate` is what writes state.
- **Human gate** (P05, P06) — `human_gate: off → on → signed`. `signed` binds an approval to a
  verified SSH git signature checked against `signers_file`.
- **Attribution and commit trailers** (P07) — client and model detected from the environment,
  stdlib only.
- **Git hook tier** (P08) — `vibe hooks install` writes `pre-commit` and `pre-push`, so
  governance binds in Codex, Cursor, Aider, and a bare terminal, not just Claude Code.
- **Policy and secret scanning** (P09) — `docs/policy.yaml` parsed by a hand-rolled YAML subset
  parser (invariant 5), `require_human` globs, and a regex secret scan with optional `gitleaks`
  passthrough.
- **Shim generator** (P10) — one `AGENTS.md` projected into `.cursor/rules/session.mdc`,
  `.github/copilot-instructions.md`, `CONVENTIONS.md`, `.aider.conf.yml`, `.windsurfrules`, and
  `.continue/rules.md`. `vibe shims --check` fails on drift.
- **`vibe-init` and the skill surface** (P11) — the prerequisite interview, the `next` and
  `approve` skills, and the `explorer` subagent.
- **`vibe report` and `vibe verify`** (P12) — audit trail as md/json/html; `verify` recomputes
  evidence hashes and reports `verified` / `unverified` / `tampered`.
- **Packaging, starter packs, CI, docs** (P13) — packs for `nextjs-app`, `fastapi-service`, and
  `cli-tool`, and `.github/workflows/vibe.yml` as the tier-3 backstop.

[Unreleased]: https://github.com/teljothomas/vibe-kit/compare/v2.2.0...HEAD
[2.2.0]: https://github.com/teljothomas/vibe-kit/releases/tag/v2.2.0
[2.1.0]: https://github.com/teljothomas/vibe-kit/releases/tag/v2.1.0
[2.0.0]: https://github.com/teljothomas/vibe-kit/releases/tag/v2.0.0
