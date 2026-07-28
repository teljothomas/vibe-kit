"""Exit-code contract for every vibe subcommand (BUILD_PLAN.md §2.5)."""
import traceback
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent


class VibeError(Exception):
    """Base for errors that terminate `vibe` with a specific exit code."""

    exit_code = 1

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class CheckFailed(VibeError):
    """Gate red, policy violation, or verification mismatch."""

    exit_code = 1


class GovernanceBlocked(VibeError):
    """Approval required/missing, or a human-only action was attempted by an agent."""

    exit_code = 2


class Misconfigured(VibeError):
    """No scaffold, bad schema, or missing signer file."""

    exit_code = 3


def format_traceback(exc):
    """E-grammar (docs/codes.md): E:<ExcType>@<file>:<line> — <reason>. Deterministic —
    same bug, same line — by keying off the deepest frame still inside this package,
    skipping the stdlib/argparse frames above it that vary with how it propagated."""
    frames = traceback.extract_tb(exc.__traceback__)
    in_package = [f for f in frames if _under_package(f.filename)]
    frame = (in_package or frames)[-1]
    location = f"{_relpath(frame.filename)}:{frame.lineno}"
    reason = str(exc) or type(exc).__name__
    return f"E:{type(exc).__name__}@{location} — {reason}"


def _under_package(filename):
    try:
        Path(filename).resolve().relative_to(PACKAGE_DIR)
        return True
    except ValueError:
        return False


def _relpath(filename):
    try:
        rel = Path(filename).resolve().relative_to(REPO_ROOT)
    except ValueError:
        return filename
    return str(rel).replace("\\", "/")
