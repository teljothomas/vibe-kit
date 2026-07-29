# vibe-kit meta-improvement prompt

Paste this whole file into a fresh conversation with an agentic IDE that has the vibe-kit repo
open. It is written to be executed, not read: every section ends in a command, a file to write,
or a decision with a stated bar.

It assumes nothing about the conversation it lands in. It re-derives what it needs.

---

## 0. Ground rules that override anything else in this file

1. **The 13 invariants in `docs/invariants.md` are the product.** Read that file first — it is
   26 lines. Any proposal below that violates one is dead on arrival, no matter how good.
   §7 of this document is the checklist you run before proposing anything.
2. **`docs/contracts/` is byte-stable** (invariant 6). You may read it. You may not edit it.
   A change there is a protocol amendment, which is an issue, not a patch.
3. **Never estimate and call it a measurement** (invariant 13). Any number you produce carries
   `source: "measured"` or `source: "unmeasured"` with `value: null`. A byte count standing in
   for a token count is a *proxy* and is labelled one, every time it appears.
4. **Prefer deleting to adding** (invariants 9, 10, 11). The bar for a new rule in `AGENTS.md`
   is not "is this useful" — it is "is this useful enough to tax every session forever, and is
   there truly no hook, schema, or test that could settle it instead."
5. Work one section at a time. Report findings before moving on. Do not batch.

Establish the baseline before anything else:

```bash
python -m pytest -q            # expect: 530 passed
python -m vibe doctor --strict # expect: exit 0
python -m vibe verify          # expect: exit 0, PACK-OK <root8>
python -m vibe --version
```

If any of those is not green, stop and fix that first. Everything below assumes a green tree.

---

## 1. Probing questions — answer with evidence from the repo, not from memory

Answer each with a file path and line number, or the word **unknown**. "Unknown" is a finding;
a plausible-sounding guess is a defect. Work through them in order; each section's answers feed
the experiments in §2 onward.

### 1a. The thesis

- The claim is that mechanical enforcement degrades less than prose over a long session. What
  in this repo would *falsify* that? If nothing could, the claim is not empirical — say so.
- The guard hook costs zero tokens at rest. What does it cost when it fires? Count the tokens
  in a block message, multiply by a realistic block rate, and compare against the tokens a
  wrongly-scoped read would have cost. At what block rate does the guard stop paying for
  itself?
- `AGENTS.md` is 38 lines against a 40-line cap. Which 5 lines earn their place least? For each,
  name the hook, schema, or test that could replace it — or concede it cannot be mechanized.
- Invariant 7 says zero tokens at rest. Is that actually true of the *skills*? A skill's
  description is resident in every session that has the plugin installed. Measure the real
  resident cost of installing the plugin: sum the description fields in `plugin.json`,
  `marketplace.json`, all `SKILL.md` frontmatter, and `agents/explorer.md`.

### 1b. Under-documented areas

- Which of the 17 subcommands has no prose documentation anywhere outside `--help`? Cross-check
  the argparse tree in `vibe/cli.py:build_parser` against `docs/contracts/cli.md`, `README.md`,
  `INSTALL.md`, and `vibe-kit-usage-plan.md`.
- `docs/contracts/cli.md` is frozen at 10 commands and documents a `vibe shims --tools` flag
  that does not exist; the implementation has `--check` and there are 17 commands. Byte-stability
  forbids editing it. **Where should the other 7 be documented, given that the natural home is
  frozen?** Propose the answer as an amendment issue, not a patch.
- `.efficiency.json` has no schema, deliberately — see the reasoning in `vibe/evidence.py`'s
  `write_efficiency`. Is that still the right call now that 12 sidecars exist and `vibe budget
  --tune` consumes them? What breaks first if a future field is misspelled?
- Which module has the least test coverage relative to its size? Use §2's coverage run, not
  intuition.

### 1c. Performance

- The suite takes ~4 minutes for 530 tests. Where does the time actually go?
  `python -m pytest -q --durations=25`. How much is `subprocess` calls to `git`?
- `vibe context` is on the hot path — the agent runs it every phase. Time it:
  `python -m vibe context --phase 27` under `python -X importtime -m vibe ...` to separate
  import cost from work. Does import time dominate for the short commands (`status`, `route`)?
