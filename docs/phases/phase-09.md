# Phase 09 — Policy and secret scanning
Read: docs/contracts/governance.schema.json, vibe/evidence.py
Build: vibe/policy.py — hand-rolled parser for a fixed docs/policy.yaml subset, no yaml
  dependency: require_human: globs, banned_deps:, max_files_changed:, max_insertions:.
  Anything outside the documented subset exits 3 rather than guessing. The parser must also
  already accept and expose the token_budget: and models: blocks — parsed, validated,
  returned, and otherwise unused — so P16 needs no change to a frozen parser subset.
  vibe/secrets.py — regex pass for common key shapes plus gitleaks passthrough when on PATH,
  skipped cleanly when absent. Both feed the policy and secrets blocks of evidence; both are
  enforced in `vibe gate` and in pre-commit. plugins/vibe-kit/templates/policy.yaml with
  commented examples, including the token_budget: and models: blocks.
Gate: scripts/gate --phase 09   (must exit 0)
Mock: policy fixtures in tmp_path; gitleaks-absent and gitleaks-present paths both tested,
  the latter with a stub binary on PATH
Out of scope: OPA, SAST, dependency CVE scanning; enforcing budgets or routes (P16)
Accept: touching a require_human path forces approval even when the switch is off; a
  policy.yaml using a construct outside the subset exits 3 with one line naming the line
