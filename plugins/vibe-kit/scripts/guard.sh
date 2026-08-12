#!/usr/bin/env bash
# On stock Windows, `python3` on PATH often resolves to the broken Microsoft
# Store app-execution-alias stub (present, but not real Python) — probe with a
# real functionality check before committing to it, same as vibe/githooks.py's
# hook template. Without this the guard silently never runs: the stub exits
# nonzero instantly, read-scope enforcement is skipped, and every read looks
# permitted because the check itself never executed.
DIR="$(dirname "$0")"
if command -v python3 >/dev/null 2>&1 && python3 -c "pass" >/dev/null 2>&1; then
    exec python3 "$DIR/guard.py"
elif command -v python >/dev/null 2>&1; then
    exec python "$DIR/guard.py"
else
    echo "vibe-kit guard: no working python3 or python interpreter found" >&2
    exit 1
fi
