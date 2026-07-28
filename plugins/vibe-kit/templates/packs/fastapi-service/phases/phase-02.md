# Phase 02 — Full test suite and CI readiness
Read: tests/phase01/test_models.py
Build: `tests/phase02/test_service.py` — a second dependency-free test module. The gate
  now runs the whole `tests/` tree, matching what CI (`.github/workflows/vibe.yml`)
  will run on every PR.
Gate: scripts/gate --phase 02   (must exit 0)
Mock: nothing — `pytest tests -q` runs for real
Out of scope: integration tests against a running server, load testing
