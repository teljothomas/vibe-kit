"""Context pack builder — deterministic, no model anywhere in the path (BUILD_PLAN.md P14).

Selection rules, in priority order (1 highest): (1) the phase file's Read: line, expanded
through globs; (2) the Build: line's target files, whole if new, sliced if existing; (3) test
files matching a target module; (4) direct local imports of already-selected files, whole-file
stubbed with a TODO(P15) marker (real AST signatures land in Phase 15); (5) cached architecture
and contract summaries, never raw source; (6) docs/risks.md rows naming a selected path.

Overflow past pack_max_bytes drops sections in reverse priority (6 -> 1); a phase that still
doesn't fit with nothing but its own contract is a phase that should be split.
"""
import fnmatch
import re
from datetime import datetime, timezone
from pathlib import Path

from . import cache as cache_mod
from . import evidence as evidence_mod
from .errors import Misconfigured

PACK_MAX_BYTES = 32000
PHASES_DIR = Path("docs/phases")
TESTS_DIR = Path("tests")
RISKS_PATH = Path("docs/risks.md")
SLICE_MAX_LINES = 150

_PRIORITY_NAMES = {1: "read", 2: "build", 3: "tests", 4: "imports", 5: "cache", 6: "risks"}
_SPLIT_RE = re.compile(r"[,\s]+")
_IMPORT_RE = re.compile(r"^\s*from \.(\w*)\s+import\s+(.+)$", re.MULTILINE)
_RISK_TOKEN_RE = re.compile(r"`([^`]+)`")


def _fence(title, content):
    return f"### {title}\n```\n{content}\n```\n"


def _dedupe(items):
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _extract_paths(section_text):
    """Whitespace/comma-separated tokens in a Read: section that resolve to real paths."""
    tokens = []
    for token in _SPLIT_RE.split(section_text.strip()):
        if token and Path(token).exists() and token not in tokens:
            tokens.append(token)
    return tokens


def _expand(token):
    """A file token stays as-is; a directory token expands to every file beneath it."""
    p = Path(token)
    if p.is_dir():
        return sorted(
            str(f).replace("\\", "/") for f in p.rglob("*")
            if f.is_file() and "__pycache__" not in f.parts
        )
    return [str(p).replace("\\", "/")]


def _read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def _read_capped(path, max_lines=SLICE_MAX_LINES):
    text = _read_text(path)
    if text is None:
        return None, False
    lines = text.splitlines()
    if len(lines) <= max_lines:
        return text, False
    omitted = len(lines) - max_lines
    return "\n".join(lines[:max_lines]) + f"\n... ({omitted} more lines omitted — sliced)", True


def _find_test_files(phase, build_targets, exclude):
    found = []
    phase_dir = TESTS_DIR / f"phase{phase}"
    if phase_dir.is_dir():
        found.extend(
            str(f).replace("\\", "/") for f in sorted(phase_dir.glob("*.py"))
            if f.name != "__init__.py"
        )
    stems = {Path(t).stem for t in build_targets if Path(t).stem}
    if stems and TESTS_DIR.is_dir():
        for f in sorted(TESTS_DIR.rglob("test_*.py")):
            fp = str(f).replace("\\", "/")
            if fp not in found and any(stem in f.stem for stem in stems):
                found.append(fp)
    return [f for f in found if f not in exclude]


def _local_import_targets(path_str, text):
    """Sibling modules a `from . import x` / `from .x import y` in `path_str` names."""
    base = Path(path_str).parent
    targets = set()
    for module, names in _IMPORT_RE.findall(text):
        if module:
            targets.add(str(base / f"{module}.py").replace("\\", "/"))
        else:
            for name in names.split(","):
                name = name.split(" as ")[0].strip()
                if name.isidentifier():
                    targets.add(str(base / f"{name}.py").replace("\\", "/"))
    return targets


def _find_direct_imports(source_paths, exclude):
    targets = set()
    for path_str in source_paths:
        if path_str.endswith(".py"):
            text = _read_text(path_str)
            if text:
                targets |= _local_import_targets(path_str, text)
    return sorted(t for t in targets if t not in exclude and Path(t).is_file())


def _matching_risks(target_paths):
    if not RISKS_PATH.exists():
        return []
    targets = list(target_paths)
    rows = []
    for line in RISKS_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or set(stripped) <= {"|", "-", " "}:
            continue
        if stripped.startswith("| Risk "):
            continue
        tokens = _RISK_TOKEN_RE.findall(line)
        if any(fnmatch.fnmatch(target, f"*{tok}*") for tok in tokens for target in targets):
            rows.append(stripped)
    return rows


