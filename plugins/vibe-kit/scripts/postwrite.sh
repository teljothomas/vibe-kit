#!/usr/bin/env bash
# Auto-run the project's quick gate after every write. No-op outside a vibe-kit repo.
ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
[ -f "$ROOT/docs/state.json" ] || exit 0
[ -x "$ROOT/scripts/gate" ] || exit 0
cd "$ROOT" && ./scripts/gate --quick 2>&1 | tail -n 3
exit 0