- `docs/cache/context-log.jsonl` grows monotonically and is gitignored. At what size does
  `vibe budget --tune` become slow? Generate a synthetic log of 10k entries and measure.
- `vibe/policy.py` hand-rolls a YAML subset parser (invariant 5). Fuzz it: feed it malformed
  and adversarial input and confirm it fails cleanly with exit 3 rather than raising an
  unhandled traceback or silently misparsing.

### 1d. Extensibility

- What is the actual contract a new guard implementation must satisfy? It is currently implicit
  in `plugins/vibe-kit/scripts/guard.py`. §3 makes you write it down.
- `guard.py` deliberately duplicates `DEFAULT_PROTECTED_PATHS` from `vibe/governance.py` so it
  can ship standalone. That is two homes for one list, in tension with invariant 11. What test
  would catch them drifting apart? Does it exist?
- Adding an 18th subcommand today means editing `build_parser` and an if-chain in `main()`.
  What is the smallest change that makes commands registrable rather than hardcoded — and is
  that worth it at 17, or is the if-chain honest?

### 1e. User experience

- Run `vibe init` in an empty directory and do the interview as a first-time user. Where do you
  have to guess? Record every question you could not answer confidently.
- A user whose gate fails sees one line. Is that line enough to act on in each of the three
  starter packs? Break each pack deliberately and read what comes out.
- What happens when someone installs the plugin but never runs `vibe init`? Confirm the guard
  no-ops (it should — it exits 0 when `docs/state.json` is absent) and that the failure mode is
  silence, not a broken session.
- The README says the efficiency claim is unmeasured. Does a first-time reader reach that
  sentence before or after deciding to adopt? Should it move?

---

## 2. Efficiency measurement — fill the evidence ledger

This is the single highest-value gap in the project. Invariant 13 is currently satisfied by
honest abstention: three metrics in `vibe/efficiency.py` are hardcoded `unmeasured` because
nothing collects the data. Fix that, in this order.

### 2a. Understand the current shape first

```bash
python -m vibe report --efficiency --format json --out /tmp/eff.json
cat docs/evidence/phase-27.efficiency.json
```

Every metric is `{value, unit, source, note}`. The three unmeasured ones are
`context_selection_ratio`, `cache_hit_rate`, and `hook_block_rate`. Read the `note` on each —
it names the data source that does not exist yet. That note is the specification.

The sidecar shape (`phase`, `mode`, `budget`, `route`, `pack`) is de-facto, not schema'd, and
the filename must match `^phase-(\d{2})\.efficiency\.json$` (`vibe/budget.py`). Do not
"tidy" the shape; `vibe budget --tune` reads it.

### 2b. Instrument the three unmeasured metrics

Each needs a collection point that is deterministic and costs no model tokens (invariant 9).

**`hook_block_rate`** — the easiest, do it first. `guard.py` already knows when it blocks; it
just does not record it. Append one JSON line per decision to a gitignored counter file:
`{"at": <iso>, "tool": <name>, "decision": "allow"|"block", "rule": "read-scope"|"governance"}`.
Constraints: the guard must stay standalone (it ships into projects without `vibe` on the
path), must never fail a session because logging failed — wrap in `try/except`, and must not
slow the hot path. Then `hook_block_rate = blocks / total`, `source: "measured"`.

**`cache_hit_rate`** — `vibe/cache.py` decides staleness by commit distance. Record hit/miss at
that decision point into `docs/cache/context-log.jsonl`, which already exists and is already
gitignored.

**`context_selection_ratio`** — packed bytes over candidate bytes. `vibe/context.py` knows both
at build time. This is a **proxy** for the token ratio and must be labelled one in the `note`,
per invariant 13, unless you tokenize (you cannot — that needs a tokenizer, which is a
dependency, which is invariant 5).

### 2c. The controlled experiment

The headline claim — fewer tokens per approved change — needs an A/B build, and it cannot be
run from inside a single agent session. Specify it so someone can:

- **Subject**: one small project, ~8 phases, buildable in a day. Same spec both arms.
- **Arm A**: vibe-kit installed. **Arm B**: the same `AGENTS.md` content pasted as a plain
  instruction file, no hooks, no `vibe`, no packs.
