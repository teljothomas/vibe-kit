#!/usr/bin/env python3
"""vibe-kit guard (PreToolUse).

Contract:
  stdin  = hook event JSON
  exit 0 = allow
  exit 2 = block; stderr is shown to the model

No-ops unless docs/state.json exists, so it is safe at user scope
across every project on the machine.

Two independent checks live here:
  1. Read-scope (v1): Read/Glob/Grep and Bash "explorer" commands are limited to the
     current phase's Read: and Risks: lines, ALWAYS, or a subagent context.
  2. Governance (v2, BUILD_PLAN.md P02): Write/Edit/NotebookEdit targeting a
     protected_paths glob, and Bash invocations of `vibe approve`, `vibe reject`, or
     `vibe hooks uninstall`, are blocked unconditionally — including from a subagent.
     A phase file's Risks: line extends read-scope only; it can never exempt a path
     from this block. This is the guard-hook half of invariant 2's two independent
     layers; `git pre-commit` (P08) is the other.
"""
import fnmatch
import json
import os
import re
import shlex
import sys

# Commands that exist to explore. Everything else (build, test, git, gate) passes.
EXPLORERS = {
    "find", "tree", "grep", "rg", "ag", "ack", "cat", "bat",
    "head", "tail", "less", "more", "wc", "sed", "awk",
}
# Always readable regardless of the phase's Read: line.
ALWAYS = {
    "docs/state.json", "AGENTS.md", "CLAUDE.md",
    "README.md", ".gitignore",
    # The protocol in AGENTS.md names both: invariants when a phase changes architecture,
    # decisions when it narrows scope. A blocked read of a file the protocol mandates is a
    # wasted round-trip, so they are allow-listed rather than repeated on every Read: line.
    "docs/invariants.md", "docs/decisions.md",
}
# Fallback when docs/governance.json is absent or unreadable. Duplicated from
# vibe/governance.py DEFAULTS rather than imported: this script ships standalone into
# every governed project and must not depend on the vibe-kit source tree being on
# PYTHONPATH (invariant 3 — vibe is machine-level, this hook is per-project).
DEFAULT_PROTECTED_PATHS = [
    "docs/governance.json",
    "docs/policy.yaml",
    "docs/approvals/**",
    "docs/evidence/**",
    "docs/contracts/**",
]


def project_dir(payload):
    return os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()


def in_subagent(payload):
    """Subagents are the sanctioned escape hatch for read-scope; never guard their
    reads. Never applied to the governance checks in main() — see module docstring.

    Key names vary by Claude Code version, so check several and allow an
    explicit env override.

    Workaround, if explorer reads are being blocked on your version: the key naming the
    subagent in the PreToolUse payload changed and is not in the tuple below. Find it with

        claude --debug     # dispatch the explorer agent, watch the guard's stdin payload

    then either add that key here, or set VIBE_GUARD=off in the subagent's environment. The
    failure is safe in the sense that it over-blocks rather than under-blocks — a missed key
    means the explorer is held to the phase's Read: line, not that governance is skipped. The
    governance checks in main() never consult this function at all, so no payload-key drift can
    turn a protected-path write into an allow.
    """
    if os.environ.get("VIBE_GUARD") == "off":
        return True
    for k in ("subagent_type", "agent_type", "agent", "agentType"):
        v = payload.get(k)
        if v and str(v).lower() not in ("main", "root", "none"):
            return True
    return False


def load_state(root):
    try:
        with open(os.path.join(root, "docs", "state.json")) as f:
            return json.load(f)
    except Exception:
        return None  # not a vibe-kit repo, or unreadable -> do not guard


def _line_paths(body, label):
    """Parse a `Label: a, b §section` phase-file line into normalized relative paths."""
    m = re.search(rf"^{label}:\s*(.+)$", body, re.MULTILINE)
    if not m:
        return []
    paths = []
    for item in m.group(1).split(","):
        # "docs/contracts/routes.yaml §posts" -> "docs/contracts/routes.yaml"
        p = item.strip().split("§")[0].split(" ")[0].strip()
        if p:
            paths.append(p.lstrip("./"))
    return paths


def allowed_paths(root):
    """docs/state.json -> current phase -> that phase's Read: and Risks: lines.

    Risks: is additive to Read: for allowed-path purposes only (v2, P02). Absence
    changes nothing, so every v1 phase file behaves exactly as before.
    """
    allow = set(ALWAYS)
    state = load_state(root)
    if state is None:
        return None

    phase = str(state.get("phase", "")).strip()
    if not phase:
        return allow
    rel = f"docs/phases/phase-{phase}.md"
    allow.add(rel)
    # The assembled context pack (and repair pack) are the intended read surface for a
    # phase in progress — AGENTS.md step 3 reads the pack, not each Read: file by hand.
    # Without these two, `vibe context --phase NN` would build a file the guard then
    # blocks reading, forcing the manual-read cascade this hook exists to prevent.
    allow.add(f"docs/phases/phase-{phase}.context.md")
    allow.add(f"docs/phases/phase-{phase}.repair.md")
    try:
        with open(os.path.join(root, rel)) as f:
            body = f.read()
    except Exception:
        return allow

    allow.update(_line_paths(body, "Read"))
    allow.update(_line_paths(body, "Risks"))
    return allow


