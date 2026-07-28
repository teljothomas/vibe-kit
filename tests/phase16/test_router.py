"""vibe/router.py — configured route resolution and on_route comparison (Phase 16)."""
import pytest

from vibe import router as router_mod


def test_resolve_route_uses_stage_specific_first():
    policy = {"models": {"default": "claude-sonnet-5", "routes": {"planning": "claude-opus-5"}}}
    assert router_mod.resolve_route(policy, "planning") == "claude-opus-5"


def test_resolve_route_falls_back_to_default():
    policy = {"models": {"default": "claude-sonnet-5"}}
    assert router_mod.resolve_route(policy, "testing") == "claude-sonnet-5"


def test_resolve_route_none_when_unconfigured():
    assert router_mod.resolve_route({}, "review") is None


def test_resolve_route_rejects_unknown_stage():
    with pytest.raises(ValueError):
        router_mod.resolve_route({}, "vibes")


def test_on_route_true():
    policy = {"models": {"routes": {"implementation": "claude-sonnet-5"}}}
    assert router_mod.on_route(policy, "implementation", "claude-sonnet-5") is True


def test_on_route_false():
    policy = {"models": {"routes": {"implementation": "claude-sonnet-5"}}}
    assert router_mod.on_route(policy, "implementation", "claude-opus-5") is False


def test_on_route_none_when_no_configured_route():
    assert router_mod.on_route({}, "implementation", "claude-sonnet-5") is None


def test_on_route_none_when_attributed_model_unknown():
    policy = {"models": {"routes": {"implementation": "claude-sonnet-5"}}}
    assert router_mod.on_route(policy, "implementation", None) is None


def test_on_route_none_for_unrecognised_stage():
    policy = {"models": {"default": "claude-sonnet-5"}}
    assert router_mod.on_route(policy, "not-a-stage", "claude-sonnet-5") is None
