"""Policy parser — hand-rolled YAML-subset, stdlib only (invariant 5).

Accepted top-level blocks:
  require_human:   list of glob strings
  banned_deps:     list of strings
  max_files_changed:  int
  max_insertions:     int
  token_budget:    mapping {per_phase: int, total: int}  (parsed, unused until P16)
  models:          mapping {allowed: list, default: str}  (parsed, unused until P16)
  module_roots:    list of path strings (parsed, unused until P14's cache builder)
  context:         mapping {tier_default: str, by_phase: mapping}  (P22 `vibe context --tier`)
  efficiency:      mapping {kp: float, ki: float, floor: int, ceiling: int}
                   (P27 `vibe budget --tune` PI gains and clamp bounds)

Any construct outside this subset → sys.exit(3) with one line naming the line.
"""
import fnmatch
import re
import sys
from collections import namedtuple
from pathlib import Path

PolicyResult = namedtuple("PolicyResult", ["violations", "requires_human"])

_FLOAT_RE = re.compile(r"^[+-]?\d+\.\d+([eE][+-]?\d+)?$")

_SCALAR_KEYS = {"max_files_changed", "max_insertions"}
_LIST_KEYS = {"require_human", "banned_deps", "module_roots"}
_MAP_KEYS = {"token_budget", "models", "context", "efficiency"}
_ALL_KEYS = _SCALAR_KEYS | _LIST_KEYS | _MAP_KEYS

_TOKEN_BUDGET_KEYS = {"per_phase", "total", "by_phase", "by_stage"}
_MODELS_KEYS = {"allowed", "default", "routes"}
_CONTEXT_KEYS = {"tier_default", "by_phase"}
_EFFICIENCY_KEYS = {"kp", "ki", "floor", "ceiling"}
_SUBKEYS_BY_MAP_KEY = {
    "token_budget": _TOKEN_BUDGET_KEYS,
    "models": _MODELS_KEYS,
    "context": _CONTEXT_KEYS,
    "efficiency": _EFFICIENCY_KEYS,
}
_NESTED_MAP_SUBKEYS = {"by_phase", "by_stage", "routes"}

DEFAULT_POLICY = {
    "require_human": [],
    "banned_deps": [],
    "module_roots": [],
    "max_files_changed": None,
    "max_insertions": None,
    "token_budget": {},
    "models": {},
    "context": {},
    "efficiency": {},
}


def _fail(lineno, line):
    """Exit 3 with one line naming the offending line."""
    print(f"policy.yaml:{lineno}: unsupported construct: {line.rstrip()}", file=sys.stderr)
    sys.exit(3)


def _strip_comment(line):
    """Remove trailing # comments (not inside quotes)."""
    in_quote = None
    for i, ch in enumerate(line):
        if ch in ('"', "'") and in_quote is None:
            in_quote = ch
        elif ch == in_quote:
            in_quote = None
        elif ch == '#' and in_quote is None:
            return line[:i].rstrip()
    return line.rstrip()


def _parse_scalar(value_str, lineno, line):
    """Parse a scalar value: int, string, bool, or quoted string."""
    s = value_str.strip()
    if not s:
        return None
    # Quoted string
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    # Boolean
    if s.lower() in ("true", "yes"):
        return True
    if s.lower() in ("false", "no"):
        return False
    # Integer
    try:
        return int(s)
    except ValueError:
        pass
    # Float — decimal digits only, so "inf"/"nan"/"1.2.3" stay plain strings
    # (P27's efficiency.kp/ki are fractional gains).
    if _FLOAT_RE.match(s):
        return float(s)
    # Plain string
    return s


def load(path="docs/policy.yaml"):
    """Parse policy.yaml.  Missing file → empty defaults."""
    path = Path(path)
    if not path.exists():
        return dict(DEFAULT_POLICY)

    text = path.read_text(encoding="utf-8")
    return _parse(text)


