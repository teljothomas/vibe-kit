import json

import pytest

from vibe import governance as gov_mod
from vibe.errors import Misconfigured


def test_load_missing_file_returns_defaults(tmp_path):
    config = gov_mod.load(tmp_path / "governance.json")
    assert config["schema"] == 1
    assert config["human_gate"] == "off"
    assert "docs/governance.json" in config["protected_paths"]


def test_load_merges_overrides_onto_defaults(tmp_path):
    p = tmp_path / "governance.json"
    p.write_text(json.dumps({"schema": 1, "human_gate": "on"}))
    config = gov_mod.load(p)
    assert config["human_gate"] == "on"
    assert config["attribution"] is True


def test_load_rejects_bad_human_gate(tmp_path):
    p = tmp_path / "governance.json"
    p.write_text(json.dumps({"schema": 1, "human_gate": "maybe"}))
    with pytest.raises(Misconfigured):
        gov_mod.load(p)


def test_load_rejects_bad_schema(tmp_path):
    p = tmp_path / "governance.json"
    p.write_text(json.dumps({"schema": 99}))
    with pytest.raises(Misconfigured):
        gov_mod.load(p)


def test_load_rejects_invalid_json(tmp_path):
    p = tmp_path / "governance.json"
    p.write_text("{not json")
    with pytest.raises(Misconfigured):
        gov_mod.load(p)


@pytest.mark.parametrize("path,expected", [
    ("docs/governance.json", True),
    ("docs/policy.yaml", True),
    ("docs/approvals/phase-01.json", True),
    ("docs/evidence/phase-01.json", True),
    ("docs/contracts/state.schema.json", True),
    ("vibe/state.py", False),
    ("README.md", False),
])
def test_is_protected(path, expected):
    config = gov_mod.DEFAULTS
    assert gov_mod.is_protected(config, path) is expected


def test_is_protected_normalizes_windows_separators():
    config = gov_mod.DEFAULTS
    assert gov_mod.is_protected(config, "docs\\approvals\\phase-01.json") is True
