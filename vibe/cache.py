"""docs/cache/ store — architecture, contract, and module summaries (BUILD_PLAN.md P14).

Commit-distance staleness, not timestamps: an entry is stale when commits have landed
since it was built that touch its source_globs. `vibe context` uses stale entries anyway
(labelled) rather than re-reading raw source.
"""
import hashlib
import json
from pathlib import Path

from . import gitutil
from . import policy as policy_mod
from . import slice as slice_mod

CACHE_DIR = Path("docs/cache")
INDEX_NAME = "index.json"
CONTRACTS_DIR = Path("docs/contracts")
INVARIANTS_PATH = Path("docs/invariants.md")
ANSWERS_DIR = CACHE_DIR / "answers"
MAX_ANSWER_LINES = 10


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _first_line(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            return stripped.strip('"\'# ')
    return ""


def _slash(path):
    return str(path).replace("\\", "/")


def _build_architecture():
    if not INVARIANTS_PATH.exists():
        return "", []
    return INVARIANTS_PATH.read_text(encoding="utf-8"), [_slash(INVARIANTS_PATH)]


def _build_contracts():
    if not CONTRACTS_DIR.is_dir():
        return "", []
    lines = ["# Contract summary"]
    for path in sorted(CONTRACTS_DIR.iterdir()):
        if path.is_file():
            lines.append(f"- `{path.name}`: {_first_line(path)}")
    return "\n".join(lines) + "\n", [f"{_slash(CONTRACTS_DIR)}/"]


def _build_module(root):
    base = Path(root.rstrip("/"))
    lines = [f"# Module summary: {root}"]
    if base.is_dir():
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            lines.append(f"- `{_slash(path)}`: {_first_line(path)}")
            sigs = slice_mod.python_signatures(path.read_text(encoding="utf-8"))
            for _, sig in sigs or []:
                lines.append(f"  - `{sig}`")
    return "\n".join(lines) + "\n", [f"{_slash(base)}/"]


def module_cache_name(root):
    return "module-" + root.strip("/").replace("/", "-")


def definitions():
    """name -> builder() -> (content, source_globs), for every cache entry this repo knows."""
    defs = {
        "architecture": _build_architecture,
        "contracts": _build_contracts,
    }
    for root in policy_mod.load().get("module_roots", []):
        defs[module_cache_name(root)] = lambda root=root: _build_module(root)
    return defs


def _index_path():
    return CACHE_DIR / INDEX_NAME


def _load_index():
    path = _index_path()
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_index(index):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _index_path().write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build(names=None):
    """Build the given cache entries (default: every known one). Returns names built."""
    defs = definitions()
    targets = [n for n in (names or defs) if n in defs]
    index = _load_index()
    head = gitutil.head_sha() or "uncommitted"
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    built = []
    for name in targets:
        content, source_globs = defs[name]()
        (CACHE_DIR / f"{name}.md").write_text(content, encoding="utf-8")
        index[name] = {
            "source_globs": source_globs,
            "built_at_commit": head,
            "built_by": "vibe cache build",
            "sha256": _sha256(content),
        }
        built.append(name)
    _save_index(index)
    return built


def _commits_behind(entry):
    return gitutil.commit_count_since(entry.get("built_at_commit"), entry.get("source_globs"))


def status():
    """[{name, built_at_commit, commits_behind, stale}, ...] for every built entry."""
    rows = []
    for name, entry in sorted(_load_index().items()):
        behind = _commits_behind(entry)
        rows.append({
            "name": name,
            "built_at_commit": entry.get("built_at_commit"),
            "commits_behind": behind,
            "stale": bool(behind),
        })
    return rows


def clear():
    """Delete every file under docs/cache/ (including the index). Returns names removed."""
    if not CACHE_DIR.is_dir():
        return []
    removed = sorted(p.name for p in CACHE_DIR.iterdir() if p.is_file())
    for name in removed:
        (CACHE_DIR / name).unlink()
    return removed


def read(name):
    """(content, stale, entry) for a built entry, or (None, None, None) if never built."""
    entry = _load_index().get(name)
    path = CACHE_DIR / f"{name}.md"
    if entry is None or not path.exists():
        return None, None, None
    return path.read_text(encoding="utf-8"), bool(_commits_behind(entry)), entry


# --- explorer answer cache (P23) ---------------------------------------------
# Content-addressed, so it cannot go stale: a changed file hashes differently and
# is simply a different key. No TTL, no eviction.


def _normalized_question(question):
    return " ".join(question.lower().split())


def answer_key(path, question):
    """sha256(file bytes) + sha256(normalized question), folded into one digest.

    Both halves must reach the filename — keying on the file hash alone would make
    every question about a file collide onto one answer.
    """
    file_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return _sha256(file_hash + _sha256(_normalized_question(question)))


def answer_path(key):
    return ANSWERS_DIR / f"{key[:16]}.txt"


def read_answer(path, question):
    """The stored answer for this (file bytes, question) pair, or None on a miss."""
    entry = answer_path(answer_key(path, question))
    if not entry.exists():
        return None
    return entry.read_text(encoding="utf-8")


def store_answer(path, question, answer):
    """Write an answer to the cache. Returns the path written.

    Raises ValueError when the answer exceeds MAX_ANSWER_LINES; nothing is written.
    """
    lines = answer.splitlines()
    if len(lines) > MAX_ANSWER_LINES:
        raise ValueError(f"answer is {len(lines)} lines, limit is {MAX_ANSWER_LINES}")
    entry = answer_path(answer_key(path, question))
    ANSWERS_DIR.mkdir(parents=True, exist_ok=True)
    entry.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return entry
