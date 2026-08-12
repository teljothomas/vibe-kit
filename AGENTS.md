# Session Protocol — vibe-kit v2

One phase per session. Do not batch.

## Start a phase — read exactly this, in this order
1. `vibe status` — phase, status, gate, deviations. Never read `docs/state.json` directly.
2. `docs/phases/phase-NN.md` — the complete contract for this phase. Already written.
3. `vibe context --phase NN`, then read the single `docs/phases/phase-NN.context.md` it
   builds — not the files named on the `Read:` line one by one. The pack already inlines
   them (plus cached contracts/architecture summaries) into one bounded, deterministic
   file; reading the line's files individually is the manual-read cascade this step
   exists to avoid, and it is what the read-scope guard is enforcing against.
4. `docs/invariants.md` — only when the phase changes architecture or contracts.

That list is exhaustive. Steps 1-3 cost ~2k tokens; there is no fourth source you need.

## Enforced mechanically
Hooks may block these. A block is a fact, not feedback — do not argue with it or retry.
- Read scope is the list above; `guard.py` enforces it.
- Gate: `scripts/gate --phase NN`. Read the exit code, then at most one line:
  `FAIL phase-07 unit/auth:42 — expected 200, got 401`
  No stack traces, no test output. Re-run to see more; never dump more.

## Not enforced — you are the only thing enforcing these
- Write final code once. Targeted diffs. No stubs, no full-file rewrites.
- Need a file outside the `Read:` line? Dispatch the `explorer` subagent; it returns <=10
  lines. If the phase needs that file every time, amend the `Read:` line instead.
- Never re-read a file you just wrote. The edit applied or it errored.
- Reply format — this is the complete output, <=5 lines:
      built: <deliverables>
      gate:  <pass|fail + one line>
      next:  <phase N+1 name>
  Do not restate the contract, preview what you will do, or summarize what you did. The
  diff, the evidence file, and the commit trailers already say it, permanently and free.
- Commit the phase before clearing. One-line message.
- `/clear` between phases.

## Amendments
- Narrowing scope, splitting a phase, fixing a `Read:` line → edit the phase file, append
  one line to `docs/decisions.md`. No approval needed.
- Expanding scope, or touching `docs/contracts/` → write `docs/phases/phase-NN-amend.md`
  and stop. The gate refuses to pass while that file exists.
