"""Exit-code contract for every vibe subcommand (BUILD_PLAN.md §2.5)."""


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
