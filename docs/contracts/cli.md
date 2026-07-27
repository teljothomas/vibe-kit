# vibe CLI contract

BUILD_PLAN.md §2.5. Byte-stable after Phase 01 — changes go through an amendment.

```
vibe status                          one screen: phase, status, gate, pending approval, deviations
vibe gate [--phase NN] [--quick]     run scripts/gate, write evidence, advance state
vibe approve NN [--sign] [--as WHO]  human only; refuses when agent markers present
vibe reject NN --reason "…"          human only
vibe verify [--phase NN]             re-check signatures + evidence hashes
vibe report [--format md|json|html] [--out PATH]
vibe hooks install|uninstall         git hook tier
vibe shims [--tools cursor,aider,…]  generate per-tool config
vibe doctor                          verify the whole install
vibe init                            scaffold (invoked by the vibe-init skill)
```

Exit codes, uniform across every subcommand:

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | check failed (gate red, policy violation, verification mismatch) |
| 2 | blocked by governance (approval required/missing, agent attempted a human action) |
| 3 | misconfiguration (no scaffold, bad schema, missing signer file) |
