"""Mock: synthetic efficiency sidecars + context-log in tmp_path (phase-27.md)."""
import json

import pytest

from vibe import budget as budget_mod


def write_sidecar(root, phase, *, budget=None, spent=None, proxy_bytes=None):
    d = root / "docs" / "evidence"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"phase-{phase}.efficiency.json").write_text(
        json.dumps({
            "phase": phase,
            "budget": {
                "phase": phase,
                "budget": budget,
                "spent": spent,
                "source": "env" if spent is not None else "unmeasured",
                "over_budget": bool(budget and spent and spent > budget),
                "proxy_bytes": proxy_bytes,
            },
        }),
        encoding="utf-8",
    )


def write_context_log(root, entries):
    p = root / "docs" / "cache"
    p.mkdir(parents=True, exist_ok=True)
    (p / "context-log.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8"
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


POLICY = {"token_budget": {"per_phase": 10000}, "efficiency": {}}


def test_over_budget_history_lowers_recommendation_monotonically(repo):
    # Six phases, each 5000 tokens over a 10000 budget.
    for i, phase in enumerate(["10", "11", "12", "13", "14", "15"]):
        write_sidecar(repo, phase, budget=10000, spent=15000)

    points, base = budget_mod.trajectory(POLICY, evidence_dir=repo / "docs" / "evidence")

    assert base == 10000
    assert len(points) == 6
    assert points == sorted(points, reverse=True), points
    assert all(b < a for a, b in zip(points, points[1:])), "must strictly descend"
    assert points[-1] < points[0] < base


def test_recommendation_never_falls_below_floor(repo):
    for phase in ["10", "11", "12", "13", "14", "15", "16", "17"]:
        write_sidecar(repo, phase, budget=10000, spent=40000)

    policy = {"token_budget": {"per_phase": 10000}, "efficiency": {"floor": 4000}}
    state, _counts = budget_mod.tune(policy)

    assert state["recommended_budget"] == 4000
    assert state["clamped_by"] == "floor"


def test_ceiling_clamps_an_under_budget_history(repo):
    for phase in ["10", "11", "12"]:
        write_sidecar(repo, phase, budget=10000, spent=1000)

    policy = {"token_budget": {"per_phase": 10000}, "efficiency": {"ceiling": 12000}}
    state, _counts = budget_mod.tune(policy)

    assert state["recommended_budget"] == 12000
    assert state["clamped_by"] == "ceiling"


def test_unmeasured_phases_with_no_proxy_contribute_nothing(repo):
    """Invariant 13: absence stays absent — it must not read as a zero-token phase."""
    write_sidecar(repo, "10", budget=10000, spent=15000)
    write_sidecar(repo, "11", budget=10000, spent=None, proxy_bytes=None)
    write_sidecar(repo, "12", budget=None, spent=99999)

    rows = budget_mod.samples(repo / "docs" / "evidence")

    assert [r[0] for r in rows] == ["10"]
    assert rows[0][3] == "measured"


def test_byte_proxy_stands_in_when_spend_is_unmeasured_and_is_labelled(repo):
    write_sidecar(repo, "10", budget=10000, spent=None, proxy_bytes=12000)

    rows = budget_mod.samples(repo / "docs" / "evidence")

    assert [(r[0], r[2], r[3]) for r in rows] == [("10", 12000, "proxy")]

    _state, counts = budget_mod.tune(POLICY)
    assert counts == {"measured": 0, "proxy": 1}


def test_tune_writes_budget_state_and_never_writes_policy(repo):
    write_sidecar(repo, "10", budget=10000, spent=15000)
    policy_path = repo / "docs" / "policy.yaml"
    policy_path.write_text("max_files_changed: 20\n", encoding="utf-8")
    before = policy_path.read_bytes()

    budget_mod.tune(POLICY)

    written = json.loads((repo / "docs" / "budget-state.json").read_text())
    assert set(written) == {"recommended_budget", "recommended_tier", "clamped_by"}
    assert policy_path.read_bytes() == before, "invariant 2: policy.yaml is agent-unwritable"


def test_recommended_tier_steps_down_from_the_context_log_anchor(repo):
    write_context_log(repo, [
        {"phase": "09", "tier": "standard", "ts": "2026-07-28T11:35:57Z"},
        {"phase": "10", "tier": "full", "ts": "2026-07-28T11:36:00Z"},
    ])
    write_sidecar(repo, "10", budget=10000, spent=90000)

    state, _counts = budget_mod.tune(POLICY)

    # Anchor is the most recent logged tier (full); overspend steps it one cheaper.
    assert state["recommended_tier"] == "standard"


def test_empty_ledger_recommends_nothing_rather_than_guessing(repo):
    state, counts = budget_mod.tune({"token_budget": {}, "efficiency": {}})

    assert state["recommended_budget"] is None
    assert state["clamped_by"] is None
    assert counts == {"measured": 0, "proxy": 0}


def test_gains_come_from_policy(repo):
    write_sidecar(repo, "10", budget=10000, spent=15000)
    evidence = repo / "docs" / "evidence"

    default, _ = budget_mod.trajectory(POLICY, evidence_dir=evidence)
    aggressive, _ = budget_mod.trajectory(
        {"token_budget": {"per_phase": 10000}, "efficiency": {"kp": 1.0, "ki": 0.5}},
        evidence_dir=evidence,
    )

    # error=5000: default 10000-(0.5*5000+0.1*5000)=7000; aggressive 10000-(5000+2500)=2500
    assert default == [7000]
    assert aggressive == [2500]
