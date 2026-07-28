"""Git plumbing for vibe: diffstat, HEAD sha, changed files, trailer read/write,
checkpoint/rollback refs. All via subprocess on git — no GitPython, per invariant 5
(stdlib only)."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

# The canonical empty-tree object, present in every git repo — diffing against it
# stands in for "no base commit yet" without a network call or a fixture.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

# refs/vibe/* sits outside refs/heads: it never shows up in branch listings and is
# never pushed by a plain `git push` (Phase 24).
CHECKPOINT_REF_PREFIX = "refs/vibe/checkpoints/"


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


def create_checkpoint(phase, cwd=None):
    """Snapshot the worktree — tracked + untracked — to refs/vibe/checkpoints/phase-NN.<k>
    (k increments per run) and return the new ref name. Uses a temporary index (GIT_INDEX_FILE
    + add -A + write-tree + commit-tree) so the real index is never touched. Author/committer
    identity is fixed (not read from git config) so a checkpoint never fails in a repo with no
    user.name/user.email configured — same reasoning as a CI checkout."""
    fd, index_path = tempfile.mkstemp(prefix="vibe-checkpoint-")
    os.close(fd)
    os.remove(index_path)
    index_env = {**os.environ, "GIT_INDEX_FILE": index_path}
    try:
        subprocess.run(["git", "add", "-A"], cwd=cwd, env=index_env,
                        capture_output=True, text=True, check=True)
        tree = subprocess.run(["git", "write-tree"], cwd=cwd, env=index_env,
                               capture_output=True, text=True, check=True).stdout.strip()
    finally:
        Path(index_path).unlink(missing_ok=True)

    commit_args = ["git", "commit-tree", tree, "-m", f"vibe checkpoint phase-{phase}"]
    parent = head_sha(cwd=cwd, short=False)
    if parent:
        commit_args += ["-p", parent]
    commit_env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "vibe", "GIT_AUTHOR_EMAIL": "vibe@localhost",
        "GIT_COMMITTER_NAME": "vibe", "GIT_COMMITTER_EMAIL": "vibe@localhost",
    }
    commit_sha = subprocess.run(commit_args, cwd=cwd, env=commit_env,
                                 capture_output=True, text=True, check=True).stdout.strip()

    k = _next_checkpoint_index(phase, cwd=cwd)
    ref = f"{CHECKPOINT_REF_PREFIX}phase-{phase}.{k}"
    subprocess.run(["git", "update-ref", ref, commit_sha], cwd=cwd,
                    capture_output=True, text=True, check=True)
    return ref


def _next_checkpoint_index(phase, cwd=None):
    out = _git(["for-each-ref", "--format=%(refname)", f"{CHECKPOINT_REF_PREFIX}phase-{phase}.*"], cwd=cwd)
    nums = [int(suffix) for line in out.splitlines()
            if (suffix := line.strip().rsplit(".", 1)[-1]).isdigit()]
    return max(nums) + 1 if nums else 1


def ref_exists(ref, cwd=None):
    try:
        _git(["rev-parse", "--verify", "--quiet", ref], cwd=cwd)
        return True
    except subprocess.CalledProcessError:
        return False


def list_checkpoints(cwd=None):
    """[{ref, phase, k, sha, at}, ...] for every refs/vibe/checkpoints/phase-NN.<k>, oldest
    first (sorted by phase then k — creation order, not ref-listing order)."""
    out = _git(
        ["for-each-ref", "--format=%(refname)%09%(objectname:short)%09%(creatordate:iso-strict)",
         CHECKPOINT_REF_PREFIX],
        cwd=cwd,
    )
    result = []
    for line in out.splitlines():
        if not line.strip():
            continue
        refname, sha, at = line.split("\t")
        name = refname[len(CHECKPOINT_REF_PREFIX):]
        phase_part, _, k_part = name.rpartition(".")
        result.append({
            "ref": refname, "phase": phase_part.removeprefix("phase-"),
            "k": int(k_part), "sha": sha, "at": at,
        })
    result.sort(key=lambda r: (r["phase"], r["k"]))
    return result


def checkpoint_files(ref, cwd=None):
    """Every path recorded in a checkpoint ref's tree (`git ls-tree -r --name-only`)."""
    out = _git(["ls-tree", "-r", "--name-only", ref], cwd=cwd)
    return [line for line in out.splitlines() if line]


def restore_from_ref(ref, paths, cwd=None):
    """`git restore --source=<ref> -- <paths>`: worktree-only, git-restore semantics — a
    path present in <ref> but absent from the working tree is recreated; a path in the
    working tree but absent from <ref> is left alone (no-op on an empty `paths`)."""
    if not paths:
        return
    subprocess.run(["git", "restore", f"--source={ref}", "--", *paths], cwd=cwd,
                    capture_output=True, text=True, check=True)
