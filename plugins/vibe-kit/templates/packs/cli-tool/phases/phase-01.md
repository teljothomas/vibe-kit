# Phase 01 — Subcommands
Read: cli/__main__.py
Build: `cli/commands.py` — the subcommand dispatch table, plain functions with no I/O
  side effects at import time. `tests/phase01/test_commands.py` exercises the
  dispatch logic directly.
Gate: scripts/gate --phase 01   (must exit 0)
Mock: nothing — `pytest tests/phase01` runs for real
Out of scope: config file handling, packaging, shell completion
