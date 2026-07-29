"""Git hook tier — install / uninstall / enforce (Phase 08).

Generated hooks are thin Python shims with a ``# vibe-managed`` sentinel.
Pre-existing hooks are renamed to ``<name>.pre-vibe`` and chained (called
after vibe's checks pass), so we never clobber user hooks.

Stdlib only (invariant 5).
"""
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from . import budget as budget_mod
from . import governance as governance_mod
from . import policy as policy_mod
from . import secrets as secrets_mod
from . import state as state_mod

SENTINEL = "# vibe-managed"

HOOK_NAMES = ("pre-commit", "pre-push", "prepare-commit-msg")

TRAILER_KEY = "Vibe-Tokens"
_TRAILER_RE = re.compile(rf"^{TRAILER_KEY}:", re.MULTILINE)
_ANY_TRAILER_RE = re.compile(r"^[A-Za-z][A-Za-z-]*: ")

# Template: a thin Python shim that delegates to ``python -m vibe.githooks``.
# The shim is self-contained (no vibe imports) so it works even when vibe is
# not on sys.path — it shells out to ``python -m vibe.githooks <hook-name>``.
# Polyglot shebang: valid /bin/sh *and* valid Python. `env python3` alone isn't
# portable — on stock Windows, `python3` on PATH often resolves to the broken
# Microsoft Store app-execution-alias stub (present, but not real Python), so
# `exec python3 ... || exec python ...` can't fall back: exec already
# succeeded in launching the stub. Probe with `python3 -c "pass"` (a real
# functionality check, not just PATH presence) before committing to it.
_HOOK_TEMPLATE = """\
#!/bin/sh
{sentinel}
''':'
if command -v python3 >/dev/null 2>&1 && python3 -c "pass" >/dev/null 2>&1; then
    exec python3 "$0" "$@"
elif command -v python >/dev/null 2>&1; then
    exec python "$0" "$@"
else
    echo "vibe hook: no working python3 or python interpreter found" >&2
    exit 1
fi
':'''
import subprocess, sys
rc = subprocess.run(
    [sys.executable, "-m", "vibe.githooks", "{hook_name}"] + sys.argv[1:],
    cwd=subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, check=True,
    ).stdout.strip(),
).returncode
if rc != 0:
    sys.exit(rc)
{chain_block}
sys.exit(0)
"""

_CHAIN_CALL = """\
# Chain pre-existing hook
import os, pathlib
prev = pathlib.Path(__file__).with_suffix(".pre-vibe")
if prev.exists():
    rc2 = subprocess.run([str(prev)] + sys.argv[1:]).returncode
    if rc2 != 0:
        sys.exit(rc2)
"""


def _hooks_dir(repo_root):
    return Path(repo_root) / ".git" / "hooks"


def _is_vibe_managed(path):
    if not path.exists():
        return False
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    return len(lines) >= 2 and SENTINEL in lines[1]


def _make_executable(path):
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def install(repo_root="."):
    """Install vibe pre-commit and pre-push hooks, chaining any pre-existing hooks."""
    hooks_dir = _hooks_dir(repo_root)
    if not hooks_dir.parent.exists():
        raise FileNotFoundError(f"{hooks_dir.parent} does not exist — not a git repo?")
    hooks_dir.mkdir(exist_ok=True)

    installed = []
    for name in HOOK_NAMES:
        hook_path = hooks_dir / name
        backup_path = hooks_dir / f"{name}.pre-vibe"
        has_chain = False

        if hook_path.exists() and not _is_vibe_managed(hook_path):
            # Rename pre-existing hook to .pre-vibe for chaining.
            hook_path.rename(backup_path)
            has_chain = True
        elif backup_path.exists():
            # Previous install already chained — keep the backup.
            has_chain = True

        chain_block = _CHAIN_CALL if has_chain else ""
        content = _HOOK_TEMPLATE.format(
            sentinel=SENTINEL,
            hook_name=name,
            chain_block=chain_block,
        )
        hook_path.write_text(content, encoding="utf-8")
        _make_executable(hook_path)
        installed.append(name)

    return installed


def uninstall(repo_root="."):
    """Remove vibe hooks, restoring any .pre-vibe backup."""
    hooks_dir = _hooks_dir(repo_root)
    removed = []
    for name in HOOK_NAMES:
        hook_path = hooks_dir / name
        backup_path = hooks_dir / f"{name}.pre-vibe"

        if hook_path.exists() and _is_vibe_managed(hook_path):
            hook_path.unlink()
            if backup_path.exists():
                backup_path.rename(hook_path)
            removed.append(name)

    return removed


# ---------------------------------------------------------------------------
# Enforcement checks (called by the generated hook shims)
# ---------------------------------------------------------------------------

def _load_repo(repo_root):
    """Load state + governance from a repo root.  Returns (state, config)."""
    state_path = Path(repo_root) / "docs" / "state.json"
    gov_path = Path(repo_root) / "docs" / "governance.json"
    st = json.loads(state_path.read_text()) if state_path.exists() else state_mod.new_state()
    cfg = json.loads(gov_path.read_text()) if gov_path.exists() else dict(governance_mod.DEFAULTS)
    return st, cfg


