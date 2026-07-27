import hashlib
import json

import pytest

from vibe import approvals
from vibe.errors import GovernanceBlocked


class FakeStdin:
    def __init__(self, is_tty):
        self._is_tty = is_tty

    def isatty(self):
        return self._is_tty


def test_detect_agent_marker_exact():
    assert approvals.detect_agent_marker({"CLAUDECODE": "1"}) == "CLAUDECODE"


@pytest.mark.parametrize("key", ["CLAUDE_API_KEY", "CURSOR_SESSION", "AIDER_MODEL", "REPL_ID"])
def test_detect_agent_marker_prefix(key):
    assert approvals.detect_agent_marker({key: "1"}) == key


def test_detect_agent_marker_none():
    assert approvals.detect_agent_marker({"PATH": "/usr/bin"}) is None


def test_require_human_passes_for_real_tty_no_marker():
    approvals.require_human(environ={}, stdin=FakeStdin(True))


def test_require_human_refuses_on_agent_marker():
    with pytest.raises(GovernanceBlocked) as exc:
        approvals.require_human(environ={"CLAUDECODE": "1"}, stdin=FakeStdin(True))
    assert "CLAUDECODE" in exc.value.message
    assert exc.value.exit_code == 2


def test_require_human_refuses_on_non_tty():
    with pytest.raises(GovernanceBlocked) as exc:
        approvals.require_human(environ={}, stdin=FakeStdin(False))
    assert "not a TTY" in exc.value.message


def test_require_human_override_with_correct_phrase():
    approvals.require_human(
        i_am_human=True, environ={"CLAUDECODE": "1"}, stdin=FakeStdin(True),
        confirm=lambda prompt: approvals.CONFIRM_PHRASE,
    )


def test_require_human_override_with_wrong_phrase_still_refuses():
    with pytest.raises(GovernanceBlocked):
        approvals.require_human(
            i_am_human=True, environ={"CLAUDECODE": "1"}, stdin=FakeStdin(True),
            confirm=lambda prompt: "nope",
        )


def test_require_human_flag_alone_without_confirm_refuses():
    with pytest.raises(GovernanceBlocked):
        approvals.require_human(
            i_am_human=True, environ={"CLAUDECODE": "1"}, stdin=FakeStdin(True),
            confirm=lambda prompt: "",
        )


def test_compute_evidence_sha256_missing_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(GovernanceBlocked):
        approvals.compute_evidence_sha256("05")


def test_compute_evidence_sha256_matches_file_hash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs" / "evidence").mkdir(parents=True)
    path = tmp_path / "docs" / "evidence" / "phase-05.json"
    path.write_text('{"a": 1}\n')
    expected = hashlib.sha256(path.read_bytes()).hexdigest()
    assert approvals.compute_evidence_sha256("05") == expected


def test_build_has_all_schema_fields():
    approval = approvals.build(
        phase="05", decision="approved", reviewer="jack", reason="",
        at="2026-07-27T10:00:00Z", head="abc1234", evidence_sha256="deadbeef", mode="on",
    )
    required = {
        "schema", "phase", "decision", "reviewer", "reason",
        "at", "head", "evidence_sha256", "mode", "signature_ref",
    }
    assert required <= approval.keys()
    assert approval["schema"] == 1
    assert approval["mode"] == "on"


def test_write_then_read_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    approval = approvals.build(
        phase="05", decision="rejected", reviewer="jack", reason="needs work",
        at="2026-07-27T10:00:00Z", head="abc1234", evidence_sha256="deadbeef", mode="on",
    )
    path = approvals.write(approval, "05")
    assert path.resolve() == tmp_path / "docs" / "approvals" / "phase-05.json"
    assert json.loads(path.read_text()) == approval
    assert approvals.read("05") == approval
