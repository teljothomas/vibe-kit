# Phase 12 — `vibe report` and `vibe verify`
Read: vibe/gitutil.py, vibe/approvals.py, vibe/signing.py
Build: vibe/report.py — reconstruct the full record from git history plus evidence and
  approval files: every phase, gate result, deviations, agent attribution, approver,
  signature status. Markdown, JSON, and single-file HTML (inline CSS, no CDN, no network).
  `vibe verify` re-checks every signature and evidence hash and reports each phase as
  verified / unverified / tampered.
  The renderer reads the additive evidence blocks (tokens, context, model, efficiency) and
  renders whatever is populated, skipping empty ones silently — so P17 adds a section without
  touching report.py.
Gate: scripts/gate --phase 12   (must exit 0)
Mock: nothing — report and verify run against this repo's own ledger, plus tampered-evidence
  fixtures in tmp_path
Out of scope: compliance-framework control mapping; the efficiency section itself (P17)
Accept: deleting docs/evidence/ and re-running `vibe report` still reconstructs everything
  recorded in commit trailers — git is the system of record, the files are a cache; editing
  an evidence file after approval makes `vibe verify` report tampered
