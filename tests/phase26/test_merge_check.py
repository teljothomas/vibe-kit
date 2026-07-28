"""Mock: fixture git repo with a branch that merges clean and one that conflicts (phase-26.md)."""
import subprocess
from vibe import cli


def init_repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def commit_all(tmp_path, message):
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=tmp_path, check=True)


def make_repo_with_branches(tmp_path):
    """Create a repo with HEAD, a clean-merge branch, and a conflict branch.

    Seed: base.txt = "base"
    HEAD: base.txt = "base\nhead-modification"
    clean-merge branch: adds a.txt (doesn't touch base.txt)
    conflict branch: base.txt = "base\nconflict-modification" (conflicts with HEAD)
    """
    init_repo(tmp_path)

    # Seed commit
    (tmp_path / "base.txt").write_text("base\n")
    commit_all(tmp_path, "seed")

    # Save the seed commit SHA for branching
    seed_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=tmp_path, capture_output=True, text=True, check=True
    ).stdout.strip()

    # Modify base.txt on HEAD
    (tmp_path / "base.txt").write_text("base\nhead-modification\n")
    commit_all(tmp_path, "head modifies base.txt")

    # Create clean-merge branch from seed
    subprocess.run(
        ["git", "checkout", "-q", "-b", "clean-merge", seed_sha],
        cwd=tmp_path, check=True
    )
    (tmp_path / "a.txt").write_text("a content\n")
    commit_all(tmp_path, "clean branch adds a.txt")

    # Create conflict branch from seed
    subprocess.run(
        ["git", "checkout", "-q", "-b", "conflict", seed_sha],
        cwd=tmp_path, check=True
    )
    (tmp_path / "base.txt").write_text("base\nconflict-modification\n")
    commit_all(tmp_path, "conflict branch modifies base.txt")

    # Switch back to HEAD for the test
    subprocess.run(
        ["git", "checkout", "-q", "master"],
        cwd=tmp_path, check=True
    )

    return tmp_path


def test_merge_check_clean_merge_returns_merge_ok_exit_0(tmp_path, monkeypatch, capsys):
    root = make_repo_with_branches(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["merge-check", "clean-merge"])

    assert code == 0
    assert "MERGE-OK" in capsys.readouterr().out


def test_merge_check_conflict_returns_c_line_exit_1(tmp_path, monkeypatch, capsys):
    root = make_repo_with_branches(tmp_path)
    monkeypatch.chdir(root)

    code = cli.main(["merge-check", "conflict"])

    assert code == 1
    output = capsys.readouterr().out
    assert output.startswith("C ")
    assert "base.txt" in output


def test_merge_check_does_not_modify_worktree_or_index_on_clean(tmp_path, monkeypatch):
    root = make_repo_with_branches(tmp_path)
    monkeypatch.chdir(root)

    before = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root, capture_output=True, text=True, check=True
    ).stdout

    cli.main(["merge-check", "clean-merge"])

    after = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root, capture_output=True, text=True, check=True
    ).stdout
    assert after == before


def test_merge_check_does_not_modify_worktree_or_index_on_conflict(tmp_path, monkeypatch):
    root = make_repo_with_branches(tmp_path)
    monkeypatch.chdir(root)

    before = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root, capture_output=True, text=True, check=True
    ).stdout

    cli.main(["merge-check", "conflict"])

    after = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root, capture_output=True, text=True, check=True
    ).stdout
    assert after == before


def test_merge_check_does_not_modify_refs(tmp_path, monkeypatch):
    root = make_repo_with_branches(tmp_path)
    monkeypatch.chdir(root)

    before = subprocess.run(
        ["git", "show-ref"],
        cwd=root, capture_output=True, text=True, check=True
    ).stdout

    cli.main(["merge-check", "conflict"])

    after = subprocess.run(
        ["git", "show-ref"],
        cwd=root, capture_output=True, text=True, check=True
    ).stdout
    assert after == before
