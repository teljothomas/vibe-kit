"""Audit-trail reconstruction: git history plus evidence and approval files ->
md/json/html (BUILD_PLAN.md §2.3). `vibe verify` re-checks evidence hashes and
signatures. git is the system of record — docs/evidence and docs/approvals are
a cache; deleting them still leaves phase/gate/commit/approver reconstructable
from docs/state.json's log and, where the prepare-commit-msg hook wrote them,
commit trailers.
"""
import hashlib
import html as html_mod
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import context as context_mod
from . import efficiency as efficiency_mod
from . import gitutil
from . import governance as governance_mod
from . import signing as signing_mod
from . import slice as slice_mod
from . import state as state_mod
from .errors import Misconfigured

SCHEMA = 1
PHASES_DIR = Path("docs/phases")
EVIDENCE_DIR = Path("docs/evidence")
APPROVALS_DIR = Path("docs/approvals")
PACK_LOCK_PATH = Path("docs/cache/pack.lock")

_PHASE_FILE_RE = re.compile(r"^phase-(\d{2})\.md$")

# Keys evidence.build() always writes; anything else is an additive block (P17:
# tokens/context/model/efficiency) the renderer shows generically and skips when empty.
_KNOWN_EVIDENCE_KEYS = {
    "schema", "phase", "started_at", "completed_at", "agent", "gate",
    "diff", "declared_build", "deviations", "policy", "secrets",
}


def list_phases():
    """Every phase number with a contract file, sorted — the canonical phase list."""
    if not PHASES_DIR.is_dir():
        return []
    numbers = (_PHASE_FILE_RE.match(p.name) for p in PHASES_DIR.iterdir())
    return sorted(m.group(1) for m in numbers if m)


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _load_state():
    try:
        return state_mod.load()
    except Misconfigured:
        return state_mod.new_state()


def _log_entry(state, phase):
    entries = [e for e in state.get("log", []) if e.get("phase") == phase]
    return entries[-1] if entries else None


def read_evidence(phase):
    return _read_json(EVIDENCE_DIR / f"phase-{phase}.json")


def read_approval(phase):
    return _read_json(APPROVALS_DIR / f"phase-{phase}.json")


def evidence_sha256(phase):
    path = EVIDENCE_DIR / f"phase-{phase}.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def verify_phase(phase, approval=None):
    """(status, detail). status is one of verified / unverified / tampered."""
    approval = read_approval(phase) if approval is None else approval
    if approval is None:
        return "unverified", "no approval on record"
    actual = evidence_sha256(phase)
    if actual is None:
        return "unverified", "evidence file missing, cannot recompute hash"
    if actual != approval.get("evidence_sha256"):
        return "tampered", "evidence hash does not match the recorded approval"
    if approval.get("mode") == "signed":
        config = governance_mod.load()
        try:
            ok, detail = signing_mod.verify_tag(phase, config["signers_file"])
        except Misconfigured as e:
            return "unverified", str(e)
        return ("verified" if ok else "tampered"), detail
    return "verified", "evidence hash matches recorded approval"


def phase_record(phase, state):
    log_entry = _log_entry(state, phase) or {}
    evidence = read_evidence(phase)
    approval = read_approval(phase)

    commit = log_entry.get("commit") or (approval or {}).get("head")
    trailers = {}
    if commit and commit != "uncommitted":
        try:
            trailers = gitutil.trailers(commit)
        except Exception:
            trailers = {}

    gate = trailers.get("Gate") or log_entry.get("gate")
    if not gate and evidence:
        g = evidence.get("gate", {})
        gate = f"{g.get('summary', '?')} phase-{phase} — {g.get('output_line', '')}".rstrip(" —")

    agent = trailers.get("Agent")
    if not agent and evidence:
        client = evidence.get("agent", {}).get("client")
        agent = client if client and client != "unknown" else None

    deviations = evidence.get("deviations") if evidence else None
    if deviations is None:
        deviations = log_entry.get("deviations", [])

    approver = trailers.get("Approved-by") or (approval or {}).get("reviewer") \
        or log_entry.get("approved_by")
    approved_at = (approval or {}).get("at") or log_entry.get("approved_at")

    mode = (approval or {}).get("mode")
    if not mode:
        if log_entry.get("signature"):
            mode = "signed"
        elif approver == "(gate:off)":
            mode = "gate:off"
        elif approved_at:
            mode = "on"

    status, detail = verify_phase(phase, approval)

    extra = {k: v for k, v in (evidence or {}).items() if k not in _KNOWN_EVIDENCE_KEYS}

    return {
        "phase": phase,
        "commit": commit,
        "gate": gate or "not gated",
        "deviations": deviations,
        "agent": agent or "unknown",
        "approver": approver,
        "approved_at": approved_at,
        "mode": mode,
        "signature_status": status,
        "signature_detail": detail,
        "evidence_present": evidence is not None,
        "approval_present": approval is not None,
        "extra": extra,
    }


def build_report():
    state = _load_state()
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "current_phase": state.get("phase"),
        "current_status": state.get("status"),
        "phases": [phase_record(p, state) for p in list_phases()],
    }


def verify_report(phase=None):
    """{phase: (status, detail)} for the given phase, or every known phase."""
    phases = [phase] if phase else list_phases()
    return {p: verify_phase(p) for p in phases}


def render_json(report):
    return json.dumps(report, indent=2) + "\n"