def _parse(text):
    """Parse the policy YAML subset from text."""
    result = dict(DEFAULT_POLICY)
    # Deep-copy mutable defaults
    result["require_human"] = list(result["require_human"])
    result["banned_deps"] = list(result["banned_deps"])
    result["module_roots"] = list(result["module_roots"])
    result["token_budget"] = dict(result["token_budget"])
    result["models"] = dict(result["models"])
    result["context"] = dict(result["context"])
    result["efficiency"] = dict(result["efficiency"])

    lines = text.splitlines()
    i = 0
    while i < len(lines):
        lineno = i + 1
        raw = lines[i]
        stripped = _strip_comment(raw)

        # Skip blank and comment-only lines
        if not stripped or stripped.lstrip().startswith("#"):
            i += 1
            continue

        # Must be a top-level key (no leading whitespace)
        indent = len(raw) - len(raw.lstrip())
        if indent > 0:
            _fail(lineno, raw)

        if ":" not in stripped:
            _fail(lineno, raw)

        key, _, value_part = stripped.partition(":")
        key = key.strip()
        value_part = value_part.strip()

        if key not in _ALL_KEYS:
            _fail(lineno, raw)

        if key in _SCALAR_KEYS:
            if not value_part:
                _fail(lineno, raw)
            parsed = _parse_scalar(value_part, lineno, raw)
            if not isinstance(parsed, int):
                _fail(lineno, raw)
            result[key] = parsed
            i += 1

        elif key in _LIST_KEYS:
            # Value may be inline or on subsequent indented lines
            if value_part and not value_part.startswith("["):
                _fail(lineno, raw)
            items = []
            if value_part.startswith("["):
                # Inline list: [a, b, c]
                inner = value_part.strip("[] ")
                items = [s.strip().strip("'\"") for s in inner.split(",") if s.strip()]
            else:
                # Block list: items on subsequent lines starting with -
                i += 1
                while i < len(lines):
                    child_raw = lines[i]
                    child = _strip_comment(child_raw)
                    if not child or child.lstrip().startswith("#"):
                        i += 1
                        continue
                    child_indent = len(child_raw) - len(child_raw.lstrip())
                    if child_indent == 0:
                        break  # next top-level key
                    entry = child.lstrip()
                    if not entry.startswith("- "):
                        _fail(i + 1, child_raw)
                    items.append(_parse_scalar(entry[2:], i + 1, child_raw))
                    i += 1
                result[key] = items
                continue  # don't increment i again
            result[key] = items
            i += 1

        elif key in _MAP_KEYS:
            if value_part:
                _fail(lineno, raw)  # mapping must be block-style
            valid_subkeys = _SUBKEYS_BY_MAP_KEY[key]
            mapping = {}
            i += 1
            while i < len(lines):
                child_raw = lines[i]
                child = _strip_comment(child_raw)
                if not child or child.lstrip().startswith("#"):
                    i += 1
                    continue
                child_indent = len(child_raw) - len(child_raw.lstrip())
                if child_indent == 0:
                    break  # next top-level key
                entry = child.lstrip()
                if ":" not in entry:
                    _fail(i + 1, child_raw)
                sub_key, _, sub_val = entry.partition(":")
                sub_key = sub_key.strip()
                sub_val = sub_val.strip()
                if sub_key not in valid_subkeys:
                    _fail(i + 1, child_raw)
                # "allowed" in models is a list
                if sub_key == "allowed":
                    if sub_val.startswith("["):
                        inner = sub_val.strip("[] ")
                        mapping[sub_key] = [
                            s.strip().strip("'\"") for s in inner.split(",") if s.strip()
                        ]
                    else:
                        # Block list under allowed:
                        sub_items = []
                        i += 1
                        while i < len(lines):
                            nested_raw = lines[i]
                            nested = _strip_comment(nested_raw)
                            if not nested or nested.lstrip().startswith("#"):
                                i += 1
                                continue
                            nested_indent = len(nested_raw) - len(nested_raw.lstrip())
                            if nested_indent <= child_indent:
                                break
                            ne = nested.lstrip()
                            if not ne.startswith("- "):
                                _fail(i + 1, nested_raw)
                            sub_items.append(ne[2:].strip().strip("'\""))
                            i += 1
                        mapping[sub_key] = sub_items
                        continue
                elif sub_key in _NESTED_MAP_SUBKEYS:
                    # Nested block mapping: key: scalar, one level deeper (e.g.
                    # by_phase/by_stage under token_budget, routes under models).
                    nested_map = {}
                    if sub_val:
                        _fail(i + 1, child_raw)  # must be block-style
                    i += 1
                    while i < len(lines):
                        nested_raw = lines[i]
                        nested = _strip_comment(nested_raw)
                        if not nested or nested.lstrip().startswith("#"):
                            i += 1
                            continue
                        nested_indent = len(nested_raw) - len(nested_raw.lstrip())
                        if nested_indent <= child_indent:
                            break
                        ne = nested.lstrip()
                        if ":" not in ne:
                            _fail(i + 1, nested_raw)
                        nk, _, nv = ne.partition(":")
                        nested_map[nk.strip().strip("'\"")] = _parse_scalar(
                            nv.strip(), i + 1, nested_raw
                        )
                        i += 1
                    mapping[sub_key] = nested_map
                    continue
                else:
                    mapping[sub_key] = _parse_scalar(sub_val, i + 1, child_raw)
                i += 1
            result[key] = mapping
            continue  # don't increment i
        else:
            i += 1

    return result


def check_policy(policy, diff=None, staged_files=None):
    """Check policy against a diff dict and staged files.

    Returns PolicyResult(violations=list[str], requires_human=list[str]).
    """
    violations = []
    requires_human = []

    # require_human: glob matching on staged files
    globs = policy.get("require_human", [])
    for f in (staged_files or []):
        f_normalized = f.replace("\\", "/").lstrip("./")
        for pattern in globs:
            if fnmatch.fnmatch(f_normalized, pattern):
                requires_human.append(f_normalized)
                break

    # max_files_changed
    limit = policy.get("max_files_changed")
    if limit is not None and diff:
        count = diff.get("files_changed", len(diff.get("files", [])))
        if count > limit:
            violations.append(
                f"max_files_changed: {count} files changed, limit is {limit}"
            )

    # max_insertions
    limit = policy.get("max_insertions")
    if limit is not None and diff:
        insertions = diff.get("insertions", 0)
        if insertions > limit:
            violations.append(
                f"max_insertions: {insertions} insertions, limit is {limit}"
            )

    # banned_deps — not enforced at gate time (needs dependency manifest parsing),
    # but we surface it so callers can use it.

    return PolicyResult(violations=violations, requires_human=requires_human)
