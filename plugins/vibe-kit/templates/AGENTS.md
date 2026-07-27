# Session Protocol

## Enforced mechanically where the tool supports it
Hooks may block these. A block is a fact, not feedback — do not argue with it or retry.
- Read ONLY: docs/state.json + docs/phases/phase-{N}.md + files on its `Read:` line.
- Gate: run `scripts/gate`. Read the exit code, then at most one line:
  `FAIL phase-07 unit/auth:42 — expected 200, got 401`
  No stack traces, no full test output. Re-run to see more; never dump more.

## NOT enforced — you are the only thing enforcing these
Nothing will stop you from breaking these. Breaking them is how the build degrades.
- Write final code once. Edits are targeted diffs. No stubs, no full-file rewrites.
- Need a file outside the `Read:` line? Dispatch the `explorer` subagent; it returns
  <=10 lines. If the phase needs that file every time, the spec is wrong — amend the
  `Read:` line instead of repeating the lookup.
- Exploration, log-reading, verification: same rule. Never paste raw logs here.
- On gate pass the script appends to docs/state.json. Commit with a one-line message.
- Reply format: built / gate / next. <=5 lines. Stop.
- /clear between phases.

## Amendments
- Narrowing scope, splitting a phase, fixing a `Read:` line → edit the phase file,
  append one line to docs/decisions.md. No approval needed.
- Expanding scope, or touching docs/contracts/ → write docs/phases/phase-{N}-amend.md
  and stop. The gate refuses to pass while that file exists.