def _staged_files(repo_root):
    """Return list of staged file paths (repo-relative)."""
    try:
        out = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=repo_root, capture_output=True, text=True, check=True,
        ).stdout
        return [f for f in out.splitlines() if f.strip()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []


def pre_commit_check(repo_root="."):
    """Run pre-commit enforcement.  Returns (ok, message|None)."""
    repo_root = str(Path(repo_root).resolve())
    st, cfg = _load_repo(repo_root)
    phase = st.get("phase", "00")
    status = st.get("status", "not_started")

    # 1. Refuse when a pending amendment exists.
    amend = Path(repo_root) / "docs" / "phases" / f"phase-{phase}-amend.md"
    if amend.exists():
        return False, (
            f"pre-commit: pending amendment docs/phases/phase-{phase}-amend.md"
            f" — run: vibe gate --phase {phase}"
        )

    # 2. Refuse when protected paths are modified without approval.
    staged = _staged_files(repo_root)
    protected_staged = [
        f for f in staged if governance_mod.is_protected(cfg, f)
    ]

    if protected_staged and cfg.get("human_gate") == "signed":
        approval = Path(repo_root) / "docs" / "approvals" / f"phase-{phase}.json"
        if not approval.exists():
            return False, (
                f"pre-commit: protected path {protected_staged[0]} modified"
                f" — run: vibe approve {phase} --sign"
            )

    # 3. Refuse when policy requires an approval that is absent.
    if cfg.get("human_gate") in ("on", "signed") and status not in ("approved", "not_started"):
        approval = Path(repo_root) / "docs" / "approvals" / f"phase-{phase}.json"
        if not approval.exists():
            sign_flag = " --sign" if cfg["human_gate"] == "signed" else ""
            return False, (
                f"pre-commit: phase {phase} not approved"
                f" — run: vibe approve {phase}{sign_flag}"
            )

    # 4. Policy: require_human globs force approval even when human_gate is off.
    policy_path = Path(repo_root) / cfg.get("policy_file", "docs/policy.yaml")
    policy = policy_mod.load(str(policy_path))
    result = policy_mod.check_policy(policy, staged_files=staged)
    if result.requires_human:
        approval = Path(repo_root) / "docs" / "approvals" / f"phase-{phase}.json"
        if not approval.exists():
            return False, (
                f"pre-commit: policy require_human matched {result.requires_human[0]}"
                f" — run: vibe approve {phase}"
            )

    # 5. Secret scan: block on findings.
    scan = secrets_mod.scan(repo_root, staged_files=staged)
    if scan.findings > 0:
        return False, (
            f"pre-commit: {scan.findings} secret(s) detected"
            f" — {scan.details[0]}"
        )

    return True, None


def _insert_trailer(text, trailer):
    """Append `trailer` after the last real message line, above git's `#` comment block.

    Appending at the very end would land the trailer after the comments git strips; it
    survives, but scissors-mode (`--verbose`) diffs would sit between message and trailer.
    A blank separator line goes in only when the message doesn't already end in a trailer
    block, so `Co-Authored-By:`-style footers stay one contiguous group.
    """
    lines = text.splitlines()
    last = -1
    for i, line in enumerate(lines):
        if line.strip() and not line.lstrip().startswith("#"):
            last = i

    block = [trailer] if last >= 0 and _ANY_TRAILER_RE.match(lines[last]) else ["", trailer]
    lines[last + 1:last + 1] = block
    return "\n".join(lines) + "\n"


def prepare_commit_msg_check(msg_path, repo_root="."):
    """Append `Vibe-Tokens: <n|proxy:<bytes>|unmeasured>` when the trailer is absent.

    Idempotent by construction: a message that already carries the trailer is left byte
    for byte alone, so an amend or a rebase can't stack a second copy.
    """
    repo_root = Path(repo_root).resolve()
    path = Path(msg_path)
    if not path.is_absolute():
        path = repo_root / path
    if not path.exists():
        return True, None

    text = path.read_text(encoding="utf-8")
    if _TRAILER_RE.search(text):
        return True, None

    st, _cfg = _load_repo(repo_root)
    value = budget_mod.trailer_value(phase=st.get("phase"))
    path.write_text(_insert_trailer(text, f"{TRAILER_KEY}: {value}"), encoding="utf-8")
    return True, None


def pre_push_check(repo_root="."):
    """Run pre-push enforcement.  Returns (ok, message|None)."""
    repo_root = str(Path(repo_root).resolve())
    st, _cfg = _load_repo(repo_root)
    phase = st.get("phase", "00")
    status = st.get("status", "not_started")

    if status != "approved" and status != "not_started":
        return False, (
            f"pre-push: phase {phase} is {status}, not approved"
            f" — run: vibe approve {phase}"
        )

    return True, None


# ---------------------------------------------------------------------------
# CLI entry point for hook shims: python -m vibe.githooks <hook-name>
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print(
            "usage: python -m vibe.githooks <pre-commit|pre-push|prepare-commit-msg>",
            file=sys.stderr,
        )
        sys.exit(1)

    hook = sys.argv[1]
    repo_root = "."

    if hook == "pre-commit":
        ok, msg = pre_commit_check(repo_root)
    elif hook == "pre-push":
        ok, msg = pre_push_check(repo_root)
    elif hook == "prepare-commit-msg":
        # git passes <msg-file> [<source> [<sha>]]; no file means nothing to annotate.
        ok, msg = (True, None) if len(sys.argv) < 3 else prepare_commit_msg_check(
            sys.argv[2], repo_root
        )
    else:
        print(f"unknown hook: {hook}", file=sys.stderr)
        sys.exit(1)

    if not ok:
        print(msg)
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
