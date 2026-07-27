# Phase 06 — Human gate, signed mode (`human_gate: signed`)
Read: vibe/approvals.py, vibe/gitutil.py
Build: vibe/signing.py — SSH signing (gpg.format=ssh, user.signingkey), preferred over GPG
  for onboarding. `vibe approve NN --sign` creates an annotated signed tag
  vibe/phase-NN/approved over the evidence-bound commit. Verification via `git verify-tag`
  against governance signers_file. `vibe gate` refuses to advance in signed mode without a
  tag that verifies. vibe/doctor.py gains a signing-readiness check that prints the exact
  `git config` commands to fix a missing or misconfigured key.
Gate: scripts/gate --phase 06   (must exit 0)
Mock: a throwaway SSH keypair generated into tmp_path per test; no real user key is touched
Out of scope: GPG — document as unsupported-but-compatible, `git verify-tag` handles both
Accept: an agent with no private key cannot produce an approval that verifies. This is the
  phase that makes the governance claim true rather than decorative. SSH signing on git
  < 2.34 is detected and reported by doctor, not silently broken.
