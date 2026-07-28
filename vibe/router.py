"""Model router: resolve the configured model id for a work stage (Phase 16).

Out of scope (invariant 1): this never calls or switches a model. `vibe` only
prints the configured id; enforcement is after the fact, at `vibe gate`,
comparing the configured route to real attribution.
"""

STAGES = ("planning", "implementation", "testing", "review", "summarize")


def resolve_route(policy, stage):
    """The configured model id for `stage`: models.routes[stage] -> models.default -> None."""
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r} — must be one of {STAGES}")
    models = policy.get("models") or {}
    routes = models.get("routes") or {}
    return routes.get(stage) or models.get("default") or None


def on_route(policy, stage, attributed_model):
    """True/False when both the configured route and the attributed model are known.

    None (unknown, not a guess) when either side is unset — matches invariant 13's
    unmeasured-over-estimated rule for the model-route case.
    """
    configured = resolve_route(policy, stage) if stage in STAGES else None
    if not configured or not attributed_model:
        return None
    return configured == attributed_model
