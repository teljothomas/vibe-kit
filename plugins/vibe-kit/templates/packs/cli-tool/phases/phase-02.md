# Phase 02 — Packaging and release
Read: cli/commands.py
Build: `pyproject.toml` — packaging metadata (name, version, entry point), validated
  with the stdlib `tomllib` parser, no PyPI round-trip. `tests/phase02/test_cli.py`
  runs the full dependency-free suite the CI backstop will also run.
Gate: scripts/gate --phase 02   (must exit 0)
Mock: nothing — pyproject parses for real, `pytest tests -q` runs for real
Out of scope: publishing to PyPI, binary/standalone builds
