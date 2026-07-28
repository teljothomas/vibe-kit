"""token_budget.by_phase/by_stage and models.routes — nested mappings (Phase 16)."""
from vibe import policy as policy_mod


def test_token_budget_by_phase_and_by_stage():
    text = (
        "token_budget:\n"
        "  per_phase: 50000\n"
        "  by_stage:\n"
        "    planning: 20000\n"
        "    implementation: 80000\n"
        "  by_phase:\n"
        "    16: 100000\n"
    )
    result = policy_mod._parse(text)
    assert result["token_budget"]["per_phase"] == 50000
    assert result["token_budget"]["by_stage"] == {"planning": 20000, "implementation": 80000}
    assert result["token_budget"]["by_phase"] == {"16": 100000}


def test_models_routes():
    text = (
        "models:\n"
        "  default: claude-sonnet-5\n"
        "  routes:\n"
        "    planning: claude-opus-5\n"
        "    summarize: claude-haiku-4-5\n"
    )
    result = policy_mod._parse(text)
    assert result["models"]["default"] == "claude-sonnet-5"
    assert result["models"]["routes"] == {
        "planning": "claude-opus-5", "summarize": "claude-haiku-4-5",
    }


def test_by_phase_and_routes_absent_by_default():
    result = policy_mod._parse("max_files_changed: 10\n")
    assert result["token_budget"] == {}
    assert result["models"] == {}


def test_existing_token_budget_shape_still_parses():
    """Backward compat: Phase 09's flat {per_phase, total} shape, no nested keys."""
    text = "token_budget:\n  per_phase: 50000\n  total: 500000\n"
    result = policy_mod._parse(text)
    assert result["token_budget"] == {"per_phase": 50000, "total": 500000}


def test_existing_models_shape_still_parses():
    text = "models:\n  allowed: [gemini-2.5-pro, gemini-2.5-flash]\n  default: gemini-2.5-flash\n"
    result = policy_mod._parse(text)
    assert result["models"]["allowed"] == ["gemini-2.5-pro", "gemini-2.5-flash"]
    assert result["models"]["default"] == "gemini-2.5-flash"
