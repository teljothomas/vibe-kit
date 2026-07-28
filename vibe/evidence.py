"""Evidence ledger: build and write docs/evidence/phase-NN.json + .log (BUILD_PLAN.md §2.3)."""
import json
import re
from pathlib import Path

SCHEMA = 1
EVIDENCE_DIR = Path("docs/evidence")

_SECTION_RE = re.compile(r"^(Read|Build|Gate|Mock|Out of scope|Accept|Note):", re.MULTILINE)
_PATH_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_\-./]*\.[A-Za-z0-9]+")

# Mirrors scripts/gate's excerpt() (same precedence, wider 400-char cap): prefer pytest's
# short-summary line, then the assertion detail, then the exception line, then any
# FAIL|ERROR|assert|Traceback line, skipping decorative banners.
_SUMMARY = re.compile(r"^(FAILED|ERROR)\s+\S")
_DETAIL = re.compile(r"^E\s+\S")
_EXCEPTION = re.compile(r"^[\w.]*(Error|Exception):")
_SIGNAL = re.compile(r"FAIL|ERROR|assert|Traceback", re.IGNORECASE)
_BANNER = re.compile(r"^[=\-_]{3,}.*[=\-_]{3,}$|^[=\-_~*+#\s]*$")


def parse_sections(phase_text):
    """Split a phase file into {Read|Build|Gate|Mock|Out of scope|Accept|Note: text}."""
    sections = {}
    matches = list(_SECTION_RE.finditer(phase_text))
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(phase_text)
        sections[m.group(1)] = phase_text[start:end]
    return sections


def declared_build_files(phase_text):
    """Path-like tokens named in the phase file's Build: section only."""
    sections = parse_sections(phase_text)
    return sorted(set(_PATH_RE.findall(sections.get("Build", ""))))


def find_deviations(changed, declared, phase):
    """Changed files not named in Build: and not this phase's own tests."""
    test_prefix = f"tests/phase{phase}/"
    declared = set(declared)
    return sorted(
        f for f in changed
        if f not in declared and not f.replace("\\", "/").startswith(test_prefix)
    )


def excerpt(text, cap=400):
    """The single most actionable line of gate output, capped at `cap` chars."""
    lines = [line.strip() for line in text.splitlines()
             if line.strip() and not _BANNER.match(line.strip())]
    for pattern in (_SUMMARY, _DETAIL, _EXCEPTION, _SIGNAL):
        hit = next((line for line in lines if pattern.search(line)), None)
        if hit:
            return hit[:cap]
    return (lines[0] if lines else "no output")[:cap]


def build(*, phase, started_at, completed_at, agent, gate, diff, declared_build, deviations,
          policy=None, secrets=None):
    return {
        "schema": SCHEMA,
        "phase": phase,
        "started_at": started_at,
        "completed_at": completed_at,
        "agent": agent,
        "gate": gate,
        "diff": diff,
        "declared_build": declared_build,
        "deviations": deviations,
        "policy": policy or {"violations": [], "requires_human": []},
        "secrets": secrets or {"scanned": False, "findings": 0},
    }


def write(evidence, phase, raw_output=""):
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    json_path = EVIDENCE_DIR / f"phase-{phase}.json"
    json_path.write_text(json.dumps(evidence, indent=2) + "\n")
    log_path = EVIDENCE_DIR / f"phase-{phase}.log"
    log_path.write_text(raw_output)
    return json_path, log_path


def write_efficiency(efficiency, phase):
    """Sidecar ledger entry (docs/evidence/phase-NN.efficiency.json) — budget and model-route
    data for a gate run. Kept out of phase-NN.json/evidence.schema.json (invariant 6: that
    schema is additionalProperties: false and byte-stable since Phase 01); this is a separate,
    unschemaed file, same footing as P14's docs/cache/ summaries. P17's ledger-wide metrics
    read it alongside phase-NN.json."""
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE_DIR / f"phase-{phase}.efficiency.json"
    path.write_text(json.dumps(efficiency, indent=2) + "\n")
    return path
