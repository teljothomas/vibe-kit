# Risks

Seeded from BUILD_PLAN.md §5. Update status as phases land; do not delete rows —
mark them resolved and say when.

| Risk | Mitigation | Phase | Status |
|---|---|---|---|
| `on`-mode human detection is spoofable by env manipulation | Documented as best-effort; `signed` mode is the real control | P05, P06 | open |
| `--no-verify` bypasses the whole git hook tier | CI check as tier 3; unbypassable at merge | P08, P13 | open |
| Subagent-exemption key varies by Claude Code version | Multi-key check plus `VIBE_GUARD=off` override, already in v1 | P02 | mitigated (v1) |
| Hand-rolled YAML parser mishandles real YAML | Fixed documented subset; reject anything outside it with exit 3 rather than guessing | P09 | open |
| SSH signing unavailable on old git (<2.34) | `vibe doctor` detects and reports; GPG path still verifies | P06 | open |
| vibe-kit governing its own build deadlocks after a bad phase | `scripts/gate` and `vibe` are separable; gate never depends on unbuilt subcommands | P00 | mitigated (this phase) |
| The Claude Code guard hook is one of two independent layers and can be disabled (uninstall the plugin, edit `hooks.json`, run outside Claude Code entirely) | `git pre-commit` (P08) is the second, machine-enforced layer that binds regardless of AI tool or hook config | P02, P08 | open |