def norm(root, p):
    p = os.path.normpath(p)
    if os.path.isabs(p):
        try:
            p = os.path.relpath(p, root)
        except ValueError:
            return p
    return p.replace("\\", "/").lstrip("./")


def permitted(path, allow):
    p = path.rstrip("/")
    if p in allow:
        return True
    # a directory on the Read: line permits files beneath it
    return any(a.endswith("/") and p.startswith(a.rstrip("/") + "/") for a in allow)


def protected_paths(root):
    """docs/governance.json's protected_paths, or the v1 default list."""
    try:
        with open(os.path.join(root, "docs", "governance.json")) as f:
            config = json.load(f)
        patterns = config.get("protected_paths")
        if isinstance(patterns, list) and patterns and all(isinstance(p, str) for p in patterns):
            return patterns
    except Exception:
        pass
    return list(DEFAULT_PROTECTED_PATHS)


def is_protected(path, patterns):
    p = path.rstrip("/")
    return any(fnmatch.fnmatch(p, pat) for pat in patterns)


def is_governance_bypass(cmd):
    """True if cmd invokes `vibe approve`, `vibe reject`, or `vibe hooks uninstall`."""
    for seg in re.split(r"&&|\|\||\||;", cmd):
        try:
            parts = shlex.split(seg.strip())
        except ValueError:
            continue
        for i, tok in enumerate(parts):
            name = re.sub(r"\.(exe|py)$", "", os.path.basename(tok), flags=re.IGNORECASE)
            if name.lower() != "vibe":
                continue
            rest = [r.lower() for r in parts[i + 1:]]
            if rest[:1] in (["approve"], ["reject"]):
                return True
            if rest[:2] == ["hooks", "uninstall"]:
                return True
    return False


def block(msg, hint=(
    "Do not retry this read directly. Either dispatch the vibe-kit:explorer "
    "subagent (it returns <=10 lines), or amend the phase's Read: line if the "
    "file is needed every session.\n"
)):
    sys.stderr.write(f"[vibe-kit guard] {msg}\n{hint}")
    sys.exit(2)


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # never break the session on a parse failure

    root = project_dir(payload)
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input", {}) or {}
    vibe_repo = load_state(root) is not None

    # Governance checks: unconditional, no subagent exemption, no Risks: override.
    if vibe_repo and tool in ("Write", "Edit", "NotebookEdit"):
        target = ti.get("file_path") or ti.get("notebook_path") or ""
        if target:
            rel = norm(root, target)
            if is_protected(rel, protected_paths(root)):
                block(
                    f"{rel} matches a protected_paths glob in docs/governance.json.",
                    hint=(
                        "Governance files are human-only; no phase, Risks: line, or "
                        "subagent exemption can unblock this. Ask a human to edit it "
                        "directly.\n"
                    ),
                )
        sys.exit(0)

    if vibe_repo and tool == "Bash" and is_governance_bypass(ti.get("command", "") or ""):
        block(
            "Blocked: `vibe approve`, `vibe reject`, and `vibe hooks uninstall` are "
            "human-only actions.",
            hint="Ask a human to run this command directly; the agent cannot perform it.\n",
        )

    # Read-scope checks (v1, unchanged behavior).
    if in_subagent(payload):
        sys.exit(0)

    if not vibe_repo:
        sys.exit(0)
    allow = allowed_paths(root)
    if allow is None:
        sys.exit(0)

    if tool in ("Read", "Glob", "Grep"):
        target = ti.get("file_path") or ti.get("path") or ""
        if not target:
            sys.exit(0)
        rel = norm(root, target)
        if not permitted(rel, allow):
            block(f"{rel} is not on this phase's Read: line.")
        sys.exit(0)

    if tool == "Bash":
        cmd = ti.get("command", "") or ""
        for seg in re.split(r"&&|\|\||\||;", cmd):
            try:
                parts = shlex.split(seg.strip())
            except ValueError:
                continue
            if not parts:
                continue
            binary = os.path.basename(parts[0])
            if binary not in EXPLORERS:
                continue
            targets = [a for a in parts[1:] if not a.startswith("-")]
            if not targets:
                block(f"`{binary}` with no explicit target is repo exploration.")
            for t in targets:
                rel = norm(root, t)
                if not permitted(rel, allow):
                    block(f"`{binary} {t}` reaches outside the phase's Read: line.")
    sys.exit(0)


if __name__ == "__main__":
    main()