- **Controls**: same model, same starting prompt, same person, `/clear` between phases in both
  arms. Alternate which arm goes first across trials — the second build of the same spec is
  always cheaper, and that ordering effect is larger than the effect being measured.
- **Instrumentation**: token counts come from the agent harness's own usage reporting, not from
  vibe. Record per phase: input tokens, output tokens, cache-read tokens, wall clock, gate
  attempts before pass, and human interventions.
- **Primary metric**: tokens per *approved* change — not tokens per session. An arm that burns
  fewer tokens producing rejected work is not winning.
- **Honesty bar**: n=1 is an anecdote. Report it as one, with `source: "measured"` on the
  observation and an explicit note that a single trial does not establish an effect. Do not
  promote an anecdote to the README as a headline number.
- **Write the result** to `.efficiency.json` at the repo root with `source: "measured"`, or
  leave the claim marked unmeasured. Those are the only two options.

### 2d. Regression guard

Whatever you instrument, add a test that fails if a metric silently regresses from `measured`
back to `unmeasured` — that is the failure mode that quietly hollows out the ledger.

---

## 3. New platform support — the guard hook contract

Today the guard is a Claude Code `PreToolUse` hook. Tier 1 exists only there; users on Cursor,
Continue, and Codex get tiers 2 and 3 only. Before porting anything, **write the contract down**
— its absence is why a port is risky.

### 3a. Extract the contract

Read `plugins/vibe-kit/scripts/guard.py` and produce `docs/contracts/guard.md`. **Stop**: that
directory is frozen. Propose it as an amendment, or place it outside `docs/contracts/` and say
where. Either way the contract must state:

| Element | Current Claude Code behaviour |
|---|---|
| Invocation | `PreToolUse`, matcher `Bash\|Read\|Grep\|Glob\|Write\|Edit\|NotebookEdit` |
| Input | one JSON event on stdin |
| Allow | exit 0 |
| Block | exit 2, one line of reason on stderr (invariant 8) |
| Unparseable input | exit 0 — never break a session over a malformed payload |
| No `docs/state.json` | exit 0 — un-scaffolded repos are not governed |
| Escape hatch | `VIBE_GUARD=off` |
| Subagent exemption | read-scope only; governance blocks never exempt |

The subagent exemption is the load-bearing subtlety: without it the explorer agent cannot do
its job and the read-scope rule deadlocks. **A platform with no subagent concept cannot use
read-scope enforcement as specified** — say so plainly rather than shipping a port that
strands users. That is the first question to answer for each target below.

### 3b. Evaluate each target

For **Cursor**, **Continue**, and **Codex**, answer from current official docs — check, do not
assume, and cite the doc URL and the date you checked:

1. Is there a pre-tool-execution hook that can **block**, not merely observe? Observation-only
   is not tier 1, and shipping it as tier 1 is a lie.
2. Can it block *reads*, or only shell commands? Read-scope is the harder half.
3. Is there a subagent or equivalent quarantine? If not, see above.
4. Is the hook configured per-repo (shippable via `vibe init`) or only per-user (not
   shippable)?

**Cursor is already answered** — checked 2026-07-29, and the answers are in `INSTALL.md`
under "Porting the guard to Cursor". Summary: `beforeShellExecution` and `beforeReadFile` both
deny; `.cursor/hooks.json` is project-level so `vibe init` can ship it; `subagentStart` carries
a `subagent_type`, so the escape hatch exists. Two traps, both of which will bite a naive port:

- Cursor expects a **JSON object on stdout** (`{"permission": "deny", ...}`), not exit 2 with
  stderr. `guard.py` cannot be pointed at Cursor unchanged — it needs an adapter around the
  decision logic. Factor the decision out; do not fork the file.
- Cursor's hooks **fail open** by default. A crashing or slow guard silently allows the action
  while still appearing installed. Governance hooks must set `failClosed: true`.

Re-verify both before implementing; hook APIs move. Then do Continue and Codex, which are open.
For each, if the platform cannot block, say so and document it as tier 2+3 only.

### 3c. Ship or don't

