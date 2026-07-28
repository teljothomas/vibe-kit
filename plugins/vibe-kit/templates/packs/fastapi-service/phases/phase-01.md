# Phase 01 — Models and routes
Read: app/main.py, app/models.py
Build: `app/models.py` — plain-Python validation logic (no `fastapi`/`pydantic` import,
  so it's testable without the project's dependencies installed), `app/routes.py` wiring
  it in. `tests/phase01/test_models.py` exercises the validation logic directly.
Gate: scripts/gate --phase 01   (must exit 0)
Mock: nothing — `pytest tests/phase01` runs for real
Out of scope: persistence, auth, request/response schemas
