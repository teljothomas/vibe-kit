import subprocess

from vibe import gitutil


def make_repo(root):
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    return root


def commit_all(root, message):
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=root, check=True)


def test_head_sha_none_without_commits(tmp_path):
    make_repo(tmp_path)
    assert gitutil.head_sha(cwd=tmp_path) is None


def test_head_sha_returns_short_sha_after_commit(tmp_path):
    root = make_repo(tmp_path)
    (root / "a.txt").write_text("hello\n")
    commit_all(root, "init")
    sha = gitutil.head_sha(cwd=root)
    assert sha and len(sha) < 40


def test_changed_files_lists_new_and_modified(tmp_path):
    root = make_repo(tmp_path)
    (root / "a.txt").write_text("hello\n")
    commit_all(root, "init")
    (root / "a.txt").write_text("hello again\n")
    (root / "b.txt").write_text("new\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    base = gitutil.head_sha(cwd=root, short=False)
    assert set(gitutil.changed_files(base, cwd=root)) == {"a.txt", "b.txt"}


def test_diffstat_against_working_tree(tmp_path):
    root = make_repo(tmp_path)
    (root / "a.txt").write_text("line1\n")
    commit_all(root, "init")
    (root / "a.txt").write_text("line1\nline2\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    base = gitutil.head_sha(cwd=root, short=False)
    stat = gitutil.diffstat(base, cwd=root)
    assert stat == {"files_changed": 1, "insertions": 1, "deletions": 0, "files": ["a.txt"]}


def test_diffstat_no_commits_uses_empty_tree(tmp_path):
    root = make_repo(tmp_path)
    (root / "a.txt").write_text("hello\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    stat = gitutil.diffstat(None, cwd=root)
    assert stat["files"] == ["a.txt"]
    assert stat["insertions"] == 1


def test_diffstat_range_between_two_commits(tmp_path):
    root = make_repo(tmp_path)
    (root / "a.txt").write_text("v1\n")
    commit_all(root, "v1")
    base = gitutil.head_sha(cwd=root, short=False)
    (root / "a.txt").write_text("v2\n")
    commit_all(root, "v2")
    head = gitutil.head_sha(cwd=root, short=False)
    stat = gitutil.diffstat(base, head, cwd=root)
    assert stat["files"] == ["a.txt"]


def test_trailers_round_trip(tmp_path):
    root = make_repo(tmp_path)
    (root / "a.txt").write_text("hello\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    message = gitutil.add_trailer("initial commit\n", "Phase", "04", cwd=root)
    message = gitutil.add_trailer(message, "Gate", "PASS phase-04 1/1", cwd=root)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=root, check=True)
    sha = gitutil.head_sha(cwd=root, short=False)
    parsed = gitutil.trailers(sha, cwd=root)
    assert parsed["Phase"] == "04"
    assert parsed["Gate"] == "PASS phase-04 1/1"
