"""Mock: nothing (phase-13.md). Each pack is scaffolded into tmp_path with a
minimal fixture matching its own phase set, and its native gate is run for
real — no mocking of subprocess, no stubbed check functions.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKS_DIR = Path("plugins/vibe-kit/templates/packs")


def copy_pack(pack, tmp_path):
    dest = tmp_path / pack
    dest.mkdir()
    shutil.copy2(PACKS_DIR / pack / "policy.yaml", dest / "policy.yaml")
    shutil.copy2(PACKS_DIR / pack / "gate", dest / "gate")
    return dest


# ---------------------------------------------------------------------------
# nextjs-app — Node stdlib only, no npm install
# ---------------------------------------------------------------------------

NODE_AVAILABLE = shutil.which("node") is not None

# The cli-tool pack's gate validates pyproject.toml with `tomllib`, which is stdlib only from
# 3.11. Below that its _check_pyproject() returns "tomllib unavailable — Python >= 3.11
# required" and the gate exits non-zero by design, so the two tests that exercise that check
# describe a constraint of the pack, not of vibe. Guarding them here rather than loosening the
# gate keeps the pack honest about what it needs (invariant 4: the gate stays dumb and native).
HAS_TOMLLIB = sys.version_info >= (3, 11)
requires_tomllib = pytest.mark.skipif(
    not HAS_TOMLLIB, reason="cli-tool pack gate needs tomllib (Python >= 3.11)"
)


@pytest.mark.skipif(not NODE_AVAILABLE, reason="node not on PATH")
def test_nextjs_app_pack_gates_for_real(tmp_path):
    root = copy_pack("nextjs-app", tmp_path)
    (root / "app" / "about").mkdir(parents=True)
    (root / "lib").mkdir()
    (root / "test").mkdir()

    (root / "app" / "layout.js").write_text(
        "module.exports = function RootLayout({ children }) { return children; };\n"
    )
    (root / "app" / "page.js").write_text("module.exports = function Page() { return 'home'; };\n")
    (root / "next.config.js").write_text("module.exports = {};\n")
    (root / "package.json").write_text('{ "name": "fixture", "private": true }\n')
    (root / "app" / "about" / "page.js").write_text(
        "module.exports = function About() { return 'about'; };\n"
    )
    (root / "lib" / "format.js").write_text(
        "function formatTitle(s) { return s.trim().toUpperCase(); }\n"
        "module.exports = { formatTitle };\n"
    )
    (root / "test" / "format.test.mjs").write_text(
        "import test from 'node:test';\n"
        "import assert from 'node:assert';\n"
        "import { formatTitle } from '../lib/format.js';\n"
        "test('formatTitle uppercases and trims', () => {\n"
        "  assert.strictEqual(formatTitle('  hi  '), 'HI');\n"
        "});\n"
    )

    for args in (["--quick"], ["--phase", "00"], ["--phase", "01"], ["--phase", "02"]):
        result = subprocess.run(
            ["node", str(root / "gate"), *args], cwd=root, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.startswith("PASS")


@pytest.mark.skipif(not NODE_AVAILABLE, reason="node not on PATH")
def test_nextjs_app_pack_gate_fails_on_broken_syntax(tmp_path):
    root = copy_pack("nextjs-app", tmp_path)
    root.joinpath("app").mkdir()
    (root / "app" / "layout.js").write_text("this is not { valid js\n")

    result = subprocess.run(
        ["node", str(root / "gate"), "--quick"], cwd=root, capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert result.stdout.startswith("FAIL quick")


# ---------------------------------------------------------------------------
# fastapi-service — py_compile + pytest, never imports fastapi itself
# ---------------------------------------------------------------------------

def test_fastapi_service_pack_gates_for_real(tmp_path):
    root = copy_pack("fastapi-service", tmp_path)
    (root / "app").mkdir()
    (root / "tests" / "phase01").mkdir(parents=True)
    (root / "tests" / "phase02").mkdir(parents=True)
    for pkg_init in ("tests/__init__.py", "tests/phase01/__init__.py", "tests/phase02/__init__.py"):
        (root / pkg_init).write_text("")

    (root / "app" / "__init__.py").write_text("")
    (root / "app" / "main.py").write_text(
        "def create_app():\n"
        "    from fastapi import FastAPI\n"
        "    return FastAPI()\n"
    )
    (root / "app" / "models.py").write_text(
        "def validate_username(name):\n"
        "    if not name or len(name) > 32:\n"
        "        raise ValueError('invalid username')\n"
        "    return name.strip()\n"
    )
    (root / "app" / "routes.py").write_text(
        "from .models import validate_username\n\n"
        "def register(app):\n"
        "    pass\n"
    )
    (root / "tests" / "phase01" / "test_models.py").write_text(
        "from app.models import validate_username\n\n"
        "def test_validate_username_trims():\n"
        "    assert validate_username('  bob  ') == 'bob'\n"
    )
    (root / "tests" / "phase02" / "test_service.py").write_text(
        "def test_placeholder():\n"
        "    assert 1 + 1 == 2\n"
    )

    for args in (["--quick"], ["--phase", "00"], ["--phase", "01"], ["--phase", "02"]):
        result = subprocess.run(
            [sys.executable, str(root / "gate"), *args], cwd=root, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.startswith("PASS")


def test_fastapi_service_pack_gate_never_imports_fastapi_at_scaffold_phase(tmp_path):
    # Phase 00's gate must pass even when `fastapi` is not importable — the
    # project's own venv (not vibe's gate) owns that dependency.
    root = copy_pack("fastapi-service", tmp_path)
    (root / "app").mkdir()
    (root / "app" / "__init__.py").write_text("")
    (root / "app" / "main.py").write_text(
        "def create_app():\n"
        "    from fastapi import FastAPI\n"
        "    return FastAPI()\n"
    )

    result = subprocess.run(
        [sys.executable, str(root / "gate"), "--phase", "00"],
        cwd=root, capture_output=True, text=True, env=dict(os.environ),
    )
    assert result.returncode == 0, result.stdout + result.stderr


# ---------------------------------------------------------------------------
# cli-tool — argparse (stdlib), tomllib for packaging metadata
# ---------------------------------------------------------------------------

@requires_tomllib
def test_cli_tool_pack_gates_for_real(tmp_path):
    root = copy_pack("cli-tool", tmp_path)
    (root / "cli").mkdir()
    (root / "tests" / "phase01").mkdir(parents=True)
    (root / "tests" / "phase02").mkdir(parents=True)
    for pkg_init in ("tests/__init__.py", "tests/phase01/__init__.py", "tests/phase02/__init__.py"):
        (root / pkg_init).write_text("")

    (root / "cli" / "__init__.py").write_text("")
    (root / "cli" / "__main__.py").write_text(
        "import argparse\n\n"
        "def main():\n"
        "    parser = argparse.ArgumentParser(prog='mycli')\n"
        "    parser.parse_args()\n\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    )
    (root / "cli" / "commands.py").write_text(
        "def cmd_hello(name):\n"
        "    return f'hello {name}'\n\n"
        "DISPATCH = {'hello': cmd_hello}\n"
    )
    (root / "tests" / "phase01" / "test_commands.py").write_text(
        "from cli.commands import cmd_hello\n\n"
        "def test_cmd_hello():\n"
        "    assert cmd_hello('world') == 'hello world'\n"
    )
    (root / "tests" / "phase02" / "test_cli.py").write_text(
        "def test_placeholder():\n"
        "    assert 1 + 1 == 2\n"
    )
    (root / "pyproject.toml").write_text(
        "[project]\n"
        'name = "mycli"\n'
        'version = "0.1.0"\n\n'
        "[project.scripts]\n"
        'mycli = "cli.__main__:main"\n'
    )

    for args in (["--quick"], ["--phase", "00"], ["--phase", "01"], ["--phase", "02"]):
        result = subprocess.run(
            [sys.executable, str(root / "gate"), *args], cwd=root, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.startswith("PASS")


@requires_tomllib
def test_cli_tool_pack_gate_fails_on_broken_pyproject(tmp_path):
    root = copy_pack("cli-tool", tmp_path)
    (root / "cli").mkdir()
    (root / "cli" / "__init__.py").write_text("")
    (root / "cli" / "__main__.py").write_text("def main():\n    pass\n")
    (root / "tests").mkdir()
    (root / "tests" / "__init__.py").write_text("")
    (root / "pyproject.toml").write_text("this is not valid toml [[[\n")

    result = subprocess.run(
        [sys.executable, str(root / "gate"), "--phase", "02"],
        cwd=root, capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert result.stdout.startswith("FAIL phase-02")
