"""Git plumbing for vibe: diffstat, HEAD sha, changed files, trailer read/write.
All via subprocess on git — no GitPython, per invariant 5 (stdlib only)."""
import re
import subprocess

# The canonical empty-tree object, present in every git repo — diffing against it
# stands in for "no base commit yet" without a network call or a fixture.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _git(args, cwd=None):
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True,
    ).stdout


def head_sha(cwd=None, short=True):
    args = ["rev-parse", "--short", "HEAD"] if short else ["rev-parse", "HEAD"]
    try:
        return _git(args, cwd=cwd).strip()
    except subprocess.CalledProcessError:
        return None


def is_dirty(cwd=None):
    """True when the working tree has any staged, unstaged, or untracked change against
    HEAD — `git status --porcelain` is empty only on a byte-clean checkout."""
    try:
        return bool(_git(["status", "--porcelain"], cwd=cwd).strip())
    except subprocess.CalledProcessError:
        return False


def changed_files(base=None, head=None, cwd=None):
    """Files changed between base and head. head=None diffs base against the working tree."""
    target = base or EMPTY_TREE
    if head is not None:
        target = f"{target}..{head}"
    out = _git(["diff", "--name-only", target], cwd=cwd)
    return [line for line in out.splitlines() if line]


def diffstat(base=None, head=None, cwd=None):
    """files_changed/insertions/deletions/files between base and head (working tree if head=None)."""
    target = base or EMPTY_TREE
    if head is not None:
        target = f"{target}..{head}"
    out = _git(["diff", "--numstat", target], cwd=cwd)
    files, insertions, deletions = [], 0, 0
    for line in out.splitlines():
        if not line.strip():
            continue
        added, removed, path = line.split("\t", 2)
        insertions += int(added) if added.isdigit() else 0
        deletions += int(removed) if removed.isdigit() else 0
        files.append(path)
    return {
        "files_changed": len(files),
        "insertions": insertions,
        "deletions": deletions,
        "files": files,
    }


def diff_text(base=None, head=None, cwd=None):
    """Unified diff between base and head (working tree if head=None)."""
    target = base or EMPTY_TREE
    if head is not None:
        target = f"{target}..{head}"
    return _git(["diff", target], cwd=cwd)


_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def changed_line_ranges(base=None, head=None, cwd=None):
    """{path: [(start, end), ...]} of new-side (post-change) 1-indexed line spans touched
    between base and head (working tree if head=None). A pure deletion (0 new lines)
    contributes no range."""
    target = base or EMPTY_TREE
    if head is not None:
        target = f"{target}..{head}"
    out = _git(["diff", "-U0", target], cwd=cwd)
    ranges = {}
    current = None
    for line in out.splitlines():
        if line.startswith("+++ "):
            path = line[4:]
            current = None if path == "/dev/null" else path[2:] if path.startswith("b/") else path
            continue
        m = _HUNK_RE.match(line)
        if m and current:
            start = int(m.group(1))
            count = int(m.group(2)) if m.group(2) is not None else 1
            if count == 0:
                continue
            ranges.setdefault(current, []).append((start, start + count - 1))
    return ranges


def trailers(sha, cwd=None):
    """Trailers on a commit's message as a dict, e.g. {"Phase": "04", "Gate": "PASS ..."}."""
    message = _git(["log", "-1", "--format=%B", sha], cwd=cwd)
    parsed = subprocess.run(
        ["git", "interpret-trailers", "--parse"],
        cwd=cwd, input=message, capture_output=True, text=True, check=True,
    ).stdout
    result = {}
    for line in parsed.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            result[key.strip()] = value.strip()
    return result


def commit_count_since(commit, paths=None, cwd=None):
    """Commits from `commit` (exclusive) to HEAD touching `paths`. None if `commit` is unusable."""
    if not commit:
        return None
    args = ["rev-list", "--count", f"{commit}..HEAD"]
    if paths:
        args += ["--", *paths]
    try:
        return int(_git(args, cwd=cwd).strip() or "0")
    except (subprocess.CalledProcessError, ValueError):
        return None


def add_trailer(message, key, value, cwd=None):
    """Return message with a `Key: value` trailer appended, via `git interpret-trailers`."""
    return subprocess.run(
        ["git", "interpret-trailers", "--trailer", f"{key}={value}"],
        cwd=cwd, input=message, capture_output=True, text=True, check=True,
    ).stdout
