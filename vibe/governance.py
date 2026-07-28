"""Governance config — load with defaults, resolve human_gate, expand protected
paths (BUILD_PLAN.md §2.2)."""
import fnmatch
import json
from pathlib import Path

from .errors import Misconfigured

SCHEMA = 1
DEFAULT_PATH = Path("docs/governance.json")

HUMAN_GATE_MODES = ("off", "on", "signed")
EFFICIENCY_MODES = ("off", "advisory", "enforced")

DEFAULTS = {
    "schema": SCHEMA,
    "human_gate": "off",
    "attribution": True,
    "secret_scan": True,
    "policy_file": "docs/policy.yaml",
    "signers_file": ".vibe/allowed_signers",
    "protected_paths": [
        "docs/governance.json",
        "docs/policy.yaml",
        "docs/approvals/**",
        "docs/evidence/**",
        "docs/contracts/**",
    ],
    # P16: absent is legal — a project that never sets this still gates exactly
    # as before (both sub-modes default to advisory: recorded, never blocking).
    "efficiency": {
        "token_budget": "advisory",
        "model_route": "advisory",
    },
}


def load(path=DEFAULT_PATH):
    """Missing file -> defaults (human_gate: off costs nothing on day one)."""
    path = Path(path)
    if not path.exists():
        return dict(DEFAULTS)
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise Misconfigured(f"{path} is not valid JSON: {e}")
    config = dict(DEFAULTS)
    config.update(raw)
    if config.get("schema") != SCHEMA:
        raise Misconfigured(f"{path} has unsupported schema {config.get('schema')!r}")
    if config["human_gate"] not in HUMAN_GATE_MODES:
        raise Misconfigured(
            f"{path}: human_gate must be one of {HUMAN_GATE_MODES}, got {config['human_gate']!r}"
        )
    efficiency = config.get("efficiency") or {}
    for sub_key in ("token_budget", "model_route"):
        if sub_key in efficiency and efficiency[sub_key] not in EFFICIENCY_MODES:
            raise Misconfigured(
                f"{path}: efficiency.{sub_key} must be one of {EFFICIENCY_MODES}, "
                f"got {efficiency[sub_key]!r}"
            )
    return config


def is_protected(config, rel_path):
    """Expand protected_paths globs against a repo-relative path."""
    rel_path = str(rel_path).replace("\\", "/").lstrip("./")
    return any(fnmatch.fnmatch(rel_path, pattern) for pattern in config.get("protected_paths", []))
