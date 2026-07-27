import json

import pytest

from vibe import state as state_mod
from vibe.errors import GovernanceBlocked, Misconfigured


def test_load_missing_file_raises_misconfigured(tmp_path):
    with pytest.raises(Misconfigured):
        state_mod.load(tmp_path / "nope.json")


def test_load_invalid_json_raises_misconfigured(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{not json")
    with pytest.raises(Misconfigured):
        state_mod.load(p)


def test_migrates_v1_without_loss(tmp_path):
    v1 = {
        "phase": "03",
        "status": "gated",
        "log": [{"phase": "02", "commit": "abc"}],
        "active_deviations": ["x"],
        "resolved_deviations": [],
        "next": "ship phase 4",
    }
    p = tmp_path / "state.json"
    p.write_text(json.dumps(v1))

    loaded = state_mod.load(p)

    assert loaded["schema"] == 2
    assert loaded["phase"] == "03"
    assert loaded["status"] == "gated"
    assert loaded["log"] == v1["log"]
    assert loaded["active_deviations"] == ["x"]
    assert loaded["next"] == "ship phase 4"

    backup = tmp_path / "state.json.v1.bak"
    assert backup.exists()
    assert json.loads(backup.read_text()) == v1

    # the file on disk is now v2; re-loading is a no-op migrate
    assert state_mod.load(p) == loaded


def test_valid_transitions_forward():
    s = state_mod.new_state(phase="00")
    state_mod.transition(s, "in_progress")
    assert s["status"] == "in_progress"
    state_mod.transition(s, "gated")
    assert s["status"] == "gated"
    state_mod.transition(s, "approved")
    assert s["status"] == "approved"


def test_rejected_returns_to_in_progress():
    s = state_mod.new_state(phase="00")
    state_mod.transition(s, "in_progress")
    state_mod.transition(s, "gated")
    state_mod.transition(s, "rejected")
    assert s["status"] == "rejected"
    state_mod.transition(s, "in_progress")
    assert s["status"] == "in_progress"


@pytest.mark.parametrize("current,illegal", [
    ("not_started", "gated"),
    ("not_started", "approved"),
    ("in_progress", "approved"),
    ("gated", "not_started"),
    ("gated", "in_progress"),
    ("approved", "not_started"),
    ("approved", "in_progress"),
    ("rejected", "gated"),
    ("rejected", "approved"),
])
def test_illegal_transition_raises_exit_2(current, illegal):
    s = state_mod.new_state(phase="00")
    s["status"] = current
    with pytest.raises(GovernanceBlocked) as exc:
        state_mod.transition(s, illegal)
    assert exc.value.exit_code == 2


def test_advance_phase_requires_approved():
    s = state_mod.new_state(phase="00")
    with pytest.raises(GovernanceBlocked) as exc:
        state_mod.advance_phase(s, "01")
    assert exc.value.exit_code == 2


def test_advance_phase_resets_status_and_bumps_phase():
    s = state_mod.new_state(phase="00")
    state_mod.transition(s, "in_progress")
    state_mod.transition(s, "gated")
    state_mod.transition(s, "approved")
    state_mod.advance_phase(s, "01", next_note="build governance")
    assert s["phase"] == "01"
    assert s["status"] == "not_started"
    assert s["next"] == "build governance"


def test_append_log_requires_all_fields():
    s = state_mod.new_state(phase="00")
    with pytest.raises(Misconfigured):
        state_mod.append_log(s, {"phase": "00"})


def test_append_log_accepts_full_entry():
    s = state_mod.new_state(phase="00")
    entry = {
        "phase": "00", "gate": "2/2", "deviations": [], "commit": "abc1234",
        "evidence": "docs/evidence/phase-00.json", "approved_by": "(gate:off)",
        "approved_at": "2026-07-27T10:00:00Z", "signature": "",
    }
    state_mod.append_log(s, entry)
    assert s["log"] == [entry]


def test_save_round_trips(tmp_path):
    s = state_mod.new_state(phase="00")
    p = tmp_path / "state.json"
    state_mod.save(s, p)
    assert state_mod.load(p) == s
