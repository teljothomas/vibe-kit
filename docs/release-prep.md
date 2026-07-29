# release-prep — what this branch did, and what it deliberately did not

Branch purpose: take vibe-kit v2.2 from "feature-complete but unpublishable" to "ready to make
public", without changing what the product does.

Baseline going in: 530 tests green, `vibe verify` exit 0, `vibe doctor --strict` exit 0, and a
repository with no remote, no LICENSE, unresolved `<you>` placeholders in every documented
install command, two author identities, and two tracked junk files.

## Shipped

| Area | Change |
|---|---|
| Legal | `LICENSE` (MIT, 2025 Teljo), matching `plugin.json`'s long-standing SPDX claim |
| Identity | `Jack` → `Teljo` in both manifests; `.mailmap` folds two commit addresses; version unified to 2.2.0 across `plugin.json` and `vibe.__version__` (was 2.0.0 / 0.1.0) |
| Hygiene | `firebase-debug.log` and `docs/state.json.v1.bak` untracked; generated shims gitignored; `BUILD_PLAN.md` archived to `docs/archive/` |
| Docs | `README` rewritten as an entry point; `CONTRIBUTING`, `CODE_OF_CONDUCT`, `SECURITY`, `CHANGELOG`, three issue templates |
| Packaging | `pyproject.toml`, `pipx install vibe-kit`, `vibe` console script |
| CI | `test.yml` — 3 OSes × Python 3.9 / 3.11 / 3.13 |
| Bug fix | `vibe shims` generated an empty `.aider.conf.yml`; Aider loaded no protocol at all |
| Release tooling | `scripts/repo-setup.sh` — dry-run by default |
| Self-improvement | `docs/meta-improvement.md` |

## Not done, and why

**No GitHub repository was created, nothing was pushed, no release was published.** The repo
still has no remote. Creating a public repo is outward-facing and irreversible, so
`scripts/repo-setup.sh` holds the exact commands and does nothing until run with `--apply`.

**The `v2.2.0` tag is local only.** It is pushed by the same script.

**The local branch is still `master` while both workflows trigger on `main`.** A repo left on
master gets neither CI workflow and no branch protection. `repo-setup.sh` renames it as its
first step.

**The efficiency claim remains `unmeasured`, per invariant 13.** The A/B experiment needs two
full agent sessions with external token accounting and cannot be run from inside one session.
`README.md` now says so outright instead of omitting it, and `docs/meta-improvement.md` §2
specifies the experiment — including the ordering effect that would otherwise dominate it, since
the second build of the same spec is always cheaper.

**`docs/contracts/` was not touched.** Invariant 6 freezes it. Two consequences accepted
deliberately, both recorded in `docs/decisions.md`:

- Its `BUILD_PLAN.md §2.4`-style citations now name a file that lives at
  `docs/archive/BUILD_PLAN.md`. They are citations, not paths; nothing resolves them. Rewriting
  the identical strings elsewhere while the frozen copies could not change would have produced
  two spellings of one citation — invariant 11's exact failure mode.
- `docs/contracts/cli.md` still documents 10 commands and a `vibe shims --tools` flag that does
  not exist, against 17 implemented commands and a `--check` flag. **This is the largest known
  doc/code gap in the project.** It cannot be fixed by a patch; it needs a protocol amendment.
  `docs/meta-improvement.md` §1b raises it as an open question rather than leaving it to be
  rediscovered.

**The Python 3.9 CI leg has never actually run.** Only 3.13 is installed locally. Two tests in
`tests/phase13` were guarded with `@requires_tomllib` because the `cli-tool` pack's gate needs
3.11+; that reasoning is sound but unverified until CI runs for the first time. Expect the
first CI run to find something.

## Verified at the branch tip

```
python -m pytest -q            531 passed
python -m vibe doctor --strict exit 0
python -m vibe verify          exit 0, PACK-OK
python -m vibe shims --check   exit 0
python scripts/gate --phase 27 G-PASS phase-27
```

531, not 530: the Aider fix came with a regression test.
