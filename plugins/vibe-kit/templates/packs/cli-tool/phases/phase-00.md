# Phase 00 — Entry point scaffold
Read: cli/__main__.py
Build: `cli/__init__.py`, `cli/__main__.py` — an `argparse`-based entry point (stdlib
  only, no click/typer — the gate must run before any venv exists).
Gate: scripts/gate --phase 00   (must exit 0)
Mock: nothing — real files, syntax-checked with `py_compile`
Out of scope: subcommands, config file handling, packaging
