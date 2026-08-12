"""vibe/budget.py — resolve budget, resolve spend, byte-proxy, report (Phase 16)."""
import json

from vibe import budget as budget_mod


# ---------------------------------------------------------------------------
# resolve_budget: per-phase override -> stage -> default
# ---------------------------------------------------------------------------

def test_resolve_budget_per_phase_override_wins():
    policy = {"token_budget": {
        "per_phase": 10, "by_stage": {"implementation": 20}, "by_phase": {"16": 30},
    }}
    assert budget_mod.resolve_budget(policy, phase="16", stage="implementation") == 30


def test_resolve_budget_falls_back_to_stage():
    policy = {"token_budget": {"per_phase": 10, "by_stage": {"implementation": 20}}}
    assert budget_mod.resolve_budget(policy, phase="99", stage="implementation") == 20


def test_resolve_budget_falls_back_to_default():
    policy = {"token_budget": {"per_phase": 10}}
    assert budget_mod.resolve_budget(policy, phase="99", stage="testing") == 10


def test_resolve_budget_none_when_unset():
    assert budget_mod.resolve_budget({}, phase="16") is None


# ---------------------------------------------------------------------------
# resolve_spend: transcript adapter -> env adapter -> unmeasured
# ---------------------------------------------------------------------------

def test_resolve_spend_unmeasured_by_default():
    spent, source = budget_mod.resolve_spend(environ={})
    assert spent is None
    assert source == "unmeasured"


def test_resolve_spend_env_adapter():
    spent, source = budget_mod.resolve_spend(environ={"VIBE_TOKENS_SPENT": "4321"})
    assert spent == 4321
    assert source == "env"


def test_resolve_spend_bad_env_value_falls_back_to_unmeasured():
    spent, source = budget_mod.resolve_spend(environ={"VIBE_TOKENS_SPENT": "not-a-number"})
    assert spent is None
    assert source == "unmeasured"


def test_resolve_spend_transcript_adapter(tmp_path):
    transcript = tmp_path / "session.jsonl"
    lines = [
        json.dumps({"message": {"usage": {"input_tokens": 100, "output_tokens": 50}}}),
        json.dumps({"message": {"usage": {
            "input_tokens": 10, "output_tokens": 5,
            "cache_creation_input_tokens": 2, "cache_read_input_tokens": 3,
        }}}),
        json.dumps({"type": "system"}),  # no usage record — ignored
        "",  # blank line — ignored
    ]
    transcript.write_text("\n".join(lines) + "\n")

    spent, source = budget_mod.resolve_spend(environ={
        "CLAUDE_TRANSCRIPT_PATH": str(transcript), "VIBE_TOKENS_SPENT": "999",
    })

    assert source == "claude-code-transcript"
    # Cost-equivalent, not a flat sum: output 5x, cache write 1.25x, cache read 0.1x.
    assert spent == round((100 + 10) * 1.0 + (50 + 5) * 5.0 + 2 * 1.25 + 3 * 0.1)


def test_transcript_usage_reports_both_meters(tmp_path):
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(json.dumps({"message": {"usage": {
        "input_tokens": 1000, "output_tokens": 1000,
        "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 1000,
    }}}) + "\n")

    usage = budget_mod.transcript_usage(transcript)

    assert usage["raw_total"] == 4000
    assert usage["cost_equivalent"] == 1000 + 5000 + 1250 + 100
    assert usage["output_tokens"] == 1000


def test_cache_read_heavy_session_is_not_charged_like_input(tmp_path):
    """The bug this replaced: 10M cache reads read as 10M spend instead of 1M."""
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(json.dumps({"message": {"usage": {
        "cache_read_input_tokens": 10_000_000,
    }}}) + "\n")

    assert budget_mod.transcript_usage(transcript)["cost_equivalent"] == 1_000_000


def test_report_labels_the_unit_and_keeps_the_raw_sum(tmp_path):
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(json.dumps({"message": {"usage": {
        "input_tokens": 10, "output_tokens": 10,
    }}}) + "\n")

    rpt = budget_mod.report({}, environ={"CLAUDE_TRANSCRIPT_PATH": str(transcript)})

    assert rpt["unit"] == budget_mod.COST_EQUIVALENT
    assert rpt["spent"] == 60
    assert rpt["raw_tokens"] == 20


def test_env_adapter_spend_stays_raw_and_is_labelled_raw():
    rpt = budget_mod.report({}, environ={"VIBE_TOKENS_SPENT": "4321"})

    assert rpt["unit"] == budget_mod.RAW
    assert rpt["spent"] == 4321
    assert rpt["raw_tokens"] is None


def test_resolve_spend_transcript_missing_falls_back_to_env(tmp_path):
    spent, source = budget_mod.resolve_spend(environ={
        "CLAUDE_TRANSCRIPT_PATH": str(tmp_path / "nope.jsonl"), "VIBE_TOKENS_SPENT": "55",
    })
    assert spent == 55
    assert source == "env"


def test_resolve_spend_transcript_with_no_usage_records_falls_back(tmp_path):
    transcript = tmp_path / "empty.jsonl"
    transcript.write_text(json.dumps({"type": "system"}) + "\n")
    spent, source = budget_mod.resolve_spend(environ={
        "CLAUDE_TRANSCRIPT_PATH": str(transcript), "VIBE_TOKENS_SPENT": "7",
    })
    assert spent == 7
    assert source == "env"


def test_discover_transcript_no_session_id_returns_none():
    assert budget_mod.discover_transcript(environ={}) is None


# ---------------------------------------------------------------------------
# byte_proxy: always computed, always a proxy
# ---------------------------------------------------------------------------

def test_byte_proxy_reads_context_pack(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs" / "phases").mkdir(parents=True)
    pack = tmp_path / "docs" / "phases" / "phase-16.context.md"
    pack.write_text("hello world")
    assert budget_mod.byte_proxy("16") == len(b"hello world")


def test_byte_proxy_none_when_no_pack(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert budget_mod.byte_proxy("16") is None


# ---------------------------------------------------------------------------
# report(): the full budget/spent/remaining/source/proxy bundle
# ---------------------------------------------------------------------------

def test_report_over_budget():
    policy = {"token_budget": {"per_phase": 10}}
    rpt = budget_mod.report(policy, phase="16", override_spent=15, environ={})
    assert rpt["over_budget"] is True
    assert rpt["remaining"] == -5
    assert rpt["source"] == "set"


def test_report_under_budget_not_over():
    policy = {"token_budget": {"per_phase": 100}}
    rpt = budget_mod.report(policy, phase="16", override_spent=15, environ={})
    assert rpt["over_budget"] is False
    assert rpt["remaining"] == 85


def test_report_unmeasured_still_reports_proxy_and_is_not_over(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs" / "phases").mkdir(parents=True)
    (tmp_path / "docs" / "phases" / "phase-16.context.md").write_text("x" * 42)

    rpt = budget_mod.report({}, phase="16", environ={})

    assert rpt["budget"] is None
    assert rpt["spent"] is None
    assert rpt["source"] == "unmeasured"
    assert rpt["over_budget"] is False
    assert rpt["proxy_bytes"] == 42
