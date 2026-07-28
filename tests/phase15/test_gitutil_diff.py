"""Mock: nothing (phase-15.md). Diff plumbing exercised against a real git repo in tmp_path."""
import subprocess

from vibe import gitutil


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def test_diff_text_shows_the_working_tree_change(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "a.py").write_text("x = 1\n")
    commit_all(tmp_path, "seed")
    (tmp_path / "a.py").write_text("x = 2\n")
    monkeypatch.chdir(tmp_path)

    diff = gitutil.diff_text("HEAD")

    assert "-x = 1" in diff
    assert "+x = 2" in diff


def test_changed_line_ranges_reports_the_touched_line(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "a.py").write_text("x = 1\ny = 1\nz = 1\n")
    commit_all(tmp_path, "seed")
    (tmp_path / "a.py").write_text("x = 1\ny = 2\nz = 1\n")
    monkeypatch.chdir(tmp_path)

    ranges = gitutil.changed_line_ranges("HEAD")

    assert ranges["a.py"] == [(2, 2)]


def test_changed_line_ranges_pure_deletion_contributes_no_range(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "a.py").write_text("x = 1\ny = 1\nz = 1\n")
    commit_all(tmp_path, "seed")
    (tmp_path / "a.py").write_text("x = 1\nz = 1\n")
    monkeypatch.chdir(tmp_path)

    ranges = gitutil.changed_line_ranges("HEAD")

    assert ranges.get("a.py", []) == []


def test_changed_line_ranges_no_changes_is_empty(tmp_path, monkeypatch):
    init_repo(tmp_path)
    (tmp_path / "a.py").write_text("x = 1\n")
    commit_all(tmp_path, "seed")
    monkeypatch.chdir(tmp_path)

    assert gitutil.changed_line_ranges("HEAD") == {}
