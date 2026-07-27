import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_version_exits_zero():
    result = subprocess.run(
        [sys.executable, "-m", "vibe", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert result.stdout.startswith("vibe ")


def test_no_args_prints_help_and_exits_zero():
    result = subprocess.run(
        [sys.executable, "-m", "vibe"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "usage" in result.stdout.lower()
