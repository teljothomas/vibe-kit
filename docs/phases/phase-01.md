# Phase 01 — State v2 and governance core
Read: docs/archive/BUILD_PLAN.md §2.1, §2.2, plugins/vibe-kit/templates/state.json
Build: vibe/state.py (load/save/migrate, transition validation, log append);
  vibe/governance.py (load with defaults, resolve human_gate, expand protected_paths
  globs); docs/contracts/{state,governance,evidence,approval}.schema.json and
  docs/contracts/cli.md transcribed from §2 (all of §2 is frozen after this phase per
  invariant 6, and Phase 03 already reads cli.md); templates/governance.json; v1→v2
  migration writing docs/state.json.v1.bak.
Gate: scripts/gate --phase 01   (must exit 0)
Mock: nothing — this phase has no product surface to fake
Out of scope: anything that uses governance; this phase only models it
Accept: illegal transitions raise with exit 2; a v1 state file migrates without loss
