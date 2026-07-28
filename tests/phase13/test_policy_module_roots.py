from pathlib import Path

import pytest

from vibe import policy


def test_module_roots_defaults_to_empty_list_when_absent():
    result = policy._parse("max_files_changed: 10\n")
    assert result["module_roots"] == []


def test_module_roots_block_list():
    text = "module_roots:\n  - \"app/\"\n  - \"lib/\"\n"
    result = policy._parse(text)
    assert result["module_roots"] == ["app/", "lib/"]


def test_module_roots_inline_list():
    text = 'module_roots: ["app/", "lib/"]\n'
    result = policy._parse(text)
    assert result["module_roots"] == ["app/", "lib/"]


@pytest.mark.parametrize("pack", ["nextjs-app", "fastapi-service", "cli-tool"])
def test_each_pack_policy_yaml_parses_with_token_budget_models_and_module_roots(pack):
    path = Path("plugins/vibe-kit/templates/packs") / pack / "policy.yaml"
    result = policy.load(str(path))

    assert result["token_budget"].get("per_phase")
    assert result["token_budget"].get("total")
    assert result["models"].get("default")
    assert result["models"].get("allowed")
    assert result["module_roots"]
