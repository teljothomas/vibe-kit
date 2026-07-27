#!/usr/bin/env python3
"""vibe-kit read-scope guard (PreToolUse).

Contract:
  stdin  = hook event JSON
  exit 0 = allow
  exit 2 = block; stderr is shown to the model

No-ops unless docs/state.json exists, so it is safe at user scope
across every project on the machine.
"""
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
}


def project_dir(payload):
    return os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()


def in_subagent(payload):
    """Subagents are the sanctioned escape hatch; never guard them.

    Key names vary by Claude Code version, so check several and allow an
    explicit env override.
    """
    if os.environ.get("VIBE_GUARD") == "off":
        return True
    for k in ("subagent_type", "agent_type", "agent", "agentType"):
        v = payload.get(k)
        if v and str(v).lower() not in ("main", "root", "none"):
            return True
    return False


def allowed_paths(root):
    """docs/state.json -> current phase -> that phase's Read: line."""
    allow = set(ALWAYS)
    try:
        with open(os.path.join(root, "docs", "state.json")) as f:
            state = json.load(f)
    except Exception:
        return None  # not a vibe-kit repo, or unreadable -> do not guard

    phase = str(state.get("phase", "")).strip()
    if not phase:
        return allow
    rel = f"docs/phases/phase-{phase}.md"
    allow.add(rel)
    try:
        with open(os.path.join(root, rel)) as f:
            body = f.read()
    except Exception:
        return allow

    m = re.search(r"^Read:\s*(.+)$", body, re.MULTILINE)
    if m:
        for item in m.group(1).split(","):
            # "docs/contracts/routes.yaml §posts" -> "docs/contracts/routes.yaml"
            p = item.strip().split("§")[0].split(" ")[0].strip()
            if p:
                allow.add(p.lstrip("./"))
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


def block(msg):
    sys.stderr.write(
        f"[vibe-kit guard] {msg}\n"
        "Do not retry this read directly. Either dispatch the vibe-kit:explorer "
        "subagent (it returns <=10 lines), or amend the phase's Read: line if the "
        "file is needed every session.\n"
    )
    sys.exit(2)


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # never break the session on a parse failure

    if in_subagent(payload):
        sys.exit(0)

    root = project_dir(payload)
    allow = allowed_paths(root)
    if allow is None:
        sys.exit(0)

    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input", {}) or {}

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
