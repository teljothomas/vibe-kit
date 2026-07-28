"""Efficiency block in governance DEFAULTS — absence stays legal (Phase 16)."""
import json

import pytest

from vibe import governance as governance_mod
from vibe.errors import Misconfigured

_REQUIRED = {
    "schema": 1, "human_gate": "off", "attribution": True, "secret_scan": True,
    "policy_file": "docs/policy.yaml", "signers_file": ".vibe/allowed_signers",
    "protected_paths": [],
}


def test_defaults_include_efficiency_block():
    assert governance_mod.DEFAULTS["efficiency"] == {
        "token_budget": "advisory", "model_route": "advisory",
    }


def test_missing_file_defaults_to_advisory(tmp_path):
    cfg = governance_mod.load(tmp_path / "nope.json")
    assert cfg["efficiency"] == {"token_budget": "advisory", "model_route": "advisory"}


def test_efficiency_key_absent_from_file_still_legal(tmp_path):
    path = tmp_path / "governance.json"
    path.write_text(json.dumps(_REQUIRED))
    cfg = governance_mod.load(path)
    assert cfg["efficiency"]["token_budget"] == "advisory"
    assert cfg["efficiency"]["model_route"] == "advisory"


def test_efficiency_enforced_is_valid(tmp_path):
    path = tmp_path / "governance.json"
    path.write_text(json.dumps({
        **_REQUIRED, "efficiency": {"token_budget": "enforced", "model_route": "off"},
    }))
    cfg = governance_mod.load(path)
    assert cfg["efficiency"]["token_budget"] == "enforced"
    assert cfg["efficiency"]["model_route"] == "off"


def test_efficiency_bad_mode_rejected(tmp_path):
    path = tmp_path / "governance.json"
    path.write_text(json.dumps({**_REQUIRED, "efficiency": {"token_budget": "yolo"}}))
    with pytest.raises(Misconfigured):
        governance_mod.load(path)
