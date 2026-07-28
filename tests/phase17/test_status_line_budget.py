"""`vibe status` line-count budget (Phase 17 Build line: "Assert `vibe status` stays
<=15 lines in a test; that number is itself a token budget.") -- against this repo's
own real state.json (Mock: nothing)."""
from vibe import cli


def test_vibe_status_output_stays_within_15_lines(capsys):
    code = cli.main(["status"])

    out = capsys.readouterr().out
    printed_lines = [line for line in out.splitlines() if line.strip()]
    assert code == 0
    assert len(printed_lines) <= 15
