import json
import subprocess
import sys

from vibe import approvals, cli


class FakeStdin:
    def isatty(self):
        return True


def make_ssh_key(tmp_path, name="key"):
    key_path = tmp_path / name
    subprocess.run(
        ["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(key_path),
         "-C", "test@example.com", "-q"],
        check=True,
    )
    return key_path.with_suffix(".pub")


def configure_signing(tmp_path, pubkey_path):
    subprocess.run(["git", "config", "gpg.format", "ssh"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.signingkey", str(pubkey_path)], cwd=tmp_path, check=True)


def write_allowed_signers(path, principal, pubkey_path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{principal} {pubkey_path.read_text().strip()}\n")


def make_repo(tmp_path, *, phase="06", status="gated", governance=None):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    docs = tmp_path / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    state = {
        "schema": 2, "phase": phase, "status": status,
        "log": [{
            "phase": phase, "gate": f"PASS phase-{phase} 1/1", "deviations": [],
            "commit": "abc1234", "evidence": f"docs/evidence/phase-{phase}.json",
            "approved_by": None, "approved_at": None, "signature": None,
        }],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))
    (docs / "evidence" / f"phase-{phase}.json").write_text('{"phase": "%s"}\n' % phase)
    if governance is not None:
        (docs / "governance.json").write_text(json.dumps(governance))

    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return tmp_path


def clean_human_env(monkeypatch):
    import os
    for key in list(os.environ):
        if approvals.detect_agent_marker({key: "1"}):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "stdin", FakeStdin())


def test_approve_sign_creates_verified_tag_and_transitions_to_approved(tmp_path, monkeypatch):
    signers = tmp_path / ".vibe" / "allowed_signers"
    root = make_repo(tmp_path, governance={"schema": 1, "signers_file": str(signers)})
    pub = make_ssh_key(root)
    configure_signing(root, pub)
    write_allowed_signers(signers, "test@example.com", pub)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "06", "--sign", "--as", "jack"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "approved"
    assert state["log"][-1]["approved_by"] == "jack"
    assert state["log"][-1]["signature"] == "vibe/phase-06/approved"
    approval = json.loads((root / "docs" / "approvals" / "phase-06.json").read_text())
    assert approval["mode"] == "signed"
    assert approval["signature_ref"] == "vibe/phase-06/approved"
    tags = subprocess.run(
        ["git", "tag", "-l", "vibe/phase-06/approved"], cwd=root,
        capture_output=True, text=True, check=True,
    ).stdout
    assert "vibe/phase-06/approved" in tags


def test_approve_sign_without_signing_key_is_misconfigured(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "06", "--sign"])

    assert code == 3
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "gated"
    assert not (root / "docs" / "approvals" / "phase-06.json").exists()


def test_approve_sign_with_wrong_signer_is_blocked(tmp_path, monkeypatch):
    signers = tmp_path / ".vibe" / "allowed_signers"
    root = make_repo(tmp_path, governance={"schema": 1, "signers_file": str(signers)})
    pub = make_ssh_key(root, "key")
    configure_signing(root, pub)
    other_pub = make_ssh_key(root, "other")
    write_allowed_signers(signers, "test@example.com", other_pub)
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "06", "--sign"])

    assert code == 2
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "gated"
    assert not (root / "docs" / "approvals" / "phase-06.json").exists()


def test_approve_plain_refused_when_human_gate_signed(tmp_path, monkeypatch):
    root = make_repo(tmp_path, governance={"schema": 1, "human_gate": "signed"})
    monkeypatch.chdir(root)
    clean_human_env(monkeypatch)

    code = cli.main(["approve", "06"])

    assert code == 2
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "gated"
