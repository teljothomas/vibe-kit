"""Context pack builder — deterministic, no model anywhere in the path (BUILD_PLAN.md P14).

Selection rules, in priority order (1 highest): (1) the phase file's Read: line, expanded
through globs; (2) the Build: line's target files, whole if new, sliced if existing; (3) test
files matching a target module; (4) direct local imports of already-selected files, whole-file
stubbed with a TODO(P15) marker (real AST signatures land in Phase 15); (5) cached architecture
and contract summaries, never raw source; (6) docs/risks.md rows naming a selected path.

Overflow past pack_max_bytes drops sections in reverse priority (6 -> 1); a phase that still
doesn't fit with nothing but its own contract is a phase that should be split.
"""
import ast
import fnmatch
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import cache as cache_mod
from . import evidence as evidence_mod
from . import gitutil
from . import slice as slice_mod
from .errors import Misconfigured

PACK_MAX_BYTES = 32000
PHASES_DIR = Path("docs/phases")
TESTS_DIR = Path("tests")
RISKS_PATH = Path("docs/risks.md")
SLICE_MAX_LINES = 150
PACK_LOCK_PATH = Path("docs/cache/pack.lock")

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


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _whole_entry(path, text):
    return {"path": path, "kind": "whole", "sha256": _sha256(text), "ranges": [[1, len(text.splitlines())]]}


def _capped_entry(path, content, capped):
    end = SLICE_MAX_LINES if capped else len(content.splitlines())
    return {"path": path, "kind": "capped", "sha256": _sha256(content), "ranges": [[1, end]]}