Only after 3a and 3b: implement one port, with tests that assert exit 2 blocks and exit 0
allows, and update the tier table in `README.md` and `SECURITY.md` to say which platforms have
tier 1. If a platform cannot block, document it as tier 2+3 only. Do not blur the tiers.

---

## 4. Phase library growth

Three packs exist: `nextjs-app`, `fastapi-service`, `cli-tool`. Criteria for a fourth are in
`CONTRIBUTING.md` §2. Enforce them literally:

- The gate must pass **without installing dependencies and without touching the network**. This
  is the criterion that kills most proposals. Verify by running the gate in a container with no
  network and an empty package cache — not by reading the script.
- The gate is native to the stack's own language. A Python gate in a Go project violates
  invariant 4's spirit and adds an interpreter dependency to a project that had none.
- `policy.yaml` must parse with `vibe/policy.py`'s subset parser. Test it, do not eyeball it.
- A test in `tests/phase13/test_packs_gate_for_real.py` must build a minimal project and assert
  the gate exits 0. Skipping when the toolchain is absent is fine; asserting nothing is not.

**A caution learned the hard way**: `tests/phase13`'s `cli-tool` tests needed
`@requires_tomllib` because that pack's gate uses `tomllib` (3.11+) while CI runs 3.9. Any new
pack must declare its own floor, and its test must skip below it rather than fail. Check this
before merging, not after CI goes red.

Rank candidate stacks by how many users are blocked without a pack, not by how interesting the
gate is to write.

---

## 5. State bloat prevention

