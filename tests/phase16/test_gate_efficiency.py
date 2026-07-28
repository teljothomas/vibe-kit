"""`vibe gate` wiring: efficiency sidecar, enforced budget failure, enforced off-route
as a (non-blocking) policy violation, advisory recording-only (Phase 16 Accept criteria)."""
import json
import subprocess

from vibe import cli

_BASE_GOV = {
    "schema": 1, "human_gate": "off", "attribution": True, "secret_scan": True,
    "policy_file": "docs/policy.yaml", "signers_file": ".vibe/allowed_signers",
    "protected_paths": [],
}


def make_repo(tmp_path, *, phase="16", governance=None, policy_text=None):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    docs = tmp_path / "docs"
    (docs / "phases").mkdir(parents=True)
    (docs / "evidence").mkdir()
    state = {
        "schema": 2, "phase": phase, "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    }
    (docs / "state.json").write_text(json.dumps(state))
    (docs / "phases" / f"phase-{phase}.md").write_text(
        f"# Phase {phase} — sample\nRead: docs/state.json\nBuild: a.txt\n"
        f"Gate: scripts/gate --phase {phase}   (must exit 0)\nMock: nothing\nAccept: it works\n"
    )
    if governance is not None:
        (docs / "governance.json").write_text(json.dumps(governance))
    if policy_text is not None:
        (docs / "policy.yaml").write_text(policy_text)

    (tmp_path / "a.txt").write_text("seed\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    return tmp_path


def write_passing_gate_stub(root):
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "gate").write_text(
        "import sys\nprint('PASS phase-stub 1/1')\nsys.exit(0)\n"
    )


def test_gate_writes_efficiency_sidecar_with_defaults(tmp_path, monkeypatch):
    root = make_repo(tmp_path)
    write_passing_gate_stub(root)
    (root / "a.txt").write_text("seed\nmore\n")
    monkeypatch.chdir(root)

    code = cli.main(["gate", "--phase", "16"])

    assert code == 0
    sidecar = json.loads((root / "docs" / "evidence" / "phase-16.efficiency.json").read_text())
    assert sidecar["phase"] == "16"
    assert sidecar["mode"] == {"token_budget": "advisory", "model_route": "advisory"}
    assert sidecar["budget"]["source"] == "unmeasured"
    assert sidecar["budget"]["over_budget"] is False
    assert sidecar["route"]["on_route"] is None


def test_gate_advisory_over_budget_does_not_block(tmp_path, monkeypatch):
    root = make_repo(
        tmp_path,
        governance={**_BASE_GOV, "efficiency": {"token_budget": "advisory", "model_route": "advisory"}},
        policy_text="token_budget:\n  per_phase: 1\n",
    )
    write_passing_gate_stub(root)
    (root / "a.txt").write_text("seed\nmore\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "9999")

    code = cli.main(["gate", "--phase", "16"])

    assert code == 0
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "approved"
    sidecar = json.loads((root / "docs" / "evidence" / "phase-16.efficiency.json").read_text())
    assert sidecar["budget"]["over_budget"] is True


def test_gate_enforced_over_budget_blocks(tmp_path, monkeypatch):
    root = make_repo(
        tmp_path,
        governance={**_BASE_GOV, "efficiency": {"token_budget": "enforced", "model_route": "advisory"}},
        policy_text="token_budget:\n  per_phase: 1\n",
    )
    write_passing_gate_stub(root)
    (root / "a.txt").write_text("seed\nmore\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("VIBE_TOKENS_SPENT", "9999")

    code = cli.main(["gate", "--phase", "16"])

    assert code == 1
    state = json.loads((root / "docs" / "state.json").read_text())
    assert state["status"] == "in_progress"  # never reached gated
    assert "token budget exceeded" in state["log"][-1]["gate"]
    evidence = json.loads((root / "docs" / "evidence" / "phase-16.json").read_text())
    assert evidence["gate"]["exit_code"] == 1
    assert evidence["gate"]["summary"] == "FAIL"


def test_gate_enforced_off_route_is_policy_violation_not_blocking(tmp_path, monkeypatch):
    root = make_repo(
        tmp_path,
        governance={**_BASE_GOV, "efficiency": {"token_budget": "advisory", "model_route": "enforced"}},
        policy_text="models:\n  routes:\n    implementation: claude-opus-5\n",
    )
    write_passing_gate_stub(root)
    (root / "a.txt").write_text("seed\nmore\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("VIBE_STAGE", "implementation")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_MODEL", "claude-sonnet-5")

    code = cli.main(["gate", "--phase", "16"])

    assert code == 0  # off-route is a policy violation, not a gate failure
    evidence = json.loads((root / "docs" / "evidence" / "phase-16.json").read_text())
    assert any("model.on_route" in v for v in evidence["policy"]["violations"])
    assert evidence["agent"] == {
        "client": "claude-code", "model": "claude-sonnet-5", "source": "unmeasured",
    }
    sidecar = json.loads((root / "docs" / "evidence" / "phase-16.efficiency.json").read_text())
    assert sidecar["route"]["on_route"] is False
    assert sidecar["route"]["configured_model"] == "claude-opus-5"
    assert sidecar["route"]["attributed_model"] == "claude-sonnet-5"


def test_gate_advisory_off_route_is_recorded_but_not_a_violation(tmp_path, monkeypatch):
    root = make_repo(
        tmp_path,
        governance={**_BASE_GOV, "efficiency": {"token_budget": "advisory", "model_route": "advisory"}},
        policy_text="models:\n  routes:\n    implementation: claude-opus-5\n",
    )
    write_passing_gate_stub(root)
    (root / "a.txt").write_text("seed\nmore\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("VIBE_STAGE", "implementation")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_MODEL", "claude-sonnet-5")

    code = cli.main(["gate", "--phase", "16"])

    assert code == 0
    evidence = json.loads((root / "docs" / "evidence" / "phase-16.json").read_text())
    assert evidence["policy"]["violations"] == []
    sidecar = json.loads((root / "docs" / "evidence" / "phase-16.efficiency.json").read_text())
    assert sidecar["route"]["on_route"] is False