def _symbol_ranges(text, symbols):
    """[[start_line, end_line], ...] (1-indexed, inclusive) for each requested top-level
    def/class or Class.method in `text`, sorted — mirrors slice_mod.slice_python's own
    selection so a pack.lock range describes exactly what landed in the pack."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    bare = {s for s in symbols if "." not in s}
    by_class = {}
    for s in symbols:
        if "." in s:
            cls, _, meth = s.partition(".")
            by_class.setdefault(cls, set()).add(meth)
    ranges = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in bare:
            ranges.append([node.lineno, node.end_lineno])
        elif isinstance(node, ast.ClassDef):
            if node.name in bare:
                ranges.append([node.lineno, node.end_lineno])
            elif node.name in by_class:
                wanted = by_class[node.name]
                for m in node.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name in wanted:
                        ranges.append([m.lineno, m.end_lineno])
    return sorted(ranges)


def _sliced_entry(path, text, symbols, sliced_text):
    ranges = _symbol_ranges(text, symbols) or [[1, len(text.splitlines())]]
    return {
        "path": path, "kind": "sliced", "symbols": sorted(symbols),
        "sha256": _sha256(sliced_text), "ranges": ranges,
    }


def _merkle_root(hashes):
    """Pairwise sha256 up the tree; an odd trailing hash is promoted unchanged, not
    duplicated (BUILD_PLAN.md P20)."""
    if not hashes:
        return _sha256("")
    level = list(hashes)
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            if i + 1 < len(level):
                nxt.append(_sha256(level[i] + level[i + 1]))
            else:
                nxt.append(level[i])
        level = nxt
    return level[0]


def _write_pack_lock(entries):
    entries = sorted(entries, key=lambda e: e["path"])
    lock = {"schema": 1, "entries": entries, "merkle_root": _merkle_root([e["sha256"] for e in entries])}
    PACK_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    PACK_LOCK_PATH.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    return lock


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
    """Sibling modules a `from . import x` / `from .x import y` in `path_str` names, mapped
    to the symbol names actually used from each (so the slicer knows what to keep)."""
    base = Path(path_str).parent
    targets = {}
    for module, names in _IMPORT_RE.findall(text):
        if module:
            target = str(base / f"{module}.py").replace("\\", "/")
            symbols = targets.setdefault(target, set())
            for name in names.split(","):
                name = name.split(" as ")[0].strip()
                if name.isidentifier():
                    symbols.add(name)
        else:
            for name in names.split(","):
                raw = name.split(" as ")
                modname = raw[0].strip()
                if not modname.isidentifier():
                    continue
                alias = raw[1].strip() if len(raw) > 1 else modname
                target = str(base / f"{modname}.py").replace("\\", "/")
                used = set(re.findall(rf"\b{re.escape(alias)}\.(\w+)", text))
                targets.setdefault(target, set()).update(used)
    return targets


def _find_direct_imports(source_paths, exclude):
    targets = {}
    for path_str in source_paths:
        if path_str.endswith(".py"):
            text = _read_text(path_str)
            if text:
                for target, symbols in _local_import_targets(path_str, text).items():
                    targets.setdefault(target, set()).update(symbols)
    return {t: syms for t, syms in targets.items() if t not in exclude and Path(t).is_file()}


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


def _render_footer(pack_max_bytes, dropped, stale_names, built_at):
    """Run metadata, including the only non-deterministic value (built_at), pinned to the
    end of the pack so the stable prefix (P18: sections 1-3) never shifts between runs."""
    lines = [
        f"pack_max_bytes: {pack_max_bytes}",
        f"dropped: {[_PRIORITY_NAMES[p] for p in dropped]}",
        f"stale_cache: {sorted(stale_names)}",
        "built_by: vibe context",
        f"built_at: {built_at}",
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
    import_targets = _find_direct_imports(existing_sources, already)
    import_files = sorted(import_targets)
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

    contract_invariant_blocks = [b for b in (_cache_block("contracts"), _cache_block("architecture")) if b]
    module_summary_blocks = [b for n in _module_cache_names(build_targets) if (b := _cache_block(n))]
    if not contract_invariant_blocks and not module_summary_blocks:
        contract_invariant_blocks = ["_(no cache entries built — run `vibe cache build`)_\n"]

    risk_rows = _matching_risks(already)

    read_texts = {p: t for p in read_files if (t := _read_text(p)) is not None}
    read_blocks = [_fence(p, t) for p, t in read_texts.items()]
    read_entries = [_whole_entry(p, t) for p, t in read_texts.items()]

    build_blocks = []
    build_lock_entries = []
    for path_str, status in build_entries:
        if status == "new":
            build_blocks.append(f"### {path_str} (new — not yet created)\n")
        else:
            content, sliced = _read_capped(path_str)
            if content is not None:
                build_blocks.append(_fence(f"{path_str}{' (sliced)' if sliced else ''}", content))
                build_lock_entries.append(_capped_entry(path_str, content, sliced))

    test_texts = {p: t for p in test_files if (t := _read_text(p)) is not None}
    test_blocks = [_fence(p, t) for p, t in test_texts.items()]
    test_entries = [_whole_entry(p, t) for p, t in test_texts.items()]

    import_blocks = []
    import_entries = []
    for p in import_files:
        text = _read_text(p)
        if text is None:
            continue
        sliced, ok, reason = slice_mod.slice_file(p, text, import_targets[p])
        if ok:
            import_blocks.append(_fence(f"{p} (sliced)", sliced))
            import_entries.append(_sliced_entry(p, text, import_targets[p], sliced))
        else:
            import_blocks.append(_fence(f"{p} (whole file — {reason})", text))
            import_entries.append(_whole_entry(p, text))

    risk_blocks = ["\n".join(f"- {row}" for row in risk_rows) + "\n"] if risk_rows else []

    # Stability order (P18): (1-2) cached, slow-changing summaries; (3) this phase's own
    # contract text; (4) everything that embeds live file content, plus all run metadata.
    # A target file's edits therefore only ever change the pack from section 4 onward.
    tail_defs = [
        (1, "Read: targets", read_blocks),
        (2, "Build: targets", build_blocks),
        (3, "Related tests", test_blocks),
        (4, "Direct imports (sliced to the symbols used)", import_blocks),
        (6, "Risks", risk_blocks),
    ]
    phase_file_block = f"## 3. Phase file\n```\n{phase_text}```\n"
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    dropped = []
    included = {1, 2, 3, 4, 5, 6}
    full, size = "", 0
    while True:
        parts = [f"# Context pack — phase {phase}\n"]
        if 5 in included and contract_invariant_blocks:
            parts.append("## 1. Contracts and invariants\n" + "".join(contract_invariant_blocks))
        if 5 in included and module_summary_blocks:
            parts.append("## 2. Architecture and module summaries\n" + "".join(module_summary_blocks))
        parts.append(phase_file_block)
        tail = [
            f"### {title}\n" + "".join(blocks)
            for priority, title, blocks in tail_defs
            if priority in included and blocks
        ]
        if tail:
            parts.append("## 4. Volatile tail\n" + "".join(tail))
        parts.append(_render_footer(pack_max_bytes, dropped, stale_names, built_at))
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

    lock_groups = {1: read_entries, 2: build_lock_entries, 3: test_entries, 4: import_entries}
    lock = _write_pack_lock(e for priority, group in lock_groups.items() if priority in included for e in group)

    return {
        "ok": True, "message": f"{out_path} ({size} bytes)", "path": str(out_path),
        "size_bytes": size, "dropped": [_PRIORITY_NAMES[p] for p in dropped],
        "stale_cache": sorted(stale_names), "pack_lock_root": lock["merkle_root"],
    }


REPAIR_MAX_BYTES = 4000
EVIDENCE_DIR = Path("docs/evidence")
_TEST_PATH_RE = re.compile(r"tests/\S+\.py")


def _cap_lines(text, max_lines=SLICE_MAX_LINES):
    if not text:
        return text
    lines = text.splitlines()
    if len(lines) <= max_lines:
        return text
    omitted = len(lines) - max_lines
    return "\n".join(lines[:max_lines]) + f"\n... ({omitted} more lines omitted)"


def build_repair_pack(phase, *, out_dir=None):
    """Build docs/phases/phase-NN.repair.md: phase contract + failing test + failure_excerpt
    + the diff since the phase's base sha + only the diff-touched functions, sliced. Meant to
    follow a red gate instead of re-reading the source (BUILD_PLAN.md P15)."""
    out_dir = Path(out_dir) if out_dir else PHASES_DIR
    phase_file = PHASES_DIR / f"phase-{phase}.md"
    if not phase_file.exists():
        raise Misconfigured(f"{phase_file} does not exist")
    phase_text = phase_file.read_text(encoding="utf-8")

    evidence_path = EVIDENCE_DIR / f"phase-{phase}.json"
    if not evidence_path.exists():
        raise Misconfigured(f"{evidence_path} does not exist — run `vibe gate --phase {phase}` first")
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))

    failure_excerpt = evidence.get("gate", {}).get("output_line", "")
    base_sha = evidence.get("diff", {}).get("base")
    diff_files = evidence.get("diff", {}).get("files", [])
    usable_base = base_sha and base_sha != "uncommitted"

    build_targets = evidence_mod.declared_build_files(phase_text)
    test_files = _find_test_files(phase, build_targets, set())
    test_match = _TEST_PATH_RE.search(failure_excerpt)
    failing_test = test_match.group(0) if test_match and Path(test_match.group(0)).is_file() else (
        test_files[0] if test_files else None
    )

    line_ranges = gitutil.changed_line_ranges(base_sha) if usable_base else {}
    slice_blocks = []
    for path_str in diff_files:
        ranges = line_ranges.get(path_str)
        if not path_str.endswith(".py") or not ranges or not Path(path_str).is_file():
            continue
        text = _read_text(path_str)
        if text is None:
            continue
        symbols = slice_mod.symbols_at_lines(text, ranges)
        if not symbols:
            continue
        sliced, ok = slice_mod.slice_python(text, symbols)
        if ok:
            slice_blocks.append(_fence(f"{path_str} (sliced — diff-touched)", sliced))

    parts = [
        f"# Repair pack — phase {phase}",
        f"built_at: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        "built_by: vibe context --for-fix",
        "",
        f"## Phase contract\n```\n{phase_text}```\n",
        f"## Failure excerpt\n```\n{failure_excerpt}\n```\n",
    ]
    if failing_test and (t := _read_text(failing_test)) is not None:
        parts.append(_fence(f"Failing test: {failing_test}", _cap_lines(t)))
    parts.append(f"## Diff since {base_sha}\n```diff\n{_cap_lines(gitutil.diff_text(base_sha) if usable_base else '')}\n```\n")
    if slice_blocks:
        parts.append("## Diff-touched functions (sliced)\n" + "".join(slice_blocks))

    full = "\n".join(parts)
    size = len(full.encode("utf-8"))

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"phase-{phase}.repair.md"
    out_path.write_text(full, encoding="utf-8")
    return {
        "ok": True, "message": f"{out_path} ({size} bytes)", "path": str(out_path),
        "size_bytes": size, "under_target": size <= REPAIR_MAX_BYTES,
    }
