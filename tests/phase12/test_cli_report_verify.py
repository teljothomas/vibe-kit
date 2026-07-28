import hashlib
import json
import subprocess

from vibe import cli, state as state_mod


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)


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


def seed_repo(tmp_path, phase="01"):
    init_repo(tmp_path)
    phases = tmp_path / "docs" / "phases"
    phases.mkdir(parents=True)
    (phases / f"phase-{phase}.md").write_text(f"# Phase {phase}\nBuild: nothing\n")

    state = state_mod.new_state(phase=phase)
    state["status"] = "approved"
    state["log"] = [{
        "phase": phase, "gate": f"PASS phase-{phase} 1/1", "deviations": [],
        "commit": "uncommitted", "evidence": f"docs/evidence/phase-{phase}.json",
        "approved_by": None, "approved_at": None, "signature": None,
    }]
    (tmp_path / "docs" / "state.json").write_text(json.dumps(state))

    evidence_dir = tmp_path / "docs" / "evidence"
    evidence_dir.mkdir()
    evidence = {
        "schema": 1, "phase": phase, "started_at": "t0", "completed_at": "t1",
        "agent": {"client": "unknown", "model": "unknown", "source": "unmeasured"},
        "gate": {"command": "x", "exit_code": 0, "summary": "PASS", "output_line": "ok"},
        "diff": {"base": "x", "head": "y", "files_changed": 0, "insertions": 0,
                  "deletions": 0, "files": []},
        "declared_build": [], "deviations": [],
        "policy": {"violations": [], "requires_human": []},
        "secrets": {"scanned": True, "findings": 0},
    }
    evidence_path = evidence_dir / f"phase-{phase}.json"
    evidence_path.write_text(json.dumps(evidence, indent=2))
    return evidence_path


def write_approval(tmp_path, phase, evidence_path, mode="on", signature_ref=""):
    approvals_dir = tmp_path / "docs" / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    approval = {
        "schema": 1, "phase": phase, "decision": "approved", "reviewer": "alice",
        "reason": "", "at": "2026-07-28T00:00:00Z", "head": "abc1234",
        "evidence_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        "mode": mode, "signature_ref": signature_ref,
    }
    (approvals_dir / f"phase-{phase}.json").write_text(json.dumps(approval))


# ---------------------------------------------------------------------------
# vibe report
# ---------------------------------------------------------------------------

def test_report_json_to_stdout(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["report", "--format", "json"])

    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["phases"][0]["phase"] == "01"


def test_report_html_writes_to_out_path(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    out_path = tmp_path / "report.html"

    code = cli.main(["report", "--format", "html", "--out", str(out_path)])

    assert code == 0
    assert "wrote" in capsys.readouterr().out
    assert "<table>" in out_path.read_text()


def test_report_out_file_is_utf8_even_with_no_approver_em_dash(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    out_path = tmp_path / "report.md"

    code = cli.main(["report", "--format", "md", "--out", str(out_path)])

    assert code == 0
    content = out_path.read_text(encoding="utf-8")
    assert "—" in content


def test_report_defaults_to_markdown(tmp_path, monkeypatch, capsys):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["report"])

    assert code == 0
    assert "| phase | gate |" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# vibe verify
# ---------------------------------------------------------------------------

def test_verify_exits_zero_when_nothing_tampered(tmp_path, monkeypatch, capsys):
    evidence_path = seed_repo(tmp_path)
    write_approval(tmp_path, "01", evidence_path, mode="on")
    monkeypatch.chdir(tmp_path)

    code = cli.main(["verify"])

    out = capsys.readouterr().out
    assert code == 0
    assert "phase-01: verified" in out


def test_verify_exits_one_when_evidence_tampered(tmp_path, monkeypatch, capsys):
    evidence_path = seed_repo(tmp_path)
    write_approval(tmp_path, "01", evidence_path, mode="on")
    evidence_path.write_text(evidence_path.read_text().replace('"PASS"', '"FAIL"'))
    monkeypatch.chdir(tmp_path)

    code = cli.main(["verify", "--phase", "01"])

    out = capsys.readouterr().out
    assert code == 1
    assert "phase-01: tampered" in out


def test_verify_signed_mode_round_trip(tmp_path, monkeypatch, capsys):
    evidence_path = seed_repo(tmp_path)
    signers = tmp_path / ".vibe" / "allowed_signers"
    (tmp_path / "docs" / "governance.json").write_text(
        json.dumps({"schema": 1, "signers_file": str(signers)})
    )
    pub = make_ssh_key(tmp_path)
    configure_signing(tmp_path, pub)
    write_allowed_signers(signers, "test@example.com", pub)

    from vibe import signing, gitutil
    head = gitutil.head_sha(cwd=tmp_path)
    tag = signing.sign_tag("01", head, cwd=tmp_path)
    write_approval(tmp_path, "01", evidence_path, mode="signed", signature_ref=tag)
    monkeypatch.chdir(tmp_path)

    code = cli.main(["verify", "--phase", "01"])

    out = capsys.readouterr().out
    assert code == 0
    assert "phase-01: verified" in out


def test_verify_signed_mode_tampered_when_tag_missing(tmp_path, monkeypatch, capsys):
    evidence_path = seed_repo(tmp_path)
    signers = tmp_path / ".vibe" / "allowed_signers"
    (tmp_path / "docs" / "governance.json").write_text(
        json.dumps({"schema": 1, "signers_file": str(signers)})
    )
    pub = make_ssh_key(tmp_path)
    configure_signing(tmp_path, pub)
    write_allowed_signers(signers, "test@example.com", pub)
    # Approval claims a signed tag that was never actually created.
    write_approval(tmp_path, "01", evidence_path, mode="signed",
                    signature_ref="vibe/phase-01/approved")
    monkeypatch.chdir(tmp_path)

    code = cli.main(["verify", "--phase", "01"])

    out = capsys.readouterr().out
    assert code == 1
    assert "phase-01: tampered" in out


# ---------------------------------------------------------------------------
# Smoke: report/verify against this repo's own real ledger (Mock: nothing)
# ---------------------------------------------------------------------------

def test_report_and_verify_run_against_this_repos_own_ledger(capsys):
    code = cli.main(["report", "--format", "json"])
    parsed = json.loads(capsys.readouterr().out)
    assert code == 0
    phase_numbers = {r["phase"] for r in parsed["phases"]}
    assert "04" in phase_numbers
    assert "12" in phase_numbers

    code = cli.main(["verify"])
    out = capsys.readouterr().out
    assert code == 0
    assert "tampered" not in out
