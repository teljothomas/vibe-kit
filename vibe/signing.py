"""SSH-signed approvals (BUILD_PLAN.md §2.4 signed mode). SSH signing needs only
`gpg.format=ssh` + `user.signingkey` — no keyserver or web of trust — so it is
preferred over GPG for onboarding."""
import subprocess
from pathlib import Path

from .errors import GovernanceBlocked, Misconfigured


def tag_name(phase):
    return f"vibe/phase-{phase}/approved"


def _git(args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def readiness(cwd=None):
    """(ok, detail). detail is a human identity summary when ok, else the exact
    `git config` command to fix the first missing piece."""
    fmt = _git(["config", "--get", "gpg.format"], cwd=cwd).stdout.strip()
    if fmt != "ssh":
        return False, "run: git config gpg.format ssh"
    key = _git(["config", "--get", "user.signingkey"], cwd=cwd).stdout.strip()
    if not key:
        return False, 'run: git config user.signingkey "<path to your ssh public key>"'
    return True, f"gpg.format=ssh, user.signingkey={key}"


def sign_tag(phase, head, cwd=None):
    """Create an annotated, signed tag over `head`. Raises Misconfigured if this
    identity cannot sign, GovernanceBlocked if git refuses to produce the signature."""
    ok, detail = readiness(cwd)
    if not ok:
        raise Misconfigured(f"cannot sign approval: {detail}")
    tag = tag_name(phase)
    proc = _git(
        ["tag", "-f", "-s", "-m", f"vibe approve {phase} --sign", tag, head], cwd=cwd,
    )
    if proc.returncode != 0:
        raise GovernanceBlocked(
            f"git tag -s failed: {(proc.stderr or proc.stdout).strip()}"
        )
    return tag


def verify_tag(phase, signers_file, cwd=None):
    """(ok, detail) for whether this phase's tag exists and verifies against
    signers_file — the same check `git verify-tag` performs for a reviewer."""
    signers_file = Path(signers_file)
    if not signers_file.exists():
        raise Misconfigured(f"signers file {signers_file} not found")
    proc = _git(
        ["-c", f"gpg.ssh.allowedSignersFile={signers_file}", "verify-tag", tag_name(phase)],
        cwd=cwd,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()
