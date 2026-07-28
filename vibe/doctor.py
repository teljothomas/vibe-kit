"""`vibe doctor` — verify the whole install, one line per check (BUILD_PLAN.md
Phase 03, invariant 10 for the resident-instruction budget; Phase 17 adds the
invariant-11 duplication audit)."""
import re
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

MIN_DUP_LINE_LEN = 12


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
    """PASS when both pre-commit and pre-push carry the vibe-managed sentinel, else WARN."""
    missing = []
    for name in githooks_mod.HOOK_NAMES:
        hook = Path(".git/hooks") / name
        if not githooks_mod._is_vibe_managed(hook):
            missing.append(name)
    if not missing:
        return _pass_fail("hooks", True, "pre-commit, pre-push")[0]
    return _warn("hooks", f"missing: {', '.join(missing)} — run: vibe hooks install")


def _resident_line(path, cap):
    n = len(path.read_text(encoding="utf-8").splitlines())
    if n > cap:
        return _warn("resident", f"{path} {n} lines > cap {cap}")
    return _pass_fail("resident", True, f"{path} {n}/{cap} lines")[0]


def _normalize_line(line):
    return re.sub(r"\s+", " ", line.strip()).lower()


def _protocol_files():
    """Files that are a designated 'protocol' home under invariant 11: AGENTS.md, CLAUDE.md,
    and SKILL.md. Two directories are deliberately excluded, both because their whole job is
    to *be* a faithful copy rather than an independent restatement:
    `plugins/*/templates/**` are self-contained seeds `vibe init` copies out to bootstrap
    *other* repos, not this repo's own governance surface. Generated shims
    (`.cursor/rules/session.mdc`, `.windsurfrules`, etc., from `vibe/shims.py`) are
    mechanically projected from AGENTS.md for tools with no delegation mechanism of their
    own -- flagging that projection as "duplication" would fire in every real vibe-kit
    project the moment `vibe shims`/`vibe init` runs (confirmed: it broke
    tests/phase11/test_init.py's "vibe doctor passes in a fresh project" assertion)."""
    files = [p for p in (Path("AGENTS.md"), Path("CLAUDE.md")) if p.exists()]
    files += [p for p in sorted(Path(".").glob("**/SKILL.md")) if "templates" not in p.parts]
    return files


def _phase_files():
    return sorted(Path("docs/phases").glob("phase-*.md"))


def find_duplicated_rules():
    """[(normalized_line, [file, ...]), ...] for every line that appears in more than one
    scanned file, unless every occurrence is confined to phase files alone. Phase files are
    each other's expected home for task scope (invariant 11) and routinely reuse the same
    boilerplate phrasing ("Mock: nothing", "fixtures in tmp_path") across phases without
    that being a governance-rule duplication; a line only counts once it also lands in a
    protocol home (AGENTS.md/CLAUDE.md/SKILL.md) shared with another file."""
    protocol = _protocol_files()
    scope = _phase_files()
    scope_names = {str(p) for p in scope}

    seen = {}
    for f in protocol + scope:
        for line in f.read_text(encoding="utf-8").splitlines():
            norm = _normalize_line(line)
            if len(norm) < MIN_DUP_LINE_LEN:
                continue
            seen.setdefault(norm, set()).add(str(f))

    dupes = [
        (line, sorted(files)) for line, files in seen.items()
        if len(files) > 1 and not files <= scope_names
    ]
    return sorted(dupes)


def check_duplication():
    dupes = find_duplicated_rules()
    if not dupes:
        return [_pass_fail("duplication", True, "no rule stated in more than one governance home")[0]]
    return [
        # ascii(): a matched line can carry arbitrary repo prose (arrows, em-dashes, curly
        # quotes); printing it raw crashes `vibe doctor` on a cp1252 Windows console.
        _warn("duplication", f"{ascii(line)} duplicated in {', '.join(files)}")
        for line, files in dupes
    ]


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


def run(strict=False):
    """Return (lines, exit_code) — one line per check, exit 1 if any check FAILs.

    WARNs never fail the exit code by default; only FAIL does. `strict` (the
    release check, phase-13.md) escalates install-completeness WARNs — hooks,
    resident budget, duplicated governance rules (invariant 11, phase-17.md) —
    to FAIL. Signing stays exempt: it's the opt-in `signed` governance mode
    (README), not something a default (`human_gate: off`) release is
    incomplete without.
    """
    config = governance_mod.load()
    lines = []
    failed = False

    for check in (check_python, check_guard, check_gate, check_git_repo):
        line, ok = check()
        lines.append(line)
        failed = failed or not ok

    lines.append(check_signing(config))

    for line in (check_hooks_installed(), *check_resident_budget(config), *check_duplication()):
        if strict and line.startswith("WARN"):
            line = "FAIL" + line[len("WARN"):]
            failed = True
        lines.append(line)

    return lines, (1 if failed else 0)
