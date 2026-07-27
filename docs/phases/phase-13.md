# Phase 13 — Packaging, packs, CI, docs  (the v2.0 release)
Read: INSTALL.md, README.md, vibe-kit-usage-plan.md, .claude-plugin/marketplace.json
Build: phase packs under plugins/vibe-kit/templates/packs/ for nextjs-app, fastapi-service,
  and cli-tool — phase sets plus native gate implementations. .github/workflows/vibe.yml
  running `vibe verify` and `scripts/gate` on PRs: the tier-3 backstop for --no-verify,
  unbypassable at merge. Rewrite the three docs for v2. Bump plugin.json.
  `vibe doctor --strict` as the release check.
  Each pack ships a policy.yaml with token_budget: and models: filled in for that stack, and
  a module-roots declaration the P14 cache builder keys off.
Gate: scripts/gate --phase 13 — full suite plus `vibe doctor --strict`   (must exit 0)
Mock: nothing — each pack is scaffolded into tmp_path and gated for real
Out of scope: publishing to a public marketplace
Accept: clean-machine install → scaffold → build → gate → approve → report with no manual
  steps. This is the v2.0 release: governance is complete and shippable without P14-P17.
