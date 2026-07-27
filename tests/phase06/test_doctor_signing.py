import subprocess

from vibe import doctor


def make_healthy_repo(tmp_path):
    (tmp_path / "plugins" / "vibe-kit" / "scripts").mkdir(parents=True)
    (tmp_path / "plugins" / "vibe-kit" / "scripts" / "guard.py").write_text("# guard\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "gate").write_text("# gate\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def make_ssh_key(tmp_path, name="key"):
    key_path = tmp_path / name
    subprocess.run(
        ["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(key_path),
         "-C", "test@example.com", "-q"],
        check=True,
    )
    return key_path.with_suffix(".pub")


def test_doctor_warns_with_exact_fix_command_when_format_missing(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    lines, code = doctor.run()
    signing_line = next(line for line in lines if "signing" in line)
    assert signing_line.startswith("WARN signing")
    assert "git config gpg.format ssh" in signing_line
    assert code == 0


def test_doctor_warns_with_exact_fix_command_when_signingkey_missing(tmp_path, monkeypatch):
    make_healthy_repo(tmp_path)
    subprocess.run(["git", "config", "gpg.format", "ssh"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    lines, code = doctor.run()
    signing_line = next(line for line in lines if "signing" in line)
    assert signing_line.startswith("WARN signing")
    assert "user.signingkey" in signing_line
    assert code == 0


def test_doctor_passes_signing_when_key_and_signers_configured(tmp_path, monkeypatch):
    root = make_healthy_repo(tmp_path)
    pub = make_ssh_key(root)
    subprocess.run(["git", "config", "gpg.format", "ssh"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.signingkey", str(pub)], cwd=root, check=True)
    signers = root / ".vibe" / "allowed_signers"
    signers.parent.mkdir(parents=True)
    signers.write_text(f"test@example.com {pub.read_text().strip()}\n")
    monkeypatch.chdir(root)

    lines, code = doctor.run()

    signing_line = next(line for line in lines if "signing" in line)
    assert signing_line.startswith("PASS signing")
    assert code == 0
