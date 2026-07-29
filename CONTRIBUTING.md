# Contributing to vibe-kit

vibe-kit is a build protocol before it is a codebase, so contributions are judged against the
protocol's invariants first and its code style second. A patch that is clean, tested, and
violates invariant 5 will be declined.

Read [`docs/invariants.md`](docs/invariants.md) before writing anything. It is 26 lines.

---

## Before you propose anything: check the rejected list

[`vibe-bootstrap-kit.md` §8](vibe-bootstrap-kit.md) records what has already been proposed,
what was adopted, what was adopted with modifications, and what was rejected — each with the
reason. Four entries are already closed:

| Proposal | Verdict |
|---|---|
| Cross-platform gate/guard | Adopted, modified — one implementation + OS shims |
| Phase amendment process | Adopted, modified — scoped by blast radius |
| `resolved_deviations` | Adopted as-is |
| Structured gate output | Adopted, trimmed — no `suggestion` field |
| `.vibe-deviation` self-authorized reads | **Rejected** — the agent writing its own permission slip is not a guard |
| `preview.md` dry-run | **Rejected** — duplicates a gate that already exists |
| `deviations.log` file | **Rejected as scaffold** — derived state that goes stale |
| Contract backward-compat checker | **Deferred** — its own project |

**If your idea is in that table, the burden is new evidence, not a restatement.** Reopening a
rejected proposal is welcome when you can show the reasoning was wrong or the world changed —
say which, in the issue.

New verdicts get appended to that table in the same PR that implements them.

---

## The three kinds of change

### 1. Ordinary code and docs

Fork, branch, patch, PR. The bar:

```bash
python -m pytest -q            # must stay green — 530 tests, ~3-4 min
python -m vibe doctor --strict # exit 0
python -m vibe verify          # exit 0
python scripts/gate --phase 27 # exit 0
```

No dependencies. `pip install` in a patch is an automatic decline — invariant 5 says stdlib
only, no yaml library, no required external binaries. `vibe/policy.py` hand-rolls a YAML
subset parser for exactly this reason; that is the standard the project holds itself to.

Tests live in `tests/phaseNN/` matching the phase that introduced the behaviour. A bug fix in
`vibe/context.py` gets its regression test in `tests/phase14/` or `tests/phase22/`, not in a
new directory.

### 2. A new starter pack

Packs live in `plugins/vibe-kit/templates/packs/<stack>/`. To be accepted a pack ships:

- `policy.yaml` with `token_budget:`, `models:`, and `module_roots:` filled in for that stack,
  parseable by `vibe/policy.py`'s subset parser.
- `gate` — native to the stack's own language, honouring the contract in
  [`INSTALL.md`](INSTALL.md#the-gate-is-yours): `--phase NN` / `--quick`, exit 0 on pass, one
  line of output. **It must pass without installing dependencies or touching the network.**
  The existing three syntax-check sources and run dependency-free tests precisely so the gate
  never needs the project's own venv or `node_modules` to exist first.
- `phases/phase-00.md` onward — a short starter set (scaffold → one feature → tests) that
  demonstrates the gate failing and then passing.
- A test in `tests/phase13/test_packs_gate_for_real.py` that builds a minimal project from the
  pack and asserts the gate actually exits 0. Skipping the toolchain is fine
  (`@pytest.mark.skipif(not NODE_AVAILABLE, ...)`); asserting nothing is not.

Open a **Phase pack proposal** issue first so the stack choice can be discussed before you
write the gate.

### 3. A protocol amendment

Changing an invariant, a contract in `docs/contracts/`, or the enforcement model is not an
ordinary PR. `docs/contracts/` is byte-stable after Phase 01 (invariant 6) — the files are
frozen, and changing one is an amendment, not an edit.

Open a **Protocol amendment** issue. It must state which of the 13 invariants the change
touches and why the invariant is wrong, not merely inconvenient. Amendments that add a rule to
`AGENTS.md` carry an extra burden: that file is read every session, it is capped at 40 lines by
`vibe doctor`, and it currently sits at 38. Every line you add there is a permanent
per-session tax on every user. Prefer enforcing in a hook, or deleting something else.

---

## Working inside this repo

This repo builds itself with its own protocol. If you have the plugin installed, the guard hook
will block reads outside the current phase's `Read:` line — that is expected, and the
`explorer` subagent is the way through it. If you are working without the plugin, follow
[`AGENTS.md`](AGENTS.md) by hand.

Install the git hooks so tier 2 runs on your commits too:

```bash
python -m vibe hooks install
```

The pre-commit hook runs a secret scan. It will block a commit that quotes a credential-shaped
string, including in documentation — describe the shape rather than pasting it.

Record any non-obvious decision as one appended entry in [`docs/decisions.md`](docs/decisions.md).
That file is append-only; its byte-stability is what makes prompt-cache prefixes hold.

## Commit messages

One line of subject, then why. The diff already says what changed.

## Licence

By contributing you agree your work is licensed under the [MIT License](LICENSE).
