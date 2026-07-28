"""Mock: fixture repo in tmp_path (phase14/phase18/phase20 fixture pattern) (phase-22.md)."""
import importlib.util
import json
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

from vibe import cache, cli, context, policy as policy_mod

GATE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "gate"


def load_gate():
    loader = SourceFileLoader("gate_under_test_p22", str(GATE_PATH))
    spec = importlib.util.spec_from_loader("gate_under_test_p22", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def write(path, text):
    path.write_text(text, encoding="utf-8")


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def make_repo(tmp_path, *, policy_extra=""):
    """Read: pkg/target.py. Build: pkg/output.py (existing), pkg/missing.py (new).
    target.py -> imports reader.helper (first-level import); reader.py -> imports
    deep.thing (second level, only reachable via full tier's deepened imports)."""
    init_repo(tmp_path)

    (tmp_path / "docs" / "phases").mkdir(parents=True)
    write(
        tmp_path / "docs" / "phases" / "phase-77.md",
        "# Phase 77 — sample\n"
        "Read: pkg/target.py\n"
        "Build: pkg/output.py, pkg/missing.py\n"
        "Gate: scripts/gate --phase 77   (must exit 0)\n"
        "Mock: nothing\n"
        "Accept: it works\n",
    )
    write(tmp_path / "docs" / "invariants.md", "# Invariants\n1. Stdlib only.\n")
    contracts = tmp_path / "docs" / "contracts"
    contracts.mkdir(parents=True)
    write(contracts / "cli.md", "# vibe CLI contract\nsome contract-only text\n")
    write(tmp_path / "docs" / "policy.yaml", 'module_roots:\n  - "pkg/"\n' + policy_extra)
    write_json(tmp_path / "docs" / "state.json", {
        "schema": 2, "phase": "77", "status": "in_progress", "log": [],
        "active_deviations": [], "resolved_deviations": [], "next": "",
    })

    pkg = tmp_path / "pkg"
    pkg.mkdir()
    write(
        pkg / "target.py",
        '"""Target module docstring for testing."""\n'
        "from .reader import helper\n\n\n"
        "def go():\n"
        '    """Compute go value using helper."""\n'
        "    # A comment explaining why we call helper here, padding this file a bit.\n"
        "    value = helper()\n"
        "    return value + 1\n\n\n"
        "def another():\n"
        '    """Another function kept here to pad the file out."""\n'
        "    return 0\n",
    )
    write(
        pkg / "reader.py",
        '"""Reader module docstring for testing."""\n'
        "from .deep import thing\n\n\n"
        "def helper():\n"
        '    """Return the helper value by delegating to thing()."""\n'
        "    result = thing()\n"
        "    return result\n\n\n"
        "def other():\n"
        '    """An unrelated function kept here to pad the file."""\n'
        "    return 2\n",
    )
    write(
        pkg / "deep.py",
        '"""Deep module docstring."""\n\n\n'
        "def thing():\n"
        '    """Return the deep answer."""\n'
        "    return 42\n",
    )
    write(
        pkg / "output.py",
        '"""Output module docstring, kept reasonably descriptive for the test fixture."""\n\n\n'
        "def emit():\n"
        '    """Emit the output value."""\n'
        "    return 1\n",
    )

    commit_all(tmp_path, "seed")
    return tmp_path


def read_lock(tmp_path):
    return json.loads((tmp_path / "docs" / "cache" / "pack.lock").read_text(encoding="utf-8"))


def _without_timestamp(text):
    return "\n".join(line for line in text.splitlines() if not line.startswith("built_at:"))


def read_log(tmp_path):
    path = tmp_path / "docs" / "cache" / "context-log.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# standard tier: unchanged from P18/P20 (default, no header tag)
# ---------------------------------------------------------------------------

def test_default_tier_is_standard_and_matches_explicit_standard_tier(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    default_result = context.build_pack("77")
    default_text = read(default_result["path"])
    explicit_text = read(context.build_pack("77", tier="standard")["path"])

    assert _without_timestamp(default_text) == _without_timestamp(explicit_text)


def test_standard_tier_header_has_no_tier_suffix(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77", tier="standard")["path"])

    assert text.splitlines()[0] == "# Context pack — phase 77"


def test_existing_phase18_phase20_phase21_tests_still_pass():
    result = subprocess.run(
        ["python", "-m", "pytest", "tests/phase18", "tests/phase20", "tests/phase21", "-q"],
        cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]


# ---------------------------------------------------------------------------
# minimal tier: signatures + docstring first line + contract pointers, no bodies
# ---------------------------------------------------------------------------

def test_minimal_tier_header_has_tier_suffix(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77", tier="minimal")["path"])

    assert text.splitlines()[0] == "# Context pack — phase 77 [tier: minimal]"


def test_minimal_tier_is_under_40_percent_of_standard_bytes(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    standard = context.build_pack("77", tier="standard")
    minimal = context.build_pack("77", tier="minimal")

    assert minimal["size_bytes"] < 0.4 * standard["size_bytes"]


def test_minimal_tier_has_signature_and_first_docstring_line_but_no_body(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77", tier="minimal")["path"])

    assert "def emit():" in text
    assert "Emit the output value." in text
    assert "return 1" not in text


def test_minimal_tier_has_contract_pointers_not_content(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77", tier="minimal")["path"])
    lock = read_lock(tmp_path)
    contracts_entry = json.loads((tmp_path / "docs" / "cache" / "index.json").read_text())["contracts"]

    assert f"docs/cache/contracts.md ({contracts_entry['sha256'][:8]})" in text
    assert "some contract-only text" not in text
    assert lock["tier"] == "minimal"


def test_minimal_tier_pack_lock_records_signature_kind(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    context.build_pack("77", tier="minimal")

    lock = read_lock(tmp_path)
    entries = {e["path"]: e for e in lock["entries"]}
    assert entries["pkg/output.py"]["kind"] == "signature"
    assert "pkg/missing.py" not in entries


# ---------------------------------------------------------------------------
# full tier: standard + whole build targets + one-level-deeper import slices
# ---------------------------------------------------------------------------

def test_full_tier_header_has_tier_suffix(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77", tier="full")["path"])

    assert text.splitlines()[0] == "# Context pack — phase 77 [tier: full]"


def test_full_tier_contains_whole_build_target_and_second_level_import(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    text = read(context.build_pack("77", tier="full")["path"])

    assert "pkg/output.py (whole, full tier)" in text
    assert "def thing():" in text
    assert "return 42" in text


def test_full_tier_is_at_least_as_large_as_standard(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    standard = context.build_pack("77", tier="standard")
    full = context.build_pack("77", tier="full")

    assert full["size_bytes"] > standard["size_bytes"]


def test_full_tier_pack_lock_records_tier_and_deep_import_entry(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    context.build_pack("77", tier="full")

    lock = read_lock(tmp_path)
    assert lock["tier"] == "full"
    assert "pkg/deep.py" in [e["path"] for e in lock["entries"]]


# ---------------------------------------------------------------------------
# context-log.jsonl: one line per generation, any tier
# ---------------------------------------------------------------------------

def test_context_log_appends_one_line_per_generation(tmp_path, monkeypatch):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    context.build_pack("77", tier="minimal")
    context.build_pack("77", tier="standard")
    context.build_pack("77", tier="full")

    log = read_log(tmp_path)
    assert [row["tier"] for row in log] == ["minimal", "standard", "full"]
    assert all(row["phase"] == "77" for row in log)
    assert all(row["ts"] for row in log)


# ---------------------------------------------------------------------------
# policy.yaml: context.tier_default / context.by_phase
# ---------------------------------------------------------------------------

def test_policy_parses_context_block_with_tier_default_and_by_phase():
    text = (
        "context:\n"
        "  tier_default: minimal\n"
        "  by_phase:\n"
        "    77: full\n"
    )
    result = policy_mod._parse(text)

    assert result["context"]["tier_default"] == "minimal"
    assert result["context"]["by_phase"]["77"] == "full"


def test_policy_default_context_block_is_empty():
    assert policy_mod.load("nonexistent.yaml")["context"] == {}


# ---------------------------------------------------------------------------
# vibe context --tier / policy-resolved tier
# ---------------------------------------------------------------------------

def test_cli_explicit_tier_flag_wins_over_policy(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, policy_extra="context:\n  by_phase:\n    77: minimal\n")
    monkeypatch.chdir(tmp_path)
    cache.build()

    cli.main(["context", "--phase", "77", "--tier", "full"])

    text = read((tmp_path / "docs" / "phases" / "phase-77.context.md"))
    assert "[tier: full]" in text.splitlines()[0]


def test_cli_resolves_tier_from_policy_by_phase_when_no_flag_given(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, policy_extra="context:\n  by_phase:\n    77: minimal\n")
    monkeypatch.chdir(tmp_path)
    cache.build()

    cli.main(["context", "--phase", "77"])

    text = read((tmp_path / "docs" / "phases" / "phase-77.context.md"))
    assert "[tier: minimal]" in text.splitlines()[0]


def test_cli_resolves_tier_default_when_no_by_phase_entry(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path, policy_extra="context:\n  tier_default: minimal\n")
    monkeypatch.chdir(tmp_path)
    cache.build()

    cli.main(["context", "--phase", "77"])

    text = read((tmp_path / "docs" / "phases" / "phase-77.context.md"))
    assert "[tier: minimal]" in text.splitlines()[0]


def test_cli_falls_back_to_standard_with_no_context_policy(tmp_path, monkeypatch, capsys):
    make_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    cli.main(["context", "--phase", "77"])

    text = read((tmp_path / "docs" / "phases" / "phase-77.context.md"))
    assert text.splitlines()[0] == "# Context pack — phase 77"


def test_phase_22_is_registered_in_checks():
    gate = load_gate()
    assert gate.CHECKS["22"] == [
        [gate.sys.executable, "-m", "pytest", "tests/phase22", "-q"]
    ]