`state.json` staying ~300 tokens is a load-bearing claim in the README ("you can't bloat what
you can't hand-write"). It is currently unenforced by any test. Fix that:

```
Write a test in tests/phase01/ that:
  1. Builds a state file through 100 simulated phase completions, using vibe/state.py's own
     append path — not a hand-written fixture, which would prove nothing about real growth.
  2. Asserts the serialized size stays under a stated byte ceiling that stands in for ~300
     tokens, labelled as the proxy it is (invariant 13). ~4 chars/token is the usual
     approximation; state the assumption in the test.
  3. Identifies which field grows without bound. `log` is the obvious candidate: it appends one
     entry per phase and nothing ever prunes it.
```

Then answer the design question the test exposes: **should `log` be capped, rolled, or moved?**
It is the audit trail `vibe report` reconstructs, so truncating it destroys evidence. Options
worth costing: keep the last N in `state.json` and spill older entries to
`docs/evidence/`, which is already the durable record; or keep only fields `vibe status` reads
and derive the rest. Do not implement before costing it against `vibe report` and `vibe verify`,
both of which read the log.

Also check the sibling caps, which `vibe doctor` does enforce: `AGENTS.md` ≤ 40 (currently 38 —
two lines of headroom), `CLAUDE.md` ≤ 20, any `SKILL.md` ≤ 60.

---

## 6. Contributors, docs, and triage

### 6a. Triage against the rejected table

`vibe-bootstrap-kit.md` §8 holds the adopted/rejected proposals table. Triage every new issue
against it first:

- **In the table as Rejected** → ask for the new evidence. Which reasoning was wrong, or what
  changed? No new evidence, close with a link to the row. This is not rudeness; it is the
  mechanism that keeps a protocol from re-litigating itself into mush.
- **In the table as Adopted/Deferred** → link the row, discuss the delta only.
- **Not in the table** → triage normally. If it results in a verdict, **append a row in the
  same PR that implements it.** A table that stops being updated stops being usable, and then
  the next maintainer re-litigates everything.

Watch for the two rejections that get re-proposed most, and recognize them in new clothes:
agent-self-authorized read exemptions (`.vibe-deviation` was one shape; "let the agent add to
its own `Read:` line" is another), and derived state written to a file that can go stale
(`deviations.log` was one shape).

### 6b. Documentation coherence

There are 7 markdown files at the root and 36 under `docs/`. Audit for redundancy — invariant 11
is "one rule, one home," and it applies to docs as much as to governance. Known candidates,
verify each before acting:

| File | Suspicion |
|---|---|
| `vibe-bootstrap-kit.md` | v1 design doc. §2–§5 superseded by `vibe/init.py`, the state schema, `AGENTS.md`, `vibe/shims.py`. **§8 is its one unique asset** — relocate that before retiring anything |
| `vibe-kit-usage-plan.md` | overlaps `INSTALL.md` (install, shims) and `README.md` (component map). Three files, two install narratives |
| `docs/v22-runbook.md` | covers phases 18–27, all complete. Spent |
| `docs/phases/phase-20.context.md` | a generated context pack committed by accident; every other phase has exactly one file. Now gitignored, still tracked — check |
| `docs/decisions.md` | 39 KB and append-only by design. Not redundant. **Do not "clean it up"** — its byte-stability is what holds the prompt-cache prefix |

The bar for deleting: every unique fact it holds has a home elsewhere, and no `Read:` line or
`docs/contracts/` citation points at it. Check `git grep -l <filename>` before removing
anything, and remember that `docs/contracts/` citations cannot be updated (invariant 6) — if a
frozen file points at it, it stays or the pointer dangles.

There must be exactly one entry point. `README.md` is it. Anything a newcomer needs is reachable
from its docs index in one hop.

### 6c. Orphan check

```bash
# markdown nothing links to
git ls-files '*.md' | while read -r f; do
  git grep -qF "$(basename "$f")" -- '*.md' ':!'"$f" || echo "orphan: $f"
done
```

---

## 7. Invariant compliance checklist — run before proposing anything

Every proposal answers all 13. "N/A" is a valid answer; a blank is not.

| # | Invariant | Question your proposal must answer |
|---|---|---|
| 1 | No server, daemon, MCP, network | Does it open a socket, poll a URL, or need a process to be running? A network call is the single fastest way to be rejected |
| 2 | Agent cannot approve its own work | Can the agent reach it? Can it disable the thing that says no? Two independent layers must still block `governance.json`, `policy.yaml`, `approvals/**` |
| 3 | `vibe` is machine-level, like git | Does it push vibe into a project's dependency list, lockfile, or virtualenv? |
| 4 | `scripts/gate` stays language-native and dumb | Does it add logic to the gate? The gate runs checks and exits 0/1. It never writes state |
| 5 | Stdlib only | Any new import outside the stdlib? Any required external binary? A yaml library is the classic violation — `vibe/policy.py` exists because of this |
| 6 | `docs/contracts/` byte-stable | Does it edit a contract? Then it is an amendment, not a patch |
| 7 | Zero tokens at rest | Does it add anything that loads into context without being invoked? Skill descriptions count |
| 8 | Every refusal states its reason in one line | Does every new failure path print one line naming the cause? |
| 9 | Never spend model tokens on what a script can settle | Could a hook, schema, cache, or test do this deterministically instead? If yes, it must |
| 10 | Resident budget is a hard cap | Lines added to `AGENTS.md` (38/40), `CLAUDE.md` (/20), any `SKILL.md` (/60)? |
| 11 | One rule, one home | Is this rule now stated in two places? `vibe doctor`'s duplication audit catches the governance files; it does not catch docs |
| 12 | Context is packed, never pasted | Does it encourage reading the repo directly instead of a pack? |
| 13 | Efficiency claims measured or marked unmeasured | Every number: `source: measured` or `unmeasured` + `value: null`. Every byte/file proxy labelled a proxy |

Anything touching invariants 1, 2, 5, or 6 is a protocol amendment: open the
**Protocol amendment** issue and stop. Do not send a patch first.

---

## 8. Output format

Report as:

```
findings:  <what you established, with file:line — "unknown" is a finding>
proposals: <ranked, each with its invariant checklist result>
measured:  <numbers you actually collected, with source: measured>
unmeasured: <what you could not measure and why>
next:      <the single highest-value change, and why it beats the runner-up>
```

Rank proposals by users unblocked per line of resident instruction added. A change that helps
many people and adds zero lines to `AGENTS.md` beats a clever one that adds three.

Do not implement anything in the same pass that proposed it. Propose, get a verdict, then build
— the same discipline the protocol imposes on everyone else.

---

## 9. Finish

Every change lands with the suite green and one appended line in `docs/decisions.md` recording
why — not what; the diff says what.

```bash
vibe doctor --strict && vibe verify
```
