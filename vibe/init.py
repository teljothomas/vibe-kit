import argparse
import os
import shutil
import sys
from pathlib import Path

from . import githooks as githooks_mod
from . import shims as shims_mod

def build_parser(subparsers):
    p = subparsers.add_parser("init", help="scaffold a new vibe-kit project")
    p.add_argument("--template-dir", required=False, help="path to template directory")
    p.add_argument("--human-approval", choices=("off", "on", "signed"), default="off")
    p.add_argument("--token-budget", choices=("off", "advisory", "enforced"), default="advisory")
    return p


def run(args):
    # Directories
    dirs = [
        "docs/contracts",
        "docs/phases",
        "docs/cache",
        "docs/evidence",
        "scripts",
        "plugins/vibe-kit/scripts",
    ]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)
        
    # Initialize git if needed
    if not Path(".git").exists():
        try:
            import subprocess
            subprocess.run(["git", "init"], capture_output=True, check=True)
        except Exception as e:
            print(f"warning: git init failed: {e}", file=sys.stderr)

    # .gitignore
    gitignore = Path(".gitignore")
    ignore_entry = "docs/evidence/*.log"
    if not gitignore.exists() or ignore_entry not in gitignore.read_text():
        with open(gitignore, "a") as f:
            f.write(f"\n{ignore_entry}\n")

    # If we have a template dir, copy from there. Otherwise write some defaults.
    if args.template_dir:
        td = Path(args.template_dir)
        def copy_template(name, dest):
            if (td / name).exists() and not Path(dest).exists():
                shutil.copy2(td / name, dest)
                
        copy_template("AGENTS.md", "AGENTS.md")
        copy_template("policy.yaml", "docs/policy.yaml")
        copy_template("gate.py", "scripts/gate")
    else:
        # Fallback embedded defaults
        if not Path("scripts/gate").exists():
            Path("scripts/gate").write_text("#!/usr/bin/env bash\nexit 0\n")
            if os.name != "nt":
                os.chmod("scripts/gate", 0o755)
        if not Path("AGENTS.md").exists():
            Path("AGENTS.md").write_text("# Session Protocol\n")
        if not Path("docs/policy.yaml").exists():
            Path("docs/policy.yaml").write_text("require_human:\n  - \"docs/governance.json\"\n")

    if not Path("docs/state.json").exists():
        Path("docs/state.json").write_text('{\n  "schema": 2,\n  "phase": "00",\n  "status": "not_started",\n  "log": [],\n  "active_deviations": [],\n  "resolved_deviations": [],\n  "next": ""\n}\n')
        
    if not Path("docs/governance.json").exists():
        Path("docs/governance.json").write_text(f'{{\n  "schema": 1,\n  "human_gate": "{args.human_approval}",\n  "token_budget": "{args.token_budget}",\n  "attribution": true,\n  "secret_scan": true,\n  "protected_paths": [\n    "docs/governance.json",\n    "docs/policy.yaml",\n    "docs/approvals/**",\n    "docs/evidence/**",\n    "docs/contracts/**"\n  ]\n}}\n')

    if not Path("docs/decisions.md").exists():
        Path("docs/decisions.md").write_text("# Architecture & Decisions\n")
        
    if not Path("plugins/vibe-kit/scripts/guard.py").exists():
        Path("plugins/vibe-kit/scripts/guard.py").write_text("#!/usr/bin/env python3\n# Stub guard for vibe doctor\nexit(0)\n")

    # Run hooks install and shims
    try:
        githooks_mod.install()
    except Exception as e:
        print(f"warning: hooks install failed: {e}", file=sys.stderr)
        
    try:
        # Shims doesn't have a direct programmatic interface without args, but we can fake it
        class ShimArgs:
            check = False
        shims_mod.run(ShimArgs())
    except Exception as e:
        print(f"warning: shims generation failed: {e}", file=sys.stderr)
        
    print("scaffolded vibe-kit project")
    return 0
