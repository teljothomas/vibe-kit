# Phase 00 — Service scaffold
Read: app/main.py
Build: `app/__init__.py`, `app/main.py` — the minimal service module. The gate never
  imports `fastapi` (the project's own venv, set up before Phase 00, owns that
  dependency); it syntax-checks the source with `py_compile` instead.
Gate: scripts/gate --phase 00   (must exit 0)
Mock: nothing — real files, syntax-checked with `py_compile`
Out of scope: routes, models, dependency injection
