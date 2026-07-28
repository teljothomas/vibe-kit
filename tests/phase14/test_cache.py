"""Mock: nothing (phase-14.md). docs/cache/ built and staled for real against git repos
in tmp_path — no monkeypatched subprocess or git plumbing.
"""
import subprocess

from vibe import cache


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def seed_repo(tmp_path):
    init_repo(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "invariants.md").write_text("# Invariants\n1. Stdlib only.\n")
    contracts = tmp_path / "docs" / "contracts"
    contracts.mkdir()
    (contracts / "cli.md").write_text("# vibe CLI contract\nsome text\n")
    (contracts / "state.schema.json").write_text('{"title": "state schema"}\n')
    commit_all(tmp_path, "seed")


def test_build_writes_architecture_and_contracts_with_index(tmp_path, monkeypatch):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    built = cache.build()

    assert set(built) == {"architecture", "contracts"}
    arch = (tmp_path / "docs" / "cache" / "architecture.md").read_text()
    assert "Stdlib only" in arch
    contracts = (tmp_path / "docs" / "cache" / "contracts.md").read_text()
    assert "cli.md" in contracts and "state.schema.json" in contracts

    index = cache._load_index()
    assert index["architecture"]["source_globs"] == ["docs/invariants.md"]
    assert index["architecture"]["sha256"]
    assert index["architecture"]["built_at_commit"]


def test_status_is_fresh_immediately_after_build(tmp_path, monkeypatch):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    rows = {r["name"]: r for r in cache.status()}

    assert rows["architecture"]["stale"] is False
    assert rows["contracts"]["stale"] is False


def test_status_goes_stale_after_a_commit_touches_the_source(tmp_path, monkeypatch):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    (tmp_path / "docs" / "invariants.md").write_text("# Invariants\n1. Stdlib only.\n2. New one.\n")
    commit_all(tmp_path, "touch invariants")

    rows = {r["name"]: r for r in cache.status()}

    assert rows["architecture"]["stale"] is True
    assert rows["architecture"]["commits_behind"] == 1
    assert rows["contracts"]["stale"] is False


def test_clear_removes_cache_files_and_index(tmp_path, monkeypatch):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    cache.build()

    removed = cache.clear()

    assert set(removed) >= {"architecture.md", "contracts.md", "index.json"}
    assert cache.status() == []
    assert cache.read("architecture") == (None, None, None)


def test_read_returns_none_triple_when_never_built(tmp_path, monkeypatch):
    seed_repo(tmp_path)
    monkeypatch.chdir(tmp_path)

    assert cache.read("architecture") == (None, None, None)


def test_module_cache_keyed_off_policy_module_roots(tmp_path, monkeypatch):
    seed_repo(tmp_path)
    (tmp_path / "docs" / "policy.yaml").write_text('module_roots:\n  - "app/"\n')
    app = tmp_path / "app"
    app.mkdir()
    (app / "foo.py").write_text('"""foo does the thing."""\n')
    commit_all(tmp_path, "add app")
    monkeypatch.chdir(tmp_path)

    built = cache.build()

    assert "module-app" in built
    summary = (tmp_path / "docs" / "cache" / "module-app.md").read_text()
    assert "foo.py" in summary and "foo does the thing" in summary