def _module_cache_names(build_targets):
    names = []
    for t in build_targets:
        parts = Path(t).parts
        if parts:
            name = cache_mod.module_cache_name(parts[0])
            if name not in names:
                names.append(name)
    return names


def _render_header(phase, pack_max_bytes, dropped, stale_names):
    lines = [
        f"# Context pack — phase {phase}",
        f"built_at: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        "built_by: vibe context",
        f"pack_max_bytes: {pack_max_bytes}",
        f"dropped: {[_PRIORITY_NAMES[p] for p in dropped]}",
        f"stale_cache: {sorted(stale_names)}",
        "",
    ]
    return "\n".join(lines)


def build_pack(phase, *, refresh=False, pack_max_bytes=PACK_MAX_BYTES, out_dir=None):
    """Build docs/phases/phase-NN.context.md. Returns {ok, message, path?, size_bytes?}."""
    out_dir = Path(out_dir) if out_dir else PHASES_DIR
    phase_file = PHASES_DIR / f"phase-{phase}.md"
    if not phase_file.exists():
        raise Misconfigured(f"{phase_file} does not exist")
    phase_text = phase_file.read_text(encoding="utf-8")

    if refresh:
        cache_mod.build()

    sections = evidence_mod.parse_sections(phase_text)
    read_files = _dedupe(
        f for token in _extract_paths(sections.get("Read", "")) for f in _expand(token)
    )
    build_targets = evidence_mod.declared_build_files(phase_text)
    build_entries = [(t, "existing" if Path(t).is_file() else "new") for t in build_targets]

    already = set(read_files) | {t for t, _ in build_entries}
    test_files = _find_test_files(phase, build_targets, already)
    already |= set(test_files)

    existing_sources = read_files + [t for t, status in build_entries if status == "existing"]
    import_files = _find_direct_imports(existing_sources, already)
    already |= set(import_files)

    stale_names = []

    def _cache_block(name):
        content, stale, _ = cache_mod.read(name)
        if content is None:
            return None
        if stale:
            stale_names.append(name)
        label = f"{name} (stale)" if stale else name
        return f"### {label}\n{content}\n"

    cache_blocks = [b for b in (
        [_cache_block(n) for n in ["architecture", "contracts"] + _module_cache_names(build_targets)]
    ) if b]
    if not cache_blocks:
        cache_blocks = ["_(no cache entries built — run `vibe cache build`)_\n"]

    risk_rows = _matching_risks(already)

    read_blocks = [_fence(p, t) for p in read_files if (t := _read_text(p)) is not None]

    build_blocks = []
    for path_str, status in build_entries:
        if status == "new":
            build_blocks.append(f"### {path_str} (new — not yet created)\n")
        else:
            content, sliced = _read_capped(path_str)
            if content is not None:
                build_blocks.append(_fence(f"{path_str}{' (sliced)' if sliced else ''}", content))

    test_blocks = [_fence(p, t) for p in test_files if (t := _read_text(p)) is not None]

    import_blocks = [
        _fence(f"{p} (whole file — TODO(P15): AST-derived signatures)", t)
        for p in import_files if (t := _read_text(p)) is not None
    ]

    risk_blocks = ["\n".join(f"- {row}" for row in risk_rows) + "\n"] if risk_rows else []

    section_defs = [
        (1, "Read: targets", read_blocks),
        (2, "Build: targets", build_blocks),
        (3, "Related tests", test_blocks),
        (4, "Direct imports (stub — TODO(P15): AST signatures land in Phase 15)", import_blocks),
        (5, "Cached summaries", cache_blocks),
        (6, "Risks", risk_blocks),
    ]
    contract_block = f"## Phase contract\n```\n{phase_text}```\n"

    dropped = []
    included = {1, 2, 3, 4, 5, 6}
    full, size = "", 0
    while True:
        parts = [_render_header(phase, pack_max_bytes, dropped, stale_names), contract_block]
        for priority, title, blocks in section_defs:
            if priority in included and blocks:
                parts.append(f"## {priority}. {title}\n" + "".join(blocks))
        full = "\n".join(parts)
        size = len(full.encode("utf-8"))
        if size <= pack_max_bytes or not included:
            break
        drop_priority = max(included)
        included.discard(drop_priority)
        dropped.append(drop_priority)

    if size > pack_max_bytes:
        return {"ok": False, "message": f"phase {phase} does not fit in a context pack — split it"}

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"phase-{phase}.context.md"
    out_path.write_text(full, encoding="utf-8")
    return {
        "ok": True, "message": f"{out_path} ({size} bytes)", "path": str(out_path),
        "size_bytes": size, "dropped": [_PRIORITY_NAMES[p] for p in dropped],
        "stale_cache": sorted(stale_names),
    }
