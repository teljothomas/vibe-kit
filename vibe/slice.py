"""AST symbol slicing (BUILD_PLAN.md P15). Stdlib only (invariant 5): `ast` for Python,
regex for everything else — no tree-sitter, no language servers.

Python: given source and a set of symbol names, emit only those top-level defs (bare name)
or methods (`Class.method`) plus the module-level imports they reference plus, for a method,
its enclosing class's header line(s). The result always still parses under `ast.parse`.

Non-Python (js/ts/go/rs): a regex extractor matches each requested symbol's declaration line
only — no body, no brace counting. Any symbol it can't confidently match falls back to the
whole file; the caller labels that fallback, because a silent bad slice is worse than a large
pack (phase-15.md).
"""
import ast
import re
from pathlib import Path

_SIG_PATTERNS = {
    ".js": [r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+{name}\s*\(",
            r"^\s*(?:export\s+)?(?:const|let|var)\s+{name}\s*=",
            r"^\s*(?:export\s+)?class\s+{name}\b"],
    ".jsx": None,  # filled below (same as .js)
    ".ts": [r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+{name}\s*\(",
            r"^\s*(?:export\s+)?(?:const|let|var)\s+{name}\s*[:=]",
            r"^\s*(?:export\s+)?(?:abstract\s+)?class\s+{name}\b",
            r"^\s*(?:export\s+)?interface\s+{name}\b"],
    ".tsx": None,  # filled below (same as .ts)
    ".go": [r"^\s*func\s+(?:\([^)]*\)\s*)?{name}\s*\(",
            r"^\s*type\s+{name}\s+(?:struct|interface)\b"],
    ".rs": [r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+{name}\s*[(<]",
            r"^\s*(?:pub(?:\([^)]*\))?\s+)?struct\s+{name}\b",
            r"^\s*(?:pub(?:\([^)]*\))?\s+)?enum\s+{name}\b",
            r"^\s*impl(?:<[^>]*>)?\s+{name}\b"],
}
_SIG_PATTERNS[".jsx"] = _SIG_PATTERNS[".js"]
_SIG_PATTERNS[".tsx"] = _SIG_PATTERNS[".ts"]

_DEF_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)


def _header_lines(text, node):
    lines = text.splitlines()
    body = getattr(node, "body", None)
    end = body[0].lineno - 1 if body else node.lineno
    return lines[node.lineno - 1:end]


def _header_text(text, node):
    return " ".join(line.strip() for line in _header_lines(text, node)).rstrip()


def _header_stub(text, node):
    """The symbol's signature collapsed onto one line with an ellipsis body, original
    indentation kept so a collapsed method still parses inside its class (P25)."""
    lines = _header_lines(text, node)
    if not lines:
        return f"{' ' * node.col_offset}..."
    indent = lines[0][:len(lines[0]) - len(lines[0].lstrip())]
    return f"{indent}{' '.join(line.strip() for line in lines).rstrip()} ..."


def _coverage_span(node):
    """The lines that run only when this symbol's body runs: its body span minus the header
    lines of any directly nested def/class, which execute at import time and would otherwise
    make every unexecuted function look covered (P25)."""
    body = getattr(node, "body", None)
    if not body:
        return set()
    lines = set(range(body[0].lineno, node.end_lineno + 1))
    for child in body:
        if isinstance(child, _DEF_TYPES + (ast.ClassDef,)):
            child_body = getattr(child, "body", None)
            end = child_body[0].lineno - 1 if child_body else child.lineno
            lines -= set(range(child.lineno, end + 1))
    return lines


def _collect_used_names(node):
    names = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            names.add(n.id)
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            names.add(n.value.id)
    return names


def _used_imports(tree, used_names, text):
    lines = []
    seen = set()
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        bindings = set()
        for alias in node.names:
            if isinstance(node, ast.Import):
                bindings.add(alias.asname or alias.name.split(".")[0])
            else:
                bindings.add(alias.asname or alias.name)
        if not (bindings & used_names):
            continue
        src = ast.get_source_segment(text, node, padded=True)
        if src and src not in seen:
            seen.add(src)
            lines.append(src)
    return lines


def _select_nodes(tree, symbols):
    """[(kind, node, methods)] in `tree.body` order — "def" for a top-level def/class named
    by a bare symbol, "methods" for the subset of a class's methods named `Class.method`.
    The one selection rule shared by slice_python and slice_python_by_coverage."""
    bare = {s for s in symbols if "." not in s}
    by_class = {}
    for s in symbols:
        if "." in s:
            cls, _, meth = s.partition(".")
            by_class.setdefault(cls, set()).add(meth)

    selected = []
    for node in tree.body:
        if isinstance(node, _DEF_TYPES) and node.name in bare:
            selected.append(("def", node, None))
        elif isinstance(node, ast.ClassDef):
            if node.name in bare:
                selected.append(("def", node, None))
            elif node.name in by_class:
                wanted = by_class[node.name]
                methods = [m for m in node.body if isinstance(m, _DEF_TYPES) and m.name in wanted]
                if methods:
                    selected.append(("methods", node, methods))
    return selected


def slice_python(text, symbols):
    """(sliced_text, ok). ok=False means: no requested symbol could be safely sliced —
    the caller should fall back to the whole file."""
    symbols = {s for s in symbols if s}
    if not symbols:
        return None, False
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, False

    selected = _select_nodes(tree, symbols)
    if not selected:
        return None, False

    used_names = set()
    for kind, node, methods in selected:
        for n in (methods if kind == "methods" else [node]):
            used_names |= _collect_used_names(n)

    parts = []
    imports = _used_imports(tree, used_names, text)
    if imports:
        parts.append("\n".join(imports))
    for kind, node, methods in selected:
        if kind == "def":
            src = ast.get_source_segment(text, node, padded=True)
            if src:
                parts.append(src)
        else:
            header = _header_text(text, node)
            bodies = [ast.get_source_segment(text, m, padded=True) for m in methods]
            parts.append("\n".join([header] + [b for b in bodies if b]))

    sliced = "\n\n".join(parts).rstrip() + "\n"
    try:
        ast.parse(sliced)
    except SyntaxError:
        return None, False
    return sliced, True


def slice_python_by_coverage(text, symbols, executed_lines):
    """(sliced_text, ok, collapsed). slice_python's selection intersected with the lines a
    traced run actually executed (P25): a selected symbol whose body ran zero traced lines
    drops to its signature line; the rest keep their bodies. `collapsed` is the sorted list
    of qualified names that dropped. Like every slice here, the result still parses."""
    symbols = {s for s in symbols if s}
    if not symbols:
        return None, False, []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, False, []

    selected = _select_nodes(tree, symbols)
    if not selected:
        return None, False, []

    executed = set(executed_lines)
    kept, collapsed, used_names = [], [], set()
    for kind, node, methods in selected:
        if kind == "def":
            if _coverage_span(node) & executed:
                kept.append(("full", node, None))
                used_names |= _collect_used_names(node)
            else:
                kept.append(("stub", node, None))
                collapsed.append(node.name)
        else:
            entries = []
            for m in methods:
                if _coverage_span(m) & executed:
                    entries.append(("full", m))
                    used_names |= _collect_used_names(m)
                else:
                    entries.append(("stub", m))
                    collapsed.append(f"{node.name}.{m.name}")
            kept.append(("methods", node, entries))

    parts = []
    imports = _used_imports(tree, used_names, text)
    if imports:
        parts.append("\n".join(imports))
    for kind, node, entries in kept:
        if kind == "full":
            src = ast.get_source_segment(text, node, padded=True)
            if src:
                parts.append(src)
        elif kind == "stub":
            parts.append(_header_stub(text, node))
        else:
            bodies = [
                ast.get_source_segment(text, m, padded=True) if how == "full" else _header_stub(text, m)
                for how, m in entries
            ]
            parts.append("\n".join([_header_text(text, node)] + [b for b in bodies if b]))

    sliced = "\n\n".join(parts).rstrip() + "\n"
    try:
        ast.parse(sliced)
    except SyntaxError:
        return None, False, []
    return sliced, True, sorted(collapsed)


def _iter_signature_nodes(tree):
    for node in tree.body:
        if isinstance(node, _DEF_TYPES + (ast.ClassDef,)):
            yield node.name, node
            if isinstance(node, ast.ClassDef):
                for m in node.body:
                    if isinstance(m, _DEF_TYPES):
                        yield f"{node.name}.{m.name}", m


def python_signatures(text):
    """[(qualified_name, signature)] for every top-level def/class and its methods, or None
    on a syntax error."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    return [(name, _header_text(text, node)) for name, node in _iter_signature_nodes(tree)]


def python_signatures_with_doc(text):
    """Like python_signatures, but each signature also carries the symbol's first docstring
    line (P22 minimal-tier context packs: def/class line + first docstring line, no body)."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    sigs = []
    for name, node in _iter_signature_nodes(tree):
        header = _header_text(text, node)
        doc = ast.get_docstring(node, clean=True)
        if doc:
            doc_lines = doc.splitlines()
            suffix = " ..." if len(doc_lines) > 1 else ""
            header = f'{header}  """{doc_lines[0].strip()}{suffix}"""'
        sigs.append((name, header))
    return sigs


def _line_ranges_overlap(start, end, ranges):
    return any(not (end < r0 or start > r1) for r0, r1 in ranges)


def symbols_at_lines(text, ranges):
    """Qualified names (bare for top-level, `Class.method` for methods) whose source
    overlaps any (start, end) in `ranges` (1-indexed, inclusive)."""
    if not ranges:
        return set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    symbols = set()
    for node in tree.body:
        if isinstance(node, _DEF_TYPES):
            if _line_ranges_overlap(node.lineno, node.end_lineno, ranges):
                symbols.add(node.name)
        elif isinstance(node, ast.ClassDef):
            covered = set()
            for m in node.body:
                if isinstance(m, _DEF_TYPES):
                    covered.update(range(m.lineno, m.end_lineno + 1))
                    if _line_ranges_overlap(m.lineno, m.end_lineno, ranges):
                        symbols.add(f"{node.name}.{m.name}")
            class_lines = set(range(node.lineno, node.end_lineno + 1)) - covered
            if any(line in class_lines for r0, r1 in ranges for line in range(r0, r1 + 1)):
                symbols.add(node.name)
    return symbols


def slice_non_python(text, symbols, suffix):
    """(sliced_text, ok, reason). Signature-only match per requested symbol; no confident
    match for any symbol is a fallback, not a partial slice."""
    patterns = _SIG_PATTERNS.get(suffix.lower())
    if not patterns:
        return None, False, f"unsupported file type ({suffix or 'no extension'})"
    if not symbols:
        return None, False, "no symbols requested"
    lines = text.splitlines()
    matched = []
    for symbol in sorted(symbols):
        compiled = [re.compile(p.format(name=re.escape(symbol))) for p in patterns]
        for line in lines:
            if any(c.search(line) for c in compiled):
                matched.append(line.strip())
                break
    if not matched:
        return None, False, "no confident signature match"
    return "\n".join(matched) + "\n", True, None


def slice_file(path_str, text, symbols):
    """(sliced_text, ok, reason). Dispatches on `path_str`'s suffix: Python via `ast`,
    everything else via signature-only regex. reason is None when ok."""
    suffix = Path(path_str).suffix
    if suffix == ".py":
        sliced, ok = slice_python(text, symbols)
        if ok:
            return sliced, True, None
        reason = "no symbols requested" if not symbols else "no matching def (syntax error or symbol not found)"
        return None, False, reason
    return slice_non_python(text, symbols, suffix)
