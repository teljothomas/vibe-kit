# Security Policy

## Reporting a vulnerability

Report privately through GitHub's **Report a vulnerability** button under the Security tab of
this repository, or by email to teljothomas@gmail.com. Please do not open a public issue for
a vulnerability.

Expect an acknowledgement within 7 days. There is no bounty programme.

Supported for fixes: the latest `v2.x` release. Older tags are not patched.

---

## What the guard hook is, and what it is not

This is the most common misunderstanding about this project, so it is stated first.

**The guard hook is a discipline mechanism, not a security boundary.** It exists to stop an AI
coding agent from *accidentally* reading half your repo into its context or editing the file
that governs its own approval. It does not exist to stop a determined attacker, or a determined
agent, and it cannot.

Every tier is bypassable by design, and the bypasses are documented, not hidden:

| Tier | Mechanism | Bypass |
|---|---|---|
| 1 — guard hook | `PreToolUse` on `Bash\|Read\|Grep\|Glob\|Write\|Edit\|NotebookEdit`, exits 2 to block | `VIBE_GUARD=off`, or any tool that does not run the hook |
| 2 — git hooks | `pre-commit` / `pre-push` from `vibe hooks install` | `git commit --no-verify`, or `rm .git/hooks/pre-commit` |
| 3 — CI | `.github/workflows/vibe.yml` on every PR | Only as strong as the branch protection rule requiring it |

Tier 3 is the only one that is not locally bypassable, and that is a property of *your* branch
protection settings, not of this code. If you need a guarantee rather than a speed bump, the
guarantee lives in tier 3 plus `human_gate: signed`, where an approval must carry a verified
SSH git signature checked against `signers_file` — an agent with no configured private key
cannot produce one.

`human_gate: on` (the middle mode) detects agent environments by checking markers like
`CLAUDECODE`, `CURSOR_*`, and `AIDER_*` and whether stdin is a TTY. This is heuristic. An agent
that unsets an environment variable defeats it. It stops accidents, not adversaries. This is
stated in [`README.md`](README.md) too, deliberately.

## What we do consider a vulnerability

- A way for the **agent-facing** layer to write `docs/governance.json`, `docs/policy.yaml`,
  `docs/approvals/**`, `docs/evidence/**`, or `docs/contracts/**` through the guard, without
  `VIBE_GUARD=off` or an equivalent explicit human action. Invariant 2 says two independent
  layers block this; a hole in both is a real bug.
- Forging an approval that `vibe verify` reports as `verified` under `human_gate: signed`
  without the corresponding private key.
- Tampering with an evidence file that `vibe verify` does not report as `tampered` — the
  sha256 binding in `docs/approvals/phase-NN.json` is the mechanism.
- Command injection through a phase file, `policy.yaml`, state file, or hook payload — anything
  that turns parsing untrusted repo content into code execution.
- A path-traversal in the guard's read-scope resolution that permits reads outside the
  `Read:` line without a subagent.

## What we do not

- `VIBE_GUARD=off`, `--no-verify`, and uninstalling the hooks. Documented escapes.
- The `human_gate: on` environment heuristic being defeated. Documented as best-effort.
- The agent choosing not to follow `AGENTS.md`. Prose is tier 0; that is the entire premise of
  the project.
- Secret-scanner false negatives. `vibe/secrets.py` is a regex layer plus an optional
  `gitleaks` passthrough, not a complete DLP product. It is a backstop, not a guarantee.

## Supply chain

vibe-kit has **no dependencies** — stdlib only, by invariant 5, enforced by the absence of any
requirements file and by `pyproject.toml`'s empty `dependencies`. It makes no network calls and
runs no server, daemon, or MCP endpoint (invariant 1). The attack surface is the code in this
repo and the Python interpreter you run it with.
