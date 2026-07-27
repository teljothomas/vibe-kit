import subprocess

import pytest

from vibe import signing
from vibe.errors import GovernanceBlocked, Misconfigured


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=tmp_path, capture_output=True, text=True, check=True,
    ).stdout.strip()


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
    path.write_text(f"{principal} {pubkey_path.read_text().strip()}\n")


def test_readiness_false_without_gpg_format(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    ok, detail = signing.readiness(cwd=tmp_path)
    assert ok is False
    assert "git config gpg.format ssh" in detail


def test_readiness_false_without_signingkey(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "gpg.format", "ssh"], cwd=tmp_path, check=True)
    ok, detail = signing.readiness(cwd=tmp_path)
    assert ok is False
    assert "user.signingkey" in detail


def test_readiness_true_when_configured(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    pub = make_ssh_key(tmp_path)
    configure_signing(tmp_path, pub)
    ok, detail = signing.readiness(cwd=tmp_path)
    assert ok is True
    assert "gpg.format=ssh" in detail


def test_sign_tag_without_signing_key_raises_misconfigured(tmp_path):
    head = init_repo(tmp_path)
    with pytest.raises(Misconfigured):
        signing.sign_tag("06", head, cwd=tmp_path)


def test_sign_tag_raises_governance_blocked_when_signingkey_file_missing(tmp_path):
    head = init_repo(tmp_path)
    subprocess.run(["git", "config", "gpg.format", "ssh"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "config", "user.signingkey", str(tmp_path / "nope.pub")], cwd=tmp_path, check=True,
    )
    with pytest.raises(GovernanceBlocked):
        signing.sign_tag("06", head, cwd=tmp_path)


def test_sign_tag_creates_tag_that_verifies_against_matching_signer(tmp_path):
    head = init_repo(tmp_path)
    pub = make_ssh_key(tmp_path)
    configure_signing(tmp_path, pub)

    tag = signing.sign_tag("06", head, cwd=tmp_path)

    assert tag == "vibe/phase-06/approved"
    signers = tmp_path / "allowed_signers"
    write_allowed_signers(signers, "test@example.com", pub)
    ok, detail = signing.verify_tag("06", signers, cwd=tmp_path)
    assert ok is True
    assert "good" in detail.lower()


def test_verify_tag_fails_against_a_different_signer(tmp_path):
    head = init_repo(tmp_path)
    pub = make_ssh_key(tmp_path, "key")
    configure_signing(tmp_path, pub)
    signing.sign_tag("06", head, cwd=tmp_path)

    other_pub = make_ssh_key(tmp_path, "other")
    signers = tmp_path / "allowed_signers"
    write_allowed_signers(signers, "test@example.com", other_pub)

    ok, _ = signing.verify_tag("06", signers, cwd=tmp_path)
    assert ok is False


def test_verify_tag_raises_misconfigured_when_signers_file_missing(tmp_path):
    head = init_repo(tmp_path)
    pub = make_ssh_key(tmp_path)
    configure_signing(tmp_path, pub)
    signing.sign_tag("06", head, cwd=tmp_path)

    with pytest.raises(Misconfigured):
        signing.verify_tag("06", tmp_path / "no-such-file", cwd=tmp_path)
