# Output codes — G/D/E line grammars

Three line grammars cover every one-line result vibe-kit emits. The prefix is
a parser's anchor; the human-readable reason always stays as the line's
tail — codes prefix it, they never replace it.

## G — gate results

    G-PASS phase-NN
    G-FAIL phase-NN <test-id> — <reason>

Emitted by `scripts/gate` for its own run. `<test-id>` is the pytest node id
(e.g. `tests/x.py::test_y`) when the failure line is a pytest FAILED/ERROR
summary; otherwise the literal `gate`. `--quick` uses label `quick` in place
of `phase-NN`.

## D — deviations

    D-<class> <detail>

Printed by `vibe gate` and `vibe status` for each stored deviation. `<class>`
is one of a closed list — adding one needs an amendment, not just usage:

| class    | meaning                                                  |
|----------|-----------------------------------------------------------|
| scope    | changed file not named in the phase's `Build:` section    |
| budget   | token spend exceeded the phase's enforced budget          |
| route    | attributed model didn't match the configured route         |
| process  | a governance/process rule was bypassed or skipped          |
| contract | a change touched `docs/contracts/` without an amendment    |

Only `scope` is emitted today (`evidence.find_deviations`); the rest are
reserved names, fixed now so later emitters never have to invent or argue
over one.

## E — errors

    E:<ExcType>@<file>:<line> — <reason>

Emitted by `vibe`'s CLI entry point for any exception it catches — both
`VibeError` subclasses and unexpected bugs. `<file>:<line>` is the deepest
stack frame still inside the `vibe` package, skipping stdlib/argparse frames
above it. Deterministic: the same failure always yields the same E-line,
retry after retry. `<reason>` is `str(exception)`, or the exception's type
name when that string is empty. The exit code is the exception's own
`exit_code` (1/2/3, see `vibe/errors.py`) or 1 for anything else.

## Where each is produced

- `scripts/gate`: prints its own `G-PASS`/`G-FAIL` line and exits.
- `vibe gate`: reprints the phase's deviations as `D-` lines after the
  `G-` line from the underlying `scripts/gate` run.
- `vibe status`: reprints the current phase's active deviations as `D-`
  lines below the `deviations: N active, M resolved` summary.
- `vibe` (any subcommand): catches every exception once, at the top level,
  and prints one `E-` line instead of a raw traceback.