def render_markdown(report):
    lines = [
        "# vibe report", "",
        f"generated: {report['generated_at']}",
        f"current phase: {report['current_phase']} ({report['current_status']})", "",
        "| phase | gate | deviations | agent | approver | signature |",
        "|---|---|---|---|---|---|",
    ]
    for r in report["phases"]:
        deviations = ", ".join(r["deviations"]) if r["deviations"] else "—"
        lines.append(
            f"| {r['phase']} | {r['gate']} | {deviations} | {r['agent']} | "
            f"{r['approver'] or '—'} | {r['signature_status']} |"
        )
        for key, value in r["extra"].items():
            if value:
                lines.append(f"  - {key}: {value}")
    if "efficiency" in report:
        lines += _render_efficiency_md(report["efficiency"])
    return "\n".join(lines) + "\n"


def _render_efficiency_md(efficiency):
    considered = ", ".join(efficiency["phases_considered"]) or "—"
    lines = [
        "", "## efficiency", "",
        f"phases considered: {considered}", "",
        "| metric | value | unit | source | note |",
        "|---|---|---|---|---|",
    ]
    for name, m in efficiency["metrics"].items():
        value = "unmeasured" if m["value"] is None else m["value"]
        lines.append(f"| {name} | {value} | {m['unit']} | {m['source']} | {m['note']} |")
    return lines


def _html_extra_rows(extra):
    return "".join(
        f'<tr><td colspan="6" class="extra">{html_mod.escape(str(key))}: '
        f'{html_mod.escape(str(value))}</td></tr>'
        for key, value in extra.items() if value
    )


def _render_efficiency_html(efficiency):
    considered = html_mod.escape(", ".join(efficiency["phases_considered"]) or "—")
    rows = []
    for name, m in efficiency["metrics"].items():
        value = "unmeasured" if m["value"] is None else m["value"]
        cells = (name, value, m["unit"], m["source"], m["note"])
        rows.append("<tr>" + "".join(f"<td>{html_mod.escape(str(c))}</td>" for c in cells) + "</tr>")
    return f"""<h2>efficiency</h2>
<p>phases considered: {considered}</p>
<table>
<tr><th>metric</th><th>value</th><th>unit</th><th>source</th><th>note</th></tr>
{''.join(rows)}
</table>
"""


def render_html(report):
    rows = []
    for r in report["phases"]:
        deviations = ", ".join(r["deviations"]) if r["deviations"] else "—"
        cells = (r["phase"], r["gate"], deviations, r["agent"], r["approver"] or "—", r["signature_status"])
        rows.append(
            "<tr>" + "".join(f"<td>{html_mod.escape(str(c))}</td>" for c in cells) + "</tr>"
            + _html_extra_rows(r["extra"])
        )
    efficiency_html = _render_efficiency_html(report["efficiency"]) if "efficiency" in report else ""
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>vibe report</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #1a1a1a; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 0.4rem 0.6rem; text-align: left; vertical-align: top; }}
th {{ background: #f0f0f0; }}
.extra {{ font-size: 0.85em; color: #555; }}
</style></head>
<body>
<h1>vibe report</h1>
<p>generated: {html_mod.escape(report['generated_at'])}<br>
current phase: {html_mod.escape(str(report['current_phase']))} ({html_mod.escape(str(report['current_status']))})</p>
<table>
<tr><th>phase</th><th>gate</th><th>deviations</th><th>agent</th><th>approver</th><th>signature</th></tr>
{''.join(rows)}
</table>
{efficiency_html}
</body></html>
"""


RENDERERS = {"md": render_markdown, "json": render_json, "html": render_html}


def run_report(args):
    report = build_report()
    if getattr(args, "efficiency", False):
        report["efficiency"] = efficiency_mod.build_report()
    fmt = args.format or "md"
    content = RENDERERS[fmt](report)
    if args.out:
        Path(args.out).write_text(content, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(content, end="")
    return 0


def verify_pack():
    """(status, detail) or None when there is no docs/cache/pack.lock to check. Recomputes
    every entry's hash the same way `vibe context` computed it (P20); the first mismatch
    (or missing file) is the reported drift. status is 'ok' (detail: root8) or 'drift'
    (detail: the drifted path)."""
    lock = _read_json(PACK_LOCK_PATH)
    if not lock:
        return None
    for entry in lock.get("entries", []):
        path = Path(entry["path"])
        if not path.is_file():
            return "drift", entry["path"]
        text = path.read_text(encoding="utf-8")
        kind = entry.get("kind", "whole")
        if kind == "capped":
            content, _ = context_mod._read_capped(entry["path"])
        elif kind == "sliced":
            sliced, ok, _ = slice_mod.slice_file(entry["path"], text, set(entry.get("symbols", [])))
            content = sliced if ok else text
        else:
            content = text
        if content is None or hashlib.sha256(content.encode("utf-8")).hexdigest() != entry["sha256"]:
            return "drift", entry["path"]
    return "ok", lock.get("merkle_root", "")[:8]


def run_verify(args):
    results = verify_report(args.phase)
    tampered = False
    for phase in sorted(results):
        status, detail = results[phase]
        print(f"phase-{phase}: {status} — {detail}")
        if status == "tampered":
            tampered = True

    pack_result = verify_pack()
    pack_drifted = False
    if pack_result:
        status, detail = pack_result
        if status == "ok":
            print(f"PACK-OK {detail}")
        else:
            print(f"PACK-DRIFT {detail}")
            pack_drifted = True

    return 1 if (tampered or pack_drifted) else 0
