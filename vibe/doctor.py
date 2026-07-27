"""`vibe doctor` — verify the whole install, one line per check (BUILD_PLAN.md
Phase 03, invariant 10 for the resident-instruction budget)."""
import subprocess
import sys
from pathlib import Path

from . import githooks as githooks_mod
from . import governance as governance_mod
from . import signing as signing_mod

MIN_PYTHON = (3, 9)
GUARD_PATH = Path("plugins/vibe-kit/scripts/guard.py")
GATE_PATH = Path("scripts/gate")
DEFAULT_RESIDENT_LIMITS = {
    "agents_md_lines": 40,
    "claude_md_lines": 20,
    "skill_md_lines": 60,
}


def _pass_fail(label, ok, detail=""):
    line = f"{'PASS' if ok else 'FAIL'} {label}"
    return f"{line} — {detail}" if detail else line, ok


def _warn(label, detail=""):
    line = f"WARN {label}"
    return f"{line} — {detail}" if detail else line


def check_python():
    actual = f"{sys.version_info[0]}.{sys.version_info[1]}"
    need = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    return _pass_fail("python", sys.version_info[:2] >= MIN_PYTHON, f"{actual} (need >= {need})")


def check_guard():
    return _pass_fail("guard", GUARD_PATH.exists(), str(GUARD_PATH))


def check_gate():
    return _pass_fail("gate", GATE_PATH.exists(), str(GATE_PATH))


def check_git_repo():
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True,
        )
        ok = result.returncode == 0 and result.stdout.strip() == "true"
    except FileNotFoundError:
        ok = False
    return _pass_fail("git", ok, "repo" if ok else "not a git repository")


def check_signing(config):
    ready, detail = signing_mod.readiness()
    if not ready:
        return _warn("signing", f"{detail} (signed mode unavailable)")
    signers = Path(config.get("signers_file", ".vibe/allowed_signers"))
    if not signers.exists():
        return _warn("signing", f"{signers} not present (signed mode unavailable)")
    return _pass_fail("signing", True, f"{detail}, {signers}")[0]


def check_hooks_installed():
    """PASS when both pre-commit and pre-push carry the vibe-managed sentinel."""
    missing = []
    for name in githooks_mod.HOOK_NAMES:
        hook = Path(".git/hooks") / name
        if not githooks_mod._is_vibe_managed(hook):
            missing.append(name)
    if not missing:
        return _pass_fail("hooks", True, "pre-commit, pre-push")[0]
    return _pass_fail("hooks", False,
                      f"missing: {', '.join(missing)} — run: vibe hooks install")


def _resident_line(path, cap):
    n = len(path.read_text(encoding="utf-8").splitlines())
    if n > cap:
        return _warn("resident", f"{path} {n} lines > cap {cap}")
    return _pass_fail("resident", True, f"{path} {n}/{cap} lines")[0]


def check_resident_budget(config):
    limits = dict(DEFAULT_RESIDENT_LIMITS)
    limits.update(config.get("efficiency", {}).get("resident_limits", {}))
    lines = []
    for path, cap in ((Path("AGENTS.md"), limits["agents_md_lines"]),
                       (Path("CLAUDE.md"), limits["claude_md_lines"])):
        if path.exists():
            lines.append(_resident_line(path, cap))
    for path in sorted(Path(".").glob("**/SKILL.md")):
        lines.append(_resident_line(path, limits["skill_md_lines"]))
    return lines


def run():
    """Return (lines, exit_code) — one line per check, exit 1 if any check FAILs.

    WARNs (missing optional install steps, over-budget resident files) never
    fail the exit code; only FAIL does.
    """
    config = governance_mod.load()
    lines = []
    failed = False

    for check in (check_python, check_guard, check_gate, check_git_repo):
        line, ok = check()
        lines.append(line)
        failed = failed or not ok

    lines.append(check_signing(config))

    hooks_result = check_hooks_installed()
    if isinstance(hooks_result, tuple):
        line, ok = hooks_result
        lines.append(line)
        failed = failed or not ok
    else:
        lines.append(hooks_result)

    lines.extend(check_resident_budget(config))

    return lines, (1 if failed else 0)
