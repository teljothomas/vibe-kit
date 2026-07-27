"""Secret scanner — regex pass + optional gitleaks passthrough (Phase 09).

Stdlib only (invariant 5).  gitleaks is optional: when absent from PATH the
scan is skipped cleanly (scanned=False for that layer, no error).
"""
import json
import os
import re
import shutil
import subprocess
from collections import namedtuple
from pathlib import Path

ScanResult = namedtuple("ScanResult", ["scanned", "findings", "details"])

# ---------------------------------------------------------------------------
# Regex patterns for common secret shapes
# ---------------------------------------------------------------------------
_PATTERNS = [
    # AWS access key ID (starts with AKIA)
    (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS access key"),
    # AWS secret access key (40 char base64-ish after known prefixes)
    (re.compile(r"""(?:aws_secret_access_key|AWS_SECRET_ACCESS_KEY)\s*[=:]\s*['"]?([A-Za-z0-9/+=]{40})"""), "AWS secret key"),
    # GitHub personal access token (classic and fine-grained)
    (re.compile(r"ghp_[A-Za-z0-9]{36}"), "GitHub PAT (classic)"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{82}"), "GitHub PAT (fine-grained)"),
    # GitHub OAuth / app tokens
    (re.compile(r"gho_[A-Za-z0-9]{36}"), "GitHub OAuth token"),
    (re.compile(r"ghu_[A-Za-z0-9]{36}"), "GitHub user token"),
    (re.compile(r"ghs_[A-Za-z0-9]{36}"), "GitHub server token"),
    (re.compile(r"ghr_[A-Za-z0-9]{36}"), "GitHub refresh token"),
    # GCP service-account JSON marker
    (re.compile(r'"type"\s*:\s*"service_account"'), "GCP service account JSON"),
    # Generic high-entropy assignments
    (re.compile(r"""(?:_KEY|_SECRET|_TOKEN|_PASSWORD|_API_KEY)\s*[=:]\s*['"]?[A-Za-z0-9/+=_-]{20,}"""), "generic secret assignment"),
    # Private key markers
    (re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"), "private key"),
]

# File extensions to skip (binary / irrelevant)
_SKIP_EXT = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".bmp", ".svg",
    ".woff", ".woff2", ".ttf", ".eot",
    ".zip", ".gz", ".tar", ".bz2", ".7z",
    ".exe", ".dll", ".so", ".dylib",
    ".pyc", ".pyo", ".class",
    ".db", ".sqlite", ".sqlite3",
})

# Directories to skip
_SKIP_DIRS = frozenset({
    ".git", "__pycache__", "node_modules", ".venv", "venv",
    ".tox", ".mypy_cache", ".pytest_cache",
})


def _should_skip(path):
    """True if the file should be skipped from scanning."""
    return path.suffix.lower() in _SKIP_EXT


def _scan_file(path):
    """Scan a single file for secret patterns.  Returns list of (pattern_name, line_no)."""
    hits = []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except (OSError, UnicodeDecodeError):
        return hits
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern, name in _PATTERNS:
            if pattern.search(line):
                hits.append((name, lineno))
                break  # one hit per line is enough
    return hits


def _regex_scan(repo_root, staged_files=None):
    """Run regex scan.  If staged_files is given, scan only those; else scan tree."""
    details = []
    root = Path(repo_root)

    if staged_files is not None:
        files = [root / f for f in staged_files]
    else:
        files = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for fname in filenames:
                files.append(Path(dirpath) / fname)

    for fpath in files:
        if not fpath.is_file() or _should_skip(fpath):
            continue
        hits = _scan_file(fpath)
        rel = str(fpath.relative_to(root)).replace("\\", "/")
        for name, lineno in hits:
            details.append(f"{rel}:{lineno}: {name}")

    return details


def _gitleaks_scan(repo_root):
    """Run gitleaks if on PATH.  Returns (ran: bool, details: list[str])."""
    exe = shutil.which("gitleaks")
    if exe is None:
        return False, []

    try:
        report_path = Path(repo_root) / ".vibe" / "gitleaks-report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [exe, "detect", "--no-git", "--source", str(repo_root),
             "--report-format", "json", "--report-path", str(report_path)],
            capture_output=True, text=True, cwd=repo_root,
        )
        details = []
        if report_path.exists():
            try:
                findings = json.loads(report_path.read_text())
                for f in (findings if isinstance(findings, list) else []):
                    file_ = f.get("File", "?")
                    line_ = f.get("StartLine", "?")
                    desc = f.get("Description", f.get("RuleID", "secret"))
                    details.append(f"{file_}:{line_}: gitleaks: {desc}")
            except (json.JSONDecodeError, KeyError):
                pass
            finally:
                try:
                    report_path.unlink()
                except OSError:
                    pass
        return True, details
    except (OSError, subprocess.SubprocessError):
        return False, []


def scan(repo_root=".", staged_files=None):
    """Run secret scan.  Returns ScanResult(scanned, findings, details)."""
    regex_details = _regex_scan(repo_root, staged_files)
    gl_ran, gl_details = _gitleaks_scan(repo_root)

    all_details = regex_details + gl_details
    scanned = True  # regex always runs
    return ScanResult(
        scanned=scanned,
        findings=len(all_details),
        details=all_details,
    )
